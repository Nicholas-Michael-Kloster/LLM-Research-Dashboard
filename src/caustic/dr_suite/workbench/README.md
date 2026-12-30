# Digital Research GEM Static Reverse-Engineering Workbench

Static 16-bit x86 disassembly, unpacking, overlay splitting, and binary file-format decoding tools for the Digital Research GEM corpus under `/media/cowboy/research/GEM/`.

No acquired DOS/GEM binary is executed natively. Dynamic work is restricted strictly to bounded Unicorn 16-bit emulation of self-extracting loader stubs terminating at the entry far jump (`0xEA`).

## Tools (`tools/`)

| Script | Purpose | Example Invocation |
| :--- | :--- | :--- |
| `gem_corpus_extract.py` | Safe read-only ZIP extraction, SHA-256/SHA-384 manifest, and `3inch` vs `5inch` diff | `/home/cowboy/security-tools/bin/python3 tools/gem_corpus_extract.py` |
| `unpack_gemapp.py` | Unicorn 16-bit unpacker for raw and MZ `0xfff0:0x100` DRI `MEMORY$` binaries | `/home/cowboy/security-tools/bin/python3 tools/unpack_gemapp.py SRC OUTDIR` |
| `fontware_unpack.py` | Bitstream `0x7e63` 12-bit LE LZW (`clear=256`, `start=257`) + Stage-2 `MEMORY$` unpacker | `/home/cowboy/security-tools/bin/python3 tools/fontware_unpack.py DIR --out OUTDIR` |
| `gemovl.py` | Phoenix `Plink86` / `Plink86-Plus` overlay splitter and CodeView `NB00` detector | `/home/cowboy/security-tools/bin/python3 tools/gemovl.py APP OUTDIR` |
| `gem_batch_re.py` | Unified `ablation` + MZ/driver/serial audit, GEM 1.1 vs 3.1 kernel diff, RCS genealogy | `/home/cowboy/security-tools/bin/python3 tools/gem_batch_re.py [--refresh]` |
| `gem_ptk_audit.py` | Official PTK 1.1 (1985) vs GEM/3 PTK 3.1 (1989) ABI extractor and C source audit | `/home/cowboy/security-tools/bin/python3 tools/gem_ptk_audit.py` |
| `formats/decode_all.py` | Batch decoder across 14 binary/config format families (`.GEM`, GDOS fonts, `.IMG`, `.PAT`, `.ICN`, `.RSC`, `.BCO`, `.BEZ`, `.CSD`, `.GRF`, `.MAP`, `.WKS`, `.WCH`, `.WID`, `.GWD`, `.STL`, `.DOC`) | `/home/cowboy/security-tools/bin/python3 tools/formats/decode_all.py` |
| `gemmz.py`, `gemdis.py`, `gemroots.py`, `gemtrap.py`, `gemtrap2.py`, `gemrsc.py`, `gemanno.py`, `gemflow.py`, `gemcfg.py`, `gemc.py`, `gemlift.py` | Core 16-bit MZ loader, recursive-descent disassembler, PC GEM AES/VDI/DOS trap lifter (synced to official DRI PTK 1.1/3.1 bindings), `.RSC` parser (`ICONBLK`/`BITBLK`), and structured C lifter | `/home/cowboy/security-tools/bin/python3 tools/gemrsc.py FILE.RSC OUTDIR` |

## Verification

```bash
/home/cowboy/security-tools/bin/python3 -m pytest -v /media/cowboy/research/GEM/workbench/tools/tests/test_dri_gem_corpus.py
sha256sum -c /media/cowboy/research/GEM/analysis/dri-gem-corpus/SHA256SUMS.source_zips
sha384sum -c /media/cowboy/research/GEM/analysis/dri-gem-corpus/SHA384SUMS.dri-gem
```
