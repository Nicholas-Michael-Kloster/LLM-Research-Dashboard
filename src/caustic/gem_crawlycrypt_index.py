"""Crawly Crypt 16-Manual Atari ST / GEM Clean-Room Technical Digest & KnowledgeSet FTS5 Index.

Provides deterministic, 0-cloud-token local indexing and BM25 search over structured
clean-room hardware, ABI, file-format, and verified errata digests covering all 16
manuals of the Crawly Crypt Atari ST / GEM reference corpus:
  argv, blit, cmdments, dsktpinf, errata1, gdos, gemdos, os,
  pexec, progem, unixmode, xhdi_110, 68k_book, 68k_crib, alw2, mc68ktu2.

All entries contain original clean-room engineering summaries, exact hardware
registers, opcodes, chapter indexes, and verified archive/manual errata with zero
verbatim copyrighted book passages and zero U+2014 em dashes.

Foundational Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping

from .gem_unified_spine import (
    DEFAULT_SPINE_DIR,
    KnowledgeSetIndex,
    canonical_sha384_hex,
)

CRAWLYCRYPT_INDEX_CONTRACT: str = "gem-crawlycrypt-16manual-index/v1.0"
CRAWLYCRYPT_KNOWLEDGESET_SOURCE: str = "crawlycrypt_atari_gem_ref"
DEFAULT_KNOWLEDGESET_DB: Path = DEFAULT_SPINE_DIR / "knowledgeset.sqlite"

CONSTITUTIONAL_INVARIANTS: dict[str, Any] = {
    "advisory_only": True,
    "clinical_action_authorized": False,
    "cure_claim": False,
    "wet_lab_validation_required": True,
    "sentience_claimed": False,
    "zoe_clone_claimed": False,
    "l5_agi_qualified": False,
}

# ---------------------------------------------------------------------------
# 16 Clean-Room Technical Reference Digests (Zero Verbatim Book Prose)
# ---------------------------------------------------------------------------

CRAWLYCRYPT_MANUAL_DIGESTS: tuple[dict[str, Any], ...] = (
    {
        "doc_id": "crawlycrypt:argv",
        "manual_slug": "argv",
        "title": "Atari Extended Argument Passing Specification (ARGV= Protocol)",
        "author_year": "Atari Corp. (1990)",
        "subsystems": ("gemdos", "pexec", "shell", "cli"),
        "key_constants": {
            "BASEPAGE_ENV_OFFSET": "0x2C (p_env pointer to NUL-NUL terminated environment block)",
            "BASEPAGE_CMDLIN_OFFSET": "0x80 (p_cmdlin[0] length byte, p_cmdlin[1..127] command bytes)",
            "LEGACY_CMDLIN_MAX": "124 usable bytes in GEMDOS BASEPAGE p_cmdlin",
            "ARGV_LEN_SENTINEL": "0x7F (127) in p_cmdlin[0] validates ARGV= handoff from parent shell",
            "ARGV_ENV_MARKER": "ARGV= placed as final environment key, followed by NUL-separated argv[0..n] and double-NUL",
            "ARGV_EMPTY_ARG_EXT": "ARGV=NULL:<hex_indices> encodes empty-string arguments without premature NUL-NUL termination",
        },
        "chapter_index": (
            "1. Legacy 124-Byte GEMDOS Command-Line Constraint",
            "2. Environment Block Layout and ARGV= Final-Key Rule",
            "3. Mandatory 0x7F Length-Byte Validation Handshake",
            "4. Extended Empty-Argument Encoding via ARGV=NULL:",
            "5. Parent Shell Construction and Child CRT Decoding",
        ),
        "known_errata_and_quirks": (
            "Stale ARGV= hazard: child startup code must check BOTH p_cmdlin[0] == 0x7F AND ARGV= in p_env, because legacy shells pass normal <125-byte lines while leaving inherited ARGV= tails in p_env.",
            "Empty-argument truncation: raw NUL-NUL terminates argv scanning early unless the parent encodes empty slots via ARGV=NULL:<hex_indices>.",
            "Final-variable placement: any environment variable placed after ARGV= is misread as an argv[] token.",
        ),
        "digest_body": (
            "Defines Atari's backward-compatible extended argument protocol overcoming the 124-byte "
            "GEMDOS BASEPAGE command-line cap. A parent shell appends ARGV= as the last entry of p_env, "
            "places NUL-terminated argv[0..argc-1] followed by a terminating double-NUL, and writes 0x7F "
            "into p_cmdlin[0]. Extended ARGV=NULL:<hex> preserves empty arguments cleanly across shells "
            "and C runtimes without colliding with legacy TOS utilities."
        ),
    },
    {
        "doc_id": "crawlycrypt:blit",
        "manual_slug": "blit",
        "title": "Atari ST BLiTTER Hardware Manual ($FF8A00..$FF8A3D)",
        "author_year": "Atari Corp. (1987)",
        "subsystems": ("blitter", "hardware", "vdi", "rtl"),
        "key_constants": {
            "HALFTONE_RAM": "$FF8A00..$FF8A1E (16 x 16-bit halftone pattern words)",
            "SRC_X_INC": "$FF8A20 (signed 16-bit even byte increment between source words)",
            "SRC_Y_INC": "$FF8A22 (signed 16-bit even byte increment at end of source scanline)",
            "SRC_ADDR": "$FF8A24 (24-bit even-aligned source address pointer)",
            "ENDMASK1_2_3": "$FF8A28, $FF8A2A, $FF8A2C (left, middle, and right 16-bit destination write masks)",
            "DST_X_INC": "$FF8A2E (signed 16-bit even byte increment between destination words)",
            "DST_Y_INC": "$FF8A30 (signed 16-bit even byte increment at end of destination scanline)",
            "DST_ADDR": "$FF8A32 (24-bit even-aligned destination address pointer)",
            "X_COUNT": "$FF8A36 (words per scanline; 0 wraps to 65536 words)",
            "Y_COUNT": "$FF8A38 (scanlines to transfer; 0 halts immediately)",
            "HOP": "$FF8A3A (bits 1..0: 0=all-1s, 1=Halftone, 2=Source, 3=Source AND Halftone)",
            "OP": "$FF8A3B (bits 3..0: 16 boolean logic raster ops 0x0..0xF over S and D)",
            "LINE_NUM_CTRL": "$FF8A3C (bit 7 BUSY, bit 6 HOG, bit 5 SMUDGE, bits 3..0 LINE_NUM)",
            "SKEW_CTRL": "$FF8A3D (bit 7 FXSR, bit 6 NFSR, bits 3..0 SKEW 0..15 right-shift)",
            "SHARED_BUS_BURST": "64 bus cycles BLiTTER / 64 bus cycles CPU when HOG=0",
        },
        "chapter_index": (
            "1. BLiTTER Bus Master Architecture and Register File ($FF8A00..$FF8A3D)",
            "2. 16x16 Halftone RAM, LINE_NUM Counter, and SMUDGE Indexing",
            "3. HOP (4 Halftone Operations) and OP (16 Logical Raster Ops) Truth Tables",
            "4. Barrel Shifter Pipeline: SKEW (0..15), FXSR (Force Extra Source Read), and NFSR (No Final Source Read)",
            "5. Bus Arbitration: HOG Exclusive Mode vs. 64-Cycle Shared Mode Restart Loop",
            "6. Z3 Lockstep Formal Verification Target (native/rtl_atari_blitter/)",
        ),
        "known_errata_and_quirks": (
            "NFSR-forces-RMW quirk: setting NFSR (bit 6 of $FF8A3D) suppresses the final source read on the last word of a scanline and flushes residual pipeline bits, forcing a destination Read-Modify-Write cycle whenever ENDMASK3 != $FFFF or OP depends on destination bits.",
            "Zero-count asymmetry: X_COUNT == 0 executes 65536 words per line, whereas Y_COUNT == 0 completes immediately with zero bus writes.",
            "Shared-mode restart loop: when HOG=0 (64-cycle shared mode), software must poll and restart BUSY (bit 7 of $FF8A3C) via TAS/BSET loop so CPU interrupts service between bursts cleanly.",
            "Even-alignment masking: hardware ignores bit 0 of SRC_ADDR, DST_ADDR, and all four X/Y increment registers.",
        ),
        "digest_body": (
            "Specifies the Atari ST/Mega/STE Bit-Block Transfer Processor mapped at $FF8A00..$FF8A3D. "
            "Combines 16x16 Halftone RAM, 3 endmasks, 4 HOP modes, 16 OP boolean raster functions, and "
            "a 32-bit barrel shifter controlled by SKEW, FXSR (Force Extra Source Read), and NFSR "
            "(No Final Source Read). Supports exclusive HOG transfers or 64-cycle interleaved bus sharing "
            "and serves as the hardware spec for native/rtl_atari_blitter/ Z3 lockstep verification."
        ),
    },
    {
        "doc_id": "crawlycrypt:cmdments",
        "manual_slug": "cmdments",
        "title": "Atari ST Programming Commandments & TOS Compatibility Rules",
        "author_year": "Atari Corp. (1989)",
        "subsystems": ("tos", "gem", "compatibility", "xbra", "abi"),
        "key_constants": {
            "SYSBASE_VAR": "$0004F2 (_sysbase OSHEADER pointer; TOS version at offset +2)",
            "COOKIES_VAR": "$0005A0 (_p_cookies Cookie Jar pointer on TOS >= 1.06)",
            "XBRA_MAGIC": "0x58425241 ('XBRA') 12-byte vector header: magic[4], app_id[4], old_vec[4]",
            "TRAP_REG_ABI": "d0-d2 and a0-a2 clobbered by TOS traps; d3-d7 and a3-a6 preserved",
            "CLEAN_32BIT_ADDR": "Upper 8 address bits must remain zero for 68020/68030 TT030/Falcon030 compatibility",
        },
        "chapter_index": (
            "1. Resolution, Screen-Base, and ROM-Address Independence",
            "2. Safe Vector Interception via the XBRA Protocol",
            "3. Hardware Feature Discovery with the System Cookie Jar (_p_cookies)",
            "4. 32-Bit Clean Pointers and Multi-Model CPU Compatibility (68000..68030)",
            "5. AES/VDI Redraw Discipline, wind_update Locking, and Mshrink Memory Hygiene",
        ),
        "known_errata_and_quirks": (
            "Hardcoding $78000 screen RAM or fixed ROM jump addresses fails across Mega ST, STE, TT030, Falcon030, and localized TOS builds; query Physbase()/Logbase() and _sysbase instead.",
            "Direct Line-A ($A000) calls break on high-color and VDI-accelerated displays; use standard VDI calls and vq_extnd.",
            "Hooking exception vectors without a 12-byte XBRA header prevents clean unlinking and collides with resident drivers.",
        ),
        "digest_body": (
            "Codifies Atari's official forward-compatibility rules so TOS applications survive across "
            "ST, Mega, STE, TT030, Falcon030, and multitasking AES environments. Enforces XBRA vector "
            "headers, _p_cookies feature probing, 32-bit clean pointers, Mshrink startup hygiene, "
            "wind_update redraw locking, and strict avoidance of undocumented ROM addresses and Line-A."
        ),
    },
    {
        "doc_id": "crawlycrypt:dsktpinf",
        "manual_slug": "dsktpinf",
        "title": "DESKTOP.INF & NEWDESK.INF Configuration Format Specification",
        "author_year": "Atari Corp. (1988-1992)",
        "subsystems": ("desktop", "aes", "shell", "config"),
        "key_constants": {
            "REC_ENV_E": "#E <view_sort> <res_dclick> ... (environment, resolution, and double-click rate)",
            "REC_WINDOW_W": "#W <hscroll> <vscroll> <x> <y> <w> <h> <flags> <path>@ (open desktop window)",
            "REC_DRIVE_M": "#M <x> <y> <icon> <ff> <drive> <label>@ @ (mounted drive icon)",
            "REC_TRASH_T": "#T <x> <y> <icon> <ff> <label>@ @ (trash icon placement)",
            "REC_APP_GEM": "#G (GEM application association)",
            "REC_APP_TOS": "#F (TOS application association)",
            "REC_APP_TTP": "#P (TOS-Takes-Parameters .TTP association)",
            "REC_APP_DIR": "#D (data/folder icon and viewer association)",
            "REC_APP_GTP": "#Y (GEM-Takes-Parameters .GTP in NEWDESK.INF)",
            "DCLICK_NIBBLE_QUIRK": "#E double-click 3-bit value: documented 0..4, real archives emit 5..7",
        },
        "chapter_index": (
            "1. Record Prefix Grammar (#a, #b, #c, #d, #E, #W, #M, #T)",
            "2. Application & Document Registration Records (#F, #D, #G, #P, #Y)",
            "3. Bottom-Up Reverse-Order Wildcard Matching Semantics",
            "4. TOS 1.x DESKTOP.INF Size Limits vs. TOS 2.x/3.x/4.x NEWDESK.INF",
        ),
        "known_errata_and_quirks": (
            "DESKTOP.INF #E dclick 5..7 quirk: the #E environment line encodes double-click speed in a 3-bit field; manuals document 0..4 while real-world archives emit values 5..7 that parsers must clamp cleanly to 0..4 for evnt_dclick.",
            "Reverse-order #F/#D/#G/#P matching: TOS scans file-association entries from bottom to top, so specific extension rules must follow catch-all *.* patterns.",
            "TOS 1.0/1.02 enforces a 4096-byte DESKTOP.INF buffer ceiling and silently truncates trailing records.",
        ),
        "digest_body": (
            "Documents the plain-text record grammar of Atari TOS DESKTOP.INF and NEWDESK.INF files. "
            "Covers #E environment/resolution/double-click settings, #W window geometries, #M/#T desktop "
            "icons, and #F/#D/#G/#P/#Y application-extension associations evaluated strictly in "
            "reverse (bottom-up) order."
        ),
    },
    {
        "doc_id": "crawlycrypt:errata1",
        "manual_slug": "errata1",
        "title": "The Atari Compendium Errata #1 (Verified ABI & Documentation Fixes)",
        "author_year": "Scott Sanders / SDS (1994)",
        "subsystems": ("aes", "vdi", "gemdos", "bios", "xbios", "errata"),
        "key_constants": {
            "PEXEC_MODE_6": "Pexec(6, 0L, basepage, 0L) just-go and free memory on TOS >= 1.04 (distinct from mode 4)",
            "EVNT_BCLICK_NEGATE": "0x0100 bit in evnt_multi/evnt_button bclicks enables negated multi-button OR matching",
            "OBJC_MAX_DEPTH": "MAX_DEPTH = 8 maximum tree recursion depth in objc_draw/objc_find",
            "DTA_STRUCT_SIZE": "44 bytes (21 reserved, 1 attr, 2 time, 2 date, 4 length, 14 filename)",
            "COOKIE_FSMC": "'FSMC' (0x46534D43) cookie pointing to GDOS sub-type ('_FSM', '_SPD', '_FNT')",
            "APPL_GETINFO_OP": "AES opcode 130 (appl_getinfo), probed via appl_find('?AGI') or AES >= 4.0",
        },
        "chapter_index": (
            "1. GEMDOS Errata (Pexec 4/6 pointer slots, Malloc 20-block limit, DTA fields, Fforce)",
            "2. BIOS & XBIOS Errata (Supexec, Mediach, Blitmode, Bconmap)",
            "3. AES Errata (evnt_multi 0x0100, wind_get/wind_set, shel_write, rsrc_load, MAX_DEPTH)",
            "4. VDI & GDOS Errata (v_opnvwk/vq_extnd work_out offsets, FSMC cookie fields)",
            "5. Hardware Register and System Variable Typo Corrections",
        ),
        "known_errata_and_quirks": (
            "Confirms Pexec(4) and Pexec(6) take the basepage pointer in slot ptr2 (arg2) with 0L in arg1 and arg3, and distinguishes mode 6 automatic memory release from mode 4.",
            "Corrects evnt_multi 0x0100 negated button-click bitmask behavior for simultaneous left/right mouse chord detection.",
            "Corrects VDI vqt_extent / work_out array indices and clarifies FSMC cookie sub-signatures ('_FSM', '_SPD', '_FNT').",
        ),
        "digest_body": (
            "Consolidates official Compendium Errata #1 corrections across GEMDOS, BIOS, XBIOS, AES, "
            "VDI, GDOS, and Atari hardware registers. Resolves critical ABI discrepancies including "
            "Pexec(4)/Pexec(6) argument ordering, evnt_multi 0x0100 button negation, objc_draw MAX_DEPTH=8, "
            "44-byte DTA offsets, and FSMC outline-font cookie identification."
        ),
    },
    {
        "doc_id": "crawlycrypt:gdos",
        "manual_slug": "gdos",
        "title": "Atari GDOS, FontGDOS, FSMGDOS & SpeedoGDOS Reference",
        "author_year": "Atari Corp. (1986-1992)",
        "subsystems": ("vdi", "gdos", "fonts", "printing", "metafile"),
        "key_constants": {
            "VDI_TRAP_NUM": "Trap #2: d0 = 0x73 (115) executes VDI call; d0 = -2 (0xFFFFFFFE) probes GDOS presence",
            "GDOS_NOT_PRESENT": "d0 == -2 (0xFFFFFFFE) unchanged indicates no GDOS is installed",
            "FSMC_COOKIE": "'FSMC' (0x46534D43) -> '_FSM' (FSMGDOS), '_SPD' (SpeedoGDOS), '_FNT' (FontGDOS)",
            "ASSIGN_SYS_IDS": "1..10 Screen, 11..20 Plotter, 21..30 Printer, 31..40 Metafile, 41..50 Camera, 51..60 Tablet",
            "VST_LOAD_FONTS": "VDI opcode 119 (vst_load_fonts) / opcode 120 (vst_unload_fonts)",
            "V_OPNWK_V_OPNVWK": "VDI opcode 1 (v_opnwk physical) / opcode 100 (v_opnvwk virtual screen)",
        },
        "chapter_index": (
            "1. GDOS Architecture and Trap #2 Interception (vq_gdos d0 = -2)",
            "2. ASSIGN.SYS Grammar (Device ID Ranges 1..60, Resident 'r' vs. Load-on-Open 'p')",
            "3. Loadable Bitmap Fonts (.FNT), vst_load_fonts, and vqt_name",
            "4. Outline Font Engines (FSMGDOS, SpeedoGDOS) and the FSMC Cookie",
            "5. Physical Workstations for Printers, Plotters, and GEM Metafiles (.GEM)",
        ),
        "known_errata_and_quirks": (
            "Calling vst_load_fonts without verifying vq_gdos() (Trap #2, d0=-2) returns zero extra fonts on stock ROM TOS.",
            "Checking only the 'FSMC' cookie misses classic GDOS 1.1/1.2 installations, which respond to Trap #2 d0=-2 without registering FSMC.",
            "ASSIGN.SYS path syntax and resident ('r') vs dynamic ('p') driver prefixes differ subtly between GDOS 1.1 and SpeedoGDOS.",
        ),
        "digest_body": (
            "Describes the Graphics Device Operating System (GDOS) extension layer hooking Trap #2 "
            "for loadable VDI device drivers and scalable or bitmap fonts. Covers the Trap #2 d0=-2 "
            "presence probe, FSMC cookie identification ('_FSM', '_SPD', '_FNT'), ASSIGN.SYS device ID "
            "ranges (1..60), and physical workstation lifecycles for printers and .GEM metafiles."
        ),
    },
    {
        "doc_id": "crawlycrypt:gemdos",
        "manual_slug": "gemdos",
        "title": "GEMDOS Programmer's Reference Manual (gemdos.man)",
        "author_year": "Digital Research / Atari Corp. (1985-1988)",
        "subsystems": ("gemdos", "filesystem", "memory", "process", "abi"),
        "key_constants": {
            "GEMDOS_TRAP": "Trap #1 (16-bit opcode at top of stack; signed 32-bit return in d0)",
            "OPCODE_RANGE": "0x00 (Pterm0) .. 0x57 (Fdatime)",
            "MALLOC_20_CAP": "TOS 1.0/1.02 limits each process to ~20 concurrent Malloc blocks (resolved in TOS 1.04)",
            "MEM_OPCODES": "0x48 Malloc, 0x49 Mfree, 0x4A Mshrink",
            "PROC_OPCODES": "0x00 Pterm0, 0x31 Ptermres, 0x4B Pexec, 0x4C Pterm",
            "FILE_OPCODES": "0x3C Fcreate, 0x3D Fopen, 0x3E Fclose, 0x3F Fread, 0x40 Fwrite, 0x45 Fdup, 0x46 Fforce",
            "SEARCH_OPCODES": "0x1A Fsetdta, 0x4E Fsfirst, 0x4F Fsnext (44-byte DTA)",
            "BASEPAGE_BYTES": "256 bytes (0x100) per process descriptor",
        },
        "chapter_index": (
            "1. Trap #1 Calling Convention and Negative GEMDOS Error Codes (-1..-67)",
            "2. Console I/O and Standard Handle Redirection (0x01..0x0B, Fdup/Fforce)",
            "3. Filesystem, Directory, and DTA Search Calls (0x0E..0x4F, 0x56..0x57)",
            "4. Memory Allocation (Malloc, Mfree, Mshrink) and TPA Management",
            "5. Process Control (Pterm0, Ptermres, Pexec 0x4B, Pterm 0x4C)",
        ),
        "known_errata_and_quirks": (
            "gemdos.man Pexec(4) ptr2 erratum: gemdos.man misdocuments the pointer slot for Pexec(4) (just-go); real TOS requires Pexec(4, 0L, basepage_ptr, 0L) with basepage_ptr in ptr2 and NULLs in ptr1 and ptr3.",
            "TOS 1.0/1.02 20-block Malloc ceiling: exceeding ~20 active Malloc allocations exhausts the internal OS memory descriptor table; production runtimes must sub-allocate from pooled blocks.",
            "Standard handle redirection via Fforce must preserve original handles with Fdup and restore them before exit to avoid leaking system file slots.",
        ),
        "digest_body": (
            "Primary reference for GEMDOS Trap #1 system calls (opcodes 0x00..0x57) covering file I/O, "
            "FAT directory traversal via 44-byte DTA, handle redirection (Fdup/Fforce), memory arena "
            "management (Malloc/Mfree/Mshrink), and process spawning via Pexec (0x4B). Documents the "
            "TOS 1.0/1.02 20-block Malloc cap and corrects the gemdos.man Pexec(4) ptr2 parameter erratum."
        ),
    },
    {
        "doc_id": "crawlycrypt:os",
        "manual_slug": "os",
        "title": "Atari ST OS Architecture, BIOS/XBIOS, System Variables & I/O Map",
        "author_year": "Atari Corp. (1985-1992)",
        "subsystems": ("bios", "xbios", "hardware", "sysvars", "vectors", "tos"),
        "key_constants": {
            "BIOS_TRAP": "Trap #13 (opcodes 0..11: Getmpb, Bconstat, Bconin, Bconout, Rwabs, Setexc, Tickcal, Getbpb, Bcostat, Mediach, Drvmap, Kbshift)",
            "XBIOS_TRAP": "Trap #14 (opcodes 0..64+: Physbase=2, Logbase=3, Getrez=4, Setscreen=5, Supexec=38, Blitmode=64)",
            "SYSVARS_WINDOW": "$000400..$0005B4 (etv_timer $400, etv_critic $404, etv_term $408, phystop $42E, _hz_200 $4BA, _sysbase $4F2, _p_cookies $5A0)",
            "HW_IO_WINDOW": "$FF8000..$FFFFFE (MMU $FF8001, Shifter $FF8200, DMA $FF8604, PSG $FF8800, BLiTTER $FF8A00, MFP 68901 $FFFA00, ACIA $FFFC00)",
            "SAVPTR_VAR": "$0004A2 (BIOS/XBIOS internal register-save stack pointer; non-reentrant under TOS 1.x)",
            "XBRA_HEADER": "12-byte hook prefix: 'XBRA', 4-byte ID, 4-byte prior vector",
        },
        "chapter_index": (
            "1. TOS Layered Stack (Hardware -> BIOS -> XBIOS -> GEMDOS -> VDI -> AES)",
            "2. System Variables ($000400..$0005B4) and Cookie Jar Discovery (_p_cookies)",
            "3. BIOS (Trap #13) and XBIOS (Trap #14) Dispatch Tables",
            "4. Memory-Mapped I/O Space ($FF8000..$FFFFFE): Shifter, MFP, PSG, DMA, ACIA, BLiTTER",
            "5. Exception Vectors, Critical Error (etv_critic), and Termination (etv_term) Hooks",
        ),
        "known_errata_and_quirks": (
            "User-mode accesses to system variables ($400..$5B4) or hardware I/O ($FF8000+) trigger a Bus Error (Vector 2); enter Supervisor mode via Supexec (XBIOS 38) or Super (GEMDOS 0x20).",
            "BIOS/XBIOS traps are not re-entrant on TOS 1.x because they share a fixed register-save buffer pointed to by savptr ($4A2).",
            "Always test _p_cookies ($5A0) for NULL before scanning, because TOS < 1.06 boots without a pre-allocated cookie jar.",
        ),
        "digest_body": (
            "Maps the Atari ST operating system layers below GEM: BIOS (Trap #13), XBIOS (Trap #14), "
            "protected low-memory system variables ($000400..$0005B4), the Cookie Jar (_p_cookies), "
            "and memory-mapped I/O peripherals ($FF8000..$FFFFFE) including Shifter, MFP 68901, YM2149 "
            "PSG, ACIA, DMA/FDC, and BLiTTER."
        ),
    },
    {
        "doc_id": "crawlycrypt:pexec",
        "manual_slug": "pexec",
        "title": "Atari Pexec Cookbook, DRI 0x601A & MWC l.out Executable Loader Guide",
        "author_year": "Allan Pratt / Atari Corp. (1988-1990)",
        "subsystems": ("gemdos", "pexec", "loader", "binaries", "basepage"),
        "key_constants": {
            "DRI_PRG_MAGIC": "0x601A (28-byte header: branch, tlen, dlen, blen, slen, res1, prgflags, absflag)",
            "MWC_LOUT_VARIANT": "Mark Williams C (MWC) l.out extended symbol/object format encountered in real archives (imgshow.prg)",
            "PEXEC_0_LOADGO": "Pexec(0, fname, cmdlin, env): load, relocate, execute, free on exit",
            "PEXEC_3_LOAD": "Pexec(3, fname, cmdlin, env): load and relocate, return BASEPAGE* without running",
            "PEXEC_4_GO": "Pexec(4, 0L, basepage, 0L): execute pre-loaded BASEPAGE (caller must Mfree)",
            "PEXEC_5_CREATEBASE": "Pexec(5, 0L, cmdlin, env): allocate TPA and initialize empty 256-byte BASEPAGE",
            "PEXEC_6_GO_FREE": "Pexec(6, 0L, basepage, 0L): execute pre-loaded BASEPAGE and auto-free (TOS >= 1.04)",
            "BASEPAGE_FIELDS": "256B: p_lowtpa(0x00), p_hitpa(0x04), p_tbase(0x08), p_dbase(0x10), p_bbase(0x18), p_dta(0x20), p_parent(0x24), p_env(0x2C), p_cmdlin(0x80)",
            "RELOC_STREAM": "First 32-bit offset (0=none), then byte deltas (1=+254 advance, 0=EOF, even 2..254=add text_base to longword)",
        },
        "chapter_index": (
            "1. 256-Byte BASEPAGE Layout and TPA Ownership Rules",
            "2. Pexec Modes 0, 3, 4, 5, and 6 Exact Calling Signatures",
            "3. DRI 0x601A Header, Relocation Fixup Byte Stream, and MWC l.out Binaries",
            "4. Startup Mshrink Discipline to Prevent ENSMEM (-39) Failures",
            "5. Two-Stage Pexec(3) -> Inspect/Verify -> Pexec(4/6) and Mfree Hygiene",
        ),
        "known_errata_and_quirks": (
            "Corrects gemdos.man Pexec(4) ptr2 bug: Pexec(4) and Pexec(6) require the basepage pointer in ptr2 (second pointer argument) with 0L in ptr1 and ptr3.",
            "Pexec(3) + Pexec(4) leak hazard: unlike Pexec(6) on TOS >= 1.04, Pexec(4) does not free the child environment or basepage block; callers must call Mfree(bp->p_env) and Mfree(bp).",
            "Real-archive binary quirks: prg_2ar.prg includes a trailing 0x50 (80-byte) pad past the DRI 0x601A relocation terminator, while imgshow.prg uses Mark Williams C (MWC) l.out formatting.",
            "Parent must call Mshrink(0, bp, keep_size) before invoking Pexec, or TOS returns ENSMEM (-39) because the entire free TPA belongs to the parent.",
        ),
        "digest_body": (
            "Definitive guide to Atari GEMDOS process spawning and executable loading. Documents "
            "the 256-byte BASEPAGE, all five Pexec modes (0, 3, 4, 5, 6), startup Mshrink discipline, "
            "the 28-byte DRI 0x601A executable header and byte-delta relocation stream, and real-archive "
            "edge cases including prg_2ar.prg 0x50 trailing padding and Mark Williams C (MWC) l.out binaries."
        ),
    },
    {
        "doc_id": "crawlycrypt:progem",
        "manual_slug": "progem",
        "title": "Tim Oren Professional GEM (Parts 1-15) Clean-Room Synthesis",
        "author_year": "Tim Oren / ANTIC Online (1985-1986)",
        "subsystems": ("aes", "vdi", "rsc", "ui", "widgets"),
        "key_constants": {
            "AES_TRAP": "Trap #2 with d0 = 0xC8 (200) and d1 = AES parameter block",
            "G_USERDEF_TYPE": "Object type 24 (G_USERDEF) via USERBLK(ub_code, ub_parm) and PARMBLK",
            "OF_INDIRECT_BIT": "0x0100 indirection flag on ob_spec; extended type in high byte (ob_type >> 8)",
            "RSC_HEADER_LEN": "36-byte big-endian RSHDR (rsh_vrsn..rsh_rssize)",
            "WIND_UPDATE_OPS": "BEG_UPDATE (1), END_UPDATE (0), BEG_MCTRL (3), END_MCTRL (2)",
            "MAP_TREE_ALGO": "O(1)-stack iterative AES object-tree walk via ob_head and ob_next links",
        },
        "chapter_index": (
            "Part 1: Anatomy of a GEM Application and Event-Driven Main Loop",
            "Part 2: AES Object Trees, OBJECT/TEDINFO Structs, and Big-Endian .RSC Resources",
            "Part 3: O(1)-Stack Iterative map_tree Traversal and State Flag Manipulation",
            "Part 4: Windows, Rectangle Lists (WF_FIRSTXYWH/WF_NEXTXYWH), and rc_intersect",
            "Part 5: VDI Virtual Workstations, Clipping Rectangles, and Device Coordinates",
            "Part 6: Dialog Boxes, form_do, Radio Buttons, and Validated Editable Fields",
            "Part 7: VDI Raster Operations (vro_cpyfm / vrt_cpyfm) and MFDB Descriptors",
            "Part 8: Text Rendering, Font Metrics, and Multi-Resolution Independence",
            "Part 9: Drop-Down Menus, Desk Accessories, and Memory Hygiene",
            "Part 10: Advanced evnt_multi Composition (Keyboard, Mouse Rects, Timers, Messages)",
            "Part 11: Custom User-Defined Objects (G_USERDEF, USERBLK, PARMBLK)",
            "Part 12: Scrolling Document Windows and Live Slider Geometry",
            "Part 13: Custom Dialog Drivers (form_hot, break_y in forms.13) and Keyboard Shortcuts",
            "Part 14: GEMDOS Error Handling (dos_error) and Alert Dialogs",
            "Part 15: Production GEM Polish, Multi-Resolution Layouts, and Performance Tuning",
        ),
        "known_errata_and_quirks": (
            "forms.13 break_y pxy[1]->pxy[2] bug: in Tim Oren's Part 13 (forms.13), the break_y box-splitting helper erroneously indexes pxy[1] instead of pxy[2] for the clip x2 boundary; clean-room form_hot/break_y implementations must use pxy[2].",
            "G_USERDEF re-entrancy constraint: ub_code callbacks run on the AES internal stack and may call VDI primitives only, never re-entering AES routines.",
            "Big-endian .RSC archive tolerance: real Atari .RSC files (such as menu.rsc) may carry a 2-byte trailing EOF pad past rsh_rssize.",
        ),
        "digest_body": (
            "Clean-room distillation of Tim Oren's 15-part Professional GEM series covering idiomatic "
            "Atari GEM application engineering: iterative O(1)-stack map_tree traversal, big-endian .RSC "
            "resource trees, window rectangle-list clipping with wind_update, G_USERDEF/PARMBLK custom "
            "widgets, custom dialog drivers (form_hot and patched break_y fixing the forms.13 pxy[1]->pxy[2] "
            "coordinate bug), and dos_error critical-alert translation."
        ),
    },
    {
        "doc_id": "crawlycrypt:unixmode",
        "manual_slug": "unixmode",
        "title": "MiNTlib UNIXMODE ($UNIXMODE) Path & POSIX Compatibility Spec",
        "author_year": "Eric R. Smith / MiNTlib (1991-1993)",
        "subsystems": ("mint", "gemdos", "paths", "posix", "filesystem"),
        "key_constants": {
            "ENV_VAR": "UNIXMODE ($UNIXMODE environment configuration string)",
            "OPT_SLASH": "'/' translates POSIX forward slashes to TOS backslashes",
            "OPT_ROOT_DRIVE": "'r<drive>' maps POSIX root '/' onto '<drive>:\\' (e.g., rU or rC)",
            "OPT_BINARY": "'b' defaults stdio/open streams to binary mode (no CR/LF translation)",
            "OPT_SYMLINK": "'L' resolves MiNT Fsymlink links and plain-TOS .dir pseudo-symlinks",
            "OPT_CASE_DEV": "'s', 'd', 'u', '.' control case folding, /dev/ prefix, and dot-file mapping",
            "DOT_DIR_LINK": ".dir file-based pseudo-symlink convention for plain-TOS FAT volumes",
        },
        "chapter_index": (
            "1. Role of UNIXMODE Across Plain TOS and MiNT Kernels",
            "2. Flag Reference ('/', 'r<drive>', 'b', 'L', 's', 'd', 'u', '.')",
            "3. Drive Mapping (/dev/c -> C:\\, /u/ -> U:\\, Root Drive Redirection)",
            "4. Symlinks and .dir Pseudo-Symlink Resolution on Plain TOS",
            "5. Interaction with ARGV= and Path-List Separators (':' vs ';')",
        ),
        "known_errata_and_quirks": (
            "Unpinned root hazard: omitting r<drive> in UNIXMODE resolves '/' against whichever drive is currently active, breaking absolute POSIX paths after drive changes.",
            "CR/LF stream corruption: omitting 'b' causes text-mode newline translation on stdio handles unless callers explicitly request O_BINARY.",
            "Plain-TOS .dir symlink cycles: resolvers following .dir pseudo-symlinks must bound symlink recursion depth to avoid infinite traversal loops.",
        ),
        "digest_body": (
            "Specifies the MiNTlib UNIXMODE ($UNIXMODE) environment control string that bridges POSIX "
            "filenames onto Atari TOS and MiNT filesystems. Governs forward-slash translation ('/'), "
            "root-drive anchoring ('r<drive>'), binary-mode I/O ('b'), case/device normalization, and "
            "symlink resolution including .dir pseudo-symlinks on plain FAT TOS volumes."
        ),
    },
    {
        "doc_id": "crawlycrypt:xhdi_110",
        "manual_slug": "xhdi_110",
        "title": "XHDI 1.10 (eXtended Hard Disk Interface) Storage Specification",
        "author_year": "Julian Reschke et al. (1992-1993)",
        "subsystems": ("storage", "scsi", "acsi", "bios", "cookies"),
        "key_constants": {
            "XHDI_COOKIE": "'XHDI' (0x58484449) in _p_cookies pointing to handler entry",
            "XHDI_MAGIC": "0x27011992 longword at (handler_entry - 4) mandatory verification tag",
            "XHDI_VERSION_110": "0x0110 (BCD 1.10 returned by opcode 0 XHGetVersion)",
            "OP_00_XHGetVersion": "0: Return XHDI BCD version (0x0110)",
            "OP_01_XHInqTarget": "1: Inquire physical target blocksize, flags, product name",
            "OP_02_XHReserve": "2: Reserve/release physical target",
            "OP_03_XHLock": "3: Lock/unlock removable medium",
            "OP_04_XHStop": "4: Start/stop motor or eject medium",
            "OP_05_XHEject": "5: Eject removable medium",
            "OP_06_XHDrvMap": "6: Return 32-bit bitmask of XHDI logical BIOS drives",
            "OP_07_XHInqDev": "7: Inquire major/minor/start_sector/BPB for logical drive",
            "OP_08_XHInqDriver": "8: Inquire driver name, version, company, flags",
            "OP_09_XHNewCookie": "9: Chain a new XHDI driver handler cleanly",
            "OP_10_XHRW": "10: Physical sector read/write (major, minor, rwflag, recno, count, buf)",
            "OP_11_XHInqTarget2": "11: Extended target inquiry with caller stringlen",
            "OP_12_XHInqDev2": "12: Extended logical drive inquiry with partition ID and block count",
            "OP_13_XHDriverSpecial": "13: Vendor/driver-specific extension hook",
            "OP_14_XHGetCapacity": "14: Query physical capacity (total blocks, block size)",
        },
        "chapter_index": (
            "1. Cookie Jar Discovery ('XHDI') and Mandatory 0x27011992 Magic Check",
            "2. C-Style Stack Calling Convention (16-bit Opcode, d0 Return, d0-d2/a0-a1 Scratch)",
            "3. Complete Opcode Reference 0..14 (XHGetVersion through XHGetCapacity)",
            "4. Multi-Driver Chaining via XHNewCookie (Opcode 9)",
            "5. Re-Entrancy, Removable Media, and Desk Accessory Safety Guidelines",
        ),
        "known_errata_and_quirks": (
            "xhdi.c DA cache bug: reference xhdi.c caches the XHDI handler address in a Desk Accessory static variable without re-querying _p_cookies or re-validating 0x27011992 after cookie-jar relocation or XHNewCookie (opcode 9) chaining, risking stale vector jumps.",
            "Mandatory magic check: callers must verify *(uint32_t *)(entry - 4) == 0x27011992 before invoking any opcode, not just cookie presence.",
            "Register ABI distinction: XHDI preserves a2 (standard C ABI), whereas Atari BIOS/XBIOS traps may clobber a2.",
        ),
        "digest_body": (
            "Defines the Atari XHDI 1.10 hard-disk driver interface discovered via the 'XHDI' cookie "
            "and verified by the 0x27011992 signature longword (XHDI_MAGIC) at (entry - 4). Covers all "
            "15 opcodes (0..14) from XHGetVersion, XHInqTarget, XHDrvMap, and XHNewCookie (opcode 9) "
            "through XHRW (opcode 10) and XHGetCapacity (opcode 14), plus the xhdi.c DA static-cache bug."
        ),
    },
    {
        "doc_id": "crawlycrypt:68k_book",
        "manual_slug": "68k_book",
        "title": "Atari ST Assembly Language (Robert Arp, Chapters 1-11)",
        "author_year": "Robert Arp (1989)",
        "subsystems": ("m68k", "assembly", "gemdos", "bios", "xbios", "loader"),
        "key_constants": {
            "DRI_0X601A_HEADER": "28-byte Atari PRG header (0x601A magic, tlen, dlen, blen, slen, flags)",
            "PRG_2AR_PAD": "0x50 (80 bytes) trailing archive padding in prg_2ar.prg",
            "STARTUP_MSHRINK_SEQ": "Compute keep = 0x100 + p_tlen + p_dlen + p_blen + stack; invoke GEMDOS Mshrink (0x4A)",
            "EVEN_SP_RULE": "Stack pointer a7 must remain 16-bit even-aligned across all traps and calls",
        },
        "chapter_index": (
            "Chapter 1: Binary/Hex Foundations and MC68000 Register Architecture",
            "Chapter 2: First Atari ST Assembly Programs, Mshrink Startup, and prg_2ar.prg",
            "Chapter 3: Addressing Modes and Data Transfer Instructions",
            "Chapter 4: Arithmetic, Logical/Shift Ops, and CCR Conditional Branching",
            "Chapter 5: Subroutines, Stack Frames, and Parameter Passing",
            "Chapter 6: GEMDOS Trap #1 Console and Disk File Programming",
            "Chapter 7: BIOS Trap #13 and XBIOS Trap #14 Interfacing",
            "Chapter 8: Supervisor Mode, Interrupts, and Exception Handling",
            "Chapter 9: Invoking GEM VDI and AES Parameter Blocks from Assembly",
            "Chapter 10: Macros, Conditional Assembly, and Reusable Modules",
            "Chapter 11: Relocation Tables, Debugging, and Performance Analysis",
        ),
        "known_errata_and_quirks": (
            "prg_2ar.prg 0x50 pad quirk: the shipped Chapter 2 executable prg_2ar.prg appends an extra 0x50 (80-byte) trailing pad beyond the DRI 0x601A relocation-stream terminator; loaders must terminate on the 0x00 relocation sentinel rather than rejecting benign trailing bytes.",
            "Trap stack cleanup: failing to adjust SP after Trap #1/#13/#14 arguments corrupts return addresses on subroutine exit.",
        ),
        "digest_body": (
            "Eleven-chapter structured Atari ST 68000 assembly language course by Robert Arp. Covers "
            "Mshrink startup sequences, DRI 0x601A executable anatomy, addressing modes, GEMDOS/BIOS/"
            "XBIOS trap conventions, VDI/AES parameter blocks, and verified archive loader tolerance "
            "for the 0x50 trailing pad observed in prg_2ar.prg."
        ),
    },
    {
        "doc_id": "crawlycrypt:68k_crib",
        "manual_slug": "68k_crib",
        "title": "Motorola MC68000 Instruction Set & Addressing Quick-Reference Crib Sheet",
        "author_year": "Motorola / Atari ST Developer Reference (1985-1990)",
        "subsystems": ("m68k", "isa", "cpu", "exceptions"),
        "key_constants": {
            "REG_MODEL": "d0..d7 (32-bit data), a0..a6 (32-bit address), a7 (USP/SSP), PC, SR/CCR",
            "SR_CCR_LAYOUT": "SR[15]=T, SR[13]=S, SR[10..8]=IPM; CCR[4..0]=X,N,Z,V,C",
            "EA_MODES": "12 modes: Dn, An, (An), (An)+, -(An), d16(An), d8(An,Xn), xxx.W, xxx.L, d16(PC), d8(PC,Xn), #imm",
            "VECTOR_TABLE": "$0000..$03FC (256 vectors: 2=BusErr, 3=AddrErr, 4=Illegal, 5=DivZero, 10=LineA, 11=LineF, 32..47=Trap #0..#15)",
            "ATARI_TRAP_MAP": "Trap #1=GEMDOS, Trap #2=AES(200)/VDI(115)/GDOS(-2), Trap #13=BIOS, Trap #14=XBIOS",
        },
        "chapter_index": (
            "1. MC68000 Programmer's Register Model and Status Register (SR/CCR)",
            "2. Complete 12-Mode Effective Addressing Matrix",
            "3. Instruction Set Opcode Summary, Sizes (.B/.W/.L), and CCR Flag Effects",
            "4. Signed vs. Unsigned Condition Predicates (Bcc, DBcc, Scc)",
            "5. Exception Vector Table ($0000..$03FC) and Atari ST Trap Dispatch",
        ),
        "known_errata_and_quirks": (
            "Address-register ops (MOVEA, ADDA, SUBA) leave CCR unchanged, unlike data/memory MOVE, ADD, and SUB.",
            "DBcc decrements the low 16 bits of Dn and exits at -1 (0xFFFF), so N iterations require initializing Dn to N - 1.",
            "Bit operations (BTST/BSET/BCLR/BCHG) operate modulo 32 on data registers (.L) and modulo 8 on memory bytes (.B).",
        ),
        "digest_body": (
            "Compact lookup reference for Motorola MC68000 opcodes, all 12 effective addressing modes, "
            "Condition Code Register (XNZVC) semantics, signed vs. unsigned branch predicates, the "
            "$0000..$03FC exception vector table, and Atari ST Trap #1/#2/#13/#14 dispatch numbers."
        ),
    },
    {
        "doc_id": "crawlycrypt:alw2",
        "manual_slug": "alw2",
        "title": "Atari ST Assembly Language Workshop Vol. 2 (Clayton Walnum, ALW2 Ch. 1-5)",
        "author_year": "Clayton Walnum / ANALOG Computing (1989)",
        "subsystems": ("m68k", "gem", "formats", "degas", "img", "rsc", "mwc"),
        "key_constants": {
            "DEGAS_PI3_SIZE": "32034 bytes (2B res=0x0002 + 32B palette + 32000B 640x400 1-bit bitmap)",
            "DEGAS_PC3_HEADER": "0x8002 canonical compressed high-res word; chp4.pc3 archive uses 0x0002 without bit 15",
            "GEM_IMG_HEADER": "Big-endian 16-byte+ header (version=1, hdr_len_words=8, planes, pat_len, px_w, px_h, line_w, line_h)",
            "GEM_RSC_HEADER": "36-byte big-endian RSHDR; menu.rsc carries 2-byte trailing EOF pad past rsh_rssize",
            "MWC_LOUT_BIN": "Mark Williams C (MWC) l.out object/executable format used by imgshow.prg",
            "FIRST_WORD_DOC_STW": "1st Word / 1st Word Plus (.DOC/.STW) 0x1B style escapes and 0x1E/0x1F format rulers",
        },
        "chapter_index": (
            "Chapter 1: GEM AES and VDI Interfacing from 68000 Assembly",
            "Chapter 2: Big-Endian Resource Files (.RSC), Menus (menu.rsc), and Dialog Loops",
            "Chapter 3: Window Management, Redraw Rectangles, and Raster Blits",
            "Chapter 4: DEGAS (.PI3/.PC3, chp4.pc3) and GEM Bit-Image (.IMG, imgshow.prg MWC l.out) Graphics",
            "Chapter 5: Complete GEM Applications, File Selectors, and Assembly Utilities",
        ),
        "known_errata_and_quirks": (
            "chp4.pc3 0x0002 erratum: the shipped compressed high-res DEGAS file chp4.pc3 stores 0x0002 in its resolution word (omitting bit 15 0x8000) even though its body is PackBits-compressed; decoders must fall back on .PC3 extension and byte length < 32034.",
            "imgshow.prg MWC l.out erratum: the companion imgshow.prg executable was built with Mark Williams C (MWC) using l.out symbol-table layout rather than vanilla DRI Alcyon 14-byte symbols; binary loaders must handle MWC l.out metadata cleanly.",
            "menu.rsc 2B EOF pad erratum: menu.rsc includes 2 trailing padding bytes past rsh_rssize at EOF, so resource parsers must validate rsh_rssize <= file_size with benign 2-byte EOF pad tolerance.",
        ),
        "digest_body": (
            "Five-chapter GEM assembly workshop by Clayton Walnum (ALW2) bridging 68000 code with "
            "AES menus, dialogs, windows, big-endian .RSC resources, DEGAS .PI3/.PC3 pictures, GEM "
            ".IMG rasters, and 1st Word .DOC/.STW interchange. Records three verified archive quirks: "
            "chp4.pc3 0x0002 header flag omission, imgshow.prg Mark Williams C (MWC) l.out format, "
            "and menu.rsc 2-byte EOF padding."
        ),
    },
    {
        "doc_id": "crawlycrypt:mc68ktu2",
        "manual_slug": "mc68ktu2",
        "title": "MC68000 Assembly Language Tutorial (Mark van den Boer, Parts I-X + m68000.doc)",
        "author_year": "Mark van den Boer (1988-1990)",
        "subsystems": ("m68k", "assembly", "cpu", "timing", "hardware"),
        "key_constants": {
            "ATARI_CPU_CLOCK": "8.0 MHz MC68000 standard ST clock (4-cycle bus minimum; 16 MHz Mega STE)",
            "CLR_DUMMY_READ": "MC68000 CLR.x <ea> executes a read cycle before writing 0 (fixed on 68010+)",
            "MOVE_SR_PRIVILEGE": "MOVE SR,<ea> is unprivileged on 68000 but privileged (Vector 8) on 68010+",
            "MOVEM_STACK_ORDER": "MOVEM.x reglist,-(An) stores descending (a7..a0,d7..d0) matching MOVEM.x (An)+,reglist",
            "M68000_DOC_COMPANION": "m68000.doc opcode bit encodings, effective-address cycle costs, and CCR tables",
        },
        "chapter_index": (
            "Part I: Number Representations and MC68000 Programmer's Model",
            "Part II: Data Transfer Instructions (MOVE, MOVEA, MOVEQ, MOVEM, LEA, PEA)",
            "Part III: Effective Addressing Modes and Word/Long Alignment Constraints",
            "Part IV: Integer and BCD Arithmetic (ADD, SUB, MULU/MULS, DIVU/DIVS, ABCD/SBCD)",
            "Part V: Boolean Logic, Bit Testing, and Shift/Rotate Pipelines",
            "Part VI: Control Flow (Bcc, DBcc, Scc, BSR/JSR, RTS, LINK/UNLK)",
            "Part VII: Exceptions, Traps, Interrupt Masks, and Supervisor State",
            "Part VIII: Atari ST OS Traps (GEMDOS, BIOS, XBIOS) and Memory Allocation",
            "Part IX: Cycle Counting, Optimization, and Safe Hardware Register Access",
            "Part X: Worked Assembly Programs and Debugging Patterns",
            "Companion Reference (m68000.doc): Opcode Encodings, Cycle Timings, and CCR Matrix",
        ),
        "known_errata_and_quirks": (
            "MC68000 CLR.x dummy-read hardware hazard (m68000.doc): CLR performs a bus read before writing zero, which can accidentally acknowledge MFP or hardware status registers; use MOVE.x #0,<ea> on I/O registers.",
            "68000 vs. 68010+ privilege break: executing MOVE SR,<ea> in user mode succeeds on an ST 68000 but traps with Privilege Violation on 68020/68030 machines; use MOVE CCR,<ea> or Supervisor mode.",
            "Odd-address word/long transfers trigger Address Error (Vector 3) on MC68000.",
        ),
        "digest_body": (
            "Ten-part MC68000 assembly tutorial plus companion m68000.doc reference by Mark van den "
            "Boer. Covers full instruction semantics, addressing modes, cycle-accurate optimization on "
            "the 8 MHz Atari ST bus, Atari OS trap interfaces, and critical silicon pitfalls including "
            "the MC68000 CLR.x dummy-read hardware hazard and 68010+ MOVE SR privilege transition."
        ),
    },
)

CRAWLYCRYPT_MANUAL_SLUGS: tuple[str, ...] = tuple(d["manual_slug"] for d in CRAWLYCRYPT_MANUAL_DIGESTS)
CRAWLYCRYPT_DIGEST_BY_SLUG: dict[str, dict[str, Any]] = {d["manual_slug"]: d for d in CRAWLYCRYPT_MANUAL_DIGESTS}
CRAWLYCRYPT_DIGEST_BY_DOC_ID: dict[str, dict[str, Any]] = {d["doc_id"]: d for d in CRAWLYCRYPT_MANUAL_DIGESTS}


def _copy_digest(entry: Mapping[str, Any]) -> dict[str, Any]:
    """Return a clean JSON-serializable copy of one manual digest."""
    return {
        "doc_id": str(entry["doc_id"]),
        "manual_slug": str(entry["manual_slug"]),
        "title": str(entry["title"]),
        "author_year": str(entry["author_year"]),
        "subsystems": list(entry["subsystems"]),
        "key_constants": dict(entry["key_constants"]),
        "chapter_index": list(entry["chapter_index"]),
        "known_errata_and_quirks": list(entry["known_errata_and_quirks"]),
        "digest_body": str(entry["digest_body"]),
    }


def format_digest_for_fts(entry: Mapping[str, Any]) -> str:
    """Serialize all structured clean-room fields of one digest into FTS5-searchable text."""
    constants_lines = [f"{k}: {v}" for k, v in dict(entry["key_constants"]).items()]
    chapters_lines = [str(ch) for ch in entry["chapter_index"]]
    errata_lines = [str(er) for er in entry["known_errata_and_quirks"]]
    parts = [
        f"Manual: {entry['manual_slug']} ({entry['doc_id']})",
        f"Title: {entry['title']}",
        f"Author/Year: {entry['author_year']}",
        f"Subsystems: {', '.join(entry['subsystems'])}",
        f"Summary: {entry['digest_body']}",
        "Key Constants:\n" + "\n".join(constants_lines),
        "Chapter Index:\n" + "\n".join(chapters_lines),
        "Known Errata & Quirks:\n" + "\n".join(errata_lines),
    ]
    return "\n\n".join(parts).replace("\u2014", " - ")


def compute_crawlycrypt_manifest_sha384() -> str:
    """Compute a deterministic SHA-384 fingerprint over all 16 structured digests."""
    payload = {
        "contract": CRAWLYCRYPT_INDEX_CONTRACT,
        "source": CRAWLYCRYPT_KNOWLEDGESET_SOURCE,
        "manuals": [_copy_digest(d) for d in CRAWLYCRYPT_MANUAL_DIGESTS],
        "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
    }
    return canonical_sha384_hex(payload)


def get_crawlycrypt_catalog() -> dict[str, Any]:
    """Return the complete 16-manual structured catalog, manifest SHA-384, and constitutional flags."""
    subsystems = sorted({s for d in CRAWLYCRYPT_MANUAL_DIGESTS for s in d["subsystems"]})
    errata_count = sum(len(d["known_errata_and_quirks"]) for d in CRAWLYCRYPT_MANUAL_DIGESTS)
    return {
        "contract": CRAWLYCRYPT_INDEX_CONTRACT,
        "source": CRAWLYCRYPT_KNOWLEDGESET_SOURCE,
        "total_manuals": len(CRAWLYCRYPT_MANUAL_DIGESTS),
        "manual_slugs": list(CRAWLYCRYPT_MANUAL_SLUGS),
        "subsystems": subsystems,
        "errata_count": errata_count,
        "manifest_sha384": compute_crawlycrypt_manifest_sha384(),
        "manuals": [_copy_digest(d) for d in CRAWLYCRYPT_MANUAL_DIGESTS],
        "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
    }


def _existing_doc_hashes(index: KnowledgeSetIndex, doc_id: str) -> list[tuple[str, str]]:
    """Inspect existing (source, sha384) rows for a doc_id when backed by SQLite."""
    conn = getattr(index, "_conn", None)
    lock = getattr(index, "_lock", None)
    if conn is None:
        return []
    if lock is not None:
        with lock:
            rows = conn.execute(
                "SELECT source, sha384 FROM ks_docs WHERE doc_id = ?",
                (doc_id,),
            ).fetchall()
    else:
        rows = conn.execute(
            "SELECT source, sha384 FROM ks_docs WHERE doc_id = ?",
            (doc_id,),
        ).fetchall()
    return [(str(r[0]), str(r[1])) for r in rows]


def index_crawlycrypt_digests(
    index: KnowledgeSetIndex | None = None,
    db_path: Path | str | None = None,
) -> dict[str, Any]:
    """Upsert all 16 Crawly Crypt structured digests into KnowledgeSetIndex idempotently.

    Uses SHA-384 content deduplication so repeated runs against an already-indexed
    SQLite database skip redundant writes while guaranteeing exact 16/16 parity.
    """
    owns_index = index is None
    ks = index if index is not None else KnowledgeSetIndex(Path(db_path) if db_path is not None else DEFAULT_KNOWLEDGESET_DB)
    try:
        upserted_count = 0
        unchanged_count = 0
        doc_hashes: dict[str, str] = {}

        for entry in CRAWLYCRYPT_MANUAL_DIGESTS:
            doc_id = str(entry["doc_id"])
            title = str(entry["title"])
            body = format_digest_for_fts(entry)
            expected_sha384 = canonical_sha384_hex(
                {
                    "doc_id": doc_id,
                    "source": CRAWLYCRYPT_KNOWLEDGESET_SOURCE,
                    "title": title,
                    "body": body,
                }
            )
            existing = _existing_doc_hashes(ks, doc_id)
            if len(existing) == 1 and existing[0] == (CRAWLYCRYPT_KNOWLEDGESET_SOURCE, expected_sha384):
                unchanged_count += 1
                doc_hashes[doc_id] = expected_sha384
            else:
                written_sha384 = ks.upsert_document(
                    doc_id=doc_id,
                    source=CRAWLYCRYPT_KNOWLEDGESET_SOURCE,
                    title=title,
                    body=body,
                )
                upserted_count += 1
                doc_hashes[doc_id] = written_sha384

        manifest_sha384 = compute_crawlycrypt_manifest_sha384()
        ks_stats = ks.stats() if hasattr(ks, "stats") else {}
        return {
            "ok": len(doc_hashes) == len(CRAWLYCRYPT_MANUAL_DIGESTS),
            "contract": CRAWLYCRYPT_INDEX_CONTRACT,
            "source": CRAWLYCRYPT_KNOWLEDGESET_SOURCE,
            "db_path": str(getattr(ks, "db_path", db_path or DEFAULT_KNOWLEDGESET_DB)),
            "total_manuals": len(CRAWLYCRYPT_MANUAL_DIGESTS),
            "indexed_count": len(doc_hashes),
            "upserted_count": upserted_count,
            "unchanged_count": unchanged_count,
            "deduplicated_count": unchanged_count,
            "manifest_sha384": manifest_sha384,
            "doc_hashes": doc_hashes,
            "knowledgeset_stats": ks_stats,
            "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
        }
    finally:
        if owns_index:
            ks.close()


def search_crawlycrypt_digests(
    query: str,
    limit: int = 8,
    db_path: Path | str | None = None,
) -> list[dict[str, Any]]:
    """Run 0-token SQLite FTS5 BM25 search scoped to the 16 Crawly Crypt digests."""
    clean = " ".join(tok.replace('"', "") for tok in str(query or "").split() if tok.strip())
    if not clean:
        return []

    target_db = Path(db_path) if db_path is not None else DEFAULT_KNOWLEDGESET_DB
    ks = KnowledgeSetIndex(target_db)
    try:
        # Ensure default index is populated if queried before an explicit index call
        if db_path is None:
            with ks._lock:
                cnt_row = ks._conn.execute(
                    "SELECT COUNT(*) FROM ks_docs WHERE source = ?",
                    (CRAWLYCRYPT_KNOWLEDGESET_SOURCE,),
                ).fetchone()
            if not cnt_row or int(cnt_row[0]) < len(CRAWLYCRYPT_MANUAL_DIGESTS):
                index_crawlycrypt_digests(index=ks)

        fts_q = " AND ".join(f'"{t}"' for t in clean.split()[:8])
        lim = max(1, min(32, int(limit)))
        with ks._lock:
            rows = ks._conn.execute(
                "SELECT doc_id, source, title, snippet(ks_docs, 3, '[', ']', '...', 18), sha384, "
                "bm25(ks_docs) AS rank "
                "FROM ks_docs WHERE ks_docs MATCH ? AND source = ? "
                "ORDER BY rank ASC LIMIT ?",
                (fts_q, CRAWLYCRYPT_KNOWLEDGESET_SOURCE, lim),
            ).fetchall()

        results: list[dict[str, Any]] = []
        for r in rows:
            doc_id = str(r[0])
            meta = CRAWLYCRYPT_DIGEST_BY_DOC_ID.get(doc_id, {})
            results.append(
                {
                    "doc_id": doc_id,
                    "manual_slug": str(meta.get("manual_slug", "")),
                    "source": str(r[1]),
                    "title": str(r[2]),
                    "author_year": str(meta.get("author_year", "")),
                    "subsystems": list(meta.get("subsystems", ())),
                    "snippet": str(r[3]),
                    "sha384": str(r[4])[:24],
                    "score": round(-float(r[5]), 4),
                }
            )
        return results
    finally:
        ks.close()


__all__ = [
    "CONSTITUTIONAL_INVARIANTS",
    "CRAWLYCRYPT_DIGEST_BY_DOC_ID",
    "CRAWLYCRYPT_DIGEST_BY_SLUG",
    "CRAWLYCRYPT_INDEX_CONTRACT",
    "CRAWLYCRYPT_KNOWLEDGESET_SOURCE",
    "CRAWLYCRYPT_MANUAL_DIGESTS",
    "CRAWLYCRYPT_MANUAL_SLUGS",
    "DEFAULT_KNOWLEDGESET_DB",
    "compute_crawlycrypt_manifest_sha384",
    "format_digest_for_fts",
    "get_crawlycrypt_catalog",
    "index_crawlycrypt_digests",
    "search_crawlycrypt_digests",
]
