"""Tests for Non-Destructive Portable Ubuntu + Zoe + GEM USB Appliance Packager."""
from __future__ import annotations

import pathlib
import tempfile

import pytest

from caustic.usb_bundle import (
    _is_forbidden_relpath,
    inspect_usb_target,
    stage_usb_appliance,
    verify_usb_appliance,
)


def test_usb_safety_blocklist_and_secret_firewall() -> None:
    for blocked in ("/", "/boot", "/dev/sda", "/dev/nvme0n1", "/etc/fstab", "/media/testuser/research"):
        with pytest.raises(ValueError):
            stage_usb_appliance(blocked, dry_run=True, allow_temp_test_target=False)

    assert _is_forbidden_relpath(".env") is True
    assert _is_forbidden_relpath("keys/id_ed25519") is True
    assert _is_forbidden_relpath("proton-recovery-phrase.pdf") is True
    assert _is_forbidden_relpath("poems/draft.txt") is True
    assert _is_forbidden_relpath("Concurrent_CPM-86_1.0_1.IMD") is True
    assert _is_forbidden_relpath("src/caustic/ccpm_kernel.py") is False

    insp = inspect_usb_target()
    assert "attached_usb_disks" in insp
    assert insp["constitutional"]["advisory_only"] is True


def test_usb_appliance_dry_run_stage_verify_and_tamper_detection() -> None:
    with tempfile.TemporaryDirectory(prefix="gem_mock_usb_") as td:
        target = pathlib.Path(td) / "nuclide-bicameral"

        dry = stage_usb_appliance(
            target,
            mode="unified",
            dry_run=True,
            allow_temp_test_target=True,
        )
        assert dry["ok"] is True
        assert not target.exists()

        real = stage_usb_appliance(
            target,
            mode="unified",
            include_base_model=False,
            include_zoe_iso=False,
            dry_run=False,
            allow_temp_test_target=True,
            run_ci_proof=False,
        )
        assert real["ok"] is True
        assert (target / "SHA384SUMS.usb").is_file()
        assert (target / "enclave" / "gem_realmode_512b.img").is_file()
        assert (target / "bin" / "nuclide-usb-verify").is_file()
        assert (target / "bin" / "nuclide-usb-launch").is_file()
        assert (target / "bin" / "nuclide-usb-repro").is_file()
        assert (target / "README-USB.md").is_file()
        assert (target / "nuclide-bicameral.desktop").is_file()
        desk_txt = (target / "nuclide-bicameral.desktop").read_text(encoding="utf-8")
        assert "%k" in desk_txt and str(target) not in desk_txt

        ver = verify_usb_appliance(target)
        assert ver["ok"] is True

        # 1-byte tamper in enclave floppy must fail offline verification loudly
        encl = target / "enclave" / "gem_realmode_512b.img"
        buf = bytearray(encl.read_bytes())
        buf[0] ^= 0x01
        encl.write_bytes(bytes(buf))
        ver_bad = verify_usb_appliance(target)
        assert ver_bad["ok"] is False
        assert any("tamper" in e.lower() for e in ver_bad["errors"])
