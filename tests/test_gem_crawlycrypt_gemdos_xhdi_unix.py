"""Comprehensive Verification Suite for Atari ST BLiTTER, GEMDOS/ARGV/Pexec/0x601A, XHDI 1.10, UNIXMODE & DESKTOP.INF.

Covers Track 4B & Track 5B C99 FFI bindings (`src/caustic/gem_atari_stack.py`) and
Python `GemdosProcessKernel` extensions (`src/caustic/gem_aes_kernel.py`).
"""
from __future__ import annotations

import ctypes
from pathlib import Path
import struct

from caustic.gem_aes_kernel import (
    ARGV_SENTINEL,
    GEMDOS_MAX_MALLOC_BLOCKS,
    PE_BASEPAGE,
    PE_GO,
    PE_GO_FREE,
    PE_LOAD,
    PE_LOADGO,
    GemdosProcessKernel,
)
from caustic.gem_atari_stack import (
    CONSTITUTIONAL_INVARIANTS,
    DRI_ARGV_SENTINEL,
    DRI_BLIT_ERR_WIDTH,
    DRI_BLIT_HOP_HALFTONE,
    DRI_BLIT_HOP_ONES,
    DRI_BLIT_HOP_SOURCE,
    DRI_BLIT_HOP_SRC_AND_HT,
    DRI_BLIT_LINE_BUSY,
    DRI_BLIT_LINE_HOG,
    DRI_BLIT_OK,
    DRI_BLIT_REG_DST_ADDR,
    DRI_BLIT_REG_DST_XINC,
    DRI_BLIT_REG_DST_YINC,
    DRI_BLIT_REG_ENDMASK1,
    DRI_BLIT_REG_ENDMASK2,
    DRI_BLIT_REG_ENDMASK3,
    DRI_BLIT_REG_HOP,
    DRI_BLIT_REG_LINE_CTRL,
    DRI_BLIT_REG_OP,
    DRI_BLIT_REG_SKEW,
    DRI_BLIT_REG_SRC_ADDR,
    DRI_BLIT_REG_SRC_XINC,
    DRI_BLIT_REG_SRC_YINC,
    DRI_BLIT_REG_X_COUNT,
    DRI_BLIT_REG_Y_COUNT,
    DRI_BLIT_SKEW_FXSR,
    DRI_BLIT_SKEW_NFSR,
    DRI_GD_E_OK,
    DRI_GD_EGSBF,
    DRI_GD_ENSMEM,
    DRI_GD_EPLFMT,
    DRI_PE_BASEPAGE,
    DRI_PE_GO_FREE,
    DRI_PE_LOAD,
    DRI_PE_LOADGO,
    DRI_XH_EACCDN,
    DRI_XH_EINVFN,
    DRI_XH_OK,
    DRI_XH_TARGET_EJECTABLE,
    DRI_XH_TARGET_LOCKABLE,
    DRI_XH_TARGET_REMOVABLE,
    DRI_XH_TARGET_STOPPABLE,
    DRI_XHDI_VERSION_110,
    AtariBlitterC99,
    DriBasepage,
    DriBpb,
    DriDta,
    GemdosExecC99,
    XhdiUnixC99,
)


def _assert_constitutional(payload: dict) -> None:
    for k, expected in CONSTITUTIONAL_INVARIANTS.items():
        if "constitutional" in payload:
            assert payload["constitutional"][k] is expected
        if k in payload:
            assert payload[k] is expected


def _build_test_prg(*, mwc_symbols: bool = False, include_jump_254: bool = False) -> bytes:
    """Build a minimal authentic big-endian DRI 0x601A executable image."""
    tlen = 280 if include_jump_254 else 16
    text_seg = bytearray(tlen)
    struct.pack_into(">I", text_seg, 2, 0x00000010)
    struct.pack_into(">I", text_seg, 8, 0x00000020)
    if include_jump_254:
        struct.pack_into(">I", text_seg, 262, 0x00000040)  # 8 + 254 = 262

    data_seg = b"ATARI_ST"
    if mwc_symbols:
        sym_hdr = bytearray(48)
        sym_hdr[0] = 0x07
        sym_hdr[1] = 0x01
        sym1 = b"_entry\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00" + struct.pack(">HI", 0x0200, 0x00000000)
        sym2 = b"_buf\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00" + struct.pack(">HI", 0x0400, 0x00000010)
        sym_seg = bytes(sym_hdr) + sym1 + sym2
    else:
        sym_seg = (
            b"_main\x00\x00\x00" + struct.pack(">HI", 0xA200, 0x00000000)
            + b"_str\x00\x00\x00\x00" + struct.pack(">HI", 0xA400, 0x00000010)
        )

    hdr = struct.pack(">HIIIIIIH", 0x601A, len(text_seg), len(data_seg), 128, len(sym_seg), 0, 0x00000007, 0)
    reloc = bytearray(struct.pack(">I", 2))
    reloc.append(6)  # 2 + 6 = 8
    if include_jump_254:
        reloc.append(1)  # +254 -> 262
        reloc.append(0)
        # No extra fixup on 0x01 alone, need an even delta after 0x01; adjust offset to 264!
        struct.pack_into(">I", text_seg, 264, 0x00000040)
        reloc = bytearray(struct.pack(">I", 2))
        reloc.extend([6, 1, 2, 0])  # 2 -> 8 -> +254 (262) -> +2 (264) -> end
    else:
        reloc.append(0)
    return hdr + bytes(text_seg) + data_seg + sym_seg + bytes(reloc)


def test_atari_blitter_c99_registers_hop_op_nfsr_7cycle_and_blit_it() -> None:
    blt = AtariBlitterC99()
    assert blt.size() == 104

    # All 4 HOP modes
    assert blt.eval_hop(DRI_BLIT_HOP_ONES, 0x1234, 0xAAAA) == 0xFFFF
    assert blt.eval_hop(DRI_BLIT_HOP_HALFTONE, 0x1234, 0xAAAA) == 0xAAAA
    assert blt.eval_hop(DRI_BLIT_HOP_SOURCE, 0x1234, 0xAAAA) == 0x1234
    assert blt.eval_hop(DRI_BLIT_HOP_SRC_AND_HT, 0x1234, 0xAAAA) == (0x1234 & 0xAAAA)

    # All 16 Boolean OP truth table checks
    s, d = 0xF0F0, 0xCCAA
    expected_ops = [
        0x0000, s & d, s & (~d & 0xFFFF), s,
        (~s & 0xFFFF) & d, d, s ^ d, s | d,
        (~s & 0xFFFF) & (~d & 0xFFFF), (~s & 0xFFFF) ^ d, (~d & 0xFFFF), s | (~d & 0xFFFF),
        (~s & 0xFFFF), (~s & 0xFFFF) | d, (~s & 0xFFFF) | (~d & 0xFFFF), 0xFFFF,
    ]
    for op_code, exp in enumerate(expected_ops):
        assert blt.eval_op(op_code, s, d) == exp

    # Appendix A skew_flags LUT & endmasks
    assert blt.skew_flags(2, 4, 2, 3) == DRI_BLIT_SKEW_NFSR
    assert blt.skew_flags(6, 2, 3, 2) == DRI_BLIT_SKEW_FXSR
    assert blt.skew_flags(6, 2, 2, 2) == (DRI_BLIT_SKEW_FXSR | DRI_BLIT_SKEW_NFSR)
    assert blt.skew_flags(2, 4, 1, 1) == 0
    em1, em2, em3 = blt.calc_endmasks(4, 24)
    assert em1 == 0x0FFF and em2 == 0xFFFF and em3 == 0xFFF0
    em1_single, _, _ = blt.calc_endmasks(4, 8)
    assert em1_single == 0x0FF0

    # Width enforcement: byte write to word register ($FF8A20) rejected
    assert blt.write_u8(DRI_BLIT_REG_SRC_XINC, 0x02) == DRI_BLIT_ERR_WIDTH
    # Even-alignment masking on increments and 23-bit word address
    assert blt.write_u16(DRI_BLIT_REG_SRC_XINC, 3) == DRI_BLIT_OK
    assert blt.read_u16(DRI_BLIT_REG_SRC_XINC) == (DRI_BLIT_OK, 2)
    assert blt.write_u32(DRI_BLIT_REG_SRC_ADDR, 0xFF123457) == DRI_BLIT_OK
    assert blt.read_u32(DRI_BLIT_REG_SRC_ADDR) == (DRI_BLIT_OK, 0x00123456)

    # Demo blit with NFSR: verify hardware NFSR-forces-RMW quirk even for op=3 replace & endmask=0xFFFF
    demo = blt.run_demo_blit(hop=DRI_BLIT_HOP_SRC_AND_HT, op=3, skew=4, nfsr=True, hog=False, width_words=4, lines=4)
    assert demo["ok"] is True
    assert demo["dst_writes"] == 16
    assert demo["dst_rmw_reads"] >= 4  # At least 1 forced RMW read per scanline from NFSR!
    assert demo["before_ram_hex"] != demo["after_ram_hex"]
    assert demo["cycles_total"] > 0 and demo["bus_yields"] >= 1
    _assert_constitutional(demo)

    # 7-cycle premature restart saves bus wait cycles vs 64-cycle shared mode
    demo_shared = blt.run_demo_blit(hop=2, op=3, skew=0, nfsr=False, hog=False, width_words=8, lines=8, use_restart_7cycle=False)
    demo_7cyc = blt.run_demo_blit(hop=2, op=3, skew=0, nfsr=False, hog=False, width_words=8, lines=8, use_restart_7cycle=True)
    assert demo_7cyc["ok"] is True and demo_7cyc["restarts_7cycle"] >= 1
    assert demo_7cyc["cycles_total"] < demo_shared["cycles_total"]

    # Appendix A BLiT_iT shifted 2-line transfer (0x1FE0 at x=3 -> dst x=11 => right-shift 8 -> 0x001F, 0xE000)
    blt.init()
    ram = bytearray(1024)
    ram[256 + 2 * 8 + 0] = 0x1F
    ram[256 + 2 * 8 + 1] = 0xE0
    ram[256 + 3 * 8 + 0] = 0x10
    ram[256 + 3 * 8 + 1] = 0x20
    rc = blt.blit_it(
        ram,
        {
            "src_form": 256,
            "src_nxwd": 2,
            "src_nxln": 8,
            "src_nxpl": 2,
            "src_xmin": 3,
            "src_ymin": 2,
            "dst_form": 512,
            "dst_nxwd": 2,
            "dst_nxln": 8,
            "dst_nxpl": 2,
            "dst_xmin": 11,
            "dst_ymin": 4,
            "width": 12,
            "height": 2,
            "planes": 1,
            "hop": DRI_BLIT_HOP_SOURCE,
            "op": 3,
            "hog": 1,
        },
    )
    assert rc == DRI_BLIT_OK
    assert ram[512 + 4 * 8 + 0] == 0x00 and ram[512 + 4 * 8 + 1] == 0x1F
    assert (ram[512 + 4 * 8 + 2] & 0xFE) == 0xE0
    assert ram[512 + 5 * 8 + 0] == 0x00 and ram[512 + 5 * 8 + 1] == 0x10
    assert (ram[512 + 5 * 8 + 2] & 0xFE) == 0x20


def test_gemdos_exec_c99_malloc_argv_pexec_prg_bpb_vbi_and_codeheads() -> None:
    assert ctypes.sizeof(DriBasepage) == 256
    assert ctypes.sizeof(DriDta) == 44

    gd = GemdosExecC99(tpa_bytes=262144)
    assert gd.size() == 2552
    rc_q, free0 = gd.malloc(1, -1)
    assert rc_q == DRI_GD_E_OK and free0 == 262144

    # Malloc / Mshrink (shrink-only) / Mfree + 20-block TOS fragment cap
    addrs: list[int] = []
    for _ in range(20):
        rc_m, addr = gd.malloc(1, 1024)
        assert rc_m == DRI_GD_E_OK and addr > 0
        addrs.append(addr)
    assert gd.owner_block_count(1) == 20
    rc_21, _ = gd.malloc(1, 1024)
    assert rc_21 == DRI_GD_ENSMEM  # 21st block hits TOS 20-block cap!
    assert gd.mshrink(addrs[0], 2048) == DRI_GD_EGSBF  # cannot grow!
    assert gd.mshrink(addrs[0], 512) == DRI_GD_E_OK
    for a in addrs:
        assert gd.mfree(a) == DRI_GD_E_OK
    assert gd.free_bytes() == 262144

    # Fdup / Fforce handle redirection
    rc_fd, dup_h = gd.fdup(1)
    assert rc_fd == DRI_GD_E_OK and dup_h >= 6
    assert gd.fforce(1, dup_h) == DRI_GD_E_OK

    # Pexec(5 PE_BASEPAGE) -> Pexec(6 PE_GO_FREE) -> Pterm auto-reclaim + Ptermres TSR retention
    free_before = gd.free_bytes()
    rc_bp, child_pid = gd.pexec(DRI_PE_BASEPAGE, path="C:\\CHILD.PRG")
    assert rc_bp == DRI_GD_E_OK and child_pid >= 2
    assert gd.owner_block_count(child_pid) == 0  # owned by parent before PE_GO_FREE
    rc_go6, pid6 = gd.pexec(DRI_PE_GO_FREE, existing_pid=child_pid)
    assert rc_go6 == DRI_GD_E_OK and pid6 == child_pid
    assert gd.owner_block_count(child_pid) == 2  # TPA + env transferred to child
    assert gd.pterm(child_pid, 0) == DRI_GD_E_OK
    assert gd.free_bytes() == free_before

    rc_tsr, tsr_pid = gd.pexec(DRI_PE_LOADGO, path="C:\\TSR.PRG")
    assert rc_tsr == DRI_GD_E_OK
    assert gd.ptermres(tsr_pid, 1024, 0) == DRI_GD_E_OK
    assert gd.owner_block_count(tsr_pid) == 2  # TSR keeps its memory

    # 1990 0x7F ARGV= pack + parse + DTA-at-0x80 collision hazard + stale ARGV fallback
    argv_res = gd.pack_and_parse_argv(
        "C:\\BIN\\TOOL.PRG",
        ["--tau=0.12", "alpha", "beta", "gamma"],
        base_env=["PATH=C:\\BIN", "ARGV=STALE_OLD", "HOME=C:\\"],
        dta_addr=0x00100080,
        basepage_addr=0x00100000,
    )
    assert argv_res["ok"] is True
    assert argv_res["sentinel_0x7f"] is True and argv_res["tail_len_byte"] == DRI_ARGV_SENTINEL
    assert argv_res["used_argv"] is True
    assert argv_res["args"] == ["C:\\BIN\\TOOL.PRG", "--tau=0.12", "alpha", "beta", "gamma"]
    assert argv_res["dta_hazard"] is True
    assert argv_res["base_env_preserved"] == ["PATH=C:\\BIN", "HOME=C:\\"]
    _assert_constitutional(argv_res)

    # Relocated DTA clears hazard; non-0x7F tail falls back safely even if ARGV= present in env
    rc_pk, tail_raw, env_raw = gd.argv_pack("C:\\BIN\\TOOL.PRG", ["one", "two"])
    assert rc_pk == DRI_GD_E_OK
    bad_tail = bytearray(128)
    msg = b"foo bar\r"
    bad_tail[0] = len(msg)
    bad_tail[1 : 1 + len(msg)] = msg
    fb = gd.argv_parse(bad_tail, env_raw, dta_addr=0x00102000, basepage_addr=0x00100000)
    assert fb["used_argv"] is False and fb["dta_hazard"] is False and fb["args"] == ["foo", "bar"]

    # DRI 0x601A parser & relocation (both DRI-14B and MWC l.out + 0x01 jump byte)
    prg_dri = _build_test_prg(mwc_symbols=False, include_jump_254=True)
    ins_dri = gd.inspect_prg_bytes(prg_dri, text_base=0x00200000)
    assert ins_dri["ok"] is True and ins_dri["magic_hex"] == "0x601A"
    assert ins_dri["sym_format_name"] == "DRI-14B" and ins_dri["sym_count"] == 2
    assert ins_dri["fixup_count"] == 3
    rc_r, seg_bytes, fxc = gd.prg_relocate(prg_dri, text_base=0x00200000)
    assert rc_r == DRI_GD_E_OK and fxc == 3
    assert struct.unpack_from(">I", seg_bytes, 2)[0] == 0x00200010
    assert struct.unpack_from(">I", seg_bytes, 8)[0] == 0x00200020
    assert struct.unpack_from(">I", seg_bytes, 264)[0] == 0x00200040

    prg_mwc = _build_test_prg(mwc_symbols=True, include_jump_254=False)
    ins_mwc = gd.inspect_prg_bytes(prg_mwc, text_base=0x00100000)
    assert ins_mwc["ok"] is True and ins_mwc["sym_format_name"] == "MWC-l.out" and ins_mwc["sym_count"] == 2
    assert gd.inspect_prg_bytes(b"NOT_A_PRG_FILE_000000000000000000")["rc"] == DRI_GD_EPLFMT

    # BPB & FAT12/FAT16 LSN math
    bpb = DriBpb(recsiz=512, clsiz=2, clsizb=1024, rdlen=7, fsiz=5, fatrec=6, datrec=18, numcl=711, bflags=0)
    assert gd.bpb_first_fat_sector(bpb) == 1
    assert gd.bpb_root_dir_sector(bpb) == 11
    assert gd.bpb_cluster_to_lsn(bpb, 2) == 18
    assert gd.bpb_cluster_to_lsn(bpb, 5) == 24
    assert gd.fat_is_eof(0x0FF8, False) is True and gd.fat_is_eof(0x0FF7, False) is False
    assert gd.fat_is_eof(0xFFF8, True) is True and gd.fat_is_eof(0x0FF8, True) is False

    # VBI 8-slot queue & CODEHeads 11 Commandments audit
    rc_v, sl0 = gd.vbi_install(0x00020000)
    assert rc_v == DRI_GD_E_OK and sl0 == 0
    assert gd.vbi_remove(0x00020000) == DRI_GD_E_OK
    rep_ok = gd.audit_codeheads(("ZOE1", "GEM4", "XHDI"), vbi_handlers=(0x00020000, 0x00020100))
    assert rep_ok["compliant"] is True and rep_ok["vbi_slots_used"] == 2 and rep_ok["violations"] == 0
    rep_dup = gd.audit_codeheads(("ZOE1", "ZOE1"), trap13_target=0x00010000)
    assert rep_dup["compliant"] is False and rep_dup["no_duplicate_id"] is False and rep_dup["trap13_guards_trap2"] is False


def test_python_gemdos_process_kernel_pexec_modes_argv_and_prg_relocation() -> None:
    assert (PE_LOADGO, PE_BASEPAGE, PE_GO_FREE, ARGV_SENTINEL, GEMDOS_MAX_MALLOC_BLOCKS) == (0, 5, 6, 0x7F, 20)
    ker = GemdosProcessKernel()

    # 0x7F ARGV= pack & parse + DTA-at-0x80 collision detection
    packed = ker.pack_argv_env("C:\\BIN\\GEM.PRG", ["--mode=verify", "item1", "item2"], base_env={"PATH": "C:\\BIN"})
    assert packed["ok"] is True and packed["sentinel_0x7f"] is True and packed["tail_len_byte"] == 0x7F
    parsed_haz = ker.parse_argv_env(packed["tail"], packed["env_bytes"], dta_addr=0x00100080, basepage_addr=0x00100000)
    assert parsed_haz["used_argv"] is True and parsed_haz["dta_collides_cmdlin"] is True
    assert parsed_haz["args"] == ["C:\\BIN\\GEM.PRG", "--mode=verify", "item1", "item2"]
    parsed_safe = ker.parse_argv_env(packed["tail"], packed["env_bytes"], dta_addr=0x00104000, basepage_addr=0x00100000)
    assert parsed_safe["dta_collides_cmdlin"] is False

    # PE_LOADGO (0) with valid 0x601A PRG bytes + rejection of invalid magic
    prg_raw = _build_test_prg(mwc_symbols=True)
    r_bad = ker.pexec(PE_LOADGO, path="BAD.PRG", prg_bytes=b"BAD_MAGIC" * 8)
    assert r_bad["ok"] is False and r_bad["rc"] == -66

    r_lg = ker.pexec(PE_LOADGO, path="GOOD.PRG", prg_bytes=prg_raw, text_base=0x00100000)
    assert r_lg["ok"] is True and r_lg["mode"] == PE_LOADGO and r_lg["executed"] is True
    assert r_lg["prg_info"]["magic_hex"] == "0x601A" and r_lg["prg_info"]["fixup_count"] == 2
    assert r_lg["prg_info"]["sym_format_name"] == "MWC-l.out"
    parent_pid = r_lg["pid"]

    # PE_BASEPAGE (5) -> PE_GO_FREE (6) ownership transfer -> terminate_process reclaims cleanly
    r_bp = ker.pexec(PE_BASEPAGE, path="CHILD.PRG", parent_pid=parent_pid)
    assert r_bp["ok"] is True and r_bp["mode"] == PE_BASEPAGE and r_bp["tpa_owner_pid"] == parent_pid
    child_bp = r_bp["basepage"]
    assert len(ker.arena_blocks_for(child_bp.pid)) == 0
    r_go6 = ker.pexec(PE_GO_FREE, basepage=child_bp)
    assert r_go6["ok"] is True and r_go6["mode"] == PE_GO_FREE and r_go6["ownership_transferred"] is True
    assert len(ker.arena_blocks_for(child_bp.pid)) == 1
    term_c = ker.terminate_process(child_bp.pid, exit_code=0)
    assert term_c["ok"] is True and len(ker.arena_blocks_for(child_bp.pid)) == 0

    # Verify PE_LOAD -> unverified PE_GO_FREE is still refused while verified succeeds
    r_ld = ker.pexec(PE_LOAD, path="VER.PRG", prg_bytes=prg_raw, parent_pid=parent_pid)
    assert r_ld["ok"] is True and ker.pexec(PE_GO_FREE, basepage=r_ld["basepage"])["ok"] is False
    assert ker.verify_basepage_sha384(r_ld["pid"], r_ld["image_sha384"])["verified"] is True
    assert ker.pexec(PE_GO_FREE, basepage=r_ld["basepage"])["ok"] is True

    # 20-block TOS Malloc cap enforced on parent_pid
    # parent_pid currently owns 1 TPA block -> 19 mxallocs succeed, 20th fails
    for _ in range(19):
        assert ker.mxalloc(parent_pid, 64)["ok"] is True
    assert ker.mxalloc(parent_pid, 64)["ok"] is False


def test_xhdi_110_all_15_opcodes_unixmode_and_desktop_inf() -> None:
    xu = XhdiUnixC99()
    assert xu.size() == 1020

    flags = (
        DRI_XH_TARGET_STOPPABLE
        | DRI_XH_TARGET_REMOVABLE
        | DRI_XH_TARGET_LOCKABLE
        | DRI_XH_TARGET_EJECTABLE
    )
    assert xu.add_target(8, 0, 512, 65536, flags, "QUANTUM-ST-32MB") == DRI_XH_OK
    assert xu.add_dev(2, 8, 0, 64, 32768, "BGM") == DRI_XH_OK

    # Opcode 0..14 exhaustive test
    assert xu.dispatch_opcode(0)["version"] == DRI_XHDI_VERSION_110
    assert xu.dispatch_opcode(1, major=8, minor=0)["product_name"] == "QUANTUM-ST-32MB"

    res_key = xu.reserve(8, 0, 1, 0)  # Opcode 2: XHReserve
    assert res_key > 0
    assert xu.reserve(8, 0, 1, 0) == DRI_XH_EACCDN  # already reserved
    assert xu.lock(8, 0, 1, key=0) == DRI_XH_EACCDN  # wrong key
    assert xu.dispatch_opcode(3, major=8, minor=0, do_lock=1, key=res_key)["ok"] is True  # Opcode 3: XHLock
    assert xu.eject(8, 0, 1, key=res_key) == DRI_XH_EACCDN  # locked blocks eject!
    assert xu.dispatch_opcode(4, major=8, minor=0, do_stop=1, key=res_key)["ok"] is True  # Opcode 4: XHStop
    assert xu.dispatch_opcode(6)["drv_map"] == (1 << 2)  # Opcode 6: XHDrvMap (C:)
    assert xu.dispatch_opcode(7, bios_dev=2)["partid"] == "BGM"  # Opcode 7: XHInqDev
    assert xu.dispatch_opcode(8)["driver_name"] == "DRI-XHDI"  # Opcode 8: XHInqDriver
    op9 = xu.dispatch_opcode(9, new_cookie=0x5A4F4531)  # Opcode 9: XHNewCookie (German xhdispec.txt)
    assert op9["ok"] is True and op9["chain_count"] == 1
    op10 = xu.dispatch_opcode(10, major=8, minor=0, rwflag=0, recno=64, count=8)  # Opcode 10: auto-restarts stopped drive
    assert op10["ok"] is True and op10["rw_reads"] == 8 and xu.ctx.targets[0].stopped == 0
    assert xu.dispatch_opcode(11, major=8, minor=0)["blocksize"] == 512  # Opcode 11: XHInqTarget2
    assert xu.dispatch_opcode(12, bios_dev=2)["start_sector"] == 64  # Opcode 12: XHInqDev2
    assert xu.dispatch_opcode(13)["rc"] == DRI_XH_EINVFN  # Opcode 13: XHDriverSpecial
    op14 = xu.dispatch_opcode(14, major=8, minor=0)  # Opcode 14: XHGetCapacity
    assert op14["ok"] is True and op14["blocks"] == 65536 and op14["blocksize"] == 512

    # Unlock -> Opcode 5: XHEject -> Release
    assert xu.lock(8, 0, 0, key=res_key) == DRI_XH_OK
    assert xu.dispatch_opcode(5, major=8, minor=0, do_eject=1, key=res_key)["ok"] is True
    assert xu.reserve(8, 0, 0, key=res_key) == DRI_XH_OK

    # XHMakeName & IDE error priority mapping
    assert xu.make_name(0, 1, 128) == "ACSI.0.1.128"
    assert xu.make_name(8, 0, 64) == "SCSI.0.0.64"
    assert xu.make_name(16, 0, 0) == "IDE.0.0"
    assert xu.make_name(64, 0, 0) == "FD.0.0"
    assert xu.map_ide_error(0x00) == 0
    assert xu.map_ide_error(0x02) == -206  # Track 0 highest priority
    assert xu.map_ide_error(0x01) == -219  # DAM
    assert xu.map_ide_error(0x80) == -216  # Bad block

    # $UNIXMODE canonical translations
    um = xu.unixmode_parse_env("/._drCL")
    assert xu.unixmode_to_gemdos(um, "foo.c.z") == (DRI_XH_OK, "FOO.C_Z")
    assert xu.unixmode_to_gemdos(um, "foo.c.bak") == (DRI_XH_OK, "FOO_C.BAK")
    assert xu.unixmode_to_gemdos(um, "a.b.c.d") == (DRI_XH_OK, "A_B.C_D")
    assert xu.unixmode_to_gemdos(um, ".login") == (DRI_XH_OK, "_LOGIN")
    assert xu.unixmode_to_gemdos(um, "/dev/console") == (DRI_XH_OK, "CON:")
    assert xu.unixmode_add_dir_entry(um, "proj\t/usr/src/proj\tA") == DRI_XH_OK
    assert xu.unixmode_to_gemdos(um, "proj") == (DRI_XH_OK, "C:\\USR\\SRC\\PROJ")

    # DESKTOP.INF reverse-order matcher (bottom-to-top precedence) & #E dclick 5..7 hazard
    dinf_safe = (
        "#E 1A 01\r\n"
        "#W 00 00 02 02 20 10 01 C:\\*.*@\r\n"
        "#W 00 00 04 04 20 10 01 D:\\SRC\\*.*@\r\n"
        "#F 03 04 C:\\BIN\\FIRST.PRG@ *.C@\r\n"
        "#F 03 04 C:\\BIN\\WINNER.PRG@ *.C@\r\n"
    )
    rc_d, d_obj, parsed_d = xu.dinf_parse(dinf_safe)
    assert rc_d == DRI_XH_OK
    assert parsed_d["dclick_rate"] == 2 and parsed_d["mouse_disabled_hazard"] is False
    assert parsed_d["active_win_index"] == 1  # bottom-most open #W
    m = xu.dinf_match_file(d_obj, "KERNEL.C")
    assert m["ok"] is True and m["rule_idx"] == 1 and m["app"] == "C:\\BIN\\WINNER.PRG"

    # #E dclick rate 5, 6, 7 triggers TOS mouse-disabled hazard
    for bad_hex, expected_rate in (("1D", 5), ("1E", 6), ("1F", 7)):
        _, _, p_haz = xu.dinf_parse(f"#E {bad_hex} 01\r\n")
        assert p_haz["dclick_rate"] == expected_rate
        assert p_haz["mouse_disabled_hazard"] is True


def test_zero_em_dashes_in_gemdos_xhdi_test_and_stack() -> None:
    repo = Path(__file__).resolve().parents[1]
    for p in (
        repo / "src" / "caustic" / "gem_atari_stack.py",
        repo / "src" / "caustic" / "gem_aes_kernel.py",
        Path(__file__),
    ):
        assert "\u2014" not in p.read_text(encoding="utf-8"), f"Em dash found in {p}"
