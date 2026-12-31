"""Ubuntu / libadwaita-inspired Settings UI primitives for GEM OS (GTK 3).

Provides responsive centered clamp layout, grouped boxed-list preference cards
with hairline dividers, action/switch/navigation rows, centered panel headers,
and flat symbolic icon buttons matching modern Ubuntu desktop Settings while
preserving GEM's dark optical surface and crimson-pink active accents.

Zero `background-color` CSS rules (strict `background:` for GTK3 theme safety)
and zero U+2014 em dashes.
"""
from __future__ import annotations

from typing import Any, Callable, Sequence

ADW_SETTINGS_CSS = """
.gem-adw-rail-wrap {
    background: alpha(@theme_fg_color, 0.032);
    border-right: 1px solid alpha(@theme_fg_color, 0.09);
}
.gem-adw-rail-hdr {
    padding: 10px 10px 6px 10px;
}
.gem-adw-rail-title {
    font-size: 13.5px;
    font-weight: 700;
    color: @theme_fg_color;
}
.gem-adw-rail-search {
    margin: 2px 10px 8px 10px;
    min-height: 30px;
    border-radius: 8px;
}
.gem-adw-page-hdr {
    padding: 10px 18px 8px 18px;
}
.gem-adw-page-title {
    font-size: 14px;
    font-weight: 700;
    color: @theme_fg_color;
}
.gem-adw-page-sub {
    font-size: 11px;
    color: alpha(@theme_fg_color, 0.62);
}
.gem-adw-section-title {
    font-size: 13px;
    font-weight: 700;
    color: @theme_fg_color;
}
.gem-adw-group {
    border-radius: 12px;
    border: 1px solid alpha(@theme_fg_color, 0.07);
    background: alpha(@theme_fg_color, 0.068);
}
.gem-adw-sep {
    background: alpha(@theme_fg_color, 0.075);
    min-height: 1px;
}
.gem-adw-row {
    padding: 12px 16px;
    min-height: 24px;
    color: @theme_fg_color;
}
.gem-adw-row-btn {
    padding: 12px 16px;
    min-height: 24px;
    border: none;
    border-radius: 0px;
    background: transparent;
    background-image: none;
    box-shadow: none;
    color: @theme_fg_color;
}
.gem-adw-row-btn label,
.gem-adw-row-btn image {
    color: @theme_fg_color;
}
.gem-adw-row-btn:hover {
    background: alpha(@theme_fg_color, 0.065);
}
.gem-adw-row-first {
    border-radius: 11px 11px 0px 0px;
}
.gem-adw-row-last {
    border-radius: 0px 0px 11px 11px;
}
.gem-adw-row-only {
    border-radius: 11px;
}
.gem-adw-row-title {
    font-size: 13px;
    font-weight: 500;
    color: @theme_fg_color;
}
.gem-adw-row-sub,
.gem-adw-row-btn .gem-adw-row-sub {
    font-size: 11.5px;
    color: alpha(@theme_fg_color, 0.60);
}
.gem-adw-row-val {
    font-size: 12.5px;
    color: alpha(@theme_fg_color, 0.80);
}
.gem-adw-icon-btn {
    padding: 6px;
    min-width: 28px;
    min-height: 28px;
    border-radius: 8px;
    border: none;
    background: transparent;
    background-image: none;
    box-shadow: none;
    color: alpha(@theme_fg_color, 0.88);
}
.gem-adw-icon-btn image {
    color: alpha(@theme_fg_color, 0.88);
}
.gem-adw-icon-btn:hover {
    background: alpha(@theme_fg_color, 0.11);
}
.gem-adw-icon-btn-active {
    background: alpha(@theme_fg_color, 0.14);
}
.gem-adw-chevron,
.gem-adw-row-btn .gem-adw-chevron {
    color: alpha(@theme_fg_color, 0.62);
}
.gem-adw-pin-btn {
    padding: 3px 10px;
    min-height: 24px;
    border-radius: 7px;
    border: 1px solid alpha(@theme_fg_color, 0.13);
    background: alpha(@theme_fg_color, 0.04);
    background-image: none;
    box-shadow: none;
    color: alpha(@theme_fg_color, 0.76);
    font-size: 11px;
    font-weight: 500;
}
.gem-adw-pin-btn:hover {
    background: alpha(@theme_fg_color, 0.10);
    color: @theme_fg_color;
}
.gem-adw-status-banner {
    padding: 9px 14px;
    border-radius: 10px;
    border: 1px solid alpha(#60A5FA, 0.35);
    background: alpha(#60A5FA, 0.10);
    font-size: 12px;
}
.gem-adw-status-err {
    border-color: alpha(#F43F5E, 0.45);
    background: alpha(#F43F5E, 0.12);
}
.gem-adw-empty-box {
    padding: 28px 20px;
}
.gem-adw-empty-title {
    font-size: 15px;
    font-weight: 700;
}
.gem-adw-empty-sub {
    font-size: 12px;
    opacity: 0.65;
}
.gem-adw-pill-btn {
    padding: 6px 16px;
    border-radius: 8px;
    border: 1px solid alpha(@theme_fg_color, 0.14);
    background: alpha(@theme_fg_color, 0.08);
    background-image: none;
    box-shadow: none;
    color: alpha(@theme_fg_color, 0.92);
    font-size: 12.5px;
    font-weight: 600;
}
.gem-adw-pill-btn label {
    color: alpha(@theme_fg_color, 0.92);
}
.gem-adw-pill-btn:hover {
    background: alpha(@theme_fg_color, 0.14);
}
.gem-os-settings-root combobox button,
.gem-os-settings-root combobox button label,
.gem-os-settings-root combobox cellview {
    color: alpha(@theme_fg_color, 0.92);
}
.gem-os-settings-root scale highlight {
    background: #E11D48;
    border-color: #E11D48;
}
.gem-adw-suggested-btn {
    padding: 6px 18px;
    border-radius: 8px;
    border: 1px solid #E11D48;
    background: #E11D48;
    background-image: none;
    box-shadow: none;
    color: #FFFFFF;
    font-size: 12.5px;
    font-weight: 600;
}
.gem-adw-suggested-btn:hover {
    background: #BE123C;
    border-color: #BE123C;
}
.gem-adw-destructive-btn {
    padding: 6px 16px;
    border-radius: 8px;
    border: 1px solid alpha(#F43F5E, 0.45);
    background: alpha(#F43F5E, 0.14);
    background-image: none;
    box-shadow: none;
    color: #FDA4AF;
    font-size: 12.5px;
    font-weight: 600;
}
.gem-adw-destructive-btn:hover {
    background: alpha(#F43F5E, 0.24);
}
.gem-adw-qr-frame {
    padding: 14px;
    border-radius: 14px;
    background: #FFFFFF;
}
.gem-os-settings-root switch:checked {
    background: #E11D48;
    border-color: #E11D48;
}
.gem-os-settings-root switch:checked slider {
    background: #FFFFFF;
}
"""


def _import_gtk() -> tuple[Any, Any, Any]:
    import gi

    gi.require_version("Gtk", "3.0")
    gi.require_version("Gdk", "3.0")
    from gi.repository import Gdk, Gio, Gtk

    return Gtk, Gdk, Gio


def make_symbolic_icon(icon_name: str, size: int = 16) -> Any:
    """Create a crisp symbolic Gtk.Image with graceful fallback."""
    Gtk, _, Gio = _import_gtk()
    gicon = Gio.ThemedIcon.new_with_default_fallbacks(icon_name)
    img = Gtk.Image.new_from_gicon(gicon, Gtk.IconSize.MENU)
    img.set_pixel_size(int(size))
    return img


def make_composite_wifi_icon(signal_icon_name: str, *, encrypted: bool = False, size: int = 18) -> Any:
    """Render an Ubuntu-style Wi-Fi signal icon with an optional subtle padlock overlay."""
    Gtk, _, _ = _import_gtk()
    if not encrypted:
        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        box.set_size_request(size + 6, size + 2)
        box.set_valign(Gtk.Align.CENTER)
        ico = make_symbolic_icon(signal_icon_name, size=size)
        box.pack_start(ico, False, False, 0)
        return box

    ov = Gtk.Overlay()
    ov.set_size_request(size + 6, size + 2)
    ov.set_valign(Gtk.Align.CENTER)
    base = make_symbolic_icon(signal_icon_name, size=size)
    base.set_halign(Gtk.Align.START)
    base.set_valign(Gtk.Align.CENTER)
    ov.add(base)

    lock = make_symbolic_icon("system-lock-screen-symbolic", size=max(9, size // 2))
    lock.set_halign(Gtk.Align.END)
    lock.set_valign(Gtk.Align.END)
    ov.add_overlay(lock)
    ov.set_overlay_pass_through(lock, True)
    return ov


def make_clamp_bin(child: Any, *, max_width: int = 600, margin_h: int = 24) -> Any:
    """Center a child widget horizontally up to max_width (GTK3 AdwClamp equivalent)."""
    Gtk, Gdk, _ = _import_gtk()

    class _UbuntuClampBin(Gtk.Bin):
        def __init__(self, mw: int, mh: int) -> None:
            super().__init__()
            self._mw = int(mw)
            self._mh = int(mh)

        def do_get_request_mode(self) -> Any:
            return Gtk.SizeRequestMode.HEIGHT_FOR_WIDTH

        def do_get_preferred_width(self) -> tuple[int, int]:
            ch = self.get_child()
            if ch is None or not ch.get_visible():
                return (0, 0)
            mn, nat = ch.get_preferred_width()
            pad = 2 * self._mh
            return (min(mn, self._mw) + pad, max(min(nat, self._mw), min(self._mw, max(mn, 320))) + pad)

        def do_get_preferred_height(self) -> tuple[int, int]:
            ch = self.get_child()
            if ch is None or not ch.get_visible():
                return (0, 0)
            return ch.get_preferred_height_for_width(self._mw)

        def do_get_preferred_height_for_width(self, width: int) -> tuple[int, int]:
            ch = self.get_child()
            if ch is None or not ch.get_visible():
                return (0, 0)
            avail = max(1, min(self._mw, int(width) - 2 * self._mh))
            return ch.get_preferred_height_for_width(avail)

        def do_size_allocate(self, allocation: Any) -> None:
            self.set_allocation(allocation)
            ch = self.get_child()
            if ch is None or not ch.get_visible():
                return
            avail = max(1, int(allocation.width) - 2 * self._mh)
            w = min(self._mw, avail)
            child_alloc = Gdk.Rectangle()
            child_alloc.x = int(allocation.x) + (int(allocation.width) - w) // 2
            child_alloc.y = int(allocation.y)
            child_alloc.width = w
            child_alloc.height = int(allocation.height)
            ch.size_allocate(child_alloc)

    clamp = _UbuntuClampBin(max_width, margin_h)
    clamp.add(child)
    return clamp


def make_icon_button(
    icon_name: str,
    *,
    tooltip: str = "",
    on_click: Callable[[], None] | None = None,
    size: int = 16,
    accessible_name: str = "",
) -> Any:
    """Create a flat Ubuntu-style symbolic icon button."""
    Gtk, _, _ = _import_gtk()
    btn = Gtk.Button()
    btn.set_relief(Gtk.ReliefStyle.NONE)
    btn.set_can_focus(False)
    btn.set_valign(Gtk.Align.CENTER)
    btn.get_style_context().add_class("gem-adw-icon-btn")
    btn.add(make_symbolic_icon(icon_name, size=size))
    if tooltip:
        btn.set_tooltip_text(tooltip)
    if accessible_name:
        try:
            acc = btn.get_accessible()
            if acc is not None:
                acc.set_name(accessible_name)
        except Exception:
            pass
    if on_click is not None:
        btn.connect("clicked", lambda *_: on_click())
    return btn


def make_page_header(
    title: str,
    subtitle: str = "",
    *,
    pin_button: Any | None = None,
    back_button: Any | None = None,
) -> tuple[Any, Any, Any]:
    """Build an Ubuntu-style centered header bar with bold title and optional status subtitle."""
    Gtk, _, _ = _import_gtk()
    hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
    hdr.get_style_context().add_class("gem-adw-page-hdr")

    if back_button is not None:
        hdr.pack_start(back_button, False, False, 0)

    center = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
    center.set_valign(Gtk.Align.CENTER)
    t_lbl = Gtk.Label(label=title)
    t_lbl.set_halign(Gtk.Align.CENTER)
    t_lbl.get_style_context().add_class("gem-adw-page-title")
    s_lbl = Gtk.Label(label=subtitle)
    s_lbl.set_halign(Gtk.Align.CENTER)
    s_lbl.set_line_wrap(True)
    s_lbl.set_max_width_chars(68)
    s_lbl.get_style_context().add_class("gem-adw-page-sub")
    center.pack_start(t_lbl, False, False, 0)
    center.pack_start(s_lbl, False, False, 0)
    if not subtitle:
        s_lbl.set_no_show_all(True)
        s_lbl.hide()

    hdr.set_center_widget(center)
    if pin_button is not None:
        hdr.pack_end(pin_button, False, False, 0)
    return hdr, t_lbl, s_lbl


def make_section_header(
    title: str,
    *,
    inline_widgets: Sequence[Any] = (),
    end_widgets: Sequence[Any] = (),
) -> Any:
    """Build a bold Ubuntu section header sitting directly above a boxed-list group."""
    Gtk, _, _ = _import_gtk()
    row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
    row.set_margin_top(14)
    row.set_margin_bottom(6)
    row.set_margin_start(2)
    row.set_margin_end(2)

    lbl = Gtk.Label(label=title, xalign=0)
    lbl.get_style_context().add_class("gem-adw-section-title")
    row.pack_start(lbl, False, False, 0)
    for w in inline_widgets:
        row.pack_start(w, False, False, 0)
    for w in end_widgets:
        row.pack_end(w, False, False, 0)
    return row


def apply_group_row_corners(rows: Sequence[Any]) -> None:
    """Tag first/last/only clickable rows in a boxed group for clean rounded hover clipping."""
    n = len(rows)
    for idx, row in enumerate(rows):
        sc = row.get_style_context()
        for cls in ("gem-adw-row-first", "gem-adw-row-last", "gem-adw-row-only"):
            sc.remove_class(cls)
        if n == 1:
            sc.add_class("gem-adw-row-only")
        elif idx == 0:
            sc.add_class("gem-adw-row-first")
        elif idx == n - 1:
            sc.add_class("gem-adw-row-last")


def populate_boxed_group(group_box: Any, rows: Sequence[Any]) -> None:
    """Replace children of an existing boxed-list group with hairline separators."""
    Gtk, _, _ = _import_gtk()
    for ch in list(group_box.get_children()):
        group_box.remove(ch)
    apply_group_row_corners(rows)
    for idx, r in enumerate(rows):
        if idx > 0:
            sep = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
            sep.get_style_context().add_class("gem-adw-sep")
            group_box.pack_start(sep, False, False, 0)
        group_box.pack_start(r, False, False, 0)
    group_box.show_all()


def make_boxed_group(rows: Sequence[Any] = ()) -> Any:
    """Build an Ubuntu libadwaita boxed-list card grouping related rows with hairline dividers."""
    Gtk, _, _ = _import_gtk()
    group = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
    group.get_style_context().add_class("gem-adw-group")
    if rows:
        populate_boxed_group(group, rows)
    return group


def make_action_row(
    title: str,
    subtitle: str = "",
    *,
    prefix: Any | None = None,
    suffix: Any | None = None,
    on_click: Callable[[], None] | None = None,
    show_chevron: bool = False,
    tooltip: str = "",
) -> Any:
    """Build an Ubuntu-style preference row (clickable button row when on_click is set)."""
    Gtk, _, _ = _import_gtk()
    inner = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
    if prefix is not None:
        prefix.set_valign(Gtk.Align.CENTER)
        inner.pack_start(prefix, False, False, 0)

    tbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    tbox.set_valign(Gtk.Align.CENTER)
    t_lbl = Gtk.Label(label=title, xalign=0)
    t_lbl.set_ellipsize(3)  # Pango.EllipsizeMode.END
    t_lbl.get_style_context().add_class("gem-adw-row-title")
    tbox.pack_start(t_lbl, False, False, 0)
    if subtitle:
        s_lbl = Gtk.Label(label=subtitle, xalign=0)
        s_lbl.set_line_wrap(True)
        s_lbl.set_max_width_chars(52)
        s_lbl.get_style_context().add_class("gem-adw-row-sub")
        tbox.pack_start(s_lbl, False, False, 0)
    inner.pack_start(tbox, True, True, 0)

    if show_chevron:
        chev = make_symbolic_icon("go-next-symbolic", size=15)
        chev.set_valign(Gtk.Align.CENTER)
        chev.get_style_context().add_class("gem-adw-chevron")
        inner.pack_end(chev, False, False, 0)
    if suffix is not None:
        suffix.set_valign(Gtk.Align.CENTER)
        inner.pack_end(suffix, False, False, 0)

    if on_click is not None:
        btn = Gtk.Button()
        btn.set_relief(Gtk.ReliefStyle.NONE)
        btn.set_can_focus(False)
        btn.get_style_context().add_class("gem-adw-row-btn")
        btn.add(inner)
        if tooltip:
            btn.set_tooltip_text(tooltip)
        btn.connect("clicked", lambda *_: on_click())
        return btn

    inner.get_style_context().add_class("gem-adw-row")
    if tooltip:
        inner.set_tooltip_text(tooltip)
    return inner


def make_switch_row(
    title: str,
    subtitle: str = "",
    *,
    active: bool = False,
    on_toggled: Callable[[bool], None] | None = None,
    prefix: Any | None = None,
) -> tuple[Any, Any]:
    """Build an Ubuntu-style preference row with a right-aligned Gtk.Switch."""
    Gtk, _, _ = _import_gtk()
    sw = Gtk.Switch()
    sw.set_active(bool(active))
    sw.set_valign(Gtk.Align.CENTER)
    if on_toggled is not None:
        sw.connect("state-set", lambda _w, st: (on_toggled(bool(st)), False)[1])
    row = make_action_row(title, subtitle, prefix=prefix, suffix=sw)
    return row, sw
