"""Comprehensive verification suite for `caustic.gem_protocols`.

Validates all 8 deliverables of Track 2 (`contract: "gem-ecosystem-protocols/v1.0"`):
  1. OLGA (Object Linking for GEM Applications - TOS_HYP 15.8)
  2. MultiTOS Drag & Drop Pipe Broker (AP_DRAGDROP + U:\\PIPE\\DRAGDROP.xx)
  3. AV / VA Inter-Application & Desktop Shell Server (TOS_HYP 15.1)
  4. GEMScript (GS_* 0x1350..0x1358) & SSP (0x126F..0x1274)
  5. BubbleGEM, DHST, Font (xFSL), & Virtual Screen (VSCR) Micro-Protocols
  6. XCONTROL .CPX Hot-Loadable Control Panel Applet Host + 4 built-in .CPX applets
  7. 6-Format GEM Scrap Clipboard + Cross-OS CLIPBRD Bridge + GemPifLaunchSpec Leases
  8. Unified GemEcosystemProtocolBus + SHA-384 receipts + Constitutional Invariants
"""
from __future__ import annotations

import json
from pathlib import Path
import struct

import pytest

from caustic.ccpm_kernel import GemAesVdiBridge
from caustic.gem_protocols import (
    AP_DRAGDROP,
    AV_ACCWINDOPEN,
    AV_EXIT,
    AV_GETSTATUS,
    AV_OPENWIND,
    AV_PATH_UPDATE,
    AV_PROTOKOLL,
    AV_SENDKEY,
    AV_STARTPROG,
    AV_STATUS,
    AV_WHAT_IZIT,
    BGEM_COOKIE,
    BGS7_MOUSE,
    BGS7_USRHIDE,
    BUBBLEGEM_ACK,
    BUBBLEGEM_ASKFONT,
    BUBBLEGEM_FONT,
    BUBBLEGEM_HIDE,
    BUBBLEGEM_REQUEST,
    BUBBLEGEM_SHOW,
    CONSTITUTIONAL_FLAGS,
    CPX_FLAG_BOOT_INIT,
    CPX_FLAG_RESIDENT,
    CPX_FLAG_SET_ONLY,
    CPX_HEADER_SIZE,
    CPX_MAGIC,
    CPX_RESIDENT_BUFFER_SIZE,
    DD_CLIPBOARD,
    DD_EXT,
    DD_LEN,
    DD_NAK,
    DD_OK,
    DD_PREFERRED_FORMATS,
    DD_PRINTER,
    DD_TRASH,
    DHST_ACK,
    DHST_ADD,
    DHST_COOKIE,
    FONT_ACK,
    FONT_CHANGED,
    FONT_SELECT,
    GEM_PROTOCOLS_CONTRACT,
    GSACK_OK,
    GSACK_UNKNOWN,
    GS_ACK,
    GS_CLOSEMACRO,
    GS_COMMAND,
    GS_MACRO,
    GS_OPENMACRO,
    GS_QUIT,
    GS_REPLY,
    GS_REQUEST,
    GS_WRITE,
    OLE_EXIT,
    OLE_INIT,
    OLE_NEW,
    OLGA_ACK,
    OLGA_CLOSEDOC,
    OLGA_GETOBJECTS,
    OLGA_INIT,
    OLGA_LINK,
    OLGA_LINKBROKEN,
    OLGA_LINKRENAMED,
    OLGA_OPENDOC,
    OLGA_RENAMELINK,
    OLGA_START,
    OLGA_UNLINK,
    OLGA_UPDATE,
    OLGA_UPDATED,
    OLS_EXTENSION,
    OLS_NAME,
    OLS_TYPE,
    OL_CLIENT,
    OL_SERVER,
    SCRAP_BIT_CSV,
    SCRAP_BIT_DCA,
    SCRAP_BIT_GEM,
    SCRAP_BIT_IMG,
    SCRAP_BIT_TXT,
    SCRAP_BIT_USR,
    SSP_CONTEXTPOPUP,
    SSP_CONTEXTREQUEST,
    SSP_DISPLAYINFO,
    SSP_DISPLAYMESSAGE,
    SSP_SENDFILE,
    SSP_SPASA,
    SSP_SPASI,
    SSP_SRASR,
    SSP_SSA,
    SSP_SSIR,
    SSP_SSUR,
    SSP_STATUSDISPLAY,
    VA_DRAGACCWIND,
    VA_OB_FILE,
    VA_OB_TRASHCAN,
    VA_OB_UNKNOWN,
    VA_OB_WINDOW,
    VA_PROTOSTATUS,
    VA_SETSTATUS,
    VA_START,
    VA_THAT_IZIT,
    VSCR_COOKIE,
    XFONT_CHANGED,
    AvVaDesktopServer,
    BubbleGemDaemon,
    CpxControlPanelHost,
    CpxHeader,
    CpxInfo,
    DhstLedger,
    DragDropBroker,
    FontProtocolHub,
    FontSpec,
    GemEcosystemProtocolBus,
    GemPifLaunchSpec,
    GemScrapClipboard,
    GemScriptBroker,
    HostClipboardBridge,
    OlgaEvent,
    OlgaManager,
    PifResourceLeaseManager,
    SspServiceBroker,
    VirtualScreenGeometry,
    av_format_args,
    av_parse_args,
    av_quote_arg,
    decode_dd_ext_tag,
    decode_gs_command_line,
    encode_dd_ext_tag,
    encode_gs_command_line,
    pack_dd_format_table,
    pack_dd_header,
    seal_receipt,
    sha384_bytes,
    unpack_dd_format_table,
    unpack_dd_header,
    verify_receipt,
)

REPO_ROOT = Path(__file__).resolve().parents[1]


# ---------------------------------------------------------------------------
# 0. Contract, Constitutional Invariants, Receipt Sealing, Zero Em-Dash Guard
# ---------------------------------------------------------------------------


def test_contract_receipts_constitutional_invariants_and_zero_em_dashes() -> None:
    assert GEM_PROTOCOLS_CONTRACT == "gem-ecosystem-protocols/v1.0"
    assert CONSTITUTIONAL_FLAGS == {
        "advisory_only": True,
        "clinical_action_authorized": False,
        "cure_claim": False,
        "wet_lab_validation_required": True,
        "sentience_claimed": False,
        "zoe_clone_claimed": False,
        "l5_agi_qualified": False,
    }

    rec = seal_receipt({"ok": True, "metric": "A_tau(p)", "value": 2})
    assert verify_receipt(rec)

    tampered = dict(rec)
    tampered["value"] = 99
    assert not verify_receipt(tampered)

    bad_const = dict(rec)
    bad_const["constitutional"] = {**CONSTITUTIONAL_FLAGS, "advisory_only": False}
    assert not verify_receipt(bad_const)

    # Zero U+2014 em dashes across owned files
    for rel in ("src/caustic/gem_protocols.py", "tests/test_gem_protocols.py"):
        raw = (REPO_ROOT / rel).read_text(encoding="utf-8")
        assert "\u2014" not in raw, f"U+2014 em dash detected in {rel}"


# ---------------------------------------------------------------------------
# 1. OLGA (Object Linking for GEM Applications - TOS_HYP 15.8)
# ---------------------------------------------------------------------------


def test_olga_opcodes_hot_linking_sha384_updates_and_broken_links(tmp_path: Path) -> None:
    # Verify all 16 canonical OLGA/OLE opcodes
    assert (OLE_INIT, OLE_EXIT, OLE_NEW) == (0x4950, 0x4951, 0x4952)
    assert (OLGA_INIT, OLGA_UPDATE, OLGA_ACK) == (0x1236, 0x1238, 0x1239)
    assert (OLGA_OPENDOC, OLGA_CLOSEDOC, OLGA_LINK, OLGA_UNLINK) == (0x123B, 0x123C, 0x123D, 0x123E)
    assert (OLGA_UPDATED, OLGA_RENAMELINK, OLGA_LINKRENAMED) == (0x123F, 0x1240, 0x1241)
    assert (OLGA_GETOBJECTS, OLGA_LINKBROKEN, OLGA_START) == (0x1242, 0x1245, 0x1246)

    aes = GemAesVdiBridge()
    olga = OlgaManager(aes_bridge=aes)

    deck_events: list[OlgaEvent] = []
    pub_events: list[OlgaEvent] = []

    r1 = olga.ole_init(10, "Artline", role_mask=OL_SERVER, xacc_group="VG", extensions=("GEM", "IMG"))
    r2 = olga.ole_init(20, "PresentationDeck", role_mask=OL_CLIENT, callback=deck_events.append)
    r3 = olga.ole_init(30, "DesktopPublisher", role_mask=OL_CLIENT, callback=pub_events.append)
    assert verify_receipt(r1) and verify_receipt(r2) and verify_receipt(r3)

    # Broadcast manager reattach
    new_rec = olga.ole_new(manager_id=1)
    assert verify_receipt(new_rec)
    assert set(new_rec["notified_clients"]) == {10, 20, 30}

    # Open documents and link live on-disk artifact
    artifact = tmp_path / "simplex_plot.gem"
    artifact.write_bytes(b"VDI_META_V1_FRAME")
    sha_v1 = sha384_bytes(b"VDI_META_V1_FRAME")

    assert olga.open_doc(20, 1)["ok"]
    assert olga.open_doc(30, 1)["ok"]
    lk1 = olga.link(20, 1, artifact)
    lk2 = olga.link(30, 1, artifact)
    assert lk1["ok"] and lk1["link"]["sha384"] == sha_v1
    assert lk2["ok"] and lk2["link"]["sha384"] == sha_v1

    # Verify AES mirror messages landed in GemAesVdiBridge pipe
    aes_msg = aes.appl_read(20)
    assert aes_msg is not None and aes_msg[0] == OLGA_INIT

    # Query registered objects & start server by type, extension, and name
    objs = olga.get_objects(20)
    assert objs["ok"] and len(objs["servers"]) == 1 and len(objs["links"]) == 2
    assert olga.start_server(20, OLS_TYPE, "VG")["launch"]["server_app_name"] == "Artline"
    assert olga.start_server(20, OLS_EXTENSION, ".gem")["launch"]["server_app_id"] == 10
    assert olga.start_server(20, OLS_NAME, "Artline", cmd_line=str(artifact))["ok"]
    assert not olga.start_server(20, OLS_EXTENSION, ".xyz")["ok"]

    # Modify artifact on disk -> check_links() dispatches OLGA_UPDATED to both clients
    artifact.write_bytes(b"VDI_META_V2_RECALIBRATED")
    sha_v2 = sha384_bytes(b"VDI_META_V2_RECALIBRATED")
    chk = olga.check_links()
    assert chk["ok"] and chk["updated_count"] == 2 and chk["broken_count"] == 0
    assert any(ev.opcode == OLGA_UPDATED and ev.sha384 == sha_v2 and ev.previous_sha384 == sha_v1 for ev in deck_events)
    assert any(ev.opcode == OLGA_UPDATED and ev.sha384 == sha_v2 for ev in pub_events)

    # Server explicit notify_update with matching SHA-384
    artifact.write_bytes(b"VDI_META_V3_FINAL")
    sha_v3 = sha384_bytes(b"VDI_META_V3_FINAL")
    upd = olga.notify_update(10, artifact, expected_sha384=sha_v3)
    assert upd["ok"] and upd["notified_count"] == 2 and upd["artifact_sha384"] == sha_v3

    # Provenance mismatch triggers immediate OLGA_LINKBROKEN!
    bad_upd = olga.notify_update(10, artifact, expected_sha384="0" * 96)
    assert not bad_upd["ok"] and bad_upd["opcode"] == OLGA_LINKBROKEN
    assert bad_upd["reason"] == "PROVENANCE_MISMATCH"
    assert any(ev.opcode == OLGA_LINKBROKEN and ev.reason == "PROVENANCE_MISMATCH" for ev in deck_events)

    # Rename link cleanly to new on-disk artifact
    renamed = tmp_path / "simplex_plot_v3.gem"
    artifact.rename(renamed)
    ren_res = olga.rename_link(10, artifact, renamed)
    assert ren_res["ok"] and ren_res["opcode"] == OLGA_LINKRENAMED and ren_res["renamed_count"] == 2
    assert any(ev.opcode == OLGA_LINKRENAMED and ev.path == str(renamed.resolve()) for ev in pub_events)

    # Remove file on disk -> check_links() emits OLGA_LINKBROKEN immediately
    renamed.unlink()
    chk_broken = olga.check_links()
    assert not chk_broken["ok"] and chk_broken["broken_count"] == 2
    assert any(ev.opcode == OLGA_LINKBROKEN and ev.reason == "ARTIFACT_REMOVED" for ev in deck_events)

    # Linking a missing artifact emits OLGA_LINKBROKEN immediately
    missing = tmp_path / "does_not_exist.gem"
    miss_lk = olga.link(20, 1, missing)
    assert not miss_lk["ok"] and miss_lk["opcode"] == OLGA_LINKBROKEN and miss_lk["error"] == "ARTIFACT_NOT_FOUND"

    # Unlink broken renamed links, then verify expected_digests provenance pin on artifact2
    assert olga.unlink(20, 1, renamed)["ok"]
    assert olga.close_doc(30, 1)["unlinked_count"] == 1

    # check_links with mismatched expected_digests triggers PROVENANCE_MISMATCH
    artifact2 = tmp_path / "trace_embed.json"
    artifact2.write_text('{"phi4":0.77}\n', encoding="utf-8")
    assert olga.link(20, 1, artifact2)["ok"]
    pin_fail = olga.check_links(expected_digests={str(artifact2): "a" * 96})
    assert not pin_fail["ok"] and pin_fail["broken_count"] == 1
    assert pin_fail["broken_events"][0]["reason"] == "PROVENANCE_MISMATCH"
    # Re-checking without bad pin recovers link status to ACTIVE
    assert olga.check_links()["ok"]

    # Rename to missing target emits OLGA_LINKBROKEN
    bad_ren = olga.rename_link(10, artifact2, tmp_path / "missing_target.json")
    assert not bad_ren["ok"] and bad_ren["opcode"] == OLGA_LINKBROKEN
    assert olga.unlink(20, 1, artifact2)["ok"]

    # ole_exit cleanup
    assert olga.ole_exit(20)["ok"]
    snap = olga.snapshot()
    assert verify_receipt(snap) and snap["link_count"] == 0


# ---------------------------------------------------------------------------
# 2. MultiTOS Drag & Drop Pipe Broker (AP_DRAGDROP + U:\PIPE\DRAGDROP.xx)
# ---------------------------------------------------------------------------


def test_dragdrop_table_deadlock_guard_and_full_state_machine() -> None:
    assert AP_DRAGDROP == 63
    assert (DD_OK, DD_NAK, DD_EXT, DD_LEN, DD_TRASH, DD_PRINTER, DD_CLIPBOARD) == (0, 1, 2, 3, 4, 5, 6)
    assert DD_PREFERRED_FORMATS == ("ARGS", "PATH", ".GEM", ".IMG", ".TXT", ".JSON", ".TRC", ".PTS")

    # 32-byte preferred-format table round-trip (8 x 4-byte ASCII tags)
    table32 = pack_dd_format_table(DD_PREFERRED_FORMATS)
    assert len(table32) == 32
    assert unpack_dd_format_table(table32) == list(DD_PREFERRED_FORMATS)
    assert encode_dd_ext_tag(".JSON") == b"JSON"
    assert decode_dd_ext_tag(b"JSON") == ".JSON"

    # Binary header round-trip
    hdr = pack_dd_header(".TRC", 4096, object_name="Inference Trace", filename="trace_001.trc")
    parsed = unpack_dd_header(hdr)
    assert parsed["format"] == ".TRC" and parsed["data_size"] == 4096
    assert parsed["object_name"] == "Inference Trace" and parsed["filename"] == "trace_001.trc"

    aes = GemAesVdiBridge()
    dd = DragDropBroker(aes_bridge=aes)
    received: list[dict[str, object]] = []
    dd.register_target(
        101,
        "Diagnostics",
        window_handles=(7,),
        preferred_formats=(".JSON", ".TRC", ".TXT"),
        max_payload_bytes=1024,
        handler=lambda d: (received.append(d) or {"accepted": True}),
    )

    # Deadlock prevention: holding BEG_UPDATE refuses drop with DD_NAK!
    aes.wind_update("BEG_UPDATE", owner_pid=50)
    blocked = dd.initiate_drop(50, 101, 7, 120, 240, ".JSON", b'{"A_tau":2}')
    assert not blocked["ok"] and blocked["status"] == DD_NAK
    assert blocked["deadlock_prevented"] is True and blocked["reason"] == "WIND_UPDATE_LOCK_HELD"
    aes.wind_update("END_UPDATE")

    # Holding BEG_MCTRL also refuses drop!
    aes.wind_update("BEG_MCTRL", owner_pid=50)
    blocked_mc = dd.initiate_drop(50, 101, 7, 120, 240, ".JSON", b'{"A_tau":2}')
    assert not blocked_mc["ok"] and blocked_mc["status"] == DD_NAK and blocked_mc["deadlock_prevented"] is True
    aes.wind_update("END_MCTRL")

    # Normal DD_OK transfer with SHA-384 receipt
    payload = b'{"A_tau":1,"Phi_4":0.82,"D_JS":0.04}'
    ok_res = dd.initiate_drop(
        50,
        101,
        7,
        320,
        180,
        ".JSON",
        payload,
        object_name="Distributional Metrics",
        filename="metrics.json",
    )
    assert verify_receipt(ok_res)
    assert ok_res["ok"] and ok_res["status"] == DD_OK
    assert ok_res["pipe_name"].startswith("U:\\PIPE\\DRAGDROP.")
    assert ok_res["ap_dragdrop_msg"][0] == AP_DRAGDROP
    assert ok_res["payload_sha384"] == sha384_bytes(payload)
    assert len(received) == 1 and received[0]["payload"] == payload

    # DD_EXT rejection when unsupported format has no fallback
    ext_res = dd.initiate_drop(50, 101, 7, 10, 10, ".IMG", b"IMGDATA")
    assert not ext_res["ok"] and ext_res["status"] == DD_EXT

    # DD_EXT -> fallback format negotiation -> DD_OK!
    fb_res = dd.initiate_drop(
        50,
        101,
        7,
        10,
        10,
        ".IMG",
        b"IMGDATA",
        fallback_payloads={".TXT": "fallback-text-metrics"},
    )
    assert fb_res["ok"] and fb_res["status"] == DD_OK and fb_res["format"] == ".TXT"
    assert "DD_EXT" in fb_res["state_trace"] and "DD_OK" in fb_res["state_trace"]

    # DD_LEN rejection when payload exceeds max_payload_bytes
    len_res = dd.initiate_drop(50, 101, 7, 10, 10, ".TXT", b"X" * 2048)
    assert not len_res["ok"] and len_res["status"] == DD_LEN

    # DD_NAK on unknown target / wrong window handle
    assert dd.initiate_drop(50, 999, 1, 0, 0, ".TXT", b"hi")["status"] == DD_NAK
    assert dd.initiate_drop(50, 101, 99, 0, 0, ".TXT", b"hi")["status"] == DD_NAK

    # Special targets: DD_TRASH, DD_PRINTER, DD_CLIPBOARD
    dd.register_target(201, "Trash", window_handles=(1,), special_target="TRASH")
    dd.register_target(202, "Printer", window_handles=(2,), special_target="PRINTER")
    dd.register_target(203, "Clipboard", window_handles=(3,), special_target="CLIPBOARD")
    assert dd.initiate_drop(50, 201, 1, 5, 5, "PATH", "/tmp/old.trc")["status"] == DD_TRASH
    assert dd.initiate_drop(50, 202, 2, 5, 5, ".GEM", b"META")["status"] == DD_PRINTER
    assert dd.initiate_drop(50, 203, 3, 5, 5, ".TXT", "clip")["status"] == DD_CLIPBOARD
    assert verify_receipt(dd.snapshot())


# ---------------------------------------------------------------------------
# 3. AV / VA Inter-Application & Desktop Shell Server (TOS_HYP 15.1)
# ---------------------------------------------------------------------------


def test_av_va_desktop_server_quoting_single_instance_and_hit_testing() -> None:
    assert (AV_PROTOKOLL, VA_PROTOSTATUS, AV_GETSTATUS, AV_STATUS) == (0x4700, 0x4701, 0x4703, 0x4704)
    assert (AV_SENDKEY, VA_START, AV_OPENWIND, AV_STARTPROG) == (0x4710, 0x4711, 0x4720, 0x4722)
    assert (AV_ACCWINDOPEN, VA_DRAGACCWIND, AV_PATH_UPDATE, AV_WHAT_IZIT, AV_EXIT) == (
        0x4724,
        0x4725,
        0x4730,
        0x4732,
        0x4736,
    )

    # Single-quote escaping per AV specification
    sample_args = [
        "/home/cowboy/traces/run 01.trc",
        "O'Reilly's Benchmark",
        "simple_token",
        "",
        "two  spaces 'and' quotes",
    ]
    quoted_tail = av_format_args(sample_args)
    assert av_quote_arg("simple_token") == "simple_token"
    assert av_quote_arg("O'Reilly") == "'O''Reilly'"
    assert av_parse_args(quoted_tail) == sample_args

    av = AvVaDesktopServer()
    va_received: list[list[str]] = []
    drag_received: list[list[str]] = []
    keys_seen: list[tuple[int, int, int]] = []
    paths_seen: list[tuple[str, int]] = []

    av.register_key_handler(lambda sid, ks, kc: keys_seen.append((sid, ks, kc)))
    av.register_path_watcher(lambda p, rev: paths_seen.append((p, rev)))

    proto = av.av_protokoll(
        11,
        "DIAGNOST",
        va_start_handler=lambda args, _q: va_received.append(args),
        drag_handler=lambda _wh, _x, _y, ps: drag_received.append(ps),
    )
    assert verify_receipt(proto) and proto["opcode"] == VA_PROTOSTATUS and proto["quoting_supported"] is True

    # Status set/get
    assert av.av_status(11, "calibrated:tau=0.12")["ok"]
    gs = av.av_getstatus(11)
    assert gs["opcode"] == VA_SETSTATUS and gs["status"] == "calibrated:tau=0.12"

    # Key forwarding
    sk = av.av_sendkey(11, 0x04, 0x2010)
    assert sk["ok"] and keys_seen == [(11, 0x04, 0x2010)]

    # VA_START passes args to running instance without spawning a duplicate
    vs = av.va_start(1, "DIAGNOST", ["/tmp/my trace.trc", "check's"])
    assert vs["ok"] and vs["opcode"] == VA_START and vs["spawned_new"] is False
    assert va_received[-1] == ["/tmp/my trace.trc", "check's"]

    # AV_STARTPROG reuses running instance via VA_START, spawns new for unknown app
    reuse = av.av_startprog(1, "DIAGNOST", ["/tmp/second trace.trc"])
    assert reuse["ok"] and reuse["spawned_new"] is False and reuse["delegated_via"] == "VA_START"
    fresh = av.av_startprog(1, "ARTLINE", ["/tmp/vector.gem"])
    assert fresh["ok"] and fresh["spawned_new"] is True

    # Open dir window + path update notification
    ow = av.av_openwind(11, "/home/cowboy/traces", wildcard="*.trc")
    assert ow["ok"] and not ow["already_open"]
    pu = av.av_path_update(11, "/home/cowboy/traces")
    assert pu["ok"] and pu["revision"] == 1 and paths_seen == [("/home/cowboy/traces", 1)]

    # Accessory window registration + drag delivery + spatial AV_WHAT_IZIT hit-testing
    av.av_accwindopen(11, 42, rect=(100, 100, 400, 300), title="Diagnostics Simplex", z_order=20)
    av.register_desktop_object("trash-1", VA_OB_TRASHCAN, (20, 20, 64, 64), "Trash", classification="object", z_order=2)
    av.register_desktop_object("app-1", VA_OB_FILE, (20, 120, 64, 64), "Evals.app", classification="app", z_order=3)

    hit_win = av.av_what_izit(1, 200, 200)
    assert hit_win["opcode"] == VA_THAT_IZIT and hit_win["classification"] == "window"
    assert hit_win["object_type"] == VA_OB_WINDOW and hit_win["win_handle"] == 42

    hit_obj = av.av_what_izit(1, 30, 30)
    assert hit_obj["classification"] == "object" and hit_obj["object_type"] == VA_OB_TRASHCAN

    hit_app = av.av_what_izit(1, 30, 140)
    assert hit_app["classification"] == "app" and hit_app["object_type"] == VA_OB_FILE

    hit_desk = av.av_what_izit(1, 900, 800)
    assert hit_desk["classification"] == "desktop" and hit_desk["object_type"] == VA_OB_UNKNOWN

    drag_res = av.va_dragaccwind(1, 42, 220, 220, ["/tmp/proof packet.json"])
    assert drag_res["ok"] and drag_received == [["/tmp/proof packet.json"]]

    # AV_EXIT removes client and its windows
    ex = av.av_exit(11)
    assert ex["ok"] and ex["removed_windows"] == [42]
    assert av.av_what_izit(1, 200, 200)["classification"] == "desktop"
    assert verify_receipt(av.snapshot())


# ---------------------------------------------------------------------------
# 4. GEMScript (GS_* 0x1350..0x1358) & SSP (0x126F..0x1274)
# ---------------------------------------------------------------------------


def test_gemscript_nul_wire_macro_capture_and_deterministic_replay(tmp_path: Path) -> None:
    assert (GS_REQUEST, GS_REPLY, GS_COMMAND, GS_ACK, GS_QUIT) == (0x1350, 0x1351, 0x1352, 0x1353, 0x1354)
    assert (GS_OPENMACRO, GS_MACRO, GS_WRITE, GS_CLOSEMACRO) == (0x1355, 0x1356, 0x1357, 0x1358)

    wire = encode_gs_command_line("SetThreshold", ["tau", "0.12"])
    assert wire == b"SetThreshold\x00tau\x000.12\x00\x00"
    assert decode_gs_command_line(wire) == ("SetThreshold", ["tau", "0.12"])
    with pytest.raises(ValueError):
        decode_gs_command_line(b"broken")

    gs = GemScriptBroker()
    state: dict[str, str] = {}

    def _set_param(args: list[str]) -> tuple[int, str]:
        state[args[0]] = args[1]
        return GSACK_OK, f"{args[0]}={args[1]}"

    def _boom(_args: list[str]) -> tuple[int, str]:
        raise RuntimeError("injected handler error")

    gs.register_app(
        77,
        "DiagnosticsEngine",
        commands={
            "SetParam": _set_param,
            "GetParam": lambda a: (GSACK_OK, state.get(a[0], "")),
            "Explode": _boom,
        },
    )

    req = gs.gs_request(1, 77)
    assert verify_receipt(req) and req["ok"] and req["opcode"] == GS_REPLY
    gs_id = req["gs_id"]

    # Built-in introspection & unknown command handling
    assert gs.gs_command(gs_id, "AppGetLongName")["result"] == "DiagnosticsEngine"
    assert gs.gs_command(gs_id, "CheckCommand", ["SetParam"])["result"] == "1"
    unk = gs.gs_command(gs_id, "NonexistentOp")
    assert not unk["ok"] and unk["ack_code"] == GSACK_UNKNOWN

    # Record macro (GS_OPENMACRO -> GS_COMMAND + GS_WRITE -> GS_CLOSEMACRO)
    macro_file = tmp_path / "calibrate.gsm.json"
    assert gs.gs_openmacro(gs_id, "calibrate_suite", file_path=macro_file)["ok"]
    assert gs.gs_command(gs_id, "SetParam", ["tau", "0.12"])["ok"]
    assert gs.gs_write(gs_id, "SetParam", ["phi4", "0.55"])["ok"]
    assert gs.gs_write(gs_id, "GetParam", ["tau"])["ok"]
    closed = gs.gs_closemacro(gs_id)
    assert verify_receipt(closed) and closed["step_count"] == 3
    tape_sha = closed["tape_sha384"]
    assert macro_file.is_file()

    # Deterministic replay twice -> identical replay_sha384!
    state.clear()
    rep1 = gs.gs_macro(gs_id, "calibrate_suite", expected_tape_sha384=tape_sha)
    assert verify_receipt(rep1) and rep1["ok"] and rep1["step_count"] == 3
    assert state == {"tau": "0.12", "phi4": "0.55"}

    state.clear()
    rep2 = gs.gs_macro(gs_id, "calibrate_suite", expected_tape_sha384=tape_sha)
    assert rep2["ok"] and rep2["replay_sha384"] == rep1["replay_sha384"]

    # Digest mismatch rejection
    bad_rep = gs.gs_macro(gs_id, "calibrate_suite", expected_tape_sha384="f" * 96)
    assert not bad_rep["ok"] and bad_rep["error"] == "TAPE_DIGEST_MISMATCH"

    assert gs.gs_quit(gs_id)["ok"]
    assert verify_receipt(gs.snapshot())


def test_ssp_six_step_handshake_and_isolated_simulation_mode() -> None:
    assert (SSP_SRASR, SSP_SSIR, SSP_SPASI, SSP_SSUR, SSP_SPASA, SSP_SSA) == (
        0x126F,
        0x1270,
        0x1271,
        0x1272,
        0x1273,
        0x1274,
    )
    assert (
        SSP_SENDFILE,
        SSP_STATUSDISPLAY,
        SSP_DISPLAYMESSAGE,
        SSP_CONTEXTREQUEST,
        SSP_CONTEXTPOPUP,
        SSP_DISPLAYINFO,
    ) == (0x0001, 0x0002, 0x0004, 0x0008, 0x0010, 0x0020)

    ssp = SspServiceBroker()
    ssp.register_sra(10, "BenchRunner")
    ssp.register_spa(
        20,
        "TraceRelaySPA",
        SSP_SENDFILE | SSP_STATUSDISPLAY | SSP_DISPLAYINFO,
        handler=lambda sf, p: {"delivered": True, "service_flag": sf, "file": p.get("path", "")},
    )

    tx = ssp.request_service(10, SSP_SENDFILE, {"path": "/tmp/run_01.trc"})
    assert verify_receipt(tx) and tx["ok"] and tx["isolated_simulation"] is False
    assert [s["opcode"] for s in tx["wire_trace"]] == [
        SSP_SRASR,
        SSP_SSIR,
        SSP_SPASI,
        SSP_SSUR,
        SSP_SPASA,
        SSP_SSA,
    ]
    assert tx["result"]["delivered"] is True

    # Missing SPA for unsupported capability
    miss = ssp.request_service(10, SSP_CONTEXTPOPUP, {"menu": "inspect"})
    assert not miss["ok"] and miss["error"] == "NO_SPA_FOR_SERVICE"

    # SPA rejecting init at SSP_SPASI
    ssp.register_spa(
        21,
        "BusySPA",
        SSP_DISPLAYMESSAGE,
        init_validator=lambda _tx, _sf: False,
    )
    rej = ssp.request_service(10, SSP_DISPLAYMESSAGE, {"msg": "busy test"})
    assert not rej["ok"] and rej["error"] == "SPA_INIT_REJECTED"

    # Built-in isolated simulation debug mode does NOT mutate production state
    tx_count_before = ssp.snapshot()["transaction_count"]
    sim = ssp.run_isolated_simulation(SSP_CONTEXTREQUEST, {"subject": "simplex_node"})
    assert verify_receipt(sim) and sim["ok"] and sim["isolated_simulation"] is True
    assert [s["opcode"] for s in sim["wire_trace"]] == [
        SSP_SRASR,
        SSP_SSIR,
        SSP_SPASI,
        SSP_SSUR,
        SSP_SPASA,
        SSP_SSA,
    ]
    assert ssp.snapshot()["transaction_count"] == tx_count_before


# ---------------------------------------------------------------------------
# 5. BubbleGEM, DHST, Font (xFSL), & Virtual Screen (VSCR) Micro-Protocols
# ---------------------------------------------------------------------------


def test_bubblegem_dhst_font_xfsl_and_vscr_micro_protocols(tmp_path: Path) -> None:
    # --- BubbleGEM ---
    assert (
        BUBBLEGEM_REQUEST,
        BUBBLEGEM_SHOW,
        BUBBLEGEM_ACK,
        BUBBLEGEM_ASKFONT,
        BUBBLEGEM_FONT,
        BUBBLEGEM_HIDE,
    ) == (0xBABA, 0xBABB, 0xBABC, 0xBABD, 0xBABE, 0xBABF)
    bg = BubbleGemDaemon()
    b = bg.show_bubble(
        10,
        420,
        260,
        "Distributional Gate Probe",
        flags=BGS7_MOUSE | BGS7_USRHIDE,
        provenance={"A_tau": 2, "Phi_4": 0.41, "D_JS": 0.19, "VPIN": 0.62, "receipt_sha384": "ab" * 48},
    )
    assert verify_receipt(b)
    assert b["modal_grab"] is False and b["usr_hide"] is True and b["follow_mouse"] is True
    assert "A_tau(p)=2" in b["text"] and "Phi_4(p)=0.41" in b["text"] and "D_JS=0.19" in b["text"]
    assert "VPIN=0.62" in b["text"] and "SHA-384:" in b["text"]
    assert bg.cookie_jar_entry()["cookie"] == BGEM_COOKIE and bg.cookie_jar_entry()["modal_grab"] is False

    bg.register_provider(5, lambda x, y, _ks: f"Coord ({x},{y})")
    req_b = bg.request_bubble(10, 5, 100, 120)
    assert req_b["ok"] and "Coord (100,120)" in req_b["bubble"]["text"]
    assert bg.set_font(7, 12)["ok"] and bg.ask_font(10)["font_pt"] == 12
    assert bg.hide_bubble(10)["was_visible"] is True

    # --- DHST ---
    assert (DHST_ADD, DHST_ACK, DHST_COOKIE) == (0xDADD, 0xDADE, "DHST")
    dhst_path = tmp_path / "dhst.json"
    doc_a = tmp_path / "trace_a.json"
    doc_a.write_text('{"trace":1}\n', encoding="utf-8")
    dhst = DhstLedger(storage_path=dhst_path, max_entries=3)
    add1 = dhst.dhst_add("Diagnostics", "/bin/diag", "trace_a.json", doc_a, artifact_kind="trace")
    assert verify_receipt(add1) and add1["opcode"] == DHST_ACK
    assert add1["entry"]["doc_sha384"] == sha384_bytes(doc_a.read_bytes())
    dhst.dhst_add("Diagnostics", "/bin/diag", "proof_1.json", tmp_path / "p1.json", artifact_kind="proof")
    dhst.dhst_add("Artline", "/bin/artline", "deck.gem", tmp_path / "d.gem", artifact_kind="deck")
    dhst.dhst_add("Artline", "/bin/artline", "deck2.gem", tmp_path / "d2.gem", artifact_kind="deck")
    assert len(dhst.recent(10)) == 3  # bounded to max_entries=3
    assert dhst.verify_integrity()["ok"] is True

    # Reload from disk and verify tamper detection
    dhst_reloaded = DhstLedger(storage_path=dhst_path, max_entries=3)
    assert dhst_reloaded.verify_integrity()["ok"] is True and len(dhst_reloaded.recent(10)) == 3
    raw_doc = json.loads(dhst_path.read_text(encoding="utf-8"))
    raw_doc["entries"][0]["docname"] = "TAMPERED"
    dhst_path.write_text(json.dumps(raw_doc), encoding="utf-8")
    tamper_load = dhst_reloaded.load()
    assert not tamper_load["ok"] and tamper_load["error"] == "LEDGER_TAMPER_DETECTED"

    # --- Font Protocol (xFSL) ---
    assert (FONT_CHANGED, FONT_SELECT, FONT_ACK, XFONT_CHANGED) == (0x7A18, 0x7A19, 0x7A1A, 0x7A1B)
    fhub = FontProtocolHub()
    seen_fonts: list[dict[str, object]] = []
    fhub.subscribe(10, "Diagnostics", callback=lambda p: (seen_fonts.append(p) or True))
    fhub.subscribe(20, "PresentationDeck", callback=lambda p: (seen_fonts.append(p) or True))

    fs_int = FontSpec(font_id=4, font_name="IBM Plex Mono", size_pt=12.0)
    r_int = fhub.font_select(10, 1, fs_int)
    assert verify_receipt(r_int) and r_int["ok"] and r_int["opcode_broadcast"] == FONT_CHANGED
    assert r_int["notified_count"] == 2

    fs_frac = FontSpec(font_id=5, font_name="GEM Vector Sans", size_pt=11.5)
    r_frac = fhub.font_select(10, 1, fs_frac)
    assert r_frac["ok"] and r_frac["opcode_broadcast"] == XFONT_CHANGED
    assert r_frac["font"]["fix31_pt"] == int(round(11.5 * 65536))

    # --- Virtual Screen (VSCR) ---
    vscr = VirtualScreenGeometry(viewport_w=1280, viewport_h=720, virtual_w=3840, virtual_h=2160)
    assert vscr.cookie_jar_entry()["cookie"] == VSCR_COOKIE
    vscr.set_viewport(1600, 900)
    dlg = vscr.center_dialog_in_viewport(400, 220)
    assert verify_receipt(dlg) and dlg["fully_visible"] is True
    assert dlg["x"] == 1600 + (1280 - 400) // 2 and dlg["y"] == 900 + (720 - 220) // 2
    assert vscr.is_rect_visible(dlg["x"], dlg["y"], dlg["w"], dlg["h"])

    # Oversized dialog clamps cleanly to viewport origin instead of going off-viewport
    huge = vscr.center_dialog_in_viewport(2000, 1500)
    assert huge["x"] == 1600 and huge["y"] == 900 and huge["exceeds_viewport"] is True


# ---------------------------------------------------------------------------
# 6. XCONTROL .CPX Hot-Loadable Control Panel Applet Host + 4 Built-In CPX
# ---------------------------------------------------------------------------


def test_cpx_512b_header_host_lifecycle_and_four_builtin_applets(tmp_path: Path) -> None:
    # Exact 512-byte CpxHeader binary round-trip
    hdr = CpxHeader(
        cpx_id="TEST",
        title_txt="Custom Applet",
        i_text="Custom",
        flags=CPX_FLAG_BOOT_INIT | CPX_FLAG_RESIDENT,
        buffer=b"STATE_PAYLOAD".ljust(CPX_RESIDENT_BUFFER_SIZE, b"\x00"),
    )
    packed = hdr.pack()
    assert len(packed) == CPX_HEADER_SIZE == 512
    unpacked = CpxHeader.unpack(packed)
    assert unpacked.magic == CPX_MAGIC
    assert unpacked.cpx_id == "TEST" and unpacked.title_txt == "Custom Applet"
    assert unpacked.is_resident and unpacked.is_boot_init and not unpacked.is_set_only
    assert unpacked.buffer.startswith(b"STATE_PAYLOAD")

    with pytest.raises(ValueError):
        CpxHeader.unpack(b"\x00" * 100)
    with pytest.raises(ValueError):
        CpxHeader.unpack(b"\xFF\xFF" + packed[2:])

    cfg_dir = tmp_path / "cpx_cfg"
    host = CpxControlPanelHost(config_dir=cfg_dir, load_builtins=True)
    boot = host.boot_init_all()
    assert verify_receipt(boot) and boot["initialized_count"] == 4
    assert boot["initialized"] == [
        "ebpf_policy.cpx",
        "lume_eq.cpx",
        "monitor_mode.cpx",
        "tau_calibration.cpx",
    ]

    # 1. tau_calibration.cpx
    t_res = host.call("tau_calibration.cpx", "set", {"tau": 0.15, "phi4_commit": 0.62, "save": True})
    assert verify_receipt(t_res) and t_res["ok"]
    assert t_res["state"]["tau"] == 0.15 and t_res["state"]["phi4_commit"] == 0.62
    buf_tauc = bytes(host.xcpb.Get_Buffer("TAUC"))
    assert len(buf_tauc) == 64 and buf_tauc[:4] == b"TAUC"
    assert struct.unpack_from("<d", buf_tauc, 4)[0] == pytest.approx(0.15)
    assert (cfg_dir / "tauc.cpx.json").is_file() and (cfg_dir / "tauc.cpx.buf").is_file()

    # 2. lume_eq.cpx
    eq_p = host.call("lume_eq.cpx", "preset", {"preset": "voice_clarity", "save": True})
    assert eq_p["ok"] and eq_p["state"]["preset"] == "voice_clarity"
    eq_b = host.call("lume_eq.cpx", "set_band", {"band": 2, "db": 5.5, "save": True})
    assert eq_b["ok"] and eq_b["band_label"] == "910Hz" and eq_b["state"]["bands_db"][2] == 5.5

    # 3. monitor_mode.cpx
    mm = host.call("monitor_mode.cpx", "set", {"mode": "sm124", "save": True})
    assert mm["ok"] and mm["mode"] == "sm124" and mm["palette"]["bg"] == "#FFFFFF"
    mm_bad = host.call("monitor_mode.cpx", "set", {"mode": "invalid_theme"})
    assert not mm_bad["ok"]

    # 4. ebpf_policy.cpx + constitutional guardrail enforcement
    ep = host.call(
        "ebpf_policy.cpx",
        "set",
        {"policy_mode": "strict_cgroup_lease", "lease_ttl_ms": 8000, "enrolled_cgroups": ["/gem/eval"], "save": True},
    )
    assert ep["ok"] and ep["state"]["policy_mode"] == "strict_cgroup_lease" and ep["state"]["lease_ttl_ms"] == 8000
    ep_deny = host.call("ebpf_policy.cpx", "set", {"advisory_only": False})
    assert not ep_deny["ok"] and ep_deny["error"] == "CONSTITUTIONAL_INVARIANT_VIOLATION"

    # Persistence reload check on fresh host instance!
    host2 = CpxControlPanelHost(config_dir=cfg_dir, load_builtins=True)
    host2.boot_init_all()
    assert host2.call("tau_calibration.cpx", "status")["state"]["tau"] == 0.15
    assert host2.call("monitor_mode.cpx", "status")["mode"] == "sm124"
    assert host2.call("ebpf_policy.cpx", "status")["state"]["policy_mode"] == "strict_cgroup_lease"

    # Resident protection vs hot-unload & SET_ONLY applet enforcement
    assert host.unload("tau_calibration.cpx")["error"] == "CPX_IS_RESIDENT"
    assert host.unload("monitor_mode.cpx")["ok"]
    assert host.unload("tau_calibration.cpx", force=True)["ok"]

    set_only_hdr = CpxHeader(cpx_id="SETO", title_txt="Boot Only", flags=CPX_FLAG_SET_ONLY | CPX_FLAG_BOOT_INIT)
    host.load(
        CpxInfo(
            filename="boot_only.cpx",
            header=set_only_hdr,
            cpx_init=lambda _x: seal_receipt({"ok": True}),
            cpx_call=lambda _x, _a, _p: seal_receipt({"ok": True}),
        )
    )
    assert host.call("boot_only.cpx")["error"] == "CPX_SET_ONLY_NO_INTERACTIVE_CALL"
    assert verify_receipt(host.snapshot())


# ---------------------------------------------------------------------------
# 7. 6-Format GEM Scrap Clipboard + Cross-OS Bridge + GemPifLaunchSpec Leases
# ---------------------------------------------------------------------------


def test_six_format_scrap_clipboard_and_cross_os_host_bridge(tmp_path: Path) -> None:
    assert (SCRAP_BIT_CSV, SCRAP_BIT_TXT, SCRAP_BIT_GEM, SCRAP_BIT_IMG, SCRAP_BIT_DCA, SCRAP_BIT_USR) == (
        1,
        2,
        4,
        8,
        16,
        32,
    )

    aes = GemAesVdiBridge()
    clipboard_mem = {"buf": b""}

    def fake_runner(argv: list[str], stdin_data: bytes | None) -> tuple[int, bytes, bytes]:
        if argv[0] in ("wl-copy", "pbcopy", "clip.exe") or (argv[0] == "xclip" and "-o" not in argv):
            clipboard_mem["buf"] = stdin_data or b""
            return 0, b"", b""
        return 0, clipboard_mem["buf"], b""

    # Verify auto-detection across platforms & pluggable runner
    bridge_wl = HostClipboardBridge(
        runner=fake_runner,
        which_fn=lambda name: f"/usr/bin/{name}" if name == "wl-copy" else None,
        env={"WAYLAND_DISPLAY": "wayland-0"},
        platform_name="linux",
    )
    assert bridge_wl.backend == "wl-copy"

    bridge_mac = HostClipboardBridge(
        runner=fake_runner,
        which_fn=lambda name: f"/usr/bin/{name}" if name == "pbcopy" else None,
        env={},
        platform_name="darwin",
    )
    assert bridge_mac.backend == "pbcopy"

    bridge_win = HostClipboardBridge(
        runner=fake_runner,
        which_fn=lambda name: f"C:\\{name}" if name == "clip.exe" else None,
        env={},
        platform_name="win32",
    )
    assert bridge_win.backend == "clip.exe"

    bridge_headless = HostClipboardBridge(which_fn=lambda _n: None, env={}, platform_name="linux")
    assert bridge_headless.backend == "headless"
    assert not bridge_headless.copy_bytes(b"abc")["ok"]

    scrap_dir = tmp_path / "CLIPBRD"
    sc_events: list[tuple[int, str]] = []
    clip = GemScrapClipboard(scrap_dir, host_bridge=bridge_wl, aes_bridge=aes)
    clip.subscribe_sc_changed(lambda mask, ext: sc_events.append((mask, ext)))

    # Write all 6 canonical GEM scrap formats and verify exact 6-bit bitmask
    samples = {
        "CSV": "metric,value\nA_tau,1\n",
        "TXT": "Verified Distributional Metrics",
        "GEM": b"\xFF\xFF\x00\x18GEMMETA",
        "IMG": b"\x00\x01\x00\x08XIMG",
        "DCA": b"DCA_DOC_PAYLOAD",
        "USR": b'{"contract":"gem-ecosystem-protocols/v1.0"}',
    }
    for fmt, data in samples.items():
        w = clip.scrp_write(fmt, data, sync_host=(fmt == "TXT"))
        assert verify_receipt(w) and w["ok"]
    assert clip.format_bitmask() == 0b111111 == 0x3F
    assert set(clip.present_formats()) == set(samples.keys())

    # Interop with ccpm_kernel.GemAesVdiBridge on shared scrap_dir
    aes_txt = aes.scrp_read("TXT")
    assert aes_txt["ok"] and aes_txt["data"] == b"Verified Distributional Metrics"

    # Cross-OS host clipboard round-trip
    assert clipboard_mem["buf"] == b"Verified Distributional Metrics"
    clipboard_mem["buf"] = b"From Wayland Host Clipboard"
    from_host = clip.sync_from_host("TXT")
    assert verify_receipt(from_host) and from_host["ok"]
    assert clip.scrp_read("TXT")["data"] == b"From Wayland Host Clipboard"

    # Hygiene wipe via scrp_clear()
    cleared = clip.scrp_clear()
    assert verify_receipt(cleared) and cleared["cleared_count"] == 6 and clip.format_bitmask() == 0
    assert sc_events[-1] == (0, "CLEAR")
    assert verify_receipt(clip.snapshot())


def test_pif_resource_lease_atomic_allocation_conflicts_and_shell_recovery() -> None:
    mgr = PifResourceLeaseManager(
        total_kb=8192,
        total_vram_mb=4096,
        available_devices=("gpu0", "display_primary", "kvm0", "audio0", "pipewire_mix"),
        host_shell="gem-shell",
    )

    spec_a = GemPifLaunchSpec(
        program_name="KVM-Bench",
        executable="/usr/bin/qemu-system-x86_64",
        kb_required=2048,
        kb_desired=4096,
        vram_mb_required=1024,
        vram_mb_desired=2048,
        exclusive_devices=("gpu0", "display_primary"),
        shared_devices=("pipewire_mix",),
        screen_exchange_isolated=True,
        return_shell="gem-shell",
    )
    assert GemPifLaunchSpec.from_dict(spec_a.to_dict()) == spec_a
    assert len(spec_a.manifest_sha384()) == 96

    acq_a = mgr.acquire(spec_a)
    assert verify_receipt(acq_a) and acq_a["ok"]
    assert mgr.free_kb == 4096 and mgr.free_vram_mb == 2048
    assert mgr.screen_exchange_isolated is True and mgr.active_shell == "KVM-Bench"

    # Exclusive device conflict -> atomic failure with zero state mutation!
    spec_conflict = GemPifLaunchSpec(
        program_name="Viewer",
        executable="/bin/viewer",
        kb_required=512,
        kb_desired=1024,
        exclusive_devices=("gpu0",),
    )
    c_res = mgr.acquire(spec_conflict)
    assert not c_res["ok"] and c_res["error"] == "DEVICE_CONFLICT"
    assert mgr.free_kb == 4096 and mgr.free_vram_mb == 2048

    # Shared device requested while held exclusively -> conflict
    spec_shared_blocked = GemPifLaunchSpec(
        program_name="Capture",
        executable="/bin/cap",
        kb_required=256,
        kb_desired=256,
        shared_devices=("display_primary",),
    )
    assert mgr.acquire(spec_shared_blocked)["error"] == "DEVICE_CONFLICT"

    # Shared device coexisting with another shared holder -> allowed!
    spec_shared_ok = GemPifLaunchSpec(
        program_name="AudioMeter",
        executable="/bin/meter",
        kb_required=512,
        kb_desired=8192,  # clamps to available 4096 >= 512
        shared_devices=("pipewire_mix",),
    )
    acq_b = mgr.acquire(spec_shared_ok)
    assert acq_b["ok"] and acq_b["lease"]["kb_granted"] == 4096 and mgr.free_kb == 0

    # Insufficient memory fails atomically
    assert mgr.acquire(
        GemPifLaunchSpec(program_name="OOM", executable="/bin/oom", kb_required=128, kb_desired=128)
    )["error"] == "INSUFFICIENT_MEMORY"

    # Constitutional violation in spec rejected
    assert mgr.acquire(
        GemPifLaunchSpec(program_name="Bad", executable="/bin/bad", advisory_only=False)
    )["error"] == "INVALID_SPEC"

    # Release leases -> exact resource recovery & guaranteed host shell restoration
    rel_b = mgr.release(acq_b["lease_id"])
    assert rel_b["ok"] and mgr.free_kb == 4096
    rel_a = mgr.release(acq_a["lease_id"])
    assert verify_receipt(rel_a) and rel_a["ok"]
    assert rel_a["shell_restored"] is True and mgr.active_shell == "gem-shell"
    assert mgr.free_kb == 8192 and mgr.free_vram_mb == 4096 and not mgr.screen_exchange_isolated

    # Context manager guarantees release & shell recovery even on exception!
    with pytest.raises(RuntimeError, match="simulated crash"):
        with mgr.lease_context(spec_a):
            assert mgr.active_shell == "KVM-Bench"
            raise RuntimeError("simulated crash")
    assert mgr.active_shell == "gem-shell"
    assert mgr.free_kb == 8192 and mgr.free_vram_mb == 4096
    assert verify_receipt(mgr.snapshot())


# ---------------------------------------------------------------------------
# 8. Unified Hub Facade: GemEcosystemProtocolBus
# ---------------------------------------------------------------------------


def test_unified_gem_ecosystem_protocol_bus_snapshot_and_cookie_jar(tmp_path: Path) -> None:
    aes = GemAesVdiBridge()
    bus = GemEcosystemProtocolBus(state_dir=tmp_path / "bus_state", aes_bridge=aes)
    bus.cpx.boot_init_all()

    jar = bus.cookie_jar()
    assert set(jar.keys()) == {"BGEM", "DHST", "VSCR", "OLGA", "AVSV", "GEMS", "SSPS", "XCPB"}
    assert jar["XCPB"]["applet_count"] == 4

    snap = bus.status_snapshot()
    assert snap["contract"] == GEM_PROTOCOLS_CONTRACT
    assert GemEcosystemProtocolBus.verify_snapshot(snap) is True

    # Tampering any nested subsystem receipt invalidates unified verification
    bad_snap = json.loads(json.dumps(snap))
    bad_snap["subsystems"]["olga"]["client_count"] = 999
    assert GemEcosystemProtocolBus.verify_snapshot(bad_snap) is False


def test_edge_cases_dragdrop_av_gemscript_ssp_micro_cpx_scrap_pif(tmp_path: Path) -> None:
    # 1. DragDrop: explicit broker lock flag + all 8 preferred tags + msg[7] pipe ext decoding + bad table/header
    dd = DragDropBroker()
    dd.register_target(1, "AllFormats", window_handles=(1,), preferred_formats=DD_PREFERRED_FORMATS)
    dd.set_wind_update_held(True)
    assert dd.initiate_drop(2, 1, 1, 0, 0, "ARGS", b"a")["deadlock_prevented"] is True
    dd.set_wind_update_held(False)
    for fmt in DD_PREFERRED_FORMATS:
        res = dd.initiate_drop(2, 1, 1, 10, 20, fmt, f"payload-{fmt}")
        assert res["ok"] and res["status"] == DD_OK and res["format"] == fmt
        ext_word = res["ap_dragdrop_msg"][7]
        ext2 = chr((ext_word >> 8) & 0xFF) + chr(ext_word & 0xFF)
        assert res["pipe_name"] == f"U:\\PIPE\\DRAGDROP.{ext2}"
    with pytest.raises(ValueError):
        unpack_dd_format_table(b"short")
    with pytest.raises(ValueError):
        unpack_dd_header(b"\x00\x02")

    # 2. AV/VA: missing VA_START target, repeated AV_OPENWIND, overlapping z-order windows
    av = AvVaDesktopServer()
    assert av.va_start(1, "NOT_RUNNING", ["a"])["error"] == "TARGET_NOT_RUNNING"
    av.av_openwind(1, "/tmp/evals")
    assert av.av_openwind(1, "/tmp/evals")["already_open"] is True
    av.av_protokoll(10, "BACK")
    av.av_protokoll(20, "FRONT")
    av.av_accwindopen(10, 1, rect=(0, 0, 300, 300), title="Back", z_order=5)
    av.av_accwindopen(20, 2, rect=(50, 50, 200, 200), title="Front", z_order=15)
    assert av.av_what_izit(1, 100, 100)["win_handle"] == 2
    assert av.av_what_izit(1, 10, 10)["win_handle"] == 1
    assert av_parse_args("   ") == []

    # 3. GEMScript: embedded NUL rejection, handler error -> GSACK_ERROR, in-memory tape tamper
    with pytest.raises(ValueError):
        encode_gs_command_line("Bad\x00Cmd")
    gs = GemScriptBroker()
    gs.register_app(5, "ErrApp", commands={"Fail": lambda _a: (_ for _ in ()).throw(ValueError("boom"))})
    gid = gs.gs_request(1, 5)["gs_id"]
    err_res = gs.gs_command(gid, "Fail")
    assert not err_res["ok"] and err_res["ack_code"] == 2
    gs.gs_openmacro(gid, "m1")
    gs.gs_write(gid, "AppGetLongName")
    gs.gs_closemacro(gid)
    gs._macros["m1"]["steps"][0]["command"] = "TAMPERED"
    assert gs.gs_macro(gid, "m1")["error"] == "TAPE_TAMPER_DETECTED"

    # 4. SSP: all 6 service masks + preferred_spa_id routing
    ssp = SspServiceBroker()
    ssp.register_spa(1, "SPA_A", SSP_SENDFILE | SSP_STATUSDISPLAY | SSP_DISPLAYMESSAGE)
    ssp.register_spa(2, "SPA_B", SSP_CONTEXTREQUEST | SSP_CONTEXTPOPUP | SSP_DISPLAYINFO | SSP_SENDFILE)
    for sf in (
        SSP_SENDFILE,
        SSP_STATUSDISPLAY,
        SSP_DISPLAYMESSAGE,
        SSP_CONTEXTREQUEST,
        SSP_CONTEXTPOPUP,
        SSP_DISPLAYINFO,
    ):
        r = ssp.request_service(9, sf, {"k": sf})
        assert r["ok"] and len(r["wire_trace"]) == 6
    pref = ssp.request_service(9, SSP_SENDFILE, {"f": "x"}, preferred_spa_id=2)
    assert pref["ok"] and pref["spa_app_id"] == 2

    # 5. BubbleGEM, DHST MRU dedup/filter, Font unsubscribe/decline, VSCR clamp
    bg = BubbleGemDaemon()
    assert not bg.request_bubble(1, 999, 0, 0)["ok"]
    dh = DhstLedger(max_entries=5)
    dh.dhst_add("Diag", "/bin/d", "a.trc", "/a.trc", artifact_kind="trace")
    dh.dhst_add("Diag", "/bin/d", "b.pdf", "/b.pdf", artifact_kind="proof")
    dh.dhst_add("Diag", "/bin/d", "a.trc", "/a.trc", artifact_kind="trace")  # MRU move to front
    rec_all = dh.recent(10)
    assert len(rec_all) == 2 and rec_all[0]["docpath"] == "/a.trc"
    assert len(dh.recent(10, artifact_kind="proof")) == 1

    fh = FontProtocolHub()
    fh.subscribe(1, "AcceptApp", callback=lambda _p: True)
    fh.subscribe(2, "DeclineApp", callback=lambda _p: False)
    dec_res = fh.font_select(1, 1, FontSpec(2, "Mono", 10.0))
    assert not dec_res["ok"]
    assert fh.unsubscribe(2) is True
    assert fh.font_select(1, 1, FontSpec(2, "Mono", 10.0), broadcast=False)["ok"]

    vs = VirtualScreenGeometry(viewport_x=500, viewport_y=400, viewport_w=800, viewport_h=600, virtual_w=2000, virtual_h=2000)
    assert vs.clamp_rect_to_viewport(0, 0, 200, 100) == (500, 400, 200, 100)
    assert vs.clamp_rect_to_viewport(1900, 1900, 200, 100) == (1100, 900, 200, 100)

    # 6. XCPB boundary clamping, ebpf clinical rejection, hot-reload custom CPX
    host = CpxControlPanelHost(load_builtins=True)
    assert host.xcpb.Popup([])["ok"] is False
    assert host.xcpb.Sl_x(0, 100, 250)["position_1000"] == 1000
    assert host.xcpb.Sl_y(-12, 12, -50)["value"] == -12.0
    assert host.call("lume_eq.cpx", "set_band", {"band": 0, "db": 99.0})["state"]["bands_db"][0] == 12.0
    assert host.call("ebpf_policy.cpx", "set", {"clinical_action_authorized": True})["error"] == "CONSTITUTIONAL_INVARIANT_VIOLATION"
    assert not host.call("ebpf_policy.cpx", "set", {"policy_mode": "unsafe"})["ok"]

    # 7. Scrap clear_first, bad format, missing read, xclip detection, PIF error branches
    xclip_bridge = HostClipboardBridge(
        which_fn=lambda n: "/usr/bin/xclip" if n == "xclip" else None,
        env={"DISPLAY": ":0"},
        platform_name="linux",
    )
    assert xclip_bridge.backend == "xclip"
    clip = GemScrapClipboard(tmp_path / "CLIP2")
    clip.scrp_write("CSV", "a,b\n1,2\n")
    clip.scrp_write("TXT", "fresh", clear_first=True)
    assert clip.format_bitmask() == SCRAP_BIT_TXT
    assert clip.scrp_read("CSV")["error"] == "SCRAP_NOT_FOUND"
    with pytest.raises(ValueError):
        clip.scrp_write("EXE", b"nope")

    pm = PifResourceLeaseManager(total_kb=1024, total_vram_mb=512, available_devices=("gpu0", "net0"))
    assert pm.acquire(GemPifLaunchSpec("U", "/u", exclusive_devices=("unknown_dev",)))["error"] == "UNKNOWN_DEVICE"
    assert pm.acquire(GemPifLaunchSpec("V", "/v", vram_mb_required=1024, vram_mb_desired=1024))["error"] == "INSUFFICIENT_VRAM"
    assert pm.acquire(
        GemPifLaunchSpec("O", "/o", exclusive_devices=("gpu0",), shared_devices=("gpu0",))
    )["error"] == "INVALID_SPEC"
    sh = pm.acquire(GemPifLaunchSpec("S", "/s", kb_required=64, kb_desired=64, shared_devices=("net0",)))
    assert sh["ok"]
    assert pm.acquire(
        GemPifLaunchSpec("E", "/e", kb_required=64, kb_desired=64, exclusive_devices=("net0",))
    )["error"] == "DEVICE_CONFLICT"
    assert pm.release("missing-lease")["error"] == "LEASE_NOT_FOUND"
    assert pm.release(sh["lease_id"])["ok"]


def test_end_to_end_cross_protocol_bus_workflow(tmp_path: Path) -> None:
    aes = GemAesVdiBridge()
    bus = GemEcosystemProtocolBus(state_dir=tmp_path / "rome_bus", aes_bridge=aes)
    bus.cpx.boot_init_all()

    # Artifact created -> OLGA link -> DHST trace -> DragDrop -> BubbleGEM -> Scrap -> PIF -> Sealed Snapshot
    art = tmp_path / "eval_simplex.json"
    art.write_text('{"A_tau":1,"Phi_4":0.88}\n', encoding="utf-8")

    bus.olga.ole_init(10, "Diagnostics", role_mask=OL_CLIENT | OL_SERVER, extensions=("JSON",))
    assert bus.olga.link(10, 1, art)["ok"]
    assert bus.dhst.dhst_add("Diagnostics", "/bin/diag", art.name, art, artifact_kind="trace")["ok"]

    bus.dragdrop.register_target(20, "PresentationDeck", window_handles=(1,), preferred_formats=(".JSON", ".GEM"))
    dd_res = bus.dragdrop.initiate_drop(10, 20, 1, 150, 150, ".JSON", art.read_bytes())
    assert dd_res["ok"] and dd_res["status"] == DD_OK

    bg_res = bus.bubblegem.show_bubble(
        10,
        150,
        150,
        "Verified Distributional Geometry",
        provenance={"A_tau": 1, "Phi_4": 0.88, "receipt_sha384": dd_res["payload_sha384"]},
    )
    assert bg_res["modal_grab"] is False

    bus.cpx.call("tau_calibration.cpx", "set", {"tau": 0.10, "save": True})
    bus.scrap.scrp_write("TXT", "Verified Correct (A_tau=1, Phi_4=0.88)")

    spec = GemPifLaunchSpec("KVM-Probe", "/usr/bin/qemu-system-x86_64", kb_required=512, kb_desired=1024, exclusive_devices=("kvm0",))
    with bus.pif.lease_context(spec):
        mid_snap = bus.status_snapshot()
        assert GemEcosystemProtocolBus.verify_snapshot(mid_snap)
        assert mid_snap["subsystems"]["pif_leases"]["active_lease_count"] == 1

    final_snap = bus.status_snapshot()
    assert GemEcosystemProtocolBus.verify_snapshot(final_snap)
    assert final_snap["subsystems"]["pif_leases"]["active_lease_count"] == 0
    assert final_snap["subsystems"]["olga"]["active_links"] == 1
    assert final_snap["subsystems"]["dhst"]["cookie"]["entry_count"] == 1
    assert final_snap["subsystems"]["scrap_clipboard"]["bitmask"] == SCRAP_BIT_TXT
