"""Clean-Room Selectable App Icon Packs & Canvas Backdrops for GEM OS Shell.

Provides five distinct, lossless Cairo vector App Looks (plus per-app look overrides
and local custom image binding) so every GEM app has an immediately recognizable
silhouette and users can choose their own aesthetic across Show Apps, the Canvas
desktop, and open full-panel app headers:

  1. ``presentation_obsidian`` (Obsidian '87):
     Bold 1980s technical presentation instrument silhouettes in crisp silver-ivory
     and GEM Blue/Pink highlights inside chamfered double-rule dark plates.
  2. ``presentation_plate`` (Litho Plate '87):
     High-contrast black-ink instrument silhouettes on warm architectural ivory
     drafting plates with notched corners and subtle Blue/Pink registration marks.
  3. ``presentation_blueprint`` (Blueprint '87):
     Luminous Blue/Pink schematic wireframes over midnight technical plates with
     corner registration pips and hairline drafting grid.
  4. ``gem_optical`` (GEM Optical):
     Minimalist dark squircle cards with geometric dual-tone Blue/Black/Pink glyphs.
  5. ``bare_ink`` (Bare Ink):
     Containerless high-contrast instrument silhouettes floating directly on canvas.

All built-in artwork is 100% original procedural Cairo geometry with zero external
assets and zero network dependencies.
"""
from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass
import math
import os
from pathlib import Path
from typing import Any, Mapping

import cairo

from .gem_repo_helix import REPO_HELIX_ICON_MOTIFS, resolve_repo_helix_motif

# ---------------------------------------------------------------------------
# Pack & Backdrop Catalogs
# ---------------------------------------------------------------------------

DEFAULT_ICON_PACK: str = "presentation_obsidian"
DEFAULT_CANVAS_BACKDROP: str = "clean"


@dataclass(frozen=True)
class GemIconPackSpec:
    """Declarative metadata for one built-in selectable GEM App Look."""

    id: str
    label: str
    short_label: str
    style_family: str  # "presentation" | "optical" | "bare"
    frame_style: str  # "chamfer_dark" | "litho_plate" | "blueprint" | "squircle" | "none"
    description: str


GEM_ICON_PACKS: tuple[GemIconPackSpec, ...] = (
    GemIconPackSpec(
        id="presentation_obsidian",
        label="Obsidian '87",
        short_label="Obsidian '87",
        style_family="presentation",
        frame_style="chamfer_dark",
        description="Bold 1987 technical instrument silhouettes on dark chamfered double-rule plates.",
    ),
    GemIconPackSpec(
        id="presentation_plate",
        label="Litho Plate '87",
        short_label="Litho Plate",
        style_family="presentation",
        frame_style="litho_plate",
        description="High-contrast black ink instruments on warm ivory drafting plates with corner notches.",
    ),
    GemIconPackSpec(
        id="presentation_blueprint",
        label="Blueprint '87",
        short_label="Blueprint",
        style_family="presentation",
        frame_style="blueprint",
        description="GEM Blue and Pink schematic drafting linework with corner pips and grid backdrop.",
    ),
    GemIconPackSpec(
        id="gem_optical",
        label="GEM Optical",
        short_label="Optical",
        style_family="optical",
        frame_style="squircle",
        description="Clean minimalist dark squircles with geometric dual-tone Blue, Black, and Pink glyphs.",
    ),
    GemIconPackSpec(
        id="bare_ink",
        label="Bare Ink",
        short_label="Bare Ink",
        style_family="presentation",
        frame_style="none",
        description="Borderless floating instrument silhouettes with zero frame box behind icons.",
    ),
)

GEM_ICON_PACK_BY_ID: dict[str, GemIconPackSpec] = {p.id: p for p in GEM_ICON_PACKS}


@dataclass(frozen=True)
class GemCanvasBackdropSpec:
    """Declarative metadata for optional low-opacity Canvas desktop backdrops."""

    id: str
    label: str
    description: str


GEM_CANVAS_BACKDROPS: tuple[GemCanvasBackdropSpec, ...] = (
    GemCanvasBackdropSpec(
        id="clean",
        label="Clean Matte",
        description="Quiet blank desktop canvas with zero background graphics.",
    ),
    GemCanvasBackdropSpec(
        id="grid_87",
        label="Horizon Grid '87",
        description="Subtle perspective horizon grid across the lower Canvas desktop.",
    ),
    GemCanvasBackdropSpec(
        id="frame_87",
        label="Drafting Border '87",
        description="Architectural chamfered corner border with subtle registration pips.",
    ),
)

GEM_CANVAS_BACKDROP_BY_ID: dict[str, GemCanvasBackdropSpec] = {b.id: b for b in GEM_CANVAS_BACKDROPS}

EXTRA_CANVAS_PATTERNS: tuple[GemCanvasBackdropSpec, ...] = (
    GemCanvasBackdropSpec(
        id="dots",
        label="Dot Matrix",
        description="Minimal architectural 24px micro-dot coordinate field.",
    ),
    GemCanvasBackdropSpec(
        id="iso",
        label="Isometric Lattice",
        description="Low-opacity 30-degree drafting grid across the Canvas.",
    ),
    GemCanvasBackdropSpec(
        id="vignette",
        label="Studio Glow",
        description="Subtle dual-accent optical ambient vignette.",
    ),
)

ALL_CANVAS_PATTERN_IDS: tuple[str, ...] = tuple(
    [b.id for b in GEM_CANVAS_BACKDROPS] + [b.id for b in EXTRA_CANVAS_PATTERNS]
)

CUSTOM_FILE_PREFIX: str = "file:"
DR_ICON_PREFIX: str = "dr:"
BUILTIN_WALLPAPER_PREFIX: str = "builtin:"
DEFAULT_CANVAS_WALLPAPER: str = "builtin:00_optical_corridor"
DEFAULT_CANVAS_BG_DIM: float = 0.15
_ICONS_DIR = Path(__file__).resolve().parent / "icons"
_DR_ICONS_DIR = _ICONS_DIR / "dr_icons"
_BRAND_ICONS_DIR = _ICONS_DIR / "brands"
_WALLPAPERS_DIR = _ICONS_DIR.parent / "wallpapers"


@dataclass(frozen=True)
class GemWallpaperSpec:
    """Declarative metadata for one bundled unbranded 1920x1080 GEM wallpaper."""

    id: str
    label: str
    filename: str
    description: str

    @property
    def path(self) -> Path:
        return _WALLPAPERS_DIR / self.filename


BUILT_IN_WALLPAPERS: tuple[GemWallpaperSpec, ...] = (
    GemWallpaperSpec("11_american_flag", "American Flag", "11_american_flag.jpg", "Dignified 50-star, 13-stripe American Flag with subtle woven textile shading."),
    GemWallpaperSpec("00_optical_corridor", "Optical Corridor", "00_optical_corridor.jpg", "Default 3D vanishing-point architectural corridor with a Nuclide blue-to-pink optical grid over deep obsidian."),
    GemWallpaperSpec("01_obsidian_horizon", "Obsidian Horizon", "01_obsidian_horizon.jpg", "Velvety obsidian sky with crisp architectural vanishing-point perspective grid."),
    GemWallpaperSpec("02_optical_prism", "Optical Prism", "02_optical_prism.jpg", "Flowing blue, frost-white, and pink optical silk waves over deep obsidian."),
    GemWallpaperSpec("03_deep_space_nebula", "Deep Space Nebula", "03_deep_space_nebula.jpg", "Calm astronomical sapphire and violet dust clouds with pinpoint stars."),
    GemWallpaperSpec("04_sm124_drafting", "Drafting Lattice", "04_sm124_drafting.jpg", "Minimalist monochrome matte slate with concentric drafting compass arcs."),
    GemWallpaperSpec("05_botanical_midnight", "Botanical Midnight", "05_botanical_midnight.jpg", "Deep teal-emerald velvet atmosphere with warm amber and rose botanical light."),
    GemWallpaperSpec("06_isometric_sapphire", "Isometric Sapphire", "06_isometric_sapphire.jpg", "Layered translucent sapphire glass planes with hairline frost highlights."),
    GemWallpaperSpec("07_warm_graphite", "Warm Graphite", "07_warm_graphite.jpg", "Minimalist architectural charcoal sculpted light-and-shadow diagonal planes."),
    GemWallpaperSpec("08_rose_quartz_dawn", "Rose Quartz Dawn", "08_rose_quartz_dawn.jpg", "Twilight transition from midnight violet through layered rose-quartz horizons."),
    GemWallpaperSpec("09_deep_ocean_contour", "Ocean Contours", "09_deep_ocean_contour.jpg", "Smooth bathymetric elevation contour lines over deep abyssal blue."),
    GemWallpaperSpec("10_midnight_ribbon", "Harmonic Envelope", "10_midnight_ribbon.jpg", "Sweeping blue-white-pink harmonic envelope curves over matte black."),
)

BUILT_IN_WALLPAPER_BY_ID: dict[str, GemWallpaperSpec] = {w.id: w for w in BUILT_IN_WALLPAPERS}


def resolve_wallpaper_path(spec: str | None) -> str:
    """Resolve a ``builtin:<id>`` wallpaper token or filesystem path to an absolute file path."""
    raw = str(spec or "").strip()
    if not raw:
        return ""
    if raw.startswith(BUILTIN_WALLPAPER_PREFIX):
        wid = raw[len(BUILTIN_WALLPAPER_PREFIX) :].strip()
        wp = BUILT_IN_WALLPAPER_BY_ID.get(wid)
        if wp is not None and wp.path.is_file():
            return str(wp.path)
        return ""
    p = Path(raw).expanduser()
    return str(p) if p.is_file() else raw

DR_ICON_CATALOG: tuple[tuple[str, str, Path], ...] = (
    ('gem2ico', 'GEM/2 Blue', _DR_ICONS_DIR / "gem2ico.png"),
    ('gem2red', 'GEM/2 Red', _DR_ICONS_DIR / "gem2red.png"),
    ('gem3ico', 'GEM/3 Classic', _DR_ICONS_DIR / "gem3ico.png"),
    ('gem3red', 'GEM/3 Red', _DR_ICONS_DIR / "gem3red.png"),
    ('pc', 'PC Desktop', _DR_ICONS_DIR / "pc.png"),
    ('tarfile', 'TAR Reel', _DR_ICONS_DIR / "tarfile.png"),
    ('viewmax2', 'ViewMAX/2', _DR_ICONS_DIR / "viewmax2.png"),
    ('zipfile', 'ZIP Archive', _DR_ICONS_DIR / "zipfile.png"),
    ('rcs', 'RCS Hammer', _DR_ICONS_DIR / "rcs.png"),
    ('palette', 'RGB Palette', _DR_ICONS_DIR / "palette.png"),
    ('monitor', 'CRT Monitor', _DR_ICONS_DIR / "monitor.png"),
    ('sysfont', 'System Font', _DR_ICONS_DIR / "sysfont.png"),
    ('edicon', 'Icon Editor', _DR_ICONS_DIR / "edicon.png"),
    ('gem3warn', 'GEM/3 Alert', _DR_ICONS_DIR / "gem3warn.png"),
    ('growbox', 'GrowBox', _DR_ICONS_DIR / "growbox.png"),
    ('screendr', 'Screen Drv', _DR_ICONS_DIR / "screendr.png"),
    ('screendr256', '256-Col Drv', _DR_ICONS_DIR / "screendr256.png"),
    ('uitest', 'UI Test', _DR_ICONS_DIR / "uitest.png"),
    ('vgapatch', 'VGA Patch', _DR_ICONS_DIR / "vgapatch.png"),
    ('vtest', 'VDI Test', _DR_ICONS_DIR / "vtest.png"),
    ('2048icon', '2048 Grid', _DR_ICONS_DIR / "2048icon.png"),
    ('dri_sys_00_hard_disk', 'GEM/3.1 Hard Disk', _DR_ICONS_DIR / "dri_sys_00_hard_disk.png"),
    ('dri_sys_01_floppy_disk_5_25', 'GEM/3.1 Floppy 5.25"', _DR_ICONS_DIR / "dri_sys_01_floppy_disk_5_25.png"),
    ('dri_sys_02_folder', 'GEM/3.1 Folder', _DR_ICONS_DIR / "dri_sys_02_folder.png"),
    ('dri_sys_03_floppy_3_5_35', 'GEM/3.1 Floppy 3.5"', _DR_ICONS_DIR / "dri_sys_03_floppy_3_5_35.png"),
    ('dri_app_00_generic', 'GEM/3.1 Generic', _DR_ICONS_DIR / "dri_app_00_generic.png"),
    ('dri_app_01_spreadsheet', 'GEM/3.1 Spreadsheet', _DR_ICONS_DIR / "dri_app_01_spreadsheet.png"),
    ('dri_app_02_word_processor', 'GEM/3.1 Word Processor', _DR_ICONS_DIR / "dri_app_02_word_processor.png"),
    ('dri_app_03_database', 'GEM/3.1 Database', _DR_ICONS_DIR / "dri_app_03_database.png"),
    ('dri_app_04_draw', 'GEM/3.1 Draw', _DR_ICONS_DIR / "dri_app_04_draw.png"),
    ('dri_app_05_paint', 'GEM/3.1 Paint', _DR_ICONS_DIR / "dri_app_05_paint.png"),
    ('dri_app_06_project', 'GEM/3.1 Project', _DR_ICONS_DIR / "dri_app_06_project.png"),
    ('dri_app_07_graph', 'GEM/3.1 Graph', _DR_ICONS_DIR / "dri_app_07_graph.png"),
    ('dri_app_08_outline', 'GEM/3.1 Outline', _DR_ICONS_DIR / "dri_app_08_outline.png"),
    ('dri_app_09_accounting', 'GEM/3.1 Accounting', _DR_ICONS_DIR / "dri_app_09_accounting.png"),
    ('dri_app_10_multi_function', 'GEM/3.1 Multi-Function', _DR_ICONS_DIR / "dri_app_10_multi_function.png"),
    ('dri_app_11_education', 'GEM/3.1 Education', _DR_ICONS_DIR / "dri_app_11_education.png"),
    ('dri_app_12_communications', 'GEM/3.1 Communications', _DR_ICONS_DIR / "dri_app_12_communications.png"),
    ('dri_app_13_programmer_s_tool', "GEM/3.1 Programmer's Tool", _DR_ICONS_DIR / "dri_app_13_programmer_s_tool.png"),
    ('dri_app_14_game', 'GEM/3.1 Game', _DR_ICONS_DIR / "dri_app_14_game.png"),
    ('dri_app_15_output', 'GEM/3.1 Output', _DR_ICONS_DIR / "dri_app_15_output.png"),
    ('dri_app_16_desktop_publisher', 'GEM/3.1 Desktop Publisher', _DR_ICONS_DIR / "dri_app_16_desktop_publisher.png"),
    ('dri_app_17_scan', 'GEM/3.1 Scan', _DR_ICONS_DIR / "dri_app_17_scan.png"),
    ('dri_app_18_mail', 'GEM/3.1 Mail', _DR_ICONS_DIR / "dri_app_18_mail.png"),
    ('dri_app_19_artline', 'GEM/3.1 Artline', _DR_ICONS_DIR / "dri_app_19_artline.png"),
    ('dri_src_alert1', 'DRI ALERT1', _DR_ICONS_DIR / "dri_src_alert1.png"),
    ('dri_src_alert2', 'DRI ALERT2', _DR_ICONS_DIR / "dri_src_alert2.png"),
    ('dri_src_alert3', 'DRI ALERT3', _DR_ICONS_DIR / "dri_src_alert3.png"),
    ('dri_src_iagemrdh', 'DRI IAGEMRDH', _DR_ICONS_DIR / "dri_src_iagemrdh.png"),
    ('dri_src_igflop3h', 'DRI IGFLOP3H', _DR_ICONS_DIR / "dri_src_igflop3h.png"),
    ('dri_src_igfold3h', 'DRI IGFOLD3H', _DR_ICONS_DIR / "dri_src_igfold3h.png"),
    ('dri_src_igtrshdh', 'DRI IGTRSHDH', _DR_ICONS_DIR / "dri_src_igtrshdh.png"),
    ('dri_src_logoicon', 'DRI LOGOICON', _DR_ICONS_DIR / "dri_src_logoicon.png"),
    ('dri_output_camera', 'Output CAMERA', _DR_ICONS_DIR / "dri_output_camera.png"),
    ('dri_output_gemlogo', 'Output GEMLOGO', _DR_ICONS_DIR / "dri_output_gemlogo.png"),
    ('dri_output_gemword', 'Output GEMWORD', _DR_ICONS_DIR / "dri_output_gemword.png"),
    ('dri_output_plotter', 'Output PLOTTER', _DR_ICONS_DIR / "dri_output_plotter.png"),
    ('dri_output_printer', 'Output PRINTER', _DR_ICONS_DIR / "dri_output_printer.png"),
    ('dri_output_screen', 'Output SCREEN', _DR_ICONS_DIR / "dri_output_screen.png"),
    ('dri_output_start', 'Output START', _DR_ICONS_DIR / "dri_output_start.png"),
    ('freegem_01_floppy_disk_5_25', 'FreeGEM Floppy 5.25"', _DR_ICONS_DIR / "freegem_01_floppy_disk_5_25.png"),
    ('freegem_06_cd_rom', 'FreeGEM CD-ROM', _DR_ICONS_DIR / "freegem_06_cd_rom.png"),
    ('freegem_07_printer', 'FreeGEM Printer', _DR_ICONS_DIR / "freegem_07_printer.png"),
    ('freegem_28_basic_2', 'FreeGEM BASIC 2', _DR_ICONS_DIR / "freegem_28_basic_2.png"),
    ('freegem_29_compress', 'FreeGEM Compress', _DR_ICONS_DIR / "freegem_29_compress.png"),
    ('freegem_30_internet', 'FreeGEM Internet', _DR_ICONS_DIR / "freegem_30_internet.png"),
    ('freegem_31_icon_editor', 'FreeGEM Icon Editor', _DR_ICONS_DIR / "freegem_31_icon_editor.png"),
    ('freegem_32_font_editor', 'FreeGEM Font editor', _DR_ICONS_DIR / "freegem_32_font_editor.png"),
    ('freegem_33_disc_utility', 'FreeGEM Disc utility', _DR_ICONS_DIR / "freegem_33_disc_utility.png"),
    ('freegem_34_multimedia', 'FreeGEM Multimedia', _DR_ICONS_DIR / "freegem_34_multimedia.png"),
    ('freegem_35_dr_dos', 'FreeGEM DR DOS', _DR_ICONS_DIR / "freegem_35_dr_dos.png"),
    ('freegem_36_system_font', 'FreeGEM System font', _DR_ICONS_DIR / "freegem_36_system_font.png"),
    ('freegem_37_arcade_game', 'FreeGEM Arcade Game', _DR_ICONS_DIR / "freegem_37_arcade_game.png"),
    ('freegem_38_strategy_game', 'FreeGEM Strategy Game', _DR_ICONS_DIR / "freegem_38_strategy_game.png"),
    ('freegem_39_rpg', 'FreeGEM RPG', _DR_ICONS_DIR / "freegem_39_rpg.png"),
    ('balj_01_floppy_disk_5_25', 'BaljDesk Floppy 5.25"', _DR_ICONS_DIR / "balj_01_floppy_disk_5_25.png"),
    ('balj_03_floppy_3_5_trash', 'BaljDesk Trash Can', _DR_ICONS_DIR / "balj_03_floppy_3_5_trash.png"),
    ('balj_10_word_processor', 'BaljDesk Word Processor', _DR_ICONS_DIR / "balj_10_word_processor.png"),
    ('balj_21_programmer_s_tool', "BaljDesk Programmer's tool", _DR_ICONS_DIR / "balj_21_programmer_s_tool.png"),
    ('balj_31_font_editor', 'BaljDesk Font editor', _DR_ICONS_DIR / "balj_31_font_editor.png"),
    ('balj_37_gem', 'BaljDesk GEM', _DR_ICONS_DIR / "balj_37_gem.png"),
    ('opengem_00_hard_disk', 'OpenGEM Hard Disk', _DR_ICONS_DIR / "opengem_00_hard_disk.png"),
    ('opengem_01_floppy_disk_5_25', 'OpenGEM Floppy 5.25"', _DR_ICONS_DIR / "opengem_01_floppy_disk_5_25.png"),
    ('opengem_02_folder', 'OpenGEM Folder', _DR_ICONS_DIR / "opengem_02_folder.png"),
    ('opengem_03_floppy_3_5_trash', 'OpenGEM Trash Can', _DR_ICONS_DIR / "opengem_03_floppy_3_5_trash.png"),
    ('opengem_05_removable_drive', 'OpenGEM Removable Drive', _DR_ICONS_DIR / "opengem_05_removable_drive.png"),
    ('opengem_06_cd_rom', 'OpenGEM CD-ROM', _DR_ICONS_DIR / "opengem_06_cd_rom.png"),
    ('opengem_17_accounting', 'OpenGEM Accounting', _DR_ICONS_DIR / "opengem_17_accounting.png"),
    ('desk303_01_floppy_disk_5_25', 'Desk303 Floppy 5.25"', _DR_ICONS_DIR / "desk303_01_floppy_disk_5_25.png"),
    ('desk303_03_floppy_3_5_35', 'Desk303 Floppy 3.5"', _DR_ICONS_DIR / "desk303_03_floppy_3_5_35.png"),
    ('desk303_29_compress', 'Desk303 Compress', _DR_ICONS_DIR / "desk303_29_compress.png"),
    ('desk303_30_dr_dos', 'Desk303 DR DOS', _DR_ICONS_DIR / "desk303_30_dr_dos.png"),
    ('seasip_ico_sysfont', 'SYSFONT.ICO', _DR_ICONS_DIR / "seasip_ico_sysfont.png"),
    ('seasip_ico_sysfdoc', 'SYSFDOC.ICO', _DR_ICONS_DIR / "seasip_ico_sysfdoc.png"),
    ('atari_emuicon0_ib04_printer', 'Atari printer', _DR_ICONS_DIR / "atari_emuicon0_ib04_printer.png"),
    ('atari_emuicon0_ib05_removable', 'Atari removable', _DR_ICONS_DIR / "atari_emuicon0_ib05_removable.png"),
    ('atari_emuicon0_ib07_generic_doc', 'Atari generic doc', _DR_ICONS_DIR / "atari_emuicon0_ib07_generic_doc.png"),
    ('atari_emuicon0_ib09_spreadsh_doc', 'Atari spreadsh doc', _DR_ICONS_DIR / "atari_emuicon0_ib09_spreadsh_doc.png"),
    ('atari_emuicon0_ib11_wordproc_doc', 'Atari wordproc doc', _DR_ICONS_DIR / "atari_emuicon0_ib11_wordproc_doc.png"),
    ('atari_emuicon0_ib13_database', 'Atari database', _DR_ICONS_DIR / "atari_emuicon0_ib13_database.png"),
    ('atari_emuicon0_ib15_drawing', 'Atari drawing', _DR_ICONS_DIR / "atari_emuicon0_ib15_drawing.png"),
    ('atari_emuicon0_ib17_painting', 'Atari painting', _DR_ICONS_DIR / "atari_emuicon0_ib17_painting.png"),
    ('atari_emuicon0_ib19_project_doc', 'Atari project doc', _DR_ICONS_DIR / "atari_emuicon0_ib19_project_doc.png"),
    ('atari_emuicon0_ib21_graph', 'Atari graph', _DR_ICONS_DIR / "atari_emuicon0_ib21_graph.png"),
    ('atari_emuicon0_ib23_outline_doc', 'Atari outline doc', _DR_ICONS_DIR / "atari_emuicon0_ib23_outline_doc.png"),
    ('atari_emuicon0_ib25_account_doc', 'Atari account doc', _DR_ICONS_DIR / "atari_emuicon0_ib25_account_doc.png"),
    ('atari_emuicon0_ib27_multi_fn_doc', 'Atari multi-fn doc', _DR_ICONS_DIR / "atari_emuicon0_ib27_multi_fn_doc.png"),
    ('atari_emuicon0_ib29_educ_doc', 'Atari educ doc', _DR_ICONS_DIR / "atari_emuicon0_ib29_educ_doc.png"),
    ('atari_emuicon0_ib31_telecomm_doc', 'Atari telecomm doc', _DR_ICONS_DIR / "atari_emuicon0_ib31_telecomm_doc.png"),
    ('atari_emuicon0_ib33_tool_file', 'Atari tool file', _DR_ICONS_DIR / "atari_emuicon0_ib33_tool_file.png"),
    ('atari_emuicon0_ib35_game_file', 'Atari game file', _DR_ICONS_DIR / "atari_emuicon0_ib35_game_file.png"),
    ('atari_emuicon0_ib37_output_doc', 'Atari output doc', _DR_ICONS_DIR / "atari_emuicon0_ib37_output_doc.png"),
    ('atari_emuicon0_ib39_scanner_app', 'Atari scanner app', _DR_ICONS_DIR / "atari_emuicon0_ib39_scanner_app.png"),
    ('atari_emuicon1_ib00_hard_disk', 'Atari hard disk', _DR_ICONS_DIR / "atari_emuicon1_ib00_hard_disk.png"),
    ('atari_emuicon1_ib01_floppy_disk', 'Atari floppy disk', _DR_ICONS_DIR / "atari_emuicon1_ib01_floppy_disk.png"),
    ('atari_emuicon1_ib02_folder', 'Atari folder', _DR_ICONS_DIR / "atari_emuicon1_ib02_folder.png"),
    ('atari_emuicon1_ib03_trash', 'Atari trash', _DR_ICONS_DIR / "atari_emuicon1_ib03_trash.png"),
    ('atari_emuicon1_ib04_printer', 'Atari printer', _DR_ICONS_DIR / "atari_emuicon1_ib04_printer.png"),
    ('atari_emuicon1_ib05_removable', 'Atari removable', _DR_ICONS_DIR / "atari_emuicon1_ib05_removable.png"),
    ('atari_emuicon1_ib06_generic_app', 'Atari generic app', _DR_ICONS_DIR / "atari_emuicon1_ib06_generic_app.png"),
    ('atari_emuicon1_ib07_generic_doc', 'Atari generic doc', _DR_ICONS_DIR / "atari_emuicon1_ib07_generic_doc.png"),
    ('atari_emuicon1_ib08_cd_rom', 'Atari cd rom', _DR_ICONS_DIR / "atari_emuicon1_ib08_cd_rom.png"),
    ('atari_emuicon1_ib09_ram_rom_drv', 'Atari ram rom drv', _DR_ICONS_DIR / "atari_emuicon1_ib09_ram_rom_drv.png"),
    ('atari_emuicon1_ib10_network', 'Atari network', _DR_ICONS_DIR / "atari_emuicon1_ib10_network.png"),
    ('atari_emuicon1_ib11_usb_drive', 'Atari usb drive', _DR_ICONS_DIR / "atari_emuicon1_ib11_usb_drive.png"),
    ('atari_emuicon1_ib12_sd_card', 'Atari sd card', _DR_ICONS_DIR / "atari_emuicon1_ib12_sd_card.png"),
    ('atari_emuicon1_ib13_system', 'Atari system', _DR_ICONS_DIR / "atari_emuicon1_ib13_system.png"),
    ('atari_emuicon2_ib00_megafile', 'Atari megafile', _DR_ICONS_DIR / "atari_emuicon2_ib00_megafile.png"),
    ('atari_emuicon2_ib01_fdd', 'Atari fdd', _DR_ICONS_DIR / "atari_emuicon2_ib01_fdd.png"),
    ('atari_emuicon2_ib02_folder', 'Atari folder', _DR_ICONS_DIR / "atari_emuicon2_ib02_folder.png"),
    ('atari_emuicon2_ib03_trash', 'Atari trash', _DR_ICONS_DIR / "atari_emuicon2_ib03_trash.png"),
    ('atari_emuicon2_ib04_printer', 'Atari printer', _DR_ICONS_DIR / "atari_emuicon2_ib04_printer.png"),
    ('atari_emuicon2_ib05_cdrom', 'Atari cdrom', _DR_ICONS_DIR / "atari_emuicon2_ib05_cdrom.png"),
    ('atari_emuicon2_ib06_generic_app', 'Atari generic app', _DR_ICONS_DIR / "atari_emuicon2_ib06_generic_app.png"),
    ('atari_emuicon2_ib07_generic_doc', 'Atari generic doc', _DR_ICONS_DIR / "atari_emuicon2_ib07_generic_doc.png"),
    ('atari_emuicon2_ib08_drawer', 'Atari drawer', _DR_ICONS_DIR / "atari_emuicon2_ib08_drawer.png"),
    ('atari_emuicon2_ib09_ramdrive', 'Atari ramdrive', _DR_ICONS_DIR / "atari_emuicon2_ib09_ramdrive.png"),
    ('atari_emuicon2_ib10_sdcard', 'Atari sdcard', _DR_ICONS_DIR / "atari_emuicon2_ib10_sdcard.png"),
    ('atari_emuicon2_ib11_nas', 'Atari nas', _DR_ICONS_DIR / "atari_emuicon2_ib11_nas.png"),
    ('atari_emuicon2_ib12_files', 'Atari files', _DR_ICONS_DIR / "atari_emuicon2_ib12_files.png"),
    ('atari_emuicon2_ib13_pendrive', 'Atari pendrive', _DR_ICONS_DIR / "atari_emuicon2_ib13_pendrive.png"),
    ('atari_icon_ib00_hard_disk', 'Atari hard disk', _DR_ICONS_DIR / "atari_icon_ib00_hard_disk.png"),
    ('atari_icon_ib01_floppy_disk', 'Atari floppy disk', _DR_ICONS_DIR / "atari_icon_ib01_floppy_disk.png"),
    ('atari_icon_ib02_folder', 'Atari folder', _DR_ICONS_DIR / "atari_icon_ib02_folder.png"),
    ('atari_icon_ib05_removable', 'Atari removable', _DR_ICONS_DIR / "atari_icon_ib05_removable.png"),
    ('atari_icon_ib06_generic_app', 'Atari generic app', _DR_ICONS_DIR / "atari_icon_ib06_generic_app.png"),
    ('atari_icon_ib07_generic_doc', 'Atari generic doc', _DR_ICONS_DIR / "atari_icon_ib07_generic_doc.png"),
    ('atari_icon_ib08_cd_rom', 'Atari cd rom', _DR_ICONS_DIR / "atari_icon_ib08_cd_rom.png"),
    ('atari_icon_ib09_chip_drive', 'Atari chip drive', _DR_ICONS_DIR / "atari_icon_ib09_chip_drive.png"),
    ('atari_icon_ib10_network', 'Atari network', _DR_ICONS_DIR / "atari_icon_ib10_network.png"),
    ('atari_icon_ib12_sd_card', 'Atari sd card', _DR_ICONS_DIR / "atari_icon_ib12_sd_card.png"),
    ('zoe', 'Zoe Portrait', _ICONS_DIR / "zoe-app-icon.png"),
    ('lume', 'Lume Ruby', _ICONS_DIR / "lume-app-icon.png"),
    ('rome_os', 'GEM Rome OS', _ICONS_DIR / "rome-os-app-icon.png"),
)
DR_ICON_GROUP_BY_SLUG: dict[str, str] = {
    'gem2ico': 'Seasip',
    'gem2red': 'Seasip',
    'gem3ico': 'Seasip',
    'gem3red': 'Seasip',
    'pc': 'Seasip',
    'tarfile': 'Seasip',
    'viewmax2': 'Seasip',
    'zipfile': 'Seasip',
    'rcs': 'Seasip',
    'palette': 'Seasip',
    'monitor': 'Seasip',
    'sysfont': 'Seasip',
    'edicon': 'Seasip',
    'gem3warn': 'Seasip',
    'growbox': 'Seasip',
    'screendr': 'Seasip',
    'screendr256': 'Seasip',
    'uitest': 'Seasip',
    'vgapatch': 'Seasip',
    'vtest': 'Seasip',
    '2048icon': 'Seasip',
    'dri_sys_00_hard_disk': 'GEM/3.1',
    'dri_sys_01_floppy_disk_5_25': 'GEM/3.1',
    'dri_sys_02_folder': 'GEM/3.1',
    'dri_sys_03_floppy_3_5_35': 'GEM/3.1',
    'dri_app_00_generic': 'GEM/3.1',
    'dri_app_01_spreadsheet': 'GEM/3.1',
    'dri_app_02_word_processor': 'GEM/3.1',
    'dri_app_03_database': 'GEM/3.1',
    'dri_app_04_draw': 'GEM/3.1',
    'dri_app_05_paint': 'GEM/3.1',
    'dri_app_06_project': 'GEM/3.1',
    'dri_app_07_graph': 'GEM/3.1',
    'dri_app_08_outline': 'GEM/3.1',
    'dri_app_09_accounting': 'GEM/3.1',
    'dri_app_10_multi_function': 'GEM/3.1',
    'dri_app_11_education': 'GEM/3.1',
    'dri_app_12_communications': 'GEM/3.1',
    'dri_app_13_programmer_s_tool': 'GEM/3.1',
    'dri_app_14_game': 'GEM/3.1',
    'dri_app_15_output': 'GEM/3.1',
    'dri_app_16_desktop_publisher': 'GEM/3.1',
    'dri_app_17_scan': 'GEM/3.1',
    'dri_app_18_mail': 'GEM/3.1',
    'dri_app_19_artline': 'GEM/3.1',
    'dri_src_alert1': 'DRI Source',
    'dri_src_alert2': 'DRI Source',
    'dri_src_alert3': 'DRI Source',
    'dri_src_iagemrdh': 'DRI Source',
    'dri_src_igflop3h': 'DRI Source',
    'dri_src_igfold3h': 'DRI Source',
    'dri_src_igtrshdh': 'DRI Source',
    'dri_src_logoicon': 'DRI Source',
    'dri_output_camera': 'DRI Source',
    'dri_output_gemlogo': 'DRI Source',
    'dri_output_gemword': 'DRI Source',
    'dri_output_plotter': 'DRI Source',
    'dri_output_printer': 'DRI Source',
    'dri_output_screen': 'DRI Source',
    'dri_output_start': 'DRI Source',
    'freegem_01_floppy_disk_5_25': 'FreeGEM',
    'freegem_06_cd_rom': 'FreeGEM',
    'freegem_07_printer': 'FreeGEM',
    'freegem_28_basic_2': 'FreeGEM',
    'freegem_29_compress': 'FreeGEM',
    'freegem_30_internet': 'FreeGEM',
    'freegem_31_icon_editor': 'FreeGEM',
    'freegem_32_font_editor': 'FreeGEM',
    'freegem_33_disc_utility': 'FreeGEM',
    'freegem_34_multimedia': 'FreeGEM',
    'freegem_35_dr_dos': 'FreeGEM',
    'freegem_36_system_font': 'FreeGEM',
    'freegem_37_arcade_game': 'FreeGEM',
    'freegem_38_strategy_game': 'FreeGEM',
    'freegem_39_rpg': 'FreeGEM',
    'balj_01_floppy_disk_5_25': 'FreeGEM',
    'balj_03_floppy_3_5_trash': 'FreeGEM',
    'balj_10_word_processor': 'FreeGEM',
    'balj_21_programmer_s_tool': 'FreeGEM',
    'balj_31_font_editor': 'FreeGEM',
    'balj_37_gem': 'FreeGEM',
    'opengem_00_hard_disk': 'OpenGEM',
    'opengem_01_floppy_disk_5_25': 'OpenGEM',
    'opengem_02_folder': 'OpenGEM',
    'opengem_03_floppy_3_5_trash': 'OpenGEM',
    'opengem_05_removable_drive': 'OpenGEM',
    'opengem_06_cd_rom': 'OpenGEM',
    'opengem_17_accounting': 'OpenGEM',
    'desk303_01_floppy_disk_5_25': 'FreeGEM',
    'desk303_03_floppy_3_5_35': 'FreeGEM',
    'desk303_29_compress': 'FreeGEM',
    'desk303_30_dr_dos': 'FreeGEM',
    'seasip_ico_sysfont': 'FreeGEM',
    'seasip_ico_sysfdoc': 'FreeGEM',
    'atari_emuicon0_ib04_printer': 'Atari / EmuTOS',
    'atari_emuicon0_ib05_removable': 'Atari / EmuTOS',
    'atari_emuicon0_ib07_generic_doc': 'Atari / EmuTOS',
    'atari_emuicon0_ib09_spreadsh_doc': 'Atari / EmuTOS',
    'atari_emuicon0_ib11_wordproc_doc': 'Atari / EmuTOS',
    'atari_emuicon0_ib13_database': 'Atari / EmuTOS',
    'atari_emuicon0_ib15_drawing': 'Atari / EmuTOS',
    'atari_emuicon0_ib17_painting': 'Atari / EmuTOS',
    'atari_emuicon0_ib19_project_doc': 'Atari / EmuTOS',
    'atari_emuicon0_ib21_graph': 'Atari / EmuTOS',
    'atari_emuicon0_ib23_outline_doc': 'Atari / EmuTOS',
    'atari_emuicon0_ib25_account_doc': 'Atari / EmuTOS',
    'atari_emuicon0_ib27_multi_fn_doc': 'Atari / EmuTOS',
    'atari_emuicon0_ib29_educ_doc': 'Atari / EmuTOS',
    'atari_emuicon0_ib31_telecomm_doc': 'Atari / EmuTOS',
    'atari_emuicon0_ib33_tool_file': 'Atari / EmuTOS',
    'atari_emuicon0_ib35_game_file': 'Atari / EmuTOS',
    'atari_emuicon0_ib37_output_doc': 'Atari / EmuTOS',
    'atari_emuicon0_ib39_scanner_app': 'Atari / EmuTOS',
    'atari_emuicon1_ib00_hard_disk': 'Atari / EmuTOS',
    'atari_emuicon1_ib01_floppy_disk': 'Atari / EmuTOS',
    'atari_emuicon1_ib02_folder': 'Atari / EmuTOS',
    'atari_emuicon1_ib03_trash': 'Atari / EmuTOS',
    'atari_emuicon1_ib04_printer': 'Atari / EmuTOS',
    'atari_emuicon1_ib05_removable': 'Atari / EmuTOS',
    'atari_emuicon1_ib06_generic_app': 'Atari / EmuTOS',
    'atari_emuicon1_ib07_generic_doc': 'Atari / EmuTOS',
    'atari_emuicon1_ib08_cd_rom': 'Atari / EmuTOS',
    'atari_emuicon1_ib09_ram_rom_drv': 'Atari / EmuTOS',
    'atari_emuicon1_ib10_network': 'Atari / EmuTOS',
    'atari_emuicon1_ib11_usb_drive': 'Atari / EmuTOS',
    'atari_emuicon1_ib12_sd_card': 'Atari / EmuTOS',
    'atari_emuicon1_ib13_system': 'Atari / EmuTOS',
    'atari_emuicon2_ib00_megafile': 'Atari / EmuTOS',
    'atari_emuicon2_ib01_fdd': 'Atari / EmuTOS',
    'atari_emuicon2_ib02_folder': 'Atari / EmuTOS',
    'atari_emuicon2_ib03_trash': 'Atari / EmuTOS',
    'atari_emuicon2_ib04_printer': 'Atari / EmuTOS',
    'atari_emuicon2_ib05_cdrom': 'Atari / EmuTOS',
    'atari_emuicon2_ib06_generic_app': 'Atari / EmuTOS',
    'atari_emuicon2_ib07_generic_doc': 'Atari / EmuTOS',
    'atari_emuicon2_ib08_drawer': 'Atari / EmuTOS',
    'atari_emuicon2_ib09_ramdrive': 'Atari / EmuTOS',
    'atari_emuicon2_ib10_sdcard': 'Atari / EmuTOS',
    'atari_emuicon2_ib11_nas': 'Atari / EmuTOS',
    'atari_emuicon2_ib12_files': 'Atari / EmuTOS',
    'atari_emuicon2_ib13_pendrive': 'Atari / EmuTOS',
    'atari_icon_ib00_hard_disk': 'Atari / EmuTOS',
    'atari_icon_ib01_floppy_disk': 'Atari / EmuTOS',
    'atari_icon_ib02_folder': 'Atari / EmuTOS',
    'atari_icon_ib05_removable': 'Atari / EmuTOS',
    'atari_icon_ib06_generic_app': 'Atari / EmuTOS',
    'atari_icon_ib07_generic_doc': 'Atari / EmuTOS',
    'atari_icon_ib08_cd_rom': 'Atari / EmuTOS',
    'atari_icon_ib09_chip_drive': 'Atari / EmuTOS',
    'atari_icon_ib10_network': 'Atari / EmuTOS',
    'atari_icon_ib12_sd_card': 'Atari / EmuTOS',
    'zoe': 'Nuclide',
    'lume': 'Nuclide',
    'rome_os': 'Nuclide',
}
DR_ICON_GROUPS: tuple[str, ...] = (
    "All",
    "GEM/3.1",
    "DRI Source",
    "FreeGEM",
    "OpenGEM",
    "Seasip",
    "Atari / EmuTOS",
    "Nuclide",
)
DR_ICON_BY_SLUG: dict[str, Path] = {slug: p for slug, _lbl, p in DR_ICON_CATALOG}

# Bounded LRU cache for rendered Cairo surfaces & wallpaper pixbufs
_ICON_CACHE: "OrderedDict[tuple[Any, ...], cairo.ImageSurface]" = OrderedDict()
_ICON_CACHE_MAX = 512
_BG_IMG_CACHE: "OrderedDict[tuple[str, int, int, int], Any]" = OrderedDict()
_BG_IMG_CACHE_MAX = 8


def clear_icon_cache() -> None:
    """Clear the rendered icon surface cache."""
    _ICON_CACHE.clear()


def normalize_icon_pack_id(pack_id: str | None) -> str:
    """Validate and return a known built-in icon pack ID."""
    pid = str(pack_id or "").strip()
    return pid if pid in GEM_ICON_PACK_BY_ID else DEFAULT_ICON_PACK


def normalize_canvas_backdrop_id(backdrop_id: str | None) -> str:
    """Validate and return a known canvas backdrop ID."""
    bid = str(backdrop_id or "").strip()
    return bid if bid in GEM_CANVAS_BACKDROP_BY_ID else DEFAULT_CANVAS_BACKDROP


def normalize_app_look_override(value: str | None) -> str | None:
    """Validate one per-app look override (pack ID, ``dr:<slug>``, or ``file:/abs/path``)."""
    raw = str(value or "").strip()
    if not raw:
        return None
    if raw in GEM_ICON_PACK_BY_ID:
        return raw
    if raw.startswith(DR_ICON_PREFIX):
        slug = raw[len(DR_ICON_PREFIX) :].strip()
        if slug in DR_ICON_BY_SLUG:
            return f"{DR_ICON_PREFIX}{slug}"
    if raw.startswith(CUSTOM_FILE_PREFIX):
        path_part = raw[len(CUSTOM_FILE_PREFIX) :].strip()
        if path_part:
            return f"{CUSTOM_FILE_PREFIX}{path_part}"
    return None


def resolve_app_look(
    app_id: str,
    *,
    global_pack: str | None = None,
    app_looks: Mapping[str, str] | None = None,
) -> tuple[str, str | None]:
    """Return ``(effective_pack_id, custom_image_path_or_none)`` for an app."""
    base_pack = normalize_icon_pack_id(global_pack)
    if isinstance(app_looks, Mapping):
        ov = normalize_app_look_override(app_looks.get(app_id))
        if ov is not None:
            if ov.startswith(DR_ICON_PREFIX):
                slug = ov[len(DR_ICON_PREFIX) :]
                p = DR_ICON_BY_SLUG.get(slug)
                if p is not None and p.is_file():
                    return base_pack, str(p)
            if ov.startswith(CUSTOM_FILE_PREFIX):
                return base_pack, ov[len(CUSTOM_FILE_PREFIX) :]
            return ov, None
    return base_pack, None


# ---------------------------------------------------------------------------
# Geometry Helpers (Chamfered Plates, Notched Frames, Rounded Rectangles)
# ---------------------------------------------------------------------------

def _rounded_rect(cr: cairo.Context, x: float, y: float, w: float, h: float, r: float) -> None:
    r = max(0.0, min(r, w * 0.5, h * 0.5))
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    cr.close_path()


def _chamfered_rect(cr: cairo.Context, x: float, y: float, w: float, h: float, c: float) -> None:
    """Octagonal 45-degree chamfered rectangle inspired by classic technical border plates."""
    c = max(0.0, min(c, w * 0.30, h * 0.30))
    cr.new_sub_path()
    cr.move_to(x + c, y)
    cr.line_to(x + w - c, y)
    cr.line_to(x + w, y + c)
    cr.line_to(x + w, y + h - c)
    cr.line_to(x + w - c, y + h)
    cr.line_to(x + c, y + h)
    cr.line_to(x, y + h - c)
    cr.line_to(x, y + c)
    cr.close_path()


def _accent_rgb(accent: str) -> tuple[float, float, float]:
    if accent == "pink":
        return (0.93, 0.28, 0.60)
    if accent == "slate":
        return (0.58, 0.65, 0.76)
    return (0.23, 0.51, 0.96)


def _pack_colors(
    pack_id: str,
    accent: str,
) -> dict[str, tuple[float, float, float]]:
    """Return semantic RGB colors for the selected look and accent."""
    acc = _accent_rgb(accent)
    if pack_id == "presentation_plate":
        # Crisp warm-ivory archival plate + deep carbon ink + sharp Blue/Pink registration mark
        return {
            "plate": (0.945, 0.937, 0.910),
            "plate_sub": (0.875, 0.865, 0.835),
            "ink": (0.075, 0.082, 0.105),
            "cutout": (0.945, 0.937, 0.910),
            "mid": (0.42, 0.44, 0.48),
            "accent": acc,
            "rim": (0.12, 0.13, 0.16),
        }
    if pack_id == "presentation_blueprint":
        bg = (0.055, 0.095, 0.215) if accent == "blue" else (
            (0.185, 0.055, 0.130) if accent == "pink" else (0.095, 0.115, 0.165)
        )
        line = (0.56, 0.79, 1.00) if accent == "blue" else (
            (0.99, 0.62, 0.82) if accent == "pink" else (0.82, 0.87, 0.95)
        )
        return {
            "plate": bg,
            "plate_sub": (bg[0] * 1.35, bg[1] * 1.35, bg[2] * 1.35),
            "ink": line,
            "cutout": bg,
            "mid": (line[0] * 0.65, line[1] * 0.65, line[2] * 0.65),
            "accent": (0.97, 0.98, 1.00),
            "rim": acc,
        }
    if pack_id == "bare_ink":
        return {
            "plate": (0.08, 0.09, 0.11),
            "plate_sub": (0.12, 0.13, 0.16),
            "ink": (0.92, 0.94, 0.97),
            "cutout": (0.10, 0.11, 0.14),
            "mid": (0.55, 0.60, 0.68),
            "accent": acc,
            "rim": acc,
        }
    if pack_id == "gem_optical":
        if accent == "blue":
            return {
                "plate": (0.09, 0.16, 0.34),
                "plate_sub": (0.12, 0.21, 0.42),
                "ink": (0.60, 0.80, 1.00),
                "cutout": (0.09, 0.16, 0.34),
                "mid": (0.38, 0.58, 0.85),
                "accent": (0.23, 0.51, 0.96),
                "rim": (0.23, 0.51, 0.96),
            }
        if accent == "pink":
            return {
                "plate": (0.30, 0.08, 0.20),
                "plate_sub": (0.38, 0.11, 0.26),
                "ink": (0.98, 0.67, 0.84),
                "cutout": (0.30, 0.08, 0.20),
                "mid": (0.85, 0.45, 0.68),
                "accent": (0.93, 0.28, 0.60),
                "rim": (0.93, 0.28, 0.60),
            }
        return {
            "plate": (0.14, 0.16, 0.21),
            "plate_sub": (0.18, 0.20, 0.26),
            "ink": (0.90, 0.93, 0.97),
            "cutout": (0.14, 0.16, 0.21),
            "mid": (0.56, 0.61, 0.70),
            "accent": (0.52, 0.58, 0.68),
            "rim": (0.52, 0.58, 0.68),
        }
    # Default: presentation_obsidian (dark chamfered heritage plate + luminous silver/accent ink)
    return {
        "plate": (0.095, 0.106, 0.138),
        "plate_sub": (0.145, 0.160, 0.205),
        "ink": (0.925, 0.938, 0.962),
        "cutout": (0.095, 0.106, 0.138),
        "mid": (0.52, 0.57, 0.66),
        "accent": acc,
        "rim": acc,
    }


# ---------------------------------------------------------------------------
# Frame / Plate Renderers (Inspired by 1987 Technical Borders & GEM Optical)
# ---------------------------------------------------------------------------

def _draw_plate_frame(
    cr: cairo.Context,
    pack_id: str,
    accent: str,
    px: float,
    colors: Mapping[str, tuple[float, float, float]],
) -> None:
    """Draw the icon background plate & architectural border for the chosen pack."""
    spec = GEM_ICON_PACK_BY_ID.get(pack_id, GEM_ICON_PACK_BY_ID[DEFAULT_ICON_PACK])
    frame = spec.frame_style
    if frame == "none":
        return

    pad = max(1.0, px * 0.04)
    box = px - 2.0 * pad
    plate = colors["plate"]
    rim = colors["rim"]
    acc = colors["accent"]

    if frame == "squircle":
        rad = box * 0.22
        _rounded_rect(cr, pad, pad, box, box, rad)
        cr.set_source_rgba(plate[0], plate[1], plate[2], 0.98)
        cr.fill_preserve()
        cr.set_line_width(max(1.0, px * 0.028))
        cr.set_source_rgba(rim[0], rim[1], rim[2], 0.72)
        cr.stroke()
        cr.save()
        _rounded_rect(cr, pad + 1.0, pad + 1.0, box - 2.0, box - 2.0, max(1.0, rad - 1.0))
        cr.clip()
        cr.set_source_rgba(1.0, 1.0, 1.0, 0.06)
        cr.rectangle(pad, pad, box, box * 0.44)
        cr.fill()
        cr.restore()
        return

    cham = max(2.2, box * 0.125)

    if frame == "litho_plate":
        # Warm architectural ivory plate + crisp double-rule chamfered border + corner registration mark
        _chamfered_rect(cr, pad, pad, box, box, cham)
        cr.set_source_rgba(plate[0], plate[1], plate[2], 0.99)
        cr.fill_preserve()
        cr.set_line_width(max(1.1, px * 0.032))
        cr.set_source_rgba(rim[0], rim[1], rim[2], 0.94)
        cr.stroke()

        # Inner fine architectural hairline rule
        if px >= 30:
            ins = max(2.4, px * 0.068)
            _chamfered_rect(cr, pad + ins, pad + ins, box - 2 * ins, box - 2 * ins, max(1.5, cham * 0.62))
            cr.set_line_width(max(0.7, px * 0.015))
            cr.set_source_rgba(rim[0], rim[1], rim[2], 0.36)
            cr.stroke()

            # Top-right accent optical registration triangle
            cr.set_source_rgba(acc[0], acc[1], acc[2], 0.96)
            rx = pad + box - ins * 0.65
            ry = pad + ins * 0.65
            rt = max(2.8, px * 0.085)
            cr.move_to(rx - rt, ry)
            cr.line_to(rx, ry)
            cr.line_to(rx, ry + rt)
            cr.close_path()
            cr.fill()
        return

    if frame == "blueprint":
        # Deep drafting plate with fine coordinate grid & four corner square pips (BORDR11 spirit)
        _rounded_rect(cr, pad, pad, box, box, max(2.0, box * 0.10))
        cr.set_source_rgba(plate[0], plate[1], plate[2], 0.98)
        cr.fill_preserve()
        cr.set_line_width(max(1.0, px * 0.026))
        cr.set_source_rgba(rim[0], rim[1], rim[2], 0.85)
        cr.stroke()

        if px >= 28:
            cr.save()
            _rounded_rect(cr, pad + 1.0, pad + 1.0, box - 2.0, box - 2.0, max(1.0, box * 0.08))
            cr.clip()
            # Subtle technical drafting cross-grid
            step = box / 4.0
            cr.set_line_width(max(0.5, px * 0.011))
            cr.set_source_rgba(colors["ink"][0], colors["ink"][1], colors["ink"][2], 0.13)
            for k in (1, 2, 3):
                cr.move_to(pad + k * step, pad)
                cr.line_to(pad + k * step, pad + box)
                cr.move_to(pad, pad + k * step)
                cr.line_to(pad + box, pad + k * step)
            cr.stroke()
            cr.restore()

            # Four tiny corner registration squares
            pip = max(2.0, px * 0.052)
            ins = max(2.5, px * 0.070)
            cr.set_source_rgba(rim[0], rim[1], rim[2], 0.82)
            for px0, py0 in (
                (pad + ins, pad + ins),
                (pad + box - ins - pip, pad + ins),
                (pad + ins, pad + box - ins - pip),
                (pad + box - ins - pip, pad + box - ins - pip),
            ):
                cr.rectangle(px0, py0, pip, pip)
            cr.fill()
        return

    # Default: chamfer_dark (Obsidian '87)
    _chamfered_rect(cr, pad, pad, box, box, cham)
    cr.set_source_rgba(plate[0], plate[1], plate[2], 0.99)
    cr.fill_preserve()
    cr.set_line_width(max(1.1, px * 0.030))
    cr.set_source_rgba(rim[0], rim[1], rim[2], 0.78)
    cr.stroke()

    # Subtle top-half specular matte lift + recessed architectural inner rule
    if px >= 28:
        ins = max(2.4, px * 0.068)
        _chamfered_rect(cr, pad + ins, pad + ins, box - 2 * ins, box - 2 * ins, max(1.4, cham * 0.62))
        cr.set_line_width(max(0.65, px * 0.014))
        cr.set_source_rgba(colors["ink"][0], colors["ink"][1], colors["ink"][2], 0.16)
        cr.stroke()

        # Subtle bottom-center registration bar in accent
        bar_w = box * 0.24
        bar_h = max(1.4, px * 0.032)
        cr.set_source_rgba(acc[0], acc[1], acc[2], 0.88)
        cr.rectangle((px - bar_w) * 0.5, pad + box - bar_h * 0.5, bar_w, bar_h)
        cr.fill()


# ---------------------------------------------------------------------------
# GEM App Store 100-App Expansion + Open Reality Bespoke Procedural Icons
# ---------------------------------------------------------------------------

EXPANSION_STORE_ICON_MOTIFS: dict[str, str] = {
    # 1. Productivity (15)
    "kanban_rail": "kanban",
    "clipvault": "clipboard",
    "omnicalc_rpn": "calculator",
    "pomodoro_pulse": "timer",
    "markdown_press": "document_pen",
    "tablecraft": "grid_table",
    "slidebench": "slides",
    "mindlattice": "hex_graph",
    "inkannotate": "document_pen",
    "timeledger": "timer",
    "diffdoc": "split_diff",
    "notegraph": "hex_graph",
    "formforge": "checklist",
    "quickocr": "scanner_frame",
    "briefcast": "waveform",
    # 2. Development (15)
    "hexlens": "hex_grid",
    "sqlite_studio_gem": "database",
    "gitgraph_native": "git_branch",
    "regex_workbench": "regex_slash",
    "api_bench": "api_plug",
    "z80_68k_disasm": "cpu_chip",
    "container_deck": "container_box",
    "waveview_vcd": "waveform",
    "sympy_scratchpad": "sigma_math",
    "schemalint": "checklist",
    "perfflame": "flame_chart",
    "cronpilot": "timer",
    "glyphforge": "type_glyph",
    "colorprism": "prism_tri",
    "buildmatrix": "matrix_grid",
    # 3. AI & Web (15)
    "promptdiff_lab": "split_diff",
    "gguf_inspector": "hex_grid",
    "rag_atlas": "hex_graph",
    "tokenizer_xray": "scanner_frame",
    "dataset_curator": "grid_table",
    "lora_forge": "flame_chart",
    "rss_folio": "signal_waves",
    "webarchive_vault": "vault_box",
    "audio_forensics_lab": "waveform",
    "visiongrid_eval": "matrix_grid",
    "mcp_inspector": "api_plug",
    "agent_trace_replay": "git_branch",
    "synthbench_studio": "checklist",
    "ollama_fleet": "container_box",
    "tableharvest_sandbox": "grid_table",
    # 4. Social & Shop (12)
    "signal_deck": "chat_bubble",
    "fediverse_deck": "signal_waves",
    "podcast_studio": "waveform",
    "streamchat_overlay": "chat_bubble",
    "newsletter_press": "document_pen",
    "pricewatch_local": "flame_chart",
    "bom_parts_cart": "checklist",
    "event_radar": "timer",
    "changelog_hub": "slides",
    "creator_analytics": "flame_chart",
    "forum_bridge": "chat_bubble",
    "bookmark_bazaar": "vault_box",
    # 5. Science & Bio (15)
    "molviewer_3d": "molecule",
    "seqalign_bench": "helix_dna",
    "chemsketch_rd": "molecule",
    "mri_slice_atlas": "scanner_frame",
    "signalscope_fft": "waveform",
    "orbitsim_nbody": "orbit_ring",
    "circuitspice_lab": "cpu_chip",
    "statsgate": "sigma_math",
    "geogis_tilelab": "globe_grid",
    "nuclide_chart": "orbit_ring",
    "opticsray_bench": "prism_tri",
    "matsim_fea": "matrix_grid",
    "latex_figure_lab": "slides",
    "unitdim_verifier": "sigma_math",
    "labnotebook_sealed": "vault_box",
    # 6. Books & Texts (13)
    "epub_djvu_reader": "book_open",
    "bibtex_vault": "book_open",
    "folio_study_desk": "book_open",
    "concordance_engine": "regex_slash",
    "classical_lexicon": "type_glyph",
    "rfc_reader": "document_pen",
    "manpage_atlas": "book_open",
    "sheetmusic_folio": "waveform",
    "screenplay_studio": "slides",
    "audiobook_deck": "waveform",
    "typespecimen_vault": "type_glyph",
    "patent_reader": "document_pen",
    "open_library_shelf": "book_open",
    # 7. System & Privacy (15)
    "wireguard_mesh": "shield_lock",
    "firewall_matrix": "shield_lock",
    "passvault_kee": "key_lock",
    "certaudit_tls": "shield_lock",
    "usb_guard": "cpu_chip",
    "pipewire_patchbay": "api_plug",
    "gpu_thermal_dyno": "flame_chart",
    "disk_sentinel": "database",
    "backup_snapvault": "vault_box",
    "sandbox_launcher": "container_box",
    "packetscope_pcap": "signal_waves",
    "metadata_scrubber": "scanner_frame",
    "ssh_key_studio": "key_lock",
    "hash_verifier": "key_lock",
    "display_calibrator": "prism_tri",
    # Flagship #101: Open Reality (Blue Bloods & Red Bloods)
    "open_reality": "open_reality_crown",
}


def _draw_expansion_store_motif(
    cr: cairo.Context,
    motif: str,
    p: float,
    w: float,
    s: float,
    cx: float,
    cy: float,
    ink: tuple[float, float, float],
    acc: tuple[float, float, float],
    mid: tuple[float, float, float],
    *,
    optical: bool = False,
) -> None:
    """Render clean-room procedural Cairo glyphs for the 101 GEM App Store expansion apps."""
    lw = max(1.3, s * (0.042 if optical else 0.046))
    cr.set_line_width(lw)
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    cr.set_line_join(cairo.LINE_JOIN_ROUND)

    if motif == "repo_helix_braid":
        # Braided 9-strand Kuramoto/Kloster data helix in GEM Blue, Silver-White, and Pink
        blue_col = (0.23, 0.51, 0.96)
        pink_col = (0.93, 0.28, 0.60)
        steps = 12
        y0 = p + w * 0.08
        y1 = p + w * 0.92
        amp = w * 0.29

        # Subtle central spindle axis
        cr.set_line_width(max(0.8, lw * 0.45))
        cr.set_source_rgba(mid[0], mid[1], mid[2], 0.55)
        cr.move_to(cx, y0)
        cr.line_to(cx, y1)
        cr.stroke()

        # Cross-braid Kloster rungs
        cr.set_line_width(max(1.0, lw * 0.65))
        for k in range(1, steps, 2):
            t = k / float(steps)
            yy = y0 + (y1 - y0) * t
            dx = math.sin(t * math.pi * 2.5) * amp
            cr.set_source_rgba(ink[0], ink[1], ink[2], 0.72)
            cr.move_to(cx - dx, yy)
            cr.line_to(cx + dx, yy)
            cr.stroke()

        # Strand A (GEM Blue) and Strand B (GEM Pink)
        cr.set_line_width(lw)
        for sign, col in ((1.0, blue_col), (-1.0, pink_col)):
            cr.set_source_rgb(*col)
            for k in range(steps + 1):
                t = k / float(steps)
                yy = y0 + (y1 - y0) * t
                xx = cx + sign * math.sin(t * math.pi * 2.5) * amp
                if k == 0:
                    cr.move_to(xx, yy)
                else:
                    cr.line_to(xx, yy)
            cr.stroke()

        # Phase-lock anchor nodes
        for t, col in ((0.20, blue_col), (0.50, ink), (0.80, pink_col)):
            yy = y0 + (y1 - y0) * t
            dx = math.sin(t * math.pi * 2.5) * amp
            cr.set_source_rgb(*col)
            cr.arc(cx + dx, yy, w * 0.068, 0.0, math.tau)
            cr.fill()
    elif motif == "open_reality_crown":
        # Sapphire Blue Blood & Crimson Red Blood interlocking orbits + 4-point starlight crown
        blue_col = (0.22, 0.72, 1.00)
        red_col = (0.98, 0.28, 0.52)
        cr.save()
        cr.translate(cx, cy)
        cr.rotate(-0.42)
        cr.scale(1.0, 0.46)
        cr.set_source_rgb(*blue_col)
        cr.arc(0.0, 0.0, w * 0.44, 0.0, math.tau)
        cr.stroke()
        cr.restore()

        cr.save()
        cr.translate(cx, cy)
        cr.rotate(0.42)
        cr.scale(1.0, 0.46)
        cr.set_source_rgb(*red_col)
        cr.arc(0.0, 0.0, w * 0.44, 0.0, math.tau)
        cr.stroke()
        cr.restore()

        # 4-point luminous diamond starlight crown at center
        cr.set_source_rgb(*ink)
        r_out, r_in = w * 0.24, w * 0.08
        for idx in range(8):
            ang = idx * (math.pi * 0.25)
            rad = r_out if idx % 2 == 0 else r_in
            px_i = cx + math.cos(ang) * rad
            py_i = cy + math.sin(ang) * rad
            if idx == 0:
                cr.move_to(px_i, py_i)
            else:
                cr.line_to(px_i, py_i)
        cr.close_path()
        cr.fill()
        # Twin bloodline orbital beacons
        cr.set_source_rgb(*blue_col)
        cr.arc(p + w * 0.18, p + w * 0.30, w * 0.07, 0.0, math.tau)
        cr.fill()
        cr.set_source_rgb(*red_col)
        cr.arc(p + w * 0.82, p + w * 0.70, w * 0.07, 0.0, math.tau)
        cr.fill()
    elif motif == "kanban":
        cr.set_source_rgb(*ink)
        for idx, h_frac in enumerate((0.66, 0.46, 0.74)):
            bx = p + w * (0.08 + idx * 0.30)
            cr.rectangle(bx, p + w * 0.14, w * 0.22, w * h_frac)
            cr.stroke()
        cr.set_source_rgb(*acc)
        cr.rectangle(p + w * 0.38, p + w * 0.14, w * 0.22, w * 0.18)
        cr.fill()
    elif motif == "clipboard":
        cr.set_source_rgb(*ink)
        cr.rectangle(p + w * 0.18, p + w * 0.18, w * 0.64, w * 0.72)
        cr.stroke()
        cr.set_source_rgb(*acc)
        cr.rectangle(p + w * 0.34, p + w * 0.08, w * 0.32, w * 0.16)
        cr.fill()
        for row in (0.42, 0.58, 0.74):
            cr.set_source_rgb(*mid)
            cr.move_to(p + w * 0.30, p + w * row)
            cr.line_to(p + w * 0.70, p + w * row)
            cr.stroke()
    elif motif == "calculator":
        cr.set_source_rgb(*ink)
        cr.rectangle(p + w * 0.16, p + w * 0.10, w * 0.68, w * 0.80)
        cr.stroke()
        cr.set_source_rgb(*acc)
        cr.rectangle(p + w * 0.24, p + w * 0.18, w * 0.52, w * 0.18)
        cr.fill()
        cr.set_source_rgb(*ink)
        for r in range(3):
            for c in range(3):
                cr.arc(p + w * (0.30 + c * 0.20), p + w * (0.48 + r * 0.15), w * 0.04, 0.0, math.tau)
                cr.fill()
    elif motif == "timer":
        cr.set_source_rgb(*ink)
        cr.arc(cx, cy + w * 0.05, w * 0.38, 0.0, math.tau)
        cr.stroke()
        cr.set_source_rgb(*acc)
        cr.arc(cx, cy + w * 0.05, w * 0.28, -math.pi * 0.5, math.pi * 0.4)
        cr.stroke()
        cr.set_source_rgb(*ink)
        cr.move_to(cx - w * 0.12, p + w * 0.08)
        cr.line_to(cx + w * 0.12, p + w * 0.08)
        cr.move_to(cx, cy + w * 0.05)
        cr.line_to(cx + w * 0.16, cy - w * 0.10)
        cr.stroke()
    elif motif == "document_pen":
        cr.set_source_rgb(*ink)
        cr.move_to(p + w * 0.18, p + w * 0.10)
        cr.line_to(p + w * 0.62, p + w * 0.10)
        cr.line_to(p + w * 0.78, p + w * 0.26)
        cr.line_to(p + w * 0.78, p + w * 0.88)
        cr.line_to(p + w * 0.18, p + w * 0.88)
        cr.close_path()
        cr.stroke()
        cr.set_source_rgb(*acc)
        cr.move_to(p + w * 0.46, p + w * 0.74)
        cr.line_to(p + w * 0.84, p + w * 0.36)
        cr.stroke()
    elif motif == "grid_table":
        cr.set_source_rgb(*ink)
        cr.rectangle(p + w * 0.12, p + w * 0.16, w * 0.76, w * 0.68)
        cr.stroke()
        cr.set_source_rgb(*acc)
        cr.rectangle(p + w * 0.12, p + w * 0.16, w * 0.76, w * 0.18)
        cr.fill()
        cr.set_source_rgb(*mid)
        for frac in (0.50, 0.68):
            cr.move_to(p + w * 0.12, p + w * frac)
            cr.line_to(p + w * 0.88, p + w * frac)
        for frac in (0.38, 0.64):
            cr.move_to(p + w * frac, p + w * 0.34)
            cr.line_to(p + w * frac, p + w * 0.84)
        cr.stroke()
    elif motif == "slides":
        cr.set_source_rgb(*ink)
        cr.rectangle(p + w * 0.08, p + w * 0.16, w * 0.84, w * 0.56)
        cr.stroke()
        cr.move_to(cx, p + w * 0.72)
        cr.line_to(cx, p + w * 0.88)
        cr.move_to(cx - w * 0.22, p + w * 0.88)
        cr.line_to(cx + w * 0.22, p + w * 0.88)
        cr.stroke()
        cr.set_source_rgb(*acc)
        cr.rectangle(p + w * 0.18, p + w * 0.28, w * 0.34, w * 0.10)
        cr.fill()
        cr.rectangle(p + w * 0.58, p + w * 0.28, w * 0.22, w * 0.30)
        cr.stroke()
    elif motif == "hex_graph":
        pts = [
            (cx + math.cos(k * math.pi / 3.0) * w * 0.36, cy + math.sin(k * math.pi / 3.0) * w * 0.36)
            for k in range(6)
        ]
        cr.set_source_rgb(*mid)
        for px_i, py_i in pts:
            cr.move_to(cx, cy)
            cr.line_to(px_i, py_i)
        cr.stroke()
        cr.set_source_rgb(*ink)
        for px_i, py_i in pts:
            cr.arc(px_i, py_i, w * 0.06, 0.0, math.tau)
            cr.fill()
        cr.set_source_rgb(*acc)
        cr.arc(cx, cy, w * 0.11, 0.0, math.tau)
        cr.fill()
    elif motif == "split_diff":
        cr.set_source_rgb(*ink)
        cr.rectangle(p + w * 0.10, p + w * 0.16, w * 0.36, w * 0.68)
        cr.rectangle(p + w * 0.54, p + w * 0.16, w * 0.36, w * 0.68)
        cr.stroke()
        cr.set_source_rgb(*acc)
        cr.move_to(p + w * 0.18, p + w * 0.42)
        cr.line_to(p + w * 0.38, p + w * 0.42)
        cr.move_to(p + w * 0.62, p + w * 0.58)
        cr.line_to(p + w * 0.82, p + w * 0.58)
        cr.stroke()
    elif motif == "checklist":
        cr.set_source_rgb(*ink)
        cr.rectangle(p + w * 0.14, p + w * 0.12, w * 0.72, w * 0.76)
        cr.stroke()
        for idx, ry in enumerate((0.30, 0.50, 0.70)):
            cr.set_source_rgb(*(acc if idx < 2 else mid))
            cr.move_to(p + w * 0.24, p + w * ry)
            cr.line_to(p + w * 0.31, p + w * (ry + 0.06))
            cr.line_to(p + w * 0.42, p + w * (ry - 0.05))
            cr.stroke()
            cr.set_source_rgb(*ink)
            cr.move_to(p + w * 0.50, p + w * ry)
            cr.line_to(p + w * 0.76, p + w * ry)
            cr.stroke()
    elif motif == "scanner_frame":
        cr.set_source_rgb(*ink)
        tk = w * 0.20
        for (x0, y0, dx, dy) in (
            (p + w * 0.12, p + w * 0.12, tk, tk),
            (p + w * 0.88, p + w * 0.12, -tk, tk),
            (p + w * 0.12, p + w * 0.88, tk, -tk),
            (p + w * 0.88, p + w * 0.88, -tk, -tk),
        ):
            cr.move_to(x0 + dx, y0)
            cr.line_to(x0, y0)
            cr.line_to(x0, y0 + dy)
        cr.stroke()
        cr.set_source_rgb(*acc)
        cr.move_to(p + w * 0.16, cy)
        cr.line_to(p + w * 0.84, cy)
        cr.stroke()
    elif motif == "waveform":
        cr.set_source_rgb(*acc)
        pts = [
            (0.10, 0.50), (0.22, 0.50), (0.30, 0.24), (0.40, 0.76),
            (0.52, 0.18), (0.64, 0.78), (0.74, 0.36), (0.82, 0.50), (0.90, 0.50),
        ]
        for idx, (fx, fy) in enumerate(pts):
            if idx == 0:
                cr.move_to(p + w * fx, p + w * fy)
            else:
                cr.line_to(p + w * fx, p + w * fy)
        cr.stroke()
        cr.set_source_rgb(*ink)
        cr.move_to(p + w * 0.10, p + w * 0.86)
        cr.line_to(p + w * 0.90, p + w * 0.86)
        cr.stroke()
    elif motif == "hex_grid":
        for r in range(3):
            for c in range(3):
                cr.set_source_rgb(*(acc if (r == 1 and c == 1) else ink))
                cr.rectangle(p + w * (0.14 + c * 0.26), p + w * (0.14 + r * 0.26), w * 0.18, w * 0.18)
                if r == 1 and c == 1:
                    cr.fill()
                else:
                    cr.stroke()
    elif motif == "database":
        cr.set_source_rgb(*ink)
        for ry in (0.26, 0.50, 0.74):
            cr.rectangle(p + w * 0.18, p + w * (ry - 0.10), w * 0.64, w * 0.18)
            cr.stroke()
        cr.set_source_rgb(*acc)
        cr.arc(p + w * 0.30, p + w * 0.25, w * 0.04, 0.0, math.tau)
        cr.arc(p + w * 0.30, p + w * 0.49, w * 0.04, 0.0, math.tau)
        cr.fill()
    elif motif == "git_branch":
        cr.set_source_rgb(*ink)
        cr.move_to(p + w * 0.30, p + w * 0.18)
        cr.line_to(p + w * 0.30, p + w * 0.82)
        cr.stroke()
        cr.set_source_rgb(*acc)
        cr.move_to(p + w * 0.30, p + w * 0.62)
        cr.line_to(p + w * 0.68, p + w * 0.34)
        cr.stroke()
        for (fx, fy, col) in ((0.30, 0.20, ink), (0.30, 0.80, ink), (0.68, 0.34, acc)):
            cr.set_source_rgb(*col)
            cr.arc(p + w * fx, p + w * fy, w * 0.09, 0.0, math.tau)
            cr.fill()
    elif motif == "regex_slash":
        cr.set_source_rgb(*ink)
        cr.move_to(p + w * 0.24, p + w * 0.82)
        cr.line_to(p + w * 0.40, p + w * 0.18)
        cr.move_to(p + w * 0.60, p + w * 0.82)
        cr.line_to(p + w * 0.76, p + w * 0.18)
        cr.stroke()
        cr.set_source_rgb(*acc)
        cr.arc(cx, cy, w * 0.09, 0.0, math.tau)
        cr.fill()
    elif motif == "api_plug":
        cr.set_source_rgb(*ink)
        cr.rectangle(p + w * 0.10, p + w * 0.34, w * 0.28, w * 0.32)
        cr.rectangle(p + w * 0.62, p + w * 0.34, w * 0.28, w * 0.32)
        cr.stroke()
        cr.set_source_rgb(*acc)
        cr.move_to(p + w * 0.38, cy)
        cr.line_to(p + w * 0.62, cy)
        cr.stroke()
        cr.arc(cx, cy, w * 0.07, 0.0, math.tau)
        cr.fill()
    elif motif == "cpu_chip":
        cr.set_source_rgb(*ink)
        cr.rectangle(p + w * 0.24, p + w * 0.24, w * 0.52, w * 0.52)
        cr.stroke()
        for frac in (0.34, 0.50, 0.66):
            cr.move_to(p + w * frac, p + w * 0.10)
            cr.line_to(p + w * frac, p + w * 0.24)
            cr.move_to(p + w * frac, p + w * 0.76)
            cr.line_to(p + w * frac, p + w * 0.90)
            cr.move_to(p + w * 0.10, p + w * frac)
            cr.line_to(p + w * 0.24, p + w * frac)
            cr.move_to(p + w * 0.76, p + w * frac)
            cr.line_to(p + w * 0.90, p + w * frac)
        cr.stroke()
        cr.set_source_rgb(*acc)
        cr.rectangle(p + w * 0.38, p + w * 0.38, w * 0.24, w * 0.24)
        cr.fill()
    elif motif == "container_box":
        cr.set_source_rgb(*ink)
        cr.move_to(cx, p + w * 0.10)
        cr.line_to(p + w * 0.86, p + w * 0.30)
        cr.line_to(p + w * 0.86, p + w * 0.70)
        cr.line_to(cx, p + w * 0.90)
        cr.line_to(p + w * 0.14, p + w * 0.70)
        cr.line_to(p + w * 0.14, p + w * 0.30)
        cr.close_path()
        cr.stroke()
        cr.set_source_rgb(*acc)
        cr.move_to(p + w * 0.14, p + w * 0.30)
        cr.line_to(cx, cy)
        cr.line_to(p + w * 0.86, p + w * 0.30)
        cr.move_to(cx, cy)
        cr.line_to(cx, p + w * 0.90)
        cr.stroke()
    elif motif == "sigma_math":
        cr.set_source_rgb(*ink)
        cr.move_to(p + w * 0.78, p + w * 0.18)
        cr.line_to(p + w * 0.22, p + w * 0.18)
        cr.line_to(p + w * 0.54, cy)
        cr.line_to(p + w * 0.22, p + w * 0.82)
        cr.line_to(p + w * 0.78, p + w * 0.82)
        cr.stroke()
        cr.set_source_rgb(*acc)
        cr.arc(p + w * 0.76, cy, w * 0.08, 0.0, math.tau)
        cr.fill()
    elif motif == "flame_chart":
        cr.set_source_rgb(*ink)
        cr.rectangle(p + w * 0.12, p + w * 0.70, w * 0.76, w * 0.14)
        cr.rectangle(p + w * 0.18, p + w * 0.50, w * 0.56, w * 0.14)
        cr.stroke()
        cr.set_source_rgb(*acc)
        cr.rectangle(p + w * 0.28, p + w * 0.30, w * 0.36, w * 0.14)
        cr.rectangle(p + w * 0.38, p + w * 0.14, w * 0.16, w * 0.10)
        cr.fill()
    elif motif == "type_glyph":
        cr.set_source_rgb(*ink)
        cr.move_to(p + w * 0.18, p + w * 0.82)
        cr.line_to(cx, p + w * 0.16)
        cr.line_to(p + w * 0.82, p + w * 0.82)
        cr.move_to(p + w * 0.30, p + w * 0.58)
        cr.line_to(p + w * 0.70, p + w * 0.58)
        cr.stroke()
        cr.set_source_rgb(*acc)
        cr.rectangle(p + w * 0.14, p + w * 0.12, w * 0.14, w * 0.14)
        cr.fill()
    elif motif == "prism_tri":
        cr.set_source_rgb(*ink)
        cr.move_to(cx, p + w * 0.14)
        cr.line_to(p + w * 0.84, p + w * 0.82)
        cr.line_to(p + w * 0.16, p + w * 0.82)
        cr.close_path()
        cr.stroke()
        cr.set_source_rgb(*acc)
        cr.move_to(p + w * 0.08, cy)
        cr.line_to(cx, cy)
        cr.line_to(p + w * 0.90, p + w * 0.34)
        cr.move_to(cx, cy)
        cr.line_to(p + w * 0.90, p + w * 0.66)
        cr.stroke()
    elif motif == "matrix_grid":
        for r in range(3):
            for c in range(3):
                cr.set_source_rgb(*(acc if r == c else ink))
                cr.arc(p + w * (0.22 + c * 0.28), p + w * (0.22 + r * 0.28), w * 0.075, 0.0, math.tau)
                cr.fill()
    elif motif == "signal_waves":
        cr.set_source_rgb(*acc)
        cr.arc(p + w * 0.24, p + w * 0.76, w * 0.09, 0.0, math.tau)
        cr.fill()
        cr.set_source_rgb(*ink)
        for rad in (0.28, 0.48, 0.66):
            cr.arc(p + w * 0.24, p + w * 0.76, w * rad, -math.pi * 0.5, 0.0)
            cr.stroke()
    elif motif == "vault_box":
        cr.set_source_rgb(*ink)
        cr.rectangle(p + w * 0.14, p + w * 0.14, w * 0.72, w * 0.72)
        cr.stroke()
        cr.set_source_rgb(*acc)
        cr.arc(cx, cy, w * 0.18, 0.0, math.tau)
        cr.stroke()
        cr.arc(cx, cy, w * 0.06, 0.0, math.tau)
        cr.fill()
    elif motif == "chat_bubble":
        cr.set_source_rgb(*ink)
        cr.rectangle(p + w * 0.12, p + w * 0.18, w * 0.62, w * 0.44)
        cr.stroke()
        cr.set_source_rgb(*acc)
        cr.rectangle(p + w * 0.26, p + w * 0.42, w * 0.62, w * 0.40)
        cr.stroke()
    elif motif == "molecule":
        pts = [
            (cx + math.cos(k * math.pi / 3.0) * w * 0.26, cy + math.sin(k * math.pi / 3.0) * w * 0.26)
            for k in range(6)
        ]
        cr.set_source_rgb(*ink)
        for idx, (px_i, py_i) in enumerate(pts):
            if idx == 0:
                cr.move_to(px_i, py_i)
            else:
                cr.line_to(px_i, py_i)
        cr.close_path()
        cr.stroke()
        cr.set_source_rgb(*acc)
        for k in (0, 2, 4):
            px_i, py_i = pts[k]
            ox = cx + math.cos(k * math.pi / 3.0) * w * 0.42
            oy = cy + math.sin(k * math.pi / 3.0) * w * 0.42
            cr.move_to(px_i, py_i)
            cr.line_to(ox, oy)
            cr.stroke()
            cr.arc(ox, oy, w * 0.06, 0.0, math.tau)
            cr.fill()
    elif motif == "helix_dna":
        for step in range(5):
            y = p + w * (0.16 + step * 0.17)
            dx = math.sin(step * 1.1) * w * 0.24
            cr.set_source_rgb(*mid)
            cr.move_to(cx - dx, y)
            cr.line_to(cx + dx, y)
            cr.stroke()
            cr.set_source_rgb(*ink)
            cr.arc(cx - dx, y, w * 0.055, 0.0, math.tau)
            cr.fill()
            cr.set_source_rgb(*acc)
            cr.arc(cx + dx, y, w * 0.055, 0.0, math.tau)
            cr.fill()
    elif motif == "orbit_ring":
        cr.set_source_rgb(*acc)
        cr.arc(cx, cy, w * 0.15, 0.0, math.tau)
        cr.fill()
        cr.save()
        cr.translate(cx, cy)
        cr.rotate(-0.48)
        cr.scale(1.0, 0.45)
        cr.set_source_rgb(*ink)
        cr.arc(0.0, 0.0, w * 0.42, 0.0, math.tau)
        cr.stroke()
        cr.restore()
        cr.set_source_rgb(*ink)
        cr.arc(p + w * 0.78, p + w * 0.28, w * 0.065, 0.0, math.tau)
        cr.fill()
    elif motif == "globe_grid":
        cr.set_source_rgb(*ink)
        cr.arc(cx, cy, w * 0.38, 0.0, math.tau)
        cr.stroke()
        cr.set_source_rgb(*acc)
        cr.move_to(cx - w * 0.38, cy)
        cr.line_to(cx + w * 0.38, cy)
        cr.move_to(cx, cy - w * 0.38)
        cr.line_to(cx, cy + w * 0.38)
        cr.stroke()
    elif motif == "book_open":
        cr.set_source_rgb(*ink)
        cr.move_to(p + w * 0.12, p + w * 0.22)
        cr.line_to(cx, p + w * 0.30)
        cr.line_to(p + w * 0.88, p + w * 0.22)
        cr.line_to(p + w * 0.88, p + w * 0.80)
        cr.line_to(cx, p + w * 0.86)
        cr.line_to(p + w * 0.12, p + w * 0.80)
        cr.close_path()
        cr.stroke()
        cr.set_source_rgb(*acc)
        cr.move_to(cx, p + w * 0.30)
        cr.line_to(cx, p + w * 0.86)
        cr.stroke()
    elif motif == "shield_lock":
        cr.set_source_rgb(*ink)
        cr.move_to(cx, p + w * 0.10)
        cr.line_to(p + w * 0.84, p + w * 0.26)
        cr.line_to(p + w * 0.76, p + w * 0.66)
        cr.line_to(cx, p + w * 0.90)
        cr.line_to(p + w * 0.24, p + w * 0.66)
        cr.line_to(p + w * 0.16, p + w * 0.26)
        cr.close_path()
        cr.stroke()
        cr.set_source_rgb(*acc)
        cr.arc(cx, cy, w * 0.10, 0.0, math.tau)
        cr.fill()
    else:  # key_lock
        cr.set_source_rgb(*acc)
        cr.arc(p + w * 0.32, cy, w * 0.18, 0.0, math.tau)
        cr.stroke()
        cr.set_source_rgb(*ink)
        cr.move_to(p + w * 0.50, cy)
        cr.line_to(p + w * 0.88, cy)
        cr.move_to(p + w * 0.72, cy)
        cr.line_to(p + w * 0.72, cy + w * 0.16)
        cr.move_to(p + w * 0.84, cy)
        cr.line_to(p + w * 0.84, cy + w * 0.12)
        cr.stroke()


# ---------------------------------------------------------------------------
# 1987 Technical Presentation Instrument Glyphs (24 Clean-Room Icons)
# ---------------------------------------------------------------------------

def _draw_presentation_glyph(
    cr: cairo.Context,
    app_id: str,
    s: float,
    colors: Mapping[str, tuple[float, float, float]],
    *,
    wireframe: bool = False,
    transparent_cutouts: bool = False,
) -> None:
    """Draw one of 24 distinct 1987 technical instrument silhouettes inside [0, s]^2."""
    cr.save()
    cr.set_line_cap(cairo.LINE_CAP_SQUARE)
    cr.set_line_join(cairo.LINE_JOIN_MITER)

    ink = colors["ink"]
    cut = colors["cutout"]
    mid = colors["mid"]
    acc = colors["accent"]

    lw = max(1.2, s * 0.042)
    thin = max(0.75, s * 0.022)
    p = s * 0.18
    w = s - 2.0 * p
    cx = s * 0.5
    cy = s * 0.5

    def _fill_or_stroke(col: tuple[float, float, float] = ink) -> None:
        cr.set_source_rgb(*col)
        if wireframe:
            cr.set_line_width(lw)
            cr.stroke()
        else:
            cr.fill()

    def _cutout_fill() -> None:
        if transparent_cutouts:
            cr.save()
            cr.set_operator(cairo.OPERATOR_CLEAR)
            cr.fill()
            cr.restore()
        else:
            cr.set_source_rgb(*cut)
            cr.fill()

    def _cutout_stroke(width: float) -> None:
        if transparent_cutouts:
            cr.save()
            cr.set_operator(cairo.OPERATOR_CLEAR)
            cr.set_line_width(width)
            cr.stroke()
            cr.restore()
        else:
            cr.set_source_rgb(*cut)
            cr.set_line_width(width)
            cr.stroke()

    if app_id == "live":
        # Framed oscilloscope chart breaking right edge (CHART1 architectural spirit)
        fx, fy, fw, fh = p, p + w * 0.14, w * 0.90, w * 0.72
        cr.set_source_rgb(*ink)
        cr.set_line_width(max(1.5, s * 0.056))
        cr.rectangle(fx, fy, fw, fh)
        cr.stroke()
        # Subtle baseline rule
        cr.set_line_width(thin)
        cr.set_source_rgba(mid[0], mid[1], mid[2], 0.55)
        cr.move_to(fx + fw * 0.08, fy + fh * 0.74)
        cr.line_to(fx + fw * 0.92, fy + fh * 0.74)
        cr.stroke()
        # Bold live trace polyline rising cleanly past right edge
        pts = (
            (fx + fw * 0.06, fy + fh * 0.88),
            (fx + fw * 0.34, fy + fh * 0.30),
            (fx + fw * 0.50, fy + fh * 0.64),
            (fx + fw * 0.74, fy + fh * 0.22),
            (fx + fw * 0.84, fy + fh * 0.44),
            (p + w * 1.02, fy + fh * 0.14),
        )
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.set_line_join(cairo.LINE_JOIN_ROUND)
        cr.set_source_rgb(*acc)
        cr.set_line_width(max(1.5, s * 0.054))
        cr.move_to(*pts[0])
        for px0, py0 in pts[1:]:
            cr.line_to(px0, py0)
        cr.stroke()

    elif app_id == "dashboard":
        # Heavy black-bezel analytical grid chart (CHART2 architectural spirit)
        fx, fy, fw, fh = p, p + w * 0.10, w, w * 0.80
        border = max(2.0, w * 0.11)
        cr.rectangle(fx, fy, fw, fh)
        _fill_or_stroke(ink)
        ix, iy, iw, ih = fx + border, fy + border, fw - 2 * border, fh - 2 * border
        if not wireframe:
            cr.rectangle(ix, iy, iw, ih)
            _cutout_fill()
        # Hairline chart grid
        cr.set_source_rgba(mid[0], mid[1], mid[2], 0.65)
        cr.set_line_width(max(0.6, s * 0.014))
        for k in range(1, 5):
            gx = ix + iw * (k / 5.0)
            cr.move_to(gx, iy)
            cr.line_to(gx, iy + ih)
        for k in range(1, 4):
            gy = iy + ih * (k / 4.0)
            cr.move_to(ix, gy)
            cr.line_to(ix + iw, gy)
        cr.stroke()
        # Ascending multi-step metric curve
        cr.set_source_rgb(*acc)
        cr.set_line_width(max(1.3, s * 0.044))
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.set_line_join(cairo.LINE_JOIN_ROUND)
        pts = (
            (ix + iw * 0.05, iy + ih * 0.85),
            (ix + iw * 0.25, iy + ih * 0.62),
            (ix + iw * 0.42, iy + ih * 0.72),
            (ix + iw * 0.62, iy + ih * 0.34),
            (ix + iw * 0.78, iy + ih * 0.46),
            (ix + iw * 0.96, iy + ih * 0.14),
        )
        cr.move_to(*pts[0])
        for px0, py0 in pts[1:]:
            cr.line_to(px0, py0)
        cr.stroke()

    elif app_id == "graphs":
        # 1987 4-Quadrant Graph Gallery Plate (Bar + Pie + Line + Scatter)
        cr.set_source_rgb(*ink)
        cr.set_line_width(max(1.4, s * 0.044))
        cr.rectangle(p, p, w, w)
        cr.stroke()
        # Internal quadrant crosshairs
        cr.set_source_rgba(mid[0], mid[1], mid[2], 0.70)
        cr.set_line_width(thin)
        cr.move_to(cx, p)
        cr.line_to(cx, p + w)
        cr.move_to(p, cy)
        cr.line_to(p + w, cy)
        cr.stroke()

        # Q1 (Top-Left): 3 vertical columns
        q = w * 0.5
        for bi, hf in enumerate((0.46, 0.76, 0.58)):
            bx = p + q * (0.16 + bi * 0.25)
            bh = q * hf * 0.76
            cr.rectangle(bx, p + q * 0.88 - bh, q * 0.18, bh)
            _fill_or_stroke(acc if bi == 1 else ink)

        # Q2 (Top-Right): Pie chart with accent wedge
        pcx, pcy, pr = cx + q * 0.50, p + q * 0.50, q * 0.34
        cr.move_to(pcx, pcy)
        cr.arc(pcx, pcy, pr, -math.pi * 0.5, math.pi * 0.25)
        cr.close_path()
        _fill_or_stroke(acc)
        cr.set_source_rgb(*ink)
        cr.set_line_width(max(1.1, s * 0.032))
        cr.arc(pcx, pcy, pr, math.pi * 0.25, 1.5 * math.pi)
        cr.line_to(pcx, pcy)
        cr.close_path()
        cr.stroke()

        # Q3 (Bottom-Left): Multi-point ascending line
        cr.set_source_rgb(*ink)
        cr.set_line_width(max(1.2, s * 0.036))
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.set_line_join(cairo.LINE_JOIN_ROUND)
        lpts = (
            (p + q * 0.14, cy + q * 0.80),
            (p + q * 0.42, cy + q * 0.46),
            (p + q * 0.64, cy + q * 0.62),
            (p + q * 0.88, cy + q * 0.22),
        )
        cr.move_to(*lpts[0])
        for lx0, ly0 in lpts[1:]:
            cr.line_to(lx0, ly0)
        cr.stroke()
        cr.arc(lpts[-1][0], lpts[-1][1], max(1.4, s * 0.036), 0, 2 * math.pi)
        _fill_or_stroke(acc)

        # Q4 (Bottom-Right): Scatter dots + regression rule
        cr.set_source_rgba(mid[0], mid[1], mid[2], 0.85)
        cr.set_line_width(thin)
        cr.move_to(cx + q * 0.14, cy + q * 0.84)
        cr.line_to(cx + q * 0.86, cy + q * 0.18)
        cr.stroke()
        for dx, dy, is_a in ((0.22, 0.72, False), (0.44, 0.56, False), (0.64, 0.36, True), (0.78, 0.24, False), (0.68, 0.66, True)):
            cr.arc(cx + q * dx, cy + q * dy, max(1.2, s * 0.032), 0, 2 * math.pi)
            _fill_or_stroke(acc if is_a else ink)

    elif app_id == "wordchart":
        # 1987 Wordchart Typographic Plate (Header Bar + Ruler Ticks + 2-Col Bullet Rows)
        cr.set_source_rgb(*ink)
        cr.set_line_width(max(1.4, s * 0.044))
        cr.rectangle(p, p, w, w)
        cr.stroke()
        # Top Title Header Band
        cr.rectangle(p + w * 0.08, p + w * 0.09, w * 0.84, w * 0.17)
        _fill_or_stroke(acc)
        # Ruler strip with 4 tick marks
        ry = p + w * 0.34
        cr.set_source_rgba(mid[0], mid[1], mid[2], 0.85)
        cr.set_line_width(thin)
        cr.move_to(p + w * 0.08, ry)
        cr.line_to(p + w * 0.92, ry)
        for tf in (0.14, 0.36, 0.56, 0.78):
            tx = p + w * tf
            cr.move_to(tx, ry - w * 0.04)
            cr.line_to(tx, ry + w * 0.04)
        cr.stroke()
        # Three 2-column bulleted typographic rows
        for ri in range(3):
            row_y = p + w * (0.46 + ri * 0.16)
            # Small bullet square
            cr.rectangle(p + w * 0.10, row_y, w * 0.08, w * 0.08)
            _fill_or_stroke(acc if ri == 1 else ink)
            # Column 1 bar
            cr.rectangle(p + w * 0.23, row_y + w * 0.015, w * 0.30, w * 0.055)
            _fill_or_stroke(ink)
            # Column 2 decimal-aligned bar
            cr.rectangle(p + w * 0.62, row_y + w * 0.015, w * 0.26, w * 0.055)
            _fill_or_stroke(mid if ri != 1 else acc)

    elif app_id == "decks":
        # 1987 Presentation Deck Stack (3 cascading slide frames + play triangle badge)
        cr.set_line_width(max(1.3, s * 0.040))
        # Back slide 3
        cr.set_source_rgba(mid[0], mid[1], mid[2], 0.72)
        cr.rectangle(p + w * 0.24, p + w * 0.04, w * 0.70, w * 0.54)
        cr.stroke()
        # Middle slide 2
        cr.set_source_rgba(ink[0], ink[1], ink[2], 0.86)
        cr.rectangle(p + w * 0.14, p + w * 0.16, w * 0.70, w * 0.54)
        cr.stroke()
        # Front active slide 1
        cr.set_source_rgb(*ink)
        cr.rectangle(p + w * 0.04, p + w * 0.28, w * 0.72, w * 0.58)
        cr.stroke()
        # Top masthead stripe on front slide
        cr.rectangle(p + w * 0.09, p + w * 0.34, w * 0.62, w * 0.11)
        _fill_or_stroke(acc)
        # Mini play / slide-show projection chevron inside front slide
        cr.move_to(p + w * 0.28, p + w * 0.52)
        cr.line_to(p + w * 0.28, p + w * 0.78)
        cr.line_to(p + w * 0.52, p + w * 0.65)
        cr.close_path()
        _fill_or_stroke(acc)
        # Crisp slide-tray registration bar at bottom
        cr.set_source_rgb(*mid)
        cr.set_line_width(thin)
        cr.move_to(p + w * 0.06, p + w * 0.94)
        cr.line_to(p + w * 0.94, p + w * 0.94)
        cr.stroke()

    elif app_id == "systat":
        # 1983 Digital Research SYSTAT / MPMSTAT CRT Process & MX Monitor
        cr.set_line_width(max(1.4, s * 0.042))
        cr.set_source_rgb(*ink)
        cr.rectangle(p + w * 0.05, p + w * 0.08, w * 0.90, w * 0.66)
        cr.stroke()
        # 4 activity bars representing PDs, MX_OLLAMA_NP1, VOUT, and Core-0 KVM
        for bi, frac in enumerate((0.72, 0.45, 0.88, 0.60)):
            bx = p + w * (0.14 + bi * 0.19)
            bh = w * 0.40 * frac
            by = p + w * 0.62 - bh
            cr.rectangle(bx, by, w * 0.12, bh)
            _fill_or_stroke(acc if bi in (0, 2) else ink)
        # 25th-line status strip rule & pedestal stand
        cr.set_source_rgb(*mid)
        cr.set_line_width(thin)
        cr.move_to(p + w * 0.10, p + w * 0.68)
        cr.line_to(p + w * 0.90, p + w * 0.68)
        cr.stroke()
        cr.rectangle(p + w * 0.34, p + w * 0.76, w * 0.32, w * 0.08)
        _fill_or_stroke(ink)
        cr.rectangle(p + w * 0.20, p + w * 0.86, w * 0.60, w * 0.07)
        _fill_or_stroke(mid)

    elif app_id == "comms":
        # Presentation Team '87 Voice & Video Room glyph: camera chassis + lens + acoustic signal arc
        cr.set_line_width(max(1.4, s * 0.042))
        cr.set_source_rgb(*ink)
        cr.rectangle(p + w * 0.06, p + w * 0.24, w * 0.56, w * 0.52)
        cr.stroke()
        cr.arc(p + w * 0.34, p + w * 0.50, w * 0.14, 0.0, 2.0 * math.pi)
        _fill_or_stroke(acc)
        cr.set_source_rgb(*ink)
        cr.move_to(p + w * 0.62, p + w * 0.38)
        cr.line_to(p + w * 0.78, p + w * 0.28)
        cr.line_to(p + w * 0.78, p + w * 0.72)
        cr.line_to(p + w * 0.62, p + w * 0.62)
        cr.close_path()
        cr.stroke()
        cr.set_source_rgb(*acc)
        cr.arc(p + w * 0.76, p + w * 0.50, w * 0.18, -0.78, 0.78)
        cr.stroke()

    elif app_id == "tracking":
        # Radio-wave antenna tower + concentric RF arcs + AI digestion node
        cr.set_line_width(max(1.4, s * 0.044))
        cr.set_source_rgb(*ink)
        cr.move_to(p + w * 0.50, p + w * 0.30)
        cr.line_to(p + w * 0.30, p + w * 0.88)
        cr.move_to(p + w * 0.50, p + w * 0.30)
        cr.line_to(p + w * 0.70, p + w * 0.88)
        cr.move_to(p + w * 0.36, p + w * 0.70)
        cr.line_to(p + w * 0.64, p + w * 0.70)
        cr.stroke()
        cr.arc(p + w * 0.50, p + w * 0.30, w * 0.08, 0.0, 2.0 * math.pi)
        _fill_or_stroke(acc)
        cr.set_source_rgb(*acc)
        for rad in (0.20, 0.34):
            cr.arc(p + w * 0.50, p + w * 0.30, w * rad, -0.75, 0.75)
            cr.stroke()
            cr.arc(p + w * 0.50, p + w * 0.30, w * rad, math.pi - 0.75, math.pi + 0.75)
            cr.stroke()

    elif app_id == "cac_verifier":
        # Smartcard ID chassis + gold/accent EMV chip contacts + verification shield check
        cr.set_line_width(max(1.4, s * 0.042))
        cr.set_source_rgb(*ink)
        cr.rectangle(p + w * 0.08, p + w * 0.18, w * 0.72, w * 0.56)
        cr.stroke()
        # Smartcard contact chip on left
        cr.rectangle(p + w * 0.16, p + w * 0.34, w * 0.22, w * 0.22)
        _fill_or_stroke(acc)
        cr.set_line_width(thin)
        cr.set_source_rgb(*ink)
        cr.move_to(p + w * 0.44, p + w * 0.36)
        cr.line_to(p + w * 0.72, p + w * 0.36)
        cr.move_to(p + w * 0.44, p + w * 0.50)
        cr.line_to(p + w * 0.66, p + w * 0.50)
        cr.stroke()
        # Verification shield badge bottom-right
        cr.set_line_width(max(1.4, s * 0.042))
        cr.move_to(p + w * 0.74, p + w * 0.48)
        cr.line_to(p + w * 0.92, p + w * 0.54)
        cr.line_to(p + w * 0.90, p + w * 0.74)
        cr.line_to(p + w * 0.74, p + w * 0.88)
        cr.line_to(p + w * 0.58, p + w * 0.74)
        cr.line_to(p + w * 0.56, p + w * 0.54)
        cr.close_path()
        _fill_or_stroke(acc)
        cr.set_source_rgb(*ink)
        cr.move_to(p + w * 0.66, p + w * 0.68)
        cr.line_to(p + w * 0.72, p + w * 0.75)
        cr.line_to(p + w * 0.83, p + w * 0.62)
        cr.stroke()

    elif app_id == "publisher":
        # 1989 GEM Desktop Publisher multi-column page + masthead bar + drop cap
        cr.set_line_width(max(1.3, s * 0.04))
        cr.set_source_rgb(*ink)
        cr.rectangle(p + w * 0.10, p + w * 0.06, w * 0.80, w * 0.88)
        cr.stroke()
        cr.rectangle(p + w * 0.16, p + w * 0.12, w * 0.68, w * 0.14)
        _fill_or_stroke(acc)
        cr.rectangle(p + w * 0.16, p + w * 0.32, w * 0.26, w * 0.26)
        _fill_or_stroke(ink)
        for row_i in range(4):
            ry = p + w * (0.34 + row_i * 0.13)
            rx = p + w * (0.48 if row_i < 2 else 0.16)
            rw = w * (0.36 if row_i < 2 else 0.68)
            cr.rectangle(rx, ry, rw, w * 0.05)
            _fill_or_stroke(mid)

    elif app_id == "artline":
        # 1989 GEM Artline Bezier S-curve with tangent handles and anchor nodes
        cr.set_line_width(max(1.6, s * 0.05))
        cr.set_source_rgb(*acc)
        cr.move_to(p + w * 0.14, p + w * 0.80)
        cr.curve_to(p + w * 0.14, p + w * 0.20, p + w * 0.86, p + w * 0.80, p + w * 0.86, p + w * 0.20)
        cr.stroke()
        cr.set_line_width(thin)
        cr.set_source_rgb(*mid)
        cr.move_to(p + w * 0.14, p + w * 0.80)
        cr.line_to(p + w * 0.14, p + w * 0.22)
        cr.move_to(p + w * 0.86, p + w * 0.20)
        cr.line_to(p + w * 0.86, p + w * 0.78)
        cr.stroke()
        for nx, ny, col in (
            (p + w * 0.14, p + w * 0.80, ink),
            (p + w * 0.86, p + w * 0.20, ink),
            (p + w * 0.14, p + w * 0.22, acc),
            (p + w * 0.86, p + w * 0.78, acc),
        ):
            cr.rectangle(nx - w * 0.07, ny - w * 0.07, w * 0.14, w * 0.14)
            _fill_or_stroke(col)

    elif app_id == "draw":
        # 1989 GEM Draw Plus overlapping square, circle, and triangle vector primitives
        cr.set_line_width(max(1.4, s * 0.042))
        cr.set_source_rgb(*ink)
        cr.rectangle(p + w * 0.10, p + w * 0.42, w * 0.46, w * 0.46)
        cr.stroke()
        cr.arc(p + w * 0.64, p + w * 0.34, w * 0.24, 0.0, 2.0 * math.pi)
        _fill_or_stroke(acc)
        cr.set_source_rgb(*ink)
        cr.move_to(p + w * 0.56, p + w * 0.52)
        cr.line_to(p + w * 0.90, p + w * 0.88)
        cr.line_to(p + w * 0.36, p + w * 0.88)
        cr.close_path()
        cr.stroke()

    elif app_id == "vdi":
        # Digital Research GEM VDI 3.1 viewport frame + coordinate axes + Bezier arc + GDP wedge
        cr.set_line_width(max(1.4, s * 0.042))
        cr.set_source_rgb(*ink)
        cr.rectangle(p + w * 0.08, p + w * 0.10, w * 0.84, w * 0.80)
        cr.stroke()
        cr.set_line_width(thin)
        cr.set_source_rgb(*mid)
        cr.move_to(p + w * 0.18, p + w * 0.78)
        cr.line_to(p + w * 0.84, p + w * 0.78)
        cr.move_to(p + w * 0.18, p + w * 0.78)
        cr.line_to(p + w * 0.18, p + w * 0.20)
        cr.stroke()
        cr.set_line_width(max(1.6, s * 0.048))
        cr.set_source_rgb(*acc)
        cr.move_to(p + w * 0.22, p + w * 0.70)
        cr.curve_to(p + w * 0.36, p + w * 0.18, p + w * 0.64, p + w * 0.76, p + w * 0.82, p + w * 0.28)
        cr.stroke()
        cr.arc(p + w * 0.34, p + w * 0.36, w * 0.12, 0.0, 1.5 * math.pi)
        cr.line_to(p + w * 0.34, p + w * 0.36)
        cr.close_path()
        _fill_or_stroke(ink)

    elif app_id == "scan":
        # 1989 GEM Scan 4x4 pixel grid + magnifier loupe
        cr.set_line_width(thin)
        cell = w * 0.16
        for r_i in range(4):
            for c_i in range(4):
                if (r_i + c_i) % 2 == 0:
                    cr.rectangle(p + w * 0.08 + c_i * cell, p + w * 0.08 + r_i * cell, cell * 0.88, cell * 0.88)
                    _fill_or_stroke(ink if r_i < 2 else mid)
        cr.set_line_width(max(1.6, s * 0.048))
        cr.set_source_rgb(*acc)
        cr.arc(p + w * 0.64, p + w * 0.64, w * 0.22, 0.0, 2.0 * math.pi)
        cr.stroke()
        cr.move_to(p + w * 0.80, p + w * 0.80)
        cr.line_to(p + w * 0.94, p + w * 0.94)
        cr.stroke()

    elif app_id == "first_word":
        # 1989 GEM 1st Word Plus 4-pane document grid with bold "1" badge
        cr.set_line_width(max(1.2, s * 0.038))
        for qx, qy, is_acc in (
            (0.08, 0.08, True),
            (0.54, 0.08, False),
            (0.08, 0.54, False),
            (0.54, 0.54, False),
        ):
            cr.rectangle(p + w * qx, p + w * qy, w * 0.38, w * 0.38)
            if is_acc:
                _fill_or_stroke(acc)
            else:
                cr.set_source_rgb(*ink)
                cr.stroke()
                cr.rectangle(p + w * (qx + 0.06), p + w * (qy + 0.10), w * 0.26, w * 0.05)
                _fill_or_stroke(mid)
                cr.rectangle(p + w * (qx + 0.06), p + w * (qy + 0.22), w * 0.20, w * 0.05)
                _fill_or_stroke(mid)

    elif app_id == "sid_debug":
        # 1983 Digital Research SID Symbolic Debugger crosshair + pass-point stop ring
        cr.set_line_width(max(1.5, s * 0.045))
        cr.set_source_rgb(*ink)
        cr.arc(p + w * 0.50, p + w * 0.50, w * 0.36, 0.0, 2.0 * math.pi)
        cr.stroke()
        cr.arc(p + w * 0.50, p + w * 0.50, w * 0.15, 0.0, 2.0 * math.pi)
        _fill_or_stroke(acc)
        cr.set_source_rgb(*ink)
        for x0, y0, x1, y1 in (
            (0.50, 0.04, 0.50, 0.24),
            (0.50, 0.76, 0.50, 0.96),
            (0.04, 0.50, 0.24, 0.50),
            (0.76, 0.50, 0.96, 0.50),
        ):
            cr.move_to(p + w * x0, p + w * y0)
            cr.line_to(p + w * x1, p + w * y1)
        cr.stroke()

    elif app_id == "app_library":
        # 1983 CP/M Applications Library jewel-box bookcase shelf
        cr.set_line_width(max(1.3, s * 0.04))
        cr.set_source_rgb(*ink)
        cr.rectangle(p + w * 0.08, p + w * 0.06, w * 0.84, w * 0.88)
        cr.stroke()
        for row_y in (0.14, 0.44, 0.74):
            cr.set_source_rgb(*mid)
            cr.move_to(p + w * 0.12, p + w * (row_y + 0.18))
            cr.line_to(p + w * 0.88, p + w * (row_y + 0.18))
            cr.stroke()
            for bi in range(4):
                bx = p + w * (0.16 + bi * 0.17)
                cr.rectangle(bx, p + w * row_y, w * 0.12, w * 0.16)
                _fill_or_stroke(acc if (bi == 1 or row_y == 0.44 and bi == 2) else ink)

    elif app_id == "storage":
        # Classic 3-tier stacked drive array (NVMe / SSD / 30 TB Cloud) + active status LED
        cr.set_line_width(max(1.3, s * 0.042))
        for ti, ty in enumerate((0.12, 0.40, 0.68)):
            cr.set_source_rgb(*ink)
            cr.rectangle(p + w * 0.12, p + w * ty, w * 0.76, w * 0.21)
            cr.stroke()
            cr.move_to(p + w * 0.22, p + w * (ty + 0.105))
            cr.line_to(p + w * 0.62, p + w * (ty + 0.105))
            cr.stroke()
            cr.arc(p + w * 0.76, p + w * (ty + 0.105), max(1.2, s * 0.032), 0.0, 2.0 * math.pi)
            _fill_or_stroke(acc if ti == 2 else mid)

    elif app_id == "idea_vault":
        # Classic vault chamber frame enclosing a faceted diamond idea prism
        cr.set_line_width(max(1.3, s * 0.042))
        cr.set_source_rgb(*ink)
        cr.rectangle(p + w * 0.08, p + w * 0.08, w * 0.84, w * 0.84)
        cr.stroke()
        # Corner rivets
        for rx, ry in ((0.16, 0.16), (0.84, 0.16), (0.16, 0.84), (0.84, 0.84)):
            cr.arc(p + w * rx, p + w * ry, max(1.1, s * 0.028), 0.0, 2.0 * math.pi)
            _fill_or_stroke(mid)
        # Central faceted diamond prism (vaulted idea)
        cr.move_to(cx, p + w * 0.22)
        cr.line_to(p + w * 0.76, cy)
        cr.line_to(cx, p + w * 0.78)
        cr.line_to(p + w * 0.24, cy)
        cr.close_path()
        _fill_or_stroke(acc)
        cr.set_source_rgb(*ink)
        cr.set_line_width(max(1.0, s * 0.03))
        cr.move_to(p + w * 0.28, cy)
        cr.line_to(p + w * 0.72, cy)
        cr.stroke()

    elif app_id == "research_partner":
        # Sanctuary pointed cathedral arch enclosing a faceted AI prism + voice halo
        cr.set_line_width(max(1.4, s * 0.044))
        cr.set_source_rgb(*ink)
        cr.move_to(p + w * 0.14, p + w * 0.88)
        cr.line_to(p + w * 0.14, p + w * 0.44)
        cr.curve_to(p + w * 0.14, p + w * 0.20, cx, p + w * 0.10, cx, p + w * 0.08)
        cr.curve_to(cx, p + w * 0.10, p + w * 0.86, p + w * 0.20, p + w * 0.86, p + w * 0.44)
        cr.line_to(p + w * 0.86, p + w * 0.88)
        cr.close_path()
        cr.stroke()
        # Inner faceted AI prism
        cr.move_to(cx, p + w * 0.26)
        cr.line_to(p + w * 0.70, p + w * 0.54)
        cr.line_to(cx, p + w * 0.80)
        cr.line_to(p + w * 0.30, p + w * 0.54)
        cr.close_path()
        _fill_or_stroke(acc)
        # Luminous harmonic core dot
        cr.arc(cx, p + w * 0.54, max(1.6, w * 0.075), 0.0, 2.0 * math.pi)
        _fill_or_stroke(ink)

    elif app_id == "capture":
        # Classic viewfinder brackets + central record dot + stereo audio bars
        cr.set_line_width(max(1.4, s * 0.048))
        cr.set_source_rgb(*ink)
        arm = w * 0.16
        for bx, by, dx, dy in (
            (0.12, 0.12, arm, arm),
            (0.88, 0.12, -arm, arm),
            (0.12, 0.64, arm, -arm),
            (0.88, 0.64, -arm, -arm),
        ):
            cr.move_to(p + w * bx + dx, p + w * by)
            cr.line_to(p + w * bx, p + w * by)
            cr.line_to(p + w * bx, p + w * by + dy)
            cr.stroke()
        cr.arc(cx, p + w * 0.38, w * 0.13, 0.0, 2.0 * math.pi)
        _fill_or_stroke(acc)
        for bi, bh in enumerate((0.10, 0.18, 0.24, 0.16, 0.20)):
            bx = p + w * (0.20 + bi * 0.14)
            cr.rectangle(bx, p + w * (0.90 - bh), w * 0.08, w * bh)
            _fill_or_stroke(mid if bi % 2 == 0 else ink)

    elif app_id == "help":
        # Crisp circular Help emblem with centered geometric question mark
        cr.set_line_width(max(1.5, s * 0.055))
        cr.arc(cx, cy, w * 0.44, 0.0, 2.0 * math.pi)
        _fill_or_stroke(acc)
        cr.set_source_rgb(*ink)
        cr.set_line_width(max(1.6, s * 0.068))
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.set_line_join(cairo.LINE_JOIN_ROUND)
        cr.move_to(cx - w * 0.14, cy - w * 0.12)
        cr.curve_to(cx - w * 0.14, cy - w * 0.26, cx - w * 0.04, cy - w * 0.30, cx + w * 0.02, cy - w * 0.30)
        cr.curve_to(cx + w * 0.14, cy - w * 0.30, cx + w * 0.18, cy - w * 0.20, cx + w * 0.16, cy - w * 0.11)
        cr.curve_to(cx + w * 0.14, cy - w * 0.03, cx + w * 0.01, cy + w * 0.01, cx, cy + w * 0.10)
        cr.stroke()
        cr.arc(cx, cy + w * 0.25, max(1.4, w * 0.055), 0.0, 2.0 * math.pi)
        cr.fill()

    elif app_id == "optics":
        # Classic laboratory Microscope silhouette (MICSCOPE architectural spirit)
        # Flared pedestal base
        cr.move_to(p + w * 0.08, p + w * 0.96)
        cr.line_to(p + w * 0.92, p + w * 0.96)
        cr.line_to(p + w * 0.84, p + w * 0.84)
        cr.line_to(p + w * 0.16, p + w * 0.84)
        cr.close_path()
        _fill_or_stroke(ink)

        # Curved structural C-arm on right side
        cr.set_source_rgb(*ink)
        cr.set_line_width(max(2.2, w * 0.14))
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.arc(p + w * 0.44, p + w * 0.56, w * 0.32, -math.pi * 0.46, math.pi * 0.36)
        cr.stroke()

        # Vertical eyepiece & optical barrel on left-center
        bx = p + w * 0.29
        cr.rectangle(bx, p + w * 0.06, w * 0.14, w * 0.44)
        _fill_or_stroke(ink)
        # Eyepiece flare cap
        cr.rectangle(bx - w * 0.04, p + w * 0.02, w * 0.22, w * 0.07)
        _fill_or_stroke(ink)
        # Objective turret & glowing accent lens tip
        cr.move_to(bx + w * 0.02, p + w * 0.50)
        cr.line_to(bx + w * 0.12, p + w * 0.50)
        cr.line_to(bx + w * 0.10, p + w * 0.62)
        cr.line_to(bx + w * 0.04, p + w * 0.62)
        cr.close_path()
        _fill_or_stroke(acc)

        # Specimen stage plate
        cr.rectangle(p + w * 0.14, p + w * 0.68, w * 0.50, w * 0.07)
        _fill_or_stroke(ink)

        # Focus knob pivot in accent
        cr.arc(p + w * 0.44, p + w * 0.30, max(1.8, w * 0.075), 0, 2 * math.pi)
        _fill_or_stroke(acc)

    elif app_id == "automaton":
        # Hierarchical State-Machine Orgchart Tree (ORGCHRT architectural spirit)
        # Heavy double-weight root box
        rw, rh = w * 0.44, w * 0.20
        rx, ry = cx - rw * 0.5, p + w * 0.04
        cr.set_source_rgb(*ink)
        cr.set_line_width(max(1.8, s * 0.055))
        cr.rectangle(rx, ry, rw, rh)
        cr.stroke()
        # Accent inner indicator bar inside root state
        cr.rectangle(rx + rw * 0.18, ry + rh * 0.34, rw * 0.64, rh * 0.32)
        _fill_or_stroke(acc)

        # Orthogonal bus trunk & horizontal distributor bar
        mid_y = p + w * 0.40
        cr.set_source_rgb(*ink)
        cr.set_line_width(max(1.2, s * 0.032))
        cr.move_to(cx, ry + rh)
        cr.line_to(cx, mid_y)
        cr.move_to(p + w * 0.16, mid_y)
        cr.line_to(p + w * 0.84, mid_y)
        for bx_c in (p + w * 0.16, cx, p + w * 0.84):
            cr.move_to(bx_c, mid_y)
            cr.line_to(bx_c, p + w * 0.52)
        cr.stroke()

        # Three child state boxes (bottom row)
        cw, ch = w * 0.24, w * 0.18
        for idx, bx_c in enumerate((p + w * 0.16, cx, p + w * 0.84)):
            cr.set_source_rgb(*(acc if idx == 1 else ink))
            cr.set_line_width(max(1.3, s * 0.038))
            cr.rectangle(bx_c - cw * 0.5, p + w * 0.52, cw, ch)
            cr.stroke()
            # Secondary leaf sub-box below each branch
            cr.set_source_rgba(mid[0], mid[1], mid[2], 0.85)
            cr.set_line_width(thin)
            cr.move_to(bx_c, p + w * 0.70)
            cr.line_to(bx_c, p + w * 0.78)
            cr.stroke()
            cr.rectangle(bx_c - cw * 0.42, p + w * 0.78, cw * 0.84, ch * 0.72)
            cr.stroke()

    elif app_id == "sunburst":
        # Faceted 8-Point Compass Rose & Telemetry Ring (DIRECTN architectural spirit)
        r_ring = w * 0.32
        cr.set_source_rgba(mid[0], mid[1], mid[2], 0.65)
        cr.set_line_width(thin)
        cr.arc(cx, cy, r_ring, 0, 2 * math.pi)
        cr.stroke()

        # 4 diagonal secondary rays
        r_diag = w * 0.34
        r_mid = w * 0.09
        for k in range(4):
            ang = math.pi * 0.25 + k * math.pi * 0.5
            tip_x = cx + math.cos(ang) * r_diag
            tip_y = cy + math.sin(ang) * r_diag
            a_l = ang - math.pi * 0.25
            a_r = ang + math.pi * 0.25
            cr.move_to(cx, cy)
            cr.line_to(cx + math.cos(a_l) * r_mid, cy + math.sin(a_l) * r_mid)
            cr.line_to(tip_x, tip_y)
            cr.line_to(cx + math.cos(a_r) * r_mid, cy + math.sin(a_r) * r_mid)
            cr.close_path()
            _fill_or_stroke(mid)

        # 4 primary faceted N/E/S/W compass needles (classic half-filled / half-outlined)
        r_main = w * 0.50
        r_base = w * 0.13
        for k in range(4):
            ang = -math.pi * 0.5 + k * math.pi * 0.5
            tip_x = cx + math.cos(ang) * r_main
            tip_y = cy + math.sin(ang) * r_main
            left_x = cx + math.cos(ang - math.pi * 0.25) * r_base
            left_y = cy + math.sin(ang - math.pi * 0.25) * r_base
            right_x = cx + math.cos(ang + math.pi * 0.25) * r_base
            right_y = cy + math.sin(ang + math.pi * 0.25) * r_base
            # Filled right half
            cr.move_to(cx, cy)
            cr.line_to(tip_x, tip_y)
            cr.line_to(right_x, right_y)
            cr.close_path()
            _fill_or_stroke(acc if k == 0 else ink)
            # Outlined left half
            cr.set_source_rgb(*ink)
            cr.set_line_width(thin)
            cr.move_to(cx, cy)
            cr.line_to(tip_x, tip_y)
            cr.line_to(left_x, left_y)
            cr.close_path()
            cr.stroke()

        cr.arc(cx, cy, max(1.8, w * 0.08), 0, 2 * math.pi)
        _cutout_fill() if not wireframe else _fill_or_stroke(cut)
        cr.set_source_rgb(*ink)
        cr.set_line_width(thin)
        cr.arc(cx, cy, max(1.8, w * 0.08), 0, 2 * math.pi)
        cr.stroke()

    elif app_id == "discordance":
        # Bold 4x4 High-Contrast Checkerboard Matrix with Discordant Accent Cells (CHKRBORD spirit)
        n = 4
        cell = w / float(n)
        for r_i in range(n):
            for c_i in range(n):
                x0 = p + c_i * cell
                y0 = p + r_i * cell
                if (r_i, c_i) in ((0, 3), (3, 1)):
                    cr.rectangle(x0, y0, cell, cell)
                    if wireframe:
                        cr.set_source_rgba(acc[0], acc[1], acc[2], 0.62)
                        cr.fill_preserve()
                        cr.set_source_rgb(*acc)
                        cr.set_line_width(thin)
                        cr.stroke()
                    else:
                        cr.set_source_rgb(*acc)
                        cr.fill()
                elif (r_i + c_i) % 2 == 0:
                    cr.rectangle(x0, y0, cell, cell)
                    if wireframe:
                        cr.set_source_rgba(ink[0], ink[1], ink[2], 0.28)
                        cr.fill_preserve()
                        cr.set_source_rgb(*ink)
                        cr.set_line_width(thin)
                        cr.stroke()
                    else:
                        cr.set_source_rgb(*ink)
                        cr.fill()
                else:
                    cr.set_source_rgba(mid[0], mid[1], mid[2], 0.35)
                    cr.set_line_width(max(0.6, s * 0.013))
                    cr.rectangle(x0 + 0.3, y0 + 0.3, cell - 0.6, cell - 0.6)
                    cr.stroke()
        # Crisp outer perimeter hairline
        cr.set_source_rgb(*ink)
        cr.set_line_width(thin)
        cr.rectangle(p, p, w, w)
        cr.stroke()

    elif app_id == "evaluate":
        # Classical Justice Balance Scales (SCALES architectural spirit)
        # Stepped pedestal base
        cr.rectangle(cx - w * 0.26, p + w * 0.88, w * 0.52, w * 0.09)
        _fill_or_stroke(ink)
        cr.rectangle(cx - w * 0.16, p + w * 0.80, w * 0.32, w * 0.09)
        _fill_or_stroke(ink)
        # Central fluted pillar
        cr.rectangle(cx - w * 0.045, p + w * 0.16, w * 0.09, w * 0.66)
        _fill_or_stroke(ink)
        # Top finial
        cr.arc(cx, p + w * 0.14, max(1.8, w * 0.07), 0, 2 * math.pi)
        _fill_or_stroke(acc)
        # Crossbar beam
        beam_y = p + w * 0.25
        cr.set_source_rgb(*ink)
        cr.set_line_width(max(1.8, w * 0.075))
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.move_to(p + w * 0.12, beam_y)
        cr.line_to(p + w * 0.88, beam_y)
        cr.stroke()
        # Left & right pan suspension cords + semicircular weighing pans
        for side_x, pan_col in ((p + w * 0.16, ink), (p + w * 0.84, acc)):
            pan_y = p + w * 0.62
            cr.set_source_rgb(*mid)
            cr.set_line_width(thin)
            cr.move_to(side_x, beam_y)
            cr.line_to(side_x - w * 0.13, pan_y)
            cr.move_to(side_x, beam_y)
            cr.line_to(side_x + w * 0.13, pan_y)
            cr.stroke()
            cr.arc(side_x, pan_y, w * 0.14, 0.0, math.pi)
            cr.close_path()
            _fill_or_stroke(pan_col)

    elif app_id == "attest":
        # Bold Cryptographic Vault Keyhole Plate (KEYHOLE architectural spirit)
        _chamfered_rect(cr, p + w * 0.10, p + w * 0.04, w * 0.80, w * 0.92, w * 0.18)
        _fill_or_stroke(ink)
        # Outer machined accent lock collar with breathing space around the keyhole bore
        cr.set_source_rgb(*acc)
        cr.set_line_width(max(1.2, w * 0.045))
        cr.arc(cx, p + w * 0.39, w * 0.21, 0, 2 * math.pi)
        cr.stroke()
        # Classic bold keyhole bore & trapezoidal stem
        if wireframe:
            cr.set_source_rgb(*acc)
            cr.set_line_width(lw)
            cr.arc(cx, p + w * 0.39, w * 0.11, 0, 2 * math.pi)
            cr.stroke()
            cr.move_to(cx - w * 0.06, p + w * 0.48)
            cr.line_to(cx + w * 0.06, p + w * 0.48)
            cr.line_to(cx + w * 0.11, p + w * 0.79)
            cr.line_to(cx - w * 0.11, p + w * 0.79)
            cr.close_path()
            cr.stroke()
        else:
            cr.arc(cx, p + w * 0.39, w * 0.11, 0, 2 * math.pi)
            _cutout_fill()
            cr.move_to(cx - w * 0.055, p + w * 0.44)
            cr.line_to(cx + w * 0.055, p + w * 0.44)
            cr.line_to(cx + w * 0.115, p + w * 0.79)
            cr.line_to(cx - w * 0.115, p + w * 0.79)
            cr.close_path()
            _cutout_fill()

    elif app_id == "ptq_audit":
        # Stepped Precision Quantization Ladder (F16 -> Q8 -> Q4 -> Q2) + Safety-Cliff Drop Arrow
        heights = (0.86, 0.74, 0.56, 0.24)
        bw = w * 0.18
        gap = (w - 4.0 * bw) / 3.0
        for i, hf in enumerate(heights):
            bx = p + i * (bw + gap)
            bh = w * hf
            by = p + w - bh
            cr.rectangle(bx, by, bw, bh)
            _fill_or_stroke(acc if i == 3 else ink)
            # Crisp precision tick lines inside tall bars
            if not wireframe and i < 3 and s >= 32:
                cr.move_to(bx + bw * 0.20, by + bh * 0.25)
                cr.line_to(bx + bw * 0.80, by + bh * 0.25)
                _cutout_stroke(max(0.6, s * 0.015))
        # Bold downward cliff-drop arrow above the final quantized rung
        ax = p + 3.0 * (bw + gap) + bw * 0.5
        cr.set_source_rgb(*acc)
        cr.set_line_width(max(1.4, s * 0.044))
        cr.move_to(ax, p + w * 0.12)
        cr.line_to(ax, p + w * 0.58)
        cr.stroke()
        cr.move_to(ax - w * 0.10, p + w * 0.48)
        cr.line_to(ax + w * 0.10, p + w * 0.48)
        cr.line_to(ax, p + w * 0.66)
        cr.close_path()
        _fill_or_stroke(acc)

    elif app_id == "browser":
        # Classic Meridian Globe on Tilted Stand (GLOBE architectural spirit)
        gx, gy, gr = cx - w * 0.04, cy - w * 0.08, w * 0.34
        cr.set_source_rgb(*ink)
        cr.set_line_width(max(1.5, s * 0.044))
        cr.arc(gx, gy, gr, 0, 2 * math.pi)
        cr.stroke()
        # Latitude & meridian arcs
        cr.set_line_width(thin)
        cr.move_to(gx - gr, gy)
        cr.line_to(gx + gr, gy)
        cr.move_to(gx - gr * 0.82, gy - gr * 0.48)
        cr.line_to(gx + gr * 0.82, gy - gr * 0.48)
        cr.move_to(gx - gr * 0.82, gy + gr * 0.48)
        cr.line_to(gx + gr * 0.82, gy + gr * 0.48)
        cr.stroke()
        cr.save()
        cr.translate(gx, gy)
        cr.scale(0.48, 1.0)
        cr.arc(0, 0, gr, 0, 2 * math.pi)
        cr.restore()
        cr.stroke()
        # Meridian half-cradle & pedestal stand in accent
        cr.set_source_rgb(*acc)
        cr.set_line_width(max(1.5, s * 0.048))
        cr.arc(gx, gy, gr * 1.24, -0.45, math.pi * 0.72)
        cr.stroke()
        cr.move_to(cx, gy + gr * 1.24)
        cr.line_to(cx, p + w * 0.94)
        cr.move_to(cx - w * 0.24, p + w * 0.94)
        cr.line_to(cx + w * 0.24, p + w * 0.94)
        cr.stroke()

    elif app_id == "intercept":
        # Bold 1987 Directional Block Arrows Across an Intercept Gate (ARROW08 spirit)
        # Central vertical intercept gate bar
        cr.rectangle(cx - w * 0.055, p + w * 0.04, w * 0.11, w * 0.92)
        _fill_or_stroke(acc)
        # Top right-pointing segmented trail arrow (incoming HTTP call)
        y1 = p + w * 0.28
        for sx, sw in ((p + w * 0.02, w * 0.08), (p + w * 0.14, w * 0.10), (p + w * 0.28, w * 0.36)):
            cr.rectangle(sx, y1 - w * 0.075, sw, w * 0.15)
            _fill_or_stroke(ink)
        cr.move_to(p + w * 0.62, y1 - w * 0.17)
        cr.line_to(p + w * 0.98, y1)
        cr.line_to(p + w * 0.62, y1 + w * 0.17)
        cr.close_path()
        _fill_or_stroke(ink)
        # Bottom left-pointing solid return arrow
        y2 = p + w * 0.72
        cr.rectangle(p + w * 0.36, y2 - w * 0.075, w * 0.62, w * 0.15)
        _fill_or_stroke(ink)
        cr.move_to(p + w * 0.38, y2 - w * 0.17)
        cr.line_to(p + w * 0.02, y2)
        cr.line_to(p + w * 0.38, y2 + w * 0.17)
        cr.close_path()
        _fill_or_stroke(ink)

    elif app_id == "evals":
        # Precision Concentric Target with Diagonal Arrow (TARGET architectural spirit)
        tx, ty = cx - w * 0.04, cy + w * 0.04
        for rad, col, width in (
            (w * 0.42, ink, max(1.5, s * 0.048)),
            (w * 0.27, ink, max(1.2, s * 0.036)),
            (w * 0.12, acc, max(1.4, s * 0.042)),
        ):
            cr.set_source_rgb(*col)
            cr.set_line_width(width)
            cr.arc(tx, ty, rad, 0, 2 * math.pi)
            cr.stroke()
        cr.arc(tx, ty, max(1.8, w * 0.06), 0, 2 * math.pi)
        _fill_or_stroke(acc)
        # Diagonal arrow piercing bullseye from top-right
        cr.set_source_rgb(*ink)
        cr.set_line_width(max(1.5, s * 0.046))
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.move_to(p + w * 0.96, p + w * 0.04)
        cr.line_to(tx + w * 0.04, ty - w * 0.04)
        # Fletching feathers at tail
        cr.move_to(p + w * 0.80, p + w * 0.04)
        cr.line_to(p + w * 0.90, p + w * 0.10)
        cr.line_to(p + w * 0.96, p + w * 0.20)
        cr.stroke()

    elif app_id == "models":
        # Iconic 1987 Desktop CRT Workstation + Dual-Floppy Chassis + Keyboard (COMPUTER spirit)
        # CRT monitor housing
        mx, my, mw, mh = cx - w * 0.30, p + w * 0.02, w * 0.60, w * 0.44
        _rounded_rect(cr, mx, my, mw, mh, w * 0.05)
        cr.set_source_rgb(*ink)
        cr.set_line_width(max(1.4, s * 0.042))
        cr.stroke()
        # Dark recessed CRT screen + subtle scanline detail + 3 side control pips
        cr.rectangle(mx + mw * 0.10, my + mh * 0.14, mw * 0.62, mh * 0.72)
        _fill_or_stroke(ink)
        if not wireframe and s >= 32:
            cr.move_to(mx + mw * 0.18, my + mh * 0.38)
            cr.line_to(mx + mw * 0.52, my + mh * 0.38)
            cr.move_to(mx + mw * 0.18, my + mh * 0.56)
            cr.line_to(mx + mw * 0.62, my + mh * 0.56)
            _cutout_stroke(max(0.7, s * 0.018))
        # Accent scan pip on CRT right bezel
        cr.rectangle(mx + mw * 0.78, my + mh * 0.18, mw * 0.12, mh * 0.18)
        _fill_or_stroke(acc)
        for k in range(3):
            cr.arc(mx + mw * 0.84, my + mh * (0.50 + k * 0.16), max(0.8, w * 0.022), 0, 2 * math.pi)
            _fill_or_stroke(ink)

        # Horizontal desktop CPU chassis
        cx0, cy0, cw, ch = p + w * 0.02, p + w * 0.52, w * 0.96, w * 0.25
        cr.set_source_rgb(*ink)
        cr.set_line_width(max(1.4, s * 0.042))
        cr.rectangle(cx0, cy0, cw, ch)
        cr.stroke()
        # Cooling louver vents on left
        cr.set_line_width(max(0.7, s * 0.018))
        for k in range(5):
            vx = cx0 + cw * (0.08 + k * 0.055)
            cr.move_to(vx, cy0 + ch * 0.38)
            cr.line_to(vx, cy0 + ch * 0.82)
        cr.stroke()
        # Twin floppy drive bays on right
        for d_i in range(2):
            dx = cx0 + cw * (0.44 + d_i * 0.25)
            cr.rectangle(dx, cy0 + ch * 0.20, cw * 0.22, ch * 0.60)
            _fill_or_stroke(ink)
            if not wireframe:
                cr.rectangle(dx + cw * 0.03, cy0 + ch * 0.44, cw * 0.16, ch * 0.12)
                _cutout_fill()
        # Power indicator LED in accent
        cr.rectangle(cx0 + cw * 0.07, cy0 + ch * 0.14, cw * 0.08, ch * 0.16)
        _fill_or_stroke(acc)

        # Angled keyboard trapezoid at bottom
        cr.move_to(p + w * 0.16, p + w * 0.83)
        cr.line_to(p + w * 0.84, p + w * 0.83)
        cr.line_to(p + w * 0.94, p + w * 0.97)
        cr.line_to(p + w * 0.06, p + w * 0.97)
        cr.close_path()
        cr.set_source_rgb(*ink)
        cr.set_line_width(max(1.2, s * 0.034))
        cr.stroke()

    elif app_id == "repeater":
        # Classic 3.5-Inch Floppy Diskette + Replay Loop Arrow (3INCHDSK spirit)
        # Chamfered top-right corner shell
        cr.move_to(p + w * 0.08, p + w * 0.04)
        cr.line_to(p + w * 0.78, p + w * 0.04)
        cr.line_to(p + w * 0.92, p + w * 0.18)
        cr.line_to(p + w * 0.92, p + w * 0.96)
        cr.line_to(p + w * 0.08, p + w * 0.96)
        cr.close_path()
        _fill_or_stroke(ink)

        # Sliding shutter window at top
        cr.rectangle(p + w * 0.24, p + w * 0.04, w * 0.44, w * 0.34)
        _cutout_fill() if not wireframe else _fill_or_stroke(mid)
        cr.rectangle(p + w * 0.50, p + w * 0.10, w * 0.11, w * 0.22)
        _fill_or_stroke(ink)

        # Bottom label card + accent replay loop arrow
        cr.rectangle(p + w * 0.19, p + w * 0.48, w * 0.62, w * 0.44)
        _cutout_fill() if not wireframe else _fill_or_stroke(mid)
        cr.set_source_rgb(*acc)
        cr.set_line_width(max(1.5, s * 0.046))
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        rr = w * 0.14
        rcy = p + w * 0.70
        cr.arc(cx, rcy, rr, 0.35, 2 * math.pi - 0.55)
        cr.stroke()
        ax = cx + rr * math.cos(-0.55)
        ay = rcy + rr * math.sin(-0.55)
        cr.move_to(ax - w * 0.08, ay - w * 0.02)
        cr.line_to(ax + w * 0.03, ay + w * 0.02)
        cr.line_to(ax - w * 0.01, ay + w * 0.11)
        cr.stroke()

    elif app_id == "fuzzer":
        # High-Voltage Spark Plug & Electric Probe Burst (SPARKPLG + STAR1 spirit)
        # Top terminal stud
        cr.rectangle(cx - w * 0.07, p + w * 0.02, w * 0.14, w * 0.12)
        _fill_or_stroke(ink)
        # Ribbed ceramic insulator
        cr.rectangle(cx - w * 0.15, p + w * 0.14, w * 0.30, w * 0.26)
        _fill_or_stroke(ink)
        if not wireframe:
            for ry in (0.21, 0.29, 0.35):
                cr.move_to(cx - w * 0.16, p + w * ry)
                cr.line_to(cx + w * 0.16, p + w * ry)
            _cutout_stroke(max(0.9, s * 0.024))
        # Wide hex nut collar
        cr.rectangle(cx - w * 0.26, p + w * 0.42, w * 0.52, w * 0.14)
        _fill_or_stroke(ink)
        # Threaded lower shaft
        cr.rectangle(cx - w * 0.16, p + w * 0.58, w * 0.32, w * 0.16)
        _fill_or_stroke(ink)
        # Electric probe spark burst in accent at tip
        sy = p + w * 0.86
        cr.set_source_rgb(*acc)
        cr.set_line_width(max(1.5, s * 0.048))
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        for ang in (-0.35, 0.35, math.pi - 0.35, math.pi + 0.35, math.pi * 0.5):
            r0 = w * 0.05
            r1 = w * 0.22 if abs(ang - math.pi * 0.5) > 0.2 else w * 0.14
            cr.move_to(cx + math.cos(ang) * r0, sy + math.sin(ang) * r0)
            cr.line_to(cx + math.cos(ang) * r1, sy + math.sin(ang) * r1)
        cr.stroke()
        cr.arc(cx, sy, max(1.8, w * 0.06), 0, 2 * math.pi)
        _fill_or_stroke(acc)

    elif app_id == "settings":
        # Bold Classic Double-Ended Mechanic's Wrench (WRENCH architectural spirit)
        cr.save()
        cr.translate(cx, cy)
        cr.rotate(-math.pi * 0.22)
        # Central shaft
        cr.rectangle(-w * 0.095, -w * 0.34, w * 0.19, w * 0.68)
        _fill_or_stroke(ink)
        # Top and bottom jaw collars with open U-notches
        for sign in (-1.0, 1.0):
            jy = sign * w * 0.34
            cr.arc(0.0, jy, w * 0.21, 0, 2 * math.pi)
            _fill_or_stroke(ink)
            # U-notch cutout
            cr.rectangle(-w * 0.085, jy + (0.0 if sign > 0 else -w * 0.24), w * 0.17, w * 0.24)
            if not wireframe:
                _cutout_fill()
            else:
                cr.set_source_rgb(*colors["plate"])
                cr.fill()
        # Accent recessed channel down shaft
        cr.rectangle(-w * 0.032, -w * 0.20, w * 0.064, w * 0.40)
        _fill_or_stroke(acc)
        cr.restore()

    elif app_id == "settings:dock":
        # Chamfered Frame (BORDR10 spirit) + Centered 3-Bar GEM Top Bar Mark
        _chamfered_rect(cr, p + w * 0.04, p + w * 0.08, w * 0.92, w * 0.84, w * 0.12)
        cr.set_source_rgb(*ink)
        cr.set_line_width(max(1.5, s * 0.046))
        cr.stroke()
        # Top bar divider line
        cr.set_line_width(thin)
        cr.move_to(p + w * 0.06, p + w * 0.34)
        cr.line_to(p + w * 0.94, p + w * 0.34)
        cr.stroke()
        # Iconic Blue / Black / Pink 3-bar mark centered on Top Bar
        bw, bh, bgap = w * 0.075, w * 0.16, w * 0.045
        bx0 = cx - (3 * bw + 2 * bgap) * 0.5
        by0 = p + w * 0.13
        for idx, col in enumerate(((0.23, 0.51, 0.96), ink, (0.93, 0.28, 0.60))):
            cr.set_source_rgb(*col)
            cr.rectangle(bx0 + idx * (bw + bgap), by0, bw, bh)
            cr.fill()
        # Two tiny Canvas app squares below
        for ix in (p + w * 0.20, p + w * 0.44):
            cr.rectangle(ix, p + w * 0.48, w * 0.16, w * 0.16)
            _fill_or_stroke(mid)

    elif app_id == "settings:layout":
        # Architectural Split Drafting Frame (BORDR13 spirit)
        cr.set_source_rgb(*ink)
        cr.set_line_width(max(1.6, s * 0.048))
        cr.rectangle(p + w * 0.04, p + w * 0.08, w * 0.92, w * 0.84)
        cr.stroke()
        # Vertical pane divider
        div_x = p + w * 0.44
        cr.move_to(div_x, p + w * 0.08)
        cr.line_to(div_x, p + w * 0.92)
        cr.stroke()
        # Highlighted right workbench pane + corner pip
        cr.rectangle(div_x + w * 0.08, p + w * 0.20, w * 0.36, w * 0.60)
        _fill_or_stroke(acc)
        # Left CLI lines
        cr.set_source_rgb(*mid)
        cr.set_line_width(max(1.1, s * 0.030))
        for ry in (0.28, 0.44, 0.60):
            cr.move_to(p + w * 0.14, p + w * ry)
            cr.line_to(div_x - w * 0.08, p + w * ry)
        cr.stroke()

    elif app_id == "settings:sessions":
        # Isometric 2-Drawer Steel Filing Cabinet (FILECAB architectural spirit)
        # Front cabinet face
        fx, fy, fw, fh = p + w * 0.12, p + w * 0.18, w * 0.54, w * 0.78
        cr.set_source_rgb(*ink)
        cr.set_line_width(max(1.4, s * 0.042))
        cr.rectangle(fx, fy, fw, fh)
        cr.stroke()
        # Top angled roof face
        cr.move_to(fx, fy)
        cr.line_to(fx + w * 0.22, p + w * 0.04)
        cr.line_to(fx + fw + w * 0.22, p + w * 0.04)
        cr.line_to(fx + fw, fy)
        cr.close_path()
        cr.stroke()
        # Shaded right side face
        cr.move_to(fx + fw, fy)
        cr.line_to(fx + fw + w * 0.22, p + w * 0.04)
        cr.line_to(fx + fw + w * 0.22, p + w * 0.80)
        cr.line_to(fx + fw, fy + fh)
        cr.close_path()
        _fill_or_stroke(ink)
        # Two drawers (top drawer pulled forward in accent)
        cr.rectangle(fx + w * 0.06, fy + fh * 0.10, fw - w * 0.12, fh * 0.34)
        _fill_or_stroke(acc)
        cr.rectangle(fx + w * 0.16, fy + fh * 0.22, fw * 0.40, fh * 0.07)
        _cutout_fill() if not wireframe else _fill_or_stroke(ink)
        cr.set_source_rgb(*ink)
        cr.set_line_width(thin)
        cr.rectangle(fx + w * 0.06, fy + fh * 0.54, fw - w * 0.12, fh * 0.34)
        cr.stroke()
        cr.rectangle(fx + w * 0.16, fy + fh * 0.68, fw * 0.40, fh * 0.07)
        _fill_or_stroke(ink)

    elif app_id == "settings:models":
        # Classic Retro Pushbutton Communications Desk Phone / Modem Relay (TELPHONE spirit)
        # Handset across top
        cr.set_source_rgb(*ink)
        cr.set_line_width(max(2.6, w * 0.14))
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.move_to(p + w * 0.14, p + w * 0.24)
        cr.curve_to(cx - w * 0.16, p + w * 0.08, cx + w * 0.16, p + w * 0.08, p + w * 0.86, p + w * 0.24)
        cr.stroke()
        # Trapezoidal desk body
        cr.move_to(p + w * 0.22, p + w * 0.38)
        cr.line_to(p + w * 0.78, p + w * 0.38)
        cr.line_to(p + w * 0.90, p + w * 0.92)
        cr.line_to(p + w * 0.10, p + w * 0.92)
        cr.close_path()
        _fill_or_stroke(ink)
        # 3x3 pushbutton dial keypad cutout
        for r_i in range(3):
            for c_i in range(3):
                kx = cx - w * 0.17 + c_i * (w * 0.13)
                ky = p + w * 0.48 + r_i * (w * 0.12)
                cr.rectangle(kx, ky, w * 0.08, w * 0.07)
                if r_i == 1 and c_i == 1:
                    cr.set_source_rgb(*acc)
                    cr.fill()
                elif wireframe:
                    cr.set_source_rgb(*ink)
                    cr.fill()
                else:
                    _cutout_fill()

    elif app_id == "settings:safety":
        # Classical Courthouse Pediment & Columns (COURTHSE architectural spirit = Constitutional Guardrails)
        # Triangular pediment roof
        cr.move_to(cx, p + w * 0.06)
        cr.line_to(p + w * 0.94, p + w * 0.32)
        cr.line_to(p + w * 0.06, p + w * 0.32)
        cr.close_path()
        _fill_or_stroke(ink)
        # Accent emblem dot in pediment
        cr.arc(cx, p + w * 0.22, max(1.6, w * 0.05), 0, 2 * math.pi)
        _fill_or_stroke(acc)
        # Four classical vertical columns
        for c_i in range(4):
            col_x = p + w * (0.14 + c_i * 0.215)
            cr.rectangle(col_x, p + w * 0.36, w * 0.09, w * 0.44)
            _fill_or_stroke(ink)
        # Center sanctuary accent seal
        cr.rectangle(cx - w * 0.075, p + w * 0.50, w * 0.15, w * 0.30)
        _fill_or_stroke(acc)
        # Stepped stone base
        cr.rectangle(p + w * 0.08, p + w * 0.80, w * 0.84, w * 0.07)
        _fill_or_stroke(ink)
        cr.rectangle(p + w * 0.02, p + w * 0.88, w * 0.96, w * 0.08)
        _fill_or_stroke(ink)

    elif app_id in ("terminal", "settings:terminal"):
        # Chunky 1987 CRT Terminal Monitor with Crisp `>_` Prompt
        _rounded_rect(cr, p + w * 0.04, p + w * 0.08, w * 0.92, w * 0.74, w * 0.08)
        _fill_or_stroke(ink)
        cr.rectangle(p + w * 0.14, p + w * 0.18, w * 0.72, w * 0.54)
        if not wireframe:
            _cutout_fill()
        else:
            cr.set_source_rgb(*colors["plate"])
            cr.fill()
        # Prompt chevron `>` and underscore `_`
        cr.set_source_rgb(*acc)
        cr.set_line_width(max(1.5, s * 0.048))
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.set_line_join(cairo.LINE_JOIN_ROUND)
        cr.move_to(p + w * 0.24, p + w * 0.34)
        cr.line_to(p + w * 0.42, p + w * 0.45)
        cr.line_to(p + w * 0.24, p + w * 0.56)
        cr.move_to(p + w * 0.50, p + w * 0.56)
        cr.line_to(p + w * 0.72, p + w * 0.56)
        cr.stroke()
        # Monitor stand neck & base
        cr.rectangle(cx - w * 0.12, p + w * 0.82, w * 0.24, w * 0.07)
        _fill_or_stroke(ink)
        cr.rectangle(cx - w * 0.28, p + w * 0.89, w * 0.56, w * 0.07)
        _fill_or_stroke(ink)

    elif app_id == "antigravity":
        # Google Antigravity: stylized geometric A-chevron lifting above orbital horizon
        cr.set_line_width(max(1.8, s * 0.058))
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.set_line_join(cairo.LINE_JOIN_ROUND)
        cr.set_source_rgb(*ink)
        cr.move_to(p + w * 0.16, p + w * 0.84)
        cr.line_to(cx, p + w * 0.14)
        cr.line_to(p + w * 0.84, p + w * 0.84)
        cr.stroke()
        cr.set_source_rgb(*acc)
        cr.arc(cx, p + w * 0.54, w * 0.16, math.pi * 1.10, math.pi * 1.90)
        cr.stroke()
        cr.arc(cx, p + w * 0.62, max(1.6, w * 0.065), 0, 2 * math.pi)
        _fill_or_stroke(acc)

    elif app_id == "gemini":
        # 4-point hyperbolic star spark
        cr.move_to(cx, p + w * 0.06)
        cr.curve_to(cx, cy - w * 0.06, cx + w * 0.06, cy, p + w * 0.94, cy)
        cr.curve_to(cx + w * 0.06, cy, cx, cy + w * 0.06, cx, p + w * 0.94)
        cr.curve_to(cx, cy + w * 0.06, cx - w * 0.06, cy, p + w * 0.06, cy)
        cr.curve_to(cx - w * 0.06, cy, cx, cy - w * 0.06, cx, p + w * 0.06)
        cr.close_path()
        _fill_or_stroke(acc)
        cr.arc(cx, cy, w * 0.10, 0, 2 * math.pi)
        _fill_or_stroke(ink)

    elif app_id == "youtube":
        # Rounded video screen frame with crisp centered play triangle
        _rounded_rect(cr, p + w * 0.06, p + w * 0.18, w * 0.88, w * 0.64, w * 0.16)
        _fill_or_stroke(acc)
        cr.move_to(p + w * 0.40, p + w * 0.34)
        cr.line_to(p + w * 0.40, p + w * 0.66)
        cr.line_to(p + w * 0.68, cy)
        cr.close_path()
        if not wireframe:
            _cutout_fill()
        else:
            _fill_or_stroke(ink)

    elif app_id == "google_play":
        # Faceted play prism with internal diagonal cuts
        cr.move_to(p + w * 0.18, p + w * 0.12)
        cr.line_to(p + w * 0.86, cy)
        cr.line_to(p + w * 0.18, p + w * 0.88)
        cr.close_path()
        _fill_or_stroke(ink)
        cr.set_source_rgb(*acc)
        cr.set_line_width(max(1.4, s * 0.044))
        cr.move_to(p + w * 0.22, p + w * 0.18)
        cr.line_to(p + w * 0.64, p + w * 0.62)
        cr.move_to(p + w * 0.22, p + w * 0.82)
        cr.line_to(p + w * 0.64, p + w * 0.38)
        cr.stroke()

    elif app_id == "claude":
        # Radial 8-ray starburst sun emblem
        cr.set_line_width(max(1.8, s * 0.056))
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        for k in range(8):
            ang = k * (math.pi / 4.0)
            r0 = w * 0.12
            r1 = w * (0.44 if k % 2 == 0 else 0.34)
            cr.set_source_rgb(*(acc if k % 2 == 0 else ink))
            cr.move_to(cx + math.cos(ang) * r0, cy + math.sin(ang) * r0)
            cr.line_to(cx + math.cos(ang) * r1, cy + math.sin(ang) * r1)
            cr.stroke()
        cr.arc(cx, cy, w * 0.10, 0, 2 * math.pi)
        _fill_or_stroke(acc)

    elif app_id == "codex":
        # Hexagonal interlocking code knot + inner terminal brackets
        cr.set_line_width(max(1.5, s * 0.046))
        cr.set_source_rgb(*ink)
        for k in range(6):
            ang = -math.pi * 0.5 + k * (math.pi / 3.0)
            x0 = cx + math.cos(ang) * w * 0.42
            y0 = cy + math.sin(ang) * w * 0.42
            if k == 0:
                cr.move_to(x0, y0)
            else:
                cr.line_to(x0, y0)
        cr.close_path()
        cr.stroke()
        cr.set_source_rgb(*acc)
        cr.move_to(cx - w * 0.16, cy - w * 0.12)
        cr.line_to(cx - w * 0.28, cy)
        cr.line_to(cx - w * 0.16, cy + w * 0.12)
        cr.move_to(cx + w * 0.16, cy - w * 0.12)
        cr.line_to(cx + w * 0.28, cy)
        cr.line_to(cx + w * 0.16, cy + w * 0.12)
        cr.stroke()

    elif app_id == "perplexity":
        # Architectural prism cube / faceted search crystal
        cr.set_line_width(max(1.4, s * 0.042))
        cr.set_source_rgb(*ink)
        cr.rectangle(p + w * 0.18, p + w * 0.18, w * 0.64, w * 0.64)
        cr.stroke()
        cr.set_source_rgb(*acc)
        cr.move_to(cx, p + w * 0.08)
        cr.line_to(cx, p + w * 0.92)
        cr.move_to(p + w * 0.18, p + w * 0.18)
        cr.line_to(p + w * 0.82, p + w * 0.82)
        cr.move_to(p + w * 0.82, p + w * 0.18)
        cr.line_to(p + w * 0.18, p + w * 0.82)
        cr.stroke()

    elif app_id == "grok":
        # Slashed orbital ring emblem
        cr.set_line_width(max(1.8, s * 0.056))
        cr.set_source_rgb(*ink)
        cr.arc(cx, cy, w * 0.34, 0.35, 2.0 * math.pi - 0.35)
        cr.stroke()
        cr.set_source_rgb(*acc)
        cr.move_to(p + w * 0.16, p + w * 0.84)
        cr.line_to(p + w * 0.84, p + w * 0.16)
        cr.stroke()

    elif app_id == "copilot":
        # Dual interlocking curved ribbon wings
        cr.set_line_width(max(1.6, s * 0.050))
        cr.set_source_rgb(*acc)
        _rounded_rect(cr, p + w * 0.10, p + w * 0.22, w * 0.44, w * 0.56, w * 0.18)
        cr.stroke()
        cr.set_source_rgb(*ink)
        _rounded_rect(cr, p + w * 0.46, p + w * 0.22, w * 0.44, w * 0.56, w * 0.18)
        cr.stroke()
        cr.arc(cx, cy, w * 0.09, 0, 2 * math.pi)
        _fill_or_stroke(acc)

    elif app_id == "amazon":
        # Bold shipping parcel box + curved smile arrow beneath
        cr.set_line_width(max(1.4, s * 0.044))
        cr.set_source_rgb(*ink)
        cr.rectangle(p + w * 0.20, p + w * 0.14, w * 0.60, w * 0.44)
        cr.stroke()
        cr.move_to(cx, p + w * 0.14)
        cr.line_to(cx, p + w * 0.36)
        cr.stroke()
        cr.set_source_rgb(*acc)
        cr.set_line_width(max(1.8, s * 0.056))
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.move_to(p + w * 0.16, p + w * 0.72)
        cr.curve_to(cx - w * 0.10, p + w * 0.90, cx + w * 0.18, p + w * 0.90, p + w * 0.84, p + w * 0.70)
        cr.stroke()

    elif app_id == "safeconvert":
        # Discreet neutral calculator/unit converter grid
        _rounded_rect(cr, p + w * 0.14, p + w * 0.08, w * 0.72, w * 0.84, w * 0.12)
        cr.set_source_rgb(*ink)
        cr.set_line_width(max(1.4, s * 0.042))
        cr.stroke()
        cr.rectangle(p + w * 0.22, p + w * 0.16, w * 0.56, w * 0.20)
        _fill_or_stroke(mid)
        for ri in range(3):
            for ci in range(3):
                cr.rectangle(p + w * (0.24 + ci * 0.19), p + w * (0.44 + ri * 0.14), w * 0.13, w * 0.09)
                _fill_or_stroke(ink)

    elif app_id == "ablation":
        # Blue/Pink terminal frame with high-contrast prompt
        _rounded_rect(cr, p + w * 0.08, p + w * 0.10, w * 0.84, w * 0.80, w * 0.14)
        cr.set_source_rgb(*ink)
        cr.set_line_width(max(1.5, s * 0.045))
        cr.stroke()
        cr.set_source_rgb(*acc)
        cr.set_line_width(max(1.8, s * 0.056))
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.move_to(p + w * 0.24, p + w * 0.36)
        cr.line_to(p + w * 0.44, p + w * 0.52)
        cr.line_to(p + w * 0.24, p + w * 0.68)
        cr.move_to(p + w * 0.52, p + w * 0.68)
        cr.line_to(p + w * 0.76, p + w * 0.68)
        cr.stroke()

    elif app_id == "everyome":
        # Concentric open-arc multi-omics rings (Everyome motif)
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        for ri, (rad, a0, a1, col) in enumerate((
            (w * 0.40, -0.45, math.pi + 0.45, acc),
            (w * 0.28, -0.15, math.pi + 0.75, ink),
            (w * 0.16, 0.35, math.pi + 1.15, mid),
        )):
            cr.set_line_width(max(1.6, s * 0.052))
            cr.set_source_rgb(*col)
            cr.arc(cx, cy, rad, a0, a1)
            cr.stroke()

    elif app_id == "files":
        # Clean GEM folder silhouette
        cr.new_path()
        cr.move_to(p + w * 0.06, p + w * 0.22)
        cr.line_to(p + w * 0.38, p + w * 0.22)
        cr.line_to(p + w * 0.48, p + w * 0.33)
        cr.line_to(p + w * 0.94, p + w * 0.33)
        cr.line_to(p + w * 0.94, p + w * 0.84)
        cr.line_to(p + w * 0.06, p + w * 0.84)
        cr.close_path()
        cr.set_source_rgb(*acc)
        cr.fill_preserve()
        cr.set_source_rgb(*ink)
        cr.set_line_width(max(1.2, s * 0.036))
        cr.stroke()

    elif app_id == "clock":
        cr.set_source_rgb(*ink)
        cr.set_line_width(max(1.6, s * 0.048))
        cr.arc(cx, cy, w * 0.42, 0, math.tau)
        cr.stroke()
        cr.set_source_rgb(*acc)
        cr.move_to(cx, cy)
        cr.line_to(cx, cy - w * 0.26)
        cr.move_to(cx, cy)
        cr.line_to(cx + w * 0.20, cy + w * 0.08)
        cr.stroke()

    elif app_id == "calendar":
        cr.set_source_rgb(*ink)
        cr.set_line_width(max(1.4, s * 0.042))
        cr.rectangle(p + w * 0.08, p + w * 0.16, w * 0.84, w * 0.74)
        cr.stroke()
        cr.set_source_rgb(*acc)
        cr.rectangle(p + w * 0.08, p + w * 0.16, w * 0.84, w * 0.20)
        cr.fill()
        cr.set_source_rgb(*ink)
        for rr in range(2):
            for cc in range(3):
                cr.rectangle(p + w * (0.20 + cc * 0.22), p + w * (0.46 + rr * 0.20), w * 0.14, w * 0.12)
                cr.fill()

    elif app_id in ("excel", "libreoffice"):
        cr.set_source_rgb(*ink)
        cr.set_line_width(max(1.4, s * 0.042))
        cr.rectangle(p + w * 0.10, p + w * 0.12, w * 0.80, w * 0.76)
        cr.stroke()
        cr.set_source_rgb(*acc)
        for k in (0.36, 0.62):
            cr.move_to(p + w * 0.10, p + w * k)
            cr.line_to(p + w * 0.90, p + w * k)
            cr.move_to(p + w * k, p + w * 0.12)
            cr.line_to(p + w * k, p + w * 0.88)
        cr.stroke()

    elif app_id in ("os_apps", "software_center", "app_store"):
        # 3x3 application store grid
        for rr in range(3):
            for cc in range(3):
                cr.set_source_rgb(*(acc if (rr + cc) % 2 == 0 else ink))
                cr.rectangle(p + w * (0.14 + cc * 0.26), p + w * (0.14 + rr * 0.26), w * 0.18, w * 0.18)
                cr.fill()

    elif app_id in ("apple_app_store", "graphene_app_store"):
        # Storefront A-frame / Hexagonal verification emblem
        cr.set_line_width(max(1.6, s * 0.050))
        cr.set_source_rgb(*acc)
        if app_id == "apple_app_store":
            cr.move_to(cx, p + w * 0.14)
            cr.line_to(p + w * 0.20, p + w * 0.84)
            cr.move_to(cx, p + w * 0.14)
            cr.line_to(p + w * 0.80, p + w * 0.84)
            cr.move_to(p + w * 0.26, p + w * 0.62)
            cr.line_to(p + w * 0.74, p + w * 0.62)
            cr.stroke()
        else:
            # GrapheneOS hexagonal carbon ring lattice
            for k in range(6):
                a = (k / 6.0) * math.tau - math.pi / 2.0
                px_k = cx + math.cos(a) * w * 0.36
                py_k = cy + math.sin(a) * w * 0.36
                if k == 0:
                    cr.move_to(px_k, py_k)
                else:
                    cr.line_to(px_k, py_k)
            cr.close_path()
            cr.stroke()
            cr.set_source_rgb(*ink)
            cr.arc(cx, cy, w * 0.12, 0, math.tau)
            cr.fill()

    elif app_id in ("tiktok", "x_com", "instagram", "doordash", "ebay"):
        cr.set_line_width(max(1.7, s * 0.052))
        if app_id == "x_com":
            cr.set_source_rgb(*ink)
            cr.move_to(p + w * 0.20, p + w * 0.18)
            cr.line_to(p + w * 0.80, p + w * 0.82)
            cr.move_to(p + w * 0.80, p + w * 0.18)
            cr.line_to(p + w * 0.20, p + w * 0.82)
            cr.stroke()
        elif app_id == "tiktok":
            cr.set_source_rgb(*acc)
            cr.move_to(cx + w * 0.08, p + w * 0.16)
            cr.line_to(cx + w * 0.08, p + w * 0.68)
            cr.stroke()
            cr.arc(cx - w * 0.08, p + w * 0.68, w * 0.16, 0, math.tau)
            cr.stroke()
            cr.set_source_rgb(*ink)
            cr.arc(cx + w * 0.24, p + w * 0.30, w * 0.16, math.pi * 0.5, math.pi)
            cr.stroke()
        elif app_id == "instagram":
            cr.set_source_rgb(*acc)
            _rounded_rect(cr, p + w * 0.14, p + w * 0.14, w * 0.72, w * 0.72, w * 0.18)
            cr.stroke()
            cr.set_source_rgb(*ink)
            cr.arc(cx, cy, w * 0.17, 0, math.tau)
            cr.stroke()
            cr.arc(p + w * 0.70, p + w * 0.30, w * 0.05, 0, math.tau)
            cr.fill()
        elif app_id == "doordash":
            cr.set_source_rgb(*acc)
            cr.move_to(p + w * 0.14, cy)
            cr.curve_to(p + w * 0.30, p + w * 0.22, p + w * 0.84, p + w * 0.22, p + w * 0.84, cy)
            cr.curve_to(p + w * 0.84, p + w * 0.74, p + w * 0.42, p + w * 0.72, p + w * 0.32, cy + w * 0.04)
            cr.stroke()
        else:  # ebay
            cr.set_source_rgb(*acc)
            cr.rectangle(p + w * 0.14, p + w * 0.30, w * 0.72, w * 0.52)
            cr.stroke()
            cr.set_source_rgb(*ink)
            cr.arc(cx, p + w * 0.30, w * 0.18, math.pi, 0)
            cr.stroke()

    elif app_id == "white_house":
        # Classical pediment + 4 portico columns
        cr.set_line_width(max(1.4, s * 0.042))
        cr.set_source_rgb(*ink)
        cr.move_to(p + w * 0.12, p + w * 0.38)
        cr.line_to(cx, p + w * 0.14)
        cr.line_to(p + w * 0.88, p + w * 0.38)
        cr.close_path()
        cr.stroke()
        cr.set_source_rgb(*acc)
        for cfrac in (0.24, 0.41, 0.59, 0.76):
            cr.move_to(p + w * cfrac, p + w * 0.42)
            cr.line_to(p + w * cfrac, p + w * 0.78)
        cr.stroke()
        cr.set_source_rgb(*ink)
        cr.move_to(p + w * 0.10, p + w * 0.82)
        cr.line_to(p + w * 0.90, p + w * 0.82)
        cr.stroke()

    elif app_id == "profiles":
        # Team user profiles + shield crest
        cr.set_line_width(max(1.5, s * 0.046))
        cr.set_source_rgb(*acc)
        cr.arc(cx, p + w * 0.34, w * 0.16, 0, math.tau)
        cr.stroke()
        cr.set_source_rgb(*ink)
        cr.arc(cx, p + w * 0.86, w * 0.30, math.pi * 1.12, math.pi * 1.88)
        cr.stroke()

    elif app_id == "oreilly_learn":
        # Official GEM O'Reilly Dojo emblem: bold O ring + pink Dojo spark + blue Folio bookmark bar
        cr.set_line_width(max(2.0, s * 0.088))
        cr.set_source_rgb(*ink)
        cr.arc(cx, cy + w * 0.03, w * 0.27, 0, math.tau)
        cr.stroke()
        # Pink Dojo spark at upper-right shoulder
        cr.set_source_rgb(*acc)
        cr.arc(cx + w * 0.22, cy - w * 0.21, max(1.6, w * 0.065), 0, math.tau)
        cr.fill()
        # Blue Folio bookmark core inside the O
        cr.set_source_rgb(0.23, 0.51, 0.96)
        _rounded_rect(cr, cx - w * 0.11, cy - w * 0.03, w * 0.22, w * 0.12, max(1.0, s * 0.03))
        cr.fill()

    elif app_id == "gutenberg_library":
        # Open book + Lume voice waves + Zoe apex star
        cr.set_line_width(max(1.6, s * 0.052))
        cr.set_source_rgb(*ink)
        cr.move_to(cx, p + w * 0.80)
        cr.line_to(p + w * 0.16, p + w * 0.72)
        cr.line_to(p + w * 0.18, p + w * 0.36)
        cr.line_to(cx, p + w * 0.44)
        cr.line_to(p + w * 0.82, p + w * 0.36)
        cr.line_to(p + w * 0.84, p + w * 0.72)
        cr.close_path()
        cr.stroke()
        cr.move_to(cx, p + w * 0.44)
        cr.line_to(cx, p + w * 0.80)
        cr.stroke()
        cr.set_source_rgb(*acc)
        cr.arc(cx, p + w * 0.40, w * 0.15, -math.pi * 0.78, -math.pi * 0.22)
        cr.stroke()
        cr.arc(cx, p + w * 0.16, max(1.5, w * 0.055), 0, math.tau)
        cr.fill()

    elif app_id == "ibm":
        # Crisp 8-bar IBM optical horizontal stripes
        bar_h = max(1.1, w * 0.048)
        cr.set_source_rgb(*acc)
        for idx in range(8):
            by = p + w * (0.14 + idx * 0.095)
            is_cap = idx in (0, 1, 6, 7)
            is_mid = idx in (3, 4)
            # I
            if is_cap:
                cr.rectangle(p + w * 0.10, by, w * 0.18, bar_h)
            else:
                cr.rectangle(p + w * 0.15, by, w * 0.08, bar_h)
            # B
            if is_cap or is_mid:
                cr.rectangle(p + w * 0.34, by, w * 0.25, bar_h)
            else:
                cr.rectangle(p + w * 0.34, by, w * 0.08, bar_h)
                cr.rectangle(p + w * 0.52, by, w * 0.08, bar_h)
            # M
            if idx == 2:
                cr.rectangle(p + w * 0.66, by, w * 0.26, bar_h)
            elif idx in (3, 4):
                cr.rectangle(p + w * 0.66, by, w * 0.07, bar_h)
                cr.rectangle(p + w * 0.76, by, w * 0.06, bar_h)
                cr.rectangle(p + w * 0.85, by, w * 0.07, bar_h)
            else:
                cr.rectangle(p + w * 0.66, by, w * 0.08, bar_h)
                cr.rectangle(p + w * 0.84, by, w * 0.08, bar_h)
        cr.fill()

    elif app_id == "huggingface":
        # Geometric Hugging Face emblem (smiling ring + welcoming hands)
        cr.set_line_width(max(1.5, s * 0.046))
        cr.set_source_rgb(*acc)
        cr.arc(cx, p + w * 0.44, w * 0.28, 0, math.tau)
        cr.stroke()
        cr.set_source_rgb(*ink)
        cr.arc(cx - w * 0.09, p + w * 0.39, w * 0.036, 0, math.tau)
        cr.fill()
        cr.arc(cx + w * 0.09, p + w * 0.39, w * 0.036, 0, math.tau)
        cr.fill()
        cr.arc(cx, p + w * 0.45, w * 0.12, math.pi * 0.18, math.pi * 0.82)
        cr.stroke()
        # Left & right welcoming hands arcs below ring
        cr.set_source_rgb(*acc)
        cr.arc(p + w * 0.24, p + w * 0.74, w * 0.13, -math.pi * 0.75, math.pi * 0.25)
        cr.stroke()
        cr.arc(p + w * 0.76, p + w * 0.74, w * 0.13, math.pi * 0.75, math.pi * 1.75)
        cr.stroke()

    elif app_id == "github":
        # Geometric GitHub branch & commit-node crest inside outer ring
        cr.set_line_width(max(1.5, s * 0.046))
        cr.set_source_rgb(*ink)
        cr.arc(cx, cy, w * 0.38, 0, math.tau)
        cr.stroke()
        cr.set_source_rgb(*acc)
        # Main vertical trunk + forked branch
        cr.move_to(cx - w * 0.11, p + w * 0.30)
        cr.line_to(cx - w * 0.11, p + w * 0.70)
        cr.move_to(cx - w * 0.11, p + w * 0.52)
        cr.curve_to(cx - w * 0.11, p + w * 0.42, cx + w * 0.12, p + w * 0.48, cx + w * 0.12, p + w * 0.36)
        cr.stroke()
        cr.set_source_rgb(*ink)
        for nx, ny in (
            (cx - w * 0.11, p + w * 0.30),
            (cx - w * 0.11, p + w * 0.70),
            (cx + w * 0.12, p + w * 0.36),
        ):
            cr.arc(nx, ny, w * 0.062, 0, math.tau)
            cr.fill()

    elif app_id == "model_safety":
        # Security shield + verified check emblem for downloaded model vetting
        cr.set_line_width(max(1.5, s * 0.046))
        cr.set_source_rgb(*ink)
        cr.move_to(cx, p + w * 0.12)
        cr.line_to(p + w * 0.84, p + w * 0.24)
        cr.line_to(p + w * 0.84, p + w * 0.54)
        cr.curve_to(p + w * 0.84, p + w * 0.76, cx + w * 0.14, p + w * 0.84, cx, p + w * 0.90)
        cr.curve_to(cx - w * 0.14, p + w * 0.84, p + w * 0.16, p + w * 0.76, p + w * 0.16, p + w * 0.54)
        cr.line_to(p + w * 0.16, p + w * 0.24)
        cr.close_path()
        cr.stroke()
        cr.set_source_rgb(*acc)
        cr.move_to(p + w * 0.34, p + w * 0.52)
        cr.line_to(cx - w * 0.02, p + w * 0.66)
        cr.line_to(p + w * 0.68, p + w * 0.38)
        cr.stroke()

    elif app_id == "cerotto":
        # Cerotto Security & Forensics: forensic inspection lens + timeline crossbar & seal pulse
        cr.set_line_width(max(1.5, s * 0.048))
        cr.set_source_rgb(*ink)
        cr.arc(cx - w * 0.07, cy - w * 0.07, w * 0.28, 0, math.tau)
        cr.stroke()
        cr.move_to(cx + w * 0.14, cy + w * 0.14)
        cr.line_to(p + w * 0.86, p + w * 0.86)
        cr.stroke()
        cr.set_source_rgb(*acc)
        cr.move_to(cx - w * 0.24, cy - w * 0.07)
        cr.line_to(cx - w * 0.12, cy - w * 0.07)
        cr.line_to(cx - w * 0.06, cy - w * 0.20)
        cr.line_to(cx + w * 0.01, cy + w * 0.05)
        cr.line_to(cx + w * 0.08, cy - w * 0.07)
        cr.stroke()

    elif app_id == "pala":
        # PALA Deleted-File Recovery: segmented storage platter + upward rescue chevron
        cr.set_line_width(max(1.5, s * 0.046))
        cr.set_source_rgb(*ink)
        cr.rectangle(p + w * 0.14, p + w * 0.56, w * 0.72, w * 0.28)
        cr.stroke()
        cr.move_to(p + w * 0.24, p + w * 0.70)
        cr.line_to(p + w * 0.56, p + w * 0.70)
        cr.stroke()
        cr.set_source_rgb(*acc)
        cr.move_to(cx, p + w * 0.52)
        cr.line_to(cx, p + w * 0.16)
        cr.move_to(cx - w * 0.18, p + w * 0.34)
        cr.line_to(cx, p + w * 0.15)
        cr.line_to(cx + w * 0.18, p + w * 0.34)
        cr.stroke()

    elif app_id == "x_academy_xpert":
        # X Academy Xpert: bold geometric X + scholar cap diamond accent
        cr.set_line_width(max(1.6, s * 0.052))
        cr.set_source_rgb(*ink)
        cr.move_to(p + w * 0.22, p + w * 0.32)
        cr.line_to(p + w * 0.78, p + w * 0.86)
        cr.move_to(p + w * 0.78, p + w * 0.32)
        cr.line_to(p + w * 0.22, p + w * 0.86)
        cr.stroke()
        # Scholar cap diamond crest above X
        cr.set_source_rgb(*acc)
        cr.move_to(cx, p + w * 0.08)
        cr.line_to(p + w * 0.80, p + w * 0.22)
        cr.line_to(cx, p + w * 0.35)
        cr.line_to(p + w * 0.20, p + w * 0.22)
        cr.close_path()
        cr.fill()
        cr.set_line_width(max(1.2, s * 0.036))
        cr.move_to(p + w * 0.80, p + w * 0.22)
        cr.line_to(p + w * 0.84, p + w * 0.42)
        cr.stroke()

    elif app_id == "all_religious_texts":
        # All Religious Texts: universal open sacred codex + radiant star/arc crest
        cr.set_line_width(max(1.5, s * 0.048))
        cr.set_source_rgb(*ink)
        # Left open page
        cr.move_to(cx, p + w * 0.42)
        cr.curve_to(cx - w * 0.14, p + w * 0.35, p + w * 0.24, p + w * 0.36, p + w * 0.14, p + w * 0.42)
        cr.line_to(p + w * 0.14, p + w * 0.82)
        cr.curve_to(p + w * 0.26, p + w * 0.76, cx - w * 0.14, p + w * 0.76, cx, p + w * 0.84)
        # Right open page
        cr.curve_to(cx + w * 0.14, p + w * 0.76, p + w * 0.74, p + w * 0.76, p + w * 0.86, p + w * 0.82)
        cr.line_to(p + w * 0.86, p + w * 0.42)
        cr.curve_to(p + w * 0.76, p + w * 0.36, cx + w * 0.14, p + w * 0.35, cx, p + w * 0.42)
        cr.stroke()
        # Center spine
        cr.move_to(cx, p + w * 0.42)
        cr.line_to(cx, p + w * 0.84)
        cr.stroke()
        # Subtle text ruling lines on both pages
        cr.set_line_width(max(1.0, s * 0.028))
        for ry in (0.54, 0.65):
            cr.move_to(p + w * 0.22, p + w * ry)
            cr.line_to(cx - w * 0.08, p + w * (ry - 0.02))
            cr.move_to(cx + w * 0.08, p + w * (ry - 0.02))
            cr.line_to(p + w * 0.78, p + w * ry)
        cr.stroke()
        # Radiant universal arc + central star above open spine
        cr.set_source_rgb(*acc)
        cr.set_line_width(max(1.4, s * 0.042))
        cr.arc(cx, p + w * 0.30, w * 0.16, math.pi * 1.12, math.pi * 1.88)
        cr.stroke()
        cr.arc(cx, p + w * 0.24, max(1.6, w * 0.055), 0, math.tau)
        cr.fill()

    elif app_id == "gem_sr71_flight":
        # Supersonic SR-71A delta planform + twin J58 nacelles
        cr.set_line_width(max(1.5, s * 0.046))
        cr.set_source_rgb(*ink)
        cr.move_to(cx, p + w * 0.10)
        cr.line_to(p + w * 0.86, p + w * 0.78)
        cr.line_to(cx, p + w * 0.68)
        cr.line_to(p + w * 0.14, p + w * 0.78)
        cr.close_path()
        cr.stroke()
        cr.set_source_rgb(*acc)
        cr.move_to(cx - w * 0.22, p + w * 0.56)
        cr.line_to(cx - w * 0.22, p + w * 0.84)
        cr.move_to(cx + w * 0.22, p + w * 0.56)
        cr.line_to(cx + w * 0.22, p + w * 0.84)
        cr.stroke()

    elif app_id == "universe_map":
        # Planetary ring + orbital star points
        cr.set_line_width(max(1.5, s * 0.046))
        cr.set_source_rgb(*ink)
        cr.arc(cx, cy, w * 0.20, 0, math.tau)
        cr.stroke()
        cr.set_source_rgb(*acc)
        cr.save()
        cr.translate(cx, cy)
        cr.rotate(-0.42)
        cr.scale(1.0, 0.36)
        cr.arc(0, 0, w * 0.42, 0, math.tau)
        cr.restore()
        cr.stroke()
        for sx, sy in ((0.22, 0.22), (0.80, 0.26), (0.76, 0.78)):
            cr.arc(p + w * sx, p + w * sy, max(1.4, w * 0.04), 0, math.tau)
            cr.fill()

    elif app_id in ("cern_hci", "cern_metacog"):
        # Concentric collider detector layers + dipole crosshairs
        cr.set_line_width(max(1.4, s * 0.044))
        cr.set_source_rgb(*ink)
        cr.arc(cx, cy, w * 0.38, 0, math.tau)
        cr.stroke()
        cr.set_source_rgb(*acc)
        cr.arc(cx, cy, w * 0.20, 0, math.tau)
        cr.stroke()
        cr.move_to(p + w * 0.14, cy)
        cr.line_to(p + w * 0.86, cy)
        cr.move_to(cx, p + w * 0.14)
        cr.line_to(cx, p + w * 0.86)
        cr.stroke()

    elif app_id == "gem_bio_helix":
        # Intertwined double-helix strands + base-pair rungs
        cr.set_line_width(max(1.5, s * 0.046))
        cr.set_source_rgb(*ink)
        cr.move_to(p + w * 0.28, p + w * 0.14)
        cr.curve_to(p + w * 0.76, p + w * 0.36, p + w * 0.24, p + w * 0.64, p + w * 0.72, p + w * 0.86)
        cr.stroke()
        cr.set_source_rgb(*acc)
        cr.move_to(p + w * 0.72, p + w * 0.14)
        cr.curve_to(p + w * 0.24, p + w * 0.36, p + w * 0.76, p + w * 0.64, p + w * 0.28, p + w * 0.86)
        cr.stroke()
        for ry in (0.28, 0.50, 0.72):
            cr.move_to(p + w * 0.34, p + w * ry)
            cr.line_to(p + w * 0.66, p + w * ry)
        cr.stroke()

    elif app_id in ("spectral", "gem_bandpass", "atau_proxy", "omr_suite", "fieldglass"):
        # Optical refraction prism + splitting spectral rays
        cr.set_line_width(max(1.5, s * 0.046))
        cr.set_source_rgb(*ink)
        cr.move_to(cx, p + w * 0.16)
        cr.line_to(p + w * 0.82, p + w * 0.80)
        cr.line_to(p + w * 0.18, p + w * 0.80)
        cr.close_path()
        cr.stroke()
        cr.set_source_rgb(*acc)
        cr.move_to(p + w * 0.08, cy + w * 0.02)
        cr.line_to(cx - w * 0.06, cy + w * 0.02)
        cr.move_to(cx + w * 0.08, cy - w * 0.04)
        cr.line_to(p + w * 0.90, cy - w * 0.16)
        cr.move_to(cx + w * 0.10, cy + w * 0.06)
        cr.line_to(p + w * 0.90, cy + w * 0.16)
        cr.stroke()

    elif app_id in ("aimap", "gem_bug_radar", "visorbishop", "visorgraph", "visorbait", "bare"):
        # Concentric radar arcs + sweep needle + target blip
        cr.set_line_width(max(1.5, s * 0.044))
        cr.set_source_rgb(*ink)
        cr.arc(cx, cy, w * 0.38, 0, math.tau)
        cr.stroke()
        cr.arc(cx, cy, w * 0.21, 0, math.tau)
        cr.stroke()
        cr.set_source_rgb(*acc)
        cr.move_to(cx, cy)
        cr.line_to(cx + w * 0.29, cy - w * 0.24)
        cr.stroke()
        cr.arc(cx + w * 0.22, cy - w * 0.16, max(1.8, w * 0.055), 0, math.tau)
        cr.fill()

    elif app_id in ("kevlar", "nuclide_cryptogate", "nuclide_workbench", "ablation_edge", "avf_doctor", "esim_sgp22_lint"):
        # Cryptographic / firewall hex-shield + lock core
        cr.set_line_width(max(1.5, s * 0.046))
        cr.set_source_rgb(*acc)
        cr.move_to(cx, p + w * 0.10)
        cr.line_to(p + w * 0.84, p + w * 0.28)
        cr.line_to(p + w * 0.78, p + w * 0.68)
        cr.line_to(cx, p + w * 0.88)
        cr.line_to(p + w * 0.22, p + w * 0.68)
        cr.line_to(p + w * 0.16, p + w * 0.28)
        cr.close_path()
        cr.stroke()
        cr.set_source_rgb(*ink)
        cr.rectangle(cx - w * 0.13, cy - w * 0.02, w * 0.26, w * 0.22)
        cr.stroke()
        cr.arc(cx, cy - w * 0.02, w * 0.09, math.pi, 0)
        cr.stroke()

    elif app_id in ("betterconnect", "upload_video"):
        # Broadcast stream play triangle + RF signal arcs
        cr.set_line_width(max(1.5, s * 0.046))
        cr.set_source_rgb(*acc)
        cr.move_to(cx - w * 0.12, cy - w * 0.20)
        cr.line_to(cx + w * 0.20, cy)
        cr.line_to(cx - w * 0.12, cy + w * 0.20)
        cr.close_path()
        cr.fill()
        cr.set_source_rgb(*ink)
        cr.arc(cx, cy, w * 0.36, -math.pi * 0.32, math.pi * 0.32)
        cr.stroke()
        cr.arc(cx, cy, w * 0.36, math.pi * 0.68, math.pi * 1.32)
        cr.stroke()

    elif app_id in ("core47_ai", "cpm68k_kernel", "mpm_frontier", "fsmgdos_vdi", "lcb_superlevel_gate", "kildall_frontier", "gem_foundry", "bicameral_llm_os"):
        # Bare-metal silicon chip die + edge pins
        cr.set_line_width(max(1.5, s * 0.044))
        cr.set_source_rgb(*ink)
        cr.rectangle(p + w * 0.24, p + w * 0.24, w * 0.52, w * 0.52)
        cr.stroke()
        cr.set_source_rgb(*acc)
        cr.rectangle(p + w * 0.37, p + w * 0.37, w * 0.26, w * 0.26)
        cr.fill()
        cr.set_source_rgb(*ink)
        for off in (0.34, 0.50, 0.66):
            cr.move_to(p + w * off, p + w * 0.12)
            cr.line_to(p + w * off, p + w * 0.24)
            cr.move_to(p + w * off, p + w * 0.76)
            cr.line_to(p + w * off, p + w * 0.88)
            cr.move_to(p + w * 0.12, p + w * off)
            cr.line_to(p + w * 0.24, p + w * off)
            cr.move_to(p + w * 0.76, p + w * off)
            cr.line_to(p + w * 0.88, p + w * off)
        cr.stroke()

    elif app_id == "zoe_voice":
        # 5-band neural voice EQ spectrum bars
        cr.set_line_width(max(2.0, s * 0.068))
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        for idx, (bx, bh) in enumerate(((-0.28, 0.16), (-0.14, 0.28), (0.0, 0.36), (0.14, 0.26), (0.28, 0.15))):
            cr.set_source_rgb(*(acc if idx % 2 == 0 else ink))
            cr.move_to(cx + w * bx, cy - w * bh)
            cr.line_to(cx + w * bx, cy + w * bh)
            cr.stroke()

    elif app_id in ("zoe_desktop", "zoe_aza", "zoe_frontier_os", "zoe_creative_8pack", "zoe_metacog_gate", "gem_sanctuary"):
        # 9-Sister hexagonal honeycomb crest + glowing center node
        cr.set_line_width(max(1.5, s * 0.046))
        cr.set_source_rgb(*ink)
        for k in range(6):
            ang = math.radians(60 * k - 30)
            hx = cx + w * 0.36 * math.cos(ang)
            hy = cy + w * 0.36 * math.sin(ang)
            if k == 0:
                cr.move_to(hx, hy)
            else:
                cr.line_to(hx, hy)
        cr.close_path()
        cr.stroke()
        cr.set_source_rgb(*acc)
        cr.arc(cx, cy, w * 0.13, 0, math.tau)
        cr.fill()

    elif app_id in ("gem_computer", "gem_reactor", "maison_zoe_hardware", "brain_gem", "gem_helen"):
        # Isometric workstation / geometric cube + axis nodes
        cr.set_line_width(max(1.5, s * 0.046))
        cr.set_source_rgb(*ink)
        cr.rectangle(p + w * 0.16, p + w * 0.18, w * 0.68, w * 0.48)
        cr.stroke()
        cr.move_to(cx - w * 0.16, p + w * 0.82)
        cr.line_to(cx + w * 0.16, p + w * 0.82)
        cr.move_to(cx, p + w * 0.66)
        cr.line_to(cx, p + w * 0.82)
        cr.stroke()
        cr.set_source_rgb(*acc)
        cr.arc(cx, p + w * 0.42, w * 0.11, 0, math.tau)
        cr.fill()

    elif app_id in ("nuclide_papers", "poetry_geometry", "pdf_signature_toolkit"):
        # Folded-corner manuscript page + verified wax/ink seal
        cr.set_line_width(max(1.5, s * 0.046))
        cr.set_source_rgb(*ink)
        cr.move_to(p + w * 0.22, p + w * 0.12)
        cr.line_to(p + w * 0.62, p + w * 0.12)
        cr.line_to(p + w * 0.78, p + w * 0.28)
        cr.line_to(p + w * 0.78, p + w * 0.88)
        cr.line_to(p + w * 0.22, p + w * 0.88)
        cr.close_path()
        cr.stroke()
        cr.set_source_rgb(*acc)
        for ry in (0.42, 0.56):
            cr.move_to(p + w * 0.32, p + w * ry)
            cr.line_to(p + w * 0.68, p + w * ry)
        cr.stroke()
        cr.arc(p + w * 0.62, p + w * 0.73, w * 0.08, 0, math.tau)
        cr.fill()

    elif app_id in ("cisco_vpn", "forticlient_vpn", "cisco_packet_tracer", "cisco_webex", "cisco_cml", "netsec_lab", "cisco_talos", "cisco_devnet", "cisco_meraki", "cisco_duo", "cisco_umbrella", "cisco_thousandeyes", "cisco_u", "fortiguard_labs", "fortinet_docs"):
        cr.set_source_rgb(*rim)
        cr.move_to(cx, p + w * 0.12)
        cr.line_to(p + w * 0.84, p + w * 0.28)
        cr.line_to(p + w * 0.78, p + w * 0.68)
        cr.line_to(cx, p + w * 0.88)
        cr.line_to(p + w * 0.22, p + w * 0.68)
        cr.line_to(p + w * 0.16, p + w * 0.28)
        cr.close_path()
        cr.stroke()
        cr.set_source_rgb(*fg)
        for bx in (-0.18, -0.06, 0.06, 0.18):
            bh = 0.20 if abs(bx) < 0.10 else 0.12
            cr.move_to(cx + w * bx, cy - w * bh)
            cr.line_to(cx + w * bx, cy + w * bh)
        cr.stroke()
    elif app_id == "software_updater":
        # Ubuntu-style Software Updater: dual circular sync arcs + upward upgrade chevron
        cr.set_line_width(max(1.6, s * 0.050))
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.set_source_rgb(*acc)
        cr.arc(cx, cy, w * 0.36, -math.pi * 0.85, -math.pi * 0.12)
        cr.stroke()
        cr.arc(cx, cy, w * 0.36, math.pi * 0.15, math.pi * 0.88)
        cr.stroke()
        # Arrowheads on sync ring
        cr.move_to(cx + w * 0.30, cy - w * 0.22)
        cr.line_to(cx + w * 0.36, cy - w * 0.09)
        cr.line_to(cx + w * 0.22, cy - w * 0.11)
        cr.move_to(cx - w * 0.30, cy + w * 0.22)
        cr.line_to(cx - w * 0.36, cy + w * 0.09)
        cr.line_to(cx - w * 0.22, cy + w * 0.11)
        cr.stroke()
        # Center upward release arrow
        cr.set_source_rgb(*ink)
        cr.move_to(cx, cy + w * 0.18)
        cr.line_to(cx, cy - w * 0.16)
        cr.move_to(cx - w * 0.13, cy - w * 0.04)
        cr.line_to(cx, cy - w * 0.17)
        cr.line_to(cx + w * 0.13, cy - w * 0.04)
        cr.stroke()

    elif app_id in ("logs", "doc_viewer", "fonts", "characters", "vim", "htop", "resources", "firmware_drivers", "scrcpy", "dosbox_x", "security_center", "camera", "vlc", "shotwell", "brave", "tor_browser", "mullvad_vpn", "cisco_vpn", "forticlient_vpn", "cisco_packet_tracer", "cisco_webex", "cisco_cml", "netsec_lab", "cisco_talos", "cisco_devnet", "cisco_meraki", "cisco_duo", "cisco_umbrella", "cisco_thousandeyes", "cisco_u", "fortiguard_labs", "fortinet_docs", "transmission"):
        # Distinct minimalist OS instrument glyphs grouped cleanly
        cr.set_line_width(max(1.5, s * 0.046))
        if app_id in ("camera", "shotwell"):
            cr.set_source_rgb(*ink)
            cr.rectangle(p + w * 0.08, p + w * 0.24, w * 0.84, w * 0.58)
            cr.stroke()
            cr.set_source_rgb(*acc)
            cr.arc(cx, cy + w * 0.03, w * 0.18, 0, math.tau)
            cr.stroke()
        elif app_id == "vlc":
            cr.set_source_rgb(*acc)
            cr.move_to(cx, p + w * 0.12)
            cr.line_to(p + w * 0.82, p + w * 0.86)
            cr.line_to(p + w * 0.18, p + w * 0.86)
            cr.close_path()
            cr.fill_preserve()
            cr.set_source_rgb(*ink)
            cr.stroke()
        elif app_id in ("brave", "tor_browser", "mullvad_vpn", "cisco_vpn", "forticlient_vpn", "cisco_packet_tracer", "cisco_webex", "cisco_cml", "netsec_lab", "cisco_talos", "cisco_devnet", "cisco_meraki", "cisco_duo", "cisco_umbrella", "cisco_thousandeyes", "cisco_u", "fortiguard_labs", "fortinet_docs", "security_center"):
            cr.set_source_rgb(*acc)
            cr.move_to(cx, p + w * 0.10)
            cr.line_to(p + w * 0.86, p + w * 0.26)
            cr.line_to(p + w * 0.78, p + w * 0.68)
            cr.line_to(cx, p + w * 0.90)
            cr.line_to(p + w * 0.22, p + w * 0.68)
            cr.line_to(p + w * 0.14, p + w * 0.26)
            cr.close_path()
            cr.stroke()
            cr.set_source_rgb(*ink)
            cr.arc(cx, cy, w * 0.16, 0, math.tau)
            cr.fill()
        elif app_id in ("vim", "htop", "dosbox_x", "logs"):
            cr.set_source_rgb(*ink)
            cr.rectangle(p + w * 0.08, p + w * 0.14, w * 0.84, w * 0.72)
            cr.stroke()
            cr.set_source_rgb(*acc)
            cr.move_to(p + w * 0.22, p + w * 0.36)
            cr.line_to(p + w * 0.42, p + w * 0.50)
            cr.line_to(p + w * 0.22, p + w * 0.64)
            cr.move_to(p + w * 0.50, p + w * 0.64)
            cr.line_to(p + w * 0.76, p + w * 0.64)
            cr.stroke()
        elif app_id in ("fonts", "characters"):
            cr.set_source_rgb(*ink)
            cr.move_to(p + w * 0.22, p + w * 0.82)
            cr.line_to(cx, p + w * 0.18)
            cr.line_to(p + w * 0.78, p + w * 0.82)
            cr.move_to(p + w * 0.32, p + w * 0.58)
            cr.line_to(p + w * 0.68, p + w * 0.58)
            cr.stroke()
            cr.set_source_rgb(*acc)
            cr.arc(p + w * 0.78, p + w * 0.24, w * 0.09, 0, math.tau)
            cr.fill()
        else:
            cr.set_source_rgb(*ink)
            cr.rectangle(p + w * 0.14, p + w * 0.14, w * 0.72, w * 0.72)
            cr.stroke()
            cr.set_source_rgb(*acc)
            cr.move_to(p + w * 0.26, cy)
            cr.line_to(p + w * 0.44, cy - w * 0.18)
            cr.line_to(p + w * 0.58, cy + w * 0.14)
            cr.line_to(p + w * 0.74, cy - w * 0.10)
            cr.stroke()

    elif app_id in EXPANSION_STORE_ICON_MOTIFS:
        _draw_expansion_store_motif(
            cr,
            EXPANSION_STORE_ICON_MOTIFS[app_id],
            p,
            w,
            s,
            cx,
            cy,
            ink,
            acc,
            mid,
            optical=False,
        )

    elif app_id in REPO_HELIX_ICON_MOTIFS or app_id.startswith("repo_"):
        _draw_expansion_store_motif(
            cr,
            resolve_repo_helix_motif(app_id),
            p,
            w,
            s,
            cx,
            cy,
            ink,
            acc,
            mid,
            optical=False,
        )

    elif app_id == "action:popout":
        # Notched Window Frame + Bold Solid 1987 Breakout Block Arrow (ARROW07 spirit)
        cr.set_source_rgb(*ink)
        cr.set_line_width(max(1.6, s * 0.048))
        cr.rectangle(p + w * 0.04, p + w * 0.26, w * 0.66, w * 0.68)
        cr.stroke()
        # Solid diagonal breakout arrow leaping out top-right
        cr.set_source_rgb(*acc)
        cr.set_line_width(max(2.0, s * 0.064))
        cr.set_line_cap(cairo.LINE_CAP_SQUARE)
        cr.move_to(p + w * 0.38, p + w * 0.60)
        cr.line_to(p + w * 0.84, p + w * 0.14)
        cr.stroke()
        cr.move_to(p + w * 0.58, p + w * 0.06)
        cr.line_to(p + w * 0.96, p + w * 0.04)
        cr.line_to(p + w * 0.94, p + w * 0.42)
        cr.close_path()
        _fill_or_stroke(acc)

    elif app_id == "action:gemz_os":
        # action:gemz_os - Perspective Horizon Grid (GRID_P spirit) + 3-Bar GEM Monolith
        hy = p + w * 0.58
        cr.set_source_rgba(mid[0], mid[1], mid[2], 0.72)
        cr.set_line_width(max(0.7, s * 0.018))
        # Horizon line + 3 perspective depth horizontals
        for frac in (0.58, 0.70, 0.83, 0.96):
            cr.move_to(p + w * 0.02, p + w * frac)
            cr.line_to(p + w * 0.98, p + w * frac)
        # Vanishing-point perspective rays
        for k in range(5):
            bx = p + w * (0.04 + k * 0.23)
            tx = cx + (bx - cx) * 0.30
            cr.move_to(tx, hy)
            cr.line_to(bx, p + w * 0.96)
        cr.stroke()
        # Iconic 3-bar GEM Monolith rising above the horizon
        bw, bh, bgap = w * 0.14, w * 0.46, w * 0.08
        bx0 = cx - (3 * bw + 2 * bgap) * 0.5
        by0 = p + w * 0.08
        for idx, col in enumerate(((0.23, 0.51, 0.96), ink, (0.93, 0.28, 0.60))):
            cr.set_source_rgb(*col)
            cr.rectangle(bx0 + idx * (bw + bgap), by0, bw, bh)
            cr.fill()

    else:
        _draw_expansion_store_motif(
            cr,
            resolve_repo_helix_motif(app_id),
            p,
            w,
            s,
            cx,
            cy,
            ink,
            acc,
            mid,
            optical=False,
        )

    cr.restore()


# ---------------------------------------------------------------------------
# Classic Minimal Optical Glyphs (`gem_optical` pack)
# ---------------------------------------------------------------------------

def _draw_optical_glyph(
    cr: cairo.Context,
    app_id: str,
    s: float,
    fg: tuple[float, float, float],
    rim: tuple[float, float, float],
) -> None:
    """Draw the sleek minimalist geometric glyph for the ``gem_optical`` look."""
    cr.save()
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    cr.set_line_join(cairo.LINE_JOIN_ROUND)
    lw = max(1.5, s * 0.060)
    cr.set_line_width(lw)
    cr.set_source_rgb(*fg)

    cx, cy = s * 0.5, s * 0.5
    p = s * 0.24
    w = s - 2 * p

    if app_id == "live":
        pts = [
            (p, cy + w * 0.08),
            (p + w * 0.22, cy + w * 0.08),
            (p + w * 0.36, cy - w * 0.32),
            (p + w * 0.54, cy + w * 0.32),
            (p + w * 0.72, cy - w * 0.14),
            (p + w, cy - w * 0.14),
        ]
        cr.move_to(*pts[0])
        for x, y in pts[1:]:
            cr.line_to(x, y)
        cr.stroke()
    elif app_id == "dashboard":
        g = w * 0.12
        bw = (w - g) * 0.5
        for rx, ry, rh in (
            (p, p, bw * 0.9),
            (p + bw + g, p, bw * 1.15),
            (p, p + bw * 0.9 + g, bw * 1.1),
            (p + bw + g, p + bw * 1.15 + g, bw * 0.85),
        ):
            _rounded_rect(cr, rx, ry, bw, max(2.0, rh), s * 0.05)
            cr.stroke()
    elif app_id == "graphs":
        # Optical Line+Bar combo glyph
        bw = w * 0.20
        gap = (w - 3 * bw) * 0.5
        for i, hf in enumerate((0.46, 0.72, 0.56)):
            bx = p + i * (bw + gap)
            bh = w * hf
            cr.set_source_rgb(*fg)
            _rounded_rect(cr, bx, p + w - bh, bw, bh, bw * 0.25)
            cr.fill()
        cr.set_source_rgb(*rim)
        pts = ((p + bw * 0.5, p + w * 0.34), (cx, p + w * 0.12), (p + w - bw * 0.5, p + w * 0.24))
        cr.move_to(*pts[0])
        for gx, gy in pts[1:]:
            cr.line_to(gx, gy)
        cr.stroke()
        for gx, gy in pts:
            cr.arc(gx, gy, lw * 0.75, 0, 2 * math.pi)
            cr.fill()
    elif app_id == "wordchart":
        # Optical Wordchart header band + 2-column typographic lines
        cr.set_source_rgb(*rim)
        _rounded_rect(cr, p, p + w * 0.04, w, w * 0.20, s * 0.04)
        cr.fill()
        for ri in range(3):
            ry = p + w * (0.36 + ri * 0.21)
            cr.set_source_rgb(*(rim if ri == 1 else fg))
            cr.arc(p + w * 0.09, ry + w * 0.05, w * 0.055, 0, 2 * math.pi)
            cr.fill()
            cr.set_source_rgb(*fg)
            _rounded_rect(cr, p + w * 0.21, ry, w * 0.36, w * 0.10, s * 0.025)
            cr.fill()
            cr.set_source_rgb(*(rim if ri == 1 else fg))
            _rounded_rect(cr, p + w * 0.66, ry, w * 0.32, w * 0.10, s * 0.025)
            cr.fill()
    elif app_id == "decks":
        # Optical cascading slide deck frames + accent play triangle
        cr.set_source_rgba(fg[0], fg[1], fg[2], 0.45)
        _rounded_rect(cr, p + w * 0.22, p + w * 0.04, w * 0.72, w * 0.56, s * 0.05)
        cr.stroke()
        cr.set_source_rgb(*fg)
        _rounded_rect(cr, p + w * 0.06, p + w * 0.26, w * 0.74, w * 0.60, s * 0.05)
        cr.stroke()
        cr.set_source_rgb(*rim)
        cr.move_to(p + w * 0.30, p + w * 0.42)
        cr.line_to(p + w * 0.30, p + w * 0.70)
        cr.line_to(p + w * 0.56, p + w * 0.56)
        cr.close_path()
        cr.fill()
    elif app_id == "systat":
        # Optical SYSTAT CRT telemetry frame with dual-tone process/MX bars
        cr.set_source_rgb(*fg)
        _rounded_rect(cr, p + w * 0.05, p + w * 0.10, w * 0.90, w * 0.64, s * 0.06)
        cr.stroke()
        for bi, frac in enumerate((0.75, 0.48, 0.90, 0.62)):
            bx = p + w * (0.15 + bi * 0.19)
            bh = w * 0.38 * frac
            by = p + w * 0.62 - bh
            cr.set_source_rgb(*(rim if bi in (0, 2) else fg))
            _rounded_rect(cr, bx, by, w * 0.12, bh, s * 0.02)
            cr.fill()
        cr.set_source_rgb(*fg)
        _rounded_rect(cr, p + w * 0.24, p + w * 0.82, w * 0.52, w * 0.09, s * 0.03)
        cr.fill()
    elif app_id == "comms":
        # Optical Presentation Team '87 camera body + lens + acoustic signal arc
        cr.set_source_rgb(*fg)
        _rounded_rect(cr, p + w * 0.06, p + w * 0.22, w * 0.56, w * 0.56, s * 0.06)
        cr.stroke()
        cr.set_source_rgb(*rim)
        cr.arc(p + w * 0.34, p + w * 0.50, w * 0.14, 0.0, 2.0 * math.pi)
        cr.fill()
        cr.set_source_rgb(*fg)
        cr.move_to(p + w * 0.64, p + w * 0.38)
        cr.line_to(p + w * 0.80, p + w * 0.26)
        cr.line_to(p + w * 0.80, p + w * 0.74)
        cr.line_to(p + w * 0.64, p + w * 0.62)
        cr.close_path()
        cr.stroke()
        cr.set_source_rgb(*rim)
        cr.arc(p + w * 0.78, p + w * 0.50, w * 0.16, -0.78, 0.78)
        cr.stroke()
    elif app_id == "tracking":
        # Radio-wave antenna tower + twin RF arcs
        cr.set_source_rgb(*fg)
        cr.move_to(p + w * 0.50, p + w * 0.28)
        cr.line_to(p + w * 0.30, p + w * 0.86)
        cr.move_to(p + w * 0.50, p + w * 0.28)
        cr.line_to(p + w * 0.70, p + w * 0.86)
        cr.move_to(p + w * 0.36, p + w * 0.68)
        cr.line_to(p + w * 0.64, p + w * 0.68)
        cr.stroke()
        cr.set_source_rgb(*rim)
        cr.arc(p + w * 0.50, p + w * 0.28, w * 0.09, 0.0, 2.0 * math.pi)
        cr.fill()
        for rad in (0.20, 0.33):
            cr.arc(p + w * 0.50, p + w * 0.28, w * rad, -0.75, 0.75)
            cr.stroke()
            cr.arc(p + w * 0.50, p + w * 0.28, w * rad, math.pi - 0.75, math.pi + 0.75)
            cr.stroke()
    elif app_id == "cac_verifier":
        # Smartcard ID chassis + accent EMV chip + verification shield check
        cr.set_source_rgb(*fg)
        _rounded_rect(cr, p + w * 0.08, p + w * 0.18, w * 0.72, w * 0.56, s * 0.06)
        cr.stroke()
        cr.set_source_rgb(*rim)
        _rounded_rect(cr, p + w * 0.16, p + w * 0.34, w * 0.22, w * 0.22, s * 0.03)
        cr.fill()
        cr.set_source_rgb(*fg)
        cr.move_to(p + w * 0.44, p + w * 0.36)
        cr.line_to(p + w * 0.72, p + w * 0.36)
        cr.move_to(p + w * 0.44, p + w * 0.50)
        cr.line_to(p + w * 0.66, p + w * 0.50)
        cr.stroke()
        cr.set_source_rgb(*rim)
        cr.move_to(p + w * 0.74, p + w * 0.48)
        cr.line_to(p + w * 0.92, p + w * 0.54)
        cr.line_to(p + w * 0.90, p + w * 0.74)
        cr.line_to(p + w * 0.74, p + w * 0.88)
        cr.line_to(p + w * 0.58, p + w * 0.74)
        cr.line_to(p + w * 0.56, p + w * 0.54)
        cr.close_path()
        cr.fill()
        cr.set_source_rgb(*fg)
        cr.move_to(p + w * 0.66, p + w * 0.68)
        cr.line_to(p + w * 0.72, p + w * 0.75)
        cr.line_to(p + w * 0.83, p + w * 0.62)
        cr.stroke()
    elif app_id == "publisher":
        cr.set_source_rgb(*fg)
        _rounded_rect(cr, p + w * 0.10, p + w * 0.06, w * 0.80, w * 0.88, s * 0.06)
        cr.stroke()
        cr.set_source_rgb(*rim)
        _rounded_rect(cr, p + w * 0.18, p + w * 0.14, w * 0.64, w * 0.14, s * 0.03)
        cr.fill()
        cr.set_source_rgb(*fg)
        _rounded_rect(cr, p + w * 0.18, p + w * 0.36, w * 0.28, w * 0.46, s * 0.03)
        cr.fill()
        _rounded_rect(cr, p + w * 0.54, p + w * 0.36, w * 0.28, w * 0.46, s * 0.03)
        cr.fill()
    elif app_id == "artline":
        cr.set_source_rgb(*rim)
        cr.move_to(p + w * 0.14, p + w * 0.80)
        cr.curve_to(p + w * 0.14, p + w * 0.16, p + w * 0.86, p + w * 0.84, p + w * 0.86, p + w * 0.20)
        cr.stroke()
        cr.set_source_rgb(*fg)
        for nx, ny in ((p + w * 0.14, p + w * 0.80), (p + w * 0.86, p + w * 0.20)):
            cr.arc(nx, ny, w * 0.10, 0.0, 2.0 * math.pi)
            cr.fill()
    elif app_id == "draw":
        cr.set_source_rgb(*fg)
        _rounded_rect(cr, p + w * 0.10, p + w * 0.42, w * 0.46, w * 0.46, s * 0.05)
        cr.stroke()
        cr.set_source_rgb(*rim)
        cr.arc(p + w * 0.64, p + w * 0.34, w * 0.24, 0.0, 2.0 * math.pi)
        cr.fill()
    elif app_id == "vdi":
        cr.set_source_rgb(*fg)
        _rounded_rect(cr, p + w * 0.08, p + w * 0.12, w * 0.84, w * 0.76, s * 0.05)
        cr.stroke()
        cr.set_source_rgb(*rim)
        cr.move_to(p + w * 0.18, p + w * 0.70)
        cr.curve_to(p + w * 0.36, p + w * 0.18, p + w * 0.64, p + w * 0.78, p + w * 0.82, p + w * 0.28)
        cr.stroke()
    elif app_id == "scan":
        cr.set_source_rgb(*fg)
        for r_i in range(3):
            for c_i in range(3):
                if (r_i + c_i) % 2 == 0:
                    _rounded_rect(cr, p + w * (0.08 + c_i * 0.20), p + w * (0.08 + r_i * 0.20), w * 0.16, w * 0.16, s * 0.02)
                    cr.fill()
        cr.set_source_rgb(*rim)
        cr.arc(p + w * 0.66, p + w * 0.66, w * 0.22, 0.0, 2.0 * math.pi)
        cr.stroke()
    elif app_id == "first_word":
        for idx, (qx, qy) in enumerate(((0.08, 0.08), (0.54, 0.08), (0.08, 0.54), (0.54, 0.54))):
            cr.set_source_rgb(*(rim if idx == 0 else fg))
            _rounded_rect(cr, p + w * qx, p + w * qy, w * 0.38, w * 0.38, s * 0.05)
            cr.fill()
    elif app_id == "sid_debug":
        cr.set_source_rgb(*fg)
        cr.arc(cx, cy, w * 0.38, 0.0, 2.0 * math.pi)
        cr.stroke()
        cr.set_source_rgb(*rim)
        cr.arc(cx, cy, w * 0.16, 0.0, 2.0 * math.pi)
        cr.fill()
    elif app_id == "app_library":
        cr.set_source_rgb(*fg)
        _rounded_rect(cr, p + w * 0.08, p + w * 0.08, w * 0.84, w * 0.84, s * 0.06)
        cr.stroke()
        for row_i, ry in enumerate((0.20, 0.54)):
            for bi in range(3):
                cr.set_source_rgb(*(rim if (row_i + bi) % 2 == 1 else fg))
                _rounded_rect(cr, p + w * (0.18 + bi * 0.24), p + w * ry, w * 0.16, w * 0.22, s * 0.03)
                cr.fill()
    elif app_id == "storage":
        # Optical 3-tier stacked storage array + glowing blue/pink tier indicators
        for ti, ty in enumerate((0.12, 0.40, 0.68)):
            cr.set_source_rgb(*(rim if ti == 2 else fg))
            _rounded_rect(cr, p + w * 0.12, p + w * ty, w * 0.76, w * 0.21, s * 0.05)
            cr.stroke()
            cr.set_source_rgb(*fg)
            _rounded_rect(cr, p + w * 0.20, p + w * (ty + 0.075), w * 0.40, w * 0.06, s * 0.02)
            cr.fill()
            cr.set_source_rgb(*(rim if ti in (0, 2) else fg))
            cr.arc(p + w * 0.76, p + w * (ty + 0.105), w * 0.048, 0.0, 2.0 * math.pi)
            cr.fill()
    elif app_id == "idea_vault":
        # Optical rounded vault frame + centered glowing diamond prism
        cr.set_source_rgb(*fg)
        _rounded_rect(cr, p + w * 0.08, p + w * 0.08, w * 0.84, w * 0.84, s * 0.10)
        cr.stroke()
        cr.set_source_rgb(*rim)
        cr.move_to(cx, p + w * 0.22)
        cr.line_to(p + w * 0.76, cy)
        cr.line_to(cx, p + w * 0.78)
        cr.line_to(p + w * 0.24, cy)
        cr.close_path()
        cr.fill()
        cr.set_source_rgb(*fg)
        cr.arc(cx, cy, w * 0.08, 0.0, 2.0 * math.pi)
        cr.fill()
    elif app_id == "research_partner":
        # Optical sanctuary arch + glowing faceted prism + harmonic core
        cr.set_source_rgb(*fg)
        cr.move_to(p + w * 0.14, p + w * 0.88)
        cr.line_to(p + w * 0.14, p + w * 0.44)
        cr.curve_to(p + w * 0.14, p + w * 0.18, cx, p + w * 0.10, cx, p + w * 0.08)
        cr.curve_to(cx, p + w * 0.10, p + w * 0.86, p + w * 0.18, p + w * 0.86, p + w * 0.44)
        cr.line_to(p + w * 0.86, p + w * 0.88)
        cr.close_path()
        cr.stroke()
        cr.set_source_rgb(*rim)
        cr.move_to(cx, p + w * 0.26)
        cr.line_to(p + w * 0.70, p + w * 0.54)
        cr.line_to(cx, p + w * 0.80)
        cr.line_to(p + w * 0.30, p + w * 0.54)
        cr.close_path()
        cr.fill()
        cr.set_source_rgb(*fg)
        cr.arc(cx, p + w * 0.54, w * 0.08, 0.0, 2.0 * math.pi)
        cr.fill()
    elif app_id == "capture":
        # Optical viewfinder frame + pink record core + stereo audio waveform
        cr.set_source_rgb(*fg)
        _rounded_rect(cr, p + w * 0.10, p + w * 0.10, w * 0.80, w * 0.56, s * 0.09)
        cr.stroke()
        cr.set_source_rgb(*rim)
        cr.arc(cx, p + w * 0.38, w * 0.13, 0.0, 2.0 * math.pi)
        cr.fill()
        for bi, bh in enumerate((0.10, 0.18, 0.22, 0.15, 0.20)):
            cr.set_source_rgb(*(rim if bi == 2 else fg))
            _rounded_rect(cr, p + w * (0.20 + bi * 0.14), p + w * (0.90 - bh), w * 0.08, w * bh, s * 0.02)
            cr.fill()
    elif app_id == "help":
        # Iconic blue circular Help (?) badge matching Ubuntu Help launcher aesthetic
        from .help_icon import draw_help_badge

        draw_help_badge(cr, cx, cy, w * 0.46)
    elif app_id == "optics":
        bar_h = w * 0.17
        for i, frac in enumerate((0.96, 0.62, 0.34)):
            by = p + i * (w * 0.35) + w * 0.06
            cr.set_source_rgb(*(rim if i == 0 else fg))
            _rounded_rect(cr, p, by, w * frac, bar_h, bar_h * 0.45)
            cr.fill()
    elif app_id == "automaton":
        r = w * 0.14
        nodes = ((p + r, cy + w * 0.16), (cx, p + r * 1.2), (p + w - r, cy + w * 0.16))
        cr.move_to(nodes[0][0] + r * 0.7, nodes[0][1] - r * 0.7)
        cr.line_to(nodes[1][0] - r * 0.7, nodes[1][1] + r * 0.7)
        cr.move_to(nodes[1][0] + r * 0.7, nodes[1][1] + r * 0.7)
        cr.line_to(nodes[2][0] - r * 0.7, nodes[2][1] - r * 0.7)
        cr.stroke()
        for idx, (nx, ny) in enumerate(nodes):
            cr.arc(nx, ny, r, 0, 2 * math.pi)
            if idx == 1:
                cr.set_source_rgb(*rim)
                cr.fill()
                cr.set_source_rgb(*fg)
            else:
                cr.stroke()
    elif app_id == "sunburst":
        for r, a0, a1, col in (
            (w * 0.44, 0.2, 2.3, fg),
            (w * 0.44, 2.7, 5.6, rim),
            (w * 0.25, 0.0, 2 * math.pi, fg),
        ):
            cr.set_source_rgb(*col)
            cr.arc(cx, cy, r, a0, a1)
            cr.stroke()
        cr.arc(cx, cy, w * 0.08, 0, 2 * math.pi)
        cr.fill()
    elif app_id == "discordance":
        g = w * 0.10
        cell = (w - 2 * g) / 3.0
        for row_i in range(3):
            for col_i in range(3):
                rx = p + col_i * (cell + g)
                ry = p + row_i * (cell + g)
                _rounded_rect(cr, rx, ry, cell, cell, cell * 0.22)
                if row_i == col_i:
                    cr.set_source_rgb(*fg)
                    cr.fill()
                elif (row_i, col_i) in ((0, 2), (2, 1)):
                    cr.set_source_rgb(*rim)
                    cr.fill()
                else:
                    cr.set_source_rgb(*fg)
                    cr.stroke()
    elif app_id == "evaluate":
        cr.arc(cx, cy, w * 0.44, 0, 2 * math.pi)
        cr.stroke()
        cr.move_to(cx - w * 0.20, cy + w * 0.02)
        cr.line_to(cx - w * 0.04, cy + w * 0.18)
        cr.line_to(cx + w * 0.24, cy - w * 0.16)
        cr.stroke()
    elif app_id in ("attest", "settings:safety"):
        cr.move_to(cx, p)
        cr.line_to(p + w * 0.90, p + w * 0.22)
        cr.line_to(p + w * 0.82, p + w * 0.64)
        cr.line_to(cx, p + w)
        cr.line_to(p + w * 0.18, p + w * 0.64)
        cr.line_to(p + w * 0.10, p + w * 0.22)
        cr.close_path()
        cr.stroke()
        cr.move_to(cx - w * 0.16, cy + w * 0.02)
        cr.line_to(cx - w * 0.03, cy + w * 0.15)
        cr.line_to(cx + w * 0.20, cy - w * 0.12)
        cr.stroke()
    elif app_id == "ptq_audit":
        heights = (0.92, 0.72, 0.48, 0.24)
        bw = w * 0.18
        gap = (w - 4 * bw) / 3.0
        for i, h_frac in enumerate(heights):
            bx = p + i * (bw + gap)
            bh = w * h_frac
            cr.set_source_rgb(*(rim if i == 3 else fg))
            _rounded_rect(cr, bx, p + w - bh, bw, bh, bw * 0.30)
            cr.fill()
    elif app_id == "browser":
        r = w * 0.45
        cr.arc(cx, cy, r, 0, 2 * math.pi)
        cr.stroke()
        cr.move_to(cx - r, cy)
        cr.line_to(cx + r, cy)
        cr.stroke()
        cr.save()
        cr.translate(cx, cy)
        cr.scale(0.50, 1.0)
        cr.arc(0, 0, r, 0, 2 * math.pi)
        cr.restore()
        cr.stroke()
    elif app_id == "intercept":
        bw = w * 0.22
        _rounded_rect(cr, cx - bw - w * 0.10, p + w * 0.10, bw, w * 0.80, bw * 0.35)
        cr.fill()
        cr.set_source_rgb(*rim)
        _rounded_rect(cr, cx + w * 0.10, p + w * 0.10, bw, w * 0.80, bw * 0.35)
        cr.fill()
    elif app_id == "evals":
        cr.arc(cx, cy, w * 0.42, 0, 2 * math.pi)
        cr.stroke()
        cr.arc(cx, cy, w * 0.18, 0, 2 * math.pi)
        cr.stroke()
        cr.arc(cx, cy, w * 0.06, 0, 2 * math.pi)
        cr.fill()
    elif app_id == "models":
        rh = w * 0.22
        for i in range(3):
            ry = p + i * (w * 0.36) + w * 0.04
            _rounded_rect(cr, p, ry, w, rh, rh * 0.35)
            cr.stroke()
            cr.arc(p + w * 0.18, ry + rh * 0.5, lw * 0.65, 0, 2 * math.pi)
            cr.fill()
    elif app_id == "repeater":
        r = w * 0.38
        cr.arc(cx, cy, r, 0.45, 2 * math.pi - 0.55)
        cr.stroke()
        ax = cx + r * math.cos(-0.55)
        ay = cy + r * math.sin(-0.55)
        cr.move_to(ax - w * 0.16, ay - w * 0.06)
        cr.line_to(ax + w * 0.04, ay + w * 0.04)
        cr.line_to(ax - w * 0.04, ay + w * 0.20)
        cr.stroke()
    elif app_id == "fuzzer":
        cr.move_to(cx + w * 0.08, p)
        cr.line_to(cx - w * 0.26, cy + w * 0.04)
        cr.line_to(cx + w * 0.02, cy + w * 0.04)
        cr.line_to(cx - w * 0.10, p + w)
        cr.line_to(cx + w * 0.26, cy - w * 0.06)
        cr.line_to(cx - w * 0.02, cy - w * 0.06)
        cr.close_path()
        cr.fill()
    elif app_id == "settings":
        r_out, r_in = w * 0.42, w * 0.20
        cr.arc(cx, cy, r_in, 0, 2 * math.pi)
        cr.stroke()
        cr.arc(cx, cy, w * 0.32, 0, 2 * math.pi)
        cr.stroke()
        for k in range(8):
            ang = k * (math.pi / 4.0)
            cr.move_to(cx + math.cos(ang) * (w * 0.30), cy + math.sin(ang) * (w * 0.30))
            cr.line_to(cx + math.cos(ang) * r_out, cy + math.sin(ang) * r_out)
        cr.stroke()
    elif app_id == "settings:dock":
        _rounded_rect(cr, p, p + w * 0.04, w, w * 0.90, s * 0.08)
        cr.stroke()
        _rounded_rect(cr, p + w * 0.10, p + w * 0.14, w * 0.80, w * 0.16, w * 0.06)
        cr.fill()
    elif app_id == "settings:layout":
        _rounded_rect(cr, p, p + w * 0.05, w, w * 0.90, s * 0.08)
        cr.stroke()
        cr.move_to(p + w * 0.42, p + w * 0.05)
        cr.line_to(p + w * 0.42, p + w * 0.95)
        cr.stroke()
    elif app_id == "settings:sessions":
        for i, frac in enumerate((0.92, 0.74, 0.84)):
            ly = p + w * (0.20 + i * 0.30)
            cr.move_to(p + w * 0.06, ly)
            cr.line_to(p + w * frac, ly)
        cr.stroke()
    elif app_id == "settings:models":
        cr.move_to(p, cy - w * 0.16)
        cr.line_to(p + w, cy - w * 0.16)
        cr.move_to(p + w * 0.76, cy - w * 0.34)
        cr.line_to(p + w, cy - w * 0.16)
        cr.line_to(p + w * 0.76, cy + w * 0.02)
        cr.move_to(p + w, cy + w * 0.18)
        cr.line_to(p, cy + w * 0.18)
        cr.move_to(p + w * 0.24, cy)
        cr.line_to(p, cy + w * 0.18)
        cr.line_to(p + w * 0.24, cy + w * 0.36)
        cr.stroke()
    elif app_id == "terminal":
        # Optical rounded terminal bezel with bright blue/pink `>_` prompt
        cr.set_source_rgb(*fg)
        _rounded_rect(cr, p + w * 0.06, p + w * 0.12, w * 0.88, w * 0.76, s * 0.10)
        cr.stroke()
        cr.set_source_rgb(*rim)
        cr.move_to(p + w * 0.22, cy - w * 0.15)
        cr.line_to(p + w * 0.45, cy)
        cr.line_to(p + w * 0.22, cy + w * 0.15)
        cr.stroke()
        cr.set_source_rgb(*fg)
        cr.move_to(p + w * 0.52, cy + w * 0.15)
        cr.line_to(p + w * 0.78, cy + w * 0.15)
        cr.stroke()
    elif app_id == "settings:terminal":
        cr.move_to(p + w * 0.08, cy - w * 0.22)
        cr.line_to(p + w * 0.44, cy)
        cr.line_to(p + w * 0.08, cy + w * 0.22)
        cr.move_to(p + w * 0.54, cy + w * 0.22)
        cr.line_to(p + w * 0.92, cy + w * 0.22)
        cr.stroke()
    elif app_id == "antigravity":
        cr.move_to(p + w * 0.16, p + w * 0.84)
        cr.line_to(cx, p + w * 0.12)
        cr.line_to(p + w * 0.84, p + w * 0.84)
        cr.stroke()
        cr.set_source_rgb(*rim)
        cr.arc(cx, p + w * 0.60, w * 0.14, 0, 2 * math.pi)
        cr.fill()
    elif app_id == "gemini":
        cr.set_source_rgb(*rim)
        cr.move_to(cx, p + w * 0.08)
        cr.line_to(cx + w * 0.16, cy - w * 0.16)
        cr.line_to(p + w * 0.92, cy)
        cr.line_to(cx + w * 0.16, cy + w * 0.16)
        cr.line_to(cx, p + w * 0.92)
        cr.line_to(cx - w * 0.16, cy + w * 0.16)
        cr.line_to(p + w * 0.08, cy)
        cr.line_to(cx - w * 0.16, cy - w * 0.16)
        cr.close_path()
        cr.stroke()
    elif app_id == "youtube":
        _rounded_rect(cr, p + w * 0.08, p + w * 0.20, w * 0.84, w * 0.60, s * 0.10)
        cr.stroke()
        cr.set_source_rgb(*rim)
        cr.move_to(p + w * 0.40, p + w * 0.35)
        cr.line_to(p + w * 0.68, cy)
        cr.line_to(p + w * 0.40, p + w * 0.65)
        cr.close_path()
        cr.fill()
    elif app_id == "google_play":
        cr.move_to(p + w * 0.20, p + w * 0.14)
        cr.line_to(p + w * 0.84, cy)
        cr.line_to(p + w * 0.20, p + w * 0.86)
        cr.close_path()
        cr.stroke()
    elif app_id == "claude":
        for k in range(8):
            ang = k * (math.pi / 4.0)
            cr.move_to(cx + math.cos(ang) * w * 0.12, cy + math.sin(ang) * w * 0.12)
            cr.line_to(cx + math.cos(ang) * w * 0.42, cy + math.sin(ang) * w * 0.42)
        cr.stroke()
    elif app_id == "codex":
        for k in range(6):
            ang = -math.pi * 0.5 + k * (math.pi / 3.0)
            x0, y0 = cx + math.cos(ang) * w * 0.42, cy + math.sin(ang) * w * 0.42
            cr.move_to(x0, y0) if k == 0 else cr.line_to(x0, y0)
        cr.close_path()
        cr.stroke()
    elif app_id == "perplexity":
        cr.rectangle(p + w * 0.18, p + w * 0.18, w * 0.64, w * 0.64)
        cr.move_to(cx, p + w * 0.08)
        cr.line_to(cx, p + w * 0.92)
        cr.stroke()
    elif app_id == "grok":
        cr.arc(cx, cy, w * 0.34, 0.35, 2.0 * math.pi - 0.35)
        cr.stroke()
        cr.move_to(p + w * 0.18, p + w * 0.82)
        cr.line_to(p + w * 0.82, p + w * 0.18)
        cr.stroke()
    elif app_id == "copilot":
        _rounded_rect(cr, p + w * 0.10, p + w * 0.24, w * 0.42, w * 0.52, s * 0.10)
        cr.stroke()
        _rounded_rect(cr, p + w * 0.48, p + w * 0.24, w * 0.42, w * 0.52, s * 0.10)
        cr.stroke()
    elif app_id == "amazon":
        cr.rectangle(p + w * 0.22, p + w * 0.16, w * 0.56, w * 0.40)
        cr.stroke()
        cr.arc(cx, p + w * 0.66, w * 0.32, 0.2 * math.pi, 0.8 * math.pi)
        cr.stroke()
    elif app_id == "safeconvert":
        _rounded_rect(cr, p + w * 0.16, p + w * 0.10, w * 0.68, w * 0.80, s * 0.08)
        cr.stroke()
        cr.rectangle(p + w * 0.26, p + w * 0.20, w * 0.48, w * 0.18)
        cr.stroke()
    elif app_id == "ablation":
        _rounded_rect(cr, p + w * 0.08, p + w * 0.12, w * 0.84, w * 0.76, s * 0.10)
        cr.stroke()
        cr.set_source_rgb(*rim)
        cr.move_to(p + w * 0.24, cy - w * 0.14)
        cr.line_to(p + w * 0.46, cy)
        cr.line_to(p + w * 0.24, cy + w * 0.14)
        cr.move_to(p + w * 0.52, cy + w * 0.14)
        cr.line_to(p + w * 0.76, cy + w * 0.14)
        cr.stroke()
    elif app_id == "everyome":
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.set_source_rgb(*rim)
        cr.arc(cx, cy, w * 0.40, -0.4, math.pi + 0.4)
        cr.stroke()
        cr.set_source_rgb(*fg)
        cr.arc(cx, cy, w * 0.24, 0.1, math.pi + 0.9)
        cr.stroke()
    elif app_id == "files":
        cr.set_source_rgb(*rim)
        cr.move_to(p + w * 0.08, p + w * 0.24)
        cr.line_to(p + w * 0.40, p + w * 0.24)
        cr.line_to(p + w * 0.50, p + w * 0.34)
        cr.line_to(p + w * 0.92, p + w * 0.34)
        cr.line_to(p + w * 0.92, p + w * 0.84)
        cr.line_to(p + w * 0.08, p + w * 0.84)
        cr.close_path()
        cr.stroke()
    elif app_id == "clock":
        cr.set_source_rgb(*fg)
        cr.arc(cx, cy, w * 0.40, 0, math.tau)
        cr.stroke()
        cr.set_source_rgb(*rim)
        cr.move_to(cx, cy)
        cr.line_to(cx, cy - w * 0.24)
        cr.move_to(cx, cy)
        cr.line_to(cx + w * 0.18, cy + w * 0.08)
        cr.stroke()
    elif app_id == "calendar":
        cr.set_source_rgb(*fg)
        _rounded_rect(cr, p + w * 0.10, p + w * 0.16, w * 0.80, w * 0.72, s * 0.06)
        cr.stroke()
        cr.set_source_rgb(*rim)
        cr.move_to(p + w * 0.10, p + w * 0.38)
        cr.line_to(p + w * 0.90, p + w * 0.38)
        cr.stroke()
    elif app_id in ("excel", "libreoffice", "os_apps", "software_center", "app_store"):
        cr.set_source_rgb(*fg)
        _rounded_rect(cr, p + w * 0.12, p + w * 0.12, w * 0.76, w * 0.76, s * 0.05)
        cr.stroke()
        cr.set_source_rgb(*rim)
        cr.move_to(cx, p + w * 0.12)
        cr.line_to(cx, p + w * 0.88)
        cr.move_to(p + w * 0.12, cy)
        cr.line_to(p + w * 0.88, cy)
        cr.stroke()
    elif app_id == "huggingface":
        cr.set_source_rgb(*rim)
        cr.arc(cx, cy - w * 0.04, w * 0.30, 0, math.tau)
        cr.stroke()
        cr.set_source_rgb(*fg)
        cr.arc(cx, cy - w * 0.02, w * 0.13, math.pi * 0.18, math.pi * 0.82)
        cr.stroke()
        cr.arc(cx - w * 0.10, cy - w * 0.10, w * 0.04, 0, math.tau)
        cr.fill()
        cr.arc(cx + w * 0.10, cy - w * 0.10, w * 0.04, 0, math.tau)
        cr.fill()
    elif app_id == "github":
        cr.set_source_rgb(*rim)
        cr.arc(cx, cy, w * 0.34, 0, math.tau)
        cr.stroke()
        cr.set_source_rgb(*fg)
        cr.move_to(cx - w * 0.10, cy - w * 0.16)
        cr.line_to(cx - w * 0.10, cy + w * 0.16)
        cr.move_to(cx - w * 0.10, cy + w * 0.02)
        cr.line_to(cx + w * 0.11, cy - w * 0.12)
        cr.stroke()
        cr.arc(cx - w * 0.10, cy - w * 0.16, w * 0.05, 0, math.tau)
        cr.fill()
        cr.arc(cx + w * 0.11, cy - w * 0.12, w * 0.05, 0, math.tau)
        cr.fill()
    elif app_id == "model_safety":
        cr.set_source_rgb(*rim)
        cr.move_to(cx, p + w * 0.14)
        cr.line_to(p + w * 0.82, p + w * 0.26)
        cr.line_to(p + w * 0.82, p + w * 0.56)
        cr.line_to(cx, p + w * 0.86)
        cr.line_to(p + w * 0.18, p + w * 0.56)
        cr.line_to(p + w * 0.18, p + w * 0.26)
        cr.close_path()
        cr.stroke()
        cr.set_source_rgb(*fg)
        cr.move_to(p + w * 0.34, cy + w * 0.02)
        cr.line_to(cx - w * 0.02, cy + w * 0.14)
        cr.line_to(p + w * 0.66, cy - w * 0.10)
        cr.stroke()
    elif app_id == "cerotto":
        cr.set_source_rgb(*fg)
        cr.arc(cx - w * 0.07, cy - w * 0.07, w * 0.26, 0, math.tau)
        cr.stroke()
        cr.move_to(cx + w * 0.12, cy + w * 0.12)
        cr.line_to(p + w * 0.84, p + w * 0.84)
        cr.stroke()
        cr.set_source_rgb(*rim)
        cr.arc(cx - w * 0.07, cy - w * 0.07, w * 0.09, 0, math.tau)
        cr.fill()
    elif app_id == "pala":
        cr.set_source_rgb(*fg)
        cr.rectangle(p + w * 0.16, p + w * 0.58, w * 0.68, w * 0.24)
        cr.stroke()
        cr.set_source_rgb(*rim)
        cr.move_to(cx, p + w * 0.50)
        cr.line_to(cx, p + w * 0.16)
        cr.move_to(cx - w * 0.16, p + w * 0.32)
        cr.line_to(cx, p + w * 0.16)
        cr.line_to(cx + w * 0.16, p + w * 0.32)
        cr.stroke()
    elif app_id == "x_academy_xpert":
        cr.set_source_rgb(*fg)
        cr.move_to(p + w * 0.22, p + w * 0.34)
        cr.line_to(p + w * 0.78, p + w * 0.86)
        cr.move_to(p + w * 0.78, p + w * 0.34)
        cr.line_to(p + w * 0.22, p + w * 0.86)
        cr.stroke()
        cr.set_source_rgb(*rim)
        cr.move_to(cx, p + w * 0.10)
        cr.line_to(p + w * 0.78, p + w * 0.22)
        cr.line_to(cx, p + w * 0.34)
        cr.line_to(p + w * 0.22, p + w * 0.22)
        cr.close_path()
        cr.fill()
    elif app_id == "all_religious_texts":
        cr.set_source_rgb(*fg)
        cr.move_to(cx, p + w * 0.42)
        cr.line_to(p + w * 0.16, p + w * 0.38)
        cr.line_to(p + w * 0.16, p + w * 0.80)
        cr.line_to(cx, p + w * 0.84)
        cr.line_to(p + w * 0.84, p + w * 0.80)
        cr.line_to(p + w * 0.84, p + w * 0.38)
        cr.line_to(cx, p + w * 0.42)
        cr.move_to(cx, p + w * 0.42)
        cr.line_to(cx, p + w * 0.84)
        cr.stroke()
        cr.set_source_rgb(*rim)
        cr.arc(cx, p + w * 0.28, w * 0.15, math.pi * 1.15, math.pi * 1.85)
        cr.stroke()
        cr.arc(cx, p + w * 0.24, max(1.5, w * 0.055), 0, math.tau)
        cr.fill()
    elif app_id == "gem_sr71_flight":
        cr.set_source_rgb(*fg)
        cr.move_to(cx, p + w * 0.12)
        cr.line_to(p + w * 0.84, p + w * 0.78)
        cr.line_to(cx, p + w * 0.68)
        cr.line_to(p + w * 0.16, p + w * 0.78)
        cr.close_path()
        cr.stroke()
        cr.set_source_rgb(*rim)
        cr.move_to(cx - w * 0.22, p + w * 0.56)
        cr.line_to(cx - w * 0.22, p + w * 0.84)
        cr.move_to(cx + w * 0.22, p + w * 0.56)
        cr.line_to(cx + w * 0.22, p + w * 0.84)
        cr.stroke()
    elif app_id == "universe_map":
        cr.set_source_rgb(*fg)
        cr.arc(cx, cy, w * 0.19, 0, math.tau)
        cr.stroke()
        cr.set_source_rgb(*rim)
        cr.save()
        cr.translate(cx, cy)
        cr.rotate(-0.42)
        cr.scale(1.0, 0.36)
        cr.arc(0, 0, w * 0.41, 0, math.tau)
        cr.restore()
        cr.stroke()
    elif app_id in ("cern_hci", "cern_metacog"):
        cr.set_source_rgb(*fg)
        cr.arc(cx, cy, w * 0.36, 0, math.tau)
        cr.stroke()
        cr.set_source_rgb(*rim)
        cr.arc(cx, cy, w * 0.18, 0, math.tau)
        cr.stroke()
        cr.move_to(p + w * 0.16, cy)
        cr.line_to(p + w * 0.84, cy)
        cr.move_to(cx, p + w * 0.16)
        cr.line_to(cx, p + w * 0.84)
        cr.stroke()
    elif app_id == "gem_bio_helix":
        cr.set_source_rgb(*fg)
        cr.move_to(p + w * 0.28, p + w * 0.16)
        cr.curve_to(p + w * 0.74, p + w * 0.36, p + w * 0.26, p + w * 0.64, p + w * 0.72, p + w * 0.84)
        cr.stroke()
        cr.set_source_rgb(*rim)
        cr.move_to(p + w * 0.72, p + w * 0.16)
        cr.curve_to(p + w * 0.26, p + w * 0.36, p + w * 0.74, p + w * 0.64, p + w * 0.28, p + w * 0.84)
        cr.stroke()
    elif app_id in ("spectral", "gem_bandpass", "atau_proxy", "omr_suite", "fieldglass"):
        cr.set_source_rgb(*fg)
        cr.move_to(cx, p + w * 0.16)
        cr.line_to(p + w * 0.82, p + w * 0.80)
        cr.line_to(p + w * 0.18, p + w * 0.80)
        cr.close_path()
        cr.stroke()
        cr.set_source_rgb(*rim)
        cr.move_to(p + w * 0.08, cy + w * 0.02)
        cr.line_to(cx - w * 0.06, cy + w * 0.02)
        cr.move_to(cx + w * 0.08, cy - w * 0.04)
        cr.line_to(p + w * 0.90, cy - w * 0.15)
        cr.move_to(cx + w * 0.10, cy + w * 0.06)
        cr.line_to(p + w * 0.90, cy + w * 0.15)
        cr.stroke()
    elif app_id in ("aimap", "gem_bug_radar", "visorbishop", "visorgraph", "visorbait", "bare"):
        cr.set_source_rgb(*fg)
        cr.arc(cx, cy, w * 0.36, 0, math.tau)
        cr.stroke()
        cr.arc(cx, cy, w * 0.19, 0, math.tau)
        cr.stroke()
        cr.set_source_rgb(*rim)
        cr.move_to(cx, cy)
        cr.line_to(cx + w * 0.28, cy - w * 0.22)
        cr.stroke()
        cr.arc(cx + w * 0.21, cy - w * 0.15, max(1.6, w * 0.055), 0, math.tau)
        cr.fill()
    elif app_id in ("kevlar", "nuclide_cryptogate", "nuclide_workbench", "ablation_edge", "avf_doctor", "esim_sgp22_lint"):
        cr.set_source_rgb(*rim)
        cr.move_to(cx, p + w * 0.12)
        cr.line_to(p + w * 0.84, p + w * 0.28)
        cr.line_to(p + w * 0.78, p + w * 0.68)
        cr.line_to(cx, p + w * 0.88)
        cr.line_to(p + w * 0.22, p + w * 0.68)
        cr.line_to(p + w * 0.16, p + w * 0.28)
        cr.close_path()
        cr.stroke()
        cr.set_source_rgb(*fg)
        cr.rectangle(cx - w * 0.12, cy - w * 0.02, w * 0.24, w * 0.20)
        cr.stroke()
    elif app_id in ("betterconnect", "upload_video"):
        cr.set_source_rgb(*rim)
        cr.move_to(cx - w * 0.12, cy - w * 0.18)
        cr.line_to(cx + w * 0.19, cy)
        cr.line_to(cx - w * 0.12, cy + w * 0.18)
        cr.close_path()
        cr.fill()
        cr.set_source_rgb(*fg)
        cr.arc(cx, cy, w * 0.34, -math.pi * 0.32, math.pi * 0.32)
        cr.stroke()
        cr.arc(cx, cy, w * 0.34, math.pi * 0.68, math.pi * 1.32)
        cr.stroke()
    elif app_id in ("core47_ai", "cpm68k_kernel", "mpm_frontier", "fsmgdos_vdi", "lcb_superlevel_gate", "kildall_frontier", "gem_foundry", "bicameral_llm_os"):
        cr.set_source_rgb(*fg)
        cr.rectangle(p + w * 0.24, p + w * 0.24, w * 0.52, w * 0.52)
        cr.stroke()
        cr.set_source_rgb(*rim)
        cr.rectangle(p + w * 0.38, p + w * 0.38, w * 0.24, w * 0.24)
        cr.fill()
    elif app_id == "zoe_voice":
        for idx, (bx, bh) in enumerate(((-0.26, 0.15), (-0.13, 0.26), (0.0, 0.34), (0.13, 0.25), (0.26, 0.15))):
            cr.set_source_rgb(*(rim if idx % 2 == 0 else fg))
            cr.move_to(cx + w * bx, cy - w * bh)
            cr.line_to(cx + w * bx, cy + w * bh)
            cr.stroke()
    elif app_id in ("zoe_desktop", "zoe_aza", "zoe_frontier_os", "zoe_creative_8pack", "zoe_metacog_gate", "gem_sanctuary"):
        cr.set_source_rgb(*fg)
        for k in range(6):
            ang = math.radians(60 * k - 30)
            hx = cx + w * 0.35 * math.cos(ang)
            hy = cy + w * 0.35 * math.sin(ang)
            if k == 0:
                cr.move_to(hx, hy)
            else:
                cr.line_to(hx, hy)
        cr.close_path()
        cr.stroke()
        cr.set_source_rgb(*rim)
        cr.arc(cx, cy, w * 0.12, 0, math.tau)
        cr.fill()
    elif app_id in ("gem_computer", "gem_reactor", "maison_zoe_hardware", "brain_gem", "gem_helen"):
        cr.set_source_rgb(*fg)
        cr.rectangle(p + w * 0.16, p + w * 0.18, w * 0.68, w * 0.46)
        cr.stroke()
        cr.move_to(cx - w * 0.16, p + w * 0.80)
        cr.line_to(cx + w * 0.16, p + w * 0.80)
        cr.stroke()
        cr.set_source_rgb(*rim)
        cr.arc(cx, p + w * 0.41, w * 0.10, 0, math.tau)
        cr.fill()
    elif app_id in ("nuclide_papers", "poetry_geometry", "pdf_signature_toolkit"):
        cr.set_source_rgb(*fg)
        cr.move_to(p + w * 0.22, p + w * 0.14)
        cr.line_to(p + w * 0.62, p + w * 0.14)
        cr.line_to(p + w * 0.78, p + w * 0.30)
        cr.line_to(p + w * 0.78, p + w * 0.86)
        cr.line_to(p + w * 0.22, p + w * 0.86)
        cr.close_path()
        cr.stroke()
        cr.set_source_rgb(*rim)
        cr.arc(p + w * 0.60, p + w * 0.72, w * 0.08, 0, math.tau)
        cr.fill()
    elif app_id in ("cisco_vpn", "forticlient_vpn", "cisco_packet_tracer", "cisco_webex", "cisco_cml", "netsec_lab", "cisco_talos", "cisco_devnet", "cisco_meraki", "cisco_duo", "cisco_umbrella", "cisco_thousandeyes", "cisco_u", "fortiguard_labs", "fortinet_docs"):
        cr.set_source_rgb(*rim)
        cr.move_to(cx, p + w * 0.12)
        cr.line_to(p + w * 0.84, p + w * 0.28)
        cr.line_to(p + w * 0.78, p + w * 0.68)
        cr.line_to(cx, p + w * 0.88)
        cr.line_to(p + w * 0.22, p + w * 0.68)
        cr.line_to(p + w * 0.16, p + w * 0.28)
        cr.close_path()
        cr.stroke()
        cr.set_source_rgb(*fg)
        for bx in (-0.18, -0.06, 0.06, 0.18):
            bh = 0.20 if abs(bx) < 0.10 else 0.12
            cr.move_to(cx + w * bx, cy - w * bh)
            cr.line_to(cx + w * bx, cy + w * bh)
        cr.stroke()
    elif app_id == "software_updater":
        cr.set_source_rgb(*rim)
        cr.arc(cx, cy, w * 0.34, -math.pi * 0.82, -math.pi * 0.15)
        cr.stroke()
        cr.arc(cx, cy, w * 0.34, math.pi * 0.18, math.pi * 0.85)
        cr.stroke()
        cr.set_source_rgb(*fg)
        cr.move_to(cx, cy + w * 0.16)
        cr.line_to(cx, cy - w * 0.15)
        cr.move_to(cx - w * 0.12, cy - w * 0.04)
        cr.line_to(cx, cy - w * 0.16)
        cr.line_to(cx + w * 0.12, cy - w * 0.04)
        cr.stroke()
    elif app_id == "oreilly_learn":
        cr.set_line_width(max(1.8, s * 0.075))
        cr.set_source_rgb(*fg)
        cr.arc(cx, cy + w * 0.02, w * 0.27, 0, math.tau)
        cr.stroke()
        cr.set_source_rgb(*rim)
        cr.arc(cx + w * 0.22, cy - w * 0.20, max(1.5, w * 0.065), 0, math.tau)
        cr.fill()
        _rounded_rect(cr, cx - w * 0.11, cy - w * 0.04, w * 0.22, w * 0.12, max(1.0, s * 0.03))
        cr.fill()
    elif app_id == "gutenberg_library":
        cr.set_line_width(max(1.6, s * 0.055))
        cr.set_source_rgb(*fg)
        cr.move_to(cx, cy + w * 0.28)
        cr.line_to(cx - w * 0.30, cy + w * 0.20)
        cr.line_to(cx - w * 0.28, cy - w * 0.12)
        cr.line_to(cx, cy - w * 0.04)
        cr.line_to(cx + w * 0.28, cy - w * 0.12)
        cr.line_to(cx + w * 0.30, cy + w * 0.20)
        cr.close_path()
        cr.stroke()
        cr.move_to(cx, cy - w * 0.04)
        cr.line_to(cx, cy + w * 0.28)
        cr.stroke()
        cr.set_source_rgb(*rim)
        cr.arc(cx, cy - w * 0.08, w * 0.16, -math.pi * 0.78, -math.pi * 0.22)
        cr.stroke()
        cr.arc(cx, cy - w * 0.28, max(1.5, w * 0.055), 0, math.tau)
        cr.fill()
    elif app_id == "ibm":
        bar_h = max(1.1, w * 0.048)
        cr.set_source_rgb(*fg)
        for idx in range(8):
            by = cy - w * 0.34 + idx * (w * 0.095)
            is_cap = idx in (0, 1, 6, 7)
            is_mid = idx in (3, 4)
            if is_cap:
                cr.rectangle(cx - w * 0.38, by, w * 0.17, bar_h)
            else:
                cr.rectangle(cx - w * 0.34, by, w * 0.08, bar_h)
            if is_cap or is_mid:
                cr.rectangle(cx - w * 0.15, by, w * 0.24, bar_h)
            else:
                cr.rectangle(cx - w * 0.15, by, w * 0.08, bar_h)
                cr.rectangle(cx + w * 0.02, by, w * 0.08, bar_h)
            if idx == 2:
                cr.rectangle(cx + w * 0.15, by, w * 0.24, bar_h)
            else:
                cr.rectangle(cx + w * 0.15, by, w * 0.07, bar_h)
                cr.rectangle(cx + w * 0.32, by, w * 0.07, bar_h)
        cr.fill()
        cr.set_source_rgb(*rim)
        cr.rectangle(cx - w * 0.36, cy + w * 0.40, w * 0.72, max(1.2, w * 0.04))
        cr.fill()
    elif app_id in ("apple_app_store", "graphene_app_store", "tiktok", "x_com", "instagram", "doordash", "ebay", "white_house", "profiles"):
        cr.set_source_rgb(*rim)
        cr.arc(cx, cy, w * 0.34, 0, math.tau)
        cr.stroke()
        cr.set_source_rgb(*fg)
        cr.move_to(cx - w * 0.16, cy - w * 0.16)
        cr.line_to(cx + w * 0.16, cy + w * 0.16)
        cr.move_to(cx + w * 0.16, cy - w * 0.16)
        cr.line_to(cx - w * 0.16, cy + w * 0.16)
        cr.stroke()
    elif app_id in EXPANSION_STORE_ICON_MOTIFS:
        _draw_expansion_store_motif(
            cr,
            EXPANSION_STORE_ICON_MOTIFS[app_id],
            p,
            w,
            s,
            cx,
            cy,
            fg,
            rim,
            fg,
            optical=True,
        )
    elif app_id in REPO_HELIX_ICON_MOTIFS or app_id.startswith("repo_"):
        _draw_expansion_store_motif(
            cr,
            resolve_repo_helix_motif(app_id),
            p,
            w,
            s,
            cx,
            cy,
            fg,
            rim,
            fg,
            optical=True,
        )
    elif app_id == "action:popout":
        _rounded_rect(cr, p, p + w * 0.24, w * 0.68, w * 0.68, s * 0.06)
        cr.stroke()
        cr.move_to(cx, cy)
        cr.line_to(p + w * 0.94, p + w * 0.06)
        cr.move_to(p + w * 0.62, p + w * 0.06)
        cr.line_to(p + w * 0.94, p + w * 0.06)
        cr.line_to(p + w * 0.94, p + w * 0.38)
        cr.stroke()
    elif app_id == "action:gemz_os":
        cr.move_to(cx, p)
        cr.line_to(p + w, cy)
        cr.line_to(cx, p + w)
        cr.line_to(p, cy)
        cr.close_path()
        cr.stroke()
    else:
        _draw_expansion_store_motif(
            cr,
            resolve_repo_helix_motif(app_id),
            p,
            w,
            s,
            cx,
            cy,
            fg,
            rim,
            fg,
            optical=True,
        )

    cr.restore()


# ---------------------------------------------------------------------------
# Custom Local User Image Loader (Safe Squircle/Chamfer Mask + Fallback)
# ---------------------------------------------------------------------------

def _render_custom_image_into_context(
    cr: cairo.Context,
    image_path: str,
    px: int,
    sc: int,
    pack_id: str,
    accent: str,
    *,
    is_brand: bool = False,
) -> bool:
    """Load a local user image file and mask it cleanly into the active plate frame."""
    p = Path(image_path).expanduser()
    if not p.is_file():
        return False

    target_px = max(16, int(px) * max(1, int(sc)))
    loaded_surf: cairo.ImageSurface | None = None

    try:
        import gi

        gi.require_version("Gdk", "3.0")
        gi.require_version("GdkPixbuf", "2.0")
        from gi.repository import Gdk, GdkPixbuf

        pb = GdkPixbuf.Pixbuf.new_from_file(str(p))
        if pb is not None:
            pw, ph = pb.get_width(), pb.get_height()
            side = min(pw, ph)
            if side > 0:
                crop = pb.new_subpixbuf((pw - side) // 2, (ph - side) // 2, side, side)
                scaled = crop.scale_simple(target_px, target_px, GdkPixbuf.InterpType.BILINEAR)
                if scaled is not None:
                    tmp = cairo.ImageSurface(cairo.FORMAT_ARGB32, target_px, target_px)
                    tcr = cairo.Context(tmp)
                    Gdk.cairo_set_source_pixbuf(tcr, scaled, 0.0, 0.0)
                    tcr.paint()
                    loaded_surf = tmp
    except Exception:
        loaded_surf = None

    if loaded_surf is None:
        try:
            from PIL import Image, ImageOps

            im = ImageOps.exif_transpose(Image.open(str(p))).convert("RGBA")
            side = min(im.width, im.height)
            left = (im.width - side) // 2
            top = (im.height - side) // 2
            im = im.crop((left, top, left + side, top + side)).resize(
                (target_px, target_px),
                Image.Resampling.LANCZOS,
            )
            # Convert RGBA -> Cairo premultiplied BGRA
            r, g, b, a = im.split()
            bgra = Image.merge("RGBA", (b, g, r, a)).tobytes()
            buf = bytearray(bgra)
            loaded_surf = cairo.ImageSurface.create_for_data(
                buf,
                cairo.FORMAT_ARGB32,
                target_px,
                target_px,
                target_px * 4,
            )
            # Keep buffer alive by copying onto owned surface
            owned = cairo.ImageSurface(cairo.FORMAT_ARGB32, target_px, target_px)
            ocr = cairo.Context(owned)
            ocr.set_source_surface(loaded_surf, 0, 0)
            ocr.paint()
            loaded_surf = owned
        except Exception:
            return False

    if loaded_surf is None:
        return False

    pad = max(1.0, px * 0.04)
    box = float(px) - 2.0 * pad
    spec = GEM_ICON_PACK_BY_ID.get(pack_id, GEM_ICON_PACK_BY_ID[DEFAULT_ICON_PACK])
    acc = _accent_rgb(accent)

    cr.save()
    if spec.frame_style in ("chamfer_dark", "litho_plate"):
        _chamfered_rect(cr, pad, pad, box, box, max(2.2, box * 0.125))
    else:
        _rounded_rect(cr, pad, pad, box, box, box * 0.22)
    cr.clip()
    cr.save()
    cr.translate(pad, pad)
    cr.scale(box / float(target_px), box / float(target_px))
    cr.set_source_surface(loaded_surf, 0.0, 0.0)
    cr.paint()
    cr.restore()
    cr.restore()

    # Crisp frame rim around custom photo/icon (brand icons use a clean neutral hairline rim)
    if spec.frame_style in ("chamfer_dark", "litho_plate"):
        _chamfered_rect(cr, pad, pad, box, box, max(2.2, box * 0.125))
    else:
        _rounded_rect(cr, pad, pad, box, box, box * 0.22)
    if is_brand:
        cr.set_line_width(max(0.9, px * 0.022))
        if spec.frame_style == "litho_plate":
            cr.set_source_rgba(0.10, 0.12, 0.16, 0.26)
        else:
            cr.set_source_rgba(1.0, 1.0, 1.0, 0.18)
    else:
        cr.set_line_width(max(1.1, px * 0.032))
        cr.set_source_rgba(acc[0], acc[1], acc[2], 0.85)
    cr.stroke()
    return True


# ---------------------------------------------------------------------------
# Public Entrypoints: Icon Surface & Canvas Backdrop Renderers
# ---------------------------------------------------------------------------

BUILTIN_BRAND_ICON_FILES: dict[str, Path] = {
    # Page 3: AI, Cloud, Developer Hubs, Stores & Web Compartments
    "antigravity": _BRAND_ICONS_DIR / "antigravity.png",
    "gemini": _BRAND_ICONS_DIR / "gemini.png",
    "youtube": _BRAND_ICONS_DIR / "youtube.png",
    "google_play": _BRAND_ICONS_DIR / "google_play.png",
    "claude": _BRAND_ICONS_DIR / "claude.png",
    "codex": _BRAND_ICONS_DIR / "codex.png",
    "perplexity": _BRAND_ICONS_DIR / "perplexity.png",
    "grok": _BRAND_ICONS_DIR / "grok.png",
    "copilot": _BRAND_ICONS_DIR / "copilot.png",
    "amazon": _BRAND_ICONS_DIR / "amazon.png",
    "apple_app_store": _BRAND_ICONS_DIR / "apple_app_store.png",
    "graphene_app_store": _BRAND_ICONS_DIR / "graphene_app_store.png",
    "tiktok": _BRAND_ICONS_DIR / "tiktok.png",
    "x_com": _BRAND_ICONS_DIR / "x_com.png",
    "instagram": _BRAND_ICONS_DIR / "instagram.png",
    "doordash": _BRAND_ICONS_DIR / "doordash.png",
    "ebay": _BRAND_ICONS_DIR / "ebay.png",
    "white_house": _BRAND_ICONS_DIR / "white_house.png",
    "huggingface": _BRAND_ICONS_DIR / "huggingface.png",
    "github": _BRAND_ICONS_DIR / "github.png",
    # Page 4: Branded Desktop & Privacy Applications
    "excel": _BRAND_ICONS_DIR / "excel.png",
    "libreoffice": _BRAND_ICONS_DIR / "libreoffice.png",
    "vlc": _BRAND_ICONS_DIR / "vlc.png",
    "brave": _BRAND_ICONS_DIR / "brave.png",
    "tor_browser": _BRAND_ICONS_DIR / "tor_browser.png",
    "mullvad_vpn": _BRAND_ICONS_DIR / "mullvad_vpn.png",
    "cisco_vpn": _BRAND_ICONS_DIR / "cisco_vpn.png",
    "forticlient_vpn": _BRAND_ICONS_DIR / "forticlient_vpn.png",
    "cisco_packet_tracer": _BRAND_ICONS_DIR / "cisco_packet_tracer.png",
    "cisco_webex": _BRAND_ICONS_DIR / "cisco_webex.png",
    "cisco_cml": _BRAND_ICONS_DIR / "cisco_cml.png",
    "netsec_lab": _BRAND_ICONS_DIR / "netsec_lab.png",
    "vim": _BRAND_ICONS_DIR / "vim.png",
    "transmission": _BRAND_ICONS_DIR / "transmission.png",
    # App Center Optional Store Catalog Web Apps
    "arxiv_reader": _BRAND_ICONS_DIR / "arxiv_reader.png",
    "cisco_devnet": _BRAND_ICONS_DIR / "cisco_devnet.png",
    "cisco_duo": _BRAND_ICONS_DIR / "cisco_duo.png",
    "cisco_meraki": _BRAND_ICONS_DIR / "cisco_meraki.png",
    "cisco_talos": _BRAND_ICONS_DIR / "cisco_talos.png",
    "cisco_thousandeyes": _BRAND_ICONS_DIR / "cisco_thousandeyes.png",
    "cisco_u": _BRAND_ICONS_DIR / "cisco_u.png",
    "cisco_umbrella": _BRAND_ICONS_DIR / "cisco_umbrella.png",
    "colab_notebooks": _BRAND_ICONS_DIR / "colab_notebooks.png",
    "desmos_graphing": _BRAND_ICONS_DIR / "desmos_graphing.png",
    "excalidraw_board": _BRAND_ICONS_DIR / "excalidraw_board.png",
    "fortiguard_labs": _BRAND_ICONS_DIR / "fortiguard_labs.png",
    "fortinet_docs": _BRAND_ICONS_DIR / "fortinet_docs.png",
    "hacker_news": _BRAND_ICONS_DIR / "hacker_news.png",
    "proton_mail": _BRAND_ICONS_DIR / "proton_mail.png",
    "pubmed_bench": _BRAND_ICONS_DIR / "pubmed_bench.png",
    "wikipedia_ref": _BRAND_ICONS_DIR / "wikipedia_ref.png",
}

BUILTIN_APP_ICON_FILES: dict[str, Path] = {
    "zoe": _ICONS_DIR / "zoe-app-icon.png",
    "lume": _ICONS_DIR / "lume-app-icon.png",
    "action:gemz_os": _ICONS_DIR / "rome-os-app-icon.png",
    "rome_os": _ICONS_DIR / "rome-os-app-icon.png",
    "dr_suite": _DR_ICONS_DIR / "gem3ico.png",
    "safeconvert": _ICONS_DIR / "safeconvert-app-icon.png",
    "ablation": _ICONS_DIR / "ablation-app-icon.png",
    "everyome": _ICONS_DIR / "everyome-app-icon.png",
    "oreilly_learn": _ICONS_DIR / "gem-oreilly-app-icon.png",
    "gem_oreilly": _ICONS_DIR / "gem-oreilly-app-icon.png",
    "gutenberg_library": _ICONS_DIR / "gem-gutenberg-app-icon.png",
    "gutenberg": _ICONS_DIR / "gem-gutenberg-app-icon.png",
    "ibm": _ICONS_DIR / "gem-ibm-app-icon.png",
    "ibm_hub": _ICONS_DIR / "gem-ibm-app-icon.png",
    "cisco": _ICONS_DIR / "gem-cisco-app-icon.png",
    "fortinet": _ICONS_DIR / "gem-fortinet-app-icon.png",
    "darpa_internet": _ICONS_DIR / "gem-darpa-internet-app-icon.png",
    "internet": _ICONS_DIR / "gem-darpa-internet-app-icon.png",
    "research_partner": _ICONS_DIR / "sanctuary-app-icon.png",
    **BUILTIN_BRAND_ICON_FILES,
}


def render_packed_app_icon(
    app_id: str,
    accent: str = "blue",
    *,
    size: int = 54,
    scale: int = 1,
    pack_id: str | None = None,
    app_looks: Mapping[str, str] | None = None,
) -> cairo.ImageSurface:
    """Render one GEM app icon using the chosen global App Look or per-app override."""
    sc = max(1, int(scale))
    px = max(16, int(size))
    aid = str(app_id or "").strip()
    eff_pack, custom_path = resolve_app_look(aid, global_pack=pack_id, app_looks=app_looks)
    has_explicit_override = (
        isinstance(app_looks, Mapping)
        and normalize_app_look_override(app_looks.get(aid)) is not None
    )
    is_brand = False
    if not custom_path and not has_explicit_override:
        builtin_img = BUILTIN_APP_ICON_FILES.get(aid)
        if builtin_img is not None and builtin_img.is_file():
            custom_path = str(builtin_img)
            is_brand = aid in BUILTIN_BRAND_ICON_FILES

    mtime = 0
    if custom_path:
        try:
            mtime = int(os.stat(custom_path).st_mtime_ns)
        except OSError:
            mtime = -1

    cache_key = (aid, accent, px, sc, eff_pack, custom_path or "", mtime, is_brand)
    cached = _ICON_CACHE.get(cache_key)
    if cached is not None:
        _ICON_CACHE.move_to_end(cache_key)
        return cached

    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, px * sc, px * sc)
    surf.set_device_scale(float(sc), float(sc))
    cr = cairo.Context(surf)
    cr.set_antialias(cairo.ANTIALIAS_BEST)

    drew_custom = False
    if custom_path:
        drew_custom = _render_custom_image_into_context(
            cr, custom_path, px, sc, eff_pack, accent, is_brand=is_brand
        )

    if not drew_custom:
        colors = _pack_colors(eff_pack, accent)
        _draw_plate_frame(cr, eff_pack, accent, float(px), colors)
        spec = GEM_ICON_PACK_BY_ID.get(eff_pack, GEM_ICON_PACK_BY_ID[DEFAULT_ICON_PACK])
        if spec.style_family == "optical":
            _draw_optical_glyph(cr, app_id, float(px), colors["ink"], colors["rim"])
        else:
            _draw_presentation_glyph(
                cr,
                app_id,
                float(px),
                colors,
                wireframe=(eff_pack == "presentation_blueprint"),
                transparent_cutouts=(spec.frame_style == "none"),
            )

    _ICON_CACHE[cache_key] = surf
    while len(_ICON_CACHE) > _ICON_CACHE_MAX:
        _ICON_CACHE.popitem(last=False)
    return surf


def _parse_hex_rgb(raw: str | None) -> tuple[float, float, float] | None:
    s = str(raw or "").strip()
    if len(s) == 7 and s.startswith("#"):
        try:
            return (int(s[1:3], 16) / 255.0, int(s[3:5], 16) / 255.0, int(s[5:7], 16) / 255.0)
        except ValueError:
            return None
    return None


def _load_cover_wallpaper_pixbuf(img_path: str, w: int, h: int) -> Any:
    resolved = resolve_wallpaper_path(img_path)
    if not resolved:
        return None
    p = Path(resolved).expanduser()
    if not p.is_file():
        return None
    try:
        mtime = int(p.stat().st_mtime)
    except OSError:
        return None
    key = (str(p), int(w), int(h), mtime)
    if key in _BG_IMG_CACHE:
        _BG_IMG_CACHE.move_to_end(key)
        return _BG_IMG_CACHE[key]
    try:
        import gi

        gi.require_version("GdkPixbuf", "2.0")
        from gi.repository import GdkPixbuf

        pb = GdkPixbuf.Pixbuf.new_from_file(str(p))
        pw, ph = max(1, pb.get_width()), max(1, pb.get_height())
        scale = max(w / float(pw), h / float(ph))
        sw, sh = max(1, int(round(pw * scale))), max(1, int(round(ph * scale)))
        scaled = pb.scale_simple(sw, sh, GdkPixbuf.InterpType.BILINEAR)
        if scaled is None:
            return None
        ox = max(0, (sw - w) // 2)
        oy = max(0, (sh - h) // 2)
        cropped = scaled.new_subpixbuf(ox, oy, min(w, sw - ox), min(h, sh - oy))
        _BG_IMG_CACHE[key] = cropped
        while len(_BG_IMG_CACHE) > _BG_IMG_CACHE_MAX:
            _BG_IMG_CACHE.popitem(last=False)
        return cropped
    except Exception:
        return None


def draw_canvas_backdrop(
    cr: cairo.Context,
    width: float,
    height: float,
    backdrop_id: str,
    *,
    ink: tuple[float, float, float] = (0.93, 0.95, 0.98),
    bg_color: str = "",
    bg_image: str = "",
    bg_dim: float = 0.45,
    pattern: str = "",
) -> None:
    """Draw optional custom solid color, cover wallpaper image, and architectural Canvas pattern."""
    if width < 24 or height < 24:
        return

    cr.save()
    # 1. Optional custom solid Canvas background color
    rgb = _parse_hex_rgb(bg_color)
    if rgb is not None:
        cr.set_source_rgb(rgb[0], rgb[1], rgb[2])
        cr.rectangle(0.0, 0.0, width, height)
        cr.fill()

    # 2. Optional custom local wallpaper image (aspect-fill cover + dim scrim)
    img_s = str(bg_image or "").strip()
    if img_s:
        pb = _load_cover_wallpaper_pixbuf(img_s, int(width), int(height))
        if pb is not None:
            try:
                import gi

                gi.require_version("Gdk", "3.0")
                from gi.repository import Gdk

                Gdk.cairo_set_source_pixbuf(cr, pb, 0.0, 0.0)
                cr.paint()
                dim_a = max(0.0, min(0.90, float(bg_dim)))
                if dim_a > 0.005:
                    cr.set_source_rgba(0.04, 0.045, 0.06, dim_a)
                    cr.rectangle(0.0, 0.0, width, height)
                    cr.fill()
            except Exception:
                pass

    # 3. Optional architectural drafting pattern
    raw_pat = str(pattern or "").strip()
    bid = raw_pat if raw_pat in ALL_CANVAS_PATTERN_IDS else normalize_canvas_backdrop_id(backdrop_id)
    if bid == "clean":
        cr.restore()
        return

    if bid == "grid_87":
        # Subtle GRID_P.PTG-inspired perspective vanishing-point horizon grid across bottom 45%
        horizon_y = height * 0.56
        vx = width * 0.50
        vy = height * 0.34
        cr.set_line_width(1.0)
        # Horizon rule
        cr.set_source_rgba(ink[0], ink[1], ink[2], 0.08)
        cr.move_to(16.0, horizon_y)
        cr.line_to(width - 16.0, horizon_y)
        cr.stroke()
        # Exponentially spaced depth horizontals
        for i in range(1, 9):
            t = (i / 8.0) ** 1.65
            y = horizon_y + (height - horizon_y - 12.0) * t
            cr.set_source_rgba(ink[0], ink[1], ink[2], 0.045 + 0.04 * t)
            cr.move_to(16.0, y)
            cr.line_to(width - 16.0, y)
            cr.stroke()
        # Perspective rays fanning from vanishing point
        cr.set_source_rgba(ink[0], ink[1], ink[2], 0.065)
        for k in range(-7, 8):
            bx = vx + k * (width * 0.14)
            ratio = (horizon_y - vy) / max(1.0, height - vy)
            hx = vx + (bx - vx) * ratio
            cr.move_to(hx, horizon_y)
            cr.line_to(bx, height - 10.0)
        cr.stroke()

    elif bid == "frame_87":
        # Subtle BORDR10/BORDR11 chamfered double-rule drafting frame with corner registration pips
        m = 16.0
        fw, fh = max(10.0, width - 2 * m), max(10.0, height - 2 * m)
        cham = 16.0
        _chamfered_rect(cr, m, m, fw, fh, cham)
        cr.set_line_width(1.2)
        cr.set_source_rgba(ink[0], ink[1], ink[2], 0.11)
        cr.stroke()

        _chamfered_rect(cr, m + 5.0, m + 5.0, max(4.0, fw - 10.0), max(4.0, fh - 10.0), 12.0)
        cr.set_line_width(0.8)
        cr.set_source_rgba(ink[0], ink[1], ink[2], 0.065)
        cr.stroke()

        pip = 4.0
        for px0, py0, col in (
            (m + 9.0, m + 9.0, (0.23, 0.51, 0.96)),
            (m + fw - 13.0, m + 9.0, (0.93, 0.28, 0.60)),
            (m + 9.0, m + fh - 13.0, (0.23, 0.51, 0.96)),
            (m + fw - 13.0, m + fh - 13.0, (0.93, 0.28, 0.60)),
        ):
            cr.set_source_rgba(col[0], col[1], col[2], 0.34)
            cr.rectangle(px0, py0, pip, pip)
            cr.fill()

    elif bid == "dots":
        step = 24.0
        cr.set_source_rgba(ink[0], ink[1], ink[2], 0.11)
        y = 18.0
        while y < height - 10.0:
            x = 18.0
            while x < width - 10.0:
                cr.arc(x, y, 1.05, 0.0, 2.0 * math.pi)
                cr.fill()
                x += step
            y += step

    elif bid == "iso":
        cr.set_line_width(0.75)
        cr.set_source_rgba(ink[0], ink[1], ink[2], 0.055)
        step = 42.0
        slope = math.tan(math.radians(30.0))
        span = width + height * 2.0
        x = -height * 1.5
        while x < span:
            cr.move_to(x, 0.0)
            cr.line_to(x + height / slope, height)
            cr.move_to(x, 0.0)
            cr.line_to(x - height / slope, height)
            x += step
        cr.stroke()

    elif bid == "vignette":
        g1 = cairo.RadialGradient(width * 0.22, height * 0.22, 10.0, width * 0.22, height * 0.22, max(width, height) * 0.65)
        g1.add_color_stop_rgba(0.0, 0.23, 0.51, 0.96, 0.10)
        g1.add_color_stop_rgba(1.0, 0.23, 0.51, 0.96, 0.0)
        cr.set_source(g1)
        cr.rectangle(0.0, 0.0, width, height)
        cr.fill()

        g2 = cairo.RadialGradient(width * 0.78, height * 0.76, 10.0, width * 0.78, height * 0.76, max(width, height) * 0.65)
        g2.add_color_stop_rgba(0.0, 0.93, 0.28, 0.60, 0.10)
        g2.add_color_stop_rgba(1.0, 0.93, 0.28, 0.60, 0.0)
        cr.set_source(g2)
        cr.rectangle(0.0, 0.0, width, height)
        cr.fill()

    cr.restore()
