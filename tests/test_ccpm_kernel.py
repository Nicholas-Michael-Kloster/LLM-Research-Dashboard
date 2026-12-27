"""Unit tests for Clean-Room Bicameral Multitasking Microkernel (ccpm_kernel.py)."""
from __future__ import annotations

import pathlib
import tempfile

import pytest

from caustic.ccpm_kernel import (
    KERNEL_CONTRACT,
    PRIO_SPOOL,
    GemObjectNode,
    LockLevel,
    LockOrderViolation,
    OpenMode,
    ProcState,
    RTMKernel,
    RWEDMask,
    VCMode,
)


def test_lock_hierarchy_and_rlsmx_auto_release_on_abort() -> None:
    k = RTMKernel()
    # Out-of-order acquisition raises LockOrderViolation
    k.lock_guard.acquire(LockLevel.MEM)
    with pytest.raises(LockOrderViolation):
        k.lock_guard.acquire(LockLevel.QUEUE)
    k.lock_guard.release(LockLevel.MEM)
    assert k.lock_guard.violations_blocked == 1

    # Spawn two workers; w1 holds MX_OLLAMA_NP1 & MX_DISK while w2 blocks on MX_OLLAMA_NP1
    w1 = k.spawn_process("WORK1", priority=200, console=1, mem_kb=256)
    w2 = k.spawn_process("WORK2", priority=200, console=2, mem_kb=128)
    assert k.acquire_mx("MX_OLLAMA_NP1", w1.pid)["acquired"] is True
    assert k.acquire_mx("MX_DISK", w1.pid)["acquired"] is True
    blk = k.acquire_mx("MX_OLLAMA_NP1", w2.pid)
    assert blk["blocked"] is True
    assert k.processes[w2.pid].state == ProcState.WAIT_DQ

    # Abort w1 -> rlsmx restart-from-head releases BOTH MX queues and wakes w2 with ownership
    res = k.abort_process(w1.pid)
    assert res["ok"] is True
    assert set(res["released_mx"]) == {"MX_OLLAMA_NP1", "MX_DISK"}
    assert k.queues["MX_OLLAMA_NP1"].owner_pid == w2.pid
    assert k.queues["MX_DISK"].owner_pid is None
    assert k.processes[w2.pid].state == ProcState.READY
    assert res["mem_reclaimed_kb"] == 256


def test_protected_pf_keep_and_deferred_pf_tempkeep_and_flg_ignore() -> None:
    k = RTMKernel()
    vout_pid = next(p.pid for p in k.processes.values() if p.name == "VOUT0")
    denied = k.abort_process(vout_pid, force=False)
    assert denied["ok"] is False
    assert denied["error"] == "PROTECTED_SYSTEM_PROCESS_PF_KEEP"

    w = k.spawn_process("CRIT", priority=200, console=1)
    k.enter_tempkeep(w.pid)
    def_res = k.abort_process(w.pid)
    assert def_res["deferred"] is True
    assert k.processes[w.pid].pf_ctlc is True
    exit_res = k.exit_tempkeep(w.pid)
    assert exit_res["aborted"] is True
    assert k.processes[w.pid].state == ProcState.TERM

    # flg_ignore stale-IRQ absorption after waiter abort
    f_proc = k.spawn_process("IRQWAIT", priority=195, console=1)
    assert k.flag_wait(3, f_proc.pid)["blocked"] is True
    assert k.abort_process(f_proc.pid)["aborted"] is True
    assert k.flags[3].flg_ignore is True
    stale = k.flag_set(3)
    assert stale["absorbed_stale_irq"] is True
    assert k.flags[3].flg_ignore is False


def test_virtual_console_vcmode_filefull_and_fifo_purge() -> None:
    k = RTMKernel(num_consoles=3, vout_maxbuf_kb=2)
    k.vc.set_vcmode(1, VCMode.BUFFERED, maxbufsiz_kb=1)
    r1 = k.vc.write_output(1, "A" * 800)
    assert r1["status"] == "SPOOLED_VOUT"
    r2 = k.vc.write_output(1, "B" * 800)
    assert r2["status"] == "VOUT_FILEFULL"
    assert k.vc.consoles[1].csm_filefull is True
    assert k.vc.consoles[1].csm_purging is False

    sw = k.vc.switch_foreground(1)
    assert sw["switched"] is True
    assert sw["replayed_slices"] == 20  # 800 / 40 chars
    assert k.vc.consoles[1].csm_filefull is False
    assert k.vc.consoles[1].vout_bytes == 0


def test_bdos_extended_lock_4way_record_locks_cas_and_dskreset() -> None:
    k = RTMKernel()
    p1 = k.spawn_process("PIP", priority=200, console=2)
    p2 = k.spawn_process("ED", priority=200, console=1)

    # Open with Extended File Lock (F6'=1) -> survives close to block TOCTOU rename
    op = k.bdos.open_file(
        drive="B", path="SYS:DATA.BIN", pid=p1.pid, console=2, program="PIP", mode=OpenMode.UNLOCKED, extended_lock=True
    )
    assert op["ok"] is True

    # Blame-identifying DSKRESET
    rst = k.bdos.dskreset("B", caller_pid=p2.pid)
    assert rst["ok"] is False
    assert "Drive B: Console 2 Program PIP" in rst["message"]

    # 4-way record lock SPLIT + PREFIX + SUFFIX + COVER
    assert k.bdos.lock_record_range("SYS:DATA.BIN", p1.pid, 0, 100)["ok"] is True
    assert k.bdos.lock_record_range("SYS:DATA.BIN", p2.pid, 50, 60)["case"] == "CONFLICT"
    sp = k.bdos.unlock_record_range("SYS:DATA.BIN", p1.pid, 40, 60)
    assert sp["ok"] is True and sp["cases"] == ["SPLIT"]
    assert len(k.bdos.record_locks) == 2

    # Optimistic CAS Test & Write (Fn 41)
    assert k.bdos.test_and_write("SYS:DATA.BIN", 50, None, "HELLO", pid=p2.pid)["ok"] is True
    assert k.bdos.test_and_write("SYS:DATA.BIN", 50, "WRONG", "NOPE", pid=p2.pid)["error"] == "CAS_MISMATCH"

    # Close without releasing extended lock -> p2 rename still blocked (TOCTOU closed!)
    cl = k.bdos.close_file(op["handle_id"], release_extended_lock=False)
    assert cl["extended_lock_retained"] is True
    assert k.bdos.rename_file("SYS:DATA.BIN", "SYS:STOLEN.BIN", pid=p2.pid)["error"] == "EXTENDED_LOCK_DENIES_RENAME"
    assert k.bdos.rename_file("SYS:DATA.BIN", "SYS:SAFE.BIN", pid=p1.pid)["ok"] is True

    # Auto-R/O checksum guard
    chk = k.bdos.verify_external_checksum("SYS:SAFE.BIN", "tampered_hash")
    assert chk["auto_ro_triggered"] is True


def test_submit_spool_genccpm_aes_and_systat_snapshot() -> None:
    k = RTMKernel()
    job = k.batch.submit_batch("RUN", ["SYSTAT $1", "SHOW $2"], parent_priority=200, params={"1": "P", "2": "A:"})
    assert job.priority == 199
    assert list(job.steps) == ["SYSTAT P", "SHOW A:"]
    sp = k.batch.enqueue_spool("OUT", "report")
    assert sp.priority == PRIO_SPOOL == 201

    with tempfile.TemporaryDirectory() as td:
        prof = pathlib.Path(td) / "genccpm.json"
        g_bad = k.batch.validate_and_apply_genccpm({"vout_maxbuf_kb": 99999}, profile_path=prof)
        assert g_bad["ok"] is False
        g_ok = k.batch.validate_and_apply_genccpm({"vout_maxbuf_kb": 128}, profile_path=prof)
        assert g_ok["ok"] is True and prof.is_file()

    # GEM AES flat OBJECT[] hit test & balanced wind_update
    k.aes.register_object(GemObjectNode(0, -1, "G_BOX", 0, 0, 800, 600, "ROOT"))
    k.aes.register_object(GemObjectNode(1, 0, "G_BUTTON", 10, 20, 100, 40, "OK"))
    assert k.aes.objc_offset(1) == (10, 20)
    assert k.aes.objc_find(25, 35) == 1
    assert k.aes.wind_update("END_UPDATE")["ok"] is False
    assert k.aes.wind_update("BEG_UPDATE")["ok"] is True
    assert k.aes.wind_update("END_UPDATE")["ok"] is True

    snap = k.snapshot_sysdat()
    assert snap["contract"] == KERNEL_CONTRACT
    assert "SYSTAT [O]" in k.render_systat("O")
