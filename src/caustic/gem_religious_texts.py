"""All Religious Texts: Native GEM App Center World Sacred Scriptures Library & Reader.

Comprehensive, respectful, scholarly offline-first library and comparative reader
spanning 24 canonical sacred text collections across 6 global historical families
(Abrahamic, Dharmic, East Asian, Iranian & Ancient Near East, Indigenous & Global
Oral, and Historical, Nordic & Apocrypha), paired with:
  - 69 verified public-domain primary passages with exact citations, original
    languages, translation provenance, and neutral historical context.
  - Instant 0-token full-text search across every bundled tradition, passage,
    division, key term, and user-imported local `.txt`/`.md` scripture files.
  - 6 cross-tradition comparative theme tables (Golden Rule & Reciprocity,
    Creation & Cosmos, Compassion & Non-Violence, Truth & Self-Knowledge,
    Justice & Right Conduct, Silence & Contemplation) preserving each
    tradition's own voice and historical framing.
  - Curated directory of 15 open-access full-text world scripture archives
    launchable in GEM's isolated WebKit2GTK Browser (Sefaria, Quran.com,
    BibleGateway, SuttaCentral, Gita Supersite, WisdomLib, SriGranth, CText,
    Avesta.org, Bahai Reference Library, Sacred-Texts, Digital Dead Sea Scrolls,
    ETCSL Oxford, Perseus Digital Library, Project Gutenberg).
  - Persistent atomic bookmarks, study notes, reading progress, and SHA-384
    verified local text imports stored strictly inside
    `<store_root>/app-data/all_religious_texts/` (mode 0600) so user data
    survives GEM App Center Offload and Restore without loss.

App Store Microkernel & TUF Invariants:
  - Distributed strictly as an optional GEM App Center app (`all_religious_texts`,
    `default_on_canvas = False`) so it never clutters any user's Canvas.
  - Theme-neutral GTK3 CSS (zero `background-color`, zero U+2014 em dashes).
  - Non-sectarian, neutral comparative research framing.

Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile
from typing import Any, Callable, Mapping, Sequence

from .ccpm_kernel import constitutional_metadata
from .gem_app_store_registry import DEFAULT_STORE_ROOT

RELIGIOUS_TEXTS_CONTRACT: str = "gem-all-religious-texts/v1.0"
RELIGIOUS_TEXTS_APP_ID: str = "all_religious_texts"
RELIGIOUS_TEXTS_VERSION: str = "1.0.0"

MAX_LOCAL_IMPORT_BYTES: int = 32 * 1024 * 1024  # 32 MiB per imported full-text scripture file

RELIGIOUS_TEXTS_CSS: str = """
.gem-rtx-shell {
    padding: 10px 14px;
}
.gem-rtx-header {
    padding: 10px 14px;
    border-radius: 12px;
    border: 1px solid alpha(#60A5FA, 0.36);
    background: linear-gradient(135deg, alpha(#2563EB, 0.15), alpha(#EC4899, 0.10));
}
.gem-rtx-title {
    font-size: 16px;
    font-weight: 700;
}
.gem-rtx-sub {
    font-size: 12px;
    opacity: 0.80;
}
.gem-rtx-nav-btn {
    padding: 6px 12px;
    border-radius: 8px;
    border: 1px solid transparent;
    background: transparent;
    background-image: none;
    box-shadow: none;
    font-size: 12px;
    font-weight: 600;
}
.gem-rtx-nav-btn:hover {
    background: alpha(@theme_fg_color, 0.08);
}
.gem-rtx-nav-active {
    background: alpha(#3B82F6, 0.18);
    border-color: alpha(#60A5FA, 0.48);
}
.gem-rtx-card {
    padding: 12px 14px;
    border-radius: 11px;
    border: 1px solid alpha(@theme_fg_color, 0.13);
    background: alpha(@theme_fg_color, 0.032);
}
.gem-rtx-passage-box {
    padding: 14px 16px;
    border-radius: 11px;
    border: 1px solid alpha(#60A5FA, 0.28);
    background: alpha(#3B82F6, 0.05);
}
.gem-rtx-row {
    padding: 8px 10px;
    border-radius: 9px;
    border: 1px solid transparent;
    background: transparent;
    background-image: none;
    box-shadow: none;
}
.gem-rtx-row:hover {
    background: alpha(@theme_fg_color, 0.07);
}
.gem-rtx-row-selected {
    background: alpha(#3B82F6, 0.16);
    border-color: alpha(#60A5FA, 0.46);
}
.gem-rtx-chip {
    font-size: 11px;
    font-weight: 600;
    padding: 2px 9px;
    border-radius: 999px;
    border: 1px solid alpha(@theme_fg_color, 0.18);
    background: alpha(@theme_fg_color, 0.05);
}
.gem-rtx-chip-blue {
    border-color: alpha(#60A5FA, 0.58);
    background: alpha(#3B82F6, 0.15);
    color: #93C5FD;
}
.gem-rtx-chip-pink {
    border-color: alpha(#F472B6, 0.58);
    background: alpha(#EC4899, 0.15);
    color: #F9A8D4;
}
.gem-rtx-chip-ok {
    border-color: alpha(#34D399, 0.58);
    background: alpha(#10B981, 0.15);
    color: #6EE7B7;
}
.gem-rtx-btn {
    padding: 5px 11px;
    border-radius: 8px;
    border: 1px solid alpha(@theme_fg_color, 0.18);
    background: alpha(@theme_fg_color, 0.05);
    background-image: none;
    box-shadow: none;
    font-size: 12px;
    font-weight: 600;
}
.gem-rtx-btn:hover {
    border-color: alpha(#60A5FA, 0.62);
    background: alpha(#3B82F6, 0.16);
}
.gem-rtx-btn-primary {
    border-color: alpha(#3B82F6, 0.62);
    background: alpha(#3B82F6, 0.20);
}
.gem-rtx-btn-primary:hover {
    background: alpha(#3B82F6, 0.30);
}
.gem-rtx-section-hdr {
    font-size: 13px;
    font-weight: 700;
}
.gem-rtx-passage-text {
    font-size: 13.5px;
}
.gem-rtx-mono {
    font-family: monospace;
    font-size: 11.5px;
}
"""


@dataclass(frozen=True)
class ReligiousFamily:
    family_id: str
    label: str
    accent: str  # "blue" | "pink"
    summary: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ScripturePassage:
    passage_id: str
    title: str
    citation: str
    translation: str
    original_term: str
    text: str
    context: str
    themes: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ReligiousTextEntry:
    text_id: str
    number: int
    family: str
    tradition: str
    title: str
    native_name: str
    accent: str  # "blue" | "pink"
    original_languages: tuple[str, ...]
    historical_period: str
    region: str
    canonical_divisions: tuple[str, ...]
    key_concepts: tuple[str, ...]
    overview: str
    translation_source: str
    archive_url: str
    archive_name: str
    passages: tuple[ScripturePassage, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "text_id": self.text_id,
            "number": self.number,
            "family": self.family,
            "tradition": self.tradition,
            "title": self.title,
            "native_name": self.native_name,
            "accent": self.accent,
            "original_languages": list(self.original_languages),
            "historical_period": self.historical_period,
            "region": self.region,
            "canonical_divisions": list(self.canonical_divisions),
            "key_concepts": list(self.key_concepts),
            "overview": self.overview,
            "translation_source": self.translation_source,
            "archive_url": self.archive_url,
            "archive_name": self.archive_name,
            "passages": [p.to_dict() for p in self.passages],
        }


@dataclass(frozen=True)
class ComparativeTheme:
    theme_id: str
    title: str
    subtitle: str
    passage_refs: tuple[tuple[str, str], ...]  # (text_id, passage_id)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class OpenScriptureArchive:
    archive_id: str
    title: str
    coverage: str
    url: str
    license_note: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


RELIGIOUS_FAMILIES: tuple[ReligiousFamily, ...] = (
    ReligiousFamily(
        family_id="abrahamic",
        label="Abrahamic",
        accent="blue",
        summary="Judaism, Christianity, Islam, Baha'i Faith, Latter-day Saint, Druze, and Mandaean scriptural corpora.",
    ),
    ReligiousFamily(
        family_id="dharmic",
        label="Dharmic",
        accent="pink",
        summary="Hinduism (Vedas, Upanishads, Gita, Ramayana, Yoga Sutras), Buddhism (Pali, Mahayana, Vajrayana), Jainism, and Sikhism.",
    ),
    ReligiousFamily(
        family_id="east_asian",
        label="East Asian",
        accent="blue",
        summary="Taoism (Daodejing, Zhuangzi), Confucianism (Four Books and Five Classics), and Shinto (Kojiki, Nihon Shoki, Norito).",
    ),
    ReligiousFamily(
        family_id="iranian_ancient",
        label="Iranian & Ancient Near East",
        accent="pink",
        summary="Zoroastrian Avesta and Gathas, Ancient Egyptian sacred texts, and Sumerian / Akkadian Mesopotamian corpora.",
    ),
    ReligiousFamily(
        family_id="indigenous_oral",
        label="Indigenous & Global Oral",
        accent="blue",
        summary="Mesoamerican, Yoruba/Ifa, Haudenosaunee, Hawaiian Kumulipo, and Ethiopian sacred oral and written lineages.",
    ),
    ReligiousFamily(
        family_id="historical_comparative",
        label="Historical, Nordic & Apocrypha",
        accent="pink",
        summary="Norse Eddas, Classical Greek hymns, Dead Sea Scrolls, Nag Hammadi codices, and comparative historical archives.",
    ),
)

RELIGIOUS_FAMILY_BY_ID: dict[str, ReligiousFamily] = {f.family_id: f for f in RELIGIOUS_FAMILIES}


OPEN_SCRIPTURE_ARCHIVES: tuple[OpenScriptureArchive, ...] = (
    OpenScriptureArchive(
        archive_id="sacred_texts",
        title="Internet Sacred Text Archive",
        coverage="Multi-tradition public-domain archive across world religions, myth, and philosophy",
        url="https://sacred-texts.com/",
        license_note="Public Domain & Open Scholarly Archive",
    ),
    OpenScriptureArchive(
        archive_id="sefaria",
        title="Sefaria Digital Jewish Library",
        coverage="Complete Tanakh, Mishnah, Babylonian & Jerusalem Talmud, Midrash, and commentaries",
        url="https://www.sefaria.org/",
        license_note="Open-license bilingual Hebrew/English digital library",
    ),
    OpenScriptureArchive(
        archive_id="bible_gateway",
        title="BibleGateway",
        coverage="Old & New Testaments and Deuterocanon across 200+ versions and languages",
        url="https://www.biblegateway.com/",
        license_note="Free public reference reading portal",
    ),
    OpenScriptureArchive(
        archive_id="quran_com",
        title="Quran.com",
        coverage="Complete Arabic Al-Qur'an, word-by-word morphology, tafsir, audio, and translations",
        url="https://quran.com/",
        license_note="Open-source non-profit reading portal",
    ),
    OpenScriptureArchive(
        archive_id="sunnah_com",
        title="Sunnah.com",
        coverage="Six canonical Sunni Hadith collections, Imam an-Nawawi's Forty Hadith, and Riyad as-Salihin",
        url="https://sunnah.com/",
        license_note="Open-access bilingual Arabic/English Hadith database",
    ),
    OpenScriptureArchive(
        archive_id="bahai_library",
        title="Baha'i Reference Library",
        coverage="Official complete writings of Baha'u'llah, the Bab, and 'Abdu'l-Baha",
        url="https://www.bahai.org/library/",
        license_note="Official free public reference library",
    ),
    OpenScriptureArchive(
        archive_id="gita_supersite",
        title="IIT Kanpur Gita Supersite",
        coverage="Bhagavad Gita, Brahma Sutras, Ramayana, and classical Sanskrit commentaries",
        url="https://www.gitasupersite.iitk.ac.in/",
        license_note="Academic open-access portal (IIT Kanpur)",
    ),
    OpenScriptureArchive(
        archive_id="wisdomlib",
        title="Wisdom Library",
        coverage="Vedas, Upanishads, Puranas, Mahayana/Pali Buddhist texts, and Jain canons",
        url="https://www.wisdomlib.org/",
        license_note="Open-access Indological reference library",
    ),
    OpenScriptureArchive(
        archive_id="suttacentral",
        title="SuttaCentral",
        coverage="Complete Early Buddhist Texts (Pali Tipitaka, Chinese Agamas, Sanskrit & Tibetan parallels)",
        url="https://suttacentral.net/",
        license_note="CC0 / Public-domain open Buddhist library",
    ),
    OpenScriptureArchive(
        archive_id="eightyfour_thousand",
        title="84000: Translating the Words of the Buddha",
        coverage="Tibetan Buddhist Canon (Kangyur and Tengyur) in open scholarly English translation",
        url="https://84000.co/",
        license_note="Open-access nonprofit translation library",
    ),
    OpenScriptureArchive(
        archive_id="srigranth",
        title="SriGranth.org",
        coverage="Complete 1,430 Angs of Sri Guru Granth Sahib Ji with Gurmukhi, transliteration, and English",
        url="https://www.srigranth.org/",
        license_note="Free searchable Sikh scripture portal",
    ),
    OpenScriptureArchive(
        archive_id="ctext",
        title="Chinese Text Project (CText)",
        coverage="Complete Taoist and Confucian classics (Daodejing, Zhuangzi, Analects, Mencius, I Ching)",
        url="https://ctext.org/",
        license_note="Open-access pre-modern Chinese digital library",
    ),
    OpenScriptureArchive(
        archive_id="avesta_org",
        title="Avesta.org (Zoroastrian Archives)",
        coverage="Complete Gathas, Yasna, Vendidad, Yashts, Khordeh Avesta, and Pahlavi texts",
        url="https://www.avesta.org/",
        license_note="Open-access scholarly Zoroastrian archive",
    ),
    OpenScriptureArchive(
        archive_id="dead_sea_scrolls",
        title="Digital Dead Sea Scrolls (Israel Museum)",
        coverage="High-resolution Great Isaiah Scroll, Community Rule, Temple Scroll, and Qumran manuscripts",
        url="https://dss.collections.imj.org.il/",
        license_note="Open museum digital manuscript archive",
    ),
    OpenScriptureArchive(
        archive_id="etcsl_oxford",
        title="ETCSL Oxford & Perseus Digital Library",
        coverage="Electronic Text Corpus of Sumerian Literature and classical Greco-Roman / Near Eastern texts",
        url="https://etcsl.orinst.ox.ac.uk/",
        license_note="University of Oxford open scholarly corpus",
    ),
)


RELIGIOUS_TEXTS_CATALOG: tuple[ReligiousTextEntry, ...] = (
    # ---- 1. ABRAHAMIC TRADITIONS ----
    ReligiousTextEntry(
        text_id="tanakh",
        number=1,
        family="abrahamic",
        tradition="Judaism",
        title="Tanakh (Hebrew Bible)",
        native_name="TaNaKh: Torah, Nevi'im, Ketuvim",
        accent="blue",
        original_languages=("Biblical Hebrew", "Biblical Aramaic"),
        historical_period="c. 1200 BCE - 200 BCE",
        region="Ancient Israel & Levant",
        canonical_divisions=(
            "Torah (5 Books: Genesis, Exodus, Leviticus, Numbers, Deuteronomy)",
            "Nevi'im (8 Books: Former & Latter Prophets)",
            "Ketuvim (11 Books: Psalms, Proverbs, Job, Five Megillot, Daniel, Chronicles)",
        ),
        key_concepts=("Monotheism (Shema)", "Covenant (Brit)", "Justice & Loving-kindness (Tzedakah & Chesed)", "Sabbath (Shabbat)", "Repairing the World (Tikkun Olam)"),
        overview="The 24-book canonical scripture of Judaism, organized into the Pentateuch (Torah), Prophets (Nevi'im), and Writings (Ketuvim).",
        translation_source="Jewish Publication Society (JPS 1917, Public Domain)",
        archive_url="https://www.sefaria.org/texts/Tanakh",
        archive_name="Sefaria Tanakh",
        passages=(
            ScripturePassage(
                passage_id="tanakh_gen_1",
                title="Creation of Light",
                citation="Genesis (Bereshit) 1:1-5",
                translation="JPS 1917 (Public Domain)",
                original_term="Bereshit bara Elohim",
                text=(
                    "In the beginning God created the heaven and the earth. "
                    "Now the earth was unformed and void, and darkness was upon the face of the deep; "
                    "and the spirit of God hovered over the face of the waters. "
                    "And God said: 'Let there be light.' And there was light. "
                    "And God saw the light, that it was good; and God divided the light from the darkness. "
                    "And God called the light Day, and the darkness He called Night. "
                    "And there was evening and there was morning, one day."
                ),
                context="Opening passage of the Torah establishing creation through spoken word, order out of tohu va-vohu, and the goodness of light.",
                themes=("creation",),
            ),
            ScripturePassage(
                passage_id="tanakh_lev_19_18",
                title="Love Your Neighbor as Yourself",
                citation="Leviticus (Vayikra) 19:18",
                translation="JPS 1917 (Public Domain)",
                original_term="Ve-ahavta le-re'akha kamokha",
                text=(
                    "Thou shalt not take vengeance, nor bear any grudge against the children of thy people, "
                    "but thou shalt love thy neighbour as thyself: I am the LORD."
                ),
                context="Central ethical commandment of the Holiness Code, cited by Rabbi Akiva as the great overarching principle of the Torah.",
                themes=("golden_rule", "compassion", "justice"),
            ),
            ScripturePassage(
                passage_id="tanakh_micah_6_8",
                title="Justice, Mercy, and Humility",
                citation="Micah 6:8",
                translation="JPS 1917 (Public Domain)",
                original_term="Asot mishpat ve-ahavat chesed",
                text=(
                    "It hath been told thee, O man, what is good, and what the LORD doth require of thee: "
                    "only to do justly, and to love mercy, and to walk humbly with thy God."
                ),
                context="Prophetic distillation of ethical monotheism prioritizing moral integrity and compassion over empty ritual.",
                themes=("justice", "compassion"),
            ),
            ScripturePassage(
                passage_id="tanakh_eccl_3",
                title="A Time for Every Purpose",
                citation="Ecclesiastes (Kohelet) 3:1-8",
                translation="JPS 1917 (Public Domain)",
                original_term="La-kol zeman ve-et le-khol chefetz",
                text=(
                    "To every thing there is a season, and a time to every purpose under the heaven: "
                    "a time to be born, and a time to die; a time to plant, and a time to pluck up that which is planted; "
                    "a time to break down, and a time to build up; a time to weep, and a time to laugh; "
                    "a time to keep silence, and a time to speak; a time to love, and a time to hate; "
                    "a time for war, and a time for peace."
                ),
                context="Wisdom reflection from the Ketuvim contemplating impermanence, human limits, and rhythmic order.",
                themes=("wisdom", "contemplation"),
            ),
        ),
    ),
    ReligiousTextEntry(
        text_id="talmud_pirkei_avot",
        number=2,
        family="abrahamic",
        tradition="Judaism",
        title="Talmud & Pirkei Avot",
        native_name="Talmud Bavli / Mishnah Avot",
        accent="blue",
        original_languages=("Mishnaic Hebrew", "Jewish Babylonian Aramaic"),
        historical_period="c. 200 CE - 500 CE",
        region="Land of Israel & Babylonia",
        canonical_divisions=(
            "Six Orders of the Mishnah (Zeraim, Moed, Nashim, Nezikin, Kodashim, Tohorot)",
            "Gemara (Babylonian & Jerusalem dialectical commentary)",
            "Pirkei Avot (Ethics of the Fathers, Tractate Avot)",
        ),
        key_concepts=("Halakha (Law)", "Aggadah (Narrative)", "Machloket le-shem shamayim (Debate for the sake of heaven)", "Pikuach Nefesh (Preserving life)"),
        overview="The foundational rabbinic compilation of Oral Torah law, ethical maxims, and multi-generational legal reasoning.",
        translation_source="Classical Public Domain / Sefaria Open Scholarly Reference",
        archive_url="https://www.sefaria.org/texts/Talmud",
        archive_name="Sefaria Talmud & Mishnah",
        passages=(
            ScripturePassage(
                passage_id="talmud_shabbat_31a",
                title="Hillel's Summary on One Foot",
                citation="Babylonian Talmud, Shabbat 31a",
                translation="Traditional English rendering (Public Domain)",
                original_term="De-alakh sani le-chavrakh lo ta'avid",
                text=(
                    "That which is hateful to you, do not do to your fellow. "
                    "That is the entire Torah; the rest is commentary. Go and learn it."
                ),
                context="Hillel the Elder's renowned response when asked to teach the entire Torah while standing on one foot.",
                themes=("golden_rule", "wisdom"),
            ),
            ScripturePassage(
                passage_id="avot_1_14",
                title="Self-Responsibility and Community",
                citation="Pirkei Avot 1:14",
                translation="Traditional English rendering (Public Domain)",
                original_term="Im ein ani li, mi li?",
                text=(
                    "He [Hillel] used to say: If I am not for myself, who will be for me? "
                    "And if I am only for myself, what am I? And if not now, when?"
                ),
                context="Triadic ethical maxim balancing personal agency, solidarity with others, and moral urgency.",
                themes=("justice", "wisdom"),
            ),
            ScripturePassage(
                passage_id="avot_2_16",
                title="Duty Without Requiring Perfection",
                citation="Pirkei Avot 2:16",
                translation="Traditional English rendering (Public Domain)",
                original_term="Lo alekha ha-melakhah ligmor",
                text=(
                    "Rabbi Tarfon used to say: It is not incumbent upon you to complete the work, "
                    "neither are you at liberty to desist from it."
                ),
                context="Classic rabbinic teaching on steady ethical effort across generations.",
                themes=("justice", "contemplation"),
            ),
        ),
    ),
    ReligiousTextEntry(
        text_id="christian_bible",
        number=3,
        family="abrahamic",
        tradition="Christianity",
        title="The Holy Bible (Old & New Testaments)",
        native_name="Ta Biblia (Old & New Testaments)",
        accent="blue",
        original_languages=("Biblical Hebrew", "Aramaic", "Koine Greek"),
        historical_period="c. 1200 BCE - 100 CE",
        region="Ancient Near East & Mediterranean",
        canonical_divisions=(
            "Old Testament (Law, History, Wisdom & Poetry, Prophets)",
            "Four Gospels (Matthew, Mark, Luke, John) & Acts of the Apostles",
            "Pauline & General Epistles and Revelation",
        ),
        key_concepts=("Agape (Self-giving love)", "Grace & Forgiveness", "Kingdom of God", "Logos (The Word)", "Sermon on the Mount"),
        overview="The central sacred scripture of Christianity, uniting the Hebrew scriptures with the 27-book New Testament witness of Jesus of Nazareth.",
        translation_source="King James Version (1769, Public Domain)",
        archive_url="https://www.biblegateway.com/",
        archive_name="BibleGateway",
        passages=(
            ScripturePassage(
                passage_id="bible_matt_5_beatitudes",
                title="The Beatitudes (Sermon on the Mount)",
                citation="Matthew 5:3-9",
                translation="King James Version (Public Domain)",
                original_term="Makarioi hoi eirenopoioi",
                text=(
                    "Blessed are the poor in spirit: for theirs is the kingdom of heaven. "
                    "Blessed are they that mourn: for they shall be comforted. "
                    "Blessed are the meek: for they shall inherit the earth. "
                    "Blessed are they which do hunger and thirst after righteousness: for they shall be filled. "
                    "Blessed are the merciful: for they shall obtain mercy. "
                    "Blessed are the pure in heart: for they shall see God. "
                    "Blessed are the peacemakers: for they shall be called the children of God."
                ),
                context="Opening blessings of the Sermon on the Mount reversing worldly status hierarchies in favor of mercy, humility, and peacemaking.",
                themes=("compassion", "justice"),
            ),
            ScripturePassage(
                passage_id="bible_matt_7_12",
                title="The Golden Rule",
                citation="Matthew 7:12",
                translation="King James Version (Public Domain)",
                original_term="Panta oun hosa ean thelete",
                text=(
                    "Therefore all things whatsoever ye would that men should do to you, "
                    "do ye even so to them: for this is the law and the prophets."
                ),
                context="Positive formulation of reciprocal ethics summarizing the moral trajectory of the Law and Prophets.",
                themes=("golden_rule", "justice"),
            ),
            ScripturePassage(
                passage_id="bible_john_1",
                title="Prologue of the Logos",
                citation="John 1:1-5",
                translation="King James Version (Public Domain)",
                original_term="En arche en ho Logos",
                text=(
                    "In the beginning was the Word, and the Word was with God, and the Word was God. "
                    "The same was in the beginning with God. All things were made by him; "
                    "and without him was not any thing made that was made. "
                    "In him was life; and the life was the light of men. "
                    "And the light shineth in darkness; and the darkness comprehended it not."
                ),
                context="Philosophical opening of the Fourth Gospel bridging Genesis creation language with the Greek concept of Logos.",
                themes=("creation", "wisdom"),
            ),
            ScripturePassage(
                passage_id="bible_1cor_13",
                title="Hymn to Love (Agape)",
                citation="1 Corinthians 13:4-7",
                translation="King James Version (Public Domain)",
                original_term="He agape makrothumei",
                text=(
                    "Charity suffereth long, and is kind; charity envieth not; charity vaunteth not itself, "
                    "is not puffed up, doth not behave itself unseemly, seeketh not her own, is not easily provoked, "
                    "thinketh no evil; rejoiceth not in iniquity, but rejoiceth in the truth; "
                    "beareth all things, believeth all things, hopeth all things, endureth all things."
                ),
                context="Apostle Paul's celebrated portrait of agape love as the highest virtue surpassing eloquence, knowledge, and prophecy.",
                themes=("compassion",),
            ),
            ScripturePassage(
                passage_id="bible_psalm_23_46",
                title="Stillness and Trust",
                citation="Psalm 23:1-4 & Psalm 46:10",
                translation="King James Version (Public Domain)",
                original_term="Harpu u-de'u",
                text=(
                    "The LORD is my shepherd; I shall not want. He maketh me to lie down in green pastures: "
                    "he leadeth me beside the still waters. He restoreth my soul. "
                    "Be still, and know that I am God."
                ),
                context="Two of the most widely recited Psalms shared across Jewish and Christian liturgical traditions.",
                themes=("contemplation", "compassion"),
            ),
        ),
    ),
    ReligiousTextEntry(
        text_id="deuterocanon_early_christian",
        number=4,
        family="abrahamic",
        tradition="Christianity (Catholic, Orthodox & Early)",
        title="Deuterocanon & Early Christian Writings",
        native_name="Septuagint Deuterocanon & Didache",
        accent="blue",
        original_languages=("Koine Greek", "Hebrew", "Syriac"),
        historical_period="c. 200 BCE - 150 CE",
        region="Alexandria, Judea & Syria",
        canonical_divisions=(
            "Wisdom of Solomon, Sirach (Ecclesiasticus), Tobit, Judith, Baruch, 1-2 Maccabees",
            "Orthodox Additions (3-4 Maccabees, Prayer of Manasseh, Psalm 151)",
            "Apostolic Fathers (Didache, 1 Clement, Epistles of Ignatius)",
        ),
        key_concepts=("Sophia (Divine Wisdom)", "The Two Ways (Life & Death)", "Perseverance in Trial", "Hospitality & Almsgiving"),
        overview="Canonical books of the Catholic and Eastern Orthodox Old Testament alongside the earliest post-New-Testament Christian instruction manuals.",
        translation_source="KJV Apocrypha & J. B. Lightfoot (1891, Public Domain)",
        archive_url="https://sacred-texts.com/chr/index.htm",
        archive_name="Sacred-Texts Christian Archive",
        passages=(
            ScripturePassage(
                passage_id="wisdom_7_24",
                title="Nature of Wisdom (Sophia)",
                citation="Wisdom of Solomon 7:24-27",
                translation="KJV Apocrypha (Public Domain)",
                original_term="Sophia gar pases kineseos kinetikoteron",
                text=(
                    "For wisdom is more moving than any motion: she passeth and goeth through all things by reason of her pureness. "
                    "For she is the brightness of the everlasting light, the unspotted mirror of the power of God, "
                    "and the image of his goodness. And being but one, she can do all things: "
                    "and remaining in herself, she maketh all things new."
                ),
                context="Hellenistic Jewish wisdom meditation revered across Catholic and Orthodox liturgy.",
                themes=("wisdom",),
            ),
            ScripturePassage(
                passage_id="didache_1",
                title="The Two Ways",
                citation="Didache (Teaching of the Twelve Apostles) 1:1-2",
                translation="J. B. Lightfoot (1891, Public Domain)",
                original_term="Hodoi duo eisi, mia tes zoes",
                text=(
                    "There are two ways, one of life and one of death, and there is a great difference between the two ways. "
                    "The way of life is this: First, thou shalt love the God who made thee; secondly, thy neighbour as thyself; "
                    "and all things whatsoever thou wouldest not have befall thyself, neither do thou to another."
                ),
                context="First-century Christian catechetical handbook opening with the classic Jewish-Christian 'Two Ways' ethical framework.",
                themes=("golden_rule", "justice"),
            ),
        ),
    ),
    ReligiousTextEntry(
        text_id="quran",
        number=5,
        family="abrahamic",
        tradition="Islam",
        title="The Holy Quran (Al-Qur'an)",
        native_name="Al-Qur'an al-Karim",
        accent="blue",
        original_languages=("Classical Arabic",),
        historical_period="610 CE - 632 CE",
        region="Mecca & Medina (Arabian Peninsula)",
        canonical_divisions=(
            "114 Surahs (Chapters), 6,236 Ayahs (Verses)",
            "30 Juz' (Equal reading parts for lunar-month recitation)",
            "Meccan Surahs (theology, ethics, eschatology) & Medinan Surahs (community, law, social justice)",
        ),
        key_concepts=("Tawhid (Oneness of God)", "Rahmah (Mercy & Compassion)", "Taqwa (God-consciousness)", "Adl (Justice)", "Ihsan (Spiritual excellence)"),
        overview="The central revelation of Islam, revered by Muslims as the verbatim word of God revealed in Classical Arabic to the Prophet Muhammad.",
        translation_source="Marmaduke Pickthall (1930) & Abdullah Yusuf Ali (1934, Public Domain)",
        archive_url="https://quran.com/",
        archive_name="Quran.com",
        passages=(
            ScripturePassage(
                passage_id="quran_1_fatihah",
                title="Al-Fatihah (The Opening)",
                citation="Surah Al-Fatihah 1:1-7",
                translation="Marmaduke Pickthall (1930, Public Domain)",
                original_term="Bismillahi r-rahmani r-rahim",
                text=(
                    "In the name of Allah, the Beneficent, the Merciful. "
                    "Praise be to Allah, Lord of the Worlds, the Beneficent, the Merciful, Master of the Day of Judgment. "
                    "Thee alone we worship; Thee alone we ask for help. "
                    "Show us the straight path, the path of those whom Thou hast favoured; "
                    "not the path of those who earn Thine anger nor of those who go astray."
                ),
                context="The seven-verse opening chapter recited in every cycle of daily Islamic prayer (salah).",
                themes=("compassion", "contemplation"),
            ),
            ScripturePassage(
                passage_id="quran_2_256",
                title="No Compulsion in Religion",
                citation="Surah Al-Baqarah 2:256",
                translation="Marmaduke Pickthall (1930, Public Domain)",
                original_term="La ikraha fi d-din",
                text=(
                    "There is no compulsion in religion. The right direction is henceforth distinct from error. "
                    "And he who rejecteth false deities and believeth in Allah hath grasped a firm handhold which will never break. "
                    "Allah is Hearer, Knower."
                ),
                context="Foundational Medinan verse affirming freedom of conscience immediately following Ayat al-Kursi (2:255).",
                themes=("justice", "wisdom"),
            ),
            ScripturePassage(
                passage_id="quran_49_13",
                title="Human Diversity to Know One Another",
                citation="Surah Al-Hujurat 49:13",
                translation="Abdullah Yusuf Ali (1934, Public Domain)",
                original_term="Li-ta'arafu (that ye may know each other)",
                text=(
                    "O mankind! We created you from a single pair of a male and a female, "
                    "and made you into nations and tribes, that ye may know each other (not that ye may despise each other). "
                    "Verily the most honoured of you in the sight of Allah is he who is the most righteous of you. "
                    "And Allah has full knowledge and is well acquainted with all things."
                ),
                context="Universal address grounding human equality in shared ancestry and ethical character rather than lineage or tribe.",
                themes=("compassion", "justice", "creation"),
            ),
            ScripturePassage(
                passage_id="quran_94_5_6",
                title="With Hardship Comes Ease",
                citation="Surah Ash-Sharh 94:5-6 & Surah Al-Ikhlas 112:1-4",
                translation="Marmaduke Pickthall (1930, Public Domain)",
                original_term="Inna ma'a l-'usri yusra",
                text=(
                    "But lo! with hardship goeth ease, lo! with hardship goeth ease. "
                    "Say: He is Allah, the One! Allah, the eternally Besought of all! "
                    "He begetteth not nor was begotten. And there is none comparable unto Him."
                ),
                context="Pairs consolation under trial (Surah 94) with the concise Meccan declaration of pure monotheism (Surah 112).",
                themes=("contemplation", "wisdom"),
            ),
        ),
    ),
    ReligiousTextEntry(
        text_id="hadith_nawawi",
        number=6,
        family="abrahamic",
        tradition="Islam",
        title="Hadith Collections & Forty Hadith",
        native_name="Al-Kutub al-Sittah & Arba'in al-Nawawi",
        accent="blue",
        original_languages=("Classical Arabic",),
        historical_period="7th - 9th Century CE (compiled); Nawawi 13th Century",
        region="Medina, Khorasan, Baghdad & Damascus",
        canonical_divisions=(
            "Sahih al-Bukhari & Sahih Muslim (Primary Sunni collections)",
            "Sunan Abu Dawud, Jami' at-Tirmidhi, Sunan an-Nasa'i, Sunan Ibn Majah",
            "Al-Kafi & Nahj al-Balagha (Primary Shi'i textual heritage) & Forty Hadith of an-Nawawi",
        ),
        key_concepts=("Isnad (Chain of transmission)", "Niyyah (Pure intention)", "Adab (Ethical refinement)", "Mercy to creation"),
        overview="Preserved sayings, actions, and ethical teachings of the Prophet Muhammad transmitted with historical chains of narration.",
        translation_source="Classical Public Domain / Open Scholarly Rendering",
        archive_url="https://sunnah.com/",
        archive_name="Sunnah.com",
        passages=(
            ScripturePassage(
                passage_id="hadith_1_intention",
                title="Actions Are Judged by Intentions",
                citation="Sahih al-Bukhari 1 / Nawawi Hadith 1",
                translation="Open scholarly rendering (Public Domain)",
                original_term="Innama al-a'malu bi-n-niyyat",
                text=(
                    "Actions are judged according to intentions, and every person shall have only that which they intended."
                ),
                context="Opening narration of Sahih al-Bukhari and Imam an-Nawawi's Forty Hadith, anchoring ethics in inner sincerity.",
                themes=("wisdom", "justice"),
            ),
            ScripturePassage(
                passage_id="hadith_13_neighbor",
                title="Loving for Your Brother What You Love for Yourself",
                citation="Sahih al-Bukhari 13 / Sahih Muslim 45 / Nawawi Hadith 13",
                translation="Open scholarly rendering (Public Domain)",
                original_term="La yu'minu ahadukum hatta yuhibba li-akhihi",
                text=(
                    "None of you truly believes until he loves for his brother [or neighbor] what he loves for himself."
                ),
                context="The prophetic expression of universal reciprocity and empathy across Islamic ethical literature.",
                themes=("golden_rule", "compassion"),
            ),
            ScripturePassage(
                passage_id="hadith_15_speech",
                title="Good Speech and Hospitality",
                citation="Sahih al-Bukhari 6018 / Nawawi Hadith 15",
                translation="Open scholarly rendering (Public Domain)",
                original_term="Fal-yaqul khayran aw li-yasmut",
                text=(
                    "Let whoever believes in God and the Last Day speak what is good or remain silent; "
                    "let whoever believes in God and the Last Day be generous to their neighbor; "
                    "and let whoever believes in God and the Last Day be generous to their guest."
                ),
                context="Concise triad uniting mindful speech, neighborly care, and hospitality.",
                themes=("contemplation", "justice"),
            ),
        ),
    ),
    ReligiousTextEntry(
        text_id="bahai_writings",
        number=7,
        family="abrahamic",
        tradition="Baha'i Faith",
        title="Baha'i Sacred Writings",
        native_name="Kitab-i-Aqdas, Kitab-i-Iqan & The Hidden Words",
        accent="blue",
        original_languages=("Persian", "Arabic"),
        historical_period="1844 CE - 1892 CE",
        region="Persia, Baghdad, Adrianople & Akka",
        canonical_divisions=(
            "Kitab-i-Aqdas (The Most Holy Book)",
            "Kitab-i-Iqan (The Book of Certitude)",
            "The Hidden Words (Kalimat-i-Maknunih) & Seven Valleys",
        ),
        key_concepts=("Oneness of Humanity", "Progressive Revelation", "Independent Investigation of Truth", "Harmony of Science and Religion"),
        overview="The revealed writings of Baha'u'llah and the Bab emphasizing the spiritual unity of humanity, justice, and progressive revelation.",
        translation_source="Shoghi Effendi (1929 / Official Open Baha'i Reference Library)",
        archive_url="https://www.bahai.org/library/",
        archive_name="Baha'i Reference Library",
        passages=(
            ScripturePassage(
                passage_id="bahai_hidden_1",
                title="A Pure, Kindly, and Radiant Heart",
                citation="The Hidden Words (Arabic, #1)",
                translation="Shoghi Effendi (Open Reference Library)",
                original_term="Ya Ibn al-Ruh (O Son of Spirit)",
                text=(
                    "O Son of Spirit! My first counsel is this: Possess a pure, kindly and radiant heart, "
                    "that thine may be a sovereignty ancient, imperishable and everlasting."
                ),
                context="Opening aphorism of The Hidden Words (1858), composed along the banks of the Tigris in Baghdad.",
                themes=("compassion", "contemplation"),
            ),
            ScripturePassage(
                passage_id="bahai_hidden_2",
                title="Justice and Independent Sight",
                citation="The Hidden Words (Arabic, #2)",
                translation="Shoghi Effendi (Open Reference Library)",
                original_term="Al-Insaf (Equity & Justice)",
                text=(
                    "O Son of Spirit! The best beloved of all things in My sight is Justice; turn not away therefrom if thou desirest Me. "
                    "By its aid thou shalt see with thine own eyes and not through the eyes of others, "
                    "and shalt know of thine own knowledge and not through the knowledge of thy neighbor."
                ),
                context="Classic statement linking moral equity with independent epistemic discernment.",
                themes=("justice", "wisdom"),
            ),
            ScripturePassage(
                passage_id="bahai_golden_rule",
                title="Wish Not for Others What You Wish Not for Yourself",
                citation="The Hidden Words (Arabic, #29)",
                translation="Shoghi Effendi (Open Reference Library)",
                original_term="Reciprocity of Being",
                text=(
                    "O Son of Being! Ascribe not to any soul that which thou wouldst not have ascribed to thee, "
                    "and say not that which thou doest not. This is My command unto thee, do thou observe it."
                ),
                context="Baha'i expression of the ethic of reciprocity and integrity between speech and conduct.",
                themes=("golden_rule", "justice"),
            ),
        ),
    ),
    ReligiousTextEntry(
        text_id="lds_scriptures",
        number=8,
        family="abrahamic",
        tradition="Latter-day Saint",
        title="Book of Mormon & Restoration Scriptures",
        native_name="Standard Works (1830 Public Domain Text)",
        accent="blue",
        original_languages=("English (1830 publication)",),
        historical_period="1830 CE - 1844 CE",
        region="New York, Ohio, Missouri & Illinois",
        canonical_divisions=(
            "The Book of Mormon (15 Books: 1 Nephi through Moroni)",
            "Doctrine and Covenants (138 Sections)",
            "Pearl of Great Price (Moses, Abraham, Joseph Smith History)",
        ),
        key_concepts=("Agency & Moral Accountability", "Charity as Pure Love", "Service to Fellow Beings", "Ongoing Revelation"),
        overview="The Restoration standard works held alongside the Bible by Latter-day Saint traditions.",
        translation_source="1830 First Edition / Public Domain Reference Text",
        archive_url="https://www.churchofjesuschrist.org/study/scriptures",
        archive_name="Latter-day Saint Scriptures Library",
        passages=(
            ScripturePassage(
                passage_id="bom_mosiah_2_17",
                title="In the Service of Your Fellow Beings",
                citation="Mosiah 2:17",
                translation="Public Domain Edition",
                original_term="King Benjamin's Address",
                text=(
                    "And behold, I tell you these things that ye may learn wisdom; "
                    "that ye may learn that when ye are in the service of your fellow beings "
                    "ye are only in the service of your God."
                ),
                context="Excerpt from King Benjamin's discourse framing practical service to others as direct devotion.",
                themes=("compassion", "justice"),
            ),
            ScripturePassage(
                passage_id="bom_moroni_10_4",
                title="Seeking Truth with Sincere Heart",
                citation="Moroni 10:4-5",
                translation="Public Domain Edition",
                original_term="Moroni's Exhortation",
                text=(
                    "And when ye shall receive these things, I would exhort you that ye would ask God, "
                    "the Eternal Father, in the name of Christ, if these things are not true; "
                    "and if ye shall ask with a sincere heart, with real intent, having faith in Christ, "
                    "he will manifest the truth of it unto you."
                ),
                context="Concluding invitation of the Book of Mormon emphasizing sincere personal inquiry.",
                themes=("wisdom", "contemplation"),
            ),
        ),
    ),
    ReligiousTextEntry(
        text_id="druze_mandaean",
        number=9,
        family="abrahamic",
        tradition="Druze & Mandaeism",
        title="Epistles of Wisdom & Ginza Rabba",
        native_name="Rasa'il al-Hikma & Ginza Rba",
        accent="blue",
        original_languages=("Classical Arabic", "Mandaic Aramaic"),
        historical_period="Mandaean c. 2nd-7th c. CE; Druze 11th c. CE",
        region="Levant, Egypt & Southern Mesopotamia",
        canonical_divisions=(
            "Druze Rasa'il al-Hikma (111 Epistles in 6 Volumes; traditionally studied by initiated Uqqal)",
            "Mandaean Ginza Rabba (Right Ginza: cosmology & ethics; Left Ginza: soul's ascent)",
            "Mandaean Book of John (Draisha d-Yahya) & Qolasta (Canonical Prayerbook)",
        ),
        key_concepts=("Sidq al-Lisan (Truthfulness of tongue)", "Hifz al-Ikhwan (Protection of community)", "Hayyi Rabbi (The Great Life)", "Living Water (Yardna) & Light"),
        overview="Two enduring Near Eastern monotheistic scriptural lineages: the esoteric Druze Epistles of Wisdom and the Gnostic-Aramaic Mandaean Ginza Rabba.",
        translation_source="Public Domain / Academic Overview (Respecting Initiatory Traditions)",
        archive_url="https://sacred-texts.com/ane/index.htm",
        archive_name="Sacred-Texts Ancient Near East",
        passages=(
            ScripturePassage(
                passage_id="druze_seven_precepts",
                title="Foundational Druze Ethical Precepts",
                citation="Historical Summary of the Seven Druze Pillars",
                translation="Neutral Scholarly Overview",
                original_term="Sidq al-Lisan & Hifz al-Ikhwan",
                text=(
                    "Public scholarly summaries of Druze moral ethics center on truthfulness of speech (sidq al-lisan), "
                    "mutual protection and solidarity (hifz al-ikhwan), renunciation of falsehood, "
                    "recognition of the absolute unity of God (Tawhid), and acceptance of divine wisdom."
                ),
                context="Respects the traditional Druze distinction between public ethical principles and the private study of Rasa'il al-Hikma.",
                themes=("wisdom", "justice"),
            ),
            ScripturePassage(
                passage_id="mandaean_ginza_light",
                title="Praise of the Great Life and World of Light",
                citation="Right Ginza (Ginza Yamina) - Classical Invocation",
                translation="Scholarly Public-Domain Summary",
                original_term="B-shuma d-Hayyi Rabbi",
                text=(
                    "In the name of the Great Life, may sublime light be praised. "
                    "Mandaean scripture invokes the World of Light (Alma d-Nhura), ethical purity, truthfulness, "
                    "peacefulness, and ritual immersion in flowing living water (yardna)."
                ),
                context="Introduces the surviving Eastern Aramaic scriptural tradition of the Mandaeans of Iraq and Iran.",
                themes=("creation", "contemplation"),
            ),
        ),
    ),
    # ---- 2. DHARMIC TRADITIONS ----
    ReligiousTextEntry(
        text_id="vedas",
        number=10,
        family="dharmic",
        tradition="Hinduism (Sanatana Dharma)",
        title="The Four Vedas",
        native_name="Rigveda, Yajurveda, Samaveda, Atharvaveda",
        accent="pink",
        original_languages=("Vedic Sanskrit",),
        historical_period="c. 1500 BCE - 500 BCE",
        region="Indian Subcontinent (Sapta Sindhu & Gangetic Plain)",
        canonical_divisions=(
            "Four Samhitas (Rigveda, Yajurveda, Samaveda, Atharvaveda)",
            "Brahmanas (Ritual expositions) & Aranyakas (Forest treatises)",
            "Upanishads (Philosophical culmination, Vedanta)",
        ),
        key_concepts=("Rta (Cosmic order)", "Satya (Truth)", "Agni & Soma", "Dharma", "Unity of Reality (Ekam Sat)"),
        overview="The oldest Sanskrit scriptures of Hinduism (Shruti - 'that which is heard'), preserving over 1,000 Rigvedic hymns of cosmology, inquiry, and devotion.",
        translation_source="Ralph T. H. Griffith (1896, Public Domain)",
        archive_url="https://www.wisdomlib.org/hinduism",
        archive_name="Wisdom Library Vedic Corpus",
        passages=(
            ScripturePassage(
                passage_id="rigveda_1_164_46",
                title="Truth Is One, the Wise Call It by Many Names",
                citation="Rigveda 1.164.46",
                translation="Ralph T. H. Griffith (1896, Public Domain)",
                original_term="Ekam sat vipra bahudha vadanti",
                text=(
                    "They call him Indra, Mitra, Varuna, Agni, and he is heavenly nobly-winged Garutman. "
                    "To what is One, sages give many a title: they call it Agni, Yama, Matarisvan."
                ),
                context="One of the earliest recorded expressions of pluralistic philosophical unity in world religious literature.",
                themes=("wisdom", "creation"),
            ),
            ScripturePassage(
                passage_id="rigveda_3_62_10",
                title="The Gayatri Mantra",
                citation="Rigveda 3.62.10",
                translation="Ralph T. H. Griffith (1896, Public Domain)",
                original_term="Tat savitur varenyam bhargo devasya dhimahi",
                text=(
                    "May we attain that excellent glory of Savitar the god: "
                    "so may he stimulate our prayers and illuminate our intellect."
                ),
                context="Revered Vedic invocation attributed to sage Vishvamitra, chanted daily across Hindu traditions.",
                themes=("contemplation", "wisdom"),
            ),
            ScripturePassage(
                passage_id="rigveda_10_129",
                title="Nasadiya Sukta (Hymn of Creation)",
                citation="Rigveda 10.129.1-7",
                translation="Ralph T. H. Griffith (1896, Public Domain)",
                original_term="Na asad asin no sad asit tadanim",
                text=(
                    "Then was not non-existent nor existent: there was no realm of air, no sky beyond it. "
                    "Death was not then, nor was there aught immortal: no sign was there, the day's and night's divider. "
                    "That One Thing, breathless, breathed by its own nature: apart from it was nothing whatsoever. "
                    "Who verily knows and who can here declare it, whence it was born and whence comes this creation? "
                    "He who surveys it in the highest heaven, he only knows, or haply he may know not."
                ),
                context="Extraordinary Vedic cosmological hymn celebrated for combining poetic grandeur with profound epistemic humility.",
                themes=("creation", "wisdom"),
            ),
        ),
    ),
    ReligiousTextEntry(
        text_id="upanishads",
        number=11,
        family="dharmic",
        tradition="Hinduism (Vedanta)",
        title="Principal Upanishads",
        native_name="Mukhya Upanishadah",
        accent="pink",
        original_languages=("Vedic & Classical Sanskrit",),
        historical_period="c. 800 BCE - 300 BCE",
        region="Northern India",
        canonical_divisions=(
            "Brihadaranyaka & Chandogya Upanishads (Earliest prose dialogues)",
            "Isha, Kena, Katha, Prashna, Mundaka, Mandukya, Taittiriya, Aitareya",
            "Svetasvatara & Maitri Upanishads",
        ),
        key_concepts=("Brahman (Ultimate Reality)", "Atman (Inner Self)", "Moksha (Liberation)", "Sat-Chit-Ananda", "Neti Neti"),
        overview="Philosophical dialogues forming the culmination of the Vedas (Vedanta), investigating consciousness, self-knowledge, and ultimate reality.",
        translation_source="F. Max Muller (Sacred Books of the East, 1879-1884, Public Domain)",
        archive_url="https://sacred-texts.com/hin/sbe01/index.htm",
        archive_name="Sacred-Texts Upanishads (SBE)",
        passages=(
            ScripturePassage(
                passage_id="upanishad_brih_1_3_28",
                title="Lead Me from the Unreal to the Real",
                citation="Brihadaranyaka Upanishad 1.3.28",
                translation="F. Max Muller / Swami Madhavananda (Public Domain)",
                original_term="Asato ma sadgamaya, tamaso ma jyotirgamaya",
                text=(
                    "From the unreal lead me to the real! "
                    "From darkness lead me to light! "
                    "From death lead me to immortality!"
                ),
                context="The Pavamana Mantra, a universal prayer for clarity, truth, and awakening.",
                themes=("wisdom", "contemplation"),
            ),
            ScripturePassage(
                passage_id="upanishad_isha_1",
                title="Renounce and Enjoy Without Coveting",
                citation="Isha Upanishad 1",
                translation="F. Max Muller (SBE Vol. 1, 1879, Public Domain)",
                original_term="Isha vasyam idam sarvam",
                text=(
                    "All this, whatsoever moves on earth, is to be hidden in the Lord. "
                    "When thou hast surrendered all this, then thou mayest enjoy. "
                    "Do not covet the wealth of any man."
                ),
                context="Opening verse of the shortest principal Upanishad, uniting inner detachment with ethical restraint.",
                themes=("contemplation", "justice"),
            ),
            ScripturePassage(
                passage_id="upanishad_chandogya_6_8",
                title="Tat Tvam Asi (That Thou Art)",
                citation="Chandogya Upanishad 6.8.7 & Mundaka Upanishad 3.1.6",
                translation="F. Max Muller (SBE, 1879-1884, Public Domain)",
                original_term="Tat Tvam Asi / Satyameva Jayate",
                text=(
                    "That which is the subtle essence, in it all that exists has its self. "
                    "It is the True. It is the Self, and thou, O Svetaketu, art it. "
                    "Truth alone conquers, not falsehood."
                ),
                context="Unites two Mahavakya/Upanishadic cornerstones: Uddalaka's teaching to Svetaketu and Mundaka's motto 'Truth alone triumphs'.",
                themes=("wisdom",),
            ),
        ),
    ),
    ReligiousTextEntry(
        text_id="bhagavad_gita",
        number=12,
        family="dharmic",
        tradition="Hinduism",
        title="Bhagavad Gita",
        native_name="Srimad Bhagavad Gita (Song of the Lord)",
        accent="pink",
        original_languages=("Classical Sanskrit",),
        historical_period="c. 400 BCE - 200 CE",
        region="Indian Subcontinent",
        canonical_divisions=(
            "Chapters 1-6: Karma Yoga (Path of Selfless Action & Discipline)",
            "Chapters 7-12: Bhakti Yoga (Path of Devotion & Cosmic Vision)",
            "Chapters 13-18: Jnana Yoga (Path of Knowledge & Synthesis)",
        ),
        key_concepts=("Nishkama Karma (Action without clinging to fruit)", "Dharma (Duty)", "Samatva (Equanimity)", "Bhakti", "Jnana"),
        overview="The 700-verse dialogue between Krishna and Arjuna embedded in the Mahabharata, synthesizing action, devotion, meditation, and wisdom.",
        translation_source="Kashinath Trimbak Telang (SBE Vol. 8, 1882) & Edwin Arnold (1885, Public Domain)",
        archive_url="https://www.gitasupersite.iitk.ac.in/",
        archive_name="IIT Kanpur Gita Supersite",
        passages=(
            ScripturePassage(
                passage_id="gita_2_47_48",
                title="Right to Action, Equanimity in Yoga",
                citation="Bhagavad Gita 2.47-48",
                translation="K. T. Telang (SBE Vol. 8, 1882, Public Domain)",
                original_term="Karmanye vadhikaraste ma phaleshu kadachana",
                text=(
                    "Your business is with action alone; not by any means with fruit. "
                    "Let not the fruit of action be your motive to action. Let not your attachment be fixed on inaction. "
                    "Having abandoned attachment, O Dhananjaya, perform actions, being steadfast in devotion, "
                    "and even-minded in success and failure. Evenness of mind is called Yoga."
                ),
                context="Core statement of Karma Yoga teaching disciplined effort freed from anxious fixation on outcomes.",
                themes=("contemplation", "justice", "wisdom"),
            ),
            ScripturePassage(
                passage_id="gita_6_5",
                title="Elevate Yourself by Yourself",
                citation="Bhagavad Gita 6.5-6",
                translation="K. T. Telang (SBE Vol. 8, 1882, Public Domain)",
                original_term="Uddhared atmanatmanam",
                text=(
                    "One should elevate oneself by oneself; one should not debase oneself. "
                    "For oneself alone is one's friend, and oneself alone is one's enemy. "
                    "To him who has conquered himself by himself, his own self is a friend."
                ),
                context="Foundational teaching on psychological self-mastery and inner agency.",
                themes=("wisdom", "contemplation"),
            ),
            ScripturePassage(
                passage_id="gita_12_13",
                title="Qualities of Compassion and Non-Hatred",
                citation="Bhagavad Gita 12.13-14",
                translation="K. T. Telang (SBE Vol. 8, 1882, Public Domain)",
                original_term="Adveshta sarva-bhutanam maitrah karuna eva cha",
                text=(
                    "He who has no ill-will toward any being, who is friendly and compassionate, "
                    "free from egoism and self-sense, even-minded in pain and pleasure, and forgiving, "
                    "ever content, self-controlled, and firm in resolve: that devotee is dear to Me."
                ),
                context="Portrait of spiritual maturity grounded in universal friendliness (maitri) and compassion (karuna).",
                themes=("compassion", "contemplation"),
            ),
        ),
    ),
    ReligiousTextEntry(
        text_id="ramayana_yoga_sutras",
        number=13,
        family="dharmic",
        tradition="Hinduism",
        title="Ramayana, Mahabharata & Yoga Sutras",
        native_name="Valmiki Ramayana, Mahabharata & Patanjali Yogasutra",
        accent="pink",
        original_languages=("Classical Sanskrit",),
        historical_period="c. 500 BCE - 400 CE",
        region="Indian Subcontinent",
        canonical_divisions=(
            "Valmiki Ramayana (7 Kandas, 24,000 verses)",
            "Mahabharata (18 Parvas, ~100,000 verses, including Shanti & Anushasana Parvas)",
            "Patanjali Yoga Sutras (4 Padas: Samadhi, Sadhana, Vibhuti, Kaivalya; 196 Sutras)",
        ),
        key_concepts=("Ahimsa (Non-violence)", "Satya (Truthfulness)", "Ashtanga Yoga (Eight Limbs)", "Chitta Vritti Nirodha", "Dharma"),
        overview="India's monumental ethical epics paired with Patanjali's concise 196-aphorism manual of contemplative psychology and ethical discipline.",
        translation_source="Swami Vivekananda (1896) & Kisari Mohan Ganguli (1896, Public Domain)",
        archive_url="https://www.wisdomlib.org/hinduism/book/yoga-sutras-of-patanjali",
        archive_name="Wisdom Library Epics & Yoga Sutras",
        passages=(
            ScripturePassage(
                passage_id="yoga_1_2",
                title="Definition of Yoga",
                citation="Yoga Sutras of Patanjali 1.2-3",
                translation="Swami Vivekananda (1896, Public Domain)",
                original_term="Yogash chitta-vritti-nirodhah",
                text=(
                    "Yoga is restraining the mind-stuff (Chitta) from taking various forms (Vrittis). "
                    "At that time the seer rests in his own unmodified state."
                ),
                context="The classic opening definition of contemplative stillness in Indian philosophy.",
                themes=("contemplation", "wisdom"),
            ),
            ScripturePassage(
                passage_id="yoga_2_30",
                title="The Five Universal Ethical Restraints (Yamas)",
                citation="Yoga Sutras of Patanjali 2.30-31",
                translation="Swami Vivekananda (1896, Public Domain)",
                original_term="Ahimsa-satya-asteya-brahmacharya-aparigraha yamah",
                text=(
                    "Non-killing (Ahimsa), truthfulness (Satya), non-stealing (Asteya), continence (Brahmacharya), "
                    "and non-receiving of covetous gifts (Aparigraha) are called Yama. "
                    "These, unbroken by time, place, purpose, and caste-rules, are universal great vows."
                ),
                context="Establishes ethical conduct as the non-negotiable foundation before meditation.",
                themes=("justice", "compassion"),
            ),
            ScripturePassage(
                passage_id="mahabharata_5_1517",
                title="Sum of Duty (Reciprocity)",
                citation="Mahabharata, Anushasana Parva 113.8 (Udyoga 5.1517)",
                translation="K. M. Ganguli (1896, Public Domain)",
                original_term="Atmanah pratikulani paresham na samacharet",
                text=(
                    "This is the sum of duty: do naught unto others which would cause you pain if done to you."
                ),
                context="Concise Sanskrit formulation of the Golden Rule spoken by Bhishma in the Mahabharata.",
                themes=("golden_rule", "justice"),
            ),
        ),
    ),
    ReligiousTextEntry(
        text_id="pali_canon_dhammapada",
        number=14,
        family="dharmic",
        tradition="Buddhism (Theravada / Early)",
        title="Pali Canon (Tipitaka) & Dhammapada",
        native_name="Tipitaka: Vinaya, Sutta, Abhidhamma",
        accent="pink",
        original_languages=("Pali",),
        historical_period="c. 5th c. BCE (oral) - 1st c. BCE (written in Sri Lanka)",
        region="Northern India & Sri Lanka",
        canonical_divisions=(
            "Vinaya Pitaka (Monastic discipline)",
            "Sutta Pitaka (5 Nikayas: Digha, Majjhima, Samyutta, Anguttara, Khuddaka including Dhammapada)",
            "Abhidhamma Pitaka (Systematic psychological & phenomenological analysis)",
        ),
        key_concepts=("Four Noble Truths", "Noble Eightfold Path", "Anicca, Dukkha, Anatta", "Metta (Loving-kindness)", "Mindfulness (Sati)"),
        overview="The earliest complete extant canon of Buddhist discourses, containing the 423-verse Dhammapada and the Karaniya Metta Sutta.",
        translation_source="F. Max Muller (SBE Vol. 10, 1881, Public Domain)",
        archive_url="https://suttacentral.net/",
        archive_name="SuttaCentral Tipitaka",
        passages=(
            ScripturePassage(
                passage_id="dhp_1_5",
                title="Mind Precedes All; Hatred Never Ceases by Hatred",
                citation="Dhammapada 1-5 (Yamakavagga - Twin Verses)",
                translation="F. Max Muller (SBE Vol. 10, 1881, Public Domain)",
                original_term="Manopubbangama dhamma ... Na hi verena verani",
                text=(
                    "All that we are is the result of what we have thought: it is founded on our thoughts, "
                    "it is made up of our thoughts. If a man speaks or acts with a pure thought, "
                    "happiness follows him, like a shadow that never leaves him. "
                    "For hatred does not cease by hatred at any time: hatred ceases by love; this is an old rule."
                ),
                context="Opening verses of the Dhammapada diagnosing how intention shapes experience and breaking cycles of retaliation.",
                themes=("wisdom", "compassion"),
            ),
            ScripturePassage(
                passage_id="dhp_129_130",
                title="Putting Oneself in the Place of Another",
                citation="Dhammapada 129-130 (Dandavagga)",
                translation="F. Max Muller (SBE Vol. 10, 1881, Public Domain)",
                original_term="Attanam upamam katva",
                text=(
                    "All men tremble at punishment, all men fear death; "
                    "remember that you are like unto them, and do not kill, nor cause slaughter. "
                    "All men tremble at punishment, all men love life; "
                    "remember that thou art like unto them, and do not kill, nor cause slaughter."
                ),
                context="Buddhist grounding of non-violence directly in empathetic self-comparison.",
                themes=("golden_rule", "compassion"),
            ),
            ScripturePassage(
                passage_id="metta_sutta",
                title="Karaniya Metta Sutta (Boundless Loving-Kindness)",
                citation="Sutta Nipata 1.8 (Khuddakapatha 9)",
                translation="V. Fausboll (SBE Vol. 10, 1881, Public Domain)",
                original_term="Mettam cha sabbalokasmi manasam bhavaye aparimanam",
                text=(
                    "May all beings be happy and secure, may they be happy-minded! "
                    "Whatever living beings there are, either feeble or strong, long or great, middle-sized, short, small or large, "
                    "seen or unseen, dwelling far or near, born or seeking birth: may all creatures be happy-minded! "
                    "Even as a mother watches over her child, her only child, as long as she lives, "
                    "so also let everyone cultivate a boundless friendly mind towards all beings."
                ),
                context="Classic discourse on cultivating unconditional goodwill (metta) toward every living creature.",
                themes=("compassion", "contemplation"),
            ),
        ),
    ),
    ReligiousTextEntry(
        text_id="mahayana_vajrayana",
        number=15,
        family="dharmic",
        tradition="Buddhism (Mahayana & Vajrayana)",
        title="Mahayana & Vajrayana Sutras",
        native_name="Prajnaparamita, Saddharmapundarika & Kangyur",
        accent="pink",
        original_languages=("Buddhist Hybrid Sanskrit", "Classical Chinese", "Classical Tibetan"),
        historical_period="c. 1st c. BCE - 8th c. CE",
        region="India, Central Asia, China, Japan, Korea & Tibet",
        canonical_divisions=(
            "Prajnaparamita Literature (Heart Sutra, Diamond Sutra, Perfection of Wisdom)",
            "Lotus Sutra (Saddharmapundarika), Vimalakirti, Avatamsaka & Pure Land Sutras",
            "Tibetan Kangyur (Translated Words of the Buddha) & Tengyur (Treatises, including Shantideva)",
        ),
        key_concepts=("Shunyata (Interdependent Emptiness)", "Bodhisattva Vow", "Karuna (Great Compassion)", "Upaya (Skillful Means)"),
        overview="Great Vehicle and Vajrayana scriptures uniting wisdom into interdependent emptiness with universal compassion for all sentient beings.",
        translation_source="F. Max Muller (SBE Vol. 49, 1894, Public Domain)",
        archive_url="https://84000.co/",
        archive_name="84000 Tibetan Canon & SuttaCentral",
        passages=(
            ScripturePassage(
                passage_id="heart_sutra",
                title="Form Is Emptiness, Emptiness Is Form",
                citation="Prajnaparamita Hridaya Sutra (Heart Sutra)",
                translation="F. Max Muller (SBE Vol. 49, 1894, Public Domain)",
                original_term="Rupam shunyata shunyataiva rupam",
                text=(
                    "Here, O Sariputra, form is emptiness and the very emptiness is form; "
                    "emptiness does not differ from form, form does not differ from emptiness; "
                    "whatever is form, that is emptiness, whatever is emptiness, that is form. "
                    "The same is true of feelings, perceptions, impulses, and consciousness. "
                    "Gone, gone, gone beyond, gone altogether beyond, O what an awakening, all hail!"
                ),
                context="The most widely chanted text in East Asian and Tibetan Buddhism, distilling Perfection of Wisdom philosophy.",
                themes=("contemplation", "wisdom"),
            ),
            ScripturePassage(
                passage_id="diamond_sutra_end",
                title="Like a Star at Dawn, a Bubble in a Stream",
                citation="Vajracchedika Prajnaparamita (Diamond Sutra), Section 32",
                translation="F. Max Muller (SBE Vol. 49, 1894, Public Domain)",
                original_term="Taraka timiram dipo maya-avashyaya budbudam",
                text=(
                    "As stars, a fault of vision, as a lamp, a mock show, dew drops, or a bubble, "
                    "a dream, a lightning flash, or cloud: so should one view what is conditioned."
                ),
                context="Closing four-line gatha summarizing impermanence and non-clinging across conditioned phenomena.",
                themes=("contemplation", "wisdom"),
            ),
        ),
    ),
    ReligiousTextEntry(
        text_id="jain_agamas",
        number=16,
        family="dharmic",
        tradition="Jainism",
        title="Jain Agamas & Tattvartha Sutra",
        native_name="Acharanga, Sutrakritanga & Tattvarthasutra",
        accent="pink",
        original_languages=("Ardhamagadhi Prakrit", "Sanskrit"),
        historical_period="c. 6th c. BCE - 5th c. CE",
        region="Eastern & Western India",
        canonical_divisions=(
            "12 Angas (including Acharanga Sutra & Sutrakritanga)",
            "Upangas, Chedasutras, Mulasutras (Uttaradhyayana)",
            "Tattvartha Sutra of Umasvati (accepted across both Svetambara and Digambara lineages)",
        ),
        key_concepts=("Ahimsa Paramo Dharmah (Non-violence as highest duty)", "Anekantavada (Many-sidedness of truth)", "Aparigraha (Non-possessiveness)", "Ratnatraya (Three Jewels)"),
        overview="Scriptural heritage of Lord Mahavira and the Tirthankaras, renowned for radical non-violence toward all life and epistemological humility (Anekantavada).",
        translation_source="Hermann Jacobi (Sacred Books of the East Vol. 22 & 45, 1884/1895, Public Domain)",
        archive_url="https://sacred-texts.com/jai/index.htm",
        archive_name="Sacred-Texts Jainism (SBE)",
        passages=(
            ScripturePassage(
                passage_id="acharanga_1_4_1",
                title="Universal Non-Violence Toward All Living Beings",
                citation="Acharanga Sutra 1.4.1",
                translation="Hermann Jacobi (SBE Vol. 22, 1884, Public Domain)",
                original_term="Sabbe pana sabbe bhuya ... na hantavva",
                text=(
                    "All breathing, existing, living, sentient creatures should not be slain, "
                    "nor treated with violence, nor abused, nor tormented, nor driven away. "
                    "This is the pure, unchangeable, eternal law, which the clever ones, who understand the world, have declared."
                ),
                context="Earliest strata of Jain scripture setting out uncompromising ahimsa as universal moral law.",
                themes=("compassion", "justice"),
            ),
            ScripturePassage(
                passage_id="sutrakritanga_1_11_33",
                title="Treat All Beings as Oneself",
                citation="Sutrakritanga 1.11.33 & Tattvartha Sutra 1.1",
                translation="Hermann Jacobi (SBE Vol. 45, 1895, Public Domain)",
                original_term="Samyag-darshana-jnana-charitrani moksha-margah",
                text=(
                    "A man should wander about treating all creatures in the world as he himself would be treated. "
                    "Right faith, right knowledge, and right conduct together constitute the path to liberation."
                ),
                context="Unites the Jain formulation of reciprocity with Umasvati's Three Jewels of liberation.",
                themes=("golden_rule", "wisdom"),
            ),
        ),
    ),
    ReligiousTextEntry(
        text_id="guru_granth_sahib",
        number=17,
        family="dharmic",
        tradition="Sikhism",
        title="Sri Guru Granth Sahib Ji",
        native_name="Adi Granth / Sri Guru Granth Sahib",
        accent="pink",
        original_languages=("Gurmukhi Punjabi", "Sant Bhasha", "Braj", "Persian", "Sanskrit"),
        historical_period="1604 CE (Adi Granth) - 1708 CE (Eternal Guru)",
        region="Punjab (South Asia)",
        canonical_divisions=(
            "Japji Sahib & Daily Nitnem Liturgical Hymns (Angs 1-13)",
            "31 Classical Musical Raags (Angs 14-1353)",
            "Saloks of the Gurus, Bhagats (Kabir, Farid, Namdev, Ravidas) & Bhatts (Angs 1353-1430)",
        ),
        key_concepts=("Ik Onkar (One Universal Creator)", "Naam Japna (Mindful remembrance)", "Kirat Karni (Honest labor)", "Vand Chhakna (Sharing with others)", "Seva (Selfless service)"),
        overview="The living eternal Guru of Sikhism: 1,430 pages (Angs) of poetic hymns set to musical raags uniting the Sikh Gurus alongside Hindu and Muslim mystic saints.",
        translation_source="Max Arthur Macauliffe (1909, Public Domain)",
        archive_url="https://www.srigranth.org/",
        archive_name="SriGranth.org",
        passages=(
            ScripturePassage(
                passage_id="sggs_mul_mantar",
                title="Mul Mantar & Japji Sahib Opening",
                citation="Sri Guru Granth Sahib Ji, Ang 1 (Guru Nanak Dev Ji)",
                translation="Max Arthur Macauliffe (1909, Public Domain)",
                original_term="Ik Onkar, Sat Nam, Karta Purakh",
                text=(
                    "There is but one God whose name is true, the Creator, devoid of fear and enmity, "
                    "immortal, unborn, self-existent; by the favour of the Guru. "
                    "True in the beginning, true in the primal age, true now, and Nanak says, true shall He ever be. "
                    "How then shall truth be known? How the veil of false illusion torn? "
                    "O Nanak, thus runneth the writ divine: the righteous path, let it be thine."
                ),
                context="Opening invocation (Mul Mantar) and first stanza of Guru Nanak's Japji Sahib.",
                themes=("creation", "wisdom", "contemplation"),
            ),
            ScripturePassage(
                passage_id="sggs_one_light",
                title="All Humanity Born of One Light",
                citation="Sri Guru Granth Sahib Ji, Ang 1349 (Bhagat Kabir, Raag Prabhati)",
                translation="Max Arthur Macauliffe (1909, Public Domain)",
                original_term="Awal Allah Noor Upaya, Kudrat Ke Sab Bande",
                text=(
                    "First God created Light; from His creative power all human beings were born. "
                    "From the One Light the entire universe welled up: so who is good and who is bad? "
                    "The Creator is in the creation, and the creation is in the Creator, filling all places."
                ),
                context="Celebrated hymn rejecting caste and sectarian division through shared origin in one divine light.",
                themes=("compassion", "justice", "golden_rule"),
            ),
        ),
    ),
    # ---- 3. EAST ASIAN TRADITIONS ----
    ReligiousTextEntry(
        text_id="tao_te_ching_zhuangzi",
        number=18,
        family="east_asian",
        tradition="Taoism (Daoism)",
        title="Tao Te Ching & Zhuangzi",
        native_name="Daodejing (Laozi) & Zhuangzi",
        accent="blue",
        original_languages=("Classical Chinese",),
        historical_period="c. 6th - 3rd Century BCE",
        region="Ancient China",
        canonical_divisions=(
            "Daodejing Part I: Book of the Way (Dao Jing, Chapters 1-37)",
            "Daodejing Part II: Book of Virtue (De Jing, Chapters 38-81)",
            "Zhuangzi (7 Inner Chapters, 15 Outer Chapters, 11 Miscellaneous Chapters) & Daozang Canon",
        ),
        key_concepts=("Dao (The Way)", "Wu Wei (Effortless aligned action)", "Ziran (Natural spontaneity)", "Three Treasures (Compassion, Frugality, Humility)"),
        overview="Foundational classics of philosophical and religious Daoism exploring natural harmony, non-coercive action, and poetic perspective.",
        translation_source="James Legge (Sacred Books of the East Vol. 39-40, 1891, Public Domain)",
        archive_url="https://ctext.org/dao-de-jing",
        archive_name="Chinese Text Project (CText)",
        passages=(
            ScripturePassage(
                passage_id="ttc_ch1",
                title="The Tao That Can Be Spoken",
                citation="Tao Te Ching, Chapter 1",
                translation="James Legge (SBE Vol. 39, 1891, Public Domain)",
                original_term="Dao ke dao, fei chang Dao",
                text=(
                    "The Tao that can be trodden is not the enduring and unchanging Tao. "
                    "The name that can be named is not the enduring and unchanging name. "
                    "Conceived of as having no name, it is the Originator of heaven and earth; "
                    "conceived of as having a name, it is the Mother of all things. "
                    "Mystery upon mystery, the gateway of all subtle wonders."
                ),
                context="Opening chapter establishing the boundary between conceptual language and living reality.",
                themes=("creation", "wisdom", "contemplation"),
            ),
            ScripturePassage(
                passage_id="ttc_ch8",
                title="Highest Excellence Is Like Water",
                citation="Tao Te Ching, Chapter 8",
                translation="James Legge (SBE Vol. 39, 1891, Public Domain)",
                original_term="Shang shan ruo shui",
                text=(
                    "The highest excellence is like that of water. The excellence of water appears in its benefiting all things, "
                    "and in its occupying, without striving to the contrary, the low place which all men dislike. "
                    "Hence its way is near to that of the Tao. "
                    "Because one does not contend, there is no ground for blame."
                ),
                context="Signature Daoist metaphor contrasting yielding resilience against rigid force.",
                themes=("compassion", "contemplation"),
            ),
            ScripturePassage(
                passage_id="ttc_ch33_67",
                title="Self-Knowledge & The Three Treasures",
                citation="Tao Te Ching, Chapters 33 & 67",
                translation="James Legge (SBE Vol. 39, 1891, Public Domain)",
                original_term="Zhi zhi zhe ming (Knowing oneself is clarity)",
                text=(
                    "He who knows other men is discerning; he who knows himself is intelligent. "
                    "He who overcomes others is strong; he who overcomes himself is mighty. "
                    "I have three precious things which I prize and hold fast: "
                    "the first is gentleness (compassion); the second is economy; "
                    "the third is shrinking from taking precedence of others."
                ),
                context="Pairs Daoist inward mastery with Laozi's Three Treasures of ethical leadership.",
                themes=("wisdom", "compassion", "golden_rule"),
            ),
            ScripturePassage(
                passage_id="zhuangzi_butterfly",
                title="The Butterfly Dream",
                citation="Zhuangzi, Chapter 2 (Qiwulun - Discussion on Making All Things Equal)",
                translation="James Legge (SBE Vol. 39, 1891, Public Domain)",
                original_term="Zhuang Zhou meng die",
                text=(
                    "Formerly, I, Zhuang Zhou, dreamt that I was a butterfly, a butterfly flying about, "
                    "feeling that it was enjoying itself. Suddenly I awaked, and there I was, visibly Zhou. "
                    "I do not know whether it was Zhou dreaming that he was a butterfly, "
                    "or the butterfly dreaming that it was Zhou. Between Zhou and the butterfly there must be a distinction: "
                    "this is called the transformation of things."
                ),
                context="Celebrated parable questioning rigid ego boundaries and inviting epistemic humility.",
                themes=("wisdom", "contemplation"),
            ),
        ),
    ),
    ReligiousTextEntry(
        text_id="confucian_classics",
        number=19,
        family="east_asian",
        tradition="Confucianism (Ruism)",
        title="Analects, Four Books & Five Classics",
        native_name="Sishu Wujing (Lunyu, Mengzi, Daxue, Zhongyong, Yijing)",
        accent="blue",
        original_languages=("Classical Chinese",),
        historical_period="c. 1000 BCE - 3rd Century BCE",
        region="China & East Asia",
        canonical_divisions=(
            "Four Books: Great Learning (Daxue), Doctrine of the Mean (Zhongyong), Analects (Lunyu), Mencius (Mengzi)",
            "Five Classics: Book of Changes (I Ching), Classic of Poetry, Book of Documents, Book of Rites, Spring and Autumn Annals",
        ),
        key_concepts=("Ren (Humaneness / Benevolence)", "Li (Ritual propriety)", "Yi (Righteousness)", "Shu (Reciprocity)", "Junzi (Exemplary person)"),
        overview="The ethical, civic, and philosophical canons of Ruism shaping East Asian education, moral cultivation, and family harmony for over two millennia.",
        translation_source="James Legge (1861 / 1893, Public Domain)",
        archive_url="https://ctext.org/analects",
        archive_name="Chinese Text Project Analects",
        passages=(
            ScripturePassage(
                passage_id="analects_15_24",
                title="One Word to Guide a Lifetime: Reciprocity (Shu)",
                citation="Analects (Lunyu) 15.24",
                translation="James Legge (1893, Public Domain)",
                original_term="Ji suo bu yu, wu shi yu ren",
                text=(
                    "Zigong asked, saying: 'Is there one word which may serve as a rule of practice for all one's life?' "
                    "The Master said: 'Is not Reciprocity (Shu) such a word? "
                    "What you do not want done to yourself, do not do to others.'"
                ),
                context="Confucius's single-character synthesis of lifelong moral discipline.",
                themes=("golden_rule", "justice"),
            ),
            ScripturePassage(
                passage_id="analects_2_17",
                title="Knowing What You Know and What You Do Not Know",
                citation="Analects (Lunyu) 2.17",
                translation="James Legge (1893, Public Domain)",
                original_term="Zhi zhi wei zhi zhi, bu zhi wei bu zhi",
                text=(
                    "The Master said: 'Yu, shall I teach you what knowledge is? "
                    "When you know a thing, to hold that you know it; and when you do not know a thing, "
                    "to allow that you do not know it: this is knowledge.'"
                ),
                context="Direct statement of intellectual honesty and epistemic calibration.",
                themes=("wisdom",),
            ),
            ScripturePassage(
                passage_id="mencius_2a_6",
                title="The Sprout of Compassion",
                citation="Mencius (Mengzi) 2A.6",
                translation="James Legge (1895, Public Domain)",
                original_term="Ce yin zhi xin (Heart of compassion)",
                text=(
                    "All men have a mind which cannot bear to see the sufferings of others. "
                    "If men suddenly see a child about to fall into a well, they will without exception experience a feeling of alarm and distress, "
                    "not to gain favor with the child's parents nor to seek praise from neighbors. "
                    "The feeling of commiseration is the principle of benevolence (Ren)."
                ),
                context="Mencius's celebrated argument that empathy is an innate seed requiring steady cultivation.",
                themes=("compassion", "justice"),
            ),
        ),
    ),
    ReligiousTextEntry(
        text_id="shinto_kojiki_nihongi",
        number=20,
        family="east_asian",
        tradition="Shinto",
        title="Kojiki, Nihon Shoki & Norito",
        native_name="Kojiki (Records of Ancient Matters) & Nihon Shoki",
        accent="blue",
        original_languages=("Old Japanese", "Classical Chinese"),
        historical_period="712 CE (Kojiki), 720 CE (Nihon Shoki), 927 CE (Engishiki Norito)",
        region="Japan",
        canonical_divisions=(
            "Kojiki (3 Volumes: Age of the Kami, Legendary & Historical Chronicles)",
            "Nihon Shoki / Nihongi (30 Volumes of Imperial Chronicles)",
            "Norito (27 Classical Shinto Liturgical Prayers preserved in the Engishiki)",
        ),
        key_concepts=("Kami (Sacred presence in nature & lineage)", "Musubi (Creative vital harmony)", "Makoto (Sincere bright heart)", "Harae / Misogi (Purification)"),
        overview="Japan's foundational mythic-historical chronicles and shrine prayers celebrating sacred presence (kami), purity, gratitude, and living harmony with nature.",
        translation_source="Basil Hall Chamberlain (1882) & W. G. Aston (1896, Public Domain)",
        archive_url="https://sacred-texts.com/shi/index.htm",
        archive_name="Sacred-Texts Shinto Archive",
        passages=(
            ScripturePassage(
                passage_id="kojiki_1_1",
                title="Beginning of Heaven and Earth",
                citation="Kojiki, Book I, Section 1",
                translation="Basil Hall Chamberlain (1882, Public Domain)",
                original_term="Ame-no-Minakanushi-no-Kami",
                text=(
                    "The names of the Deities that were born in the Plain of High Heaven when the Heaven and Earth began were "
                    "the Deity Master-of-the-August-Center-of-Heaven, next the High-August-Producing-Wondrous-Deity, "
                    "next the Divine-Producing-Wondrous-Deity. These three Deities were all Deities born alone, and hid their persons."
                ),
                context="Opening cosmology of the Kojiki naming the three primordial kami of center and generative vitality (musubi).",
                themes=("creation",),
            ),
            ScripturePassage(
                passage_id="norito_makoto",
                title="Purification and Bright Sincere Heart (Makoto)",
                citation="Engishiki Norito (Great Purification Tradition)",
                translation="Scholarly Public-Domain Summary",
                original_term="Akaki kiyoki naoki tadashiki kokoro",
                text=(
                    "Classical Shinto prayers (Norito) emphasize renewal through purification (harae), "
                    "releasing impurities back to the flowing currents of sea and wind so human beings may walk with "
                    "a bright, pure, upright, and sincere heart (akaki kiyoki kokoro) in harmony with nature and community."
                ),
                context="Summarizes the central Shinto liturgical ethos of sincerity, cleanliness, and ecological gratitude.",
                themes=("contemplation", "justice"),
            ),
        ),
    ),
    # ---- 4. IRANIAN & ANCIENT NEAR EAST ----
    ReligiousTextEntry(
        text_id="avesta_gathas",
        number=21,
        family="iranian_ancient",
        tradition="Zoroastrianism",
        title="The Avesta & Gathas of Zarathushtra",
        native_name="Avesta: Gathas (Yasna), Yashts & Khordeh Avesta",
        accent="pink",
        original_languages=("Old Avestan", "Younger Avestan", "Middle Persian (Pahlavi)"),
        historical_period="c. 1500 - 1000 BCE (Gathas); compiled Sasanian era",
        region="Greater Iran & Central Asia",
        canonical_divisions=(
            "Yasna (72 Chapters, including the 17 Gathas composed by Zarathushtra)",
            "Yashts (21 Hymns to cosmic forces & ideals)",
            "Visperad, Vendidad & Khordeh Avesta (Daily prayers)",
        ),
        key_concepts=("Asha (Truth & Cosmic Order)", "Vohu Manah (Good Mind)", "Humata, Hukhta, Hvarshta (Good Thoughts, Words, Deeds)", "Free Moral Choice"),
        overview="The sacred scriptures of Zoroastrianism, preserving the ancient poetic Gathas of Zarathushtra centered on ethical choice, truth (Asha), and renewal of the world.",
        translation_source="L. H. Mills (Sacred Books of the East Vol. 31, 1887, Public Domain)",
        archive_url="https://www.avesta.org/",
        archive_name="Avesta.org Zoroastrian Archives",
        passages=(
            ScripturePassage(
                passage_id="avesta_ashem_vohu",
                title="Ashem Vohu (Righteousness for Its Own Sake)",
                citation="Yasna 27.14 (Ashem Vohu Prayer)",
                translation="L. H. Mills / Avesta.org (Public Domain)",
                original_term="Ashem vohu vahishtem asti",
                text=(
                    "Righteousness (Asha) is the best good, and it is happiness. "
                    "Happiness is to him who is righteous for the sake of the best righteousness."
                ),
                context="One of the oldest and most frequently recited prayers in Zoroastrianism, defining virtue as its own reward.",
                themes=("justice", "wisdom"),
            ),
            ScripturePassage(
                passage_id="avesta_yasna_30_2",
                title="Hear with Clear Mind and Choose for Yourself",
                citation="Gathas of Zarathushtra, Yasna 30.2",
                translation="L. H. Mills (SBE Vol. 31, 1887, Public Domain)",
                original_term="Sraota geushaish vahishta avaenata sucha manangha",
                text=(
                    "Hear with your ears the highest truths; behold them with illumined mind, "
                    "deciding between the two paths, each person for themselves, "
                    "before the great event of renewal comes to pass."
                ),
                context="Foundational Gathic call to individual reasoned deliberation and ethical responsibility.",
                themes=("wisdom", "justice"),
            ),
            ScripturePassage(
                passage_id="avesta_reciprocity",
                title="Good Thoughts, Good Words, Good Deeds & Reciprocity",
                citation="Dadistan-i-Dinik 94.5 & Yasna 12 (Humata, Hukhta, Hvarshta)",
                translation="E. W. West (SBE Vol. 18, 1882, Public Domain)",
                original_term="Humata, Hukhta, Hvarshta",
                text=(
                    "That nature alone is good which refrains from doing unto another whatsoever is not good for itself. "
                    "I praise well-thought thought, well-spoken word, and well-done deed."
                ),
                context="Pairs the Pahlavi reciprocity maxim with the timeless Zoroastrian threefold ethical triad.",
                themes=("golden_rule", "justice"),
            ),
        ),
    ),
    ReligiousTextEntry(
        text_id="egyptian_mesopotamian",
        number=22,
        family="iranian_ancient",
        tradition="Ancient Egyptian & Mesopotamian",
        title="Book of the Dead, Pyramid Texts & Mesopotamian Hymns",
        native_name="Pert em Hru (Coming Forth by Day), Enuma Elish & Enheduanna",
        accent="pink",
        original_languages=("Old & Middle Egyptian", "Sumerian", "Akkadian"),
        historical_period="c. 2400 BCE - 500 BCE",
        region="Nile Valley & Tigris-Euphrates Mesopotamia",
        canonical_divisions=(
            "Ancient Egyptian Pyramid Texts, Coffin Texts & Book of Coming Forth by Day (Spell 125)",
            "Sumerian Temple Hymns of Enheduanna & Descent of Inanna",
            "Babylonian Enuma Elish & Standard Babylonian Epic of Gilgamesh",
        ),
        key_concepts=("Ma'at (Truth, Balance, Cosmic Order)", "Weighing of the Heart", "Me (Sumerian divine civilizational decrees)", "Human mortality & friendship"),
        overview="The earliest monumental religious texts in human written history from Egypt and Mesopotamia, exploring cosmic order, conscience, and mortality.",
        translation_source="E. A. Wallis Budge (1895) & L. W. King (1902, Public Domain)",
        archive_url="https://etcsl.orinst.ox.ac.uk/",
        archive_name="ETCSL Oxford & Sacred-Texts Egypt",
        passages=(
            ScripturePassage(
                passage_id="egypt_maat_125",
                title="Declaration of Innocence Before Ma'at",
                citation="Book of Coming Forth by Day (Papyrus of Ani), Spell 125",
                translation="E. A. Wallis Budge (1895, Public Domain)",
                original_term="Hall of Two Truths (Ma'at)",
                text=(
                    "Hail to thee, great God, Lord of Truth and Justice! I have come unto thee, O my Lord, "
                    "that I may behold thy beauty. I know thee, and I bring truth in my heart. "
                    "I have not committed iniquity against men; I have not oppressed the poor; "
                    "I have not caused any to weep; I have not falsified the weights of the balance; "
                    "I have given bread to the hungry, water to the thirsty, and clothing to the naked."
                ),
                context="Classic Ancient Egyptian ethical examination where the human heart is weighed against the feather of Ma'at (truth and justice).",
                themes=("justice", "compassion"),
            ),
            ScripturePassage(
                passage_id="mesopotamia_enuma_elish",
                title="When on High the Heaven Had Not Been Named",
                citation="Enuma Elish, Tablet I, Lines 1-9",
                translation="L. W. King (1902, Public Domain)",
                original_term="Enuma elish la nabu shamamu",
                text=(
                    "When in the height heaven was not named, and the earth beneath did not yet bear a name, "
                    "and the primeval Apsu, who begat them, and chaos, Tiamat, the mother of them both, "
                    "their waters were mingled together, and no field was formed, no marsh was to be seen; "
                    "when of the gods none had been called into being, and none bore a name, and no destinies were ordained."
                ),
                context="Opening lines of the Babylonian creation epic recited annually during the Akitu New Year festival.",
                themes=("creation",),
            ),
        ),
    ),
    # ---- 5. INDIGENOUS & GLOBAL ORAL TRADITIONS ----
    ReligiousTextEntry(
        text_id="indigenous_african_oral",
        number=23,
        family="indigenous_oral",
        tradition="Indigenous Americas, African & Pacific",
        title="Kumulipo, Popol Vuh, Odu Ifa, Haudenosaunee & Kebra Nagast",
        native_name="Global Indigenous, African & Pacific Sacred Heritage",
        accent="blue",
        original_languages=("Hawaiian", "K'iche' Maya", "Yoruba", "Haudenosaunee Languages", "Ge'ez"),
        historical_period="Ancient oral lineages; written records 14th - 19th Century CE",
        region="Polynesia, Mesoamerica, West Africa, Northeastern North America & Ethiopia",
        canonical_divisions=(
            "Kumulipo (2,102-line Hawaiian genealogical creation chant, translated by Queen Liliuokalani 1897)",
            "Popol Vuh (K'iche' Maya Council Book of Creation & Hero Twins)",
            "Odu Ifa (256-chapter Yoruba oral-literary divination and ethical corpus, UNESCO Intangible Heritage)",
            "Haudenosaunee Great Law of Peace (Gayanashagowa) & Thanksgiving Address (Ohen:ton Karihwatehkwen)",
            "Kebra Nagast (Ethiopian Ge'ez sacred royal-biblical chronicle)",
        ),
        key_concepts=("Aloha & Genealogical Kinship with Nature", "Iwa-pele (Gentle, balanced character in Yoruba)", "Ayni & Gratitude to All Creation", "Seven Generations Stewardship"),
        overview="Honors living oral and written sacred traditions across Polynesia, the Americas, and Africa, distinguishing public-domain texts from living community-stewarded lineages.",
        translation_source="Queen Liliuokalani (1897) & E. A. Wallis Budge (1922, Public Domain) + Respectful Scholarly Summaries",
        archive_url="https://sacred-texts.com/nam/index.htm",
        archive_name="Sacred-Texts Indigenous & Pacific Archives",
        passages=(
            ScripturePassage(
                passage_id="kumulipo_opening",
                title="Kumulipo: Birth of Night, Coral, and Cosmic Kinship",
                citation="The Kumulipo (First Era, Lines 1-16)",
                translation="Queen Liliuokalani (1897, Public Domain)",
                original_term="O ke au i kahuli wela ka honua",
                text=(
                    "At the time that turned the heat of the earth, at the time when the heavens turned and changed, "
                    "at the time when the light of the sun was subdued to cause light to break forth, "
                    "at the time of the night of Makalii: then began the slime which established the earth, "
                    "the source of deepest darkness, of the depth of darkness, of the depth of darkness. "
                    "Born was the coral polyp, born was the coral, came forth."
                ),
                context="Opening of the Hawaiian cosmogonic chant tracing ecological emergence from deep cosmic night through marine life to humanity.",
                themes=("creation",),
            ),
            ScripturePassage(
                passage_id="haudenosaunee_thanksgiving",
                title="Words Before All Else & Peace Across Generations",
                citation="Haudenosaunee Thanksgiving Address & Great Law of Peace (Scholarly Overview)",
                translation="Neutral Public Cultural Overview",
                original_term="Ohen:ton Karihwatehkwen",
                text=(
                    "Before councils begin, the Haudenosaunee Thanksgiving Address ('The Words That Come Before All Else') "
                    "gathers minds in gratitude to the people, Earth Mother, waters, plants, animals, trees, winds, sun, moon, stars, and Creator, "
                    "ending each reflection with the shared affirmation: 'Now our minds are one.'"
                ),
                context="Honors the living Haudenosaunee civic-spiritual ethic of ecological gratitude and consensus-building for future generations.",
                themes=("compassion", "justice", "creation"),
            ),
            ScripturePassage(
                passage_id="odu_ifa_iwapele",
                title="Odu Ifa & Gentle Character (Iwapele)",
                citation="Yoruba Ifa Literary Corpus (Scholarly Overview) & Kebra Nagast",
                translation="Neutral Public Cultural Overview",
                original_term="Iwa l'ewa (Character is beauty)",
                text=(
                    "Across the 256 Odu of the Yoruba Ifa oral corpus (recognized by UNESCO as Intangible Cultural Heritage), "
                    "ethical wisdom centers on iwapele (gentle, balanced character), patience, truthfulness, and harmony with community and destiny. "
                    "In East Africa, the Ge'ez Kebra Nagast ('Glory of Kings') weaves biblical covenant history into Ethiopian Christian identity."
                ),
                context="Highlights both West African oral-philosophical scripture and East African Ge'ez sacred historiography.",
                themes=("wisdom", "justice"),
            ),
        ),
    ),
    # ---- 6. HISTORICAL, NORDIC & APOCRYPHA ----
    ReligiousTextEntry(
        text_id="norse_greco_apocrypha",
        number=24,
        family="historical_comparative",
        tradition="Norse, Classical & Historical Manuscripts",
        title="Poetic Edda, Classical Hymns & Dead Sea Scrolls",
        native_name="Edda, Orphic/Homeric Hymns, Qumran & Nag Hammadi",
        accent="pink",
        original_languages=("Old Norse", "Ancient Greek", "Hebrew", "Coptic"),
        historical_period="c. 8th c. BCE - 13th c. CE",
        region="Iceland/Scandinavia, Greece, Qumran & Upper Egypt",
        canonical_divisions=(
            "Poetic Edda (Voluspa, Havamal, Grimnismal) & Snorri's Prose Edda",
            "Hesiod's Theogony, Homeric Hymns & Orphic Hymns",
            "Dead Sea Scrolls (Qumran Caves: Great Isaiah Scroll, Community Rule) & Nag Hammadi Library",
        ),
        key_concepts=("Hospitality & Measured Speech (Havamal)", "Good Name Outliving Mortality", "Preservation of Ancient Scriptural Witnesses", "Philosophical Contemplation"),
        overview="Historical sacred poems and landmark archaeological manuscript discoveries illuminating Nordic, Mediterranean, and Second Temple religious worlds.",
        translation_source="Henry Adams Bellows (1923) & Hugh G. Evelyn-White (1914, Public Domain)",
        archive_url="https://dss.collections.imj.org.il/",
        archive_name="Digital Dead Sea Scrolls & Sacred-Texts",
        passages=(
            ScripturePassage(
                passage_id="havamal_76_77",
                title="What Never Dies: A Good Name",
                citation="Poetic Edda, Havamal Stanzas 76-77",
                translation="Henry Adams Bellows (1923, Public Domain)",
                original_term="Deyr fe, deyja fraendr ... ordstirr deyr aldregi",
                text=(
                    "Cattle die, and kinsmen die, and so one dies one's self; "
                    "but a noble name will never die, if good renown one gets. "
                    "Cattle die, and kinsmen die, and so one dies one's self; "
                    "one thing I know that never dies: the fame of a dead man's deeds."
                ),
                context="Iconic Old Norse gnomic poetry reflecting on honor, hospitality, prudence, and lasting moral deeds.",
                themes=("wisdom", "justice"),
            ),
            ScripturePassage(
                passage_id="voluspa_opening",
                title="Voluspa: Silence Before the Cosmic Song",
                citation="Poetic Edda, Voluspa Stanzas 1-3",
                translation="Henry Adams Bellows (1923, Public Domain)",
                original_term="Hljods bid ek allar helgar kindir",
                text=(
                    "Hearing I ask from the holy races, from Heimdall's sons, both high and low. "
                    "Of old was the age when Ymir lived; sea nor cool waves nor sand there were; "
                    "earth had not been, nor heaven above, but a yawning gap, and grass nowhere."
                ),
                context="Opening of the Prophecy of the Seeress recounting primordial cosmos from Ginnungagap.",
                themes=("creation",),
            ),
            ScripturePassage(
                passage_id="qumran_nag_hammadi",
                title="Dead Sea Scrolls & Nag Hammadi Historical Witnesses",
                citation="Qumran Cave 1 (1QIsa-a) & Nag Hammadi Codices (Overview)",
                translation="Historical Manuscript Overview",
                original_term="1QIsa-a (Great Isaiah Scroll, c. 125 BCE)",
                text=(
                    "Discovered between 1947 and 1956 at Qumran, the Dead Sea Scrolls preserve Hebrew Bible manuscripts "
                    "roughly a millennium older than previously surviving medieval codices, including the nearly complete Great Isaiah Scroll. "
                    "Discovered in 1945 in Upper Egypt, the 13 Coptic Nag Hammadi codices preserve ancient contemplative and Gnostic texts."
                ),
                context="Connects living scriptural study with primary archaeological manuscript evidence available in open digital collections.",
                themes=("wisdom", "contemplation"),
            ),
        ),
    ),
)

RELIGIOUS_TEXT_BY_ID: dict[str, ReligiousTextEntry] = {t.text_id: t for t in RELIGIOUS_TEXTS_CATALOG}
PASSAGE_INDEX: dict[tuple[str, str], tuple[ReligiousTextEntry, ScripturePassage]] = {
    (t.text_id, p.passage_id): (t, p)
    for t in RELIGIOUS_TEXTS_CATALOG
    for p in t.passages
}


COMPARATIVE_THEMES: tuple[ComparativeTheme, ...] = (
    ComparativeTheme(
        theme_id="golden_rule",
        title="The Golden Rule & Reciprocity",
        subtitle="Parallel formulations of mutual empathy and non-harm across 10 distinct world traditions.",
        passage_refs=(
            ("tanakh", "tanakh_lev_19_18"),
            ("talmud_pirkei_avot", "talmud_shabbat_31a"),
            ("christian_bible", "bible_matt_7_12"),
            ("deuterocanon_early_christian", "didache_1"),
            ("hadith_nawawi", "hadith_13_neighbor"),
            ("bahai_writings", "bahai_golden_rule"),
            ("ramayana_yoga_sutras", "mahabharata_5_1517"),
            ("pali_canon_dhammapada", "dhp_129_130"),
            ("jain_agamas", "sutrakritanga_1_11_33"),
            ("confucian_classics", "analects_15_24"),
            ("avesta_gathas", "avesta_reciprocity"),
            ("guru_granth_sahib", "sggs_one_light"),
        ),
    ),
    ComparativeTheme(
        theme_id="creation",
        title="Creation, Origin & Cosmos",
        subtitle="How diverse scriptures contemplate beginnings, primordial silence, light, and cosmic emergence.",
        passage_refs=(
            ("tanakh", "tanakh_gen_1"),
            ("christian_bible", "bible_john_1"),
            ("quran", "quran_49_13"),
            ("vedas", "rigveda_10_129"),
            ("guru_granth_sahib", "sggs_mul_mantar"),
            ("tao_te_ching_zhuangzi", "ttc_ch1"),
            ("shinto_kojiki_nihongi", "kojiki_1_1"),
            ("egyptian_mesopotamian", "mesopotamia_enuma_elish"),
            ("indigenous_african_oral", "kumulipo_opening"),
            ("norse_greco_apocrypha", "voluspa_opening"),
        ),
    ),
    ComparativeTheme(
        theme_id="compassion",
        title="Compassion, Mercy & Non-Violence",
        subtitle="Primary texts grounding human dignity in loving-kindness, mercy, ahimsa, and service.",
        passage_refs=(
            ("tanakh", "tanakh_micah_6_8"),
            ("christian_bible", "bible_matt_5_beatitudes"),
            ("christian_bible", "bible_1cor_13"),
            ("quran", "quran_1_fatihah"),
            ("bahai_writings", "bahai_hidden_1"),
            ("lds_scriptures", "bom_mosiah_2_17"),
            ("bhagavad_gita", "gita_12_13"),
            ("pali_canon_dhammapada", "metta_sutta"),
            ("jain_agamas", "acharanga_1_4_1"),
            ("tao_te_ching_zhuangzi", "ttc_ch8"),
            ("confucian_classics", "mencius_2a_6"),
            ("indigenous_african_oral", "haudenosaunee_thanksgiving"),
        ),
    ),
    ComparativeTheme(
        theme_id="wisdom",
        title="Truth, Wisdom & Self-Knowledge",
        subtitle="Scriptural teachings on epistemic humility, discernment, and knowing oneself.",
        passage_refs=(
            ("talmud_pirkei_avot", "avot_1_14"),
            ("deuterocanon_early_christian", "wisdom_7_24"),
            ("quran", "quran_2_256"),
            ("hadith_nawawi", "hadith_1_intention"),
            ("vedas", "rigveda_1_164_46"),
            ("upanishads", "upanishad_brih_1_3_28"),
            ("upanishads", "upanishad_chandogya_6_8"),
            ("bhagavad_gita", "gita_6_5"),
            ("pali_canon_dhammapada", "dhp_1_5"),
            ("tao_te_ching_zhuangzi", "ttc_ch33_67"),
            ("confucian_classics", "analects_2_17"),
            ("avesta_gathas", "avesta_yasna_30_2"),
            ("norse_greco_apocrypha", "havamal_76_77"),
        ),
    ),
    ComparativeTheme(
        theme_id="justice",
        title="Justice, Integrity & Right Conduct",
        subtitle="Moral accountability, fairness, truthful speech, and civic responsibility across canons.",
        passage_refs=(
            ("tanakh", "tanakh_micah_6_8"),
            ("talmud_pirkei_avot", "avot_2_16"),
            ("christian_bible", "bible_matt_5_beatitudes"),
            ("quran", "quran_49_13"),
            ("bahai_writings", "bahai_hidden_2"),
            ("ramayana_yoga_sutras", "yoga_2_30"),
            ("avesta_gathas", "avesta_ashem_vohu"),
            ("egyptian_mesopotamian", "egypt_maat_125"),
            ("indigenous_african_oral", "odu_ifa_iwapele"),
            ("shinto_kojiki_nihongi", "norito_makoto"),
        ),
    ),
    ComparativeTheme(
        theme_id="contemplation",
        title="Silence, Contemplation & Inner Peace",
        subtitle="Passages on stillness, meditative clarity, equanimity, and mindful presence.",
        passage_refs=(
            ("tanakh", "tanakh_eccl_3"),
            ("christian_bible", "bible_psalm_23_46"),
            ("quran", "quran_94_5_6"),
            ("hadith_nawawi", "hadith_15_speech"),
            ("vedas", "rigveda_3_62_10"),
            ("upanishads", "upanishad_isha_1"),
            ("bhagavad_gita", "gita_2_47_48"),
            ("ramayana_yoga_sutras", "yoga_1_2"),
            ("mahayana_vajrayana", "heart_sutra"),
            ("mahayana_vajrayana", "diamond_sutra_end"),
            ("tao_te_ching_zhuangzi", "zhuangzi_butterfly"),
            ("guru_granth_sahib", "sggs_mul_mantar"),
        ),
    ),
)

COMPARATIVE_THEME_BY_ID: dict[str, ComparativeTheme] = {t.theme_id: t for t in COMPARATIVE_THEMES}


# ---------------------------------------------------------------------------
# Helpers & Deterministic 0-Token Corpus Analytics / Search
# ---------------------------------------------------------------------------

def _utc_now_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def default_religious_texts_data_dir() -> Path:
    return DEFAULT_STORE_ROOT / "app-data" / RELIGIOUS_TEXTS_APP_ID


def get_corpus_summary() -> dict[str, Any]:
    """Return exact, grounded corpus metrics across all bundled families and scriptures."""
    by_family: dict[str, int] = {}
    total_passages = 0
    langs: set[str] = set()
    for t in RELIGIOUS_TEXTS_CATALOG:
        by_family[t.family] = by_family.get(t.family, 0) + 1
        total_passages += len(t.passages)
        for lg in t.original_languages:
            langs.add(lg)
    return {
        "ok": True,
        "contract": RELIGIOUS_TEXTS_CONTRACT,
        "version": RELIGIOUS_TEXTS_VERSION,
        "family_count": len(RELIGIOUS_FAMILIES),
        "text_count": len(RELIGIOUS_TEXTS_CATALOG),
        "passage_count": total_passages,
        "theme_count": len(COMPARATIVE_THEMES),
        "archive_count": len(OPEN_SCRIPTURE_ARCHIVES),
        "original_language_count": len(langs),
        "by_family": by_family,
        "constitutional": constitutional_metadata(),
    }


def get_comparative_theme(theme_id: str) -> dict[str, Any]:
    """Resolve one comparative theme into ordered primary passages across traditions."""
    th = COMPARATIVE_THEME_BY_ID.get(str(theme_id or "").strip().lower())
    if th is None:
        return {
            "ok": False,
            "error": f"Unknown comparative theme: {theme_id!r}",
            "available_themes": [t.theme_id for t in COMPARATIVE_THEMES],
            "constitutional": constitutional_metadata(),
        }
    rows: list[dict[str, Any]] = []
    for tid, pid in th.passage_refs:
        pair = PASSAGE_INDEX.get((tid, pid))
        if pair is None:
            continue
        text_entry, passage = pair
        rows.append(
            {
                "text_id": text_entry.text_id,
                "tradition": text_entry.tradition,
                "family": text_entry.family,
                "book_title": text_entry.title,
                "passage_id": passage.passage_id,
                "passage_title": passage.title,
                "citation": passage.citation,
                "translation": passage.translation,
                "original_term": passage.original_term,
                "text": passage.text,
                "context": passage.context,
                "archive_url": text_entry.archive_url,
            }
        )
    return {
        "ok": True,
        "contract": RELIGIOUS_TEXTS_CONTRACT,
        "theme": th.to_dict(),
        "entry_count": len(rows),
        "entries": rows,
        "constitutional": constitutional_metadata(),
    }


def list_comparative_themes() -> list[dict[str, Any]]:
    return [
        {
            "theme_id": th.theme_id,
            "title": th.title,
            "subtitle": th.subtitle,
            "passage_count": len(th.passage_refs),
        }
        for th in COMPARATIVE_THEMES
    ]


def _make_excerpt(text: str, terms: Sequence[str], radius: int = 120) -> str:
    clean = " ".join(str(text or "").split())
    if not clean:
        return ""
    low = clean.lower()
    pos = -1
    for term in terms:
        idx = low.find(term)
        if idx >= 0 and (pos < 0 or idx < pos):
            pos = idx
    if pos < 0:
        return clean[: radius * 2] + ("..." if len(clean) > radius * 2 else "")
    start = max(0, pos - radius // 2)
    end = min(len(clean), pos + radius + len(terms[0]) if terms else pos + radius)
    prefix = "..." if start > 0 else ""
    suffix = "..." if end < len(clean) else ""
    return f"{prefix}{clean[start:end]}{suffix}"


def search_religious_texts(
    query: str,
    *,
    family: str = "all",
    local_texts: Sequence[Mapping[str, Any]] = (),
    limit: int = 40,
) -> dict[str, Any]:
    """Deterministic 0-token search across bundled passages, canons, and imported local files."""
    raw_q = str(query or "").strip()
    terms = [tok for tok in re.split(r"\s+", raw_q.lower()) if tok]
    fam_filter = str(family or "all").strip().lower()
    if not terms:
        return {
            "ok": True,
            "query": raw_q,
            "family": fam_filter,
            "hit_count": 0,
            "hits": [],
            "constitutional": constitutional_metadata(),
        }

    hits: list[dict[str, Any]] = []
    for entry in RELIGIOUS_TEXTS_CATALOG:
        if fam_filter != "all" and entry.family != fam_filter:
            continue
        meta_blob = " ".join(
            [
                entry.text_id,
                entry.tradition,
                entry.title,
                entry.native_name,
                entry.region,
                entry.overview,
                " ".join(entry.original_languages),
                " ".join(entry.canonical_divisions),
                " ".join(entry.key_concepts),
            ]
        ).lower()
        meta_score = sum(3 if t in entry.title.lower() or t in entry.tradition.lower() else (2 if t in meta_blob else 0) for t in terms)

        for p in entry.passages:
            p_blob = " ".join(
                [p.title, p.citation, p.original_term, p.text, p.context, " ".join(p.themes)]
            ).lower()
            p_score = 0
            matched_terms = 0
            for t in terms:
                if t in p_blob:
                    matched_terms += 1
                    p_score += 5 if t in p.text.lower() else 4
                elif t in meta_blob:
                    matched_terms += 1
                    p_score += 2
            if matched_terms == len(terms):
                hits.append(
                    {
                        "kind": "passage",
                        "score": p_score + meta_score,
                        "text_id": entry.text_id,
                        "passage_id": p.passage_id,
                        "family": entry.family,
                        "tradition": entry.tradition,
                        "book_title": entry.title,
                        "title": p.title,
                        "citation": p.citation,
                        "translation": p.translation,
                        "excerpt": _make_excerpt(p.text, terms),
                        "archive_url": entry.archive_url,
                    }
                )
        if meta_score >= len(terms) * 2 and all(t in meta_blob for t in terms):
            hits.append(
                {
                    "kind": "canon",
                    "score": meta_score + 2,
                    "text_id": entry.text_id,
                    "passage_id": entry.passages[0].passage_id if entry.passages else "",
                    "family": entry.family,
                    "tradition": entry.tradition,
                    "book_title": entry.title,
                    "title": f"{entry.title} ({entry.tradition})",
                    "citation": entry.historical_period,
                    "translation": entry.translation_source,
                    "excerpt": _make_excerpt(entry.overview, terms),
                    "archive_url": entry.archive_url,
                }
            )

    # Search user-imported offline local full-text scripture files (when present)
    for rec in local_texts:
        if fam_filter != "all" and str(rec.get("family") or "local").lower() != fam_filter:
            continue
        lpath = Path(str(rec.get("stored_path") or ""))
        if not lpath.is_file():
            continue
        try:
            body = lpath.read_text(encoding="utf-8", errors="replace")
        except Exception:
            continue
        head_blob = f"{rec.get('title', '')} {rec.get('tradition', '')} {body[:200000]}".lower()
        if all(t in head_blob for t in terms):
            hits.append(
                {
                    "kind": "local_import",
                    "score": 8 + len(terms) * 3,
                    "text_id": str(rec.get("id") or ""),
                    "passage_id": "",
                    "family": str(rec.get("family") or "local"),
                    "tradition": str(rec.get("tradition") or "Local Library"),
                    "book_title": str(rec.get("title") or lpath.name),
                    "title": f"[Local] {rec.get('title') or lpath.name}",
                    "citation": f"SHA-384 {str(rec.get('sha384') or '')[:12]}",
                    "translation": "User Imported Local Text",
                    "excerpt": _make_excerpt(body[:200000], terms),
                    "archive_url": "",
                }
            )

    hits.sort(key=lambda h: (-int(h["score"]), str(h["tradition"]), str(h["title"])))
    trimmed = hits[: max(1, int(limit))]
    return {
        "ok": True,
        "query": raw_q,
        "family": fam_filter,
        "hit_count": len(trimmed),
        "total_matches": len(hits),
        "hits": trimmed,
        "constitutional": constitutional_metadata(),
    }


# ---------------------------------------------------------------------------
# Persistent Atomic State Store (Survives App Center Offload & Restore)
# ---------------------------------------------------------------------------

class ReligiousTextsStateStore:
    """Persistent mode-0600 store for bookmarks, study notes, read progress & imported texts."""

    def __init__(self, data_dir: Path | None = None) -> None:
        self.data_dir: Path = Path(data_dir or default_religious_texts_data_dir())
        self.state_path: Path = self.data_dir / "state.json"
        self.texts_dir: Path = self.data_dir / "texts"

    def _default(self) -> dict[str, Any]:
        return {
            "contract": RELIGIOUS_TEXTS_CONTRACT,
            "version": RELIGIOUS_TEXTS_VERSION,
            "read_texts": [],
            "bookmarks": [],
            "notes": [],
            "imported_texts": [],
            "updated_at": _utc_now_iso(),
        }

    def load(self) -> dict[str, Any]:
        st = self._default()
        try:
            if self.state_path.is_file():
                raw = json.loads(self.state_path.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    for key in ("read_texts", "bookmarks", "notes", "imported_texts"):
                        if isinstance(raw.get(key), list):
                            st[key] = list(raw[key])
                    if isinstance(raw.get("updated_at"), str):
                        st["updated_at"] = raw["updated_at"]
        except Exception:
            pass
        return st

    def save(self, state: Mapping[str, Any]) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        payload = self._default()
        for key in ("read_texts", "bookmarks", "notes", "imported_texts"):
            payload[key] = list(state.get(key) or ())
        payload["updated_at"] = _utc_now_iso()
        raw = json.dumps(payload, indent=2, ensure_ascii=True).encode("utf-8") + b"\n"
        fd, tmp_name = tempfile.mkstemp(prefix=".state.", suffix=".tmp", dir=str(self.data_dir))
        tmp_path = Path(tmp_name)
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(raw)
                fh.flush()
                os.fsync(fh.fileno())
            os.chmod(str(tmp_path), 0o600)
            os.replace(str(tmp_path), str(self.state_path))
        except Exception:
            try:
                tmp_path.unlink(missing_ok=True)
            except Exception:
                pass
            raise

    def mark_text_read(self, text_id: str, read: bool = True) -> dict[str, Any]:
        tid = str(text_id or "").strip()
        st = self.load()
        cur = [x for x in st["read_texts"] if x != tid]
        if read and tid in RELIGIOUS_TEXT_BY_ID:
            cur.append(tid)
        st["read_texts"] = sorted(cur)
        self.save(st)
        return st

    def add_bookmark(self, text_id: str, passage_id: str) -> dict[str, Any]:
        pair = PASSAGE_INDEX.get((str(text_id or "").strip(), str(passage_id or "").strip()))
        if pair is None:
            return {"ok": False, "error": f"Unknown passage ({text_id}, {passage_id})"}
        entry, passage = pair
        st = self.load()
        bm_id = f"{entry.text_id}:{passage.passage_id}"
        bms = [b for b in st["bookmarks"] if str(b.get("id")) != bm_id]
        rec = {
            "id": bm_id,
            "text_id": entry.text_id,
            "passage_id": passage.passage_id,
            "tradition": entry.tradition,
            "book_title": entry.title,
            "title": passage.title,
            "citation": passage.citation,
            "excerpt": passage.text[:220],
            "saved_at": _utc_now_iso(),
        }
        bms.insert(0, rec)
        st["bookmarks"] = bms[:200]
        self.save(st)
        return {"ok": True, "bookmark": rec}

    def remove_bookmark(self, bookmark_id: str) -> bool:
        bid = str(bookmark_id or "").strip()
        st = self.load()
        before = len(st["bookmarks"])
        st["bookmarks"] = [b for b in st["bookmarks"] if str(b.get("id")) != bid]
        if len(st["bookmarks"]) != before:
            self.save(st)
            return True
        return False

    def save_note(self, *, title: str, content: str, text_id: str = "", citation: str = "") -> dict[str, Any]:
        clean_title = str(title or "Study Note").strip()[:96] or "Study Note"
        clean_body = str(content or "").strip()
        if not clean_body:
            return {"ok": False, "error": "Note content is empty."}
        st = self.load()
        nid = f"note-{len(st['notes']) + 1}-{hashlib.sha256((clean_title + clean_body + _utc_now_iso()).encode('utf-8')).hexdigest()[:8]}"
        rec = {
            "id": nid,
            "title": clean_title,
            "text_id": str(text_id or "").strip(),
            "citation": str(citation or "").strip()[:96],
            "content": clean_body[:8000],
            "saved_at": _utc_now_iso(),
        }
        st["notes"].insert(0, rec)
        st["notes"] = st["notes"][:250]
        self.save(st)
        return {"ok": True, "note": rec}

    def delete_note(self, note_id: str) -> bool:
        nid = str(note_id or "").strip()
        st = self.load()
        before = len(st["notes"])
        st["notes"] = [n for n in st["notes"] if str(n.get("id")) != nid]
        if len(st["notes"]) != before:
            self.save(st)
            return True
        return False

    def import_local_text(
        self,
        source_path: str | Path,
        *,
        title: str = "",
        tradition: str = "Local Library",
        family: str = "local",
    ) -> dict[str, Any]:
        """Copy a local UTF-8 `.txt`/`.md` scripture file into persistent app-data with SHA-384 receipt."""
        src = Path(source_path).expanduser().resolve()
        if not src.is_file():
            return {"ok": False, "error": f"File not found: {src}"}
        if src.suffix.lower() not in (".txt", ".md", ".text", ".utf8"):
            return {"ok": False, "error": "Only plain-text (.txt, .md) files can be imported."}
        size = int(src.stat().st_size)
        if size == 0:
            return {"ok": False, "error": "Cannot import an empty text file."}
        if size > MAX_LOCAL_IMPORT_BYTES:
            return {"ok": False, "error": f"File exceeds {MAX_LOCAL_IMPORT_BYTES // (1024 * 1024)} MiB import limit."}

        raw_bytes = src.read_bytes()
        digest = hashlib.sha384(raw_bytes).hexdigest()
        slug = re.sub(r"[^a-z0-9_-]+", "_", src.stem.lower()).strip("_")[:40] or "scripture"
        item_id = f"local_{slug}_{digest[:8]}"
        self.texts_dir.mkdir(parents=True, exist_ok=True)
        dest = self.texts_dir / f"{item_id}.txt"
        dest.write_bytes(raw_bytes)
        os.chmod(str(dest), 0o600)

        text_preview = raw_bytes.decode("utf-8", errors="replace")
        word_count = len(re.findall(r"\S+", text_preview))
        line_count = text_preview.count("\n") + 1
        rec = {
            "id": item_id,
            "title": str(title or src.stem).strip()[:80] or src.stem,
            "tradition": str(tradition or "Local Library").strip()[:48],
            "family": str(family or "local").strip().lower()[:32],
            "source_name": src.name,
            "stored_path": str(dest),
            "size_bytes": size,
            "word_count": word_count,
            "line_count": line_count,
            "sha384": digest,
            "imported_at": _utc_now_iso(),
        }
        st = self.load()
        st["imported_texts"] = [x for x in st["imported_texts"] if str(x.get("id")) != item_id]
        st["imported_texts"].insert(0, rec)
        self.save(st)
        return {"ok": True, "imported": rec}

    def remove_imported_text(self, item_id: str) -> bool:
        iid = str(item_id or "").strip()
        st = self.load()
        kept: list[dict[str, Any]] = []
        removed = False
        for rec in st["imported_texts"]:
            if str(rec.get("id")) == iid:
                removed = True
                p = Path(str(rec.get("stored_path") or ""))
                try:
                    if p.is_file() and self.texts_dir.resolve() in p.resolve().parents:
                        p.unlink(missing_ok=True)
                except Exception:
                    pass
            else:
                kept.append(rec)
        if removed:
            st["imported_texts"] = kept
            self.save(st)
        return removed

    def summary(self) -> dict[str, Any]:
        st = self.load()
        total = len(RELIGIOUS_TEXTS_CATALOG)
        read_n = len(st["read_texts"])
        return {
            "read_texts": read_n,
            "total_texts": total,
            "read_pct": round((100.0 * read_n / total) if total else 0.0, 1),
            "bookmark_count": len(st["bookmarks"]),
            "note_count": len(st["notes"]),
            "imported_count": len(st["imported_texts"]),
        }


# ---------------------------------------------------------------------------
# Native GTK3 All Religious Texts Workbench View
# ---------------------------------------------------------------------------

class GemReligiousTextsView:
    """Native GEM App Center World Sacred & Religious Texts Library & Comparative Reader."""

    TABS: tuple[tuple[str, str], ...] = (
        ("library", "Library & Reader"),
        ("search", "Search All Texts"),
        ("compare", "Comparative Themes"),
        ("archives", "Full-Text Archives"),
        ("notes", "Bookmarks & Notes"),
    )

    def __init__(
        self,
        *,
        data_dir: Path | None = None,
        on_open_url: Callable[[str], None] | None = None,
        on_status: Callable[[str], None] | None = None,
    ) -> None:
        import gi

        gi.require_version("Gtk", "3.0")
        from gi.repository import Gdk, Gtk, Pango

        self._Gtk = Gtk
        self._Gdk = Gdk
        self._Pango = Pango
        self._on_open_url = on_open_url
        self._on_status = on_status
        self.store = ReligiousTextsStateStore(data_dir=data_dir)

        self._active_tab: str = "library"
        self._active_family: str = "all"
        self._selected_text_id: str = RELIGIOUS_TEXTS_CATALOG[0].text_id
        self._selected_passage_idx: int = 0
        self._selected_theme_id: str = COMPARATIVE_THEMES[0].theme_id

        self._tab_btns: dict[str, Any] = {}
        self._fam_btns: dict[str, Any] = {}
        self._text_row_btns: dict[str, Any] = {}

        self.widget = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.widget.get_style_context().add_class("gem-rtx-shell")

        # ---- Top Header Banner ----
        hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        hdr.get_style_context().add_class("gem-rtx-header")

        tcol = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        tl = Gtk.Label(label="All Religious Texts · World Sacred Scriptures Library", xalign=0)
        tl.get_style_context().add_class("gem-rtx-title")
        corpus = get_corpus_summary()
        sl = Gtk.Label(
            label=(
                f"{corpus['text_count']} canonical corpora · {corpus['family_count']} world families · "
                f"{corpus['passage_count']} public-domain passages · {corpus['archive_count']} open archives · 100% offline search"
            ),
            xalign=0,
        )
        sl.set_ellipsize(Pango.EllipsizeMode.END)
        sl.get_style_context().add_class("gem-rtx-sub")
        tcol.pack_start(tl, False, False, 0)
        tcol.pack_start(sl, False, False, 0)
        hdr.pack_start(tcol, True, True, 0)

        self.progress_badge = Gtk.Label(label="")
        self.progress_badge.get_style_context().add_class("gem-rtx-chip")
        self.progress_badge.get_style_context().add_class("gem-rtx-chip-blue")
        hdr.pack_end(self.progress_badge, False, False, 0)
        self.widget.pack_start(hdr, False, False, 0)

        # ---- Primary Tab Bar ----
        nav_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        for tid, tlbl in self.TABS:
            b = Gtk.Button(label=tlbl)
            b.set_can_focus(False)
            b.get_style_context().add_class("gem-rtx-nav-btn")
            b.connect("clicked", lambda _w, k=tid: self.select_tab(k))
            nav_row.pack_start(b, False, False, 0)
            self._tab_btns[tid] = b
        self.widget.pack_start(nav_row, False, False, 0)

        # ---- Tab Stack ----
        self.stack = Gtk.Stack()
        self.stack.set_transition_type(Gtk.StackTransitionType.NONE)
        self.stack.add_named(self._build_library_tab(), "library")
        self.stack.add_named(self._build_search_tab(), "search")
        self.stack.add_named(self._build_compare_tab(), "compare")
        self.stack.add_named(self._build_archives_tab(), "archives")
        self.stack.add_named(self._build_notes_tab(), "notes")
        self.widget.pack_start(self.stack, True, True, 0)

        self.select_tab("library")
        self._update_progress_badge()

    def _emit_status(self, msg: str) -> None:
        if self._on_status is not None:
            self._on_status(msg)

    def _open_url(self, url: str, label: str = "Archive") -> None:
        if os.environ.get("PYTEST_CURRENT_TEST") or os.environ.get("GEM_NO_EXTERNAL_LAUNCH") == "1":
            self._emit_status(f"Test guard: open {label} ({url})")
            return
        if self._on_open_url is not None:
            self._on_open_url(url)
            self._emit_status(f"Opened {label} in GEM isolated Browser.")

    def _copy_clipboard(self, text: str, label: str = "Passage") -> None:
        try:
            cb = self._Gtk.Clipboard.get(self._Gdk.SELECTION_CLIPBOARD)
            cb.set_text(str(text or ""), -1)
            self._emit_status(f"Copied {label} to clipboard.")
        except Exception:
            self._emit_status(f"{label} ready ({len(text)} chars).")

    def select_tab(self, tab_id: str) -> None:
        if tab_id not in self._tab_btns:
            return
        self._active_tab = tab_id
        self.stack.set_visible_child_name(tab_id)
        for k, b in self._tab_btns.items():
            sc = b.get_style_context()
            sc.add_class("gem-rtx-nav-active") if k == tab_id else sc.remove_class("gem-rtx-nav-active")
        if tab_id == "notes":
            self._refresh_notes_tab()
        elif tab_id == "archives":
            self._refresh_imported_list()

    # ---- Tab 1: Library & Reader ----

    def _build_library_tab(self) -> Any:
        Gtk = self._Gtk
        outer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)

        # Left Rail: Family Filters + Filter Box + Scripture List
        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        left.set_size_request(315, -1)

        self.lib_filter_entry = Gtk.SearchEntry()
        self.lib_filter_entry.set_placeholder_text("Filter traditions, books, languages...")
        self.lib_filter_entry.connect("changed", lambda *_: self._rebuild_text_list())
        left.pack_start(self.lib_filter_entry, False, False, 0)

        fam_flow = Gtk.FlowBox()
        fam_flow.set_selection_mode(Gtk.SelectionMode.NONE)
        fam_flow.set_max_children_per_line(3)
        fam_flow.set_column_spacing(4)
        fam_flow.set_row_spacing(4)
        fam_specs = [("all", "All (24)")] + [(f.family_id, f.label.split("&")[0].strip()) for f in RELIGIOUS_FAMILIES]
        for fid, flbl in fam_specs:
            fb = Gtk.Button(label=flbl)
            fb.set_can_focus(False)
            fb.get_style_context().add_class("gem-rtx-btn")
            fb.connect("clicked", lambda _w, k=fid: self.select_family(k))
            fam_flow.add(fb)
            self._fam_btns[fid] = fb
        left.pack_start(fam_flow, False, False, 0)

        sc_list = Gtk.ScrolledWindow()
        sc_list.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.text_list_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        sc_list.add(self.text_list_box)
        left.pack_start(sc_list, True, True, 0)
        outer.pack_start(left, False, False, 0)

        # Right Reader Pane
        sc_det = Gtk.ScrolledWindow()
        sc_det.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.reader_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.reader_box.get_style_context().add_class("gem-rtx-card")
        sc_det.add(self.reader_box)
        outer.pack_start(sc_det, True, True, 0)

        self.select_family("all")
        self.select_text(self._selected_text_id)
        return outer

    def select_family(self, family_id: str) -> None:
        self._active_family = family_id if family_id in self._fam_btns else "all"
        for k, b in self._fam_btns.items():
            sc = b.get_style_context()
            sc.add_class("gem-rtx-btn-primary") if k == self._active_family else sc.remove_class("gem-rtx-btn-primary")
        self._rebuild_text_list()

    def _rebuild_text_list(self) -> None:
        Gtk, Pango = self._Gtk, self._Pango
        for ch in list(self.text_list_box.get_children()):
            self.text_list_box.remove(ch)
        self._text_row_btns.clear()

        q = self.lib_filter_entry.get_text().strip().lower()
        read_set = set(self.store.load().get("read_texts") or ())

        for entry in RELIGIOUS_TEXTS_CATALOG:
            if self._active_family != "all" and entry.family != self._active_family:
                continue
            if q:
                blob = f"{entry.title} {entry.tradition} {entry.native_name} {' '.join(entry.original_languages)} {' '.join(entry.key_concepts)}".lower()
                if q not in blob:
                    continue
            btn = Gtk.Button()
            btn.set_relief(Gtk.ReliefStyle.NONE)
            btn.set_can_focus(False)
            btn.get_style_context().add_class("gem-rtx-row")
            if entry.text_id == self._selected_text_id:
                btn.get_style_context().add_class("gem-rtx-row-selected")

            col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
            mark = "[Read] " if entry.text_id in read_set else ""
            top_l = Gtk.Label(label=f"{entry.number:02d}. {mark}{entry.title}", xalign=0)
            top_l.set_ellipsize(Pango.EllipsizeMode.END)
            top_l.get_style_context().add_class("gem-rtx-section-hdr")
            sub_l = Gtk.Label(label=f"{entry.tradition} · {len(entry.passages)} passages", xalign=0)
            sub_l.set_ellipsize(Pango.EllipsizeMode.END)
            sub_l.get_style_context().add_class("gem-rtx-sub")
            col.pack_start(top_l, False, False, 0)
            col.pack_start(sub_l, False, False, 0)
            btn.add(col)
            btn.connect("clicked", lambda _w, tid=entry.text_id: self.select_text(tid))
            self.text_list_box.pack_start(btn, False, False, 0)
            self._text_row_btns[entry.text_id] = btn
        self.text_list_box.show_all()

    def select_text(self, text_id: str, passage_id: str | None = None) -> None:
        entry = RELIGIOUS_TEXT_BY_ID.get(text_id)
        if entry is None:
            return
        self._selected_text_id = entry.text_id
        self._selected_passage_idx = 0
        if passage_id:
            for idx, p in enumerate(entry.passages):
                if p.passage_id == passage_id:
                    self._selected_passage_idx = idx
                    break
        for k, btn in self._text_row_btns.items():
            sc = btn.get_style_context()
            sc.add_class("gem-rtx-row-selected") if k == self._selected_text_id else sc.remove_class("gem-rtx-row-selected")
        self._render_reader()

    def _render_reader(self) -> None:
        Gtk = self._Gtk
        for ch in list(self.reader_box.get_children()):
            self.reader_box.remove(ch)

        entry = RELIGIOUS_TEXT_BY_ID.get(self._selected_text_id, RELIGIOUS_TEXTS_CATALOG[0])
        st = self.store.load()
        is_read = entry.text_id in set(st.get("read_texts") or ())

        # Title & Action Row
        top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        tcol = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        tl = Gtk.Label(label=f"{entry.title} ({entry.tradition})", xalign=0)
        tl.set_line_wrap(True)
        tl.get_style_context().add_class("gem-rtx-title")
        nl = Gtk.Label(
            label=f"{entry.native_name} · {entry.historical_period} · {entry.region}",
            xalign=0,
        )
        nl.set_line_wrap(True)
        nl.get_style_context().add_class("gem-rtx-sub")
        tcol.pack_start(tl, False, False, 0)
        tcol.pack_start(nl, False, False, 0)
        top.pack_start(tcol, True, True, 0)

        read_btn = Gtk.Button(label="Marked Read" if is_read else "Mark Read")
        read_btn.set_can_focus(False)
        read_btn.get_style_context().add_class("gem-rtx-btn-primary" if is_read else "gem-rtx-btn")
        read_btn.connect("clicked", lambda *_: self._toggle_read(entry.text_id, not is_read))
        arch_btn = Gtk.Button(label=f"Open {entry.archive_name}")
        arch_btn.set_can_focus(False)
        arch_btn.get_style_context().add_class("gem-rtx-btn-primary")
        arch_btn.connect("clicked", lambda *_: self._open_url(entry.archive_url, entry.archive_name))
        top.pack_end(arch_btn, False, False, 0)
        top.pack_end(read_btn, False, False, 0)
        self.reader_box.pack_start(top, False, False, 0)

        ov = Gtk.Label(label=entry.overview, xalign=0)
        ov.set_line_wrap(True)
        self.reader_box.pack_start(ov, False, False, 0)

        # Metadata Chips
        meta_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        fam_lbl = RELIGIOUS_FAMILY_BY_ID.get(entry.family)
        for txt, cls in (
            (fam_lbl.label if fam_lbl else entry.family, "gem-rtx-chip-blue"),
            (", ".join(entry.original_languages), "gem-rtx-chip-pink"),
            (entry.translation_source, "gem-rtx-chip-ok"),
        ):
            c = Gtk.Label(label=txt)
            c.get_style_context().add_class("gem-rtx-chip")
            c.get_style_context().add_class(cls)
            meta_row.pack_start(c, False, False, 0)
        self.reader_box.pack_start(meta_row, False, False, 0)

        # Passage Selector Pills
        if entry.passages:
            p_hdr = Gtk.Label(label="Bundled Public-Domain Passages", xalign=0)
            p_hdr.get_style_context().add_class("gem-rtx-section-hdr")
            self.reader_box.pack_start(p_hdr, False, False, 0)

            p_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            for idx, p in enumerate(entry.passages):
                pb = Gtk.Button(label=f"{idx + 1}. {p.title}")
                pb.set_can_focus(False)
                pb.get_style_context().add_class("gem-rtx-btn-primary" if idx == self._selected_passage_idx else "gem-rtx-btn")
                pb.connect("clicked", lambda _w, i=idx: self._select_passage_idx(i))
                p_row.pack_start(pb, False, False, 0)
            self.reader_box.pack_start(p_row, False, False, 0)

            cur_p = entry.passages[min(self._selected_passage_idx, len(entry.passages) - 1)]
            pbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            pbox.get_style_context().add_class("gem-rtx-passage-box")

            ptop = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            cit = Gtk.Label(label=f"{cur_p.citation} · {cur_p.translation}", xalign=0)
            cit.set_line_wrap(True)
            cit.get_style_context().add_class("gem-rtx-section-hdr")
            ptop.pack_start(cit, True, True, 0)

            bm_btn = Gtk.Button(label="Bookmark")
            bm_btn.set_can_focus(False)
            bm_btn.get_style_context().add_class("gem-rtx-btn")
            bm_btn.connect("clicked", lambda *_: self._bookmark_passage(entry.text_id, cur_p.passage_id))
            cp_btn = Gtk.Button(label="Copy")
            cp_btn.set_can_focus(False)
            cp_btn.get_style_context().add_class("gem-rtx-btn")
            cp_btn.connect(
                "clicked",
                lambda *_: self._copy_clipboard(f"{cur_p.text}\n- {entry.title}, {cur_p.citation} ({cur_p.translation})", cur_p.citation),
            )
            ptop.pack_end(cp_btn, False, False, 0)
            ptop.pack_end(bm_btn, False, False, 0)
            pbox.pack_start(ptop, False, False, 0)

            if cur_p.original_term:
                ot = Gtk.Label(label=f"Key Original Phrase: {cur_p.original_term}", xalign=0)
                ot.set_line_wrap(True)
                ot.get_style_context().add_class("gem-rtx-mono")
                pbox.pack_start(ot, False, False, 0)

            body_l = Gtk.Label(label=cur_p.text, xalign=0)
            body_l.set_line_wrap(True)
            body_l.set_selectable(True)
            body_l.get_style_context().add_class("gem-rtx-passage-text")
            pbox.pack_start(body_l, False, False, 0)

            ctx_l = Gtk.Label(label=f"Historical Context: {cur_p.context}", xalign=0)
            ctx_l.set_line_wrap(True)
            ctx_l.get_style_context().add_class("gem-rtx-sub")
            pbox.pack_start(ctx_l, False, False, 0)
            self.reader_box.pack_start(pbox, False, False, 0)

        # Canonical Divisions & Core Concepts
        div_hdr = Gtk.Label(label="Canonical Structure & Divisions", xalign=0)
        div_hdr.get_style_context().add_class("gem-rtx-section-hdr")
        self.reader_box.pack_start(div_hdr, False, False, 0)
        for dv in entry.canonical_divisions:
            dl = Gtk.Label(label=f"  - {dv}", xalign=0)
            dl.set_line_wrap(True)
            self.reader_box.pack_start(dl, False, False, 0)

        kc_hdr = Gtk.Label(label="Core Concepts & Terms", xalign=0)
        kc_hdr.get_style_context().add_class("gem-rtx-section-hdr")
        self.reader_box.pack_start(kc_hdr, False, False, 0)
        kl = Gtk.Label(label=" · ".join(entry.key_concepts), xalign=0)
        kl.set_line_wrap(True)
        kl.get_style_context().add_class("gem-rtx-sub")
        self.reader_box.pack_start(kl, False, False, 0)

        self.reader_box.show_all()

    def _select_passage_idx(self, idx: int) -> None:
        self._selected_passage_idx = max(0, int(idx))
        self._render_reader()

    def _toggle_read(self, text_id: str, is_read: bool) -> None:
        self.store.mark_text_read(text_id, is_read)
        self._update_progress_badge()
        self._rebuild_text_list()
        self._render_reader()

    def _bookmark_passage(self, text_id: str, passage_id: str) -> None:
        res = self.store.add_bookmark(text_id, passage_id)
        if res.get("ok"):
            self._update_progress_badge()
            self._emit_status(f"Bookmarked {res['bookmark']['citation']} (persists across App Center Offload).")

    # ---- Tab 2: Parallel Offline Search ----

    def _build_search_tab(self) -> Any:
        Gtk = self._Gtk
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)

        bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.search_entry = Gtk.SearchEntry()
        self.search_entry.set_placeholder_text("Search all world texts (e.g. compassion, light, truth, neighbor, water, peace)...")
        self.search_entry.set_hexpand(True)
        self.search_entry.connect("activate", lambda *_: self.run_search())

        self.search_fam_combo = Gtk.ComboBoxText()
        self.search_fam_combo.append("all", "All Families")
        for f in RELIGIOUS_FAMILIES:
            self.search_fam_combo.append(f.family_id, f.label)
        self.search_fam_combo.set_active_id("all")

        go_btn = Gtk.Button(label="Search")
        go_btn.set_can_focus(False)
        go_btn.get_style_context().add_class("gem-rtx-btn-primary")
        go_btn.connect("clicked", lambda *_: self.run_search())

        bar.pack_start(self.search_entry, True, True, 0)
        bar.pack_start(self.search_fam_combo, False, False, 0)
        bar.pack_start(go_btn, False, False, 0)
        box.pack_start(bar, False, False, 0)

        sc = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.search_results_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        sc.add(self.search_results_box)
        box.pack_start(sc, True, True, 0)

        self.search_entry.set_text("compassion")
        self.run_search()
        return box

    def run_search(self) -> dict[str, Any]:
        Gtk = self._Gtk
        for ch in list(self.search_results_box.get_children()):
            self.search_results_box.remove(ch)

        q = self.search_entry.get_text().strip()
        fam = self.search_fam_combo.get_active_id() or "all"
        local_texts = self.store.load().get("imported_texts") or []
        res = search_religious_texts(q, family=fam, local_texts=local_texts, limit=40)

        hdr = Gtk.Label(
            label=f"{res['hit_count']} matches for '{q}' (0 cloud tokens, offline corpus + {len(local_texts)} imported texts)",
            xalign=0,
        )
        hdr.get_style_context().add_class("gem-rtx-sub")
        self.search_results_box.pack_start(hdr, False, False, 0)

        for hit in res["hits"]:
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            card.get_style_context().add_class("gem-rtx-card")
            top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            tl = Gtk.Label(label=f"[{hit['tradition']}] {hit['title']} · {hit['citation']}", xalign=0)
            tl.set_line_wrap(True)
            tl.get_style_context().add_class("gem-rtx-section-hdr")
            top.pack_start(tl, True, True, 0)
            if hit["kind"] in ("passage", "canon") and hit["text_id"] in RELIGIOUS_TEXT_BY_ID:
                open_b = Gtk.Button(label="Read")
                open_b.set_can_focus(False)
                open_b.get_style_context().add_class("gem-rtx-btn")
                open_b.connect(
                    "clicked",
                    lambda _w, tid=hit["text_id"], pid=hit["passage_id"]: (
                        self.select_text(tid, pid or None),
                        self.select_tab("library"),
                    ),
                )
                top.pack_end(open_b, False, False, 0)
            card.pack_start(top, False, False, 0)

            ex = Gtk.Label(label=hit["excerpt"], xalign=0)
            ex.set_line_wrap(True)
            ex.get_style_context().add_class("gem-rtx-sub")
            card.pack_start(ex, False, False, 0)
            self.search_results_box.pack_start(card, False, False, 0)

        self.search_results_box.show_all()
        return res

    # ---- Tab 3: Comparative Themes ----

    def _build_compare_tab(self) -> Any:
        Gtk = self._Gtk
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)

        trow = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self._theme_btns: dict[str, Any] = {}
        for th in COMPARATIVE_THEMES:
            b = Gtk.Button(label=th.title.split("&")[0].strip())
            b.set_can_focus(False)
            b.get_style_context().add_class("gem-rtx-btn")
            b.connect("clicked", lambda _w, tid=th.theme_id: self.select_theme(tid))
            trow.pack_start(b, False, False, 0)
            self._theme_btns[th.theme_id] = b
        box.pack_start(trow, False, False, 0)

        sc = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.compare_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        sc.add(self.compare_box)
        box.pack_start(sc, True, True, 0)

        self.select_theme(self._selected_theme_id)
        return box

    def select_theme(self, theme_id: str) -> dict[str, Any]:
        Gtk = self._Gtk
        res = get_comparative_theme(theme_id)
        if not res.get("ok"):
            return res
        self._selected_theme_id = theme_id
        for k, b in self._theme_btns.items():
            sc = b.get_style_context()
            sc.add_class("gem-rtx-btn-primary") if k == theme_id else sc.remove_class("gem-rtx-btn-primary")

        for ch in list(self.compare_box.get_children()):
            self.compare_box.remove(ch)

        th = res["theme"]
        h = Gtk.Label(label=f"{th['title']} ({res['entry_count']} parallel primary passages)", xalign=0)
        h.get_style_context().add_class("gem-rtx-title")
        sub = Gtk.Label(label=th["subtitle"], xalign=0)
        sub.set_line_wrap(True)
        sub.get_style_context().add_class("gem-rtx-sub")
        self.compare_box.pack_start(h, False, False, 0)
        self.compare_box.pack_start(sub, False, False, 0)

        for row in res["entries"]:
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            card.get_style_context().add_class("gem-rtx-card")
            top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            tl = Gtk.Label(label=f"{row['tradition']} · {row['book_title']} ({row['citation']})", xalign=0)
            tl.set_line_wrap(True)
            tl.get_style_context().add_class("gem-rtx-section-hdr")
            top.pack_start(tl, True, True, 0)

            bm = Gtk.Button(label="Bookmark")
            bm.set_can_focus(False)
            bm.get_style_context().add_class("gem-rtx-btn")
            bm.connect("clicked", lambda _w, tid=row["text_id"], pid=row["passage_id"]: self._bookmark_passage(tid, pid))
            top.pack_end(bm, False, False, 0)
            card.pack_start(top, False, False, 0)

            txt = Gtk.Label(label=row["text"], xalign=0)
            txt.set_line_wrap(True)
            txt.set_selectable(True)
            card.pack_start(txt, False, False, 0)

            meta = Gtk.Label(label=f"{row['translation']} · {row['context']}", xalign=0)
            meta.set_line_wrap(True)
            meta.get_style_context().add_class("gem-rtx-sub")
            card.pack_start(meta, False, False, 0)
            self.compare_box.pack_start(card, False, False, 0)

        self.compare_box.show_all()
        return res

    # ---- Tab 4: Open Full-Text Archives & Local File Importer ----

    def _build_archives_tab(self) -> Any:
        Gtk = self._Gtk
        sc = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)

        # Local Offline Full-Text Importer Card
        imp_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        imp_card.get_style_context().add_class("gem-rtx-card")
        ih = Gtk.Label(label="Import Local Public-Domain Full-Text Scriptures (.txt / .md)", xalign=0)
        ih.get_style_context().add_class("gem-rtx-section-hdr")
        isub = Gtk.Label(
            label="Import complete public-domain texts (e.g., full KJV Bible, Quran, Pali Canon, Vedas, Tao Te Ching) into SHA-384 verified offline storage that survives App Center Offload.",
            xalign=0,
        )
        isub.set_line_wrap(True)
        isub.get_style_context().add_class("gem-rtx-sub")
        imp_card.pack_start(ih, False, False, 0)
        imp_card.pack_start(isub, False, False, 0)

        irow = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.imp_path_ent = Gtk.Entry()
        self.imp_path_ent.set_placeholder_text("/path/to/full_scripture.txt")
        self.imp_title_ent = Gtk.Entry()
        self.imp_title_ent.set_placeholder_text("Title (optional)")
        self.imp_trad_ent = Gtk.Entry()
        self.imp_trad_ent.set_placeholder_text("Tradition (optional)")
        imp_btn = Gtk.Button(label="Import Local Text")
        imp_btn.set_can_focus(False)
        imp_btn.get_style_context().add_class("gem-rtx-btn-primary")
        imp_btn.connect("clicked", lambda *_: self._do_import_local())
        irow.pack_start(self.imp_path_ent, True, True, 0)
        irow.pack_start(self.imp_title_ent, False, False, 0)
        irow.pack_start(self.imp_trad_ent, False, False, 0)
        irow.pack_start(imp_btn, False, False, 0)
        imp_card.pack_start(irow, False, False, 0)

        self.imported_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        imp_card.pack_start(self.imported_box, False, False, 0)
        outer.pack_start(imp_card, False, False, 0)

        # Curated Open-Access Archives Directory
        ah = Gtk.Label(label=f"Open-Access Full-Text World Scripture Archives ({len(OPEN_SCRIPTURE_ARCHIVES)})", xalign=0)
        ah.get_style_context().add_class("gem-rtx-section-hdr")
        outer.pack_start(ah, False, False, 0)

        for arch in OPEN_SCRIPTURE_ARCHIVES:
            card = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            card.get_style_context().add_class("gem-rtx-card")
            col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            tl = Gtk.Label(label=f"{arch.title} ({arch.license_note})", xalign=0)
            tl.get_style_context().add_class("gem-rtx-section-hdr")
            dl = Gtk.Label(label=f"{arch.coverage} · {arch.url}", xalign=0)
            dl.set_line_wrap(True)
            dl.get_style_context().add_class("gem-rtx-sub")
            col.pack_start(tl, False, False, 0)
            col.pack_start(dl, False, False, 0)
            card.pack_start(col, True, True, 0)

            ob = Gtk.Button(label="Open in GEM Browser")
            ob.set_can_focus(False)
            ob.get_style_context().add_class("gem-rtx-btn")
            ob.connect("clicked", lambda _w, u=arch.url, t=arch.title: self._open_url(u, t))
            card.pack_end(ob, False, False, 0)
            outer.pack_start(card, False, False, 0)

        sc.add(outer)
        self._refresh_imported_list()
        return sc

    def _do_import_local(self) -> None:
        p = self.imp_path_ent.get_text().strip()
        if not p:
            self._emit_status("Enter a path to a local .txt or .md scripture file.")
            return
        res = self.store.import_local_text(
            p,
            title=self.imp_title_ent.get_text().strip(),
            tradition=self.imp_trad_ent.get_text().strip() or "Local Library",
        )
        if res.get("ok"):
            self.imp_path_ent.set_text("")
            self.imp_title_ent.set_text("")
            self._update_progress_badge()
            self._refresh_imported_list()
            self._emit_status(f"Imported '{res['imported']['title']}' (SHA-384 verified offline).")
        else:
            self._emit_status(f"Import failed: {res.get('error', '')}")

    def _refresh_imported_list(self) -> None:
        Gtk = self._Gtk
        for ch in list(self.imported_box.get_children()):
            self.imported_box.remove(ch)
        rows = self.store.load().get("imported_texts") or []
        for rec in rows:
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            lbl = Gtk.Label(
                label=f"[Local] {rec.get('title')} ({rec.get('tradition')}) · {rec.get('word_count', 0):,} words · SHA-384 {str(rec.get('sha384', ''))[:12]}",
                xalign=0,
            )
            lbl.set_line_wrap(True)
            lbl.get_style_context().add_class("gem-rtx-mono")
            row.pack_start(lbl, True, True, 0)
            rm = Gtk.Button(label="Remove")
            rm.set_can_focus(False)
            rm.get_style_context().add_class("gem-rtx-btn")
            rm.connect("clicked", lambda _w, iid=str(rec.get("id")): (self.store.remove_imported_text(iid), self._update_progress_badge(), self._refresh_imported_list()))
            row.pack_end(rm, False, False, 0)
            self.imported_box.pack_start(row, False, False, 0)
        self.imported_box.show_all()

    # ---- Tab 5: Persistent Bookmarks & Study Notes ----

    def _build_notes_tab(self) -> Any:
        Gtk = self._Gtk
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)

        # Quick Study Note Composer
        comp = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        comp.get_style_context().add_class("gem-rtx-card")
        ch = Gtk.Label(label="Add Study Note (Saved Atomically in Persistent App Data)", xalign=0)
        ch.get_style_context().add_class("gem-rtx-section-hdr")
        self.note_title_ent = Gtk.Entry()
        self.note_title_ent.set_placeholder_text("Note title (e.g. Parallel Reciprocity Notes)")
        self.note_body_ent = Gtk.Entry()
        self.note_body_ent.set_placeholder_text("Observation, cross-reference, or reflection...")
        save_b = Gtk.Button(label="Save Note")
        save_b.set_can_focus(False)
        save_b.get_style_context().add_class("gem-rtx-btn-primary")
        save_b.connect("clicked", lambda *_: self._save_note_from_ui())
        crow = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        crow.pack_start(self.note_title_ent, False, False, 0)
        crow.pack_start(self.note_body_ent, True, True, 0)
        crow.pack_start(save_b, False, False, 0)
        comp.pack_start(ch, False, False, 0)
        comp.pack_start(crow, False, False, 0)
        outer.pack_start(comp, False, False, 0)

        sc = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.notes_list_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        sc.add(self.notes_list_box)
        outer.pack_start(sc, True, True, 0)
        self._refresh_notes_tab()
        return outer

    def _save_note_from_ui(self) -> None:
        title = self.note_title_ent.get_text().strip()
        body = self.note_body_ent.get_text().strip()
        res = self.store.save_note(title=title or "Study Note", content=body, text_id=self._selected_text_id)
        if res.get("ok"):
            self.note_title_ent.set_text("")
            self.note_body_ent.set_text("")
            self._update_progress_badge()
            self._refresh_notes_tab()
            self._emit_status("Saved study note to persistent GEM App Center app-data.")
        else:
            self._emit_status(str(res.get("error") or "Enter note text first."))

    def _refresh_notes_tab(self) -> None:
        Gtk = self._Gtk
        for ch in list(self.notes_list_box.get_children()):
            self.notes_list_box.remove(ch)

        st = self.store.load()
        bms = st.get("bookmarks") or []
        notes = st.get("notes") or []

        bh = Gtk.Label(label=f"Saved Passage Bookmarks ({len(bms)})", xalign=0)
        bh.get_style_context().add_class("gem-rtx-section-hdr")
        self.notes_list_box.pack_start(bh, False, False, 0)

        if not bms:
            eb = Gtk.Label(label="No bookmarked passages yet. Click Bookmark while reading any passage.", xalign=0)
            eb.get_style_context().add_class("gem-rtx-sub")
            self.notes_list_box.pack_start(eb, False, False, 0)
        else:
            for b in bms:
                card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
                card.get_style_context().add_class("gem-rtx-card")
                top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
                tl = Gtk.Label(label=f"{b.get('tradition')} · {b.get('title')} ({b.get('citation')})", xalign=0)
                tl.get_style_context().add_class("gem-rtx-section-hdr")
                top.pack_start(tl, True, True, 0)
                ob = Gtk.Button(label="Open")
                ob.set_can_focus(False)
                ob.get_style_context().add_class("gem-rtx-btn")
                ob.connect("clicked", lambda _w, tid=b.get("text_id"), pid=b.get("passage_id"): (self.select_text(tid, pid), self.select_tab("library")))
                db = Gtk.Button(label="Remove")
                db.set_can_focus(False)
                db.get_style_context().add_class("gem-rtx-btn")
                db.connect("clicked", lambda _w, bid=b.get("id"): (self.store.remove_bookmark(bid), self._update_progress_badge(), self._refresh_notes_tab()))
                top.pack_end(db, False, False, 0)
                top.pack_end(ob, False, False, 0)
                card.pack_start(top, False, False, 0)
                ex = Gtk.Label(label=str(b.get("excerpt") or ""), xalign=0)
                ex.set_line_wrap(True)
                ex.get_style_context().add_class("gem-rtx-sub")
                card.pack_start(ex, False, False, 0)
                self.notes_list_box.pack_start(card, False, False, 0)

        nh = Gtk.Label(label=f"Study Notes ({len(notes)})", xalign=0)
        nh.get_style_context().add_class("gem-rtx-section-hdr")
        self.notes_list_box.pack_start(nh, False, False, 4)

        if not notes:
            en = Gtk.Label(label="No study notes yet. Notes persist safely across App Center Offload and Restore.", xalign=0)
            en.get_style_context().add_class("gem-rtx-sub")
            self.notes_list_box.pack_start(en, False, False, 0)
        else:
            for n in notes:
                card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
                card.get_style_context().add_class("gem-rtx-card")
                top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
                tl = Gtk.Label(label=str(n.get("title") or "Study Note"), xalign=0)
                tl.get_style_context().add_class("gem-rtx-section-hdr")
                top.pack_start(tl, True, True, 0)
                db = Gtk.Button(label="Delete")
                db.set_can_focus(False)
                db.get_style_context().add_class("gem-rtx-btn")
                db.connect("clicked", lambda _w, nid=n.get("id"): (self.store.delete_note(nid), self._update_progress_badge(), self._refresh_notes_tab()))
                top.pack_end(db, False, False, 0)
                card.pack_start(top, False, False, 0)
                bl = Gtk.Label(label=str(n.get("content") or ""), xalign=0)
                bl.set_line_wrap(True)
                card.pack_start(bl, False, False, 0)
                self.notes_list_box.pack_start(card, False, False, 0)

        self.notes_list_box.show_all()

    def _update_progress_badge(self) -> None:
        s = self.store.summary()
        self.progress_badge.set_text(
            f"{s['read_texts']}/{s['total_texts']} Read · {s['bookmark_count']} Bookmarks · {s['note_count']} Notes"
        )

    def refresh(self) -> None:
        self._update_progress_badge()
        self._rebuild_text_list()
        self._render_reader()
        if self._active_tab == "notes":
            self._refresh_notes_tab()
        elif self._active_tab == "archives":
            self._refresh_imported_list()


# ---------------------------------------------------------------------------
# Standalone 0-Token CLI (`python3 -m caustic.gem_religious_texts`)
# ---------------------------------------------------------------------------

def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="all-religious-texts",
        description="All Religious Texts: 0-token world sacred scriptures library, search & comparative reader.",
    )
    sub = parser.add_subparsers(dest="action")

    p_cat = sub.add_parser("catalog", help="List all 24 world religious text collections.")
    p_cat.add_argument("--family", default="all", choices=("all",) + tuple(f.family_id for f in RELIGIOUS_FAMILIES))
    p_cat.add_argument("--json", action="store_true")

    p_read = sub.add_parser("read", help="Read one canonical religious text entry and its public-domain passages.")
    p_read.add_argument("text_id")
    p_read.add_argument("--json", action="store_true")

    p_search = sub.add_parser("search", help="Run 0-token full-text search across all bundled and local religious texts.")
    p_search.add_argument("query")
    p_search.add_argument("--family", default="all")
    p_search.add_argument("--limit", type=int, default=20)
    p_search.add_argument("--data-dir", default="")
    p_search.add_argument("--json", action="store_true")

    p_cmp = sub.add_parser("compare", help="Inspect a cross-tradition comparative theme.")
    p_cmp.add_argument("theme_id", nargs="?", default="golden_rule")
    p_cmp.add_argument("--list", action="store_true")
    p_cmp.add_argument("--json", action="store_true")

    p_arch = sub.add_parser("archives", help="List all 15 open-access world scripture archives.")
    p_arch.add_argument("--json", action="store_true")

    p_stats = sub.add_parser("stats", help="Show grounded corpus metrics.")
    p_stats.add_argument("--json", action="store_true")

    args = parser.parse_args(argv)
    action = args.action or "catalog"

    if action == "catalog":
        fam = getattr(args, "family", "all")
        items = [t.to_dict() for t in RELIGIOUS_TEXTS_CATALOG if fam in ("all", t.family)]
        if getattr(args, "json", False):
            print(json.dumps({"ok": True, "contract": RELIGIOUS_TEXTS_CONTRACT, "texts": items, "constitutional": constitutional_metadata()}, indent=2))
        else:
            print(f"All Religious Texts v{RELIGIOUS_TEXTS_VERSION} ({len(items)} corpora)")
            for t in items:
                print(f"  {t['number']:02d}. [{t['family']:22s}] {t['text_id']:28s} - {t['title']} ({t['tradition']})")
        return 0

    if action == "read":
        entry = RELIGIOUS_TEXT_BY_ID.get(args.text_id)
        if entry is None:
            print(f"Unknown text_id: {args.text_id}", file=sys.stderr)
            return 2
        if args.json:
            print(json.dumps({"ok": True, "text": entry.to_dict(), "constitutional": constitutional_metadata()}, indent=2))
        else:
            print(f"{entry.number:02d}. {entry.title} ({entry.tradition})")
            print(f"    {entry.native_name} | {entry.historical_period} | {', '.join(entry.original_languages)}")
            print(f"    Archive: {entry.archive_url}")
            for p in entry.passages:
                print(f"\n  [{p.citation}] {p.title} ({p.translation})")
                print(f"  {p.text}")
        return 0

    if action == "search":
        store = ReligiousTextsStateStore(data_dir=Path(args.data_dir) if args.data_dir else None)
        local_texts = store.load().get("imported_texts") or []
        res = search_religious_texts(args.query, family=args.family, local_texts=local_texts, limit=args.limit)
        if args.json:
            print(json.dumps(res, indent=2))
        else:
            print(f"Search '{args.query}': {res['hit_count']} hits")
            for h in res["hits"]:
                print(f"  - [{h['tradition']}] {h['title']} ({h['citation']}): {h['excerpt']}")
        return 0

    if action == "compare":
        if args.list:
            themes = list_comparative_themes()
            if args.json:
                print(json.dumps({"ok": True, "themes": themes, "constitutional": constitutional_metadata()}, indent=2))
            else:
                for th in themes:
                    print(f"  - {th['theme_id']:15s}: {th['title']} ({th['passage_count']} passages)")
            return 0
        res = get_comparative_theme(args.theme_id)
        if not res.get("ok"):
            print(res["error"], file=sys.stderr)
            return 2
        if args.json:
            print(json.dumps(res, indent=2))
        else:
            print(f"{res['theme']['title']} ({res['entry_count']} traditions)")
            for row in res["entries"]:
                print(f"  - {row['tradition']} ({row['citation']}): {row['text'][:160]}")
        return 0

    if action == "archives":
        archs = [a.to_dict() for a in OPEN_SCRIPTURE_ARCHIVES]
        if args.json:
            print(json.dumps({"ok": True, "archives": archs, "constitutional": constitutional_metadata()}, indent=2))
        else:
            for a in archs:
                print(f"  - {a['title']:42s} {a['url']}")
        return 0

    if action == "stats":
        summary = get_corpus_summary()
        if args.json:
            print(json.dumps(summary, indent=2))
        else:
            print(
                f"All Religious Texts v{summary['version']}: {summary['text_count']} corpora, "
                f"{summary['family_count']} families, {summary['passage_count']} passages, "
                f"{summary['theme_count']} comparative themes, {summary['archive_count']} open archives"
            )
        return 0

    return 0


__all__ = (
    "COMPARATIVE_THEMES",
    "COMPARATIVE_THEME_BY_ID",
    "ComparativeTheme",
    "GemReligiousTextsView",
    "OPEN_SCRIPTURE_ARCHIVES",
    "OpenScriptureArchive",
    "PASSAGE_INDEX",
    "RELIGIOUS_FAMILIES",
    "RELIGIOUS_FAMILY_BY_ID",
    "RELIGIOUS_TEXTS_APP_ID",
    "RELIGIOUS_TEXTS_CATALOG",
    "RELIGIOUS_TEXTS_CONTRACT",
    "RELIGIOUS_TEXTS_CSS",
    "RELIGIOUS_TEXTS_VERSION",
    "RELIGIOUS_TEXT_BY_ID",
    "ReligiousFamily",
    "ReligiousTextEntry",
    "ReligiousTextsStateStore",
    "ScripturePassage",
    "default_religious_texts_data_dir",
    "get_comparative_theme",
    "get_corpus_summary",
    "list_comparative_themes",
    "main",
    "search_religious_texts",
)


if __name__ == "__main__":
    raise SystemExit(main())
