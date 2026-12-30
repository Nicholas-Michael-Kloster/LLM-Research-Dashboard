"""Local Multi-User Team Profiles, Password Authentication & Admin Controls for GEM OS.

Enables teams sharing a GEM workstation to switch between isolated user profiles
with cryptographic password protection (salted scrypt via Python stdlib hashlib),
role-based permissions (Admin, Member, Guest), per-profile workspace preferences
(wallpaper, canvas mode, icon pack), and a 1-click Lock / Switch Profile screen.

Security & Privacy Guardrails:
  - Passwords are NEVER stored in plaintext (16-byte random salt + scrypt N=16384, r=8, p=1,
    verified with constant-time hmac.compare_digest).
  - Profile store (~/.local/share/caustic/team_profiles.json) is written with 0600 permissions.
  - Purely local GEM workspace profile layer; never alters or bypasses Linux OS PAM/sudo auth.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import hmac
import json
import os
from pathlib import Path
import secrets
from typing import Any, Callable

PROFILES_STORE_PATH = Path.home() / ".local" / "share" / "caustic" / "team_profiles.json"

PROFILES_CSS = """
.gem-prof-card {
    padding: 14px 16px;
    border-radius: 12px;
    border: 1px solid alpha(@theme_fg_color, 0.14);
    background: alpha(@theme_fg_color, 0.035);
}
.gem-prof-card-active {
    border-color: alpha(#60A5FA, 0.65);
    border-left: 3px solid #60A5FA;
    background: alpha(#3B82F6, 0.10);
}
.gem-prof-avatar {
    font-size: 16px;
    font-weight: 700;
    min-width: 42px;
    min-height: 42px;
    border-radius: 999px;
    border: 1px solid alpha(#EC4899, 0.55);
    background: alpha(#EC4899, 0.18);
}
.gem-prof-role-admin {
    font-size: 10px;
    font-weight: 700;
    padding: 2px 8px;
    border-radius: 999px;
    border: 1px solid alpha(#EC4899, 0.55);
    color: #F472B6;
}
.gem-prof-role-member {
    font-size: 10px;
    font-weight: 700;
    padding: 2px 8px;
    border-radius: 999px;
    border: 1px solid alpha(#60A5FA, 0.55);
    color: #60A5FA;
}
.gem-prof-role-guest {
    font-size: 10px;
    font-weight: 700;
    padding: 2px 8px;
    border-radius: 999px;
    border: 1px solid alpha(@theme_fg_color, 0.24);
}
.gem-prof-lock-banner {
    padding: 18px 20px;
    border-radius: 14px;
    border: 1px solid alpha(#EC4899, 0.45);
    background: alpha(#EC4899, 0.09);
}
"""

VALID_ROLES: tuple[str, ...] = ("admin", "member", "guest")
MAX_PASSWORD_CHARS: int = 256


def hash_password(password: str, *, salt_hex: str | None = None) -> tuple[str, str]:
    """Derive a salted scrypt digest (returns (salt_hex, hash_hex))."""
    if len(password) > MAX_PASSWORD_CHARS:
        raise ValueError(f"Password exceeds {MAX_PASSWORD_CHARS} character limit.")
    salt = bytes.fromhex(salt_hex) if salt_hex else secrets.token_bytes(16)
    if len(salt) < 8:
        raise ValueError("Invalid password salt.")
    dk = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=16384, r=8, p=1, dklen=32)
    return salt.hex(), dk.hex()


def verify_password(password: str, salt_hex: str, hash_hex: str) -> bool:
    """Verify a password against a stored scrypt salt/hash in constant time (always fail-closed)."""
    if not salt_hex or not hash_hex or len(password) > MAX_PASSWORD_CHARS:
        return False
    try:
        _, cand = hash_password(password, salt_hex=salt_hex)
        return hmac.compare_digest(cand, hash_hex)
    except Exception:
        return False


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _empty_hf_profile() -> dict[str, Any]:
    return {
        "username": "",
        "fullname": "",
        "profile_url": "",
        "orgs": [],
        "auth_source": "",
        "token_role": "",
        "verified": False,
        "linked_at": "",
    }


def _normalize_hf_profile(raw: Any) -> dict[str, Any]:
    out = _empty_hf_profile()
    if not isinstance(raw, dict):
        return out
    uname = str(raw.get("username") or "").strip()[:64]
    if not uname:
        return out
    orgs_raw = raw.get("orgs") if isinstance(raw.get("orgs"), list) else []
    orgs = [str(o).strip()[:64] for o in orgs_raw if isinstance(o, str) and str(o).strip()][:24]
    out.update({
        "username": uname,
        "fullname": str(raw.get("fullname") or uname).strip()[:80],
        "profile_url": str(raw.get("profile_url") or f"https://huggingface.co/{uname}").strip()[:160],
        "orgs": orgs,
        "auth_source": str(raw.get("auth_source") or "").strip()[:32],
        "token_role": str(raw.get("token_role") or "").strip()[:32],
        "verified": bool(raw.get("verified", False)),
        "linked_at": str(raw.get("linked_at") or "").strip()[:40],
    })
    return out


def _empty_github_profile() -> dict[str, Any]:
    return {
        "username": "",
        "fullname": "",
        "profile_url": "",
        "bio": "",
        "orgs": [],
        "public_repos": 0,
        "followers": 0,
        "auth_source": "",
        "scopes": [],
        "verified": False,
        "linked_at": "",
    }


def _normalize_github_profile(raw: Any) -> dict[str, Any]:
    out = _empty_github_profile()
    if not isinstance(raw, dict):
        return out
    uname = str(raw.get("username") or "").strip()[:39]
    if not uname:
        return out
    orgs_raw = raw.get("orgs") if isinstance(raw.get("orgs"), list) else []
    orgs = [str(o).strip()[:39] for o in orgs_raw if isinstance(o, str) and str(o).strip()][:24]
    scopes_raw = raw.get("scopes") if isinstance(raw.get("scopes"), list) else []
    scopes = [str(s).strip()[:32] for s in scopes_raw if isinstance(s, str) and str(s).strip()][:16]
    out.update({
        "username": uname,
        "fullname": str(raw.get("fullname") or uname).strip()[:80],
        "profile_url": str(raw.get("profile_url") or f"https://github.com/{uname}").strip()[:160],
        "bio": str(raw.get("bio") or "").strip()[:180],
        "orgs": orgs,
        "public_repos": max(0, int(raw.get("public_repos") or 0)),
        "followers": max(0, int(raw.get("followers") or 0)),
        "auth_source": str(raw.get("auth_source") or "").strip()[:32],
        "scopes": scopes,
        "verified": bool(raw.get("verified", False)),
        "linked_at": str(raw.get("linked_at") or "").strip()[:40],
    })
    return out


def _default_store() -> dict[str, Any]:
    return {
        "schema": 1,
        "active_profile_id": "admin",
        "locked": False,
        "profiles": [
            {
                "id": "admin",
                "display_name": "Workspace Admin",
                "role": "admin",
                "has_password": False,
                "pw_salt": "",
                "pw_hash": "",
                "wallpaper": "",
                "icon_pack": "presentation_obsidian",
                "hf_profile": _empty_hf_profile(),
                "github_profile": _empty_github_profile(),
                "created_at": _now_iso(),
            }
        ],
    }


class GemProfileManager:
    """Persistent multi-user profile store with Admin RBAC & scrypt password authentication."""

    def __init__(self, store_path: Path | None = None) -> None:
        self.store_path: Path = store_path or PROFILES_STORE_PATH
        self._data: dict[str, Any] = self._load()

    def _load(self) -> dict[str, Any]:
        try:
            if self.store_path.is_file():
                raw = json.loads(self.store_path.read_text(encoding="utf-8"))
                if isinstance(raw, dict) and isinstance(raw.get("profiles"), list):
                    clean_profs: list[dict[str, Any]] = []
                    seen_ids: set[str] = set()
                    for item in raw["profiles"]:
                        if not isinstance(item, dict):
                            continue
                        pid = str(item.get("id") or "").strip()[:48]
                        if not pid or pid in seen_ids:
                            continue
                        seen_ids.add(pid)
                        role = str(item.get("role") or "member").strip().lower()
                        if role not in VALID_ROLES:
                            role = "member"
                        clean_profs.append({
                            "id": pid,
                            "display_name": str(item.get("display_name") or pid).strip()[:40] or pid,
                            "role": role,
                            "has_password": bool(item.get("has_password", False)),
                            "pw_salt": str(item.get("pw_salt") or ""),
                            "pw_hash": str(item.get("pw_hash") or ""),
                            "wallpaper": str(item.get("wallpaper") or ""),
                            "icon_pack": str(item.get("icon_pack") or "presentation_obsidian"),
                            "hf_profile": _normalize_hf_profile(item.get("hf_profile")),
                            "github_profile": _normalize_github_profile(item.get("github_profile")),
                            "created_at": str(item.get("created_at") or _now_iso()),
                        })
                    if clean_profs and any(p["role"] == "admin" for p in clean_profs):
                        active_id = str(raw.get("active_profile_id") or clean_profs[0]["id"])
                        if active_id not in seen_ids:
                            active_id = clean_profs[0]["id"]
                        return {
                            "schema": 1,
                            "active_profile_id": active_id,
                            "locked": bool(raw.get("locked", False)),
                            "profiles": clean_profs,
                        }
        except Exception:
            pass
        return _default_store()

    def _save(self) -> None:
        try:
            self.store_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.store_path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self._data, indent=2), encoding="utf-8")
            try:
                os.chmod(tmp, 0o600)
            except Exception:
                pass
            tmp.replace(self.store_path)
            try:
                os.chmod(self.store_path, 0o600)
            except Exception:
                pass
        except Exception:
            pass

    @property
    def profiles(self) -> list[dict[str, Any]]:
        return list(self._data.get("profiles") or [])

    @property
    def locked(self) -> bool:
        return bool(self._data.get("locked", False))

    def get_profile(self, profile_id: str) -> dict[str, Any] | None:
        for p in self._data.get("profiles") or []:
            if p.get("id") == profile_id:
                return p
        return None

    def active_profile(self) -> dict[str, Any]:
        aid = str(self._data.get("active_profile_id") or "")
        found = self.get_profile(aid)
        if found is not None:
            return found
        profs = self._data.get("profiles") or []
        return profs[0] if profs else _default_store()["profiles"][0]

    def is_active_admin(self) -> bool:
        return (not self.locked) and str(self.active_profile().get("role") or "") == "admin"

    def admin_count(self) -> int:
        return sum(1 for p in self.profiles if p.get("role") == "admin")

    def lock_workspace(self) -> None:
        self._data["locked"] = True
        self._save()

    def switch_profile(self, profile_id: str, password: str = "") -> tuple[bool, str]:
        prof = self.get_profile(profile_id)
        if prof is None:
            return False, f"Profile '{profile_id}' not found."
        if prof.get("has_password"):
            if not verify_password(password, str(prof.get("pw_salt") or ""), str(prof.get("pw_hash") or "")):
                return False, f"Incorrect password for {prof.get('display_name', profile_id)}."
        self._data["active_profile_id"] = profile_id
        self._data["locked"] = False
        self._save()
        return True, f"Signed in as {prof.get('display_name', profile_id)} ({str(prof.get('role', 'member')).title()})."

    def create_profile(
        self,
        display_name: str,
        *,
        role: str = "member",
        password: str = "",
    ) -> tuple[bool, str]:
        if not self.is_active_admin():
            return False, "Admin privileges are required to create team profiles."
        clean_name = str(display_name or "").strip()[:40]
        if not clean_name:
            return False, "Profile display name cannot be empty."
        clean_role = role.strip().lower()
        if clean_role not in VALID_ROLES:
            return False, f"Invalid role '{role}'. Choose admin, member, or guest."
        slug_base = "".join(ch if ch.isalnum() else "_" for ch in clean_name.lower()).strip("_") or "user"
        pid = slug_base
        n = 2
        while self.get_profile(pid) is not None:
            pid = f"{slug_base}_{n}"
            n += 1
        if len(password) > MAX_PASSWORD_CHARS:
            return False, f"Password must be {MAX_PASSWORD_CHARS} characters or fewer."
        salt_h, pw_h = ("", "")
        has_pw = bool(password)
        if has_pw:
            salt_h, pw_h = hash_password(password)
        entry = {
            "id": pid,
            "display_name": clean_name,
            "role": clean_role,
            "has_password": has_pw,
            "pw_salt": salt_h,
            "pw_hash": pw_h,
            "wallpaper": "",
            "icon_pack": "presentation_obsidian",
            "hf_profile": _empty_hf_profile(),
            "github_profile": _empty_github_profile(),
            "created_at": _now_iso(),
        }
        self._data.setdefault("profiles", []).append(entry)
        self._save()
        return True, f"Created {clean_role.title()} profile '{clean_name}'."

    def set_password(
        self,
        profile_id: str,
        new_password: str,
        *,
        current_password: str = "",
    ) -> tuple[bool, str]:
        if self.locked:
            return False, "Unlock the workspace before changing passwords."
        if len(new_password) > MAX_PASSWORD_CHARS:
            return False, f"Password must be {MAX_PASSWORD_CHARS} characters or fewer."
        prof = self.get_profile(profile_id)
        if prof is None:
            return False, "Profile not found."
        active = self.active_profile()
        is_self = active.get("id") == profile_id
        if not is_self and not self.is_active_admin():
            return False, "Only an Admin can reset another user's password."
        if is_self and prof.get("has_password") and not self.is_active_admin():
            if not verify_password(current_password, str(prof.get("pw_salt") or ""), str(prof.get("pw_hash") or "")):
                return False, "Current password did not match."
        if new_password:
            salt_h, pw_h = hash_password(new_password)
            prof["has_password"] = True
            prof["pw_salt"] = salt_h
            prof["pw_hash"] = pw_h
            msg = f"Updated password for {prof.get('display_name')} (salted scrypt)."
        else:
            prof["has_password"] = False
            prof["pw_salt"] = ""
            prof["pw_hash"] = ""
            msg = f"Cleared password lock for {prof.get('display_name')}."
        self._save()
        return True, msg

    def set_role(self, profile_id: str, new_role: str) -> tuple[bool, str]:
        if not self.is_active_admin():
            return False, "Admin privileges are required to change profile roles."
        clean_role = new_role.strip().lower()
        if clean_role not in VALID_ROLES:
            return False, f"Invalid role '{new_role}'."
        prof = self.get_profile(profile_id)
        if prof is None:
            return False, "Profile not found."
        if prof.get("role") == "admin" and clean_role != "admin" and self.admin_count() <= 1:
            return False, "Cannot demote the last remaining Admin profile."
        prof["role"] = clean_role
        self._save()
        return True, f"Updated {prof.get('display_name')} role to {clean_role.title()}."

    def delete_profile(self, profile_id: str) -> tuple[bool, str]:
        if not self.is_active_admin():
            return False, "Admin privileges are required to remove profiles."
        prof = self.get_profile(profile_id)
        if prof is None:
            return False, "Profile not found."
        if self.active_profile().get("id") == profile_id:
            return False, "Switch to another Admin profile before deleting the active profile."
        if prof.get("role") == "admin" and self.admin_count() <= 1:
            return False, "Cannot delete the last remaining Admin profile."
        self._data["profiles"] = [p for p in self.profiles if p.get("id") != profile_id]
        self._save()
        return True, f"Removed profile '{prof.get('display_name')}'."

    def update_profile_workspace(self, profile_id: str, *, wallpaper: str | None = None, icon_pack: str | None = None) -> None:
        if self.locked:
            return
        prof = self.get_profile(profile_id)
        if prof is None:
            return
        if wallpaper is not None:
            prof["wallpaper"] = str(wallpaper)
        if icon_pack is not None:
            prof["icon_pack"] = str(icon_pack)
        self._save()

    def set_huggingface_profile(self, profile_id: str, hf_profile: dict[str, Any]) -> tuple[bool, str]:
        """Persist non-secret Hugging Face profile metadata onto a GEM Team Profile."""
        if self.locked:
            return False, "Unlock the workspace before linking a Hugging Face profile."
        prof = self.get_profile(profile_id)
        if prof is None:
            return False, "Profile not found."
        active = self.active_profile()
        if active.get("id") != profile_id and not self.is_active_admin():
            return False, "Only an Admin can update another user's linked Hugging Face profile."
        norm = _normalize_hf_profile(hf_profile)
        if not norm["username"]:
            return False, "Valid Hugging Face username is required."
        prof["hf_profile"] = norm
        self._save()
        return True, f"Linked Hugging Face @{norm['username']} to {prof.get('display_name', profile_id)}."

    def clear_huggingface_profile(self, profile_id: str) -> tuple[bool, str]:
        """Clear linked Hugging Face metadata from a GEM Team Profile."""
        if self.locked:
            return False, "Unlock the workspace before unlinking a Hugging Face profile."
        prof = self.get_profile(profile_id)
        if prof is None:
            return False, "Profile not found."
        active = self.active_profile()
        if active.get("id") != profile_id and not self.is_active_admin():
            return False, "Only an Admin can unlink another user's Hugging Face profile."
        prof["hf_profile"] = _empty_hf_profile()
        self._save()
        return True, f"Unlinked Hugging Face from {prof.get('display_name', profile_id)}."

    def set_github_profile(self, profile_id: str, github_profile: dict[str, Any]) -> tuple[bool, str]:
        """Persist non-secret GitHub profile metadata onto a GEM Team Profile."""
        if self.locked:
            return False, "Unlock the workspace before linking a GitHub profile."
        prof = self.get_profile(profile_id)
        if prof is None:
            return False, "Profile not found."
        active = self.active_profile()
        if active.get("id") != profile_id and not self.is_active_admin():
            return False, "Only an Admin can update another user's linked GitHub profile."
        norm = _normalize_github_profile(github_profile)
        if not norm["username"]:
            return False, "Valid GitHub username is required."
        prof["github_profile"] = norm
        self._save()
        return True, f"Linked GitHub @{norm['username']} to {prof.get('display_name', profile_id)}."

    def clear_github_profile(self, profile_id: str) -> tuple[bool, str]:
        """Clear linked GitHub metadata from a GEM Team Profile."""
        if self.locked:
            return False, "Unlock the workspace before unlinking a GitHub profile."
        prof = self.get_profile(profile_id)
        if prof is None:
            return False, "Profile not found."
        active = self.active_profile()
        if active.get("id") != profile_id and not self.is_active_admin():
            return False, "Only an Admin can unlink another user's GitHub profile."
        prof["github_profile"] = _empty_github_profile()
        self._save()
        return True, f"Unlinked GitHub from {prof.get('display_name', profile_id)}."


class GemProfilesAppView:
    """Native GTK3 Multi-User Profile Selector, Password Lock Screen, & Team Admin Console."""

    def __init__(
        self,
        *,
        manager: GemProfileManager | None = None,
        on_profile_activated: Callable[[dict[str, Any]], None] | None = None,
        get_current_wallpaper: Callable[[], str] | None = None,
        get_current_icon_pack: Callable[[], str] | None = None,
        on_open_huggingface: Callable[[], None] | None = None,
        on_hf_link_changed: Callable[[], None] | None = None,
        on_open_github: Callable[[], None] | None = None,
        on_github_link_changed: Callable[[], None] | None = None,
    ) -> None:
        import gi

        gi.require_version("Gtk", "3.0")
        from gi.repository import Gtk

        self._Gtk = Gtk
        self.manager = manager or GemProfileManager()
        self._on_profile_activated = on_profile_activated
        self._get_current_wallpaper = get_current_wallpaper
        self._get_current_icon_pack = get_current_icon_pack
        self._on_open_huggingface = on_open_huggingface
        self._on_hf_link_changed = on_hf_link_changed
        self._on_open_github = on_open_github
        self._on_github_link_changed = on_github_link_changed

        self.widget = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.widget.set_border_width(16)

        # Header Bar
        hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        tcol = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        tl = Gtk.Label(label="Team Profiles & Access Control", xalign=0)
        tl.get_style_context().add_class("gem-os-settings-title")
        self.active_sub_lbl = Gtk.Label(label="", xalign=0)
        self.active_sub_lbl.get_style_context().add_class("gem-os-settings-sub")
        tcol.pack_start(tl, False, False, 0)
        tcol.pack_start(self.active_sub_lbl, False, False, 0)
        hdr.pack_start(tcol, True, True, 0)

        lock_btn = Gtk.Button(label="Lock Workspace")
        lock_btn.set_can_focus(False)
        lock_btn.get_style_context().add_class("gem-os-seg-btn")
        lock_btn.connect("clicked", lambda *_: self.lock_now())
        hdr.pack_end(lock_btn, False, False, 0)
        self.widget.pack_start(hdr, False, False, 0)

        # Lock Banner (shown when workspace is locked)
        self.lock_banner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.lock_banner.get_style_context().add_class("gem-prof-lock-banner")
        lb_t = Gtk.Label(label="Workspace Locked · Select a Profile & Enter Password to Unlock", xalign=0)
        lb_t.get_style_context().add_class("gem-os-app-label")
        self.lock_banner.pack_start(lb_t, False, False, 0)
        self.lock_banner.set_no_show_all(True)
        self.lock_banner.set_visible(False)
        self.widget.pack_start(self.lock_banner, False, False, 0)

        # Status Feedback Label
        self.status_lbl = Gtk.Label(label="Local team profiles stored with salted scrypt hashes (0600 permissions).", xalign=0)
        self.status_lbl.set_line_wrap(True)
        self.status_lbl.get_style_context().add_class("gem-os-settings-sub")
        self.widget.pack_start(self.status_lbl, False, False, 0)

        sw = Gtk.ScrolledWindow()
        sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.body_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        sw.add(self.body_box)
        self.widget.pack_start(sw, True, True, 0)

        self.refresh()

    def lock_now(self) -> None:
        self._save_active_workspace_snapshot()
        self.manager.lock_workspace()
        self.status_lbl.set_text("Workspace locked. Sign in to any profile below to resume.")
        self.refresh()

    def _save_active_workspace_snapshot(self) -> None:
        if self.manager.locked:
            return
        act = self.manager.active_profile()
        wp = self._get_current_wallpaper() if self._get_current_wallpaper else None
        pk = self._get_current_icon_pack() if self._get_current_icon_pack else None
        self.manager.update_profile_workspace(str(act.get("id") or ""), wallpaper=wp, icon_pack=pk)

    def _attempt_switch(self, profile_id: str, password: str) -> None:
        self._save_active_workspace_snapshot()
        ok, msg = self.manager.switch_profile(profile_id, password)
        self.status_lbl.set_text(msg)
        if ok and self._on_profile_activated is not None:
            self._on_profile_activated(self.manager.active_profile())
        self.refresh()

    def refresh(self) -> None:
        Gtk = self._Gtk
        act = self.manager.active_profile()
        is_locked = self.manager.locked
        is_admin = self.manager.is_active_admin()

        if is_locked:
            self.active_sub_lbl.set_text("Locked · Authenticate to unlock workspace")
        else:
            pw_badge = "Password protected" if act.get("has_password") else "No password set"
            self.active_sub_lbl.set_text(
                f"Active: {act.get('display_name')} ({str(act.get('role', 'member')).title()}) · {pw_badge}"
            )

        self.lock_banner.set_visible(is_locked)
        if is_locked:
            self.lock_banner.show_all()

        for ch in list(self.body_box.get_children()):
            self.body_box.remove(ch)

        # ---- 1. Profile Switcher Grid ----
        sec_lbl = Gtk.Label(label="TEAM PROFILES", xalign=0)
        sec_lbl.get_style_context().add_class("gem-os-settings-kicker")
        self.body_box.pack_start(sec_lbl, False, False, 0)

        for prof in self.manager.profiles:
            pid = str(prof.get("id") or "")
            dname = str(prof.get("display_name") or pid)
            role = str(prof.get("role") or "member")
            has_pw = bool(prof.get("has_password"))
            is_act = (not is_locked) and (pid == act.get("id"))

            card = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
            card.get_style_context().add_class("gem-prof-card")
            if is_act:
                card.get_style_context().add_class("gem-prof-card-active")

            initials = "".join(w[0].upper() for w in dname.split()[:2]) or "U"
            av = Gtk.Label(label=initials)
            av.get_style_context().add_class("gem-prof-avatar")
            av.set_valign(Gtk.Align.CENTER)
            card.pack_start(av, False, False, 0)

            info = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
            name_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            nl = Gtk.Label(label=dname, xalign=0)
            nl.get_style_context().add_class("gem-os-app-label")
            rl = Gtk.Label(label=role.upper())
            rl.get_style_context().add_class(
                "gem-prof-role-admin" if role == "admin" else ("gem-prof-role-member" if role == "member" else "gem-prof-role-guest")
            )
            name_row.pack_start(nl, False, False, 0)
            name_row.pack_start(rl, False, False, 0)
            if is_act:
                al = Gtk.Label(label="ACTIVE")
                al.get_style_context().add_class("gem-osapp-badge")
                name_row.pack_start(al, False, False, 0)
            hf_info = _normalize_hf_profile(prof.get("hf_profile"))
            if hf_info["username"]:
                hfl = Gtk.Label(label=f"HF: @{hf_info['username']}")
                hfl.get_style_context().add_class("gem-prof-role-member")
                name_row.pack_start(hfl, False, False, 0)
            gh_info = _normalize_github_profile(prof.get("github_profile"))
            if gh_info["username"]:
                ghl = Gtk.Label(label=f"GH: @{gh_info['username']}")
                ghl.get_style_context().add_class("gem-prof-role-admin")
                name_row.pack_start(ghl, False, False, 0)
            sub_txt = ("Password required to switch" if has_pw else "Instant switch (no password)") + (
                f" · Wallpaper: {prof.get('wallpaper')}" if prof.get("wallpaper") else ""
            ) + (
                f" · HF: {hf_info['profile_url']}" if hf_info["username"] else ""
            ) + (
                f" · GitHub: {gh_info['profile_url']}" if gh_info["username"] else ""
            )
            sl = Gtk.Label(label=sub_txt, xalign=0)
            sl.get_style_context().add_class("gem-os-settings-sub")
            info.pack_start(name_row, False, False, 0)
            info.pack_start(sl, False, False, 0)
            card.pack_start(info, True, True, 0)

            # Right controls: Password entry (if needed) + Switch/Unlock + Admin actions
            ctrl = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            ctrl.set_valign(Gtk.Align.CENTER)
            if not is_act:
                pw_ent: Any = None
                if has_pw:
                    pw_ent = Gtk.Entry()
                    pw_ent.set_visibility(False)
                    pw_ent.set_placeholder_text("Password...")
                    pw_ent.set_width_chars(14)
                    pw_ent.connect("activate", lambda e, i=pid: self._attempt_switch(i, e.get_text()))
                    ctrl.pack_start(pw_ent, False, False, 0)
                sbtn = Gtk.Button(label="Unlock" if is_locked else "Switch")
                sbtn.set_can_focus(False)
                sbtn.get_style_context().add_class("gem-os-seg-btn")
                sbtn.connect("clicked", lambda _b, i=pid, e=pw_ent: self._attempt_switch(i, e.get_text() if e is not None else ""))
                ctrl.pack_start(sbtn, False, False, 0)

            if is_admin and not is_act:
                next_role = "member" if role == "admin" else "admin"
                rbtn = Gtk.Button(label="Make Admin" if next_role == "admin" else "Demote")
                rbtn.set_can_focus(False)
                rbtn.get_style_context().add_class("gem-os-seg-btn")
                rbtn.connect("clicked", lambda _b, i=pid, nr=next_role: self._on_set_role(i, nr))
                ctrl.pack_start(rbtn, False, False, 0)

                dbtn = Gtk.Button(label="Delete")
                dbtn.set_can_focus(False)
                dbtn.get_style_context().add_class("gem-os-seg-btn")
                dbtn.connect("clicked", lambda _b, i=pid: self._on_delete_profile(i))
                ctrl.pack_start(dbtn, False, False, 0)

            card.pack_end(ctrl, False, False, 0)
            self.body_box.pack_start(card, False, False, 0)

        # ---- 2. Active User Password Setup / Update ----
        if not is_locked:
            pw_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            pw_card.get_style_context().add_class("gem-prof-card")
            ph = Gtk.Label(label=f"Password Protection for {act.get('display_name')}", xalign=0)
            ph.get_style_context().add_class("gem-os-app-label")
            pw_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            self.cur_pw_entry = None
            if act.get("has_password"):
                self.cur_pw_entry = Gtk.Entry()
                self.cur_pw_entry.set_visibility(False)
                self.cur_pw_entry.set_placeholder_text("Current password (if set)")
                pw_row.pack_start(self.cur_pw_entry, False, False, 0)
            self.new_pw_entry = Gtk.Entry()
            self.new_pw_entry.set_visibility(False)
            self.new_pw_entry.set_placeholder_text("New password (blank to clear)")
            self.new_pw_entry.set_hexpand(True)
            set_pw_btn = Gtk.Button(label="Save Password")
            set_pw_btn.set_can_focus(False)
            set_pw_btn.get_style_context().add_class("gem-os-seg-btn")
            set_pw_btn.connect(
                "clicked",
                lambda *_: self._on_save_password(
                    str(act.get("id") or ""),
                    self.new_pw_entry.get_text(),
                    self.cur_pw_entry.get_text() if self.cur_pw_entry is not None else "",
                ),
            )
            pw_row.pack_start(self.new_pw_entry, True, True, 0)
            pw_row.pack_start(set_pw_btn, False, False, 0)
            pw_card.pack_start(ph, False, False, 0)
            pw_card.pack_start(pw_row, False, False, 0)
            self.body_box.pack_start(pw_card, False, False, 0)

            # ---- 2b. Linked Hugging Face Profile for Active User ----
            hf_cur = _normalize_hf_profile(act.get("hf_profile"))
            hf_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            hf_card.get_style_context().add_class("gem-prof-card")
            hfh = Gtk.Label(label=f"Linked Hugging Face Account for {act.get('display_name')}", xalign=0)
            hfh.get_style_context().add_class("gem-os-app-label")
            if hf_cur["username"]:
                orgs_str = f" · Orgs: {', '.join(hf_cur['orgs'])}" if hf_cur["orgs"] else ""
                v_str = "Verified token" if hf_cur["verified"] else "Public handle"
                hf_sub_txt = f"Linked: @{hf_cur['username']} ({v_str}){orgs_str} · {hf_cur['profile_url']}"
            else:
                hf_sub_txt = "Not linked yet. Link your public Hugging Face handle below or open Hugging Face Studio for token/CLI linking."
            hfs = Gtk.Label(label=hf_sub_txt, xalign=0)
            hfs.set_line_wrap(True)
            hfs.get_style_context().add_class("gem-os-settings-sub")
            hf_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            self.hf_handle_entry = Gtk.Entry()
            self.hf_handle_entry.set_placeholder_text("HF username or URL (e.g. Frontal-Lobe)")
            self.hf_handle_entry.set_hexpand(True)
            if hf_cur["username"]:
                self.hf_handle_entry.set_text(hf_cur["username"])
            self.hf_handle_entry.connect("activate", lambda *_: self._on_quick_link_hf())
            hf_link_btn = Gtk.Button(label="Link Handle")
            hf_link_btn.set_can_focus(False)
            hf_link_btn.get_style_context().add_class("gem-os-seg-btn")
            hf_link_btn.connect("clicked", lambda *_: self._on_quick_link_hf())
            hf_row.pack_start(self.hf_handle_entry, True, True, 0)
            hf_row.pack_start(hf_link_btn, False, False, 0)
            if self._on_open_huggingface is not None:
                hf_studio_btn = Gtk.Button(label="Token & Repos...")
                hf_studio_btn.set_can_focus(False)
                hf_studio_btn.get_style_context().add_class("gem-os-seg-btn")
                hf_studio_btn.connect("clicked", lambda *_: self._on_open_huggingface())
                hf_row.pack_start(hf_studio_btn, False, False, 0)
            if hf_cur["username"]:
                hf_un_btn = Gtk.Button(label="Unlink")
                hf_un_btn.set_can_focus(False)
                hf_un_btn.get_style_context().add_class("gem-os-seg-btn")
                hf_un_btn.connect("clicked", lambda *_: self._on_unlink_hf())
                hf_row.pack_start(hf_un_btn, False, False, 0)
            hf_card.pack_start(hfh, False, False, 0)
            hf_card.pack_start(hfs, False, False, 0)
            hf_card.pack_start(hf_row, False, False, 0)
            self.body_box.pack_start(hf_card, False, False, 0)

            # ---- 2c. Linked GitHub Account for Active User ----
            gh_cur = _normalize_github_profile(act.get("github_profile"))
            gh_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            gh_card.get_style_context().add_class("gem-prof-card")
            ghh = Gtk.Label(label=f"Linked GitHub Account for {act.get('display_name')}", xalign=0)
            ghh.get_style_context().add_class("gem-os-app-label")
            if gh_cur["username"]:
                g_orgs_str = f" · Orgs: {', '.join(gh_cur['orgs'])}" if gh_cur["orgs"] else ""
                gv_str = "Verified token" if gh_cur["verified"] else "Public handle"
                gh_sub_txt = f"Linked: @{gh_cur['username']} ({gv_str}){g_orgs_str} · {gh_cur['profile_url']}"
            else:
                gh_sub_txt = "Not linked yet. Link your public GitHub username below or open GitHub Studio for token/CLI linking."
            ghs = Gtk.Label(label=gh_sub_txt, xalign=0)
            ghs.set_line_wrap(True)
            ghs.get_style_context().add_class("gem-os-settings-sub")
            gh_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            self.gh_handle_entry = Gtk.Entry()
            self.gh_handle_entry.set_placeholder_text("GitHub username or URL (e.g. Nicholas-Michael-Kloster)")
            self.gh_handle_entry.set_hexpand(True)
            if gh_cur["username"]:
                self.gh_handle_entry.set_text(gh_cur["username"])
            self.gh_handle_entry.connect("activate", lambda *_: self._on_quick_link_gh())
            gh_link_btn = Gtk.Button(label="Link Handle")
            gh_link_btn.set_can_focus(False)
            gh_link_btn.get_style_context().add_class("gem-os-seg-btn")
            gh_link_btn.connect("clicked", lambda *_: self._on_quick_link_gh())
            gh_row.pack_start(self.gh_handle_entry, True, True, 0)
            gh_row.pack_start(gh_link_btn, False, False, 0)
            if self._on_open_github is not None:
                gh_studio_btn = Gtk.Button(label="Token & Repos...")
                gh_studio_btn.set_can_focus(False)
                gh_studio_btn.get_style_context().add_class("gem-os-seg-btn")
                gh_studio_btn.connect("clicked", lambda *_: self._on_open_github())
                gh_row.pack_start(gh_studio_btn, False, False, 0)
            if gh_cur["username"]:
                gh_un_btn = Gtk.Button(label="Unlink")
                gh_un_btn.set_can_focus(False)
                gh_un_btn.get_style_context().add_class("gem-os-seg-btn")
                gh_un_btn.connect("clicked", lambda *_: self._on_unlink_gh())
                gh_row.pack_start(gh_un_btn, False, False, 0)
            gh_card.pack_start(ghh, False, False, 0)
            gh_card.pack_start(ghs, False, False, 0)
            gh_card.pack_start(gh_row, False, False, 0)
            self.body_box.pack_start(gh_card, False, False, 0)

        # ---- 3. Admin Panel: Add New Team Profile ----
        if is_admin:
            adm_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            adm_card.get_style_context().add_class("gem-prof-card")
            ah = Gtk.Label(label="Admin · Add Team Member Profile", xalign=0)
            ah.get_style_context().add_class("gem-os-app-label")
            arow = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            self.add_name_entry = Gtk.Entry()
            self.add_name_entry.set_placeholder_text("Full name (e.g. Alex Chen)")
            self.add_name_entry.set_hexpand(True)
            self.add_role_combo = Gtk.ComboBoxText()
            for r in VALID_ROLES:
                self.add_role_combo.append(r, r.title())
            self.add_role_combo.set_active_id("member")
            self.add_pw_entry = Gtk.Entry()
            self.add_pw_entry.set_visibility(False)
            self.add_pw_entry.set_placeholder_text("Initial password (optional)")
            add_btn = Gtk.Button(label="+ Create Profile")
            add_btn.set_can_focus(False)
            add_btn.get_style_context().add_class("gem-os-seg-btn")
            add_btn.connect("clicked", lambda *_: self._on_create_profile())
            arow.pack_start(self.add_name_entry, True, True, 0)
            arow.pack_start(self.add_role_combo, False, False, 0)
            arow.pack_start(self.add_pw_entry, False, False, 0)
            arow.pack_start(add_btn, False, False, 0)
            adm_card.pack_start(ah, False, False, 0)
            adm_card.pack_start(arow, False, False, 0)
            self.body_box.pack_start(adm_card, False, False, 0)

        self.body_box.show_all()

    def _on_create_profile(self) -> None:
        name = self.add_name_entry.get_text()
        role = self.add_role_combo.get_active_id() or "member"
        pw = self.add_pw_entry.get_text()
        ok, msg = self.manager.create_profile(name, role=role, password=pw)
        self.status_lbl.set_text(msg)
        if ok:
            self.refresh()

    def _on_save_password(self, profile_id: str, new_pw: str, cur_pw: str) -> None:
        ok, msg = self.manager.set_password(profile_id, new_pw, current_password=cur_pw)
        self.status_lbl.set_text(msg)
        self.refresh()

    def _on_set_role(self, profile_id: str, new_role: str) -> None:
        ok, msg = self.manager.set_role(profile_id, new_role)
        self.status_lbl.set_text(msg)
        self.refresh()

    def _on_delete_profile(self, profile_id: str) -> None:
        ok, msg = self.manager.delete_profile(profile_id)
        self.status_lbl.set_text(msg)
        self.refresh()

    def _on_quick_link_hf(self) -> None:
        from .gem_huggingface_app import link_profile_by_handle
        handle = self.hf_handle_entry.get_text().strip() if hasattr(self, "hf_handle_entry") else ""
        res = link_profile_by_handle(self.manager, handle)
        self.status_lbl.set_text(str(res.get("message") or res.get("error") or ""))
        self.refresh()
        if self._on_hf_link_changed is not None:
            try:
                self._on_hf_link_changed()
            except Exception:
                pass

    def _on_unlink_hf(self) -> None:
        from .gem_huggingface_app import unlink_profile_huggingface
        res = unlink_profile_huggingface(self.manager)
        self.status_lbl.set_text(str(res.get("message") or res.get("error") or ""))
        self.refresh()
        if self._on_hf_link_changed is not None:
            try:
                self._on_hf_link_changed()
            except Exception:
                pass

    def _on_quick_link_gh(self) -> None:
        from .gem_github_app import link_github_by_handle
        handle = self.gh_handle_entry.get_text().strip() if hasattr(self, "gh_handle_entry") else ""
        res = link_github_by_handle(self.manager, handle)
        self.status_lbl.set_text(str(res.get("message") or res.get("error") or ""))
        self.refresh()
        if self._on_github_link_changed is not None:
            try:
                self._on_github_link_changed()
            except Exception:
                pass

    def _on_unlink_gh(self) -> None:
        from .gem_github_app import unlink_profile_github
        res = unlink_profile_github(self.manager)
        self.status_lbl.set_text(str(res.get("message") or res.get("error") or ""))
        self.refresh()
        if self._on_github_link_changed is not None:
            try:
                self._on_github_link_changed()
            except Exception:
                pass
