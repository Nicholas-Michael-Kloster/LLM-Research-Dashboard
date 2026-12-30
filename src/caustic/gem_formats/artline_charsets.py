"""Clean-room Digital Research Artline 2.0 Appendix A Character Sets, Appendix C Font IDs,
and .CNF / Font-Weight Encoding Specifications.

Codifies the complete 224-slot (decimal 32..255) character tables from the
Artline Utilities Guide (Aug 1990) Appendix A (pp. A-2..A-3):
  - International (186 populated slots: 32..126, 128..218)
  - Symbol, Font ID 128 (187 populated slots: 33..126, 161..239, 241..254)
  - Wombats, Font ID 129 binary / 131 manual alias (201 populated slots:
    33..126, 129..142 ornamental brackets, 161..239, 241..254)

Also codifies:
  - Appendix C (pp. C-1..C-3): 86 canonical Artline / GEM / Ventura Font IDs (1..131)
  - User Reference Guide Appendix A (p. A-1): 11 Resident PostScript font substitutions
  - 3-bit font weight bitmask w = b_bold + 4 * b_italic in {0, 1, 4, 5}
  - Descending fallback Font ID recurrence ID_k = 255 - k
  - PostScript .CNF MARGINS 300-dpi device-unit conversion (u_dev = 300 * d_in)

Zero GTK imports, zero external dependencies, zero literal U+2014 em dashes.

Constitutional Invariants:
  advisory_only=True, clinical_action_authorized=False, cure_claim=False,
  wet_lab_validation_required=True, sentience_claimed=False,
  zoe_clone_claimed=False, l5_agi_qualified=False
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping
import unicodedata

CONSTITUTIONAL_INVARIANTS: dict[str, bool] = {
    "advisory_only": True,
    "clinical_action_authorized": False,
    "cure_claim": False,
    "wet_lab_validation_required": True,
    "sentience_claimed": False,
    "zoe_clone_claimed": False,
    "l5_agi_qualified": False,
}

ARTLINE_CHARSET_CONTRACT = "nuclide-artline-2.0-appendix-a-charsets/v1.0"

ARTLINE_CHARSET_INTERNATIONAL = "international"
ARTLINE_CHARSET_SYMBOL = "symbol"
ARTLINE_CHARSET_WOMBATS = "wombats"
VALID_ARTLINE_CHARSETS: tuple[str, ...] = (
    ARTLINE_CHARSET_INTERNATIONAL,
    ARTLINE_CHARSET_SYMBOL,
    ARTLINE_CHARSET_WOMBATS,
)

# Dual-profile dialect identifiers:
#   - "artline": Artline 2.0 Utilities Guide A-2/A-3 verbatim (slot 200 -> U+00C5 A-ring)
#   - "ventura_pt2": PT 2.0 psmono.pre /gemenvec & Ventura canon (slot 200 -> U+00C2 A-circumflex,
#                    slot 225 -> U+00DF sharp-s decode alias matching AA0100GV.VGA)
ARTLINE_DIALECT_ARTLINE = "artline"
ARTLINE_DIALECT_VENTURA_PT2 = "ventura_pt2"
VALID_ARTLINE_DIALECTS: tuple[str, ...] = (
    ARTLINE_DIALECT_ARTLINE,
    ARTLINE_DIALECT_VENTURA_PT2,
)
ARTLINE_PT2_SHARP_S_ALT_CODE: int = 225  # 0xE1 / 8#341 /germandbls in psmono.pre & AA0100GV.VGA

# Font IDs associated with non-International character sets
ARTLINE_SYMBOL_FONT_ID: int = 128
ARTLINE_WOMBATS_BINARY_FONT_ID: int = 129
ARTLINE_WOMBATS_MANUAL_ALIAS_FONT_ID: int = 131  # IBM Keycap in App C; aliased in Zoe suites
ARTLINE_SONATA_FONT_ID: int = 130
ARTLINE_FALLBACK_FONT_ID_START: int = 255

# PostScript .CNF MARGINS defaults (GUG p. B-5: 0.25 in = 75 device units => 300 dpi)
CNF_MARGIN_UNITS_PER_INCH: int = 300
PSMONO_CNF_MARGINS: tuple[int, int, int, int] = (75, 75, 75, 75)
PSCOLOR_CNF_MARGINS: tuple[int, int, int, int] = (75, 75, 300, 300)

# Font weight bitmask labels (GUG pp. 1-6, 1-8, B-4; RN3 p. 2-4; SUP2 p. 3-4)
ARTLINE_FONT_WEIGHT_NAMES: Mapping[int, str] = {
    0: "Roman",
    1: "Bold",
    4: "Italic",
    5: "Bold Italic",
}
FWARE_JOB_WEIGHT_TO_MASK: Mapping[str, int] = {
    "N": 0,  # Normal / Roman
    "B": 1,  # Bold
    "I": 4,  # Italic
    "T": 5,  # Bold Italic
}
CNF_PS_ATTR_TO_MASK: Mapping[str, int] = {
    "M": 0,   # Normal / Medium (GUG p. B-7)
    "N": 0,   # Normal alias
    "B": 1,   # Bold
    "I": 4,   # Italic
    "BI": 5,  # Bold Italic
}


@dataclass(frozen=True)
class ArtlineGlyphEntry:
    """Single verified Appendix A glyph slot in range 32..255."""

    code: int
    charset: str
    char: str
    codepoint: int
    name: str
    in_shipped_af4: bool = True
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "charset": self.charset,
            "char": self.char,
            "codepoint": f"U+{self.codepoint:04X}",
            "codepoint_int": self.codepoint,
            "name": self.name,
            "in_shipped_af4": self.in_shipped_af4,
            "notes": self.notes,
        }


def _uname(ch: str, fallback: str = "") -> str:
    if fallback:
        return fallback
    return unicodedata.name(ch, f"U+{ord(ch):04X}")


# ---------------------------------------------------------------------------
# 1. Artline 2.0 International Character Set (32..126, 128..218; 186 slots)
#    Visually verified at 300 dpi against Artline Utilities Guide pp. A-2..A-3.
# ---------------------------------------------------------------------------
_INTERNATIONAL_HIGH: dict[int, tuple[str, str]] = {
    128: ("\u00c7", ""),  # LATIN CAPITAL LETTER C WITH CEDILLA
    129: ("\u00fc", ""),  # LATIN SMALL LETTER U WITH DIAERESIS
    130: ("\u00e9", ""),  # LATIN SMALL LETTER E WITH ACUTE
    131: ("\u00e2", ""),  # LATIN SMALL LETTER A WITH CIRCUMFLEX
    132: ("\u00e4", ""),  # LATIN SMALL LETTER A WITH DIAERESIS
    133: ("\u00e0", ""),  # LATIN SMALL LETTER A WITH GRAVE
    134: ("\u00e5", ""),  # LATIN SMALL LETTER A WITH RING ABOVE
    135: ("\u00e7", ""),  # LATIN SMALL LETTER C WITH CEDILLA
    136: ("\u00ea", ""),  # LATIN SMALL LETTER E WITH CIRCUMFLEX
    137: ("\u00eb", ""),  # LATIN SMALL LETTER E WITH DIAERESIS
    138: ("\u00e8", ""),  # LATIN SMALL LETTER E WITH GRAVE
    139: ("\u00ef", ""),  # LATIN SMALL LETTER I WITH DIAERESIS
    140: ("\u00ee", ""),  # LATIN SMALL LETTER I WITH CIRCUMFLEX
    141: ("\u00ec", ""),  # LATIN SMALL LETTER I WITH GRAVE
    142: ("\u00c4", ""),  # LATIN CAPITAL LETTER A WITH DIAERESIS
    143: ("\u00c5", ""),  # LATIN CAPITAL LETTER A WITH RING ABOVE
    144: ("\u00c9", ""),  # LATIN CAPITAL LETTER E WITH ACUTE
    145: ("\u00e6", ""),  # LATIN SMALL LETTER AE
    146: ("\u00c6", ""),  # LATIN CAPITAL LETTER AE
    147: ("\u00f4", ""),  # LATIN SMALL LETTER O WITH CIRCUMFLEX
    148: ("\u00f6", ""),  # LATIN SMALL LETTER O WITH DIAERESIS
    149: ("\u00f2", ""),  # LATIN SMALL LETTER O WITH GRAVE
    150: ("\u00fb", ""),  # LATIN SMALL LETTER U WITH CIRCUMFLEX
    151: ("\u00f9", ""),  # LATIN SMALL LETTER U WITH GRAVE
    152: ("\u00ff", ""),  # LATIN SMALL LETTER Y WITH DIAERESIS
    153: ("\u00d6", ""),  # LATIN CAPITAL LETTER O WITH DIAERESIS
    154: ("\u00dc", ""),  # LATIN CAPITAL LETTER U WITH DIAERESIS
    155: ("\u00f8", ""),  # LATIN SMALL LETTER O WITH STROKE
    156: ("\u00a3", ""),  # POUND SIGN
    157: ("\u00d8", ""),  # LATIN CAPITAL LETTER O WITH STROKE
    158: ("\u00a4", ""),  # CURRENCY SIGN
    159: ("\u0192", ""),  # LATIN SMALL LETTER F WITH HOOK
    160: ("\u00e1", ""),  # LATIN SMALL LETTER A WITH ACUTE
    161: ("\u00ed", ""),  # LATIN SMALL LETTER I WITH ACUTE
    162: ("\u00f3", ""),  # LATIN SMALL LETTER O WITH ACUTE
    163: ("\u00fa", ""),  # LATIN SMALL LETTER U WITH ACUTE
    164: ("\u00f1", ""),  # LATIN SMALL LETTER N WITH TILDE
    165: ("\u00d1", ""),  # LATIN CAPITAL LETTER N WITH TILDE
    166: ("\u00aa", ""),  # FEMININE ORDINAL INDICATOR
    167: ("\u00ba", ""),  # MASCULINE ORDINAL INDICATOR
    168: ("\u00bf", ""),  # INVERTED QUESTION MARK
    169: ("\u201c", ""),  # LEFT DOUBLE QUOTATION MARK
    170: ("\u201d", ""),  # RIGHT DOUBLE QUOTATION MARK
    171: ("\u2039", ""),  # SINGLE LEFT-POINTING ANGLE QUOTATION MARK
    172: ("\u203a", ""),  # SINGLE RIGHT-POINTING ANGLE QUOTATION MARK
    173: ("\u00a1", ""),  # INVERTED EXCLAMATION MARK
    174: ("\u00ab", ""),  # LEFT-POINTING DOUBLE ANGLE QUOTATION MARK
    175: ("\u00bb", ""),  # RIGHT-POINTING DOUBLE ANGLE QUOTATION MARK
    176: ("\u00e3", ""),  # LATIN SMALL LETTER A WITH TILDE
    177: ("\u00f5", ""),  # LATIN SMALL LETTER O WITH TILDE
    178: ("\u00a5", ""),  # YEN SIGN
    179: ("\u00a2", ""),  # CENT SIGN
    180: ("\u0153", ""),  # LATIN SMALL LIGATURE OE
    181: ("\u0152", ""),  # LATIN CAPITAL LIGATURE OE
    182: ("\u00c0", ""),  # LATIN CAPITAL LETTER A WITH GRAVE
    183: ("\u00c3", ""),  # LATIN CAPITAL LETTER A WITH TILDE
    184: ("\u00d5", ""),  # LATIN CAPITAL LETTER O WITH TILDE
    185: ("\u00a7", ""),  # SECTION SIGN
    186: ("\u2021", ""),  # DOUBLE DAGGER
    187: ("\u2020", ""),  # DAGGER
    188: ("\u00b6", ""),  # PILCROW SIGN (Alt-188 example on GUG p. A-1)
    189: ("\u00a9", ""),  # COPYRIGHT SIGN
    190: ("\u00ae", ""),  # REGISTERED SIGN
    191: ("\u2122", ""),  # TRADE MARK SIGN
    192: ("\u201e", ""),  # DOUBLE LOW-9 QUOTATION MARK
    193: ("\u2026", ""),  # HORIZONTAL ELLIPSIS
    194: ("\u2030", ""),  # PER MILLE SIGN
    195: ("\u2022", ""),  # BULLET
    196: ("\u2013", ""),  # EN DASH
    197: ("\u2014", "EM DASH (Artline International slot 197)"),
    198: ("\u00b0", ""),  # DEGREE SIGN
    199: ("\u00c1", ""),  # LATIN CAPITAL LETTER A WITH ACUTE
    200: ("\u00c5", "Printed A-RING in GUG A-3 (Ventura International uses A-CIRCUMFLEX U+00C2)"),
    201: ("\u00c8", ""),  # LATIN CAPITAL LETTER E WITH GRAVE
    202: ("\u00ca", ""),  # LATIN CAPITAL LETTER E WITH CIRCUMFLEX
    203: ("\u00cb", ""),  # LATIN CAPITAL LETTER E WITH DIAERESIS
    204: ("\u00cc", ""),  # LATIN CAPITAL LETTER I WITH GRAVE
    205: ("\u00cd", ""),  # LATIN CAPITAL LETTER I WITH ACUTE
    206: ("\u00ce", ""),  # LATIN CAPITAL LETTER I WITH CIRCUMFLEX
    207: ("\u00cf", ""),  # LATIN CAPITAL LETTER I WITH DIAERESIS
    208: ("\u00d2", ""),  # LATIN CAPITAL LETTER O WITH GRAVE
    209: ("\u00d3", ""),  # LATIN CAPITAL LETTER O WITH ACUTE
    210: ("\u00d4", ""),  # LATIN CAPITAL LETTER O WITH CIRCUMFLEX
    211: ("\u0160", ""),  # LATIN CAPITAL LETTER S WITH CARON
    212: ("\u0161", ""),  # LATIN SMALL LETTER S WITH CARON
    213: ("\u00d9", ""),  # LATIN CAPITAL LETTER U WITH GRAVE
    214: ("\u00da", ""),  # LATIN CAPITAL LETTER U WITH ACUTE
    215: ("\u00db", ""),  # LATIN CAPITAL LETTER U WITH CIRCUMFLEX
    216: ("\u0178", ""),  # LATIN CAPITAL LETTER Y WITH DIAERESIS
    217: ("\u00df", "LATIN SMALL LETTER SHARP S (primary Eszett slot)"),
    218: ("\u00df", "LATIN SMALL LETTER SHARP S (alternate Eszett slot printed on GUG A-3)"),
}


# ---------------------------------------------------------------------------
# 2. Artline 2.0 Symbol Character Set (Font ID 128; 187 slots)
#    Exact 1-to-1 match with Adobe Standard Symbol Encoding across
#    33..126, 161..239, and 241..254.
# ---------------------------------------------------------------------------
_SYMBOL_RAW: dict[int, tuple[str, str]] = {
    33: ("!", ""),
    34: ("\u2200", ""),  # FOR ALL
    35: ("#", ""),
    36: ("\u2203", ""),  # THERE EXISTS
    37: ("%", ""),
    38: ("&", ""),
    39: ("\u220b", ""),  # CONTAINS AS MEMBER
    40: ("(", ""),
    41: (")", ""),
    42: ("\u2217", ""),  # ASTERISK OPERATOR
    43: ("+", ""),
    44: (",", ""),
    45: ("\u2212", ""),  # MINUS SIGN
    46: (".", ""),
    47: ("/", ""),
    48: ("0", ""),
    49: ("1", ""),
    50: ("2", ""),
    51: ("3", ""),
    52: ("4", ""),
    53: ("5", ""),
    54: ("6", ""),
    55: ("7", ""),
    56: ("8", ""),
    57: ("9", ""),
    58: (":", ""),
    59: (";", ""),
    60: ("<", ""),
    61: ("=", ""),
    62: (">", ""),
    63: ("?", ""),
    64: ("\u2245", ""),  # APPROXIMATELY EQUAL TO
    65: ("\u0391", ""),  # GREEK CAPITAL LETTER ALPHA
    66: ("\u0392", ""),  # GREEK CAPITAL LETTER BETA
    67: ("\u03a7", ""),  # GREEK CAPITAL LETTER CHI
    68: ("\u0394", ""),  # GREEK CAPITAL LETTER DELTA
    69: ("\u0395", ""),  # GREEK CAPITAL LETTER EPSILON
    70: ("\u03a6", ""),  # GREEK CAPITAL LETTER PHI
    71: ("\u0393", ""),  # GREEK CAPITAL LETTER GAMMA
    72: ("\u0397", ""),  # GREEK CAPITAL LETTER ETA
    73: ("\u0399", ""),  # GREEK CAPITAL LETTER IOTA
    74: ("\u03d1", ""),  # GREEK THETA SYMBOL
    75: ("\u039a", ""),  # GREEK CAPITAL LETTER KAPPA
    76: ("\u039b", ""),  # GREEK CAPITAL LETTER LAMDA
    77: ("\u039c", ""),  # GREEK CAPITAL LETTER MU
    78: ("\u039d", ""),  # GREEK CAPITAL LETTER NU
    79: ("\u039f", ""),  # GREEK CAPITAL LETTER OMICRON
    80: ("\u03a0", ""),  # GREEK CAPITAL LETTER PI
    81: ("\u0398", ""),  # GREEK CAPITAL LETTER THETA
    82: ("\u03a1", ""),  # GREEK CAPITAL LETTER RHO
    83: ("\u03a3", ""),  # GREEK CAPITAL LETTER SIGMA
    84: ("\u03a4", ""),  # GREEK CAPITAL LETTER TAU
    85: ("\u03a5", ""),  # GREEK CAPITAL LETTER UPSILON
    86: ("\u03c2", ""),  # GREEK SMALL LETTER FINAL SIGMA
    87: ("\u03a9", ""),  # GREEK CAPITAL LETTER OMEGA
    88: ("\u039e", ""),  # GREEK CAPITAL LETTER XI
    89: ("\u03a8", ""),  # GREEK CAPITAL LETTER PSI
    90: ("\u0396", ""),  # GREEK CAPITAL LETTER ZETA
    91: ("[", ""),
    92: ("\u2234", ""),  # THEREFORE
    93: ("]", ""),
    94: ("\u22a5", ""),  # UP TACK (PERPENDICULAR)
    95: ("_", ""),
    96: ("\u203e", "OVERLINE / RADICAL EXTENDER"),
    97: ("\u03b1", ""),  # GREEK SMALL LETTER ALPHA
    98: ("\u03b2", ""),  # GREEK SMALL LETTER BETA
    99: ("\u03c7", ""),  # GREEK SMALL LETTER CHI
    100: ("\u03b4", ""),  # GREEK SMALL LETTER DELTA
    101: ("\u03b5", ""),  # GREEK SMALL LETTER EPSILON
    102: ("\u03c6", ""),  # GREEK SMALL LETTER PHI
    103: ("\u03b3", ""),  # GREEK SMALL LETTER GAMMA
    104: ("\u03b7", ""),  # GREEK SMALL LETTER ETA
    105: ("\u03b9", ""),  # GREEK SMALL LETTER IOTA
    106: ("\u03d5", ""),  # GREEK PHI SYMBOL
    107: ("\u03ba", ""),  # GREEK SMALL LETTER KAPPA
    108: ("\u03bb", ""),  # GREEK SMALL LETTER LAMDA
    109: ("\u03bc", ""),  # GREEK SMALL LETTER MU
    110: ("\u03bd", ""),  # GREEK SMALL LETTER NU
    111: ("\u03bf", ""),  # GREEK SMALL LETTER OMICRON
    112: ("\u03c0", ""),  # GREEK SMALL LETTER PI
    113: ("\u03b8", ""),  # GREEK SMALL LETTER THETA
    114: ("\u03c1", ""),  # GREEK SMALL LETTER RHO
    115: ("\u03c3", ""),  # GREEK SMALL LETTER SIGMA
    116: ("\u03c4", ""),  # GREEK SMALL LETTER TAU
    117: ("\u03c5", ""),  # GREEK SMALL LETTER UPSILON
    118: ("\u03d6", ""),  # GREEK PI SYMBOL (OMEGA-PI)
    119: ("\u03c9", ""),  # GREEK SMALL LETTER OMEGA
    120: ("\u03be", ""),  # GREEK SMALL LETTER XI
    121: ("\u03c8", ""),  # GREEK SMALL LETTER PSI
    122: ("\u03b6", ""),  # GREEK SMALL LETTER ZETA
    123: ("{", ""),
    124: ("|", ""),
    125: ("}", ""),
    126: ("~", ""),
    161: ("\u03d2", ""),  # GREEK UPSILON WITH HOOK SYMBOL
    162: ("\u2032", ""),  # PRIME
    163: ("\u2264", ""),  # LESS-THAN OR EQUAL TO
    164: ("\u2044", ""),  # FRACTION SLASH
    165: ("\u221e", ""),  # INFINITY
    166: ("\u0192", ""),  # LATIN SMALL LETTER F WITH HOOK
    167: ("\u2663", ""),  # BLACK CLUB SUIT
    168: ("\u2666", ""),  # BLACK DIAMOND SUIT
    169: ("\u2665", ""),  # BLACK HEART SUIT
    170: ("\u2660", ""),  # BLACK SPADE SUIT
    171: ("\u2194", ""),  # LEFT RIGHT ARROW
    172: ("\u2190", ""),  # LEFTWARDS ARROW
    173: ("\u2191", ""),  # UPWARDS ARROW
    174: ("\u2192", ""),  # RIGHTWARDS ARROW
    175: ("\u2193", ""),  # DOWNWARDS ARROW
    176: ("\u00b0", ""),  # DEGREE SIGN
    177: ("\u00b1", ""),  # PLUS-MINUS SIGN
    178: ("\u2033", ""),  # DOUBLE PRIME
    179: ("\u2265", ""),  # GREATER-THAN OR EQUAL TO
    180: ("\u00d7", ""),  # MULTIPLICATION SIGN
    181: ("\u221d", ""),  # PROPORTIONAL TO
    182: ("\u2202", ""),  # PARTIAL DIFFERENTIAL
    183: ("\u2022", ""),  # BULLET
    184: ("\u00f7", ""),  # DIVISION SIGN
    185: ("\u2260", ""),  # NOT EQUAL TO
    186: ("\u2261", ""),  # IDENTICAL TO
    187: ("\u2248", ""),  # ALMOST EQUAL TO
    188: ("\u2026", ""),  # HORIZONTAL ELLIPSIS
    189: ("\u23d0", "VERTICAL LINE EXTENSION"),
    190: ("\u23af", "HORIZONTAL LINE EXTENSION"),
    191: ("\u21b5", ""),  # DOWNWARDS ARROW WITH CORNER LEFTWARDS
    192: ("\u2135", ""),  # ALEF SYMBOL
    193: ("\u2111", ""),  # BLACK-LETTER CAPITAL I (IMAGINARY PART)
    194: ("\u211c", ""),  # BLACK-LETTER CAPITAL R (REAL PART)
    195: ("\u2118", ""),  # SCRIPT CAPITAL P (WEIERSTRASS P)
    196: ("\u2297", ""),  # CIRCLED TIMES
    197: ("\u2295", ""),  # CIRCLED PLUS
    198: ("\u2205", ""),  # EMPTY SET
    199: ("\u2229", ""),  # INTERSECTION
    200: ("\u222a", ""),  # UNION
    201: ("\u2283", ""),  # SUPERSET OF
    202: ("\u2287", ""),  # SUPERSET OF OR EQUAL TO
    203: ("\u2284", ""),  # NOT A SUBSET OF
    204: ("\u2282", ""),  # SUBSET OF
    205: ("\u2286", ""),  # SUBSET OF OR EQUAL TO
    206: ("\u2208", ""),  # ELEMENT OF
    207: ("\u2209", ""),  # NOT AN ELEMENT OF
    208: ("\u2220", ""),  # ANGLE
    209: ("\u2207", ""),  # NABLA
    210: ("\u00ae", "REGISTERED SIGN (SERIF)"),
    211: ("\u00a9", "COPYRIGHT SIGN (SERIF)"),
    212: ("\u2122", "TRADE MARK SIGN (SERIF)"),
    213: ("\u220f", ""),  # N-ARY PRODUCT
    214: ("\u221a", ""),  # SQUARE ROOT
    215: ("\u22c5", ""),  # DOT OPERATOR
    216: ("\u00ac", ""),  # NOT SIGN
    217: ("\u2227", ""),  # LOGICAL AND
    218: ("\u2228", ""),  # LOGICAL OR
    219: ("\u21d4", ""),  # LEFT RIGHT DOUBLE ARROW
    220: ("\u21d0", ""),  # LEFTWARDS DOUBLE ARROW
    221: ("\u21d1", ""),  # UPWARDS DOUBLE ARROW
    222: ("\u21d2", ""),  # RIGHTWARDS DOUBLE ARROW
    223: ("\u21d3", ""),  # DOWNWARDS DOUBLE ARROW
    224: ("\u25ca", ""),  # LOZENGE
    225: ("\u2329", ""),  # LEFT-POINTING ANGLE BRACKET
    226: ("\u00ae", "REGISTERED SIGN (SANS SERIF)"),
    227: ("\u00a9", "COPYRIGHT SIGN (SANS SERIF)"),
    228: ("\u2122", "TRADE MARK SIGN (SANS SERIF)"),
    229: ("\u2211", ""),  # N-ARY SUMMATION
    230: ("\u239b", ""),  # LEFT PARENTHESIS UPPER HOOK
    231: ("\u239c", ""),  # LEFT PARENTHESIS EXTENSION
    232: ("\u239d", ""),  # LEFT PARENTHESIS LOWER HOOK
    233: ("\u23a1", ""),  # LEFT SQUARE BRACKET UPPER CORNER
    234: ("\u23a2", ""),  # LEFT SQUARE BRACKET EXTENSION
    235: ("\u23a3", ""),  # LEFT SQUARE BRACKET LOWER CORNER
    236: ("\u23a7", ""),  # LEFT CURLY BRACKET UPPER HOOK
    237: ("\u23a8", ""),  # LEFT CURLY BRACKET MIDDLE PIECE
    238: ("\u23a9", ""),  # LEFT CURLY BRACKET LOWER HOOK
    239: ("\u23aa", ""),  # CURLY BRACKET EXTENSION
    241: ("\u232a", ""),  # RIGHT-POINTING ANGLE BRACKET
    242: ("\u222b", ""),  # INTEGRAL
    243: ("\u2320", ""),  # TOP HALF INTEGRAL
    244: ("\u23ae", ""),  # INTEGRAL EXTENSION
    245: ("\u2321", ""),  # BOTTOM HALF INTEGRAL
    246: ("\u239e", ""),  # RIGHT PARENTHESIS UPPER HOOK
    247: ("\u239f", ""),  # RIGHT PARENTHESIS EXTENSION
    248: ("\u23a0", ""),  # RIGHT PARENTHESIS LOWER HOOK
    249: ("\u23a4", ""),  # RIGHT SQUARE BRACKET UPPER CORNER
    250: ("\u23a5", ""),  # RIGHT SQUARE BRACKET EXTENSION
    251: ("\u23a6", ""),  # RIGHT SQUARE BRACKET LOWER CORNER
    252: ("\u23ab", ""),  # RIGHT CURLY BRACKET UPPER HOOK
    253: ("\u23ac", ""),  # RIGHT CURLY BRACKET MIDDLE PIECE
    254: ("\u23ad", ""),  # RIGHT CURLY BRACKET LOWER HOOK
}


# ---------------------------------------------------------------------------
# 3. Artline 2.0 Wombats Character Set (Font ID 129 binary / 131 manual alias; 201 slots)
#    Exact 1-to-1 match with ITC Zapf Dingbats Encoding (33..126, 161..239, 241..254)
#    PLUS the 14 Zapf Dingbats Ornamental Brackets (129..142 -> U+2768..U+2775)
#    printed on GUG p. A-2 (note: shipped binary wombat.af4 omits 129..142).
# ---------------------------------------------------------------------------
_WOMBATS_RAW: dict[int, tuple[str, bool]] = {
    33: ("\u2701", True),
    34: ("\u2702", True),
    35: ("\u2703", True),
    36: ("\u2704", True),
    37: ("\u260e", True),
    38: ("\u2706", True),
    39: ("\u2707", True),
    40: ("\u2708", True),
    41: ("\u2709", True),
    42: ("\u261b", True),
    43: ("\u261e", True),
    44: ("\u270c", True),
    45: ("\u270d", True),
    46: ("\u270e", True),
    47: ("\u270f", True),
    48: ("\u2710", True),
    49: ("\u2711", True),
    50: ("\u2712", True),
    51: ("\u2713", True),
    52: ("\u2714", True),
    53: ("\u2715", True),
    54: ("\u2716", True),
    55: ("\u2717", True),
    56: ("\u2718", True),
    57: ("\u2719", True),
    58: ("\u271a", True),
    59: ("\u271b", True),
    60: ("\u271c", True),
    61: ("\u271d", True),
    62: ("\u271e", True),
    63: ("\u271f", True),
    64: ("\u2720", True),
    65: ("\u2721", True),
    66: ("\u2722", True),
    67: ("\u2723", True),
    68: ("\u2724", True),
    69: ("\u2725", True),
    70: ("\u2726", True),
    71: ("\u2727", True),
    72: ("\u2605", True),
    73: ("\u2729", True),
    74: ("\u272a", True),
    75: ("\u272b", True),
    76: ("\u272c", True),
    77: ("\u272d", True),
    78: ("\u272e", True),
    79: ("\u272f", True),
    80: ("\u2730", True),
    81: ("\u2731", True),
    82: ("\u2732", True),
    83: ("\u2733", True),
    84: ("\u2734", True),
    85: ("\u2735", True),
    86: ("\u2736", True),
    87: ("\u2737", True),
    88: ("\u2738", True),
    89: ("\u2739", True),
    90: ("\u273a", True),
    91: ("\u273b", True),
    92: ("\u273c", True),
    93: ("\u273d", True),
    94: ("\u273e", True),
    95: ("\u273f", True),
    96: ("\u2740", True),
    97: ("\u2741", True),
    98: ("\u2742", True),
    99: ("\u2743", True),
    100: ("\u2744", True),
    101: ("\u2745", True),
    102: ("\u2746", True),
    103: ("\u2747", True),
    104: ("\u2748", True),
    105: ("\u2749", True),
    106: ("\u274a", True),
    107: ("\u274b", True),
    108: ("\u25cf", True),
    109: ("\u274d", True),
    110: ("\u25a0", True),
    111: ("\u274f", True),
    112: ("\u2750", True),
    113: ("\u2751", True),
    114: ("\u2752", True),
    115: ("\u25b2", True),
    116: ("\u25bc", True),
    117: ("\u25c6", True),
    118: ("\u2756", True),
    119: ("\u25d7", True),
    120: ("\u2758", True),
    121: ("\u2759", True),
    122: ("\u275a", True),
    123: ("\u275b", True),
    124: ("\u275c", True),
    125: ("\u275d", True),
    126: ("\u275e", True),
    # 129..142: printed on GUG p. A-2; omitted in binary wombat.af4
    129: ("\u2768", False),
    130: ("\u2769", False),
    131: ("\u276a", False),
    132: ("\u276b", False),
    133: ("\u276c", False),
    134: ("\u276d", False),
    135: ("\u276e", False),
    136: ("\u276f", False),
    137: ("\u2770", False),
    138: ("\u2771", False),
    139: ("\u2772", False),
    140: ("\u2773", False),
    141: ("\u2774", False),
    142: ("\u2775", False),
    161: ("\u2761", True),
    162: ("\u2762", True),
    163: ("\u2763", True),
    164: ("\u2764", True),
    165: ("\u2765", True),
    166: ("\u2766", True),
    167: ("\u2767", True),
    168: ("\u2663", True),
    169: ("\u2666", True),
    170: ("\u2665", True),
    171: ("\u2660", True),
    172: ("\u2460", True),
    173: ("\u2461", True),
    174: ("\u2462", True),
    175: ("\u2463", True),
    176: ("\u2464", True),
    177: ("\u2465", True),
    178: ("\u2466", True),
    179: ("\u2467", True),
    180: ("\u2468", True),
    181: ("\u2469", True),
    182: ("\u2776", True),
    183: ("\u2777", True),
    184: ("\u2778", True),
    185: ("\u2779", True),
    186: ("\u277a", True),
    187: ("\u277b", True),
    188: ("\u277c", True),
    189: ("\u277d", True),
    190: ("\u277e", True),
    191: ("\u277f", True),
    192: ("\u2780", True),
    193: ("\u2781", True),
    194: ("\u2782", True),
    195: ("\u2783", True),
    196: ("\u2784", True),
    197: ("\u2785", True),
    198: ("\u2786", True),
    199: ("\u2787", True),
    200: ("\u2788", True),
    201: ("\u2789", True),
    202: ("\u278a", True),
    203: ("\u278b", True),
    204: ("\u278c", True),
    205: ("\u278d", True),
    206: ("\u278e", True),
    207: ("\u278f", True),
    208: ("\u2790", True),
    209: ("\u2791", True),
    210: ("\u2792", True),
    211: ("\u2793", True),
    212: ("\u2794", True),
    213: ("\u2192", True),
    214: ("\u2194", True),
    215: ("\u2195", True),
    216: ("\u2798", True),
    217: ("\u2799", True),
    218: ("\u279a", True),
    219: ("\u279b", True),
    220: ("\u279c", True),
    221: ("\u279d", True),
    222: ("\u279e", True),
    223: ("\u279f", True),
    224: ("\u27a0", True),
    225: ("\u27a1", True),
    226: ("\u27a2", True),
    227: ("\u27a3", True),
    228: ("\u27a4", True),
    229: ("\u27a5", True),
    230: ("\u27a6", True),
    231: ("\u27a7", True),
    232: ("\u27a8", True),
    233: ("\u27a9", True),
    234: ("\u27aa", True),
    235: ("\u27ab", True),
    236: ("\u27ac", True),
    237: ("\u27ad", True),
    238: ("\u27ae", True),
    239: ("\u27af", True),
    241: ("\u27b1", True),
    242: ("\u27b2", True),
    243: ("\u27b3", True),
    244: ("\u27b4", True),
    245: ("\u27b5", True),
    246: ("\u27b6", True),
    247: ("\u27b7", True),
    248: ("\u27b8", True),
    249: ("\u27b9", True),
    250: ("\u27ba", True),
    251: ("\u27bb", True),
    252: ("\u27bc", True),
    253: ("\u27bd", True),
    254: ("\u27be", True),
}


def _build_international_table() -> dict[int, ArtlineGlyphEntry]:
    out: dict[int, ArtlineGlyphEntry] = {}
    for code in range(32, 127):
        ch = chr(code)
        out[code] = ArtlineGlyphEntry(
            code=code,
            charset=ARTLINE_CHARSET_INTERNATIONAL,
            char=ch,
            codepoint=code,
            name=_uname(ch),
            in_shipped_af4=(code != 32),
        )
    for code, (ch, note) in _INTERNATIONAL_HIGH.items():
        out[code] = ArtlineGlyphEntry(
            code=code,
            charset=ARTLINE_CHARSET_INTERNATIONAL,
            char=ch,
            codepoint=ord(ch),
            name=_uname(ch),
            in_shipped_af4=(code != 218),
            notes=note,
        )
    return out


def _build_symbol_table() -> dict[int, ArtlineGlyphEntry]:
    out: dict[int, ArtlineGlyphEntry] = {}
    for code, (ch, custom_name) in _SYMBOL_RAW.items():
        out[code] = ArtlineGlyphEntry(
            code=code,
            charset=ARTLINE_CHARSET_SYMBOL,
            char=ch,
            codepoint=ord(ch),
            name=_uname(ch, custom_name),
            in_shipped_af4=True,
        )
    return out


def _build_wombats_table() -> dict[int, ArtlineGlyphEntry]:
    out: dict[int, ArtlineGlyphEntry] = {}
    for code, (ch, in_af4) in _WOMBATS_RAW.items():
        note = "" if in_af4 else "Printed on GUG p. A-2; absent in shipped binary wombat.af4"
        out[code] = ArtlineGlyphEntry(
            code=code,
            charset=ARTLINE_CHARSET_WOMBATS,
            char=ch,
            codepoint=ord(ch),
            name=_uname(ch),
            in_shipped_af4=in_af4,
            notes=note,
        )
    return out


ARTLINE_INTERNATIONAL_ENTRIES: Mapping[int, ArtlineGlyphEntry] = _build_international_table()
ARTLINE_SYMBOL_ENTRIES: Mapping[int, ArtlineGlyphEntry] = _build_symbol_table()
ARTLINE_WOMBATS_ENTRIES: Mapping[int, ArtlineGlyphEntry] = _build_wombats_table()

ARTLINE_CHARSETS: Mapping[str, Mapping[int, ArtlineGlyphEntry]] = {
    ARTLINE_CHARSET_INTERNATIONAL: ARTLINE_INTERNATIONAL_ENTRIES,
    ARTLINE_CHARSET_SYMBOL: ARTLINE_SYMBOL_ENTRIES,
    ARTLINE_CHARSET_WOMBATS: ARTLINE_WOMBATS_ENTRIES,
}

# Flat 224-slot codepoint tuples (index i == decimal code - 32; 0 == unassigned)
# Matches freestanding C99 Group G LUT layout in native/c99/dri_gem_math_books.c
ARTLINE_INTERNATIONAL_CODEPOINTS_32_255: tuple[int, ...] = tuple(
    ARTLINE_INTERNATIONAL_ENTRIES[c].codepoint if c in ARTLINE_INTERNATIONAL_ENTRIES else 0
    for c in range(32, 256)
)
ARTLINE_SYMBOL_CODEPOINTS_32_255: tuple[int, ...] = tuple(
    ARTLINE_SYMBOL_ENTRIES[c].codepoint if c in ARTLINE_SYMBOL_ENTRIES else 0
    for c in range(32, 256)
)
ARTLINE_WOMBATS_CODEPOINTS_32_255: tuple[int, ...] = tuple(
    ARTLINE_WOMBATS_ENTRIES[c].codepoint if c in ARTLINE_WOMBATS_ENTRIES else 0
    for c in range(32, 256)
)

# Reverse lookup maps (first canonical codepoint wins for duplicates like 143/200, 217/218, 210/226)
_REVERSE_MAPS: dict[str, dict[str, int]] = {}
for _cname, _tbl in ARTLINE_CHARSETS.items():
    _rev: dict[str, int] = {}
    for _code in sorted(_tbl.keys()):
        _ch = _tbl[_code].char
        if _ch not in _rev:
            _rev[_ch] = _code
    if _cname == ARTLINE_CHARSET_INTERNATIONAL:
        # Ventura / PT 2.0 International slot 200: U+00C2 (A-circumflex) -> 200
        _rev.setdefault("\u00c2", 200)
    elif _cname == ARTLINE_CHARSET_SYMBOL:
        # Modern Unicode math normalization aliases onto canonical Adobe Symbol slots
        _rev.setdefault("\u27e8", 225)  # MATHEMATICAL LEFT ANGLE BRACKET -> 225 (U+2329)
        _rev.setdefault("\u27e9", 241)  # MATHEMATICAL RIGHT ANGLE BRACKET -> 241 (U+232A)
        _rev.setdefault("\u00b7", 215)  # MIDDLE DOT -> 215 (U+22C5 DOT OPERATOR)
        _rev.setdefault("\u2206", 68)   # INCREMENT -> 68 (GREEK CAPITAL LETTER DELTA)
        _rev.setdefault("\u2126", 87)   # OHM SIGN -> 87 (GREEK CAPITAL LETTER OMEGA)
    _REVERSE_MAPS[_cname] = _rev

# Shared ASCII punctuation/digits that exist identically in International and Symbol
# (kept in the current active run during multi-font splitting to minimize vst_font switches)
_SYMBOL_SHARED_ASCII: frozenset[str] = frozenset(
    " !#%&()+,./0123456789:;<=>?[]_{|}~"
)

_VENTURA_PT2_SLOT_200_ENTRY = ArtlineGlyphEntry(
    code=200,
    charset=ARTLINE_CHARSET_INTERNATIONAL,
    char="\u00c2",
    codepoint=0x00C2,
    name=_uname("\u00c2"),
    in_shipped_af4=True,
    notes="PT 2.0 psmono.pre 8#310 /Acircumflex & Ventura International slot 200",
)

_VENTURA_PT2_SLOT_225_ENTRY = ArtlineGlyphEntry(
    code=225,
    charset=ARTLINE_CHARSET_INTERNATIONAL,
    char="\u00df",
    codepoint=0x00DF,
    name=_uname("\u00df"),
    in_shipped_af4=False,
    notes="PT 2.0 psmono.pre 8#341 /germandbls & AA0100GV.VGA slot 225 decode alias",
)


@dataclass(frozen=True)
class VdiTextRun:
    """Single contiguous VDI font run produced by `split_unicode_to_vdi_runs`."""

    font_id: int
    charset: str
    raw_bytes: bytes
    text: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "font_id": self.font_id,
            "charset": self.charset,
            "raw_hex": self.raw_bytes.hex(),
            "byte_len": len(self.raw_bytes),
            "text": self.text,
        }


# ---------------------------------------------------------------------------
# 4. Appendix C: Complete 86-Typeface Artline / GEM / Ventura Font ID Catalog
#    (Artline Utilities Guide pp. C-1..C-3, verified visually at high resolution)
# ---------------------------------------------------------------------------
ARTLINE_FONT_ID_CATALOG: Mapping[int, str] = {
    1: "Fixed Pitch (monospaced)",
    2: "Swiss (san serif)",
    3: "Commercial Script",
    4: "Old English",
    5: "Raphael",
    6: "Uncial",
    7: "Stunt/Revival Roman",
    8: "Cooper Black",
    9: "Bitstream Charter",
    10: "Blackletter (Cloister Black)",
    14: "Dutch (serifed)",
    15: "Times Roman",
    20: "New Century Schoolbook",
    21: "Palatino",
    22: "Garamond (Light/Bold)",
    23: "Bookman (Light/Demi)",
    24: "Lubalin Graph (Book/Demi)",
    25: "Souvenir (Light/Demi)",
    26: "Benguiat (Book/Bold)",
    27: "Glypha",
    28: "Friz Quadrata",
    29: "Zapf Chancery",
    30: "Trump",
    31: "Melior",
    32: "Galliard",
    33: "Baskerville",
    34: "Goudy",
    35: "Park Avenue/Coronet",
    36: "Bodoni (Medium/Bold)",
    37: "Bodoni Poster",
    38: "Century Old Style",
    39: "Cheltenham",
    41: "Brush",
    42: "Lubalin Graph Extra Bold",
    43: "Century II",
    45: "Lucida Serifed",
    47: "American Classic",
    48: "American Classic Extra Bold",
    49: "Century II Light",
    50: "Helvetica Narrow",
    51: "Avant Garde (Book/Demi)",
    52: "Optima",
    53: "Korinna",
    54: "Helvetica Light",
    55: "Helvetica Black",
    56: "Franklin Gothic",
    57: "Franklin Gothic Heavy",
    58: "Helvetica Condensed Light",
    59: "Helvetica Condensed",
    60: "Helvetica Condensed Black",
    61: "Antique Olive",
    62: "Futura (Medium/Bold)",
    63: "Gill Sans",
    64: "Gill Sans Extra Bold",
    65: "Univers",
    66: "Bauhaus",
    67: "Helvetica/Triumvirate",
    69: "Lucida San Serif",
    70: "Antique Olive Compact",
    71: "Univers Extra Bold",
    72: "CG Trade Condensed",
    73: "CG Trade Extra Condensed",
    74: "CG Trade Extended",
    75: "Dom Casual/Dom Diagonal",
    76: "Globe Gothic Outline",
    77: "Manhattan",
    78: "Optima Outline",
    79: "Uncle Sam Open",
    80: "Broadway",
    81: "Avant Garde (Medium/Bold)",
    82: "Futura Light",
    83: "Futura Book",
    84: "Futura Heavy",
    85: "Futura Extra Black",
    86: "Futura Medium Condensed",
    100: "American Typewriter",
    101: "Machine",
    102: "Courier",
    103: "Prestige Elite",
    104: "Orator",
    105: "Letter Gothic",
    106: "Lucida Monospaced",
    128: "Symbol (Math/Greek)",
    129: "Zapf Dingbats",
    130: "Sonata (Music)",
    131: "IBM Keycap",
}

# User Reference Guide Appendix A (p. A-1): 11 Resident PostScript substitutions
RESIDENT_POSTSCRIPT_SUBSTITUTIONS: Mapping[str, str] = {
    "ITC Avant Garde": "Advantage",
    "ITC Bookman": "Booker",
    "Courier": "Courier",
    "Helvetica": "Swiss",
    "Helvetica Narrow": "Swiss Condensed",
    "New Century Schoolbook": "Century",
    "Palatino": "Palace",
    "Symbol": "Symbol",
    "Times": "Dutch",
    "ITC Zapf Chancery": "Chancer",
    "ITC Zapf Dingbats": "Wombat",
}


# ---------------------------------------------------------------------------
# 5. Public Lookup, Codec, Weight, Fallback-ID & .CNF Helpers
# ---------------------------------------------------------------------------
def _norm_charset(charset: str) -> str:
    key = str(charset or ARTLINE_CHARSET_INTERNATIONAL).strip().lower()
    if key in ("intl", "gem", "g", "international", "artline"):
        return ARTLINE_CHARSET_INTERNATIONAL
    if key in ("sym", "s", "symbol", "128"):
        return ARTLINE_CHARSET_SYMBOL
    if key in ("wombat", "wombats", "dingbats", "zapf", "129", "131"):
        return ARTLINE_CHARSET_WOMBATS
    raise ValueError(f"Unknown Artline charset {charset!r}; expected one of {VALID_ARTLINE_CHARSETS}")


def _norm_dialect(dialect: str) -> str:
    key = str(dialect or ARTLINE_DIALECT_ARTLINE).strip().lower()
    if key in ("artline", "gug", "manual", "a2", "a3"):
        return ARTLINE_DIALECT_ARTLINE
    if key in ("ventura_pt2", "ventura", "pt2", "psmono", "gem", "binary"):
        return ARTLINE_DIALECT_VENTURA_PT2
    raise ValueError(f"Unknown Artline dialect {dialect!r}; expected one of {VALID_ARTLINE_DIALECTS}")


def charset_for_font_id(font_id: int) -> str:
    """Resolve the Appendix A character set for a GEM / Artline Font ID."""
    fid = int(font_id)
    if fid == ARTLINE_SYMBOL_FONT_ID:
        return ARTLINE_CHARSET_SYMBOL
    if fid in (ARTLINE_WOMBATS_BINARY_FONT_ID, ARTLINE_WOMBATS_MANUAL_ALIAS_FONT_ID):
        return ARTLINE_CHARSET_WOMBATS
    return ARTLINE_CHARSET_INTERNATIONAL


def lookup_artline_code(
    code: int,
    charset: str = ARTLINE_CHARSET_INTERNATIONAL,
    *,
    dialect: str = ARTLINE_DIALECT_ARTLINE,
) -> ArtlineGlyphEntry | None:
    """Return the verified Appendix A entry for decimal code in 32..255, or None if blank."""
    cname = _norm_charset(charset)
    dname = _norm_dialect(dialect)
    c = int(code)
    if cname == ARTLINE_CHARSET_INTERNATIONAL and dname == ARTLINE_DIALECT_VENTURA_PT2:
        if c == 200:
            return _VENTURA_PT2_SLOT_200_ENTRY
        if c == ARTLINE_PT2_SHARP_S_ALT_CODE:
            return _VENTURA_PT2_SLOT_225_ENTRY
    return ARTLINE_CHARSETS[cname].get(c)


def lookup_artline_unicode(
    char_or_cp: str | int,
    charset: str = ARTLINE_CHARSET_INTERNATIONAL,
    *,
    dialect: str = ARTLINE_DIALECT_ARTLINE,
) -> int | None:
    """Reverse-lookup an Artline decimal code (32..255) from a Unicode char or integer codepoint."""
    cname = _norm_charset(charset)
    _norm_dialect(dialect)
    ch = chr(char_or_cp) if isinstance(char_or_cp, int) else str(char_or_cp)
    if len(ch) != 1:
        raise ValueError("Expected a single Unicode character or integer codepoint")
    return _REVERSE_MAPS[cname].get(ch)


def lookup_artline_row(
    code: int,
    *,
    dialect: str = ARTLINE_DIALECT_ARTLINE,
) -> dict[str, Any]:
    """Return all 3 Appendix A columns side-by-side for a decimal code in 32..255."""
    c = int(code)
    if not (32 <= c <= 255):
        raise ValueError(f"Artline Appendix A decimal code must be in 32..255; got {c}")
    dname = _norm_dialect(dialect)
    intl = lookup_artline_code(c, ARTLINE_CHARSET_INTERNATIONAL, dialect=dname)
    sym = ARTLINE_SYMBOL_ENTRIES.get(c)
    wom = ARTLINE_WOMBATS_ENTRIES.get(c)
    return {
        "code": c,
        "dialect": dname,
        "international": intl.to_dict() if intl else None,
        "symbol": sym.to_dict() if sym else None,
        "wombats": wom.to_dict() if wom else None,
    }


def decode_artline_bytes(
    raw: bytes,
    charset: str = ARTLINE_CHARSET_INTERNATIONAL,
    *,
    dialect: str = ARTLINE_DIALECT_ARTLINE,
    errors: str = "replace",
) -> str:
    """Decode raw Artline 2.0 / PT 2.0 byte sequence using the selected Appendix A table."""
    cname = _norm_charset(charset)
    dname = _norm_dialect(dialect)
    table = ARTLINE_CHARSETS[cname]
    out: list[str] = []
    for b in raw:
        if cname == ARTLINE_CHARSET_INTERNATIONAL and dname == ARTLINE_DIALECT_VENTURA_PT2:
            if b == 200:
                out.append("\u00c2")
                continue
            if b == ARTLINE_PT2_SHARP_S_ALT_CODE:
                out.append("\u00df")
                continue
        entry = table.get(b)
        if entry is not None:
            out.append(entry.char)
        elif b in (9, 10, 13):
            out.append(chr(b))
        elif b == 32:
            out.append(" ")
        elif errors == "strict":
            raise UnicodeDecodeError(f"artline-{cname}", raw, len(out), len(out) + 1, f"unmapped byte {b}")
        elif errors == "ignore":
            continue
        else:
            out.append("\ufffd")
    return "".join(out)


def encode_artline_text(
    text: str,
    charset: str = ARTLINE_CHARSET_INTERNATIONAL,
    *,
    dialect: str = ARTLINE_DIALECT_ARTLINE,
    allow_em_dash: bool = True,
    errors: str = "strict",
) -> bytes:
    """Encode a Unicode string into Artline 2.0 / PT 2.0 single-byte codes (32..255)."""
    cname = _norm_charset(charset)
    _norm_dialect(dialect)
    rev = _REVERSE_MAPS[cname]
    out = bytearray()
    for idx, ch in enumerate(text):
        if ch == "\u2014" and not allow_em_dash:
            if cname == ARTLINE_CHARSET_INTERNATIONAL:
                out.extend(b" - ")
                continue
        code = rev.get(ch)
        if code is not None:
            out.append(code)
        elif ch in ("\t", "\n", "\r"):
            out.append(ord(ch))
        elif ch == " " and cname != ARTLINE_CHARSET_INTERNATIONAL:
            out.append(32)
        elif errors == "strict":
            raise UnicodeEncodeError(f"artline-{cname}", text, idx, idx + 1, f"unmapped char {ch!r}")
        elif errors == "ignore":
            continue
        else:
            out.append(ord("?") if cname == ARTLINE_CHARSET_INTERNATIONAL else 32)
    return bytes(out)


_ORNAMENTAL_BRACKET_ASCII: Mapping[str, str] = {
    "\u2768": "(", "\u2769": ")", "\u276a": "(", "\u276b": ")",
    "\u276c": "<", "\u276d": ">", "\u276e": "<", "\u276f": ">",
    "\u2770": "<", "\u2771": ">", "\u2772": "[", "\u2773": "]",
    "\u2774": "{", "\u2775": "}",
}


def sanitize_gem_prose(text: str, *, allow_em_dash: bool = False) -> str:
    """Normalize prose before GEM/PT2 emission while preserving International, Symbol & Wombats glyphs."""
    s = str(text)
    if not allow_em_dash:
        s = s.replace("\u2014", " - ")
    return s


def split_unicode_to_vdi_runs(
    text: str,
    *,
    base_font_id: int = 2,
    dialect: str = ARTLINE_DIALECT_VENTURA_PT2,
    wombat_font_id: int = ARTLINE_WOMBATS_BINARY_FONT_ID,
    prefer_shipped_af4: bool = False,
    allow_em_dash: bool = False,
    errors: str = "replace",
) -> tuple[VdiTextRun, ...]:
    """Partition arbitrary Unicode text into minimal contiguous VDI font runs.

    Assigns each character across:
      - `base_font_id` (International 32..126, 128..218)
      - `128` (`ARTLINE_SYMBOL_FONT_ID`, Symbol math/Greek)
      - `wombat_font_id` (default `129`, Wombats / Zapf Dingbats; `131` alias on decode)

    Shared ASCII characters remain in the active run (`base_font_id` or `128`) to
    minimize `vst_font` attribute switches.
    """
    dname = _norm_dialect(dialect)
    base_fid = int(base_font_id)
    base_cs = charset_for_font_id(base_fid)
    wom_fid = int(wombat_font_id)
    intl_rev = _REVERSE_MAPS[ARTLINE_CHARSET_INTERNATIONAL]
    sym_rev = _REVERSE_MAPS[ARTLINE_CHARSET_SYMBOL]
    wom_rev = _REVERSE_MAPS[ARTLINE_CHARSET_WOMBATS]

    src = sanitize_gem_prose(text, allow_em_dash=allow_em_dash)
    if not src:
        return ()

    runs: list[VdiTextRun] = []
    cur_fid: int | None = None
    cur_cs: str = base_cs
    cur_bytes = bytearray()
    cur_chars: list[str] = []

    def _flush() -> None:
        nonlocal cur_fid, cur_cs, cur_bytes, cur_chars
        if cur_bytes and cur_fid is not None:
            runs.append(VdiTextRun(
                font_id=cur_fid,
                charset=cur_cs,
                raw_bytes=bytes(cur_bytes),
                text="".join(cur_chars),
            ))
        cur_bytes = bytearray()
        cur_chars = []

    def _append(fid: int, cs: str, byte_val: int, ch: str) -> None:
        nonlocal cur_fid, cur_cs
        if cur_fid is not None and cur_fid != fid:
            _flush()
        cur_fid = fid
        cur_cs = cs
        cur_bytes.append(byte_val)
        cur_chars.append(ch)

    for idx, ch in enumerate(src):
        if prefer_shipped_af4 and ch in _ORNAMENTAL_BRACKET_ASCII:
            ch_fb = _ORNAMENTAL_BRACKET_ASCII[ch]
            _append(base_fid, ARTLINE_CHARSET_INTERNATIONAL, ord(ch_fb), ch_fb)
            continue

        # 1. If already inside Symbol and char is shared ASCII, stay in Symbol to avoid churn
        if cur_fid == ARTLINE_SYMBOL_FONT_ID and ch in _SYMBOL_SHARED_ASCII:
            code = 32 if ch == " " else sym_rev.get(ch)
            if code is not None:
                _append(ARTLINE_SYMBOL_FONT_ID, ARTLINE_CHARSET_SYMBOL, code, ch)
                continue

        # 2. Prefer base font charset if directly representable
        if base_cs == ARTLINE_CHARSET_INTERNATIONAL and ch in intl_rev:
            _append(base_fid, ARTLINE_CHARSET_INTERNATIONAL, intl_rev[ch], ch)
            continue
        if base_cs == ARTLINE_CHARSET_SYMBOL and (ch in sym_rev or ch == " "):
            _append(base_fid, ARTLINE_CHARSET_SYMBOL, 32 if ch == " " else sym_rev[ch], ch)
            continue
        if base_cs == ARTLINE_CHARSET_WOMBATS and (ch in wom_rev or ch == " "):
            _append(base_fid, ARTLINE_CHARSET_WOMBATS, 32 if ch == " " else wom_rev[ch], ch)
            continue

        # 3. Otherwise select Symbol (128), then Wombats (129), then International fallback
        if ch in sym_rev:
            _append(ARTLINE_SYMBOL_FONT_ID, ARTLINE_CHARSET_SYMBOL, sym_rev[ch], ch)
        elif ch in wom_rev:
            _append(wom_fid, ARTLINE_CHARSET_WOMBATS, wom_rev[ch], ch)
        elif ch in intl_rev:
            _append(base_fid, ARTLINE_CHARSET_INTERNATIONAL, intl_rev[ch], ch)
        elif ch in ("\t", "\n", "\r"):
            _append(base_fid, base_cs, ord(ch), ch)
        elif errors == "strict":
            raise UnicodeEncodeError(
                f"gem-vdi-{dname}", src, idx, idx + 1, f"unmapped Unicode char {ch!r} (U+{ord(ch):04X})"
            )
        elif errors == "ignore":
            continue
        else:
            _append(base_fid, ARTLINE_CHARSET_INTERNATIONAL, ord("?"), "?")

    _flush()
    return tuple(runs)


def decode_vdi_text_runs(
    runs: tuple[VdiTextRun, ...] | list[VdiTextRun],
    *,
    dialect: str = ARTLINE_DIALECT_VENTURA_PT2,
    errors: str = "replace",
) -> str:
    """Reconstruct a Unicode string from VDI font runs using each run's Font ID charset."""
    return "".join(
        decode_artline_bytes(
            r.raw_bytes,
            charset=charset_for_font_id(r.font_id),
            dialect=dialect,
            errors=errors,
        )
        for r in runs
    )


def encode_artline_font_weight(bold: bool = False, italic: bool = False) -> int:
    """Artline 2.0 3-bit font weight bitmask: w = 1*bold + 4*italic in {0, 1, 4, 5}."""
    return (1 if bold else 0) + (4 if italic else 0)


def decode_artline_font_weight(weight: int) -> dict[str, Any]:
    """Decode an Artline / TP12AF4 / FGF2AF4 / BLDAF4 / HP .CNF weight mask."""
    w = int(weight)
    if w not in ARTLINE_FONT_WEIGHT_NAMES:
        raise ValueError(f"Invalid Artline font weight {w}; expected one of (0, 1, 4, 5)")
    return {
        "weight": w,
        "name": ARTLINE_FONT_WEIGHT_NAMES[w],
        "bold": bool(w & 1),
        "italic": bool(w & 4),
    }


def artline_fallback_font_id(unlisted_index: int) -> int:
    """Descending fallback Font ID recurrence (GUG p. 1-9): ID_k = 255 - k."""
    k = int(unlisted_index)
    if not (0 <= k <= 123):
        raise ValueError(f"Fallback index k must be in 0..123 (keeping ID in 132..255); got {k}")
    return ARTLINE_FALLBACK_FONT_ID_START - k


def artline_cnf_margin_units(inches: float) -> int:
    """Convert inches to PostScript .CNF MARGINS 300-dpi device units (GUG p. B-5)."""
    if inches < 0.0:
        raise ValueError(f"Margin inches must be non-negative; got {inches}")
    return int(round(float(inches) * CNF_MARGIN_UNITS_PER_INCH))


def lookup_font_id(font_id: int) -> dict[str, Any]:
    """Look up an Artline Appendix C Font ID (1..131) or fallback ID (132..255)."""
    fid = int(font_id)
    name = ARTLINE_FONT_ID_CATALOG.get(fid)
    return {
        "font_id": fid,
        "typeface": name if name is not None else ("Fallback Unlisted Slot" if 132 <= fid <= 255 else "Unassigned"),
        "in_appendix_c": name is not None,
        "charset": charset_for_font_id(fid),
        "wombats_binary_alias": (fid == ARTLINE_WOMBATS_BINARY_FONT_ID),
    }


def artline_charset_summary() -> dict[str, Any]:
    """Return deterministic metadata summary of all 3 Appendix A tables + Appendix C catalog."""
    return {
        "contract": ARTLINE_CHARSET_CONTRACT,
        "slot_range": [32, 255],
        "total_slots_per_table": 224,
        "populated_counts": {
            ARTLINE_CHARSET_INTERNATIONAL: len(ARTLINE_INTERNATIONAL_ENTRIES),
            ARTLINE_CHARSET_SYMBOL: len(ARTLINE_SYMBOL_ENTRIES),
            ARTLINE_CHARSET_WOMBATS: len(ARTLINE_WOMBATS_ENTRIES),
        },
        "wombats_in_shipped_af4_count": sum(
            1 for e in ARTLINE_WOMBATS_ENTRIES.values() if e.in_shipped_af4
        ),
        "appendix_c_font_id_count": len(ARTLINE_FONT_ID_CATALOG),
        "resident_ps_substitutions_count": len(RESIDENT_POSTSCRIPT_SUBSTITUTIONS),
        **CONSTITUTIONAL_INVARIANTS,
    }


__all__ = [
    "ARTLINE_CHARSETS",
    "ARTLINE_CHARSET_CONTRACT",
    "ARTLINE_CHARSET_INTERNATIONAL",
    "ARTLINE_CHARSET_SYMBOL",
    "ARTLINE_CHARSET_WOMBATS",
    "ARTLINE_DIALECT_ARTLINE",
    "ARTLINE_DIALECT_VENTURA_PT2",
    "ARTLINE_FALLBACK_FONT_ID_START",
    "ARTLINE_FONT_ID_CATALOG",
    "ARTLINE_FONT_WEIGHT_NAMES",
    "ARTLINE_INTERNATIONAL_CODEPOINTS_32_255",
    "ARTLINE_INTERNATIONAL_ENTRIES",
    "ARTLINE_PT2_SHARP_S_ALT_CODE",
    "ARTLINE_SONATA_FONT_ID",
    "ARTLINE_SYMBOL_CODEPOINTS_32_255",
    "ARTLINE_SYMBOL_ENTRIES",
    "ARTLINE_SYMBOL_FONT_ID",
    "ARTLINE_WOMBATS_BINARY_FONT_ID",
    "ARTLINE_WOMBATS_CODEPOINTS_32_255",
    "ARTLINE_WOMBATS_ENTRIES",
    "ARTLINE_WOMBATS_MANUAL_ALIAS_FONT_ID",
    "ArtlineGlyphEntry",
    "CNF_MARGIN_UNITS_PER_INCH",
    "CNF_PS_ATTR_TO_MASK",
    "CONSTITUTIONAL_INVARIANTS",
    "FWARE_JOB_WEIGHT_TO_MASK",
    "PSCOLOR_CNF_MARGINS",
    "PSMONO_CNF_MARGINS",
    "RESIDENT_POSTSCRIPT_SUBSTITUTIONS",
    "VALID_ARTLINE_CHARSETS",
    "VALID_ARTLINE_DIALECTS",
    "VdiTextRun",
    "artline_charset_summary",
    "artline_cnf_margin_units",
    "artline_fallback_font_id",
    "charset_for_font_id",
    "decode_artline_bytes",
    "decode_artline_font_weight",
    "decode_vdi_text_runs",
    "encode_artline_font_weight",
    "encode_artline_text",
    "lookup_artline_code",
    "lookup_artline_row",
    "lookup_artline_unicode",
    "lookup_font_id",
    "sanitize_gem_prose",
    "split_unicode_to_vdi_runs",
]
