"""Clean-Room Pillar 12 XIOS System Builder's Kit (SBK) & 386/MGE Multiuser Graphics.

Provides:
  1. `XiosHardwareProfile`, `XiosDriverVtable`, `probe_default_xios_profile()`,
     and `sbk_validate_profile(profile)`:
     - Validates user/task/V86/EEMS/MGE bounds against Pillar 12 ABI constants
     - Enforces zero conflicting IRQs, silicon lanes, and console ports
     - Enforces all 7 non-clinical constitutional invariants
     - Produces a deterministic SHA-384 hardware build seal (`profile_sha384`)
  2. `MgeWorkstationHub`:
     - Manages up to `DRI_MGE_MAX_WORKSTATIONS = 5` concurrent graphical
       workstation viewports sharing a virtual Cairo/VDI framebuffer
     - Computes exact per-workstation dirty-rectangle diffs via Pillar 10
       `Rect` and `rc_clip_list` from `flexos_drivers.py`
     - Streams damage notifications over Pillar 10 `PipeManager` channels with
       `A_NODESCT` non-destructive peek for Halbwachs / SYSTAT observers.

Constitutional invariants enforced: advisory_only=True, clinical_action_authorized=False,
cure_claim=False, wet_lab_validation_required=True, sentience_claimed=False,
zoe_clone_claimed=False, l5_agi_qualified=False.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Mapping, Sequence

from .ccpm_kernel import canonical_sha384, constitutional_metadata
from .cdos_runtime import (
    DRI_EEMS_MAX_BANKS,
    DRI_EEMS_MAX_BOARDS,
    DRI_ERR_FULL,
    DRI_ERR_INVALID,
    DRI_MGE_MAX_WORKSTATIONS,
    DRI_OK,
    DRI_V86_MAX_PAGES,
    DRI_V86_MAX_TASKS,
)
from .flexos_drivers import A_NODESCT, PipeManager, Rect, rc_clip_list

XIOS_SBK_CONTRACT: str = "gem-xios-sbk-mge/v1.0"

_CONSTITUTIONAL_REQUIRED: dict[str, Any] = {
    "advisory_only": True,
    "clinical_action_authorized": False,
    "cure_claim": False,
    "wet_lab_validation_required": True,
    "sentience_claimed": False,
    "zoe_clone_claimed": False,
    "l5_agi_qualified": False,
}


# ---------------------------------------------------------------------------
# 1. XIOS System Builder's Kit (Hardware Profile + Vtable + SHA-384 Validator)
# ---------------------------------------------------------------------------


@dataclass
class XiosHardwareProfile:
    """Declarative hardware and silicon-lane profile for XIOS System Builder's Kit."""

    profile_name: str
    cpu_arch: str = "x86_64-willow-cove"
    max_users: int = DRI_MGE_MAX_WORKSTATIONS
    max_tasks: int = DRI_V86_MAX_TASKS
    v86_pages: int = DRI_V86_MAX_PAGES
    eems_boards: int = DRI_EEMS_MAX_BOARDS
    eems_banks: int = DRI_EEMS_MAX_BANKS
    mge_workstations: int = DRI_MGE_MAX_WORKSTATIONS
    irqs: dict[str, int] = field(default_factory=dict)
    silicon_lanes: dict[str, str] = field(default_factory=dict)
    console_ports: dict[int, str] = field(default_factory=dict)
    constitutional: dict[str, Any] = field(default_factory=constitutional_metadata)

    def to_canonical_dict(self) -> dict[str, Any]:
        return {
            "profile_name": self.profile_name,
            "cpu_arch": self.cpu_arch,
            "max_users": int(self.max_users),
            "max_tasks": int(self.max_tasks),
            "v86_pages": int(self.v86_pages),
            "eems_boards": int(self.eems_boards),
            "eems_banks": int(self.eems_banks),
            "mge_workstations": int(self.mge_workstations),
            "irqs": {str(k): int(v) for k, v in sorted(self.irqs.items())},
            "silicon_lanes": {str(k): str(v) for k, v in sorted(self.silicon_lanes.items())},
            "console_ports": {str(int(k)): str(v) for k, v in sorted(self.console_ports.items())},
            "constitutional": dict(self.constitutional),
        }


@dataclass
class XiosDriverVtable:
    """Clean-room XIOS device driver entry-point vtable."""

    name: str
    irq: int
    lane: str
    init_fn: Callable[[dict[str, Any]], dict[str, Any]] | None = None
    conin_fn: Callable[[dict[str, Any]], dict[str, Any]] | None = None
    conout_fn: Callable[[dict[str, Any]], dict[str, Any]] | None = None
    constat_fn: Callable[[dict[str, Any]], dict[str, Any]] | None = None
    disk_io_fn: Callable[[dict[str, Any]], dict[str, Any]] | None = None
    tick_fn: Callable[[dict[str, Any]], dict[str, Any]] | None = None
    mge_blit_fn: Callable[[dict[str, Any]], dict[str, Any]] | None = None

    def invoke(self, verb: str, args: Mapping[str, Any] | None = None) -> dict[str, Any]:
        attr = f"{verb.strip().lower()}_fn"
        fn = getattr(self, attr, None)
        if fn is None:
            return {"ok": False, "driver": self.name, "error": f"XIOS_VERB_UNSUPPORTED:{verb}"}
        res = dict(fn(dict(args or {})))
        res.setdefault("ok", True)
        res["driver"] = self.name
        res["irq"] = self.irq
        res["lane"] = self.lane
        return res


def probe_default_xios_profile() -> XiosHardwareProfile:
    """Build the default validated Willow Cove / Unified Bicameral GEM OS XIOS profile."""
    return XiosHardwareProfile(
        profile_name="willow-cove-cdos386-mge-default",
        cpu_arch="x86_64-willow-cove",
        max_users=DRI_MGE_MAX_WORKSTATIONS,
        max_tasks=DRI_V86_MAX_TASKS,
        v86_pages=DRI_V86_MAX_PAGES,
        eems_boards=DRI_EEMS_MAX_BOARDS,
        eems_banks=DRI_EEMS_MAX_BANKS,
        mge_workstations=DRI_MGE_MAX_WORKSTATIONS,
        irqs={
            "pit_timer": 0,
            "kbd_pin": 1,
            "com1_serial": 4,
            "mge_vdi": 11,
            "bdos_disk": 14,
        },
        silicon_lanes={
            "avx512:": "core1-3://avx512-vnni",
            "vulkan0:": "gpu://iris-xe-renderD128",
            "kvm8086:": "core0://ept-realmode",
            "agy_net:": "loopback://127.0.0.1:8088",
            "tiny_zoe:": "edge://q15-apdu",
        },
        console_ports={
            0: "vga://ws0-primary",
            1: "pipe://mge-ws1",
            2: "pipe://mge-ws2",
            3: "pipe://mge-ws3",
            4: "pipe://mge-ws4",
        },
        constitutional=constitutional_metadata(),
    )


def sbk_validate_profile(profile: XiosHardwareProfile) -> dict[str, Any]:
    """Validate an XIOS System Builder's Kit hardware profile and emit its SHA-384 seal."""
    errors: list[str] = []
    checks_passed = 0

    def _check(cond: bool, msg: str) -> None:
        nonlocal checks_passed
        if cond:
            checks_passed += 1
        else:
            errors.append(msg)

    _check(bool(profile.profile_name.strip()), "profile_name must be non-empty")
    _check(1 <= int(profile.max_users) <= 16, f"max_users out of [1, 16]: {profile.max_users}")
    _check(
        1 <= int(profile.max_tasks) <= DRI_V86_MAX_TASKS,
        f"max_tasks out of [1, {DRI_V86_MAX_TASKS}]: {profile.max_tasks}",
    )
    _check(
        1 <= int(profile.v86_pages) <= DRI_V86_MAX_PAGES,
        f"v86_pages out of [1, {DRI_V86_MAX_PAGES}]: {profile.v86_pages}",
    )
    _check(
        0 <= int(profile.eems_boards) <= DRI_EEMS_MAX_BOARDS,
        f"eems_boards out of [0, {DRI_EEMS_MAX_BOARDS}]: {profile.eems_boards}",
    )
    _check(
        0 <= int(profile.eems_banks) <= DRI_EEMS_MAX_BANKS,
        f"eems_banks out of [0, {DRI_EEMS_MAX_BANKS}]: {profile.eems_banks}",
    )
    _check(
        not (int(profile.eems_boards) == 0 and int(profile.eems_banks) > 0),
        "eems_banks must be 0 when eems_boards is 0",
    )
    _check(
        0 <= int(profile.mge_workstations) <= DRI_MGE_MAX_WORKSTATIONS,
        f"mge_workstations out of [0, {DRI_MGE_MAX_WORKSTATIONS}]: {profile.mge_workstations}",
    )

    # Zero conflicting IRQs & valid ISA/PIC IRQ range 0..15
    seen_irqs: dict[int, str] = {}
    irq_ok = True
    for dev, irq_num in profile.irqs.items():
        irq_i = int(irq_num)
        if not (0 <= irq_i <= 15):
            errors.append(f"IRQ out of range [0, 15] for {dev}: {irq_i}")
            irq_ok = False
        elif irq_i in seen_irqs:
            errors.append(f"IRQ_CONFLICT: IRQ {irq_i} shared by {seen_irqs[irq_i]} and {dev}")
            irq_ok = False
        else:
            seen_irqs[irq_i] = dev
    if irq_ok:
        checks_passed += 1

    # Zero conflicting silicon lanes or duplicate endpoints
    seen_lane_names: set[str] = set()
    seen_endpoints: dict[str, str] = {}
    lane_ok = True
    for lane_name, endpoint in profile.silicon_lanes.items():
        norm_lane = lane_name.strip().lower()
        norm_ep = endpoint.strip().lower()
        if not norm_lane or not norm_ep:
            errors.append(f"EMPTY_LANE_OR_ENDPOINT:{lane_name}")
            lane_ok = False
            continue
        if norm_lane in seen_lane_names:
            errors.append(f"DUPLICATE_SILICON_LANE:{norm_lane}")
            lane_ok = False
        seen_lane_names.add(norm_lane)
        if norm_ep in seen_endpoints:
            errors.append(f"LANE_ENDPOINT_CONFLICT:{norm_ep} shared by {seen_endpoints[norm_ep]} and {lane_name}")
            lane_ok = False
        else:
            seen_endpoints[norm_ep] = lane_name
    if lane_ok:
        checks_passed += 1

    # Zero conflicting console ports
    seen_ports: dict[str, int] = {}
    port_ok = True
    for cid, port in profile.console_ports.items():
        pnorm = str(port).strip().lower()
        if pnorm in seen_ports:
            errors.append(f"CONSOLE_PORT_CONFLICT:{pnorm} shared by VC{seen_ports[pnorm]} and VC{cid}")
            port_ok = False
        else:
            seen_ports[pnorm] = int(cid)
    if port_ok:
        checks_passed += 1

    # All 7 non-clinical constitutional invariants strictly verified
    const_ok = True
    for k, expected_val in _CONSTITUTIONAL_REQUIRED.items():
        if profile.constitutional.get(k) is not expected_val:
            errors.append(f"CONSTITUTIONAL_VIOLATION:{k} must be {expected_val!r}")
            const_ok = False
    if const_ok:
        checks_passed += 1

    canon = profile.to_canonical_dict()
    seal = canonical_sha384({"contract": XIOS_SBK_CONTRACT, "profile": canon})
    return {
        "contract": XIOS_SBK_CONTRACT,
        "ok": len(errors) == 0,
        "errors": errors,
        "checks_passed": checks_passed,
        "profile_name": profile.profile_name,
        "profile_sha384": seal,
        "constitutional": constitutional_metadata(),
    }


# ---------------------------------------------------------------------------
# 2. 386/MGE Multiuser Graphics Workstation Hub (Up to 5 Workstations)
# ---------------------------------------------------------------------------


@dataclass
class MgeWorkstation:
    ws_id: int
    label: str
    viewport: Rect
    owner_pid: int
    pipe_name: str
    clip_rects: list[Rect] = field(default_factory=list)
    damage_frames_received: int = 0


class MgeWorkstationHub:
    """Concurrent DOS 386/MGE virtual Cairo/VDI framebuffer hub for up to 5 workstations.

    Uses Pillar 10 `Rect` / `rc_clip_list` for dirty-rectangle clipping diffs and
    `PipeManager` with `A_NODESCT` peek channels for zero-mutation observer inspection.
    """

    def __init__(
        self,
        *,
        fb_width: int = 1280,
        fb_height: int = 720,
        pipe_manager: PipeManager | None = None,
    ) -> None:
        self.fb_rect: Rect = Rect(0, 0, max(64, int(fb_width)), max(64, int(fb_height)))
        self.pipes: PipeManager = pipe_manager if pipe_manager is not None else PipeManager()
        self.workstations: dict[int, MgeWorkstation] = {}
        self.fb_revision: int = 0
        self.damage_history: list[dict[str, Any]] = []

    @property
    def active_mask(self) -> int:
        mask = 0
        for ws_id in self.workstations:
            mask |= 1 << ws_id
        return mask & 0x1F

    def attach_workstation(
        self,
        ws_id: int,
        label: str,
        viewport: Rect,
        *,
        owner_pid: int = 0,
        clip_rects: Sequence[Rect] | None = None,
    ) -> dict[str, Any]:
        wid = int(ws_id)
        if wid < 0 or wid >= DRI_MGE_MAX_WORKSTATIONS:
            return {"ok": False, "code": DRI_ERR_FULL, "error": f"MGE_WORKSTATION_LIMIT:{wid}"}
        if wid in self.workstations:
            return {"ok": False, "code": DRI_ERR_INVALID, "error": f"WORKSTATION_ALREADY_ATTACHED:{wid}"}
        if viewport.empty:
            return {"ok": False, "code": DRI_ERR_INVALID, "error": "EMPTY_VIEWPORT"}

        clipped_vp_list = rc_clip_list(viewport, [self.fb_rect])
        if not clipped_vp_list:
            return {"ok": False, "code": DRI_ERR_INVALID, "error": "VIEWPORT_OUTSIDE_FRAMEBUFFER"}

        effective_clips = (
            rc_clip_list(clipped_vp_list[0], list(clip_rects))
            if clip_rects is not None
            else [clipped_vp_list[0]]
        )
        pipe_name = f"pi:mge_ws_{wid}"
        self.pipes.create(pipe_name, capacity=128, pid=owner_pid)
        ws = MgeWorkstation(
            ws_id=wid,
            label=str(label),
            viewport=clipped_vp_list[0],
            owner_pid=int(owner_pid),
            pipe_name=pipe_name,
            clip_rects=effective_clips,
        )
        self.workstations[wid] = ws
        return {
            "ok": True,
            "code": DRI_OK,
            "ws_id": wid,
            "pipe_name": pipe_name,
            "viewport": (ws.viewport.x, ws.viewport.y, ws.viewport.w, ws.viewport.h),
            "active_mask": self.active_mask,
        }

    def detach_workstation(self, ws_id: int) -> dict[str, Any]:
        ws = self.workstations.pop(int(ws_id), None)
        if ws is None:
            return {"ok": False, "code": DRI_ERR_INVALID, "error": f"UNKNOWN_WORKSTATION:{ws_id}"}
        self.pipes.close(ws.pipe_name, ws.owner_pid)
        return {"ok": True, "code": DRI_OK, "ws_id": ws.ws_id, "active_mask": self.active_mask}

    def submit_damage(
        self,
        src_ws_id: int,
        dirty: Rect,
        *,
        vdi_op: str = "VDI_BLIT",
        payload: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Clip a dirty rectangle against global framebuffer and broadcast clipped diffs."""
        if int(src_ws_id) not in self.workstations:
            return {"ok": False, "code": DRI_ERR_INVALID, "error": f"UNKNOWN_SRC_WORKSTATION:{src_ws_id}"}
        fb_clipped = rc_clip_list(dirty, [self.fb_rect])
        if not fb_clipped:
            return {"ok": True, "code": DRI_OK, "fb_revision": self.fb_revision, "notified_workstations": []}

        global_dirty = fb_clipped[0]
        self.fb_revision += 1
        notified: list[dict[str, Any]] = []

        for wid, ws in sorted(self.workstations.items()):
            ws_rects = rc_clip_list(global_dirty, ws.clip_rects)
            if not ws_rects:
                continue
            event = {
                "rev": self.fb_revision,
                "src_ws": int(src_ws_id),
                "target_ws": wid,
                "vdi_op": str(vdi_op),
                "dirty_rects": [(r.x, r.y, r.w, r.h) for r in ws_rects],
                "payload": dict(payload or {}),
            }
            self.pipes.write(ws.pipe_name, ws.owner_pid, event)
            ws.damage_frames_received += 1
            notified.append({"ws_id": wid, "rects": event["dirty_rects"]})

        rec = {
            "fb_revision": self.fb_revision,
            "src_ws": int(src_ws_id),
            "global_dirty": (global_dirty.x, global_dirty.y, global_dirty.w, global_dirty.h),
            "notified_workstations": notified,
        }
        self.damage_history.append(rec)
        return {"ok": True, "code": DRI_OK, **rec}

    def peek_workstation_events(self, ws_id: int, *, observer_pid: int = 0) -> dict[str, Any]:
        """Non-destructive `A_NODESCT` peek into a workstation's pending dirty-rect pipe."""
        ws = self.workstations.get(int(ws_id))
        if ws is None:
            return {"ok": False, "code": DRI_ERR_INVALID, "error": f"UNKNOWN_WORKSTATION:{ws_id}"}
        return self.pipes.read(ws.pipe_name, observer_pid, flags=A_NODESCT)

    def consume_workstation_event(self, ws_id: int, *, reader_pid: int | None = None) -> dict[str, Any]:
        ws = self.workstations.get(int(ws_id))
        if ws is None:
            return {"ok": False, "code": DRI_ERR_INVALID, "error": f"UNKNOWN_WORKSTATION:{ws_id}"}
        pid = ws.owner_pid if reader_pid is None else int(reader_pid)
        return self.pipes.read(ws.pipe_name, pid, flags=0)

    def snapshot(self) -> dict[str, Any]:
        return {
            "contract": XIOS_SBK_CONTRACT,
            "framebuffer": (self.fb_rect.w, self.fb_rect.h),
            "fb_revision": self.fb_revision,
            "active_mask": self.active_mask,
            "workstation_count": len(self.workstations),
            "max_workstations": DRI_MGE_MAX_WORKSTATIONS,
            "workstations": [
                {
                    "ws_id": ws.ws_id,
                    "label": ws.label,
                    "viewport": (ws.viewport.x, ws.viewport.y, ws.viewport.w, ws.viewport.h),
                    "pipe_name": ws.pipe_name,
                    "damage_frames_received": ws.damage_frames_received,
                }
                for ws in sorted(self.workstations.values(), key=lambda x: x.ws_id)
            ],
            "constitutional": constitutional_metadata(),
        }
