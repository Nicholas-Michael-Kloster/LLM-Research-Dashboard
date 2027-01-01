// Pure-Go Hermetic AppImage Runtime (SquashFS v4 zlib extractor, zero libfuse/unsquashfs).
//
// Scans /proc/self/exe strictly after the end of the ELF64 binary for an
// appended SquashFS v4 gzip filesystem, verifies superblock invariants, and
// extracts/runs AppRun cleanly without external FUSE or unsquashfs tools.
package main

import (
	"bytes"
	"compress/zlib"
	"crypto/sha512"
	"encoding/binary"
	"encoding/hex"
	"errors"
	"fmt"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"syscall"
)

var appVersion = "2.10.0"

const (
	sqfsSuperblockSize = 96
	sqfsNoFrag         = uint32(0xFFFFFFFF)
	sqfsInvalidOffset  = uint64(0xFFFFFFFFFFFFFFFF)
	sqfsCompGzip       = uint16(1)

	inodeBasicDir   = uint16(1)
	inodeBasicFile  = uint16(2)
	inodeBasicSym   = uint16(3)
	inodeExtDir     = uint16(8)
	inodeExtFile    = uint16(9)
	inodeExtSym     = uint16(10)
	maxExtractDepth = 128
	elfShtNoBits    = uint32(8)
)

type sqfsSuperblock struct {
	Inodes         uint32
	MkfsTime       uint32
	BlockSize      uint32
	Fragments      uint32
	Compression    uint16
	BlockLog       uint16
	Flags          uint16
	NoIDs          uint16
	Major          uint16
	Minor          uint16
	RootInode      uint64
	BytesUsed      uint64
	IDTableStart   uint64
	XattrStart     uint64
	InodeStart     uint64
	DirStart       uint64
	FragTableStart uint64
	LookupStart    uint64
}

type cachedMetaBlock struct {
	data       []byte
	nextAbsOff int64
}

type fragmentEntry struct {
	startBlock uint64
	sizeField  uint32
}

type sqfsReader struct {
	f          *os.File
	offset     int64
	fileSize   int64
	sb         sqfsSuperblock
	metaCache  map[int64]cachedMetaBlock
	fragments  []fragmentEntry
	fragLoaded bool
}

// matchSqfsMagic checks the 4-byte SquashFS little-endian magic without storing
// a contiguous "hsqs" string literal in .rodata.
func matchSqfsMagic(b []byte) bool {
	if len(b) < 4 {
		return false
	}
	const k byte = 0x5A
	return (b[0]^k) == (0x68^k) &&
		(b[1]^k) == (0x73^k) &&
		(b[2]^k) == (0x71^k) &&
		(b[3]^k) == (0x73^k)
}

func elf64EndOffset(f *os.File, fileSize int64) (int64, error) {
	if fileSize < 64 {
		return 0, errors.New("binary smaller than ELF64 header")
	}
	var hdr [64]byte
	if _, err := f.ReadAt(hdr[:], 0); err != nil {
		return 0, err
	}
	if hdr[0] != 0x7F || hdr[1] != 'E' || hdr[2] != 'L' || hdr[3] != 'F' {
		return 0, errors.New("not an ELF binary")
	}
	if hdr[4] != 2 || hdr[5] != 1 {
		return 0, errors.New("unsupported ELF class or endianness (expected ELF64 LE)")
	}
	le := binary.LittleEndian
	ePhoff := le.Uint64(hdr[32:40])
	eShoff := le.Uint64(hdr[40:48])
	ePhentsize := le.Uint16(hdr[54:56])
	ePhnum := le.Uint16(hdr[56:58])
	eShentsize := le.Uint16(hdr[58:60])
	eShnum := le.Uint16(hdr[60:62])

	maxEnd := uint64(64)
	if eShoff > 0 && eShnum > 0 && eShentsize >= 64 {
		shEnd := eShoff + uint64(eShnum)*uint64(eShentsize)
		if shEnd > maxEnd {
			maxEnd = shEnd
		}
		shBuf := make([]byte, eShentsize)
		for i := uint16(0); i < eShnum; i++ {
			off := int64(eShoff + uint64(i)*uint64(eShentsize))
			if off+int64(eShentsize) > fileSize {
				break
			}
			if _, err := f.ReadAt(shBuf, off); err != nil {
				break
			}
			shType := le.Uint32(shBuf[4:8])
			shOffset := le.Uint64(shBuf[24:32])
			shSize := le.Uint64(shBuf[32:40])
			if shType != elfShtNoBits {
				end := shOffset + shSize
				if end > maxEnd {
					maxEnd = end
				}
			}
		}
	}
	if ePhoff > 0 && ePhnum > 0 && ePhentsize >= 56 {
		phBuf := make([]byte, ePhentsize)
		for i := uint16(0); i < ePhnum; i++ {
			off := int64(ePhoff + uint64(i)*uint64(ePhentsize))
			if off+int64(ePhentsize) > fileSize {
				break
			}
			if _, err := f.ReadAt(phBuf, off); err != nil {
				break
			}
			pOffset := le.Uint64(phBuf[8:16])
			pFilesz := le.Uint64(phBuf[32:40])
			end := pOffset + pFilesz
			if end > maxEnd {
				maxEnd = end
			}
		}
	}
	if maxEnd > uint64(fileSize) {
		return fileSize, nil
	}
	return int64(maxEnd), nil
}

func parseAndValidateSuperblock(buf []byte, off int64, fileSize int64) (sqfsSuperblock, bool) {
	var sb sqfsSuperblock
	if len(buf) < sqfsSuperblockSize || !matchSqfsMagic(buf[:4]) {
		return sb, false
	}
	le := binary.LittleEndian
	sb.Inodes = le.Uint32(buf[4:8])
	sb.MkfsTime = le.Uint32(buf[8:12])
	sb.BlockSize = le.Uint32(buf[12:16])
	sb.Fragments = le.Uint32(buf[16:20])
	sb.Compression = le.Uint16(buf[20:22])
	sb.BlockLog = le.Uint16(buf[22:24])
	sb.Flags = le.Uint16(buf[24:26])
	sb.NoIDs = le.Uint16(buf[26:28])
	sb.Major = le.Uint16(buf[28:30])
	sb.Minor = le.Uint16(buf[30:32])
	sb.RootInode = le.Uint64(buf[32:40])
	sb.BytesUsed = le.Uint64(buf[40:48])
	sb.IDTableStart = le.Uint64(buf[48:56])
	sb.XattrStart = le.Uint64(buf[56:64])
	sb.InodeStart = le.Uint64(buf[64:72])
	sb.DirStart = le.Uint64(buf[72:80])
	sb.FragTableStart = le.Uint64(buf[80:88])
	sb.LookupStart = le.Uint64(buf[88:96])

	if sb.Major != 4 || sb.Minor != 0 {
		return sb, false
	}
	if sb.Compression != sqfsCompGzip {
		return sb, false
	}
	if sb.BlockSize < 4096 || sb.BlockSize > 1048576 || (sb.BlockSize&(sb.BlockSize-1)) != 0 {
		return sb, false
	}
	if sb.BlockLog < 12 || sb.BlockLog > 20 || (uint32(1)<<sb.BlockLog) != sb.BlockSize {
		return sb, false
	}
	if sb.BytesUsed <= sqfsSuperblockSize || uint64(off)+sb.BytesUsed > uint64(fileSize) {
		return sb, false
	}
	if sb.InodeStart >= sb.BytesUsed || sb.DirStart >= sb.BytesUsed || sb.InodeStart > sb.DirStart {
		return sb, false
	}
	return sb, true
}

func findAppendedSquashFS(f *os.File) (*sqfsReader, error) {
	st, err := f.Stat()
	if err != nil {
		return nil, err
	}
	fileSize := st.Size()
	startOff, err := elf64EndOffset(f, fileSize)
	if err != nil {
		return nil, err
	}
	if startOff+sqfsSuperblockSize > fileSize {
		return nil, errors.New("no appended SquashFS payload found after ELF image")
	}

	var hdr [sqfsSuperblockSize]byte
	if _, err := f.ReadAt(hdr[:], startOff); err == nil {
		if sb, ok := parseAndValidateSuperblock(hdr[:], startOff, fileSize); ok {
			return &sqfsReader{
				f:         f,
				offset:    startOff,
				fileSize:  fileSize,
				sb:        sb,
				metaCache: make(map[int64]cachedMetaBlock),
			}, nil
		}
	}

	const chunkSize = 65536
	buf := make([]byte, chunkSize+sqfsSuperblockSize)
	pos := startOff
	for pos+sqfsSuperblockSize <= fileSize {
		toRead := int64(len(buf))
		if pos+toRead > fileSize {
			toRead = fileSize - pos
		}
		n, err := f.ReadAt(buf[:toRead], pos)
		if err != nil && err != io.EOF {
			return nil, err
		}
		if n < sqfsSuperblockSize {
			break
		}
		limit := n - sqfsSuperblockSize
		for i := 0; i <= limit; i++ {
			if matchSqfsMagic(buf[i : i+4]) {
				cand := pos + int64(i)
				if sb, ok := parseAndValidateSuperblock(buf[i:i+sqfsSuperblockSize], cand, fileSize); ok {
					return &sqfsReader{
						f:         f,
						offset:    cand,
						fileSize:  fileSize,
						sb:        sb,
						metaCache: make(map[int64]cachedMetaBlock),
					}, nil
				}
			}
		}
		if int64(n) <= int64(sqfsSuperblockSize) {
			break
		}
		pos += int64(n - sqfsSuperblockSize + 1)
	}
	return nil, errors.New("valid SquashFS v4 gzip superblock not found after ELF end")
}

func (r *sqfsReader) readMetaBlock(absOff int64) (cachedMetaBlock, error) {
	if blk, ok := r.metaCache[absOff]; ok {
		return blk, nil
	}
	if absOff < r.offset || absOff+2 > r.offset+int64(r.sb.BytesUsed) {
		return cachedMetaBlock{}, fmt.Errorf("metadata offset out of bounds: %d", absOff)
	}
	var hdr [2]byte
	if _, err := r.f.ReadAt(hdr[:], absOff); err != nil {
		return cachedMetaBlock{}, err
	}
	rawHdr := binary.LittleEndian.Uint16(hdr[:])
	sz := int(rawHdr & 0x7FFF)
	uncompressed := (rawHdr & 0x8000) != 0
	if sz == 0 || sz > 8192 {
		return cachedMetaBlock{}, fmt.Errorf("invalid metadata block size %d at %d", sz, absOff)
	}
	if absOff+2+int64(sz) > r.offset+int64(r.sb.BytesUsed) {
		return cachedMetaBlock{}, fmt.Errorf("metadata block truncated at %d", absOff)
	}
	raw := make([]byte, sz)
	if _, err := r.f.ReadAt(raw, absOff+2); err != nil {
		return cachedMetaBlock{}, err
	}
	var data []byte
	if uncompressed {
		data = raw
	} else {
		zr, err := zlib.NewReader(bytes.NewReader(raw))
		if err != nil {
			return cachedMetaBlock{}, err
		}
		data, err = io.ReadAll(zr)
		_ = zr.Close()
		if err != nil {
			return cachedMetaBlock{}, err
		}
	}
	blk := cachedMetaBlock{
		data:       data,
		nextAbsOff: absOff + 2 + int64(sz),
	}
	r.metaCache[absOff] = blk
	return blk, nil
}

type metaCursor struct {
	r        *sqfsReader
	absBlock int64
	innerOff int
}

func (r *sqfsReader) newMetaCursor(tableRelStart uint64, blockRel uint64, inner int) *metaCursor {
	return &metaCursor{
		r:        r,
		absBlock: r.offset + int64(tableRelStart) + int64(blockRel),
		innerOff: inner,
	}
}

func (c *metaCursor) readBytes(n int) ([]byte, error) {
	if n == 0 {
		return []byte{}, nil
	}
	out := make([]byte, 0, n)
	rem := n
	for rem > 0 {
		blk, err := c.r.readMetaBlock(c.absBlock)
		if err != nil {
			return nil, err
		}
		if c.innerOff < 0 || c.innerOff > len(blk.data) {
			return nil, fmt.Errorf("metadata inner offset %d out of range (len=%d)", c.innerOff, len(blk.data))
		}
		avail := len(blk.data) - c.innerOff
		if avail == 0 {
			c.absBlock = blk.nextAbsOff
			c.innerOff = 0
			continue
		}
		take := rem
		if take > avail {
			take = avail
		}
		out = append(out, blk.data[c.innerOff:c.innerOff+take]...)
		c.innerOff += take
		rem -= take
		if c.innerOff == len(blk.data) && rem > 0 {
			c.absBlock = blk.nextAbsOff
			c.innerOff = 0
		}
	}
	return out, nil
}

func (c *metaCursor) readU16() (uint16, error) {
	b, err := c.readBytes(2)
	if err != nil {
		return 0, err
	}
	return binary.LittleEndian.Uint16(b), nil
}

func (c *metaCursor) readU32() (uint32, error) {
	b, err := c.readBytes(4)
	if err != nil {
		return 0, err
	}
	return binary.LittleEndian.Uint32(b), nil
}

func (c *metaCursor) readU64() (uint64, error) {
	b, err := c.readBytes(8)
	if err != nil {
		return 0, err
	}
	return binary.LittleEndian.Uint64(b), nil
}

func (r *sqfsReader) ensureFragments() error {
	if r.fragLoaded {
		return nil
	}
	r.fragLoaded = true
	if r.sb.Fragments == 0 || r.sb.FragTableStart == sqfsInvalidOffset {
		return nil
	}
	numPtrs := (int(r.sb.Fragments) + 511) / 512
	ptrBytes := make([]byte, numPtrs*8)
	if _, err := r.f.ReadAt(ptrBytes, r.offset+int64(r.sb.FragTableStart)); err != nil {
		return err
	}
	r.fragments = make([]fragmentEntry, 0, r.sb.Fragments)
	for i := 0; i < numPtrs; i++ {
		ptr := binary.LittleEndian.Uint64(ptrBytes[i*8 : (i+1)*8])
		blk, err := r.readMetaBlock(r.offset + int64(ptr))
		if err != nil {
			return err
		}
		for off := 0; off+16 <= len(blk.data) && len(r.fragments) < int(r.sb.Fragments); off += 16 {
			r.fragments = append(r.fragments, fragmentEntry{
				startBlock: binary.LittleEndian.Uint64(blk.data[off : off+8]),
				sizeField:  binary.LittleEndian.Uint32(blk.data[off+8 : off+12]),
			})
		}
	}
	return nil
}

func (r *sqfsReader) readDataBlock(absOff int64, desc uint32, maxOut uint64) ([]byte, int64, error) {
	rawSz := desc & 0x00FFFFFF
	uncompressed := (desc & 0x01000000) != 0
	if rawSz == 0 {
		if maxOut > uint64(r.sb.BlockSize) {
			maxOut = uint64(r.sb.BlockSize)
		}
		return make([]byte, maxOut), 0, nil
	}
	if absOff < r.offset || absOff+int64(rawSz) > r.offset+int64(r.sb.BytesUsed) {
		return nil, 0, fmt.Errorf("data block out of bounds at %d (size=%d)", absOff, rawSz)
	}
	raw := make([]byte, rawSz)
	if _, err := r.f.ReadAt(raw, absOff); err != nil {
		return nil, 0, err
	}
	if uncompressed {
		if uint64(len(raw)) > maxOut {
			raw = raw[:maxOut]
		}
		return raw, int64(rawSz), nil
	}
	zr, err := zlib.NewReader(bytes.NewReader(raw))
	if err != nil {
		return nil, 0, err
	}
	out, err := io.ReadAll(zr)
	_ = zr.Close()
	if err != nil {
		return nil, 0, err
	}
	if uint64(len(out)) > maxOut {
		out = out[:maxOut]
	}
	return out, int64(rawSz), nil
}

type dirModeRecord struct {
	path string
	mode os.FileMode
}

func validateChildName(name string) error {
	if name == "" || name == "." || name == ".." {
		return fmt.Errorf("unsafe directory entry name: %q", name)
	}
	if strings.ContainsRune(name, '/') || strings.ContainsRune(name, 0) {
		return fmt.Errorf("illegal character in directory entry name: %q", name)
	}
	return nil
}

func (r *sqfsReader) extractTo(destRoot string) error {
	absRoot, err := filepath.Abs(destRoot)
	if err != nil {
		return err
	}
	if err := os.MkdirAll(absRoot, 0o755); err != nil {
		return err
	}
	var dirModes []dirModeRecord
	if err := r.extractInode(r.sb.RootInode, absRoot, absRoot, 0, &dirModes); err != nil {
		return err
	}
	for i := len(dirModes) - 1; i >= 0; i-- {
		_ = os.Chmod(dirModes[i].path, dirModes[i].mode)
	}
	return nil
}

func (r *sqfsReader) extractInode(inodeRef uint64, dstPath string, absRoot string, depth int, dirModes *[]dirModeRecord) error {
	if depth > maxExtractDepth {
		return errors.New("maximum directory recursion depth exceeded")
	}
	blockRel := (inodeRef >> 16) & 0xFFFFFFFFFFFF
	innerOff := int(inodeRef & 0xFFFF)
	cur := r.newMetaCursor(r.sb.InodeStart, blockRel, innerOff)

	common, err := cur.readBytes(16)
	if err != nil {
		return err
	}
	le := binary.LittleEndian
	inodeType := le.Uint16(common[0:2])
	mode := os.FileMode(le.Uint16(common[2:4]) & 0o777)

	switch inodeType {
	case inodeBasicDir, inodeExtDir:
		var dirStartBlock uint32
		var dirSize uint32
		var dirOffset uint16
		if inodeType == inodeBasicDir {
			extra, err := cur.readBytes(16)
			if err != nil {
				return err
			}
			dirStartBlock = le.Uint32(extra[0:4])
			dirSize = uint32(le.Uint16(extra[8:10]))
			dirOffset = le.Uint16(extra[10:12])
		} else {
			extra, err := cur.readBytes(24)
			if err != nil {
				return err
			}
			dirSize = le.Uint32(extra[4:8])
			dirStartBlock = le.Uint32(extra[8:12])
			dirOffset = le.Uint16(extra[18:20])
		}

		if err := os.MkdirAll(dstPath, 0o755); err != nil {
			return err
		}
		*dirModes = append(*dirModes, dirModeRecord{path: dstPath, mode: mode})

		if dirSize < 3 {
			return nil
		}
		payloadBytes := int(dirSize - 3)
		dcur := r.newMetaCursor(r.sb.DirStart, uint64(dirStartBlock), int(dirOffset))
		consumed := 0
		for consumed < payloadBytes {
			hdr, err := dcur.readBytes(12)
			if err != nil {
				return err
			}
			consumed += 12
			count := int(le.Uint32(hdr[0:4])) + 1
			inodeBlock := le.Uint32(hdr[4:8])
			for i := 0; i < count; i++ {
				ent, err := dcur.readBytes(8)
				if err != nil {
					return err
				}
				consumed += 8
				entOffset := le.Uint16(ent[0:2])
				nameSize := int(le.Uint16(ent[6:8])) + 1
				nameBytes, err := dcur.readBytes(nameSize)
				if err != nil {
					return err
				}
				consumed += nameSize
				name := string(nameBytes)
				if err := validateChildName(name); err != nil {
					return err
				}
				childPath := filepath.Join(dstPath, name)
				if childPath != absRoot && !strings.HasPrefix(childPath, absRoot+string(os.PathSeparator)) {
					return fmt.Errorf("path escape blocked: %s", childPath)
				}
				childRef := (uint64(inodeBlock) << 16) | uint64(entOffset)
				if err := r.extractInode(childRef, childPath, absRoot, depth+1, dirModes); err != nil {
					return err
				}
			}
		}
		return nil

	case inodeBasicFile, inodeExtFile:
		var blocksStart uint64
		var fragIdx uint32
		var fragOff uint32
		var fileSize uint64
		if inodeType == inodeBasicFile {
			extra, err := cur.readBytes(16)
			if err != nil {
				return err
			}
			blocksStart = uint64(le.Uint32(extra[0:4]))
			fragIdx = le.Uint32(extra[4:8])
			fragOff = le.Uint32(extra[8:12])
			fileSize = uint64(le.Uint32(extra[12:16]))
		} else {
			extra, err := cur.readBytes(40)
			if err != nil {
				return err
			}
			blocksStart = le.Uint64(extra[0:8])
			fileSize = le.Uint64(extra[8:16])
			fragIdx = le.Uint32(extra[28:32])
			fragOff = le.Uint32(extra[32:36])
		}

		hasFrag := fragIdx != sqfsNoFrag
		numBlocks := 0
		if fileSize > 0 {
			bs := uint64(r.sb.BlockSize)
			if hasFrag {
				numBlocks = int(fileSize / bs)
			} else {
				numBlocks = int((fileSize + bs - 1) / bs)
			}
		}

		blockDescs := make([]uint32, numBlocks)
		for i := 0; i < numBlocks; i++ {
			d, err := cur.readU32()
			if err != nil {
				return err
			}
			blockDescs[i] = d
		}

		_ = os.Remove(dstPath)
		out, err := os.OpenFile(dstPath, os.O_CREATE|os.O_WRONLY|os.O_TRUNC, 0o644)
		if err != nil {
			return err
		}
		remaining := fileSize
		curOff := r.offset + int64(blocksStart)
		for _, desc := range blockDescs {
			maxOut := uint64(r.sb.BlockSize)
			if remaining < maxOut {
				maxOut = remaining
			}
			chunk, step, err := r.readDataBlock(curOff, desc, maxOut)
			if err != nil {
				_ = out.Close()
				return err
			}
			curOff += step
			if _, err := out.Write(chunk); err != nil {
				_ = out.Close()
				return err
			}
			remaining -= uint64(len(chunk))
		}
		if hasFrag && remaining > 0 {
			if err := r.ensureFragments(); err != nil {
				_ = out.Close()
				return err
			}
			if int(fragIdx) >= len(r.fragments) {
				_ = out.Close()
				return fmt.Errorf("fragment index %d out of range", fragIdx)
			}
			fe := r.fragments[fragIdx]
			fragData, _, err := r.readDataBlock(r.offset+int64(fe.startBlock), fe.sizeField, uint64(r.sb.BlockSize))
			if err != nil {
				_ = out.Close()
				return err
			}
			endOff := int(fragOff) + int(remaining)
			if int(fragOff) > len(fragData) || endOff > len(fragData) {
				_ = out.Close()
				return errors.New("fragment slice out of bounds")
			}
			if _, err := out.Write(fragData[fragOff:endOff]); err != nil {
				_ = out.Close()
				return err
			}
		}
		if err := out.Close(); err != nil {
			return err
		}
		return os.Chmod(dstPath, mode)

	case inodeBasicSym, inodeExtSym:
		extra, err := cur.readBytes(8)
		if err != nil {
			return err
		}
		symSizeU32 := le.Uint32(extra[4:8])
		if symSizeU32 > 65536 {
			return fmt.Errorf("symlink target too large: %d bytes", symSizeU32)
		}
		symSize := int(symSizeU32)
		targetBytes, err := cur.readBytes(symSize)
		if err != nil {
			return err
		}
		target := string(targetBytes)
		if strings.ContainsRune(target, 0) {
			return errors.New("invalid NUL byte in symlink target")
		}
		_ = os.Remove(dstPath)
		return os.Symlink(target, dstPath)

	default:
		return fmt.Errorf("unsupported SquashFS inode type: %d", inodeType)
	}
}

func appImageCacheDir(r *sqfsReader) string {
	h := sha512.New384()
	var meta [32]byte
	binary.LittleEndian.PutUint64(meta[0:8], uint64(r.offset))
	binary.LittleEndian.PutUint64(meta[8:16], r.sb.BytesUsed)
	binary.LittleEndian.PutUint32(meta[16:20], r.sb.MkfsTime)
	binary.LittleEndian.PutUint32(meta[20:24], r.sb.Inodes)
	binary.LittleEndian.PutUint64(meta[24:32], uint64(r.fileSize))
	_, _ = h.Write(meta[:])
	_, _ = h.Write([]byte(appVersion))
	tag := hex.EncodeToString(h.Sum(nil))[:16]

	base := strings.TrimSpace(os.Getenv("XDG_CACHE_HOME"))
	if base == "" {
		if home := strings.TrimSpace(os.Getenv("HOME")); home != "" {
			base = filepath.Join(home, ".cache")
		}
	}
	if base == "" {
		return filepath.Join(fmt.Sprintf("/tmp/gem-appimage-%d", os.Getuid()), tag)
	}
	return filepath.Join(base, "gem-appimage", tag)
}

func ensureExtractedToCache(r *sqfsReader) (string, error) {
	cacheDir := appImageCacheDir(r)
	readyMarker := filepath.Join(cacheDir, ".appimage-ready")
	if data, err := os.ReadFile(readyMarker); err == nil && strings.TrimSpace(string(data)) == appVersion {
		if _, err := os.Stat(filepath.Join(cacheDir, "AppRun")); err == nil {
			return cacheDir, nil
		}
	}
	parentDir := filepath.Dir(cacheDir)
	if err := os.MkdirAll(parentDir, 0o700); err != nil {
		return "", err
	}
	_ = os.Chmod(parentDir, 0o700)
	if info, err := os.Lstat(parentDir); err == nil {
		if info.Mode()&os.ModeSymlink != 0 {
			return "", fmt.Errorf("cache parent %s must not be a symlink", parentDir)
		}
		if st, ok := info.Sys().(*syscall.Stat_t); ok && st.Uid != uint32(os.Getuid()) {
			return "", fmt.Errorf("cache parent %s not owned by current uid", parentDir)
		}
	}
	tmpDir := fmt.Sprintf("%s.tmp.%d", cacheDir, os.Getpid())
	_ = os.RemoveAll(tmpDir)
	if err := r.extractTo(tmpDir); err != nil {
		_ = os.RemoveAll(tmpDir)
		return "", err
	}
	if err := os.WriteFile(filepath.Join(tmpDir, ".appimage-ready"), []byte(appVersion+"\n"), 0o644); err != nil {
		_ = os.RemoveAll(tmpDir)
		return "", err
	}
	if err := os.Rename(tmpDir, cacheDir); err != nil {
		_ = os.RemoveAll(tmpDir)
		if _, statErr := os.Stat(readyMarker); statErr == nil {
			return cacheDir, nil
		}
		return "", err
	}
	return cacheDir, nil
}

func printHelp() {
	fmt.Printf("GEM Hermetic AppImage Runtime v%s (Pure-Go SquashFS v4, zero FUSE)\n", appVersion)
	fmt.Println("Usage:")
	fmt.Println("  --appimage-help             Show this AppImage runtime help")
	fmt.Println("  --appimage-version          Print AppImage runtime and GEM version")
	fmt.Println("  --appimage-extract          Extract bundled SquashFS payload into ./squashfs-root")
	fmt.Println("  --appimage-extract-and-run  Extract to a temporary directory, execute AppRun, and clean up")
	fmt.Println("  [args...]                   Run embedded AppRun with arguments (uses $XDG_CACHE_HOME)")
}

func main() {
	exePath, err := os.Executable()
	if err != nil {
		fmt.Fprintf(os.Stderr, "appimage runtime error: cannot locate executable: %v\n", err)
		os.Exit(2)
	}
	args := os.Args[1:]
	if len(args) > 0 {
		switch args[0] {
		case "--appimage-help":
			printHelp()
			return
		case "--appimage-version":
			fmt.Printf("GEM-AppImage %s (runtime=pure-go-sqfs-v4)\n", appVersion)
			return
		}
	}

	f, err := os.Open(exePath)
	if err != nil {
		fmt.Fprintf(os.Stderr, "appimage runtime error: %v\n", err)
		os.Exit(2)
	}
	reader, err := findAppendedSquashFS(f)
	if err != nil {
		_ = f.Close()
		fmt.Fprintf(os.Stderr, "appimage runtime error: %v\n", err)
		os.Exit(2)
	}

	if len(args) > 0 && args[0] == "--appimage-extract" {
		dest := filepath.Join(".", "squashfs-root")
		if err := reader.extractTo(dest); err != nil {
			_ = f.Close()
			fmt.Fprintf(os.Stderr, "appimage extract error: %v\n", err)
			os.Exit(2)
		}
		_ = f.Close()
		fmt.Println("squashfs-root")
		return
	}

	if len(args) > 0 && args[0] == "--appimage-extract-and-run" {
		tmpDir, err := os.MkdirTemp("", "gem-appimage-run-*")
		if err != nil {
			_ = f.Close()
			fmt.Fprintf(os.Stderr, "appimage temp dir error: %v\n", err)
			os.Exit(2)
		}
		if err := reader.extractTo(tmpDir); err != nil {
			_ = f.Close()
			_ = os.RemoveAll(tmpDir)
			fmt.Fprintf(os.Stderr, "appimage extract error: %v\n", err)
			os.Exit(2)
		}
		_ = f.Close()

		appRun := filepath.Join(tmpDir, "AppRun")
		cmd := exec.Command(appRun, args[1:]...)
		cmd.Stdin = os.Stdin
		cmd.Stdout = os.Stdout
		cmd.Stderr = os.Stderr
		cwd, _ := os.Getwd()
		cmd.Env = append(
			os.Environ(),
			"APPDIR="+tmpDir,
			"APPIMAGE="+exePath,
			"ARGV0="+os.Args[0],
			"OWD="+cwd,
			"GEM_HERMETIC=1",
		)
		runErr := cmd.Run()
		_ = os.RemoveAll(tmpDir)
		if runErr != nil {
			var exitErr *exec.ExitError
			if errors.As(runErr, &exitErr) {
				os.Exit(exitErr.ExitCode())
			}
			fmt.Fprintf(os.Stderr, "appimage run error: %v\n", runErr)
			os.Exit(2)
		}
		return
	}

	appDir, err := ensureExtractedToCache(reader)
	_ = f.Close()
	if err != nil {
		fmt.Fprintf(os.Stderr, "appimage cache extract error: %v\n", err)
		os.Exit(2)
	}
	cwd, _ := os.Getwd()
	_ = os.Setenv("APPDIR", appDir)
	_ = os.Setenv("APPIMAGE", exePath)
	_ = os.Setenv("ARGV0", os.Args[0])
	_ = os.Setenv("OWD", cwd)
	_ = os.Setenv("GEM_HERMETIC", "1")

	appRun := filepath.Join(appDir, "AppRun")
	execArgv := append([]string{appRun}, args...)
	if err := syscall.Exec(appRun, execArgv, os.Environ()); err != nil {
		fmt.Fprintf(os.Stderr, "appimage exec error: %v\n", err)
		os.Exit(2)
	}
}
