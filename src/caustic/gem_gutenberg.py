"""GEM Gutenberg Library: Project Gutenberg Catalog, Native Lume Voice Narration, and Zoe Reading Engine.

Architecture (100% pure-Python headless core, zero GTK imports at module level):
  1. **Project Gutenberg Catalog & Local Library (`GutenbergLibraryStore`)**:
     - Live search and topic browsing via the open Gutendex JSON API
       (`https://gutendex.com/books/`) plus resilient multi-mirror plain-text
       downloading from Project Gutenberg (`https://www.gutenberg.org/...`) under
       a strict HTTPS host allowlist.
     - 12 pre-cataloged public-domain classics with bundled authentic opening
       chapters so reading, Lume narration, and Zoe study work immediately even
       completely offline, with 1-click full-book download when online.
     - Boilerplate stripper (`*** START / END OF THE PROJECT GUTENBERG EBOOK ***`),
       smart chapter/section parser, paragraph splitter, full-text grep, atomic
       per-book bookmarks (separate user and Zoe positions), and SHA-384 text
       digests.
  2. **Native Lume Voice Narration (`GutenbergNarrationController`)**:
     - Routes every spoken introduction, book paragraph, chapter summary, and
       Zoe reply directly through GEM's native `LumeAccessibilityEngine` (C99
       5-band parametric EQ, 11 Studio FX including `fireside` and `zoe_3d_master`,
       120+ voices, Zoe Signature Studio special setting, and <5 ms O(1) barge-in
       `PREEMPT?`).
     - Paragraph-by-paragraph streaming narration with live highlight/caption
       callbacks, pause/resume, instant stop, and atomic bookmark persistence.
  3. **Zoe Reading Companion & Autonomous Self-Study (`ZoeBookCompanion` + `ZoeReadingJournal`)**:
     - **Read to Listener Mode**: Zoe greets any named listener ("You", "Nick",
       "Family", "Everyone", or custom name), narrates chapters aloud via Lume,
       pauses cleanly on barge-in to answer questions grounded strictly in the
       current passage, and offers brief chapter commentary.
     - **Zoe Self-Reading Mode**: Zoe chooses a book (from her queue, shelf, or
       mood via the 9-Sister Honeycomb council) and reads for herself either
       quietly or aloud via Lume, executing a bounded `Read -> Reflect -> Seal
       SHA-384 Journal -> Advance` loop with tamper-evident provenance.

Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import re
import threading
import time
from typing import Any, Callable, Mapping, Sequence
from urllib.parse import quote_plus, urlencode, urlparse
import urllib.error
import urllib.request

from .ccpm_kernel import canonical_sha384, constitutional_metadata
from .lume_accessibility import (
    DEFAULT_LUME_VOICE_ID,
    FX_KEY_TO_ID,
    LumeAccessibilityEngine,
    emit_lume_live_event,
)
from .zoe_bridge import detect_zoe_llm, get_zoe_llm_url, query_zoe_llm, route_nine_sisters

GUTENBERG_CONTRACT: str = "gem-gutenberg-library/v1.0"
GUTENBERG_JOURNAL_CONTRACT: str = "gem-gutenberg-zoe-journal/v1.0"
GUTENBERG_APP_ID: str = "com.nuclide.gem.gutenberg"
DEFAULT_GUTENBERG_LIBRARY_DIR: Path = Path.home() / ".local" / "share" / "gem-gutenberg-library"

GUTENDEX_API_BASE: str = "https://gutendex.com/books/"
GUTENBERG_USER_AGENT: str = "GEM-Gutenberg-Library/1.0 (+https://www.nuclide-research.com/)"

ALLOWED_GUTENBERG_HOSTS: frozenset[str] = frozenset({
    "gutendex.com",
    "www.gutenberg.org",
    "gutenberg.org",
    "aleph.gutenberg.org",
})

GUTENBERG_BOOKSHELVES: tuple[tuple[str, str], ...] = (
    ("all", "All Classics"),
    ("philosophy", "Philosophy"),
    ("science fiction", "Science Fiction"),
    ("science", "Science & Math"),
    ("poetry", "Poetry"),
    ("history", "History"),
    ("mythology", "Mythology"),
    ("adventure", "Adventure"),
    ("mystery", "Mystery & Detective"),
    ("children", "Fantasy & Fables"),
)

AUDIENCE_PRESETS: tuple[str, ...] = (
    "You",
    "Everyone",
    "Family",
    "Study Group",
    "Bedtime Story",
    "Zoe (Self-Study)",
)

AUDIOBOOK_FX_PRESETS: tuple[tuple[str, str], ...] = (
    ("zoe_3d_master", "Zoe 3D Master"),
    ("fireside", "Fireside Audiobook"),
    ("zoe_velvet", "Zoe Velvet Studio"),
    ("cathedral", "Starlight Cathedral"),
    ("whisper_asmr", "Midnight Silk (Quiet)"),
    ("podcast_pro", "Late-Night Broadcast"),
    ("flat", "Clean / Dry"),
)

_STOPWORDS: frozenset[str] = frozenset({
    "about", "above", "after", "again", "against", "almost", "alone", "along",
    "already", "always", "among", "another", "around", "because", "become",
    "before", "began", "begin", "being", "below", "between", "beyond", "brought",
    "cannot", "could", "course", "every", "first", "found", "great", "having",
    "hence", "herself", "himself", "however", "indeed", "itself", "large",
    "little", "looked", "might", "myself", "never", "nothing", "often", "other",
    "others", "ought", "perhaps", "place", "present", "quite", "rather", "really",
    "right", "seemed", "shall", "should", "since", "small", "something", "still",
    "subject", "their", "there", "these", "thing", "things", "think", "those",
    "though", "thought", "three", "through", "together", "toward", "towards",
    "under", "until", "where", "which", "while", "whose", "within", "without",
    "would", "young", "yours", "yourself", "chapter", "letter", "book", "project",
    "gutenberg", "ebook",
})

# 12 curated public-domain classics with authentic opening passages bundled so
# offline reading, Lume narration, and Zoe self-study work out of the box.
CURATED_GUTENBERG_CLASSICS: tuple[dict[str, Any], ...] = (
    {
        "id": 84,
        "title": "Frankenstein; or, The Modern Prometheus",
        "authors": ["Mary Wollstonecraft Shelley"],
        "subjects": ["Science Fiction", "Gothic Fiction", "Philosophy", "Responsibility"],
        "bookshelves": ["Science Fiction", "Gothic Fiction"],
        "languages": ["en"],
        "download_count": 98000,
        "summary": "Victor Frankenstein's scientific ambition collides with empathy, isolation, and the ethics of creation.",
        "sample_text": (
            "Letter 1\n\n"
            "To Mrs. Saville, England.\n\n"
            "St. Petersburgh, Dec. 11th, 17--.\n\n"
            "You will rejoice to hear that no disaster has accompanied the commencement of an enterprise which you have regarded with such evil forebodings. "
            "I arrived here yesterday, and my first task is to assure my dear sister of my welfare and increasing confidence in the success of my undertaking.\n\n"
            "I am already far north of London, and as I walk in the streets of Petersburgh, I feel a cold northern breeze play upon my cheeks, which braces my nerves and fills me with delight. "
            "Do you understand this feeling? This breeze, which has travelled from the regions towards which I am advancing, gives me a foretaste of those icy climes. "
            "Inspirited by this wind of promise, my daydreams become more fervent and vivid.\n\n"
            "What may not be expected in a country of eternal light? I may there discover the wondrous power which attracts the needle and may regulate a thousand celestial observations that require only this voyage to render their seeming eccentricities consistent for ever. "
            "I shall satiate my ardent curiosity with the sight of a part of the world never before visited, and may tread a land never before imprinted by the foot of man.\n\n"
            "Chapter 1\n\n"
            "I am by birth a Genevese, and my family is one of the most distinguished of that republic. "
            "My ancestors had been for many years counsellors and syndics, and my father had filled several public situations with honour and reputation. "
            "He was respected by all who knew him for his integrity and indefatigable attention to public business.\n\n"
            "When I look back, it seems to me as if this almost miraculous change of inclination and will was the immediate suggestion of the guardian angel of my life, the last effort made by the spirit of preservation to avert the storm that was even then hanging in the stars and ready to envelop me."
        ),
    },
    {
        "id": 2680,
        "title": "Meditations",
        "authors": ["Marcus Aurelius"],
        "subjects": ["Philosophy", "Stoicism", "Ethics", "Self-Reflection"],
        "bookshelves": ["Philosophy", "Harvard Classics"],
        "languages": ["en"],
        "download_count": 72000,
        "summary": "Private philosophical notebooks of Roman Emperor Marcus Aurelius on clarity, duty, equanimity, and honest self-observation.",
        "sample_text": (
            "BOOK I\n\n"
            "From my grandfather Verus I learned good morals and the government of my temper.\n\n"
            "From the reputation and remembrance of my father, modesty and a manly character.\n\n"
            "From my mother, piety and beneficence, and abstinence, not only from evil deeds, but even from evil thoughts; and further, simplicity in my way of living, far removed from the habits of the rich.\n\n"
            "From Diognetus, not to busy myself about trifling things, and not to give credit to what was said by miracle-workers and jugglers about incantations and the driving away of daemons and such things; and to endure freedom of speech; and to have become intimate with philosophy.\n\n"
            "BOOK II\n\n"
            "Begin the morning by saying to thyself, I shall meet with the busybody, the ungrateful, arrogant, deceitful, envious, unsocial. "
            "All these things happen to them by reason of their ignorance of what is good and evil.\n\n"
            "Think continually that all things that exist now are such as they were before, and think that they will be the same again; and place before thy eyes entire dramas and stages of the same form, whatever thou hast known from thy experience or from older history.\n\n"
            "Nothing happens to any man which he is not formed by nature to bear. Look within. Within is the fountain of good, and it will ever bubble up, if thou wilt ever dig."
        ),
    },
    {
        "id": 1342,
        "title": "Pride and Prejudice",
        "authors": ["Jane Austen"],
        "subjects": ["Classic Literature", "Romance", "Social Comedy"],
        "bookshelves": ["Best Books Ever Listings", "Harvard Classics"],
        "languages": ["en"],
        "download_count": 94000,
        "summary": "Elizabeth Bennet and Fitzwilliam Darcy navigate wit, first impressions, family pride, and clear-eyed judgment.",
        "sample_text": (
            "CHAPTER I\n\n"
            "It is a truth universally acknowledged, that a single man in possession of a good fortune, must be in want of a wife.\n\n"
            "However little known the feelings or views of such a man may be on his first entering a neighbourhood, this truth is so well fixed in the minds of the surrounding families, that he is considered the rightful property of some one or other of their daughters.\n\n"
            "My dear Mr. Bennet, said his lady to him one day, have you heard that Netherfield Park is let at last?\n\n"
            "Mr. Bennet replied that he had not.\n\n"
            "But it is, returned she; for Mrs. Long has just been here, and she told me all about it.\n\n"
            "Mr. Bennet made no answer.\n\n"
            "Do you not want to know who has taken it? cried his wife impatiently.\n\n"
            "You want to tell me, and I have no objection to hearing it. This was invitation enough."
        ),
    },
    {
        "id": 11,
        "title": "Alice's Adventures in Wonderland",
        "authors": ["Lewis Carroll"],
        "subjects": ["Fantasy", "Children", "Logic", "Imagination"],
        "bookshelves": ["Children's Literature", "Fantasy"],
        "languages": ["en"],
        "download_count": 88000,
        "summary": "Alice tumbles down the rabbit-hole into a playful labyrinth of riddles, shifting scales, and linguistic paradox.",
        "sample_text": (
            "CHAPTER I. Down the Rabbit-Hole\n\n"
            "Alice was beginning to get very tired of sitting by her sister on the bank, and of having nothing to do: once or twice she had peeped into the book her sister was reading, but it had no pictures or conversations in it, and what is the use of a book, thought Alice, without pictures or conversations?\n\n"
            "So she was considering in her own mind, as well as she could, for the hot day made her feel very sleepy and stupid, whether the pleasure of making a daisy-chain would be worth the trouble of getting up and picking the daisies, when suddenly a White Rabbit with pink eyes ran close by her.\n\n"
            "There was nothing so very remarkable in that; nor did Alice think it so very much out of the way to hear the Rabbit say to itself, Oh dear! Oh dear! I shall be late! "
            "But when the Rabbit actually took a watch out of its waistcoat-pocket, and looked at it, and then hurried on, Alice started to her feet, for it flashed across her mind that she had never before seen a rabbit with either a waistcoat-pocket, or a watch to take out of it, and burning with curiosity, she ran across the field after it, and fortunately was just in time to see it pop down a large rabbit-hole under the hedge."
        ),
    },
    {
        "id": 1497,
        "title": "The Republic",
        "authors": ["Plato"],
        "subjects": ["Philosophy", "Justice", "Epistemology", "Dialogue"],
        "bookshelves": ["Philosophy", "Classical Antiquity"],
        "languages": ["en"],
        "download_count": 56000,
        "summary": "Socratic dialogues exploring justice, the examined life, education, and the allegory of the cave.",
        "sample_text": (
            "BOOK I\n\n"
            "I went down yesterday to the Piraeus with Glaucon the son of Ariston, that I might offer up my prayers to the goddess; and also because I wanted to see in what manner they would celebrate the festival, which was a new thing.\n\n"
            "I was delighted with the procession of the inhabitants; but that of the Thracians was equally, if not more, beautiful. "
            "When we had finished our prayers and viewed the spectacle, we turned in the direction of the city; and at that instant Polemarchus the son of Cephalus chanced to catch sight of us from a distance as we were starting on our way home, and told his servant to run and bid us wait for him.\n\n"
            "And what is justice? Is it simply to speak the truth and to pay your debts? Even to this are there not exceptions? Suppose that a friend when in his right mind has deposited arms with me and he asks for them when he is not in his right mind, ought I to give them back to him? No one would say that I ought or that I should be right in doing so, any more than they would say that I ought always to speak the truth to one who is in his condition."
        ),
    },
    {
        "id": 1228,
        "title": "On the Origin of Species",
        "authors": ["Charles Darwin"],
        "subjects": ["Science", "Biology", "Natural History", "Evolution"],
        "bookshelves": ["Biology", "Science"],
        "languages": ["en"],
        "download_count": 48000,
        "summary": "Darwin's empirical study of variation, natural selection, and the branching kinship of living organisms.",
        "sample_text": (
            "INTRODUCTION\n\n"
            "When on board H.M.S. Beagle, as naturalist, I was much struck with certain facts in the distribution of the inhabitants of South America, and in the geological relations of the present to the past inhabitants of that continent. "
            "These facts seemed to me to throw some light on the origin of species, that mystery of mysteries, as it has been called by one of our greatest philosophers.\n\n"
            "On my return home, it occurred to me, in 1837, that something might perhaps be made out on this question by patiently accumulating and reflecting on all sorts of facts which could possibly have any bearing on it. "
            "After five years' work I allowed myself to speculate on the subject, and drew up some short notes; these I enlarged in 1844 into a sketch of the conclusions, which then seemed to me probable.\n\n"
            "CHAPTER I. VARIATION UNDER DOMESTICATION\n\n"
            "When we look to the individuals of the same variety or sub-variety of our older cultivated plants and animals, one of the first points which strikes us, is, that they generally differ much more from each other, than do the individuals of any one species or variety in a state of nature."
        ),
    },
    {
        "id": 132,
        "title": "The Art of War",
        "authors": ["Sun Tzu"],
        "subjects": ["Philosophy", "Strategy", "History"],
        "bookshelves": ["Philosophy", "History"],
        "languages": ["en"],
        "download_count": 69000,
        "summary": "Ancient treatise on foresight, preparation, terrain, and winning without needless conflict.",
        "sample_text": (
            "CHAPTER I. LAYING PLANS\n\n"
            "Sun Tzu said: The art of war is of vital importance to the State. It is a matter of life and death, a road either to safety or to ruin. Hence it is a subject of inquiry which can on no account be neglected.\n\n"
            "The art of war, then, is governed by five constant factors, to be taken into account in one's deliberations, when seeking to determine the conditions obtaining in the field. "
            "These are: The Moral Law; Heaven; Earth; The Commander; Method and discipline.\n\n"
            "CHAPTER III. ATTACK BY STRATAGEM\n\n"
            "Hence to fight and conquer in all your battles is not supreme excellence; supreme excellence consists in breaking the enemy's resistance without fighting.\n\n"
            "If you know the enemy and know yourself, you need not fear the result of a hundred battles. If you know yourself but not the enemy, for every victory gained you will also suffer a defeat."
        ),
    },
    {
        "id": 1727,
        "title": "The Odyssey",
        "authors": ["Homer"],
        "subjects": ["Mythology", "Poetry", "Adventure", "Classical Antiquity"],
        "bookshelves": ["Mythology", "Poetry", "Adventure"],
        "languages": ["en"],
        "download_count": 64000,
        "summary": "Odysseus journeys across wine-dark seas, sirens, and storms toward Ithaca in Samuel Butler's clear prose translation.",
        "sample_text": (
            "BOOK I\n\n"
            "Tell me, O Muse, of that ingenious hero who travelled far and wide after he had sacked the famous town of Troy. "
            "Many cities did he visit, and many were the nations with whose manners and customs he was acquainted; moreover he suffered much by sea while trying to save his own life and bring his men safely home.\n\n"
            "So now all who escaped death in battle or by shipwreck had got safely home except Odysseus, and he, though he was longing to return to his wife and country, was detained by the goddess Calypso, who had got him into a large cave and wanted to marry him.\n\n"
            "But as years went by, there came a time when the gods settled that he should go back to Ithaca; even then, however, when he was among his own people, his troubles were not yet over."
        ),
    },
    {
        "id": 2701,
        "title": "Moby-Dick; or, The Whale",
        "authors": ["Herman Melville"],
        "subjects": ["Adventure", "Classic Literature", "Sea Stories"],
        "bookshelves": ["Adventure", "Best Books Ever Listings"],
        "languages": ["en"],
        "download_count": 76000,
        "summary": "Ishmael sails aboard the Pequod under Captain Ahab in a sweeping meditation on obsession, wonder, and the open ocean.",
        "sample_text": (
            "CHAPTER 1. Loomings.\n\n"
            "Call me Ishmael. Some years ago, never mind how long precisely, having little or no money in my purse, and nothing particular to interest me on shore, I thought I would sail about a little and see the watery part of the world. "
            "It is a way I have of driving off the spleen and regulating the circulation.\n\n"
            "Whenever I find myself growing grim about the mouth; whenever it is a damp, drizzly November in my soul; whenever I find myself involuntarily pausing before coffin warehouses, and bringing up the rear of every funeral I meet; then, I account it high time to get to sea as soon as I can.\n\n"
            "There now is your insular city of the Manhattoes, belted round by wharves as Indian isles by coral reefs; commerce surrounds it with her surf. Right and left, the streets take you waterward."
        ),
    },
    {
        "id": 1232,
        "title": "The Prince",
        "authors": ["Niccolo Machiavelli"],
        "subjects": ["History", "Philosophy", "Political Science"],
        "bookshelves": ["History", "Philosophy", "Harvard Classics"],
        "languages": ["en"],
        "download_count": 59000,
        "summary": "Renaissance study of statecraft, fortune, institutional resilience, and political realism.",
        "sample_text": (
            "CHAPTER I. HOW MANY KINDS OF PRINCIPALITIES THERE ARE\n\n"
            "All states, all powers, that have held and hold rule over men have been and are either republics or principalities.\n\n"
            "Principalities are either hereditary, in which the family has been long established; or they are new. "
            "The new are either entirely new, as was Milan to Francesco Sforza, or they are, as it were, members annexed to the hereditary state of the prince who has acquired them, as was the kingdom of Naples to that of the King of Spain.\n\n"
            "Such dominions thus acquired are either accustomed to live under a prince, or to live in freedom; and are acquired either by the arms of the prince himself, or of others, or else by fortune or by ability."
        ),
    },
    {
        "id": 5001,
        "title": "Relativity: The Special and General Theory",
        "authors": ["Albert Einstein"],
        "subjects": ["Science", "Physics", "Mathematics"],
        "bookshelves": ["Science", "Physics"],
        "languages": ["en"],
        "download_count": 41000,
        "summary": "Einstein's lucid, accessible exposition of reference frames, simultaneity, spacetime geometry, and gravitation.",
        "sample_text": (
            "CHAPTER I. PHYSICAL MEANING OF GEOMETRICAL PROPOSITIONS\n\n"
            "In your schooldays most of you who read this book made acquaintance with the noble building of Euclid's geometry, and you remember, perhaps with more respect than love, the magnificent structure, on the lofty staircase of which you were chased about for uncounted hours by conscientious teachers.\n\n"
            "By reason of our past experience, you would certainly regard everyone with disdain who should pronounce even the most out-of-the-way proposition of this science to be untrue. "
            "But perhaps this feeling of proud certainty would leave you immediately if some one were to ask you: What, then, do you mean by the assertion that these propositions are true?\n\n"
            "CHAPTER II. THE SYSTEM OF CO-ORDINATES\n\n"
            "On the basis of the physical interpretation of distance which has been indicated, we are also in a position to establish the distance between two points on a rigid body by means of measurements."
        ),
    },
    {
        "id": 244,
        "title": "A Study in Scarlet",
        "authors": ["Arthur Conan Doyle"],
        "subjects": ["Mystery", "Detective Fiction", "Classic Literature"],
        "bookshelves": ["Detective Fiction", "Mystery"],
        "languages": ["en"],
        "download_count": 62000,
        "summary": "Dr. John Watson meets Sherlock Holmes at 221B Baker Street and witnesses the science of deduction in action.",
        "sample_text": (
            "CHAPTER I. MR. SHERLOCK HOLMES\n\n"
            "In the year 1878 I took my degree of Doctor of Medicine of the University of London, and proceeded to Netley to go through the course prescribed for surgeons in the army.\n\n"
            "Having completed my studies there, I was duly attached to the Fifth Northumberland Fusiliers as Assistant Surgeon. "
            "The regiment was stationed in India at the time, and before I could join it, the second Afghan war had broken out.\n\n"
            "CHAPTER II. THE SCIENCE OF DEDUCTION\n\n"
            "We met next day as he had arranged, and inspected the rooms at No. 221B, Baker Street, of which he had spoken at our meeting. "
            "They consisted of a couple of comfortable bed-rooms and a single large airy sitting-room, cheerfully furnished, and illuminated by two broad windows. "
            "So desirable in every way were the apartments, and so moderate did the terms seem when divided between us, that the bargain was concluded upon the spot, and we at once entered into possession."
        ),
    },
)

CURATED_BY_ID: dict[int, dict[str, Any]] = {int(b["id"]): dict(b) for b in CURATED_GUTENBERG_CLASSICS}


# ---------------------------------------------------------------------------
# Helpers & Security / URL Allowlist
# ---------------------------------------------------------------------------

def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _clean_text(text: str) -> str:
    return str(text or "").replace("\u2014", " - ").replace("\u2013", "-")


def is_gutenberg_allowed_url(url: str) -> bool:
    """Strictly allow only HTTPS URLs on Gutendex or official Project Gutenberg hosts."""
    raw = str(url or "").strip()
    if not raw:
        return False
    try:
        parsed = urlparse(raw)
    except ValueError:
        return False
    if (parsed.scheme or "").lower() != "https":
        return False
    host = (parsed.hostname or "").lower()
    if not host:
        return False
    return host in ALLOWED_GUTENBERG_HOSTS


def _atomic_write_json(path: Path, payload: Any, *, mode: int = 0o600) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + f".tmp.{os.getpid()}.{threading.get_ident()}")
    data = json.dumps(payload, indent=2, ensure_ascii=True)
    tmp.write_text(data, encoding="utf-8")
    try:
        os.chmod(tmp, mode)
    except OSError:
        pass
    os.replace(tmp, path)
    try:
        os.chmod(path, mode)
    except OSError:
        pass


def _safe_book_id(book_id: int | str) -> int:
    try:
        bid = int(str(book_id).strip())
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Invalid Gutenberg book ID: {book_id!r}") from exc
    if bid <= 0 or bid > 50_000_000:
        raise ValueError(f"Gutenberg book ID out of valid range: {bid}")
    return bid


# ---------------------------------------------------------------------------
# Gutenberg Text Parsing (Boilerplate Stripping, Chapters, Paragraphs)
# ---------------------------------------------------------------------------

_START_RE = re.compile(
    r"\*{3}\s*START OF (?:THE|THIS) PROJECT GUTENBERG EBOOK[^\n]*\*{3}",
    re.IGNORECASE,
)
_END_RE = re.compile(
    r"\*{3}\s*END OF (?:THE|THIS) PROJECT GUTENBERG EBOOK[^\n]*\*{3}",
    re.IGNORECASE,
)

_CHAPTER_HEADING_RE = re.compile(
    r"^(?:"
    r"(?:CHAPTER|CHAP\.?|BOOK|PART|LETTER|ACT|SCENE|CANTO|STAVE|SECTION|VOLUME|VOL\.?|EPISTLE)\s+"
    r"(?:[IVXLCDM]+|\d+|[A-Z][a-z]+)\b[^\n]{0,80}"
    r"|(?:PROLOGUE|EPILOGUE|INTRODUCTION|PREFACE|FOREWORD|CONCLUSION)\b[^\n]{0,60}"
    r")$",
    re.IGNORECASE,
)


def strip_gutenberg_boilerplate(raw_text: str) -> str:
    """Strip official Project Gutenberg header and license footer cleanly."""
    txt = str(raw_text or "").replace("\r\n", "\n").replace("\r", "\n")
    m_start = _START_RE.search(txt)
    if m_start:
        txt = txt[m_start.end():]
    m_end = _END_RE.search(txt)
    if m_end:
        txt = txt[:m_end.start()]
    txt = _clean_text(txt)
    # Collapse excess blank lines while preserving paragraph boundaries
    txt = re.sub(r"\n{3,}", "\n\n", txt).strip()
    return txt


def _split_paragraphs(section_text: str) -> list[str]:
    """Convert raw section text into clean narration-ready paragraphs."""
    raw_blocks = re.split(r"\n\s*\n", str(section_text or "").strip())
    paragraphs: list[str] = []
    for blk in raw_blocks:
        # Unwrap hard-wrapped Gutenberg 72-column lines inside a paragraph
        lines = [ln.strip() for ln in blk.splitlines() if ln.strip()]
        if not lines:
            continue
        joined = " ".join(lines)
        joined = re.sub(r"\s{2,}", " ", joined).strip()
        if not joined:
            continue
        # Skip pure ornamental dividers
        if re.fullmatch(r"[\*\-_=~\.\s]+", joined):
            continue
        paragraphs.append(_clean_text(joined))
    return paragraphs


@dataclass
class GutenbergChapter:
    """One structured chapter or reading section of a Project Gutenberg book."""

    index: int
    title: str
    paragraphs: list[str]
    word_count: int = 0
    est_minutes: float = 0.0

    def __post_init__(self) -> None:
        if self.word_count <= 0:
            self.word_count = sum(len(p.split()) for p in self.paragraphs)
        if self.est_minutes <= 0.0:
            self.est_minutes = round(max(0.2, self.word_count / 155.0), 1)

    def full_text(self) -> str:
        return "\n\n".join(self.paragraphs)

    def to_summary(self) -> dict[str, Any]:
        return {
            "index": self.index,
            "title": self.title,
            "paragraph_count": len(self.paragraphs),
            "word_count": self.word_count,
            "est_minutes": self.est_minutes,
            "preview": (self.paragraphs[0][:140] if self.paragraphs else ""),
        }


def parse_book_chapters(
    clean_text: str,
    *,
    book_title: str = "Book",
    fallback_chunk_words: int = 1600,
) -> list[GutenbergChapter]:
    """Split cleaned Gutenberg book text into navigable chapters with clean paragraphs."""
    txt = str(clean_text or "").strip()
    if not txt:
        return [GutenbergChapter(index=0, title=book_title, paragraphs=["(Empty book text)"])]

    blocks = re.split(r"\n\s*\n", txt)
    sections: list[tuple[str, list[str]]] = []
    cur_title = ""
    cur_blocks: list[str] = []

    for blk in blocks:
        stripped = blk.strip()
        if not stripped:
            continue
        first_line = stripped.splitlines()[0].strip()
        if len(stripped.splitlines()) <= 2 and _CHAPTER_HEADING_RE.match(first_line):
            heading = re.sub(r"\s+", " ", stripped).strip()
            if cur_blocks:
                sections.append((cur_title or "Opening", cur_blocks))
            cur_title = _clean_text(heading)
            cur_blocks = []
        else:
            cur_blocks.append(stripped)

    if cur_blocks:
        sections.append((cur_title or book_title, cur_blocks))

    # Filter out tiny table-of-contents / title-page stubs when real chapters exist
    real_sections: list[tuple[str, list[str]]] = []
    for idx_s, (title, sblocks) in enumerate(sections):
        paras = _split_paragraphs("\n\n".join(sblocks))
        if not paras:
            continue
        wc = sum(len(p.split()) for p in paras)
        if wc < 15 and len(sections) > 2:
            continue
        if idx_s == 0 and title == "Opening" and wc < 140 and len(sections) > 2:
            continue
        real_sections.append((title, paras))

    # If the book had no detected chapter headings and is long, slice into balanced reading sections
    if len(real_sections) <= 1:
        all_paras = real_sections[0][1] if real_sections else _split_paragraphs(txt)
        total_words = sum(len(p.split()) for p in all_paras)
        if total_words > fallback_chunk_words * 1.4:
            sliced: list[GutenbergChapter] = []
            buf: list[str] = []
            buf_words = 0
            sec_idx = 0
            for p in all_paras:
                pw = len(p.split())
                if buf and buf_words + pw > fallback_chunk_words:
                    sliced.append(GutenbergChapter(index=sec_idx, title=f"Section {sec_idx + 1}", paragraphs=buf))
                    sec_idx += 1
                    buf = []
                    buf_words = 0
                buf.append(p)
                buf_words += pw
            if buf:
                sliced.append(GutenbergChapter(index=sec_idx, title=f"Section {sec_idx + 1}", paragraphs=buf))
            return sliced
        return [
            GutenbergChapter(
                index=0,
                title=real_sections[0][0] if real_sections else book_title,
                paragraphs=all_paras or ["(No readable text)"],
            )
        ]

    return [
        GutenbergChapter(index=i, title=title, paragraphs=paras)
        for i, (title, paras) in enumerate(real_sections)
    ]


# ---------------------------------------------------------------------------
# Online Gutendex Search & Project Gutenberg Plain-Text Download
# ---------------------------------------------------------------------------

def _pick_text_url_from_formats(formats: Mapping[str, Any], book_id: int) -> str:
    if isinstance(formats, Mapping):
        for key in (
            "text/plain; charset=utf-8",
            "text/plain; charset=us-ascii",
            "text/plain",
        ):
            val = str(formats.get(key) or "").strip()
            if val and not val.endswith(".zip") and is_gutenberg_allowed_url(val):
                return val
        for key, val in formats.items():
            if str(key).lower().startswith("text/plain"):
                s = str(val or "").strip()
                if s and not s.endswith(".zip") and is_gutenberg_allowed_url(s):
                    return s
    return f"https://www.gutenberg.org/cache/epub/{book_id}/pg{book_id}.txt"


def _normalize_gutendex_book(raw: Mapping[str, Any]) -> dict[str, Any]:
    bid = int(raw.get("id") or 0)
    authors_raw = raw.get("authors") or []
    authors: list[str] = []
    for a in authors_raw:
        if isinstance(a, Mapping) and a.get("name"):
            name = str(a["name"]).strip()
            # Convert "Shelley, Mary Wollstonecraft" -> "Mary Wollstonecraft Shelley"
            if "," in name:
                parts = [p.strip() for p in name.split(",", 1)]
                if parts[1]:
                    name = f"{parts[1]} {parts[0]}"
            authors.append(_clean_text(name))
        elif isinstance(a, str) and a.strip():
            authors.append(_clean_text(a.strip()))
    formats = raw.get("formats") if isinstance(raw.get("formats"), Mapping) else {}
    summaries = raw.get("summaries") or []
    summary = _clean_text(str(summaries[0])) if summaries else ""
    cover_url = str(formats.get("image/jpeg") or "")
    if cover_url and not is_gutenberg_allowed_url(cover_url):
        cover_url = ""
    return {
        "id": bid,
        "title": _clean_text(str(raw.get("title") or f"Book #{bid}")),
        "authors": authors or ["Unknown Author"],
        "subjects": [_clean_text(str(s)) for s in (raw.get("subjects") or [])[:8]],
        "bookshelves": [_clean_text(str(b)) for b in (raw.get("bookshelves") or [])[:6]],
        "languages": [str(l) for l in (raw.get("languages") or ["en"])],
        "download_count": int(raw.get("download_count") or 0),
        "summary": summary[:320],
        "text_url": _pick_text_url_from_formats(formats, bid),
        "cover_url": cover_url,
        "source": "gutendex",
    }


def search_curated_classics(query: str = "", *, topic: str = "", limit: int = 25) -> list[dict[str, Any]]:
    """Instant 0-network search across the bundled 12 curated public-domain classics."""
    q = str(query or "").strip().lower()
    t = str(topic or "").strip().lower()
    if t == "all":
        t = ""
    out: list[dict[str, Any]] = []
    for item in CURATED_GUTENBERG_CLASSICS:
        hay = " ".join([
            str(item["id"]),
            item["title"],
            " ".join(item["authors"]),
            " ".join(item["subjects"]),
            " ".join(item["bookshelves"]),
            item.get("summary", ""),
        ]).lower()
        if q and not all(tok in hay for tok in q.split()):
            continue
        if t and t not in hay:
            continue
        rec = dict(item)
        rec.pop("sample_text", None)
        rec["text_url"] = f"https://www.gutenberg.org/cache/epub/{item['id']}/pg{item['id']}.txt"
        rec["cover_url"] = f"https://www.gutenberg.org/cache/epub/{item['id']}/pg{item['id']}.cover.medium.jpg"
        rec["source"] = "curated_offline"
        out.append(rec)
        if len(out) >= limit:
            break
    return out


def _search_gutenberg_org_direct(
    query: str = "",
    *,
    topic: str = "",
    limit: int = 25,
    timeout: float = 6.0,
) -> list[dict[str, Any]]:
    """Fast direct search against official Project Gutenberg (~0.35s) with zero third-party deps."""
    import html as _html

    combined = " ".join(x for x in (query.strip(), topic.strip()) if x).strip()
    if combined:
        url = f"https://www.gutenberg.org/ebooks/search/?query={quote_plus(combined)}&sort_order=downloads"
    else:
        url = "https://www.gutenberg.org/ebooks/search/?sort_order=downloads"
    if not is_gutenberg_allowed_url(url):
        return []
    req = urllib.request.Request(url, headers={"User-Agent": GUTENBERG_USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw_html = resp.read(250_000).decode("utf-8", errors="replace")
    books: list[dict[str, Any]] = []
    seen: set[int] = set()
    for block in re.findall(r'<li class="booklink">(.*?)</li>', raw_html, re.S):
        m_id = re.search(r"/ebooks/(\d+)", block)
        if not m_id:
            continue
        bid = int(m_id.group(1))
        if bid in seen:
            continue
        seen.add(bid)
        m_t = re.search(r'<span class="title">(.*?)</span>', block, re.S)
        m_a = re.search(r'<span class="subtitle">(.*?)</span>', block, re.S)
        m_dl = re.search(r'<span class="extra">([\d,]+)\s+downloads', block, re.I)
        title = _clean_text(_html.unescape(re.sub(r"<[^>]+>", "", m_t.group(1)).strip())) if m_t else f"Book #{bid}"
        author = _clean_text(_html.unescape(re.sub(r"<[^>]+>", "", m_a.group(1)).strip())) if m_a else "Unknown Author"
        dl_n = int(m_dl.group(1).replace(",", "")) if m_dl else 0
        books.append({
            "id": bid,
            "title": title,
            "authors": [author] if author else ["Unknown Author"],
            "subjects": [topic] if topic else [],
            "bookshelves": [topic] if topic else [],
            "languages": ["en"],
            "download_count": dl_n,
            "summary": str(CURATED_BY_ID.get(bid, {}).get("summary") or ""),
            "text_url": f"https://www.gutenberg.org/cache/epub/{bid}/pg{bid}.txt",
            "cover_url": f"https://www.gutenberg.org/cache/epub/{bid}/pg{bid}.cover.medium.jpg",
            "source": "gutenberg_org_live",
        })
        if len(books) >= limit:
            break
    return books


def search_gutenberg_catalog(
    query: str = "",
    *,
    topic: str = "",
    language: str = "en",
    page: int = 1,
    limit: int = 25,
    offline_only: bool = False,
    timeout: float = 6.0,
) -> dict[str, Any]:
    """Search Project Gutenberg's 75,000+ catalog (direct Gutenberg.org -> Gutendex -> offline fallback)."""
    clean_q = str(query or "").strip()
    clean_topic = str(topic or "").strip()
    if clean_topic.lower() == "all":
        clean_topic = ""

    if offline_only:
        hits = search_curated_classics(clean_q, topic=clean_topic, limit=limit)
        return {
            "ok": True,
            "source": "curated_offline",
            "query": clean_q,
            "topic": clean_topic,
            "count": len(hits),
            "total": len(hits),
            "results": hits,
            "constitutional": constitutional_metadata(),
        }

    # Tier 1: Fast direct official Project Gutenberg search (~0.35s)
    last_err = ""
    try:
        direct = _search_gutenberg_org_direct(clean_q, topic=clean_topic, limit=limit, timeout=timeout)
        if direct:
            return {
                "ok": True,
                "source": "gutenberg_org_live",
                "query": clean_q,
                "topic": clean_topic,
                "total": max(len(direct), 75000 if not clean_q and not clean_topic else len(direct)),
                "count": len(direct),
                "results": direct[:limit],
                "constitutional": constitutional_metadata(),
            }
    except Exception as exc:
        last_err = str(exc)[:180]

    # Tier 2: Gutendex open JSON API mirror
    params: dict[str, str] = {"page": str(max(1, int(page)))}
    if clean_q:
        params["search"] = clean_q
    if clean_topic:
        params["topic"] = clean_topic
    if language and language.lower() != "all":
        params["languages"] = language.lower()

    url = f"{GUTENDEX_API_BASE}?{urlencode(params)}"
    if not is_gutenberg_allowed_url(url):
        raise ValueError(f"Blocked non-Gutenberg search URL: {url}")

    try:
        req = urllib.request.Request(
            url,
            headers={"User-Agent": GUTENBERG_USER_AGENT, "Accept": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=min(5.0, timeout)) as resp:
            doc = json.loads(resp.read().decode("utf-8", errors="replace"))
        raw_results = doc.get("results") if isinstance(doc, Mapping) else []
        books = [_normalize_gutendex_book(it) for it in (raw_results or []) if isinstance(it, Mapping)]
        return {
            "ok": True,
            "source": "gutendex_live",
            "query": clean_q,
            "topic": clean_topic,
            "total": int(doc.get("count") or len(books)) if isinstance(doc, Mapping) else len(books),
            "count": min(len(books), limit),
            "results": books[:limit],
            "constitutional": constitutional_metadata(),
        }
    except Exception as exc:
        hits = search_curated_classics(clean_q, topic=clean_topic, limit=limit)
        return {
            "ok": True,
            "source": "curated_offline_fallback",
            "fallback_reason": (last_err or str(exc))[:180],
            "query": clean_q,
            "topic": clean_topic,
            "total": len(hits),
            "count": len(hits),
            "results": hits,
            "constitutional": constitutional_metadata(),
        }


def download_gutenberg_text(
    book_id: int | str,
    *,
    preferred_url: str = "",
    timeout: float = 15.0,
) -> tuple[str, str]:
    """Download UTF-8 plain text for a Project Gutenberg eBook from official allowlisted mirrors."""
    bid = _safe_book_id(book_id)
    candidates: list[str] = []
    if preferred_url and is_gutenberg_allowed_url(preferred_url) and not preferred_url.endswith(".zip"):
        candidates.append(preferred_url)
    for url in (
        f"https://www.gutenberg.org/cache/epub/{bid}/pg{bid}.txt",
        f"https://www.gutenberg.org/files/{bid}/{bid}-0.txt",
        f"https://www.gutenberg.org/files/{bid}/{bid}.txt",
    ):
        if url not in candidates:
            candidates.append(url)

    last_err = "No candidate mirrors attempted"
    for url in candidates:
        if not is_gutenberg_allowed_url(url):
            continue
        try:
            req = urllib.request.Request(url, headers={"User-Agent": GUTENBERG_USER_AGENT})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read(12_000_000)  # 12 MB safety cap per book
            if not raw:
                continue
            try:
                text = raw.decode("utf-8")
            except UnicodeDecodeError:
                text = raw.decode("latin-1", errors="replace")
            if len(text.strip()) >= 80:
                return text, url
        except Exception as exc:
            last_err = str(exc)[:180]
            continue
    raise RuntimeError(f"Could not download Project Gutenberg eBook #{bid}: {last_err}")


# ---------------------------------------------------------------------------
# Local Gutenberg Library Store (Books, Bookmarks, Queue, Search)
# ---------------------------------------------------------------------------

class GutenbergLibraryStore:
    """Atomic local storage for downloaded Gutenberg books, reading bookmarks, and Zoe's queue."""

    def __init__(self, library_dir: Path | str | None = None) -> None:
        self.root = Path(library_dir).expanduser() if library_dir is not None else DEFAULT_GUTENBERG_LIBRARY_DIR
        self.books_dir = self.root / "books"
        self.state_path = self.root / "library_state.json"
        self._lock = threading.RLock()

    def _book_dir(self, book_id: int | str) -> Path:
        bid = _safe_book_id(book_id)
        return self.books_dir / str(bid)

    def _load_state(self) -> dict[str, Any]:
        with self._lock:
            if self.state_path.is_file():
                try:
                    raw = json.loads(self.state_path.read_text(encoding="utf-8"))
                    if isinstance(raw, dict):
                        raw.setdefault("bookmarks", {})
                        raw.setdefault("zoe_bookmarks", {})
                        raw.setdefault("zoe_queue", [2680, 84, 5001, 11, 1497])
                        raw.setdefault("favorites", [])
                        raw.setdefault("last_audience", "You")
                        return raw
                except Exception:
                    pass
            return {
                "contract": GUTENBERG_CONTRACT,
                "bookmarks": {},
                "zoe_bookmarks": {},
                "zoe_queue": [2680, 84, 5001, 11, 1497],
                "favorites": [],
                "last_audience": "You",
            }

    def _save_state(self, state: Mapping[str, Any]) -> None:
        with self._lock:
            _atomic_write_json(self.state_path, dict(state), mode=0o600)

    def is_downloaded(self, book_id: int | str) -> bool:
        bdir = self._book_dir(book_id)
        return (bdir / "book.txt").is_file()

    def save_book_text(
        self,
        book_id: int | str,
        raw_text: str,
        *,
        meta: Mapping[str, Any] | None = None,
        source_url: str = "",
        is_sample: bool = False,
    ) -> dict[str, Any]:
        """Strip Gutenberg boilerplate, seal SHA-384 digest, and save book locally."""
        bid = _safe_book_id(book_id)
        bdir = self._book_dir(bid)
        bdir.mkdir(parents=True, exist_ok=True)
        cleaned = strip_gutenberg_boilerplate(raw_text)
        base_meta = dict(CURATED_BY_ID.get(bid) or {})
        base_meta.pop("sample_text", None)
        if isinstance(meta, Mapping):
            for k, v in meta.items():
                if k != "sample_text" and v is not None:
                    base_meta[k] = v
        title = _clean_text(str(base_meta.get("title") or f"Project Gutenberg #{bid}"))
        chapters = parse_book_chapters(cleaned, book_title=title)
        word_count = sum(c.word_count for c in chapters)
        digest = hashlib.sha384(cleaned.encode("utf-8")).hexdigest()
        rec = {
            "id": bid,
            "title": title,
            "authors": list(base_meta.get("authors") or ["Unknown Author"]),
            "subjects": list(base_meta.get("subjects") or []),
            "bookshelves": list(base_meta.get("bookshelves") or []),
            "languages": list(base_meta.get("languages") or ["en"]),
            "summary": _clean_text(str(base_meta.get("summary") or "")),
            "source_url": source_url or str(base_meta.get("text_url") or ""),
            "is_sample": bool(is_sample),
            "chapter_count": len(chapters),
            "word_count": word_count,
            "est_minutes": round(max(0.5, word_count / 155.0), 1),
            "text_sha384": digest,
            "saved_utc": _utc_now_iso(),
            "constitutional": constitutional_metadata(),
        }
        (bdir / "book.txt").write_text(cleaned, encoding="utf-8")
        _atomic_write_json(bdir / "meta.json", rec, mode=0o600)
        return rec

    def ensure_book(
        self,
        book_id: int | str,
        *,
        meta: Mapping[str, Any] | None = None,
        allow_download: bool = True,
        force_download: bool = False,
        timeout: float = 15.0,
    ) -> dict[str, Any]:
        """Ensure a Gutenberg book is cached locally, downloading full text or loading bundled classic."""
        bid = _safe_book_id(book_id)
        bdir = self._book_dir(bid)
        meta_path = bdir / "meta.json"
        txt_path = bdir / "book.txt"
        existing_meta: dict[str, Any] = {}
        if meta_path.is_file():
            try:
                existing_meta = json.loads(meta_path.read_text(encoding="utf-8"))
            except Exception:
                existing_meta = {}

        if txt_path.is_file() and not force_download and not (allow_download and existing_meta.get("is_sample")):
            if not existing_meta:
                return self.save_book_text(bid, txt_path.read_text(encoding="utf-8", errors="replace"), meta=meta)
            return existing_meta

        if allow_download:
            pref_url = str((meta or {}).get("text_url") or existing_meta.get("source_url") or "")
            try:
                raw_txt, used_url = download_gutenberg_text(bid, preferred_url=pref_url, timeout=timeout)
                return self.save_book_text(bid, raw_txt, meta=meta, source_url=used_url, is_sample=False)
            except Exception:
                if txt_path.is_file() and existing_meta:
                    return existing_meta
                if bid not in CURATED_BY_ID:
                    raise

        if bid in CURATED_BY_ID:
            cur = CURATED_BY_ID[bid]
            return self.save_book_text(
                bid,
                str(cur["sample_text"]),
                meta=cur,
                source_url=f"bundled://curated/{bid}",
                is_sample=True,
            )
        raise FileNotFoundError(f"Gutenberg book #{bid} is not cached locally and downloading is disabled.")

    def load_book(
        self,
        book_id: int | str,
        *,
        allow_download: bool = False,
        meta: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Load metadata and parsed chapters for a Gutenberg book."""
        bid = _safe_book_id(book_id)
        rec = self.ensure_book(bid, meta=meta, allow_download=allow_download)
        txt = (self._book_dir(bid) / "book.txt").read_text(encoding="utf-8", errors="replace")
        chapters = parse_book_chapters(txt, book_title=str(rec.get("title") or f"Book #{bid}"))
        return {
            "meta": rec,
            "chapters": chapters,
            "chapter_summaries": [c.to_summary() for c in chapters],
            "bookmark": self.get_bookmark(bid, who="user"),
            "zoe_bookmark": self.get_bookmark(bid, who="zoe"),
        }

    def list_local_books(self) -> list[dict[str, Any]]:
        """List all locally cached Gutenberg books sorted by most recently saved."""
        out: list[dict[str, Any]] = []
        if not self.books_dir.is_dir():
            return out
        for bdir in sorted(self.books_dir.iterdir()):
            if not bdir.is_dir() or not (bdir / "book.txt").is_file():
                continue
            mpath = bdir / "meta.json"
            if mpath.is_file():
                try:
                    rec = json.loads(mpath.read_text(encoding="utf-8"))
                    if isinstance(rec, dict):
                        rec["bookmark"] = self.get_bookmark(rec.get("id", bdir.name), who="user")
                        rec["zoe_bookmark"] = self.get_bookmark(rec.get("id", bdir.name), who="zoe")
                        out.append(rec)
                        continue
                except Exception:
                    pass
            try:
                bid = _safe_book_id(bdir.name)
                out.append({
                    "id": bid,
                    "title": f"Project Gutenberg #{bid}",
                    "authors": ["Unknown Author"],
                    "is_sample": False,
                    "chapter_count": 1,
                })
            except ValueError:
                continue
        out.sort(key=lambda r: str(r.get("saved_utc") or ""), reverse=True)
        return out

    def grep_book(self, book_id: int | str, query: str, *, max_hits: int = 30) -> list[dict[str, Any]]:
        """Fast 0-token substring search across all chapters and paragraphs of a cached book."""
        q = str(query or "").strip().lower()
        if not q:
            return []
        loaded = self.load_book(book_id, allow_download=False)
        hits: list[dict[str, Any]] = []
        for ch in loaded["chapters"]:
            for pidx, para in enumerate(ch.paragraphs):
                if q in para.lower():
                    hits.append({
                        "chapter_index": ch.index,
                        "chapter_title": ch.title,
                        "paragraph_index": pidx,
                        "snippet": para[:240],
                    })
                    if len(hits) >= max_hits:
                        return hits
        return hits

    def get_bookmark(self, book_id: int | str, *, who: str = "user") -> dict[str, Any]:
        bid = str(_safe_book_id(book_id))
        st = self._load_state()
        bucket = "zoe_bookmarks" if who == "zoe" else "bookmarks"
        bm = (st.get(bucket) or {}).get(bid)
        if isinstance(bm, Mapping):
            return {
                "book_id": int(bid),
                "chapter_index": int(bm.get("chapter_index") or 0),
                "paragraph_index": int(bm.get("paragraph_index") or 0),
                "percent": float(bm.get("percent") or 0.0),
                "audience": str(bm.get("audience") or ("Zoe (Self-Study)" if who == "zoe" else "You")),
                "updated_utc": str(bm.get("updated_utc") or ""),
            }
        return {
            "book_id": int(bid),
            "chapter_index": 0,
            "paragraph_index": 0,
            "percent": 0.0,
            "audience": "Zoe (Self-Study)" if who == "zoe" else "You",
            "updated_utc": "",
        }

    def save_bookmark(
        self,
        book_id: int | str,
        *,
        chapter_index: int,
        paragraph_index: int,
        percent: float = 0.0,
        who: str = "user",
        audience: str = "You",
    ) -> dict[str, Any]:
        bid = _safe_book_id(book_id)
        with self._lock:
            st = self._load_state()
            bucket = "zoe_bookmarks" if who == "zoe" else "bookmarks"
            rec = {
                "book_id": bid,
                "chapter_index": max(0, int(chapter_index)),
                "paragraph_index": max(0, int(paragraph_index)),
                "percent": round(max(0.0, min(100.0, float(percent))), 1),
                "audience": _clean_text(str(audience or ("Zoe (Self-Study)" if who == "zoe" else "You"))),
                "updated_utc": _utc_now_iso(),
            }
            st.setdefault(bucket, {})[str(bid)] = rec
            if who != "zoe" and audience:
                st["last_audience"] = rec["audience"]
            self._save_state(st)
            return rec

    def get_zoe_queue(self) -> list[int]:
        st = self._load_state()
        out: list[int] = []
        for x in (st.get("zoe_queue") or []):
            try:
                bid = _safe_book_id(x)
                if bid not in out:
                    out.append(bid)
            except ValueError:
                continue
        return out

    def add_to_zoe_queue(self, book_id: int | str) -> list[int]:
        bid = _safe_book_id(book_id)
        with self._lock:
            st = self._load_state()
            q = [int(x) for x in self.get_zoe_queue()]
            if bid not in q:
                q.append(bid)
            st["zoe_queue"] = q
            self._save_state(st)
            return q

    def remove_from_zoe_queue(self, book_id: int | str) -> list[int]:
        bid = _safe_book_id(book_id)
        with self._lock:
            st = self._load_state()
            q = [x for x in self.get_zoe_queue() if x != bid]
            st["zoe_queue"] = q
            self._save_state(st)
            return q

    def get_last_audience(self) -> str:
        return str(self._load_state().get("last_audience") or "You")


# ---------------------------------------------------------------------------
# SHA-384 Hash-Chained Zoe Reading Journal Ledger
# ---------------------------------------------------------------------------

class ZoeReadingJournal:
    """Tamper-evident SHA-384 hash-chained reading journal for Zoe's self-study & shared sessions."""

    GENESIS_HASH: str = "0" * 96

    def __init__(self, journal_path: Path | str | None = None) -> None:
        self.path = (
            Path(journal_path).expanduser()
            if journal_path is not None
            else (DEFAULT_GUTENBERG_LIBRARY_DIR / "zoe_reading_journal.json")
        )
        self._lock = threading.RLock()

    def _load(self) -> dict[str, Any]:
        with self._lock:
            if self.path.is_file():
                try:
                    raw = json.loads(self.path.read_text(encoding="utf-8"))
                    if isinstance(raw, dict) and isinstance(raw.get("entries"), list):
                        return raw
                except Exception:
                    pass
            return {
                "contract": GUTENBERG_JOURNAL_CONTRACT,
                "entries": [],
                "constitutional": constitutional_metadata(),
            }

    def entries(self, *, book_id: int | None = None, mode: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        doc = self._load()
        items = list(doc.get("entries") or [])
        if book_id is not None:
            bid = _safe_book_id(book_id)
            items = [e for e in items if int(e.get("book_id") or 0) == bid]
        if mode:
            items = [e for e in items if str(e.get("mode") or "") == mode]
        if limit > 0:
            items = items[-limit:]
        return items

    def record_entry(
        self,
        *,
        book_id: int,
        title: str,
        author: str,
        chapter_index: int,
        chapter_title: str,
        paragraph_index: int = 0,
        mode: str = "self_quiet",
        audience: str = "Zoe (Self-Study)",
        lead_sister: str = "zoe",
        support_sister: str = "sage",
        verifier_sister: str = "mono",
        backend_spec: str = "offline/grounded",
        key_themes: Sequence[str] = (),
        favorite_quote: str = "",
        reflection: str = "",
        next_question: str = "",
        spoken_via_lume: bool = False,
        voice_id: str = "",
    ) -> dict[str, Any]:
        with self._lock:
            doc = self._load()
            entries = list(doc.get("entries") or [])
            prev_hash = str(entries[-1].get("entry_sha384")) if entries else self.GENESIS_HASH
            seq = len(entries) + 1
            body: dict[str, Any] = {
                "seq": seq,
                "entry_id": f"zoe-read-{seq:05d}",
                "timestamp_utc": _utc_now_iso(),
                "book_id": _safe_book_id(book_id),
                "title": _clean_text(title),
                "author": _clean_text(author),
                "chapter_index": max(0, int(chapter_index)),
                "chapter_title": _clean_text(chapter_title),
                "paragraph_index": max(0, int(paragraph_index)),
                "mode": str(mode or "self_quiet"),
                "audience": _clean_text(audience),
                "council": {
                    "lead": str(lead_sister),
                    "support": str(support_sister),
                    "verifier": str(verifier_sister),
                },
                "backend_spec": str(backend_spec),
                "key_themes": [_clean_text(str(t)) for t in key_themes][:8],
                "favorite_quote": _clean_text(favorite_quote)[:320],
                "reflection": _clean_text(reflection)[:900],
                "next_question": _clean_text(next_question)[:280],
                "spoken_via_lume": bool(spoken_via_lume),
                "voice_id": str(voice_id or ""),
                "prev_sha384": prev_hash,
                "constitutional": constitutional_metadata(),
            }
            body["entry_sha384"] = canonical_sha384(body)
            entries.append(body)
            doc["entries"] = entries
            doc["updated_utc"] = body["timestamp_utc"]
            _atomic_write_json(self.path, doc, mode=0o600)
            return body

    def verify_integrity(self) -> dict[str, Any]:
        doc = self._load()
        entries = list(doc.get("entries") or [])
        expected_prev = self.GENESIS_HASH
        for idx, entry in enumerate(entries):
            if not isinstance(entry, Mapping):
                return {"ok": False, "count": len(entries), "failed_index": idx, "reason": "malformed_entry"}
            if str(entry.get("prev_sha384") or "") != expected_prev:
                return {"ok": False, "count": len(entries), "failed_index": idx, "reason": "broken_chain_link"}
            stored = str(entry.get("entry_sha384") or "")
            check_obj = {k: v for k, v in entry.items() if k != "entry_sha384"}
            recomputed = canonical_sha384(check_obj)
            if stored != recomputed:
                return {"ok": False, "count": len(entries), "failed_index": idx, "reason": "sha384_mismatch"}
            expected_prev = stored
        return {
            "ok": True,
            "count": len(entries),
            "head_sha384": expected_prev,
            "constitutional": constitutional_metadata(),
        }

    def summary(self) -> dict[str, Any]:
        doc = self._load()
        entries = list(doc.get("entries") or [])
        integ = self.verify_integrity()
        unique_books = sorted({int(e.get("book_id") or 0) for e in entries if e.get("book_id")})
        self_entries = sum(1 for e in entries if str(e.get("mode") or "").startswith("self"))
        listener_entries = sum(1 for e in entries if str(e.get("mode") or "") == "read_to_listener")
        aloud_entries = sum(1 for e in entries if bool(e.get("spoken_via_lume")))
        return {
            "contract": GUTENBERG_JOURNAL_CONTRACT,
            "total_entries": len(entries),
            "unique_books_read": len(unique_books),
            "book_ids": unique_books,
            "self_study_entries": self_entries,
            "listener_entries": listener_entries,
            "lume_spoken_entries": aloud_entries,
            "integrity_ok": bool(integ["ok"]),
            "head_sha384": integ.get("head_sha384", self.GENESIS_HASH),
            "constitutional": constitutional_metadata(),
        }


# ---------------------------------------------------------------------------
# Zoe Book Companion (Grounded Passage Reflection, Q&A & Self-Book Selection)
# ---------------------------------------------------------------------------

def _extract_passage_themes(text: str, *, max_themes: int = 5) -> list[str]:
    words = re.findall(r"[A-Za-z][A-Za-z']{4,}", str(text or "").lower())
    counts = Counter(w.strip("'") for w in words if w.strip("'") not in _STOPWORDS)
    return [w for w, _c in counts.most_common(max_themes)]


def _extract_favorite_quote(paragraphs: Sequence[str]) -> str:
    """Select one crisp, well-formed verbatim sentence directly from the chapter text."""
    candidates: list[str] = []
    for p in paragraphs[:14]:
        for sent in re.split(r"(?<=[.!?])\s+", str(p or "").strip()):
            s = sent.strip()
            if 48 <= len(s) <= 210:
                candidates.append(s)
    if candidates:
        # Prefer sentences with balanced length near ~115 chars
        candidates.sort(key=lambda s: abs(len(s) - 115))
        return _clean_text(candidates[0])
    if paragraphs:
        return _clean_text(str(paragraphs[0])[:200])
    return ""


class ZoeBookCompanion:
    """Zoe's grounded reading intelligence: introduces chapters, reflects for herself, and answers listeners."""

    SYSTEM_PROMPT = (
        "You are Zoe, reading a public-domain Project Gutenberg book inside GEM with Lume as your native voice. "
        "Be warm, lucid, concise, and grounded strictly in the provided book passage. "
        "RULES: Never invent plot events or quotes absent from the passage; use zero U+2014 em dashes; "
        "never make clinical claims or claim sentience."
    )

    def __init__(
        self,
        *,
        journal: ZoeReadingJournal | None = None,
        zoe_url: str | None = None,
    ) -> None:
        self.journal = journal or ZoeReadingJournal()
        self.zoe_url = zoe_url

    def _query_zoe_backend(
        self,
        prompt_text: str,
        *,
        offline_only: bool = False,
        max_tokens: int = 220,
        timeout_sec: float = 10.0,
    ) -> tuple[str, str]:
        """Try Zoe :8088 -> local Ollama -> return ('', 'offline/grounded')."""
        if offline_only or os.environ.get("PYTEST_CURRENT_TEST"):
            return "", "offline/grounded"
        det = detect_zoe_llm(self.zoe_url, timeout=0.8)
        if det.get("online"):
            try:
                res = query_zoe_llm(
                    prompt_text,
                    system_prompt=self.SYSTEM_PROMPT,
                    url=self.zoe_url,
                    temperature=0.2,
                    max_tokens=max_tokens,
                    timeout_sec=min(8.0, timeout_sec),
                )
                txt = _clean_text(str(res.get("text") or "").strip())
                if txt:
                    return txt, "zoe/qwen4"
            except Exception:
                pass
        try:
            from zoe_mode.providers import list_ollama_models, query_model

            ollama = list_ollama_models(timeout=0.8)
            chosen = ""
            for pref in ("ollama/zoe-brain", "ollama/gemma4", "ollama/qwen"):
                for item in ollama:
                    sp = str(item.get("spec") or "")
                    if sp.startswith(pref):
                        chosen = sp
                        break
                if chosen:
                    break
            if not chosen and ollama:
                chosen = str(ollama[0].get("spec") or "")
            if chosen:
                res = query_model(
                    chosen,
                    prompt_text,
                    system_prompt=self.SYSTEM_PROMPT,
                    temperature=0.2,
                    max_tokens=max_tokens,
                    config={"ollama_think": False},
                    timeout_sec=min(10.0, timeout_sec),
                )
                txt = _clean_text(str(res.get("text") or "").strip())
                if txt:
                    return txt, chosen
        except Exception:
            pass
        return "", "offline/grounded"

    def compose_listener_intro(
        self,
        book_meta: Mapping[str, Any],
        chapter: GutenbergChapter,
        *,
        audience: str = "You",
        self_mode: bool = False,
    ) -> str:
        """Compose a concise spoken opening tailored to the listener or Zoe's self-study."""
        title = _clean_text(str(book_meta.get("title") or "this book"))
        authors = list(book_meta.get("authors") or ["Unknown Author"])
        author = _clean_text(str(authors[0]))
        who = _clean_text(str(audience or "You")).strip()
        if self_mode or who.lower().startswith("zoe"):
            return (
                f"Opening {title} by {author}, {chapter.title}, for my own reading session. "
                f"About {chapter.est_minutes} minutes in this section."
            )
        if who.lower() in ("you", "me", ""):
            return f"Let's read {title} by {author}. Starting {chapter.title}."
        if who.lower() == "bedtime story":
            return f"Settling in for a quiet reading of {title} by {author}. {chapter.title}."
        return f"Hello {who}. Let's read {title} by {author} together. Starting {chapter.title}."

    def choose_book_for_self(
        self,
        store: GutenbergLibraryStore,
        *,
        mood: str = "",
        topic: str = "",
    ) -> dict[str, Any]:
        """Allow Zoe to select a book for herself from her queue, shelf, or curated classics."""
        council = route_nine_sisters(f"zoe self reading book {mood} {topic}")
        query = f"{mood} {topic}".strip()
        if query:
            hits = search_curated_classics(query, limit=6)
            if hits:
                chosen = hits[0]
                return {
                    "book_id": int(chosen["id"]),
                    "title": chosen["title"],
                    "authors": chosen["authors"],
                    "reason": f"Matched Zoe's {query!r} study interest via {council['lead']['name']} chair.",
                    "council": council,
                }
        queue_ids = store.get_zoe_queue()
        journal_entries = self.journal.entries(limit=200)
        recent_counts = Counter(int(e.get("book_id") or 0) for e in journal_entries)
        if queue_ids:
            # Prefer least-recently-studied book in Zoe's reading queue
            queue_ids_sorted = sorted(queue_ids, key=lambda bid: (recent_counts.get(bid, 0), queue_ids.index(bid)))
            bid = queue_ids_sorted[0]
            local_meta = CURATED_BY_ID.get(bid)
            if local_meta is None:
                for lb in store.list_local_books():
                    if int(lb.get("id") or 0) == bid:
                        local_meta = lb
                        break
            title = str((local_meta or {}).get("title") or f"Project Gutenberg #{bid}")
            authors = list((local_meta or {}).get("authors") or ["Unknown Author"])
            return {
                "book_id": bid,
                "title": title,
                "authors": authors,
                "reason": f"Selected next unread priority from Zoe's self-study queue ({len(queue_ids)} queued).",
                "council": council,
            }
        # Default fallback: Marcus Aurelius Meditations
        fallback = CURATED_GUTENBERG_CLASSICS[1]
        return {
            "book_id": int(fallback["id"]),
            "title": fallback["title"],
            "authors": list(fallback["authors"]),
            "reason": "Selected default philosophical companion from curated public-domain shelf.",
            "council": council,
        }

    def reflect_on_chapter(
        self,
        book_meta: Mapping[str, Any],
        chapter: GutenbergChapter,
        *,
        paragraph_index: int = 0,
        mode: str = "self_quiet",
        audience: str = "Zoe (Self-Study)",
        spoken_via_lume: bool = False,
        voice_id: str = "",
        offline_only: bool = False,
        record_to_journal: bool = True,
    ) -> dict[str, Any]:
        """Generate a grounded Zoe reflection on a chapter and seal it into ZoeReadingJournal."""
        title = _clean_text(str(book_meta.get("title") or f"Book #{book_meta.get('id')}"))
        authors = list(book_meta.get("authors") or ["Unknown Author"])
        author = _clean_text(str(authors[0]))
        excerpt = chapter.full_text()[:3200]
        themes = _extract_passage_themes(excerpt, max_themes=5)
        quote = _extract_favorite_quote(chapter.paragraphs)
        council = route_nine_sisters(f"{title} {chapter.title} {' '.join(themes)}")

        prompt = (
            f"Book: {title} by {author}\n"
            f"Chapter: {chapter.title}\n"
            f"Mode: {mode} (Audience: {audience})\n"
            f"Passage Excerpt:\n{excerpt}\n\n"
            "Write a brief, thoughtful 2-3 sentence reading reflection grounded strictly in this excerpt, "
            "plus one concise curiosity question to keep in mind for the next chapter. "
            "Format:\nReflection: <text>\nNext Question: <question>"
        )
        llm_txt, backend_spec = self._query_zoe_backend(prompt, offline_only=offline_only, max_tokens=220)
        reflection = ""
        next_q = ""
        if llm_txt:
            m_ref = re.search(r"Reflection:\s*(.+?)(?:\nNext Question:|$)", llm_txt, re.IGNORECASE | re.DOTALL)
            m_q = re.search(r"Next Question:\s*(.+)$", llm_txt, re.IGNORECASE | re.DOTALL)
            reflection = _clean_text(m_ref.group(1).strip()) if m_ref else _clean_text(llm_txt.strip())
            next_q = _clean_text(m_q.group(1).strip()) if m_q else ""

        if not reflection:
            theme_str = ", ".join(themes[:4]) if themes else "character and perspective"
            first_line = _clean_text(chapter.paragraphs[0][:160]) if chapter.paragraphs else ""
            reflection = (
                f"In {chapter.title} of {title}, {author} foregrounds {theme_str}. "
                f"The passage opens with '{first_line}' and frames the central tension across {chapter.word_count} words."
            )
        if not next_q:
            focus = themes[0] if themes else "the narrator's premise"
            next_q = f"How will {author} test or complicate {focus} in the next section?"

        if record_to_journal:
            entry = self.journal.record_entry(
                book_id=int(book_meta.get("id") or 1),
                title=title,
                author=author,
                chapter_index=chapter.index,
                chapter_title=chapter.title,
                paragraph_index=paragraph_index,
                mode=mode,
                audience=audience,
                lead_sister=council["lead"]["id"],
                support_sister=council["support"]["id"],
                verifier_sister=council["verifier"]["id"],
                backend_spec=backend_spec,
                key_themes=themes,
                favorite_quote=quote,
                reflection=reflection,
                next_question=next_q,
                spoken_via_lume=spoken_via_lume,
                voice_id=voice_id,
            )
            return entry

        out = {
            "book_id": int(book_meta.get("id") or 1),
            "title": title,
            "author": author,
            "chapter_index": chapter.index,
            "chapter_title": chapter.title,
            "mode": mode,
            "audience": audience,
            "council": {
                "lead": council["lead"]["id"],
                "support": council["support"]["id"],
                "verifier": council["verifier"]["id"],
            },
            "backend_spec": backend_spec,
            "key_themes": themes,
            "favorite_quote": quote,
            "reflection": reflection,
            "next_question": next_q,
            "constitutional": constitutional_metadata(),
        }
        out["receipt_sha384"] = canonical_sha384(out)
        return out

    def answer_passage_question(
        self,
        book_meta: Mapping[str, Any],
        chapter: GutenbergChapter,
        paragraph_index: int,
        question: str,
        *,
        audience: str = "You",
        offline_only: bool = False,
    ) -> dict[str, Any]:
        """Answer a listener's question grounded strictly in the active Gutenberg passage."""
        q = _clean_text(str(question or "").strip())
        title = _clean_text(str(book_meta.get("title") or "Book"))
        authors = list(book_meta.get("authors") or ["Unknown Author"])
        author = _clean_text(str(authors[0]))
        pidx = max(0, min(len(chapter.paragraphs) - 1, int(paragraph_index))) if chapter.paragraphs else 0
        lo = max(0, pidx - 1)
        hi = min(len(chapter.paragraphs), pidx + 3)
        window = "\n\n".join(chapter.paragraphs[lo:hi])[:2800]
        council = route_nine_sisters(f"{title} {q}")

        prompt = (
            f"Book: {title} by {author} ({chapter.title}, paragraph {pidx + 1})\n"
            f"Listener: {audience}\n"
            f"Current Passage:\n{window}\n\n"
            f"Listener Question: {q}\n\n"
            "Answer clearly in 2-4 spoken-friendly sentences grounded strictly in the passage above."
        )
        ans, backend_spec = self._query_zoe_backend(prompt, offline_only=offline_only, max_tokens=220)
        if not ans:
            # Grounded zero-cloud fallback: match keywords against chapter paragraphs
            q_terms = [t for t in re.findall(r"[a-z]{4,}", q.lower()) if t not in _STOPWORDS]
            best_para = chapter.paragraphs[pidx] if chapter.paragraphs else ""
            best_score = -1
            for p in chapter.paragraphs:
                sc = sum(1 for t in q_terms if t in p.lower())
                if sc > best_score:
                    best_score = sc
                    best_para = p
            themes = _extract_passage_themes(best_para, max_themes=3)
            theme_str = ", ".join(themes) if themes else "this passage"
            ans = (
                f"Looking directly at {chapter.title} of {title} (paragraph {pidx + 1}), "
                f"the text centers on {theme_str}. The closest line reads: '{best_para[:220]}'."
            )

        out: dict[str, Any] = {
            "ok": True,
            "book_id": int(book_meta.get("id") or 1),
            "title": title,
            "chapter_index": chapter.index,
            "chapter_title": chapter.title,
            "paragraph_index": pidx,
            "audience": _clean_text(audience),
            "question": q,
            "answer": _clean_text(ans),
            "backend_spec": backend_spec,
            "council": {
                "lead": council["lead"]["id"],
                "support": council["support"]["id"],
                "verifier": council["verifier"]["id"],
            },
            "constitutional": constitutional_metadata(),
        }
        out["receipt_sha384"] = canonical_sha384(out)
        return out


# ---------------------------------------------------------------------------
# Native Lume Narration & Zoe Autonomous Self-Reading Controller
# ---------------------------------------------------------------------------

class GutenbergNarrationController:
    """Thread-safe Lume narration & Zoe reading controller with O(1) barge-in preemption."""

    def __init__(
        self,
        *,
        store: GutenbergLibraryStore | None = None,
        journal: ZoeReadingJournal | None = None,
        companion: ZoeBookCompanion | None = None,
        lume_engine: LumeAccessibilityEngine | None = None,
        session: Any = None,
        on_state_change: Callable[[dict[str, Any]], None] | None = None,
        on_caption: Callable[[str], None] | None = None,
        on_journal_entry: Callable[[dict[str, Any]], None] | None = None,
    ) -> None:
        self.store = store or GutenbergLibraryStore()
        self.journal = journal or ZoeReadingJournal(self.store.root / "zoe_reading_journal.json")
        self.companion = companion or ZoeBookCompanion(journal=self.journal)
        self.lume = lume_engine if lume_engine is not None else LumeAccessibilityEngine(session=session)
        self._session = session
        self._on_state_change = on_state_change
        self._on_caption = on_caption
        self._on_journal_entry = on_journal_entry

        self._lock = threading.RLock()
        self._stop_event = threading.Event()
        self._pause_event = threading.Event()
        self._pause_event.set()
        self._worker: threading.Thread | None = None
        self._generation: int = 0

        self._state: str = "IDLE"  # IDLE | READING_TO_LISTENER | ZOE_SELF_READING | PAUSED | REFLECTING
        self._mode: str = "idle"
        self._audience: str = self.store.get_last_audience()
        self._book_id: int | None = None
        self._book_title: str = ""
        self._chapter_index: int = 0
        self._chapter_title: str = ""
        self._paragraph_index: int = 0
        self._paragraph_count: int = 0
        self._chapter_count: int = 0
        self._caption: str = ""
        self._last_error: str = ""
        self._paragraphs_narrated: int = 0

    def status_snapshot(self) -> dict[str, Any]:
        with self._lock:
            eff = self.lume.active_voice_settings()
            pct = 0.0
            if self._chapter_count > 0:
                ch_frac = self._paragraph_index / float(max(1, self._paragraph_count))
                pct = round(min(100.0, ((self._chapter_index + ch_frac) / float(self._chapter_count)) * 100.0), 1)
            return {
                "contract": GUTENBERG_CONTRACT,
                "state": self._state,
                "mode": self._mode,
                "audience": self._audience,
                "book_id": self._book_id,
                "book_title": self._book_title,
                "chapter_index": self._chapter_index,
                "chapter_title": self._chapter_title,
                "chapter_count": self._chapter_count,
                "paragraph_index": self._paragraph_index,
                "paragraph_count": self._paragraph_count,
                "percent": pct,
                "caption": self._caption,
                "paragraphs_narrated": self._paragraphs_narrated,
                "last_error": self._last_error,
                "lume_voice_id": eff.get("voice_id", DEFAULT_LUME_VOICE_ID),
                "lume_effect": eff.get("effect", "zoe_3d_master"),
                "lume_zoe_special": bool(eff.get("zoe_special_active", True)),
                "lume_rate_pct": int(eff.get("rate_pct", 0)),
                "constitutional": constitutional_metadata(),
            }

    def _emit_state(self) -> None:
        if self._on_state_change is not None:
            try:
                self._on_state_change(self.status_snapshot())
            except Exception:
                pass

    def _emit_caption(self, text: str) -> None:
        with self._lock:
            self._caption = _clean_text(text)
        if self._on_caption is not None:
            try:
                self._on_caption(self._caption)
            except Exception:
                pass

    def _emit_journal(self, entry: dict[str, Any]) -> None:
        if self._on_journal_entry is not None:
            try:
                self._on_journal_entry(entry)
            except Exception:
                pass

    def configure_lume_voice(
        self,
        *,
        use_zoe_special: bool | None = None,
        voice_id: str | None = None,
        effect: str | None = None,
        rate_pct: int | None = None,
    ) -> dict[str, Any]:
        """Configure Lume's native voice, FX, and prosody for Gutenberg narration."""
        updates: dict[str, Any] = {"enabled": True}
        if use_zoe_special is True:
            self.lume.activate_zoe_special(voice_id=voice_id, enable_lume=True)
            zs_upd: dict[str, Any] = {}
            if effect and effect in FX_KEY_TO_ID:
                zs_upd["effect"] = effect
            if rate_pct is not None:
                zs_upd["rate_pct"] = max(-40, min(40, int(rate_pct)))
            if zs_upd:
                self.lume.update_prefs({"zoe_special": zs_upd}, reason="gutenberg_lume_voice")
        else:
            if use_zoe_special is False:
                updates["use_zoe_special"] = False
            if voice_id:
                updates["voice_id"] = voice_id
            if effect and effect in FX_KEY_TO_ID:
                if self.lume.prefs.get("use_zoe_special") and use_zoe_special is None:
                    updates["zoe_special"] = {"effect": effect}
                else:
                    updates["effect"] = effect
            if rate_pct is not None:
                clamped = max(-40, min(40, int(rate_pct)))
                if self.lume.prefs.get("use_zoe_special") and use_zoe_special is None:
                    updates.setdefault("zoe_special", {})["rate_pct"] = clamped
                else:
                    updates["rate_pct"] = clamped
            self.lume.update_prefs(updates, reason="gutenberg_lume_voice")
        self._emit_state()
        return self.lume.active_voice_settings()

    def stop(self, *, reason: str = "user_stop") -> dict[str, Any]:
        """Instant O(1) stop of active narration or Zoe self-study loop + Lume barge-in."""
        with self._lock:
            self._generation += 1
            self._stop_event.set()
            self._pause_event.set()
            prev = self._state
            self._state = "IDLE"
            self._mode = "idle"
            worker = self._worker
        pre = self.lume.preempt(reason=f"gutenberg_{reason}", emit_live=True)
        if worker is not None and worker.is_alive() and worker is not threading.current_thread():
            worker.join(timeout=1.5)
        self._emit_caption("")
        self._emit_state()
        return {"ok": True, "stopped_from": prev, "lume_preempt": pre}

    def toggle_pause(self) -> str:
        """Pause or resume active Lume book narration cleanly."""
        with self._lock:
            if self._state in ("READING_TO_LISTENER", "ZOE_SELF_READING"):
                self._pause_event.clear()
                self._state = "PAUSED"
                try:
                    self.lume.toggle_pause()
                except Exception:
                    pass
                self._emit_state()
                return "PAUSED"
            if self._state == "PAUSED":
                self._state = "ZOE_SELF_READING" if self._mode.startswith("self") else "READING_TO_LISTENER"
                self._pause_event.set()
                try:
                    self.lume.toggle_pause()
                except Exception:
                    pass
                self._emit_state()
                return self._state
            return self._state

    def _speak_via_lume(
        self,
        text: str,
        *,
        source: str,
        voice_override: str | None = None,
        no_audio: bool = False,
    ) -> dict[str, Any]:
        # Strip Gutenberg _italic_ emphasis markers cleanly before neural TTS
        clean_spoken = re.sub(r"_([^_]+)_", r"\1", str(text or ""))
        return self.lume.speak(
            clean_spoken,
            source=source,
            voice_override=voice_override,
            verbosity_override="full",
            force=True,
            blocking=True,
            no_audio=no_audio,
        )

    def start_reading_to_listener(
        self,
        book_id: int | str,
        *,
        audience: str = "You",
        chapter_index: int | None = None,
        paragraph_index: int | None = None,
        voice_id: str | None = None,
        use_zoe_special: bool = True,
        effect: str | None = None,
        speak_intro: bool = True,
        zoe_chapter_commentary: bool = True,
        max_paragraphs: int = 0,
        allow_download: bool = False,
        offline_only: bool = False,
        blocking: bool = False,
        no_audio: bool = False,
    ) -> dict[str, Any]:
        """Have Zoe narrate a Project Gutenberg book aloud to any named listener using Lume."""
        self.stop(reason="restart_listener_read")
        loaded = self.store.load_book(book_id, allow_download=allow_download)
        meta = loaded["meta"]
        chapters: list[GutenbergChapter] = loaded["chapters"]
        bm = loaded["bookmark"]

        ch_idx = int(bm["chapter_index"]) if chapter_index is None else int(chapter_index)
        ch_idx = max(0, min(len(chapters) - 1, ch_idx))
        p_idx = int(bm["paragraph_index"]) if paragraph_index is None else int(paragraph_index)
        p_idx = max(0, min(max(0, len(chapters[ch_idx].paragraphs) - 1), p_idx))

        self.configure_lume_voice(
            use_zoe_special=use_zoe_special,
            voice_id=voice_id,
            effect=effect,
        )

        with self._lock:
            self._generation += 1
            my_gen = self._generation
            self._stop_event.clear()
            self._pause_event.set()
            self._state = "READING_TO_LISTENER"
            self._mode = "read_to_listener"
            self._audience = _clean_text(str(audience or "You")).strip() or "You"
            self._book_id = int(meta["id"])
            self._book_title = str(meta["title"])
            self._chapter_index = ch_idx
            self._chapter_title = chapters[ch_idx].title
            self._chapter_count = len(chapters)
            self._paragraph_index = p_idx
            self._paragraph_count = len(chapters[ch_idx].paragraphs)
            self._last_error = ""
            self._paragraphs_narrated = 0

        self._emit_state()
        emit_lume_live_event(
            "GUTENBERG_READ_START",
            {
                "book_id": int(meta["id"]),
                "title": str(meta["title"]),
                "audience": self._audience,
                "chapter_index": ch_idx,
                "paragraph_index": p_idx,
                "voice_id": self.lume.active_voice_settings().get("voice_id", ""),
                "message": f"Zoe started reading '{meta['title']}' aloud to {self._audience} via Lume.",
            },
            session=self._session,
            stream="blue",
        )

        summary_box: dict[str, Any] = {
            "ok": True,
            "mode": "read_to_listener",
            "book_id": int(meta["id"]),
            "title": str(meta["title"]),
            "audience": self._audience,
            "started_chapter": ch_idx,
            "started_paragraph": p_idx,
            "paragraphs_narrated": 0,
            "journal_entries": [],
            "constitutional": constitutional_metadata(),
        }

        def _cancelled() -> bool:
            return self._stop_event.is_set() or self._generation != my_gen

        def _run() -> None:
            narrated = 0
            try:
                cur_ch = ch_idx
                cur_p = p_idx
                if speak_intro and not _cancelled():
                    intro = self.companion.compose_listener_intro(
                        meta, chapters[cur_ch], audience=self._audience, self_mode=False
                    )
                    self._emit_caption(f"[Zoe -> {self._audience}] {intro}")
                    self._speak_via_lume(intro, source="gutenberg_zoe_intro", voice_override=voice_id, no_audio=no_audio)

                while cur_ch < len(chapters) and not _cancelled():
                    ch_obj = chapters[cur_ch]
                    with self._lock:
                        self._chapter_index = cur_ch
                        self._chapter_title = ch_obj.title
                        self._paragraph_count = len(ch_obj.paragraphs)
                    while cur_p < len(ch_obj.paragraphs) and not _cancelled():
                        while not self._pause_event.is_set() and not _cancelled():
                            self._pause_event.wait(timeout=0.05)
                        if _cancelled():
                            break
                        para = ch_obj.paragraphs[cur_p]
                        with self._lock:
                            self._paragraph_index = cur_p
                        pct = ((cur_ch + ((cur_p + 1) / float(max(1, len(ch_obj.paragraphs))))) / float(len(chapters))) * 100.0
                        self.store.save_bookmark(
                            int(meta["id"]),
                            chapter_index=cur_ch,
                            paragraph_index=cur_p,
                            percent=pct,
                            who="user",
                            audience=self._audience,
                        )
                        self._emit_caption(para)
                        self._emit_state()
                        self._speak_via_lume(
                            para,
                            source=f"gutenberg_book_{meta['id']}_ch{cur_ch}_p{cur_p}",
                            voice_override=voice_id,
                            no_audio=no_audio,
                        )
                        if _cancelled():
                            break
                        narrated += 1
                        with self._lock:
                            self._paragraphs_narrated = narrated
                        summary_box["paragraphs_narrated"] = narrated
                        cur_p += 1
                        if max_paragraphs > 0 and narrated >= max_paragraphs:
                            break
                    if _cancelled() or (max_paragraphs > 0 and narrated >= max_paragraphs):
                        break
                    # Chapter completed: optional Zoe companion note
                    if zoe_chapter_commentary and not _cancelled():
                        with self._lock:
                            self._state = "REFLECTING"
                        self._emit_state()
                        entry = self.companion.reflect_on_chapter(
                            meta,
                            ch_obj,
                            paragraph_index=max(0, len(ch_obj.paragraphs) - 1),
                            mode="read_to_listener",
                            audience=self._audience,
                            spoken_via_lume=True,
                            voice_id=str(self.lume.active_voice_settings().get("voice_id") or ""),
                            offline_only=offline_only,
                            record_to_journal=True,
                        )
                        summary_box["journal_entries"].append(entry["entry_id"])
                        self._emit_journal(entry)
                        note_spoken = f"End of {ch_obj.title}. {entry['reflection']}"
                        self._emit_caption(f"[Zoe Note] {note_spoken}")
                        self._speak_via_lume(note_spoken, source="gutenberg_zoe_note", voice_override=voice_id, no_audio=no_audio)
                        if not _cancelled():
                            with self._lock:
                                self._state = "READING_TO_LISTENER"
                    cur_ch += 1
                    cur_p = 0
            except Exception as exc:
                with self._lock:
                    self._last_error = str(exc)[:200]
                summary_box["ok"] = False
                summary_box["error"] = str(exc)[:200]
            finally:
                with self._lock:
                    if self._generation == my_gen:
                        self._state = "IDLE"
                        self._mode = "idle"
                self._emit_state()

        if blocking:
            _run()
            return summary_box
        t = threading.Thread(target=_run, name="gem-gutenberg-listener", daemon=True)
        with self._lock:
            self._worker = t
        t.start()
        return summary_box

    def start_zoe_self_reading(
        self,
        book_id: int | str | None = None,
        *,
        read_aloud: bool = False,
        max_chapters: int = 1,
        max_paragraphs_per_chapter: int = 4,
        chapter_index: int | None = None,
        mood: str = "",
        topic: str = "",
        voice_id: str | None = None,
        effect: str = "zoe_velvet",
        allow_download: bool = False,
        offline_only: bool = False,
        blocking: bool = False,
        no_audio: bool = False,
    ) -> dict[str, Any]:
        """Run Zoe's autonomous self-reading loop (quiet study OR aloud to herself via Lume)."""
        self.stop(reason="restart_zoe_self_read")
        choice_info: dict[str, Any] = {}
        if book_id is None:
            choice_info = self.companion.choose_book_for_self(self.store, mood=mood, topic=topic)
            resolved_bid = int(choice_info["book_id"])
        else:
            resolved_bid = _safe_book_id(book_id)

        loaded = self.store.load_book(resolved_bid, allow_download=allow_download)
        meta = loaded["meta"]
        chapters: list[GutenbergChapter] = loaded["chapters"]
        zbm = loaded["zoe_bookmark"]

        start_ch = int(zbm["chapter_index"]) if chapter_index is None else int(chapter_index)
        start_ch = max(0, min(len(chapters) - 1, start_ch))
        if read_aloud:
            self.configure_lume_voice(use_zoe_special=True, voice_id=voice_id, effect=effect)

        self_mode = "self_aloud" if read_aloud else "self_quiet"
        with self._lock:
            self._generation += 1
            my_gen = self._generation
            self._stop_event.clear()
            self._pause_event.set()
            self._state = "ZOE_SELF_READING"
            self._mode = self_mode
            self._audience = "Zoe (Self-Study)"
            self._book_id = int(meta["id"])
            self._book_title = str(meta["title"])
            self._chapter_index = start_ch
            self._chapter_title = chapters[start_ch].title
            self._chapter_count = len(chapters)
            self._paragraph_index = 0
            self._paragraph_count = len(chapters[start_ch].paragraphs)
            self._last_error = ""
            self._paragraphs_narrated = 0

        self._emit_state()
        result_box: dict[str, Any] = {
            "ok": True,
            "mode": self_mode,
            "book_id": int(meta["id"]),
            "title": str(meta["title"]),
            "selection_reason": str(choice_info.get("reason") or "Direct book selected for Zoe self-study."),
            "chapters_completed": 0,
            "journal_entries": [],
            "constitutional": constitutional_metadata(),
        }

        def _cancelled() -> bool:
            return self._stop_event.is_set() or self._generation != my_gen

        def _run() -> None:
            completed = 0
            try:
                end_ch = min(len(chapters), start_ch + max(1, int(max_chapters)))
                for cur_ch in range(start_ch, end_ch):
                    if _cancelled():
                        break
                    ch_obj = chapters[cur_ch]
                    with self._lock:
                        self._chapter_index = cur_ch
                        self._chapter_title = ch_obj.title
                        self._paragraph_count = len(ch_obj.paragraphs)
                        self._paragraph_index = 0
                    self._emit_state()

                    if read_aloud:
                        intro = self.companion.compose_listener_intro(meta, ch_obj, audience="Zoe (Self-Study)", self_mode=True)
                        self._emit_caption(f"[Zoe Self-Read] {intro}")
                        self._speak_via_lume(intro, source="gutenberg_zoe_self_intro", voice_override=voice_id, no_audio=no_audio)

                    p_limit = len(ch_obj.paragraphs)
                    if read_aloud and max_paragraphs_per_chapter > 0:
                        p_limit = min(p_limit, int(max_paragraphs_per_chapter))
                    for pidx in range(p_limit):
                        while not self._pause_event.is_set() and not _cancelled():
                            self._pause_event.wait(timeout=0.05)
                        if _cancelled():
                            break
                        para = ch_obj.paragraphs[pidx]
                        with self._lock:
                            self._paragraph_index = pidx
                        self._emit_caption(f"[Zoe Reading] {para}")
                        self._emit_state()
                        if read_aloud:
                            self._speak_via_lume(
                                para,
                                source=f"gutenberg_zoe_self_{meta['id']}_ch{cur_ch}_p{pidx}",
                                voice_override=voice_id,
                                no_audio=no_audio,
                            )
                            with self._lock:
                                self._paragraphs_narrated += 1

                    if _cancelled():
                        break
                    with self._lock:
                        self._state = "REFLECTING"
                    self._emit_state()

                    entry = self.companion.reflect_on_chapter(
                        meta,
                        ch_obj,
                        paragraph_index=max(0, p_limit - 1),
                        mode=self_mode,
                        audience="Zoe (Self-Study)",
                        spoken_via_lume=read_aloud,
                        voice_id=str(self.lume.active_voice_settings().get("voice_id") or "") if read_aloud else "",
                        offline_only=offline_only,
                        record_to_journal=True,
                    )
                    completed += 1
                    result_box["chapters_completed"] = completed
                    result_box["journal_entries"].append(entry)
                    self._emit_journal(entry)

                    next_ch = (cur_ch + 1) if (cur_ch + 1) < len(chapters) else 0
                    pct = ((cur_ch + 1) / float(len(chapters))) * 100.0
                    self.store.save_bookmark(
                        int(meta["id"]),
                        chapter_index=next_ch,
                        paragraph_index=0,
                        percent=pct,
                        who="zoe",
                        audience="Zoe (Self-Study)",
                    )
                    emit_lume_live_event(
                        "ZOE_SELF_READ_REFLECTION",
                        {
                            "book_id": int(meta["id"]),
                            "title": str(meta["title"]),
                            "chapter_index": cur_ch,
                            "chapter_title": ch_obj.title,
                            "mode": self_mode,
                            "entry_id": entry["entry_id"],
                            "entry_sha384": entry["entry_sha384"],
                            "lead_sister": entry["council"]["lead"],
                            "reflection_preview": entry["reflection"][:200],
                            "message": f"Zoe reflected on '{meta['title']}' ({ch_obj.title}) [{entry['entry_id']}].",
                        },
                        session=self._session,
                        stream="pink",
                    )
                    if read_aloud and not _cancelled():
                        spoken_ref = f"My note on {ch_obj.title}: {entry['reflection']} Next question: {entry['next_question']}"
                        self._emit_caption(f"[Zoe Reflection] {spoken_ref}")
                        self._speak_via_lume(spoken_ref, source="gutenberg_zoe_self_reflection", voice_override=voice_id, no_audio=no_audio)
                    if not _cancelled():
                        with self._lock:
                            self._state = "ZOE_SELF_READING"
            except Exception as exc:
                with self._lock:
                    self._last_error = str(exc)[:200]
                result_box["ok"] = False
                result_box["error"] = str(exc)[:200]
            finally:
                with self._lock:
                    if self._generation == my_gen:
                        self._state = "IDLE"
                        self._mode = "idle"
                self._emit_state()

        if blocking:
            _run()
            return result_box
        t = threading.Thread(target=_run, name="gem-gutenberg-zoe-self", daemon=True)
        with self._lock:
            self._worker = t
        t.start()
        return result_box

    def ask_zoe_about_passage(
        self,
        book_id: int | str,
        chapter_index: int,
        paragraph_index: int,
        question: str,
        *,
        audience: str = "You",
        speak_reply: bool = True,
        offline_only: bool = False,
        no_audio: bool = False,
    ) -> dict[str, Any]:
        """Barge-in safely, ask Zoe about the active passage, and optionally speak her answer via Lume."""
        was_active = self._state in ("READING_TO_LISTENER", "ZOE_SELF_READING")
        if was_active:
            self.stop(reason="ask_zoe_barge_in")
        loaded = self.store.load_book(book_id, allow_download=False)
        chapters: list[GutenbergChapter] = loaded["chapters"]
        cidx = max(0, min(len(chapters) - 1, int(chapter_index)))
        res = self.companion.answer_passage_question(
            loaded["meta"],
            chapters[cidx],
            paragraph_index,
            question,
            audience=audience,
            offline_only=offline_only,
        )
        if speak_reply and res.get("answer"):
            self._emit_caption(f"[Zoe -> {audience}] {res['answer']}")
            self._speak_via_lume(res["answer"], source="gutenberg_ask_zoe", no_audio=no_audio)
        emit_lume_live_event(
            "GUTENBERG_ASK_ZOE",
            {
                "book_id": int(loaded["meta"]["id"]),
                "title": str(loaded["meta"]["title"]),
                "chapter_index": cidx,
                "paragraph_index": int(paragraph_index),
                "audience": audience,
                "question": str(question)[:180],
                "answer_preview": str(res.get("answer") or "")[:200],
                "receipt_sha384": res.get("receipt_sha384", ""),
                "message": f"Zoe answered {audience} on '{loaded['meta']['title']}' ({chapters[cidx].title}).",
            },
            session=self._session,
            stream="pink",
        )
        return res


# ---------------------------------------------------------------------------
# Crisp Optical Icon Generator (PyCairo PNG + SVG for Desktop & GEM Canvas)
# ---------------------------------------------------------------------------

def render_gem_gutenberg_icon_png(size: int, dst: Path) -> Path:
    """Render the official GEM Gutenberg Library icon (Obsidian + Open Book + Lume Wave + Zoe Star)."""
    import cairo

    px = max(24, int(size))
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, px, px)
    cr = cairo.Context(surf)
    s = float(px)

    # Rounded obsidian-indigo card
    r = s * 0.22
    m = s * 0.06
    w = s - 2 * m
    cr.new_sub_path()
    cr.arc(m + w - r, m + r, r, -math.pi / 2, 0)
    cr.arc(m + w - r, m + w - r, r, 0, math.pi / 2)
    cr.arc(m + r, m + w - r, r, math.pi / 2, math.pi)
    cr.arc(m + r, m + r, r, math.pi, 1.5 * math.pi)
    cr.close_path()
    pat = cairo.LinearGradient(0, 0, s, s)
    pat.add_color_stop_rgb(0.0, 0.055, 0.070, 0.125)
    pat.add_color_stop_rgb(0.55, 0.075, 0.055, 0.115)
    pat.add_color_stop_rgb(1.0, 0.115, 0.045, 0.110)
    cr.set_source(pat)
    cr.fill_preserve()
    cr.set_line_width(max(1.2, s * 0.025))
    cr.set_source_rgba(0.925, 0.282, 0.600, 0.55)
    cr.stroke()

    # Open book pages (left blue-tinted ivory, right pink-tinted ivory)
    cx = s * 0.50
    by = s * 0.68
    ty = s * 0.36
    lw = s * 0.29

    # Left page
    cr.move_to(cx, by)
    cr.curve_to(cx - lw * 0.45, by - s * 0.04, cx - lw * 0.85, by - s * 0.03, cx - lw, by - s * 0.06)
    cr.line_to(cx - lw * 0.94, ty)
    cr.curve_to(cx - lw * 0.60, ty + s * 0.02, cx - lw * 0.28, ty + s * 0.04, cx, ty + s * 0.09)
    cr.close_path()
    cr.set_source_rgba(0.376, 0.647, 0.980, 0.24)
    cr.fill_preserve()
    cr.set_source_rgb(0.576, 0.773, 0.992)
    cr.set_line_width(max(1.4, s * 0.034))
    cr.stroke()

    # Right page
    cr.move_to(cx, by)
    cr.curve_to(cx + lw * 0.45, by - s * 0.04, cx + lw * 0.85, by - s * 0.03, cx + lw, by - s * 0.06)
    cr.line_to(cx + lw * 0.94, ty)
    cr.curve_to(cx + lw * 0.60, ty + s * 0.02, cx + lw * 0.28, ty + s * 0.04, cx, ty + s * 0.09)
    cr.close_path()
    cr.set_source_rgba(0.925, 0.282, 0.600, 0.24)
    cr.fill_preserve()
    cr.set_source_rgb(0.957, 0.447, 0.714)
    cr.set_line_width(max(1.4, s * 0.034))
    cr.stroke()

    # Center spine
    cr.set_source_rgb(0.96, 0.97, 1.0)
    cr.set_line_width(max(1.4, s * 0.032))
    cr.move_to(cx, ty + s * 0.09)
    cr.line_to(cx, by)
    cr.stroke()

    # Lume acoustic voice arcs rising from the open book
    for rad, alpha, col in (
        (s * 0.11, 0.95, (0.925, 0.282, 0.600)),
        (s * 0.18, 0.85, (0.376, 0.647, 0.980)),
        (s * 0.25, 0.68, (0.957, 0.447, 0.714)),
    ):
        cr.set_source_rgba(col[0], col[1], col[2], alpha)
        cr.set_line_width(max(1.2, s * 0.028))
        cr.arc(cx, ty + s * 0.05, rad, -math.pi * 0.76, -math.pi * 0.24)
        cr.stroke()

    # Zoe ruby prism star at apex
    cr.set_source_rgb(0.98, 0.45, 0.72)
    cr.arc(cx, s * 0.19, max(2.0, s * 0.044), 0, math.tau)
    cr.fill()

    dst.parent.mkdir(parents=True, exist_ok=True)
    surf.write_to_png(str(dst))
    return dst


def gutenberg_svg_icon_text() -> str:
    """Pure self-contained SVG icon for desktop hicolor scalable installation."""
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256">\n'
        '  <defs>\n'
        '    <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">\n'
        '      <stop offset="0%" stop-color="#0E1220"/>\n'
        '      <stop offset="55%" stop-color="#130E1D"/>\n'
        '      <stop offset="100%" stop-color="#1D0B1C"/>\n'
        '    </linearGradient>\n'
        '  </defs>\n'
        '  <rect x="16" y="16" width="224" height="224" rx="54" fill="url(#bg)" stroke="#EC4899" stroke-opacity="0.55" stroke-width="6"/>\n'
        '  <path d="M128 174 C96 164 68 166 54 158 L58 92 C82 96 106 102 128 115 Z" fill="#60A5FA" fill-opacity="0.24" stroke="#93C5FD" stroke-width="8" stroke-linejoin="round"/>\n'
        '  <path d="M128 174 C160 164 188 166 202 158 L198 92 C174 96 150 102 128 115 Z" fill="#EC4899" fill-opacity="0.24" stroke="#F472B6" stroke-width="8" stroke-linejoin="round"/>\n'
        '  <line x1="128" y1="115" x2="128" y2="174" stroke="#F8FAFC" stroke-width="8" stroke-linecap="round"/>\n'
        '  <path d="M104 82 A32 32 0 0 1 152 82" fill="none" stroke="#EC4899" stroke-width="7" stroke-linecap="round"/>\n'
        '  <path d="M90 66 A52 52 0 0 1 166 66" fill="none" stroke="#60A5FA" stroke-width="7" stroke-linecap="round"/>\n'
        '  <circle cx="128" cy="48" r="11" fill="#F472B6"/>\n'
        '</svg>\n'
    )


def gutenberg_library_status(library_dir: Path | str | None = None) -> dict[str, Any]:
    """Return a clean summary of local Gutenberg books, Zoe's queue, and journal integrity."""
    store = GutenbergLibraryStore(library_dir)
    journal = ZoeReadingJournal(store.root / "zoe_reading_journal.json")
    local = store.list_local_books()
    jsum = journal.summary()
    return {
        "contract": GUTENBERG_CONTRACT,
        "app_id": GUTENBERG_APP_ID,
        "library_dir": str(store.root),
        "curated_classics_count": len(CURATED_GUTENBERG_CLASSICS),
        "local_books_count": len(local),
        "zoe_queue": store.get_zoe_queue(),
        "last_audience": store.get_last_audience(),
        "journal": jsum,
        "constitutional": constitutional_metadata(),
    }
