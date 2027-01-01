// Static Go Standalone Hermetic Launcher for GEM (`gem-dashboard` & `gem-store`).
//
// Embeds a deterministic .tar.gz payload (`python/{caustic,zoe_mode}`,
// `native/c99`, `benchmarks`, `proofs`), verifies embedded SHA-384 and pinned
// Ed25519 signatures over store_catalog.json and update_channel.json purely in
// Go, atomically extracts into $XDG_CACHE_HOME/gem-hermetic/<sha384_prefix>/,
// and execs python3 with isolated PYTHONPATH and ZOE_C99_DIR.
package main

import (
	"archive/tar"
	"bytes"
	"compress/gzip"
	"crypto/ed25519"
	"crypto/sha512"
	_ "embed"
	"encoding/base64"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"syscall"
)

//go:embed payload.tar.gz
var embeddedPayload []byte

var (
	launcherRole    = "dashboard"
	payloadSHA384   = ""
	pinnedPubKeyB64 = ""
	appVersion      = "2.10.0"
)

const (
	sigContract = "gem-detached-ed25519-sig/v1"
	maxTarFile  = int64(256 * 1024 * 1024)
)

type detachedSigEnvelope struct {
	Contract      string `json:"contract"`
	Algorithm     string `json:"algorithm"`
	KeyID         string `json:"key_id"`
	Target        string `json:"target"`
	PayloadSHA384 string `json:"payload_sha384"`
	SignatureB64  string `json:"signature_b64"`
	SignedAt      string `json:"signed_at"`
}

type releaseVerifyReport struct {
	OK                    bool   `json:"ok"`
	Role                  string `json:"role"`
	Version               string `json:"version"`
	PayloadSHA384         string `json:"payload_sha384"`
	PubKeyB64             string `json:"pubkey_b64"`
	StoreCatalogVerified  bool   `json:"store_catalog_verified"`
	UpdateChannelVerified bool   `json:"update_channel_verified"`
	Error                 string `json:"error,omitempty"`
}

func sha384Hex(data []byte) string {
	sum := sha512.Sum384(data)
	return hex.EncodeToString(sum[:])
}

func verifyDetachedSig(pubKey ed25519.PublicKey, targetName string, payloadBytes []byte, sigBytes []byte) error {
	var env detachedSigEnvelope
	if err := json.Unmarshal(sigBytes, &env); err != nil {
		return fmt.Errorf("%s.sig invalid JSON: %w", targetName, err)
	}
	if env.Contract != sigContract {
		return fmt.Errorf("%s.sig unexpected contract %q", targetName, env.Contract)
	}
	if env.Algorithm != "Ed25519" {
		return fmt.Errorf("%s.sig unsupported algorithm %q", targetName, env.Algorithm)
	}
	actualSHA := sha384Hex(payloadBytes)
	if !strings.EqualFold(strings.TrimSpace(env.PayloadSHA384), actualSHA) {
		return fmt.Errorf("%s SHA-384 mismatch: expected %s got %s", targetName, env.PayloadSHA384, actualSHA)
	}
	rawSig, err := base64.StdEncoding.DecodeString(strings.TrimSpace(env.SignatureB64))
	if err != nil {
		return fmt.Errorf("%s.sig base64 decode failed: %w", targetName, err)
	}
	if len(rawSig) != ed25519.SignatureSize {
		return fmt.Errorf("%s.sig invalid signature length %d", targetName, len(rawSig))
	}
	if !ed25519.Verify(pubKey, payloadBytes, rawSig) {
		return fmt.Errorf("%s Ed25519 signature verification failed against pinned key", targetName)
	}
	return nil
}

func verifyEmbeddedRelease() (releaseVerifyReport, error) {
	rep := releaseVerifyReport{
		Role:      launcherRole,
		Version:   appVersion,
		PubKeyB64: strings.TrimSpace(pinnedPubKeyB64),
	}
	actualPayloadSHA := sha384Hex(embeddedPayload)
	rep.PayloadSHA384 = actualPayloadSHA

	expectedPayloadSHA := strings.ToLower(strings.TrimSpace(payloadSHA384))
	if expectedPayloadSHA == "" || actualPayloadSHA != expectedPayloadSHA {
		rep.Error = fmt.Sprintf("embedded payload SHA-384 mismatch (expected=%q actual=%q)", expectedPayloadSHA, actualPayloadSHA)
		return rep, errors.New(rep.Error)
	}

	rawPub, err := base64.StdEncoding.DecodeString(rep.PubKeyB64)
	if err != nil || len(rawPub) != ed25519.PublicKeySize {
		rep.Error = "invalid pinned Ed25519 public key"
		return rep, errors.New(rep.Error)
	}
	pubKey := ed25519.PublicKey(rawPub)

	wantPaths := map[string][]byte{
		"python/caustic/data/release_signing_ed25519.pub": nil,
		"python/caustic/data/store_catalog.json":          nil,
		"python/caustic/data/store_catalog.json.sig":      nil,
		"python/caustic/data/update_channel.json":         nil,
		"python/caustic/data/update_channel.json.sig":     nil,
	}

	gzr, err := gzip.NewReader(bytes.NewReader(embeddedPayload))
	if err != nil {
		rep.Error = fmt.Sprintf("payload gzip error: %v", err)
		return rep, err
	}
	defer gzr.Close()

	tr := tar.NewReader(gzr)
	for {
		hdr, err := tr.Next()
		if err == io.EOF {
			break
		}
		if err != nil {
			rep.Error = fmt.Sprintf("payload tar error: %v", err)
			return rep, err
		}
		clean := filepath.ToSlash(filepath.Clean(hdr.Name))
		clean = strings.TrimPrefix(clean, "./")
		if _, wanted := wantPaths[clean]; wanted {
			if hdr.Size > maxTarFile || hdr.Size < 0 {
				rep.Error = fmt.Sprintf("unexpected size for %s", clean)
				return rep, errors.New(rep.Error)
			}
			b, err := io.ReadAll(io.LimitReader(tr, maxTarFile))
			if err != nil {
				rep.Error = fmt.Sprintf("read error for %s: %v", clean, err)
				return rep, err
			}
			wantPaths[clean] = b
		}
	}

	if pubInPayload := wantPaths["python/caustic/data/release_signing_ed25519.pub"]; pubInPayload != nil {
		if strings.TrimSpace(string(pubInPayload)) != rep.PubKeyB64 {
			rep.Error = "pinned public key does not match payload release_signing_ed25519.pub"
			return rep, errors.New(rep.Error)
		}
	}

	storeJSON := wantPaths["python/caustic/data/store_catalog.json"]
	storeSig := wantPaths["python/caustic/data/store_catalog.json.sig"]
	if len(storeJSON) == 0 || len(storeSig) == 0 {
		rep.Error = "missing store_catalog.json or store_catalog.json.sig in embedded payload"
		return rep, errors.New(rep.Error)
	}
	if err := verifyDetachedSig(pubKey, "store_catalog.json", storeJSON, storeSig); err != nil {
		rep.Error = err.Error()
		return rep, err
	}
	rep.StoreCatalogVerified = true

	updJSON := wantPaths["python/caustic/data/update_channel.json"]
	updSig := wantPaths["python/caustic/data/update_channel.json.sig"]
	if len(updJSON) == 0 || len(updSig) == 0 {
		rep.Error = "missing update_channel.json or update_channel.json.sig in embedded payload"
		return rep, errors.New(rep.Error)
	}
	if err := verifyDetachedSig(pubKey, "update_channel.json", updJSON, updSig); err != nil {
		rep.Error = err.Error()
		return rep, err
	}
	rep.UpdateChannelVerified = true
	rep.OK = true
	return rep, nil
}

func hermeticCacheRoot() string {
	prefix := payloadSHA384
	if len(prefix) > 16 {
		prefix = prefix[:16]
	}
	base := strings.TrimSpace(os.Getenv("XDG_CACHE_HOME"))
	if base == "" {
		if home := strings.TrimSpace(os.Getenv("HOME")); home != "" {
			base = filepath.Join(home, ".cache")
		}
	}
	if base == "" {
		return filepath.Join(fmt.Sprintf("/tmp/gem-hermetic-%d", os.Getuid()), prefix)
	}
	return filepath.Join(base, "gem-hermetic", prefix)
}

func safeJoin(root string, rel string) (string, error) {
	cleaned := filepath.Clean(rel)
	if cleaned == "." || cleaned == "" {
		return root, nil
	}
	if filepath.IsAbs(cleaned) || strings.HasPrefix(cleaned, ".."+string(os.PathSeparator)) || cleaned == ".." {
		return "", fmt.Errorf("unsafe tar path: %q", rel)
	}
	target := filepath.Join(root, cleaned)
	absRoot, err := filepath.Abs(root)
	if err != nil {
		return "", err
	}
	absTarget, err := filepath.Abs(target)
	if err != nil {
		return "", err
	}
	if absTarget != absRoot && !strings.HasPrefix(absTarget, absRoot+string(os.PathSeparator)) {
		return "", fmt.Errorf("tar path escape blocked: %q", rel)
	}
	return absTarget, nil
}

func extractPayloadTo(dest string) error {
	if err := os.MkdirAll(dest, 0o755); err != nil {
		return err
	}
	gzr, err := gzip.NewReader(bytes.NewReader(embeddedPayload))
	if err != nil {
		return err
	}
	defer gzr.Close()

	tr := tar.NewReader(gzr)
	for {
		hdr, err := tr.Next()
		if err == io.EOF {
			break
		}
		if err != nil {
			return err
		}
		target, err := safeJoin(dest, hdr.Name)
		if err != nil {
			return err
		}
		mode := os.FileMode(hdr.Mode & 0o777)
		switch hdr.Typeflag {
		case tar.TypeDir:
			if mode == 0 {
				mode = 0o755
			}
			if err := os.MkdirAll(target, mode|0o700); err != nil {
				return err
			}
		case tar.TypeReg, tar.TypeRegA:
			if err := os.MkdirAll(filepath.Dir(target), 0o755); err != nil {
				return err
			}
			if mode == 0 {
				mode = 0o644
			}
			f, err := os.OpenFile(target, os.O_CREATE|os.O_WRONLY|os.O_TRUNC, mode)
			if err != nil {
				return err
			}
			if _, err := io.Copy(f, io.LimitReader(tr, maxTarFile)); err != nil {
				_ = f.Close()
				return err
			}
			if err := f.Close(); err != nil {
				return err
			}
			_ = os.Chmod(target, mode)
		case tar.TypeSymlink:
			if err := os.MkdirAll(filepath.Dir(target), 0o755); err != nil {
				return err
			}
			if strings.ContainsRune(hdr.Linkname, 0) {
				return errors.New("invalid NUL in symlink target")
			}
			_ = os.Remove(target)
			if err := os.Symlink(hdr.Linkname, target); err != nil {
				return err
			}
		}
	}
	return nil
}

func ensureExtracted() (string, error) {
	cacheDir := hermeticCacheRoot()
	sealPath := filepath.Join(cacheDir, ".sealed.sha384")
	if data, err := os.ReadFile(sealPath); err == nil {
		if strings.EqualFold(strings.TrimSpace(string(data)), strings.TrimSpace(payloadSHA384)) {
			if _, err := os.Stat(filepath.Join(cacheDir, "python", "caustic", "__init__.py")); err == nil {
				return cacheDir, nil
			}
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
	if err := extractPayloadTo(tmpDir); err != nil {
		_ = os.RemoveAll(tmpDir)
		return "", err
	}
	if err := os.WriteFile(filepath.Join(tmpDir, ".sealed.sha384"), []byte(payloadSHA384+"\n"), 0o644); err != nil {
		_ = os.RemoveAll(tmpDir)
		return "", err
	}
	if err := os.Rename(tmpDir, cacheDir); err != nil {
		_ = os.RemoveAll(tmpDir)
		if data, rerr := os.ReadFile(sealPath); rerr == nil && strings.EqualFold(strings.TrimSpace(string(data)), strings.TrimSpace(payloadSHA384)) {
			return cacheDir, nil
		}
		return "", err
	}
	return cacheDir, nil
}

func findPython3() (string, error) {
	if p, err := exec.LookPath("python3"); err == nil {
		return p, nil
	}
	for _, cand := range []string{"/usr/bin/python3", "/usr/local/bin/python3"} {
		if st, err := os.Stat(cand); err == nil && !st.IsDir() {
			return cand, nil
		}
	}
	return "", errors.New("python3 runtime not found on PATH or /usr/bin/python3")
}

func resolveModuleName() string {
	if launcherRole == "store" || strings.Contains(filepath.Base(os.Args[0]), "gem-store") {
		return "caustic.gem_store_launcher"
	}
	return "caustic.cli"
}

func main() {
	rep, err := verifyEmbeddedRelease()
	if len(os.Args) > 1 && os.Args[1] == "--verify-release" {
		enc, _ := json.MarshalIndent(rep, "", "  ")
		if err != nil {
			fmt.Fprintln(os.Stderr, string(enc))
			os.Exit(2)
		}
		fmt.Println(string(enc))
		return
	}
	if err != nil {
		fmt.Fprintf(os.Stderr, "gem-hermetic security verification failed: %v\n", err)
		os.Exit(2)
	}

	cacheDir, err := ensureExtracted()
	if err != nil {
		fmt.Fprintf(os.Stderr, "gem-hermetic extraction failed: %v\n", err)
		os.Exit(2)
	}

	pythonExe, err := findPython3()
	if err != nil {
		fmt.Fprintf(os.Stderr, "gem-hermetic runtime error: %v\n", err)
		os.Exit(2)
	}

	pyRoot := filepath.Join(cacheDir, "python")
	if prev := strings.TrimSpace(os.Getenv("PYTHONPATH")); prev != "" {
		_ = os.Setenv("PYTHONPATH", pyRoot+string(os.PathListSeparator)+prev)
	} else {
		_ = os.Setenv("PYTHONPATH", pyRoot)
	}
	_ = os.Setenv("ZOE_C99_DIR", filepath.Join(cacheDir, "native", "c99"))
	_ = os.Setenv("GEM_HERMETIC", "1")
	_ = os.Setenv("GEM_HERMETIC_ROOT", cacheDir)

	modName := resolveModuleName()
	execArgv := append([]string{pythonExe, "-m", modName}, os.Args[1:]...)
	if err := syscall.Exec(pythonExe, execArgv, os.Environ()); err != nil {
		fmt.Fprintf(os.Stderr, "gem-hermetic exec error: %v\n", err)
		os.Exit(2)
	}
}
