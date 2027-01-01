"""X Academy Xpert: Native GEM App Center Workbench for X.com Creator Mastery.

Clean-room interactive curriculum, 0-token content & originality auditor,
Article / Exclusive Thread / 5-Layer Grok Imagine blueprint studio, and
Original Content Rewards + Creator Subscriptions 2.0 calculator distilled
from all 12 official X.com Creator Academy guides (6 Tools + 6 Monetization).

App Store Microkernel & TUF Invariants:
  - Distributed strictly as an optional GEM App Center app (`x_academy_xpert`,
    `default_on_canvas = False`) so it never clutters any user's Canvas.
  - Persistent user progress, checklists, saved blueprints, and snapshots live
    strictly inside `<store_root>/app-data/x_academy_xpert/state.json` (mode
    0600, atomic fsync+replace) and survive App Center Offload / Restore.
  - Theme-neutral GTK3 CSS (zero `background-color`, zero U+2014 em dashes).
  - 100% offline deterministic 0-token analysis with optional one-click launch
    of X Creator Academy, Live Studio, and Grok Imagine inside GEM Browser.

Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import datetime
import json
import math
import os
from pathlib import Path
import re
import sys
import tempfile
from typing import Any, Callable, Mapping, Sequence

from .ccpm_kernel import constitutional_metadata
from .gem_app_store_registry import DEFAULT_STORE_ROOT

X_ACADEMY_CONTRACT: str = "gem-x-academy-xpert/v1.0"
X_ACADEMY_APP_ID: str = "x_academy_xpert"
X_ACADEMY_VERSION: str = "1.0.0"

X_CREATOR_ACADEMY_URL: str = "https://x.com/i/jf/creators/creator_academy"
X_LIVE_STUDIO_URL: str = "https://x.com/i/live-studio"
X_GROK_IMAGINE_URL: str = "https://grok.com/imagine"
X_CREATOR_STUDIO_URL: str = "https://x.com/i/jf/creators/studio"
X_ARTICLES_COMPOSE_URL: str = "https://x.com/compose/articles"

# Official 2026 X Monetization Thresholds (from X Creator Academy)
OCR_MIN_VERIFIED_FOLLOWERS: int = 500
OCR_MIN_HOME_IMPRESSIONS_90D: int = 500_000
SUBS_MIN_VERIFIED_FOLLOWERS: int = 2_000
SUBS_MIN_ORGANIC_IMPRESSIONS_90D: int = 5_000_000
SUBS_MIN_ACCOUNT_AGE_MONTHS: int = 3
SUBS_STRIPE_MIN_PAYOUT_USD: float = 50.0
SUBS_PAYOUT_SETTLE_DAYS: int = 60
CLIP_MIN_SOURCE_SECONDS: int = 120
CLIP_MIN_SECONDS: int = 5
CLIP_MAX_SECONDS: int = 60
CLIP_SWEET_SPOT_SECONDS: int = 20

# Estimated payment processor vs mobile app-store fee assumptions for transparent education
EST_WEB_PROCESSOR_FEE_RATE: float = 0.03      # ~3% Stripe web processing (0% X platform fee)
EST_MOBILE_STORE_FEE_RATE: float = 0.30       # ~30% mobile app store commission

X_ACADEMY_CSS: str = """
.gem-xax-shell {
    padding: 10px 14px;
}
.gem-xax-header {
    padding: 10px 14px;
    border-radius: 12px;
    border: 1px solid alpha(#EC4899, 0.34);
    background: linear-gradient(135deg, alpha(#2563EB, 0.14), alpha(#EC4899, 0.12));
}
.gem-xax-title {
    font-size: 16px;
    font-weight: 700;
}
.gem-xax-sub {
    font-size: 12px;
    opacity: 0.80;
}
.gem-xax-nav-btn {
    padding: 6px 12px;
    border-radius: 8px;
    border: 1px solid transparent;
    background: transparent;
    background-image: none;
    box-shadow: none;
    font-size: 12px;
    font-weight: 600;
}
.gem-xax-nav-btn:hover {
    background: alpha(@theme_fg_color, 0.08);
}
.gem-xax-nav-active {
    background: alpha(#EC4899, 0.18);
    border-color: alpha(#EC4899, 0.45);
}
.gem-xax-card {
    padding: 12px 14px;
    border-radius: 11px;
    border: 1px solid alpha(@theme_fg_color, 0.13);
    background: alpha(@theme_fg_color, 0.032);
}
.gem-xax-mod-row {
    padding: 8px 10px;
    border-radius: 9px;
    border: 1px solid transparent;
    background: transparent;
    background-image: none;
    box-shadow: none;
}
.gem-xax-mod-row:hover {
    background: alpha(@theme_fg_color, 0.07);
}
.gem-xax-mod-selected {
    background: alpha(#3B82F6, 0.16);
    border-color: alpha(#60A5FA, 0.46);
}
.gem-xax-chip {
    font-size: 11px;
    font-weight: 600;
    padding: 2px 9px;
    border-radius: 999px;
    border: 1px solid alpha(@theme_fg_color, 0.18);
    background: alpha(@theme_fg_color, 0.05);
}
.gem-xax-chip-blue {
    border-color: alpha(#60A5FA, 0.58);
    background: alpha(#3B82F6, 0.15);
    color: #93C5FD;
}
.gem-xax-chip-pink {
    border-color: alpha(#F472B6, 0.58);
    background: alpha(#EC4899, 0.15);
    color: #F9A8D4;
}
.gem-xax-chip-ok {
    border-color: alpha(#34D399, 0.58);
    background: alpha(#10B981, 0.15);
    color: #6EE7B7;
}
.gem-xax-chip-warn {
    border-color: alpha(#FBBF24, 0.62);
    background: alpha(#F59E0B, 0.15);
    color: #FCD34D;
}
.gem-xax-btn {
    padding: 5px 11px;
    border-radius: 8px;
    border: 1px solid alpha(@theme_fg_color, 0.18);
    background: alpha(@theme_fg_color, 0.05);
    background-image: none;
    box-shadow: none;
    font-size: 12px;
    font-weight: 600;
}
.gem-xax-btn:hover {
    border-color: alpha(#60A5FA, 0.62);
    background: alpha(#3B82F6, 0.16);
}
.gem-xax-btn-primary {
    border-color: alpha(#EC4899, 0.62);
    background: alpha(#EC4899, 0.20);
}
.gem-xax-btn-primary:hover {
    background: alpha(#EC4899, 0.30);
}
.gem-xax-section-hdr {
    font-size: 13px;
    font-weight: 700;
}
.gem-xax-mono {
    font-family: monospace;
    font-size: 11.5px;
}
"""


@dataclass(frozen=True)
class AcademyModule:
    """Clean-room educational module distilled from one official X Creator Academy guide."""

    module_id: str
    number: int
    track: str  # "tools" | "monetization"
    title: str
    subtitle: str
    accent: str  # "blue" | "pink"
    read_minutes: int
    official_url: str
    key_specs: tuple[str, ...]
    principles: tuple[str, ...]
    checklist: tuple[str, ...]
    pitfalls: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


X_ACADEMY_CURRICULUM: tuple[AcademyModule, ...] = (
    AcademyModule(
        module_id="articles",
        number=1,
        track="tools",
        title="X Articles Mastery",
        subtitle="Long-form editorial writing, mobile skimmability, and 5-lever distribution for Premium creators.",
        accent="blue",
        read_minutes=4,
        official_url="https://x.com/XCreators/status/2011957172821737574",
        key_specs=(
            "All X Premium tiers",
            "2-4 line paragraphs",
            "Subhead every 3-5 paragraphs",
            "20-30% ruthless trim pass",
            "Pin 24-72h post-launch",
        ),
        principles=(
            "Lock purpose first: define the target reader and exact post-read outcome (think, feel, or do) before drafting.",
            "Pair a specific, curiosity-driven title and crisp opening line with an intentional header visual.",
            "Design for mobile skimming: short 2-4 line paragraphs, one idea per paragraph, bullet lists, and one bold anchor insight per section.",
            "Keep voice direct and human ('you'/'your'); follow every claim immediately with proof (data, story, before/after, or embedded X posts).",
            "Edit drafts 2 and 3 ruthlessly: cut 20-30% of words, strip filler ('very', 'really', 'in order to'), and read aloud for cadence.",
            "Close with momentum: concise summary, reply-sparking question, and one immediate reader takeaway.",
            "Run the 5-lever launch flywheel: teaser post hours ahead, pin 24-72h, slice key excerpts into linked threads, reply to early readers, and resurface evergreen pieces during fresh news cycles.",
            "For Subscriber-only Articles: balance free discovery pieces with paid depth, establish recurring named formats, end with a 'Next week:' retention hook, and promote via public teaser + your Subscriptions paywall URL.",
        ),
        checklist=(
            "Defined target reader and single post-read action",
            "Rewrote generic title into specific value/tension hook + header visual",
            "Trimmed 20-30% filler words and broke every wall of text into 2-4 line blocks",
            "Embedded at least 1 concrete proof asset (chart, capture, or X post)",
            "Scheduled teaser post, 24-72h profile pin, and early-reply window",
        ),
        pitfalls=(
            "Generic listicle titles ('Tips for Better X in 2026') that lack specificity or tension.",
            "Publishing unedited first drafts with dense academic paragraphs on mobile screens.",
            "Dropping an Article cold with zero teaser, no profile pin, and no early reply engagement.",
        ),
    ),
    AcademyModule(
        module_id="live_studio",
        number=2,
        track="tools",
        title="Live Studio Control Room",
        subtitle="Integrated livestream scheduling, RTMP encoder workflows, live analytics, and dynamic chat moderation.",
        accent="blue",
        read_minutes=2,
        official_url="https://x.com/XCreators/status/2072814635963560000",
        key_specs=(
            "x.com/i/live-studio",
            "Schedule up to 1 year ahead",
            "Reusable RTMP sources",
            "5 live chat audience tiers",
            "External embed code + VOD download",
        ),
        principles=(
            "Open Creator Studio -> Live Studio (Premium) to configure source, custom thumbnail, countdown timer, and automatic or manual stream start.",
            "Connect OBS, Streamlabs, vMix, or Wirecast via standard RTMP and reuse persistent RTMP sources across recurring broadcasts.",
            "Run private test streams and optional geo-restrictions before public events.",
            "Monitor real-time concurrent viewers, watch time, chat participation, top countries, and device mix from the live command page.",
            "Adapt live without dropping the stream: edit titles mid-broadcast and switch chat permissions on the fly (Everyone, Verified Accounts, Accounts You Follow, Subscribers, or Chat Off).",
            "Extend distribution beyond X using native share posts, direct links, and embeddable player code for websites and newsletters; download full recordings afterward for clipping.",
        ),
        checklist=(
            "Configured reusable RTMP encoder profile (OBS / Streamlabs / vMix)",
            "Verified audio/video in a private Live Studio test stream",
            "Uploaded custom thumbnail and scheduled broadcast with countdown timer",
            "Selected initial chat audience mode and external embed distribution targets",
        ),
        pitfalls=(
            "Going live unscheduled with no countdown timer or custom thumbnail to build anticipation.",
            "Leaving chat wide open during high-traffic breaking events instead of shifting to Verified or Subscriber chat.",
            "Forgetting to download or clip completed livestreams into evergreen short highlights.",
        ),
    ),
    AcademyModule(
        module_id="grok_imagine_images",
        number=3,
        track="tools",
        title="Grok Imagine: Images",
        subtitle="5-layer visual prompting, 7-reference '@' consistency, Speed vs Quality modes, and Grok Project workflows.",
        accent="blue",
        read_minutes=7,
        official_url="https://x.com/XCreators/status/2040196196388762028",
        key_specs=(
            "Up to 7 reference images (@tag)",
            "5 ratios: 16:9, 9:16, 3:2, 2:3, 1:1",
            "Speed Mode + Think Harder",
            "Quality Mode (text & precision)",
            "Saved library project tags",
        ),
        principles=(
            "Choose Text-to-Image for rapid concepts or Reference-to-Image (up to 7 uploads, tagged inline with '@') to preserve brand palette and character identity across a series.",
            "Select target aspect ratio before generating (16:9 timeline/headers, 9:16 vertical, 3:2, 2:3, 1:1) to eliminate destructive post-cropping.",
            "Draft quickly in Speed Mode and upgrade promising frames with 'Think Harder', or select Quality Mode directly for sharp text rendering and complex precision.",
            "Structure prompts across all 5 layers: Concrete Subject + Named Style/Palette Reference + Explicit Light Source + Camera Framing + Finishing Details (lens, grain, depth of field).",
            "Re-roll 1-2 runs before rewriting when an output is close; apply surgical single-element edits when multiple runs miss the same detail.",
            "Maintain a dedicated Grok Project storing your brand visual rules so Grok chat writes aligned Imagine prompts on demand, and tag saved assets by campaign.",
        ),
        checklist=(
            "Picked target aspect ratio before generating (16:9 / 9:16 / 1:1)",
            "Included all 5 prompt layers (subject, reference mood, light, camera, finish)",
            "Used Quality Mode (or Think Harder) for text-bearing or hero graphics",
            "Saved winning prompt templates and tagged assets in Saved library",
        ),
        pitfalls=(
            "Relying on vague adjectives ('dark and moody') instead of concrete lighting and visual references.",
            "Rewriting an entire strong prompt from scratch instead of re-rolling once or tweaking one axis.",
            "Animating weak base images instead of perfecting the still frame first.",
        ),
    ),
    AcademyModule(
        module_id="grok_imagine_videos",
        number=4,
        track="tools",
        title="Grok Imagine: Videos",
        subtitle="Image-to-video motion control, 7-reference style anchoring, and Extend Video multi-beat continuity.",
        accent="blue",
        read_minutes=8,
        official_url="https://x.com/XCreators/status/2037642851732066580",
        key_specs=(
            "Text / Image / 7-Ref to Video",
            "480p & 720p + synced audio",
            "Extend Video from any frame",
            "Short motion-only I2V prompts",
            "Wider + slower framing for people",
        ),
        principles=(
            "Prefer Image-to-Video for predictable studio control: lock composition and lighting in a still image first, then animate with a concise motion-and-camera-only prompt.",
            "Upload up to 7 reference images in Reference-to-Video to carry consistent characters, brand palette, and tone across shots.",
            "Chain longer sequences with Extend Video by selecting a continuation frame and describing strictly what happens next (never re-describe the entire static scene).",
            "Keep video compositions uncluttered with a clear focal subject; pull framing wider and slow motion down whenever people appear.",
            "Always specify explicit lighting and camera movement ('slow dolly in', 'pan right', 'static wide') rather than leaving animation to chance.",
            "Storyboard multi-beat narratives inside a Grok Project, re-run promising motion prompts once or twice for the cleanest take, and tag outputs by series.",
        ),
        checklist=(
            "Locked starting frame composition and lighting before animating",
            "Wrote concise motion + camera-movement prompt without static re-description",
            "Used continuation-only prompts when chaining clips via Extend Video",
            "Checked wider framing and slower movement for any human subjects",
        ),
        pitfalls=(
            "Pasting a full 150-word static image description into an Image-to-Video or Extend Video prompt.",
            "Crowded scenes with fast close-up human motion that degrade temporal coherence.",
            "Omitting camera movement instructions and hoping the model guesses the shot arc.",
        ),
    ),
    AcademyModule(
        module_id="grok_bot",
        number=5,
        track="tools",
        title="Grok Bot Creator Flywheel",
        subtitle="Context-driven script coaching, parallel cloud video editing, and closed-loop retention diagnostics.",
        accent="blue",
        read_minutes=6,
        official_url="https://x.com/XCreators/status/2118843705327026400",
        key_specs=(
            "Context-first creator onboarding",
            "5-axis inspiration breakdown",
            "3-second hook & pacing coach",
            "Parallel cloud editing plans",
            "Human-authored X payout guardrail",
        ),
        principles=(
            "Onboard with deep creative context (past edits, favorite references, voice-dictated philosophy, and cross-platform analytics) until the assistant can accurately reflect your style.",
            "Turn saved inspiration folders into structured briefs along 5 axes: Why it worked, Hook, Pacing, Sound, and How to adapt.",
            "Use AI as a ruthless script coach rather than a generic ghostwriter: score first-3-second hooks, open loops, premature lecturing, and pacing drops.",
            "Keep a strict human-in-the-loop approval gate on editing plans before executing cuts, overlays, B-roll, and music across parallel cloud edits.",
            "Close the analytics loop after every upload: diagnose exact retention drop timestamps (What happened / Visual / Story / Lesson) and feed lessons directly into the next script.",
            "Compliance boundary: Original Content Rewards explicitly excludes posts 'created or posted using automated means' - use AI for research, coaching, and offline prep, while keeping final X authorship and X publishing strictly human.",
        ),
        checklist=(
            "Documented editing style, pacing rules, and hook principles as reusable context",
            "Audited draft script for 3-second hook and open-loop retention before filming",
            "Reviewed and approved editing plan manually before rendering final cut",
            "Logged exact retention drop-off lesson from last video into next script",
            "Verified final X post is human-authored and manually posted (OCR compliance)",
        ),
        pitfalls=(
            "Asking AI to auto-write and auto-post X content (violates Original Content Rewards automation rules).",
            "Hoarding hundreds of saved reference videos without extracting concrete structural lessons.",
            "Resolving the story's open loop too early while holding a static visual shot.",
        ),
    ),
    AcademyModule(
        module_id="clipping",
        number=6,
        track="tools",
        title="Native Video Clipping",
        subtitle="Zero-reupload 5-60s highlights from >=2m X videos with 'Clip from' attribution and dual OCR payouts.",
        accent="blue",
        read_minutes=6,
        official_url="https://x.com/XCreators/status/2124968363000582386",
        key_specs=(
            "Source video >= 2 minutes",
            "Clip length: 5-60s (~20s sweet spot)",
            "Clickable 'Clip from' credit bar",
            "Dual OCR earnings (creator + clipper)",
            "Burned-in captions + timestamps",
        ),
        principles=(
            "Native clipping plays straight from the source post with zero re-upload and attaches a 'Clip from' link jumping viewers straight to the highlighted timestamp in the full video.",
            "Both the original creator and the clipper earn via Original Content Rewards (creator payouts mirror embedded repost economics); never download-and-reupload third-party video.",
            "For clippers: select a self-contained peak, open right on the action (put context in post text), keep cuts sharp (~20s), add a clear POV/take, move fast on fresh drops, and write for sound-off feeds.",
            "For creators: upload full >=2-minute native videos to X, include clickable timestamps in post text, burn captions directly into the video so every derived clip stays readable on mute, and quote/reward active clippers.",
            "Self-clip highlights from your own long-form demos over the following days so every clip acts as a trailer back to your flagship video.",
        ),
        checklist=(
            "Uploaded full native X video >= 2 minutes long (not just a short cut)",
            "Burned captions directly into source video for sound-off feed travel",
            "Added clickable timestamps in post text to guide viewers and clippers",
            "Clipped 1-3 sharp ~20s self-contained highlights with original commentary",
        ),
        pitfalls=(
            "Downloading and re-uploading another creator's video (flagged as unoriginal content; forfeits attribution and OCR payouts).",
            "Stretching clips to the full 60-second ceiling with slow throat-clearing setup.",
            "Deleting the original long-form video later (automatically removes every derived clip).",
        ),
    ),
    AcademyModule(
        module_id="original_content_rewards",
        number=7,
        track="monetization",
        title="Original Content Rewards Program",
        subtitle="X's 2026 payout engine replacing Revenue Sharing: Qualified Home Timeline impressions & Original Content 101.",
        accent="pink",
        read_minutes=8,
        official_url="https://x.com/XCreators/status/2085835082166653393",
        key_specs=(
            "500+ Verified followers",
            "500K Verified Home impressions / 90d",
            "Replies EXCLUDED from 500K bar",
            "Unique Premium views >=50% visible",
            "Biweekly payouts | 3-day review",
        ),
        principles=(
            "Original Content Rewards replaced legacy Revenue Sharing in Aug-Sep 2026 and pays biweekly on Qualified Impressions: unique Premium-user views on the Home Timeline where >=50% of the post is visible.",
            "Eligibility requires age 18+, eligible country, good standing, Personal/Business account, X Premium / Premium+ / Premium Business, >=500 Verified followers, and >=500,000 Verified Home Timeline impressions in 90 days (reply impressions excluded).",
            "Pass the 'What am I adding?' acid test on every post: if the post stays equally valuable without your contribution, add substantive analysis, reporting, humor, or creative transformation, or use a native Repost/Clip instead.",
            "Keep every monetized post 100% clear of the 6 hard disqualifiers: copied/re-uploaded work, automated creation or posting, monetization-coaching / payout-meta topics, helpful Community Notes, disinformation/harmful content, or IP violations.",
            "Remember program originality is separate from intellectual property law: you remain responsible for rights and permissions on any third-party media.",
        ),
        checklist=(
            "Confirmed X Premium / Premium+ / Business subscription and account standing",
            "Tracked progress toward 500 Verified followers and 500K non-reply Verified Home impressions (90d)",
            "Passed 'What am I adding?' original-value check before publishing",
            "Verified zero automation, zero payout-meta focus, and factual grounding against Community Notes",
        ),
        pitfalls=(
            "Chasing reply-guy impressions thinking they count toward the 500K 90-day eligibility bar (replies are excluded).",
            "Posting 'how to maximize X payouts' threads (explicitly ineligible under OCR rules).",
            "Assuming minor crops, borders, filters, speed tweaks, or descriptive captions count as meaningful transformation.",
        ),
    ),
    AcademyModule(
        module_id="creator_subscriptions",
        number=8,
        track="monetization",
        title="Creator Subscriptions 2.0",
        subtitle="Recurring direct fan revenue with 0% X platform fee, web checkout economics, 7 perks, and 30-day sprint.",
        accent="pink",
        read_minutes=11,
        official_url="https://x.com/XCreators/status/2031496581262746001",
        key_specs=(
            "2,000+ Verified followers",
            "5M+ organic impressions / 3mo",
            "0% X platform fee ($50 Stripe min)",
            "~60d settle | Encourage web signup",
            "Pricing tiers: $5 / $10 / $50",
        ),
        principles=(
            "Eligibility: age 18+, account >=3 months old, active in last 30 days, X Premium verified, >=2,000 Verified followers, and >=5M organic impressions in the past 3 months (1-2 business day review).",
            "X charges 0% platform fee (only payment processor / app store fees, refunds, and cancellations apply); Stripe pays out once earnings reach $50 (~60 days after month-end). Encourage supporters to subscribe on Web to avoid mobile app-store fees.",
            "Choose pricing intentionally: $5 (accessible volume/funnel), $10 (mainstream premium), or $50 (high-edge specialist access); start comfortable and raise after proving value.",
            "Write 1-2 hyper-specific custom perks on your paywall ('Weekly benchmark teardown' beats 'exclusive content').",
            "Activate all 7 retention/conversion surfaces: Exclusive Posts, Exclusive Threads, Subscriber-Only Articles (quote with 3-5 bullet TOC), Subscriber-Only Replies on high-heat public posts, visible Subscriber Badges, main-inbox Subscriber DMs, Shareable Subscriptions Card (pinned + cross-platform), and scheduled Subscriber Spaces with public recaps.",
            "Execute the 30-Day Launch Sprint: Week 1 (announce loud, pin card, drop best work Day 1), Week 2 (test all 4 formats), Week 3 (ship an undeniable flagship drop + quote-tease publicly), Week 4 (audit Subscriptions Dashboard attribution and double down).",
        ),
        checklist=(
            "Defined 1-2 concrete, named subscriber perks and intentional price tier",
            "Pinned Shareable Subscriptions Card with a 1-line value hook",
            "Informed supporters that subscribing on Web avoids mobile app-store fees",
            "Scheduled recurring weekly/monthly anchor format (Article, Space, or AMA)",
            "Reviewed Subscriptions Dashboard weekly to track top-converting formats",
        ),
        pitfalls=(
            "Listing vague paywall perks ('exclusive content') with no concrete schedule or deliverable.",
            "Saving your strongest work for later instead of leading with an undeniable Day-1 drop.",
            "Forgetting to enable Subscriber DMs or acknowledge badged subscribers publicly in replies.",
        ),
    ),
    AcademyModule(
        module_id="exclusive_threads",
        number=9,
        track="monetization",
        title="Exclusive Threads Engine",
        subtitle="Combine full public Home Timeline discovery with an inline Subscribe button directly inside the thread.",
        accent="pink",
        read_minutes=11,
        official_url="https://x.com/XCreators/status/2042009042629898531",
        key_specs=(
            "2-3 public posts (3 = sweet spot)",
            "Inline Subscribe button in thread",
            "1 Exclusive per 3-5 free posts",
            "Zero off-page checkout redirect",
            "5 high-converting archetypes",
        ),
        principles=(
            "Use Subscriber-Only Posts for retention and Exclusive Threads as your growth/conversion engine: public opening posts earn full algorithmic reach while locked posts trigger an inline Subscribe prompt in-conversation.",
            "Compose normally and toggle the 'Everyone' audience pill above individual posts to lock Post 4+ for subscribers.",
            "Lead with your strongest material across 2-3 public posts (4 max): Post 1 viral hook, Post 2 real framework or data proving credibility, Post 3 concrete preview stating explicitly what unlocks below.",
            "Over-deliver behind the paywall so new subscribers immediately feel validated and stay retained.",
            "Hold a sustainable cadence (~1 Exclusive Thread per 3-5 free posts), publish during Analytics peak hours, stack with subscriber perks, and follow winning threads with a Subscriptions Share Card.",
            "Proven archetypes: Deep Analysis/Breakdowns, Step-by-Step Tutorials, Behind-the-Scenes Numbers, Specific Forecasts, and Curated Tool Stacks.",
        ),
        checklist=(
            "Authored 2-3 high-value public posts that stand alone and prove credibility",
            "Added explicit preview of exact locked deliverable in final public post",
            "Verified locked posts over-deliver with data, walkthroughs, or exact configs",
            "Timed launch during Analytics peak audience window and kept 1:3-5 free ratio",
        ),
        pitfalls=(
            "Putting 3 fluff setup posts before the paywall so readers have zero proof of quality.",
            "Paywalling every single thread and fatiguing free followers.",
            "Weak locked posts behind a strong public teaser (triggers immediate churn).",
        ),
    ),
    AcademyModule(
        module_id="contest_odyssey",
        number=10,
        track="monetization",
        title="Contest Playbook: Grok Imagine Odyssey",
        subtitle="Lessons from $100K/$50K/$25K/$10K long-form AI film winners: provenance, narrative arc, and workflow threads.",
        accent="pink",
        read_minutes=2,
        official_url="https://x.com/imagine/status/2095977612778639618",
        key_specs=(
            "$100K / $50K / $25K / $10K prizes",
            "3-5 min film + >=1 min dialogue",
            "U.S. Verified Home impressions",
            "Project link + prompt provenance audit",
            "Character lock + workflow thread",
        ),
        principles=(
            "Official X creator contests judge a triad: creative quality, originality, and U.S. Verified Home Timeline impressions, combined with strict provenance audits.",
            "Finalists must keep original Grok Imagine project links and exact prompts intact for exclusivity verification.",
            "Winning differentiators span four distinct lanes: filling an iconic omitted narrative arc ($100K), deeply personal emotional reinvention ($50K), bold genre flip with locked character designs plus an open 'how I built it' workflow thread ($25K), and breakout cultural humor maximizing Verified Home impressions ($10K).",
        ),
        checklist=(
            "Verified exact format specs (runtime, dialogue minimum, quote-post submission rule)",
            "Archived every Grok Imagine project link and prompt for provenance audit",
            "Locked visual/character continuity via reference images and Extend Video",
            "Prepared companion workflow breakdown reply thread to amplify shares",
        ),
        pitfalls=(
            "Mixing unauthorized external video generators when contest rules mandate 100% Grok Imagine provenance.",
            "Submitting raw clips without narrative stakes, dialogue rhythm, or a strong opening frame.",
        ),
    ),
    AcademyModule(
        module_id="contest_grok_ad",
        number=11,
        track="monetization",
        title="Contest Playbook: Grok Imagine Ad",
        subtitle="Lessons from $1M/$500K/$250K/$100K 48-hour commercial winners: 30-second conceptual punch & build threads.",
        accent="pink",
        read_minutes=2,
        official_url="https://x.com/XCreators/status/2020574093213655295",
        key_specs=(
            "$1M / $500K / $250K / $100K prizes",
            "48-hour sprint (>4,000 entries)",
            "27-30 second commercial punch",
            "U.S. Verified Home impressions",
            "7-step workflow thread multiplier",
        ),
        principles=(
            "In short-form 27-30 second spots, a single unmistakable conceptual metaphor tying universal human storytelling to product mission outperforms pure visual spectacle.",
            "High-velocity 48-hour sprints reward rapid storyboard -> keyframe -> Image-to-Video iteration in Grok Imagine.",
            "Pairing a contest entry with a transparent step-by-step creation thread multiplies engagement, bookmarks, and Verified Home Timeline reach while showcasing technical craft.",
            "Preserve exact project links and prompts from Generation 1 so finalists pass authenticity audits smoothly.",
        ),
        checklist=(
            "Distilled commercial concept into one unmistakable 30-second premise",
            "Verified crisp audio-visual arc within 27-30 seconds",
            "Logged full prompt & project provenance trail for authenticity verification",
            "Paired submission with a clean step-by-step workflow breakdown thread",
        ),
        pitfalls=(
            "Packing 5 muddled ideas into a 30-second ad instead of one memorable conceptual twist.",
            "Posting a video cold with no hook line or behind-the-scenes craft narrative.",
        ),
    ),
    AcademyModule(
        module_id="contest_article_1m",
        number=12,
        track="monetization",
        title="Contest Playbook: $1M Article",
        subtitle="Lessons from $1M/$500K/$250K/$100K long-form winners: data investigations, live playbooks, and evergreen systems.",
        accent="pink",
        read_minutes=2,
        official_url="https://x.com/XCreators/status/2018803490504774059",
        key_specs=(
            "$1M / $500K / $250K / $100K prizes",
            "U.S. Verified Home impressions",
            "Authenticity & originality audit",
            "Investigative / Playbook / Systems",
            "High bookmark-to-view ratio",
        ),
        principles=(
            "Top-performing X Articles win on U.S. Verified Home Timeline impressions driven by genuine utility, investigative depth, and high bookmark velocity.",
            "Three proven flagship archetypes dominate: (1) Investigative data journalism backed by concrete public audits/numbers ($1M), (2) Bookmarkable real-time playbooks explaining urgent macro/tech shifts ($500K), and (3) Structured, high-leverage personal or engineering frameworks with crisp psychological hooks ($250K).",
            "Frontload the stakes in sentence one, build scannable evidence-rich sections, and earn organic quotes from verified domain peers.",
        ),
        checklist=(
            "Anchored Article in original verifiable data, primary audits, or reproducible systems proof",
            "Crafted a high-stakes opening hook that earns immediate bookmarks",
            "Structured clear sections with visual proof and zero filler",
            "Executed full 5-lever Article launch flywheel (teaser, 24-72h pin, excerpt threads, early replies)",
        ),
        pitfalls=(
            "Rehashing widely known commentary with zero original reporting, data, or novel framework.",
            "Relying on engagement bait instead of authentic Verified Home Timeline value (audited out).",
        ),
    ),
)

X_ACADEMY_BY_ID: dict[str, AcademyModule] = {m.module_id: m for m in X_ACADEMY_CURRICULUM}

# ---------------------------------------------------------------------------
# Deterministic 0-Token X Content & Originality Auditor
# ---------------------------------------------------------------------------

_FILLER_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("very", re.compile(r"\bvery\b", re.IGNORECASE)),
    ("really", re.compile(r"\breally\b", re.IGNORECASE)),
    ("in order to", re.compile(r"\bin order to\b", re.IGNORECASE)),
    ("basically", re.compile(r"\bbasically\b", re.IGNORECASE)),
    ("literally", re.compile(r"\bliterally\b", re.IGNORECASE)),
    ("actually", re.compile(r"\bactually\b", re.IGNORECASE)),
    ("just", re.compile(r"\bjust\b", re.IGNORECASE)),
)

_HYPE_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("revolutionary", re.compile(r"\brevolutionary\b", re.IGNORECASE)),
    ("game-changing", re.compile(r"\bgame[- ]changing\b", re.IGNORECASE)),
    ("seamlessly", re.compile(r"\bseamlessly\b", re.IGNORECASE)),
    ("unleash", re.compile(r"\bunleash\b", re.IGNORECASE)),
    ("groundbreaking", re.compile(r"\bgroundbreaking\b", re.IGNORECASE)),
    ("100% guaranteed", re.compile(r"\b100%\s+guaranteed\b", re.IGNORECASE)),
)

_PAYOUT_META_RE = re.compile(
    r"\b(maximize\s+(?:x\s+)?payouts?|x\s+payout\s+(?:hack|strategy|tips|coaching)|"
    r"how\s+to\s+get\s+paid\s+on\s+x|farm\s+impressions|ad\s+revenue\s+share\s+hack|"
    r"monetization\s+coaching|boost\s+your\s+x\s+payout)\b",
    re.IGNORECASE,
)

_AUTO_POST_RE = re.compile(
    r"\b(auto[- ]?posted\s+by\s+(?:bot|ai)|fully\s+automated\s+x\s+posts?|posted\s+automatically\s+via\s+bot)\b",
    re.IGNORECASE,
)

_LOW_VALUE_REACTION_RE = re.compile(
    r"^(this[!.]*|wow[!.]*|thoughts\??|look\s+at\s+this[!.]*|crazy[!.]*|huge[!.]*|so\s+true[!.]*|100%[!.]*)$",
    re.IGNORECASE,
)

_EVIDENCE_SIGNAL_RE = re.compile(
    r"(\d+(?:\.\d+)?%|\b\d{2,}\b|\b(?:tested|measured|benchmark|verified|source|data|before|after|because|result|example)\b)",
    re.IGNORECASE,
)

_CONVERSATIONAL_RE = re.compile(r"\b(you|your|you're|we|our|i|my)\b", re.IGNORECASE)
_CTA_QUESTION_RE = re.compile(r"(\?|\b(reply|comment|share|try|bookmark|subscribe|tell me|what do you)\b)", re.IGNORECASE)
_PAYWALL_SPLIT_RE = re.compile(r"(?:^|\n)\s*(?:\[PAYWALL\]|\[SUBSCRIBERS(?:[- ]ONLY)?\]|---+\s*PAYWALL\s*---+)\s*(?:\n|$)", re.IGNORECASE)
_THREAD_POST_SPLIT_RE = re.compile(r"\n\s*---+\s*\n|\n{2,}")


def audit_x_draft(text: str, *, mode: str = "post") -> dict[str, Any]:
    """Deterministic 0-token audit of an X post, Article, Exclusive Thread, or Clip caption."""
    raw = str(text or "")
    norm_mode = str(mode or "post").strip().lower()
    if norm_mode not in ("post", "article", "exclusive_thread", "clip_caption"):
        norm_mode = "post"

    stripped = raw.strip()
    words = re.findall(r"[A-Za-z0-9_'-]+", stripped)
    word_count = len(words)
    char_count = len(stripped)
    read_min = round(word_count / 230.0, 2) if word_count else 0.0

    findings: list[dict[str, str]] = []
    strengths: list[str] = []
    score = 100

    def add_finding(severity: str, code: str, message: str, penalty: int) -> None:
        nonlocal score
        findings.append({"severity": severity, "code": code, "message": message})
        score -= penalty

    if word_count == 0:
        return {
            "ok": True,
            "contract": X_ACADEMY_CONTRACT,
            "mode": norm_mode,
            "score": 0,
            "grade": "F",
            "ocr_eligible_estimate": False,
            "word_count": 0,
            "char_count": 0,
            "read_minutes": 0.0,
            "em_dash_count": 0,
            "filler_hits": {},
            "hype_hits": [],
            "findings": [{"severity": "HIGH", "code": "EMPTY_DRAFT", "message": "Paste a draft to audit."}],
            "strengths": [],
            "trim_target_words": 0,
            "constitutional": constitutional_metadata(),
        }

    # 1. Universal Original Content Rewards & Craft Hygiene
    em_dash_count = raw.count("\u2014")
    if em_dash_count > 0:
        add_finding("MED", "EM_DASH_HYGIENE", f"Found {em_dash_count} U+2014 em dash(es); prefer crisp hyphens, colons, or clean sentence breaks.", min(12, em_dash_count * 4))

    filler_hits: dict[str, int] = {}
    total_fillers = 0
    for label, pat in _FILLER_PATTERNS:
        cnt = len(pat.findall(stripped))
        if cnt:
            filler_hits[label] = cnt
            total_fillers += cnt
    if total_fillers >= 3:
        add_finding(
            "LOW",
            "FILLER_DENSITY",
            f"Found {total_fillers} filler word(s) ({', '.join(f'{k}x{v}' for k, v in filler_hits.items())}). Trim for sharper rhythm.",
            min(10, total_fillers * 2),
        )

    hype_hits = [label for label, pat in _HYPE_PATTERNS if pat.search(stripped)]
    if hype_hits:
        add_finding(
            "MED",
            "HYPE_SUPERLATIVES",
            f"Replace empty hype terms ({', '.join(hype_hits)}) with concrete numbers or verifiable mechanisms (reduces Community Note risk).",
            min(15, len(hype_hits) * 5),
        )

    ocr_disqualifiers: list[str] = []
    if _PAYOUT_META_RE.search(stripped):
        ocr_disqualifiers.append("PAYOUT_META")
        add_finding(
            "HIGH",
            "OCR_PAYOUT_META_DISQUALIFIER",
            "X Original Content Rewards explicitly excludes posts focused on monetization coaching or maximizing payouts.",
            30,
        )
    if _AUTO_POST_RE.search(stripped):
        ocr_disqualifiers.append("AUTOMATED_POSTING")
        add_finding(
            "HIGH",
            "OCR_AUTOMATION_DISQUALIFIER",
            "X Original Content Rewards excludes content created or posted via automated means; keep authoring and posting human.",
            30,
        )
    if _LOW_VALUE_REACTION_RE.fullmatch(stripped) or (word_count < 6 and norm_mode in ("post", "clip_caption")):
        ocr_disqualifiers.append("LOW_ORIGINAL_VALUE")
        add_finding(
            "HIGH",
            "OCR_WHAT_AM_I_ADDING",
            "Fails the Original Content 101 'What am I adding?' test. Add concrete commentary, data, context, or POV.",
            25,
        )

    has_evidence = bool(_EVIDENCE_SIGNAL_RE.search(stripped))
    if has_evidence:
        strengths.append("Includes concrete numbers, evidence, or mechanism ('show, don't just tell').")
    else:
        add_finding("LOW", "MISSING_PROOF", "Add at least one concrete stat, before/after result, or direct example to back the claim.", 8)

    has_conv = bool(_CONVERSATIONAL_RE.search(stripped))
    if has_conv:
        strengths.append("Uses direct human voice ('you'/'your'/'we'/'I').")

    # 2. Mode-Specific Academy Rules
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", stripped) if p.strip()]
    first_line = stripped.splitlines()[0].strip() if stripped.splitlines() else stripped

    if norm_mode == "post":
        if char_count <= 280:
            strengths.append(f"Fits standard 280-character Home Timeline card ({char_count}/280 chars) for crisp >=50% visibility.")
        elif char_count > 600:
            add_finding("LOW", "LONG_POST_FORMAT", f"At {char_count} chars, consider structuring as an X Article or tight 3-post thread for mobile skimmability.", 6)
        if len(first_line) > 140:
            add_finding("LOW", "LONG_HOOK", "Opening line exceeds 140 chars; tighten the first line so Home Timeline scrollers hook immediately.", 6)
        else:
            strengths.append("Opening hook line is punchy and scannable.")

    elif norm_mode == "article":
        long_paras = [idx + 1 for idx, p in enumerate(paragraphs) if len(p.split()) > 75 and not p.startswith(("#", "-", "*", "1."))]
        if long_paras:
            add_finding(
                "MED",
                "MOBILE_WALL_OF_TEXT",
                f"Paragraph(s) {long_paras[:5]} exceed 75 words (>4 mobile lines). Split into 2-4 line blocks for mobile skimmability.",
                min(18, len(long_paras) * 6),
            )
        else:
            strengths.append("Paragraph lengths stay crisp and mobile-skimmable (<=4 lines).")

        heading_count = sum(1 for line in stripped.splitlines() if re.match(r"^\s*(?:#{1,3}\s+\S|[A-Z][^\n]{3,60}:$)", line))
        if word_count >= 250 and heading_count == 0:
            add_finding("MED", "NO_SUBHEADINGS", "Long Article has zero subheadings. Add a subheading every 3-5 paragraphs.", 12)
        elif heading_count >= 2:
            strengths.append(f"Uses {heading_count} clear subheadings for skimmable section pacing.")

        has_bullets = bool(re.search(r"(?:^|\n)\s*(?:[-*+]|\d+\.)\s+\S", stripped))
        if has_bullets:
            strengths.append("Uses bullets or numbered lists instead of dense prose blocks.")
        elif word_count >= 200:
            add_finding("LOW", "NO_LISTS", "Consider converting key takeaways into a crisp bullet or numbered list.", 6)

        if len(paragraphs) >= 2 and _CTA_QUESTION_RE.search(paragraphs[-1]):
            strengths.append("Ends with an active takeaway or reply-sparking close.")
        else:
            add_finding("LOW", "WEAK_CLOSE", "Close with a crisp summary, reply-sparking question, or single concrete action.", 7)

        if not has_conv:
            add_finding("LOW", "STIFF_VOICE", "Voice reads detached; use direct 'you'/'your' framing so readers feel a human voice.", 6)

    elif norm_mode == "exclusive_thread":
        parts = _PAYWALL_SPLIT_RE.split(stripped, maxsplit=1)
        if len(parts) < 2:
            add_finding(
                "MED",
                "MISSING_PAYWALL_MARKER",
                "Mark the subscriber transition with [PAYWALL] so you can verify your 2-3 public post funnel.",
                14,
            )
        else:
            pub_posts = [p.strip() for p in _THREAD_POST_SPLIT_RE.split(parts[0].strip()) if p.strip()]
            locked_posts = [p.strip() for p in _THREAD_POST_SPLIT_RE.split(parts[1].strip()) if p.strip()]
            n_pub, n_lock = len(pub_posts), len(locked_posts)
            if 2 <= n_pub <= 3:
                strengths.append(f"Hits the Exclusive Threads sweet spot: {n_pub} public posts before the inline Subscribe button.")
            elif n_pub < 2:
                add_finding("MED", "TOO_FEW_PUBLIC_POSTS", f"Only {n_pub} public post before paywall; give 2-3 strong posts to prove value first.", 12)
            elif n_pub > 4:
                add_finding("LOW", "TOO_MANY_PUBLIC_POSTS", f"{n_pub} public posts before paywall; cap at 2-3 (4 max) so readers still want to unlock.", 8)
            if n_lock == 0:
                add_finding("HIGH", "EMPTY_LOCKED_SECTION", "Subscriber-only section after [PAYWALL] is empty; over-deliver behind the wall to prevent churn.", 20)
            else:
                strengths.append(f"Delivers {n_lock} subscriber-only post(s) behind the inline Subscribe button.")
            if pub_posts and not re.search(r"\b(below|subscriber|unlock|breakdown|playbook|full|walkthrough|numbers|rest of)\b", pub_posts[-1], re.IGNORECASE):
                add_finding("LOW", "VAGUE_PAYWALL_TRANSITION", "Tell readers explicitly in the final public post what concrete breakdown unlocks below.", 7)

    elif norm_mode == "clip_caption":
        if word_count < 8:
            add_finding("MED", "THIN_CLIP_TAKE", "Add your original take/context so viewers understand the clip even with sound off.", 14)
        elif word_count > 65:
            add_finding("LOW", "LONG_CLIP_CAPTION", "Tighten clip commentary to 1-3 crisp lines so the ~20s clip opens immediately.", 6)
        else:
            strengths.append("Concise sound-off friendly clip framing with original POV.")

    score = max(0, min(100, score))
    if score >= 90:
        grade = "A"
    elif score >= 80:
        grade = "B"
    elif score >= 70:
        grade = "C"
    elif score >= 55:
        grade = "D"
    else:
        grade = "F"

    return {
        "ok": True,
        "contract": X_ACADEMY_CONTRACT,
        "mode": norm_mode,
        "score": score,
        "grade": grade,
        "ocr_eligible_estimate": len(ocr_disqualifiers) == 0,
        "ocr_disqualifiers": ocr_disqualifiers,
        "word_count": word_count,
        "char_count": char_count,
        "read_minutes": read_min,
        "paragraph_count": len(paragraphs),
        "em_dash_count": em_dash_count,
        "filler_hits": filler_hits,
        "hype_hits": hype_hits,
        "trim_target_words": int(round(word_count * 0.75)) if norm_mode == "article" else word_count,
        "findings": findings,
        "strengths": strengths,
        "constitutional": constitutional_metadata(),
    }


# ---------------------------------------------------------------------------
# Interactive Blueprint & 5-Layer Grok Imagine Prompt Builders
# ---------------------------------------------------------------------------

def build_article_blueprint(
    *,
    topic: str,
    audience: str = "engineers and builders",
    core_proof: str = "verified local benchmark results",
    handle: str = "yourhandle",
    subscriber_only: bool = False,
) -> dict[str, Any]:
    """Generate an X Creator Academy 8-step Article blueprint + 5-lever distribution plan."""
    t = str(topic or "Your Core Thesis").strip()
    aud = str(audience or "your target readers").strip()
    proof = str(core_proof or "concrete measured results").strip()
    clean_handle = str(handle or "yourhandle").strip().lstrip("@") or "yourhandle"
    sub_url = f"https://x.com/{clean_handle}/creator-subscriptions/subscribe"

    lines = [
        f"# {t}",
        "",
        f"> **Audience:** {aud} | **Mode:** {'Subscriber-Only Article' if subscriber_only else 'Public Discovery Article'}",
        f"> **Header Visual:** High-contrast 16:9 native capture, chart, or studio visual matching the title.",
        "",
        "## 1. Opening Hook (2-3 Lines)",
        f"Start with the sharp tension or surprising finding behind {t}. Speak directly to {aud} using 'you'/'your'.",
        "",
        "## 2. The Proof First (Show, Don't Just Tell)",
        f"Present {proof} immediately. Embed a real screenshot, chart, or prior X post so readers trust the depth by paragraph 3.",
        "",
        "## 3. Core Breakdown (Subheading Every 3-5 Paragraphs)",
        "- **Key insight 1:** One concrete mechanism (2-4 lines max).",
        "- **Key insight 2:** One measured trade-off or failure mode.",
        "- **Key insight 3:** One repeatable workflow step the reader can run today.",
        "",
        "## 4. Strong Close + Call to Action",
        "- Summarize the 3 concrete takeaways in bullets.",
        "- Ask one sharp question to spark high-signal replies.",
        "- Give readers one action they can test right now.",
    ]
    if subscriber_only:
        lines.extend([
            "",
            "## Subscriber Retention Footer",
            "**Next week:** Preview next week's deep dive here to lock in habit and retention.",
            "",
            "## Public Promotion Teaser + Paywall Card",
            f"Teaser post: Share a 3-5 bullet Table of Contents quoting this Subscriber-only Article and include: {sub_url}",
        ])
    else:
        lines.extend([
            "",
            "## 5-Lever Launch Flywheel",
            "1. **Tease (2-4h before):** Post a 1-line question or data teaser building anticipation.",
            "2. **Pin (24-72h):** Pin the published Article to your profile immediately.",
            "3. **Slice:** Turn 2-3 standout sections into standalone posts linking back to the full Article.",
            "4. **Reply Wave:** Answer early commenters during the first hour to amplify Home Timeline momentum.",
            "5. **Evergreen Reshare:** Quote-reshare this Article whenever a fresh news cycle makes it timely again.",
        ])

    return {
        "ok": True,
        "contract": X_ACADEMY_CONTRACT,
        "kind": "article_blueprint",
        "title": t,
        "subscriber_only": bool(subscriber_only),
        "subscribe_url": sub_url,
        "markdown": "\n".join(lines),
        "constitutional": constitutional_metadata(),
    }


def build_exclusive_thread_blueprint(
    *,
    hook: str,
    proof_point_1: str,
    proof_point_2: str,
    locked_deliverable: str,
    handle: str = "yourhandle",
) -> dict[str, Any]:
    """Generate a 3-public-post -> inline Subscribe paywall Exclusive Thread blueprint."""
    h = str(hook or "The specific result nobody is talking about yet:").strip()
    p1 = str(proof_point_1 or "First concrete data point or framework step proving domain mastery.").strip()
    p2 = str(proof_point_2 or "Second verified insight showing exactly why standard advice breaks.").strip()
    lock = str(locked_deliverable or "Full step-by-step playbook, raw numbers, and exact configuration.").strip()
    clean_handle = str(handle or "yourhandle").strip().lstrip("@") or "yourhandle"
    sub_url = f"https://x.com/{clean_handle}/creator-subscriptions/subscribe"

    text = "\n\n".join([
        f"Post 1 (Public - Everyone):\n{h}\n\nHere is what we measured and how it works:",
        f"Post 2 (Public - Everyone):\n1/ {p1}",
        f"Post 3 (Public - Everyone):\n2/ {p2}\n\nBelow for Subscribers: {lock}",
        "[PAYWALL]",
        f"Post 4 (Subscribers Only - Toggle 'Everyone' -> 'Subscribers'):\nFull breakdown: {lock}",
        "Post 5 (Subscribers Only):\nExact numbers, pitfalls, and reproducible checklist (over-deliver behind the wall to drive retention).",
        f"Follow-Up Public Card (drop after strong reach):\nJust dropped the full subscriber breakdown above. Subscribe on web (0% X platform fee): {sub_url}",
    ])
    return {
        "ok": True,
        "contract": X_ACADEMY_CONTRACT,
        "kind": "exclusive_thread_blueprint",
        "subscribe_url": sub_url,
        "text": text,
        "public_post_count": 3,
        "recommended_cadence": "1 Exclusive Thread per 3-5 regular free posts at Analytics peak hours",
        "constitutional": constitutional_metadata(),
    }


def build_grok_imagine_prompt(
    *,
    mode: str = "text_to_image",
    subject: str = "",
    mood_reference: str = "",
    lighting: str = "",
    camera: str = "",
    finishing: str = "",
    aspect_ratio: str = "16:9",
    quality: str = "Quality Mode",
    motion_or_next: str = "",
    ref_tags: Sequence[str] = (),
) -> dict[str, Any]:
    """Compile a 5-layer Grok Imagine Image / Video / Extend Video prompt following Creator Academy specs."""
    m = str(mode or "text_to_image").strip().lower()
    if m not in ("text_to_image", "ref_to_image", "image_to_video", "text_to_video", "extend_video"):
        m = "text_to_image"
    ar = str(aspect_ratio or "16:9").strip()
    if ar not in ("16:9", "9:16", "3:2", "2:3", "1:1"):
        ar = "16:9"

    clean_refs = [f"@{str(r).strip().lstrip('@')}" for r in ref_tags if str(r).strip()][:7]

    if m == "image_to_video":
        # Academy rule: keep I2V prompts short and motion/camera-focused (model already has the image)
        parts = [p.strip() for p in (motion_or_next or "Subtle organic motion, subject stays crisp", camera or "slow dolly in", lighting) if p and p.strip()]
        prompt = ", ".join(parts)
        guidance = "Image-to-Video rule: lock your still frame first, then keep the video prompt short (motion + camera movement only; do not re-describe the static image)."
    elif m == "extend_video":
        # Academy rule: continuation-only prompt describing what happens next
        parts = [p.strip() for p in (motion_or_next or "The subject moves naturally into the next beat while the camera follows smoothly.", camera) if p and p.strip()]
        prompt = " ".join(parts)
        guidance = "Extend Video rule: select your continuation frame and write only what happens next; Grok preserves lighting, character position, and audio automatically."
    else:
        parts = []
        if clean_refs:
            parts.append(f"Using reference {' '.join(clean_refs)}")
        for piece in (
            subject or "A minimal dark obsidian studio desk with an optical glass prism",
            mood_reference or "editorial documentary aesthetic, crisp cobalt blue and magenta rim accents",
            lighting or "directional key light from camera left with soft architectural shadows",
            camera or "medium wide shot at eye level",
            finishing or "shallow depth of field, subtle film grain, sharp natural texture",
        ):
            if piece and piece.strip():
                parts.append(piece.strip())
        if m == "text_to_video" and motion_or_next.strip():
            parts.append(motion_or_next.strip())
        prompt = ", ".join(parts)
        guidance = (
            "Set aspect ratio before generating. If close but not exact, re-roll 1-2x before rewriting; "
            "use Quality Mode (or Think Harder) when fine detail or legible text matters."
        )

    return {
        "ok": True,
        "contract": X_ACADEMY_CONTRACT,
        "kind": "grok_imagine_prompt",
        "mode": m,
        "aspect_ratio": ar,
        "quality": str(quality or "Quality Mode"),
        "ref_tags": clean_refs,
        "prompt": prompt,
        "guidance": guidance,
        "launch_url": X_GROK_IMAGINE_URL,
        "constitutional": constitutional_metadata(),
    }


# ---------------------------------------------------------------------------
# Monetization Eligibility & Revenue Calculator (OCR + Subscriptions 2.0)
# ---------------------------------------------------------------------------

def evaluate_monetization_readiness(
    *,
    verified_followers: int = 0,
    verified_home_impressions_90d: int = 0,
    total_organic_impressions_90d: int = 0,
    account_age_months: int = 3,
    posted_last_30d: bool = True,
    has_premium: bool = True,
    target_subscribers: int = 100,
    monthly_price_usd: float = 10.0,
    web_checkout_share_pct: float = 80.0,
) -> dict[str, Any]:
    """Compute exact progress toward Original Content Rewards & Creator Subscriptions 2.0 plus Web vs Mobile net take-home."""
    vf = max(0, int(verified_followers))
    vhi = max(0, int(verified_home_impressions_90d))
    toi = max(vhi, int(total_organic_impressions_90d))
    age_m = max(0, int(account_age_months))
    subs = max(0, int(target_subscribers))
    price = max(1.0, float(monthly_price_usd))
    web_pct = max(0.0, min(100.0, float(web_checkout_share_pct)))

    # 1. Original Content Rewards Program
    ocr_vf_pct = min(100.0, round((vf / OCR_MIN_VERIFIED_FOLLOWERS) * 100.0, 1))
    ocr_imp_pct = min(100.0, round((vhi / OCR_MIN_HOME_IMPRESSIONS_90D) * 100.0, 1))
    ocr_vf_gap = max(0, OCR_MIN_VERIFIED_FOLLOWERS - vf)
    ocr_imp_gap = max(0, OCR_MIN_HOME_IMPRESSIONS_90D - vhi)
    ocr_eligible = bool(has_premium and ocr_vf_gap == 0 and ocr_imp_gap == 0)

    # 2. Creator Subscriptions 2.0
    sub_vf_pct = min(100.0, round((vf / SUBS_MIN_VERIFIED_FOLLOWERS) * 100.0, 1))
    sub_imp_pct = min(100.0, round((toi / SUBS_MIN_ORGANIC_IMPRESSIONS_90D) * 100.0, 1))
    sub_vf_gap = max(0, SUBS_MIN_VERIFIED_FOLLOWERS - vf)
    sub_imp_gap = max(0, SUBS_MIN_ORGANIC_IMPRESSIONS_90D - toi)
    sub_age_ok = age_m >= SUBS_MIN_ACCOUNT_AGE_MONTHS
    sub_eligible = bool(has_premium and posted_last_30d and sub_age_ok and sub_vf_gap == 0 and sub_imp_gap == 0)

    # 3. Subscriptions Economics (0% X platform fee; Web vs Mobile app-store fee contrast)
    gross_monthly = round(subs * price, 2)
    web_ratio = web_pct / 100.0
    mob_ratio = 1.0 - web_ratio
    est_net_blended = round(
        gross_monthly * (web_ratio * (1.0 - EST_WEB_PROCESSOR_FEE_RATE) + mob_ratio * (1.0 - EST_MOBILE_STORE_FEE_RATE)),
        2,
    )
    est_net_all_web = round(gross_monthly * (1.0 - EST_WEB_PROCESSOR_FEE_RATE), 2)
    est_net_all_mobile = round(gross_monthly * (1.0 - EST_MOBILE_STORE_FEE_RATE), 2)
    web_lift_monthly = round(est_net_all_web - est_net_all_mobile, 2)
    months_to_stripe_min = (
        0 if est_net_blended <= 0 else int(math.ceil(SUBS_STRIPE_MIN_PAYOUT_USD / est_net_blended))
    )

    return {
        "ok": True,
        "contract": X_ACADEMY_CONTRACT,
        "original_content_rewards": {
            "eligible_estimate": ocr_eligible,
            "verified_followers": vf,
            "verified_followers_target": OCR_MIN_VERIFIED_FOLLOWERS,
            "verified_followers_gap": ocr_vf_gap,
            "verified_followers_pct": ocr_vf_pct,
            "verified_home_impressions_90d": vhi,
            "verified_home_impressions_target": OCR_MIN_HOME_IMPRESSIONS_90D,
            "verified_home_impressions_gap": ocr_imp_gap,
            "verified_home_impressions_pct": ocr_imp_pct,
            "daily_home_impressions_needed_30d": int(math.ceil(ocr_imp_gap / 30.0)) if ocr_imp_gap else 0,
            "daily_home_impressions_needed_90d": int(math.ceil(ocr_imp_gap / 90.0)) if ocr_imp_gap else 0,
            "payout_cadence": "biweekly",
            "note": "Reply impressions are excluded from the 500,000 90-day Verified Home Timeline threshold.",
        },
        "creator_subscriptions": {
            "eligible_estimate": sub_eligible,
            "verified_followers": vf,
            "verified_followers_target": SUBS_MIN_VERIFIED_FOLLOWERS,
            "verified_followers_gap": sub_vf_gap,
            "verified_followers_pct": sub_vf_pct,
            "organic_impressions_90d": toi,
            "organic_impressions_target": SUBS_MIN_ORGANIC_IMPRESSIONS_90D,
            "organic_impressions_gap": sub_imp_gap,
            "organic_impressions_pct": sub_imp_pct,
            "account_age_ok": sub_age_ok,
            "posted_last_30d": bool(posted_last_30d),
            "x_platform_fee_pct": 0.0,
            "stripe_min_payout_usd": SUBS_STRIPE_MIN_PAYOUT_USD,
            "settle_days_after_month_end": SUBS_PAYOUT_SETTLE_DAYS,
            "gross_monthly_usd": gross_monthly,
            "est_net_blended_monthly_usd": est_net_blended,
            "est_net_all_web_monthly_usd": est_net_all_web,
            "est_net_all_mobile_monthly_usd": est_net_all_mobile,
            "est_web_vs_mobile_monthly_gain_usd": web_lift_monthly,
            "months_to_min_payout": months_to_stripe_min,
            "fee_disclaimer": "Illustrative estimates using 0% X platform fee, ~3% web card processing, and ~30% mobile app-store fee.",
        },
        "constitutional": constitutional_metadata(),
    }


# ---------------------------------------------------------------------------
# Persistent Local State Store (Survives GEM App Center Offload / Restore)
# ---------------------------------------------------------------------------

def _utc_now_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def default_x_academy_data_dir(store_root: Path | None = None) -> Path:
    root = Path(store_root or DEFAULT_STORE_ROOT)
    return root / "app-data" / X_ACADEMY_APP_ID


class XAcademyStateStore:
    """Atomic, 0600-hardened local progress and saved-draft store inside GEM App Center app-data."""

    def __init__(self, data_dir: Path | None = None) -> None:
        self.data_dir: Path = Path(data_dir or default_x_academy_data_dir())
        self.state_path: Path = self.data_dir / "state.json"

    def _empty_state(self) -> dict[str, Any]:
        return {
            "contract": X_ACADEMY_CONTRACT,
            "updated_at": _utc_now_iso(),
            "handle": "",
            "completed_modules": [],
            "checked_items": {},  # module_id -> list[int]
            "saved_items": [],    # list[{id, kind, title, created_at, content}]
            "monetization_snapshot": {
                "verified_followers": 0,
                "verified_home_impressions_90d": 0,
                "total_organic_impressions_90d": 0,
                "account_age_months": 6,
                "target_subscribers": 100,
                "monthly_price_usd": 10.0,
                "web_checkout_share_pct": 80.0,
            },
        }

    def load(self) -> dict[str, Any]:
        st = self._empty_state()
        try:
            if self.state_path.is_file():
                raw = json.loads(self.state_path.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    st["handle"] = str(raw.get("handle") or "").strip()[:48]
                    if isinstance(raw.get("completed_modules"), list):
                        st["completed_modules"] = sorted(
                            {str(m) for m in raw["completed_modules"] if str(m) in X_ACADEMY_BY_ID}
                        )
                    if isinstance(raw.get("checked_items"), dict):
                        cleaned: dict[str, list[int]] = {}
                        for mid, idxs in raw["checked_items"].items():
                            if mid in X_ACADEMY_BY_ID and isinstance(idxs, list):
                                max_i = len(X_ACADEMY_BY_ID[mid].checklist)
                                cleaned[mid] = sorted({int(i) for i in idxs if isinstance(i, int) and 0 <= i < max_i})
                        st["checked_items"] = cleaned
                    if isinstance(raw.get("saved_items"), list):
                        st["saved_items"] = [it for it in raw["saved_items"] if isinstance(it, dict)][:100]
                    if isinstance(raw.get("monetization_snapshot"), dict):
                        st["monetization_snapshot"].update(raw["monetization_snapshot"])
                    st["updated_at"] = str(raw.get("updated_at") or st["updated_at"])
        except Exception:
            pass
        return st

    def save(self, state: Mapping[str, Any]) -> dict[str, Any]:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        out = dict(state)
        out["contract"] = X_ACADEMY_CONTRACT
        out["updated_at"] = _utc_now_iso()
        raw = json.dumps(out, indent=2, ensure_ascii=True).encode("utf-8") + b"\n"
        fd, tmp_name = tempfile.mkstemp(prefix=".xax_state.", suffix=".tmp", dir=str(self.data_dir))
        tmp_path = Path(tmp_name)
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(raw)
                fh.flush()
                os.fsync(fh.fileno())
            os.chmod(str(tmp_path), 0o600)
            os.replace(str(tmp_path), str(self.state_path))
        except Exception:
            tmp_path.unlink(missing_ok=True)
            raise
        return out

    def toggle_checklist_item(self, module_id: str, index: int, checked: bool) -> dict[str, Any]:
        if module_id not in X_ACADEMY_BY_ID:
            return self.load()
        mod = X_ACADEMY_BY_ID[module_id]
        st = self.load()
        cur = set(st["checked_items"].get(module_id, []))
        if 0 <= index < len(mod.checklist):
            if checked:
                cur.add(index)
            else:
                cur.discard(index)
        st["checked_items"][module_id] = sorted(cur)
        done = set(st["completed_modules"])
        if len(cur) >= len(mod.checklist):
            done.add(module_id)
        else:
            done.discard(module_id)
        st["completed_modules"] = sorted(done)
        return self.save(st)

    def mark_module_complete(self, module_id: str, completed: bool = True) -> dict[str, Any]:
        if module_id not in X_ACADEMY_BY_ID:
            return self.load()
        mod = X_ACADEMY_BY_ID[module_id]
        st = self.load()
        done = set(st["completed_modules"])
        if completed:
            done.add(module_id)
            st["checked_items"][module_id] = list(range(len(mod.checklist)))
        else:
            done.discard(module_id)
            st["checked_items"][module_id] = []
        st["completed_modules"] = sorted(done)
        return self.save(st)

    def save_vault_item(self, *, kind: str, title: str, content: str) -> dict[str, Any]:
        st = self.load()
        item_id = f"xax_{int(datetime.datetime.now(datetime.timezone.utc).timestamp() * 1000)}"
        rec = {
            "id": item_id,
            "kind": str(kind or "draft")[:32],
            "title": str(title or "Untitled Draft").strip()[:96] or "Untitled Draft",
            "created_at": _utc_now_iso(),
            "content": str(content or "")[:24000],
        }
        items = [rec] + list(st.get("saved_items") or [])
        st["saved_items"] = items[:100]
        self.save(st)
        return rec

    def delete_vault_item(self, item_id: str) -> bool:
        st = self.load()
        before = len(st.get("saved_items") or [])
        st["saved_items"] = [it for it in (st.get("saved_items") or []) if str(it.get("id")) != str(item_id)]
        if len(st["saved_items"]) == before:
            return False
        self.save(st)
        return True

    def summary(self) -> dict[str, Any]:
        st = self.load()
        total_mods = len(X_ACADEMY_CURRICULUM)
        done_mods = len(st["completed_modules"])
        total_checks = sum(len(m.checklist) for m in X_ACADEMY_CURRICULUM)
        done_checks = sum(len(st["checked_items"].get(m.module_id, [])) for m in X_ACADEMY_CURRICULUM)
        return {
            "completed_modules": done_mods,
            "total_modules": total_mods,
            "checked_items": done_checks,
            "total_check_items": total_checks,
            "checklist_pct": round((done_checks / total_checks) * 100.0, 1) if total_checks else 0.0,
            "saved_count": len(st.get("saved_items") or []),
            "data_dir": str(self.data_dir),
        }


# ---------------------------------------------------------------------------
# Native Theme-Neutral GTK3 App View (`GemXAcademyXpertView`)
# ---------------------------------------------------------------------------

class GemXAcademyXpertView:
    """Native GTK3 5-tab X.com Creator Academy mastery & production workbench for GEM OS."""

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
        self.store = XAcademyStateStore(data_dir=data_dir)
        self._active_tab = "curriculum"
        self._active_track = "all"
        self._selected_module_id = X_ACADEMY_CURRICULUM[0].module_id
        self._nav_btns: dict[str, Any] = {}
        self._track_btns: dict[str, Any] = {}
        self._mod_rows: dict[str, Any] = {}

        self.widget = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.widget.get_style_context().add_class("gem-xax-shell")

        # ---- Top Header Banner ----
        hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        hdr.get_style_context().add_class("gem-xax-header")

        title_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        t_lbl = Gtk.Label(label="X Academy Xpert", xalign=0)
        t_lbl.get_style_context().add_class("gem-xax-title")
        s_lbl = Gtk.Label(
            label="All 12 X.com Creator Academy Guides (6 Tools + 6 Monetization) · 0-Token Auditor, Blueprints & Calculator",
            xalign=0,
        )
        s_lbl.set_line_wrap(True)
        s_lbl.get_style_context().add_class("gem-xax-sub")
        title_col.pack_start(t_lbl, False, False, 0)
        title_col.pack_start(s_lbl, False, False, 0)
        hdr.pack_start(title_col, True, True, 0)

        right_col = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.mastery_badge = Gtk.Label(label="0/12 Modules · 0%")
        self.mastery_badge.get_style_context().add_class("gem-xax-chip")
        self.mastery_badge.get_style_context().add_class("gem-xax-chip-pink")
        right_col.pack_start(self.mastery_badge, False, False, 0)

        for lbl, url in (
            ("Academy", X_CREATOR_ACADEMY_URL),
            ("Live Studio", X_LIVE_STUDIO_URL),
            ("Imagine", X_GROK_IMAGINE_URL),
        ):
            b = Gtk.Button(label=lbl)
            b.set_can_focus(False)
            b.get_style_context().add_class("gem-xax-btn")
            b.set_tooltip_text(f"Open {url} in GEM Browser")
            b.connect("clicked", lambda _w, u=url: self._open_url(u))
            right_col.pack_start(b, False, False, 0)
        hdr.pack_end(right_col, False, False, 0)
        self.widget.pack_start(hdr, False, False, 0)

        # ---- Tab Bar ----
        nav_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        for tab_id, tab_label in (
            ("curriculum", "Curriculum (12)"),
            ("auditor", "Draft Auditor"),
            ("studio", "Blueprints & Grok Lab"),
            ("monetization", "Monetization Calc"),
            ("vault", "Saved Vault"),
        ):
            btn = Gtk.Button(label=tab_label)
            btn.set_can_focus(False)
            btn.get_style_context().add_class("gem-xax-nav-btn")
            btn.connect("clicked", lambda _w, tid=tab_id: self.select_tab(tid))
            nav_row.pack_start(btn, False, False, 0)
            self._nav_btns[tab_id] = btn
        self.widget.pack_start(nav_row, False, False, 0)

        # ---- Main Stack ----
        self.stack = Gtk.Stack()
        self.stack.set_transition_type(Gtk.StackTransitionType.NONE)
        self.stack.add_named(self._build_curriculum_tab(), "curriculum")
        self.stack.add_named(self._build_auditor_tab(), "auditor")
        self.stack.add_named(self._build_studio_tab(), "studio")
        self.stack.add_named(self._build_monetization_tab(), "monetization")
        self.stack.add_named(self._build_vault_tab(), "vault")
        self.widget.pack_start(self.stack, True, True, 0)

        # ---- Footer Status ----
        self.status_lbl = Gtk.Label(
            label="Offline 0-token X Creator mastery workbench · Persistent data stored inside GEM App Center app-data.",
            xalign=0,
        )
        self.status_lbl.get_style_context().add_class("gem-xax-sub")
        self.widget.pack_end(self.status_lbl, False, False, 0)

        self.select_tab("curriculum")
        self.refresh()

    def _emit_status(self, msg: str) -> None:
        self.status_lbl.set_text(msg)
        if self._on_status is not None:
            try:
                self._on_status(msg)
            except Exception:
                pass

    def _open_url(self, url: str) -> None:
        if os.environ.get("PYTEST_CURRENT_TEST") or os.environ.get("GEM_NO_EXTERNAL_LAUNCH") == "1":
            self._emit_status(f"Browser link ready: {url}")
            return
        if self._on_open_url is not None:
            self._on_open_url(url)
        else:
            self._emit_status(f"Open in GEM Browser: {url}")

    def _copy_clipboard(self, text: str, label: str = "Output") -> None:
        try:
            cb = self._Gtk.Clipboard.get(self._Gdk.SELECTION_CLIPBOARD)
            cb.set_text(text, -1)
            self._emit_status(f"Copied {label} to clipboard ({len(text)} chars).")
        except Exception:
            self._emit_status(f"{label} ready ({len(text)} chars).")

    def select_tab(self, tab_id: str) -> None:
        self._active_tab = tab_id
        for tid, btn in self._nav_btns.items():
            sc = btn.get_style_context()
            sc.add_class("gem-xax-nav-active") if tid == tab_id else sc.remove_class("gem-xax-nav-active")
        self.stack.set_visible_child_name(tab_id)
        if tab_id == "vault":
            self._refresh_vault()
        elif tab_id == "monetization":
            self._recompute_monetization()

    # ---- Tab 1: 12-Module Curriculum ----

    def _build_curriculum_tab(self) -> Any:
        Gtk = self._Gtk
        paned = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)

        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        left.set_size_request(295, -1)

        filter_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        for tid, lbl in (("all", "All (12)"), ("tools", "Tools (6)"), ("monetization", "Monetization (6)")):
            b = Gtk.Button(label=lbl)
            b.set_can_focus(False)
            b.get_style_context().add_class("gem-xax-btn")
            b.connect("clicked", lambda _w, tr=tid: self._select_track(tr))
            filter_row.pack_start(b, True, True, 0)
            self._track_btns[tid] = b
        left.pack_start(filter_row, False, False, 0)

        self.curr_search = Gtk.Entry()
        self.curr_search.set_placeholder_text("Filter guides (articles, grok, clip, rewards)...")
        self.curr_search.connect("changed", lambda *_: self._refresh_module_list())
        left.pack_start(self.curr_search, False, False, 0)

        sc_left = Gtk.ScrolledWindow()
        sc_left.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.mod_list_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        sc_left.add(self.mod_list_box)
        left.pack_start(sc_left, True, True, 0)
        paned.pack_start(left, False, False, 0)

        sc_right = Gtk.ScrolledWindow()
        sc_right.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.mod_detail_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.mod_detail_box.get_style_context().add_class("gem-xax-card")
        sc_right.add(self.mod_detail_box)
        paned.pack_start(sc_right, True, True, 0)
        return paned

    def _select_track(self, track: str) -> None:
        self._active_track = track
        for tr, btn in self._track_btns.items():
            sc = btn.get_style_context()
            sc.add_class("gem-xax-btn-primary") if tr == track else sc.remove_class("gem-xax-btn-primary")
        self._refresh_module_list()

    def _refresh_module_list(self) -> None:
        Gtk = self._Gtk
        for ch in list(self.mod_list_box.get_children()):
            self.mod_list_box.remove(ch)
        self._mod_rows.clear()

        st = self.store.load()
        done_set = set(st.get("completed_modules") or [])
        q = self.curr_search.get_text().strip().lower()

        for mod in X_ACADEMY_CURRICULUM:
            if self._active_track != "all" and mod.track != self._active_track:
                continue
            hay = " ".join((mod.title, mod.subtitle, mod.track, *mod.key_specs)).lower()
            if q and q not in hay:
                continue
            btn = Gtk.Button()
            btn.set_can_focus(False)
            btn.get_style_context().add_class("gem-xax-mod-row")
            if mod.module_id == self._selected_module_id:
                btn.get_style_context().add_class("gem-xax-mod-selected")
            row = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            mark = "[DONE] " if mod.module_id in done_set else ""
            top_l = Gtk.Label(label=f"{mark}{mod.number:02d}. {mod.title}", xalign=0)
            top_l.set_ellipsize(self._Pango.EllipsizeMode.END)
            top_l.get_style_context().add_class("gem-xax-section-hdr")
            checked_n = len(st.get("checked_items", {}).get(mod.module_id, []))
            sub_l = Gtk.Label(
                label=f"{mod.track.title()} · {mod.read_minutes}m · {checked_n}/{len(mod.checklist)} checks",
                xalign=0,
            )
            sub_l.get_style_context().add_class("gem-xax-sub")
            row.pack_start(top_l, False, False, 0)
            row.pack_start(sub_l, False, False, 0)
            btn.add(row)
            btn.connect("clicked", lambda _w, mid=mod.module_id: self.select_module(mid))
            self.mod_list_box.pack_start(btn, False, False, 0)
            self._mod_rows[mod.module_id] = btn
        self.mod_list_box.show_all()

    def select_module(self, module_id: str) -> None:
        if module_id not in X_ACADEMY_BY_ID:
            return
        self._selected_module_id = module_id
        self._refresh_module_list()
        self._render_module_detail()

    def _render_module_detail(self) -> None:
        Gtk = self._Gtk
        for ch in list(self.mod_detail_box.get_children()):
            self.mod_detail_box.remove(ch)

        mod = X_ACADEMY_BY_ID[self._selected_module_id]
        st = self.store.load()
        checked = set(st.get("checked_items", {}).get(mod.module_id, []))
        is_done = mod.module_id in set(st.get("completed_modules") or [])

        head_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        t_lbl = Gtk.Label(label=f"{mod.number:02d}. {mod.title}", xalign=0)
        t_lbl.get_style_context().add_class("gem-xax-title")
        head_row.pack_start(t_lbl, True, True, 0)

        done_btn = Gtk.Button(label="Mark Incomplete" if is_done else "Mark Complete")
        done_btn.set_can_focus(False)
        done_btn.get_style_context().add_class("gem-xax-btn-primary" if not is_done else "gem-xax-btn")
        done_btn.connect("clicked", lambda *_: self._toggle_module_done(mod.module_id, not is_done))
        head_row.pack_end(done_btn, False, False, 0)

        open_btn = Gtk.Button(label="Open Guide on X")
        open_btn.set_can_focus(False)
        open_btn.get_style_context().add_class("gem-xax-btn")
        open_btn.connect("clicked", lambda *_: self._open_url(mod.official_url))
        head_row.pack_end(open_btn, False, False, 0)
        self.mod_detail_box.pack_start(head_row, False, False, 0)

        sub = Gtk.Label(label=mod.subtitle, xalign=0)
        sub.set_line_wrap(True)
        sub.get_style_context().add_class("gem-xax-sub")
        self.mod_detail_box.pack_start(sub, False, False, 0)

        # Spec chips
        chips = Gtk.FlowBox()
        chips.set_selection_mode(Gtk.SelectionMode.NONE)
        chips.set_row_spacing(4)
        chips.set_column_spacing(6)
        chip_cls = "gem-xax-chip-blue" if mod.accent == "blue" else "gem-xax-chip-pink"
        for sp in mod.key_specs:
            cl = Gtk.Label(label=sp)
            cl.get_style_context().add_class("gem-xax-chip")
            cl.get_style_context().add_class(chip_cls)
            chips.add(cl)
        self.mod_detail_box.pack_start(chips, False, False, 0)

        # Core principles
        p_hdr = Gtk.Label(label="Core Playbook Mechanics", xalign=0)
        p_hdr.get_style_context().add_class("gem-xax-section-hdr")
        self.mod_detail_box.pack_start(p_hdr, False, False, 0)
        for idx, principle in enumerate(mod.principles, start=1):
            pl = Gtk.Label(label=f"{idx}. {principle}", xalign=0)
            pl.set_line_wrap(True)
            pl.set_selectable(True)
            self.mod_detail_box.pack_start(pl, False, False, 0)

        # Actionable checklist (persisted!)
        c_hdr = Gtk.Label(label="Execution Checklist (Saved Locally)", xalign=0)
        c_hdr.get_style_context().add_class("gem-xax-section-hdr")
        self.mod_detail_box.pack_start(c_hdr, False, False, 0)
        for idx, item in enumerate(mod.checklist):
            cb = Gtk.CheckButton(label=item)
            cb.set_active(idx in checked)
            cb.connect("toggled", lambda w, m=mod.module_id, i=idx: self._on_check_toggled(m, i, w.get_active()))
            self.mod_detail_box.pack_start(cb, False, False, 0)

        # Pitfalls & disqualifiers
        w_hdr = Gtk.Label(label="Pitfalls & Disqualifiers to Avoid", xalign=0)
        w_hdr.get_style_context().add_class("gem-xax-section-hdr")
        self.mod_detail_box.pack_start(w_hdr, False, False, 0)
        for pit in mod.pitfalls:
            wl = Gtk.Label(label=f"! {pit}", xalign=0)
            wl.set_line_wrap(True)
            wl.get_style_context().add_class("gem-xax-sub")
            self.mod_detail_box.pack_start(wl, False, False, 0)

        self.mod_detail_box.show_all()

    def _on_check_toggled(self, module_id: str, index: int, active: bool) -> None:
        self.store.toggle_checklist_item(module_id, index, active)
        self._update_mastery_badge()
        self._refresh_module_list()

    def _toggle_module_done(self, module_id: str, completed: bool) -> None:
        self.store.mark_module_complete(module_id, completed)
        self._update_mastery_badge()
        self._refresh_module_list()
        self._render_module_detail()
        self._emit_status(f"Updated module '{module_id}' completion state.")

    # ---- Tab 2: 0-Token Draft & Originality Auditor ----

    def _build_auditor_tab(self) -> Any:
        Gtk = self._Gtk
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)

        ctrl = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        ctrl.pack_start(Gtk.Label(label="Format:"), False, False, 0)
        self.audit_mode_combo = Gtk.ComboBoxText()
        for mid, mlbl in (
            ("post", "Standard X Post"),
            ("article", "X Article (Long-Form)"),
            ("exclusive_thread", "Exclusive Thread (Use [PAYWALL])"),
            ("clip_caption", "Native Clip Caption"),
        ):
            self.audit_mode_combo.append(mid, mlbl)
        self.audit_mode_combo.set_active_id("post")
        ctrl.pack_start(self.audit_mode_combo, False, False, 0)

        run_btn = Gtk.Button(label="Audit Draft (0 Tokens)")
        run_btn.set_can_focus(False)
        run_btn.get_style_context().add_class("gem-xax-btn-primary")
        run_btn.connect("clicked", lambda *_: self.run_audit_now())
        ctrl.pack_start(run_btn, False, False, 0)

        save_btn = Gtk.Button(label="Save to Vault")
        save_btn.set_can_focus(False)
        save_btn.get_style_context().add_class("gem-xax-btn")
        save_btn.connect("clicked", lambda *_: self._save_auditor_draft())
        ctrl.pack_end(save_btn, False, False, 0)
        box.pack_start(ctrl, False, False, 0)

        split = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        sc_in = Gtk.ScrolledWindow()
        sc_in.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        self.audit_text_view = Gtk.TextView()
        self.audit_text_view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self.audit_text_view.get_buffer().set_text(
            "Nuclide Research |||\n\n"
            "We tested 5 independent open-weight models on 100 unseen OpenAI math and coding problems with 0 oracle leaks.\n\n"
            "Accuracy rose from 61% to 91% (+30 pp) while freezing base weights at 0.0 drift.\n\n"
            "What benchmark should we audit next?"
        )
        sc_in.add(self.audit_text_view)
        split.pack_start(sc_in, True, True, 0)

        sc_out = Gtk.ScrolledWindow()
        sc_out.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        sc_out.set_size_request(360, -1)
        self.audit_out_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.audit_out_box.get_style_context().add_class("gem-xax-card")
        sc_out.add(self.audit_out_box)
        split.pack_start(sc_out, False, False, 0)

        box.pack_start(split, True, True, 0)
        self.run_audit_now()
        return box

    def run_audit_now(self) -> dict[str, Any]:
        Gtk = self._Gtk
        buf = self.audit_text_view.get_buffer()
        txt = buf.get_text(buf.get_start_iter(), buf.get_end_iter(), False)
        mode = self.audit_mode_combo.get_active_id() or "post"
        res = audit_x_draft(txt, mode=mode)
        self._last_audit = res

        for ch in list(self.audit_out_box.get_children()):
            self.audit_out_box.remove(ch)

        top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        sc_lbl = Gtk.Label(label=f"Score: {res['score']}/100 (Grade {res['grade']})", xalign=0)
        sc_lbl.get_style_context().add_class("gem-xax-title")
        top.pack_start(sc_lbl, True, True, 0)

        ocr_lbl = Gtk.Label(label="OCR Clean" if res["ocr_eligible_estimate"] else "OCR Risk")
        ocr_lbl.get_style_context().add_class("gem-xax-chip")
        ocr_lbl.get_style_context().add_class("gem-xax-chip-ok" if res["ocr_eligible_estimate"] else "gem-xax-chip-warn")
        top.pack_end(ocr_lbl, False, False, 0)
        self.audit_out_box.pack_start(top, False, False, 0)

        meta = Gtk.Label(
            label=f"{res['word_count']} words · {res['char_count']} chars · {res['read_minutes']}m read · {res['em_dash_count']} em dashes",
            xalign=0,
        )
        meta.get_style_context().add_class("gem-xax-sub")
        self.audit_out_box.pack_start(meta, False, False, 0)

        if res["findings"]:
            fh = Gtk.Label(label="Actionable Fixes", xalign=0)
            fh.get_style_context().add_class("gem-xax-section-hdr")
            self.audit_out_box.pack_start(fh, False, False, 0)
            for f in res["findings"]:
                fl = Gtk.Label(label=f"[{f['severity']}] {f['message']}", xalign=0)
                fl.set_line_wrap(True)
                self.audit_out_box.pack_start(fl, False, False, 0)

        if res["strengths"]:
            sh = Gtk.Label(label="Verified Strengths", xalign=0)
            sh.get_style_context().add_class("gem-xax-section-hdr")
            self.audit_out_box.pack_start(sh, False, False, 0)
            for s in res["strengths"]:
                sl = Gtk.Label(label=f"+ {s}", xalign=0)
                sl.set_line_wrap(True)
                sl.get_style_context().add_class("gem-xax-sub")
                self.audit_out_box.pack_start(sl, False, False, 0)

        self.audit_out_box.show_all()
        return res

    def _save_auditor_draft(self) -> None:
        buf = self.audit_text_view.get_buffer()
        txt = buf.get_text(buf.get_start_iter(), buf.get_end_iter(), False).strip()
        if not txt:
            self._emit_status("Nothing to save.")
            return
        mode = self.audit_mode_combo.get_active_id() or "post"
        first = txt.splitlines()[0][:64]
        self.store.save_vault_item(kind=f"audit_{mode}", title=first, content=txt)
        self._update_mastery_badge()
        self._emit_status(f"Saved {mode} draft to X Academy Vault.")

    # ---- Tab 3: Blueprint & 5-Layer Grok Imagine Lab ----

    def _build_studio_tab(self) -> Any:
        Gtk = self._Gtk
        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)

        form = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        form.set_size_request(360, -1)
        form.get_style_context().add_class("gem-xax-card")

        form.pack_start(Gtk.Label(label="Generator Type", xalign=0), False, False, 0)
        self.studio_kind = Gtk.ComboBoxText()
        for kid, klbl in (
            ("article", "X Article Blueprint (8-Step + 5-Lever Plan)"),
            ("exclusive_thread", "Exclusive Thread Funnel (3 Public -> Paywall)"),
            ("grok_image", "Grok Imagine: 5-Layer Image Prompt"),
            ("grok_i2v", "Grok Imagine: Image-to-Video (Short Motion)"),
            ("grok_extend", "Grok Imagine: Extend Video Continuation"),
        ):
            self.studio_kind.append(kid, klbl)
        self.studio_kind.set_active_id("article")
        form.pack_start(self.studio_kind, False, False, 0)

        self.st_f1 = Gtk.Entry()
        self.st_f1.set_placeholder_text("Topic / Hook / Concrete Subject")
        self.st_f1.set_text("Why Local AI Calibration Beats Guessing at Scale")
        self.st_f2 = Gtk.Entry()
        self.st_f2.set_placeholder_text("Audience / Proof #1 / Visual Reference Mood")
        self.st_f2.set_text("AI engineers & systems researchers")
        self.st_f3 = Gtk.Entry()
        self.st_f3.set_placeholder_text("Core Proof / Proof #2 / Light Source")
        self.st_f3.set_text("91/100 blind OpenAI accuracy with 0.0 base drift")
        self.st_f4 = Gtk.Entry()
        self.st_f4.set_placeholder_text("Locked Deliverable / Camera Move & Motion")
        self.st_f4.set_text("Complete C99 control architecture + exact reproducible config")
        self.st_handle = Gtk.Entry()
        self.st_handle.set_placeholder_text("X handle (without @) or Aspect Ratio (16:9)")
        self.st_handle.set_text("nicholasplus")

        for lbl, ent in (
            ("Subject / Topic / Hook", self.st_f1),
            ("Audience / Mood Ref / Proof 1", self.st_f2),
            ("Proof / Light Source / Proof 2", self.st_f3),
            ("Locked Deliverable / Camera & Motion", self.st_f4),
            ("Handle (or 16:9 / 9:16 for Imagine)", self.st_handle),
        ):
            fl = Gtk.Label(label=lbl, xalign=0)
            fl.get_style_context().add_class("gem-xax-sub")
            form.pack_start(fl, False, False, 0)
            form.pack_start(ent, False, False, 0)

        self.st_sub_only = Gtk.CheckButton(label="Subscriber-Only Article (add retention footer + paywall URL)")
        form.pack_start(self.st_sub_only, False, False, 0)

        btn_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        gen_btn = Gtk.Button(label="Generate")
        gen_btn.set_can_focus(False)
        gen_btn.get_style_context().add_class("gem-xax-btn-primary")
        gen_btn.connect("clicked", lambda *_: self.generate_studio_output())
        copy_btn = Gtk.Button(label="Copy")
        copy_btn.set_can_focus(False)
        copy_btn.get_style_context().add_class("gem-xax-btn")
        copy_btn.connect("clicked", lambda *_: self._copy_clipboard(self._studio_output_text(), "Blueprint"))
        save_btn = Gtk.Button(label="Save")
        save_btn.set_can_focus(False)
        save_btn.get_style_context().add_class("gem-xax-btn")
        save_btn.connect("clicked", lambda *_: self._save_studio_output())
        btn_row.pack_start(gen_btn, True, True, 0)
        btn_row.pack_start(copy_btn, False, False, 0)
        btn_row.pack_start(save_btn, False, False, 0)
        form.pack_start(btn_row, False, False, 0)
        box.pack_start(form, False, False, 0)

        sc_out = Gtk.ScrolledWindow()
        sc_out.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        self.studio_out_tv = Gtk.TextView()
        self.studio_out_tv.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self.studio_out_tv.get_style_context().add_class("gem-xax-mono")
        sc_out.add(self.studio_out_tv)
        box.pack_start(sc_out, True, True, 0)

        self.generate_studio_output()
        return box

    def _studio_output_text(self) -> str:
        buf = self.studio_out_tv.get_buffer()
        return buf.get_text(buf.get_start_iter(), buf.get_end_iter(), False)

    def generate_studio_output(self) -> dict[str, Any]:
        kind = self.studio_kind.get_active_id() or "article"
        f1 = self.st_f1.get_text().strip()
        f2 = self.st_f2.get_text().strip()
        f3 = self.st_f3.get_text().strip()
        f4 = self.st_f4.get_text().strip()
        h = self.st_handle.get_text().strip()
        ar = h if h in ("16:9", "9:16", "3:2", "2:3", "1:1") else "16:9"

        if kind == "article":
            res = build_article_blueprint(
                topic=f1, audience=f2, core_proof=f3, handle=h, subscriber_only=self.st_sub_only.get_active()
            )
            txt = res["markdown"]
        elif kind == "exclusive_thread":
            res = build_exclusive_thread_blueprint(
                hook=f1, proof_point_1=f2, proof_point_2=f3, locked_deliverable=f4, handle=h
            )
            txt = res["text"]
        elif kind == "grok_image":
            res = build_grok_imagine_prompt(
                mode="text_to_image", subject=f1, mood_reference=f2, lighting=f3, camera=f4, aspect_ratio=ar
            )
            txt = f"[Grok Imagine Image · {res['aspect_ratio']} · {res['quality']}]\n\n{res['prompt']}\n\nTip: {res['guidance']}"
        elif kind == "grok_i2v":
            res = build_grok_imagine_prompt(
                mode="image_to_video", motion_or_next=f4 or f1, lighting=f3, aspect_ratio=ar, quality="720p"
            )
            txt = f"[Grok Imagine Image-to-Video · {res['aspect_ratio']} · {res['quality']}]\n\n{res['prompt']}\n\nTip: {res['guidance']}"
        else:
            res = build_grok_imagine_prompt(
                mode="extend_video", motion_or_next=f4 or f1, aspect_ratio=ar, quality="720p"
            )
            txt = f"[Grok Imagine Extend Video · {res['aspect_ratio']}]\n\n{res['prompt']}\n\nTip: {res['guidance']}"

        self.studio_out_tv.get_buffer().set_text(txt)
        return res

    def _save_studio_output(self) -> None:
        txt = self._studio_output_text().strip()
        if not txt:
            return
        kind = self.studio_kind.get_active_id() or "blueprint"
        title = self.st_f1.get_text().strip()[:72] or f"Generated {kind}"
        self.store.save_vault_item(kind=kind, title=title, content=txt)
        self._update_mastery_badge()
        self._emit_status(f"Saved '{title}' to X Academy Vault.")

    # ---- Tab 4: Monetization Eligibility & Revenue Calculator ----

    def _build_monetization_tab(self) -> Any:
        Gtk = self._Gtk
        st = self.store.load().get("monetization_snapshot") or {}
        outer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)

        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        left.set_size_request(340, -1)
        left.get_style_context().add_class("gem-xax-card")
        lh = Gtk.Label(label="Your Account Inputs", xalign=0)
        lh.get_style_context().add_class("gem-xax-section-hdr")
        left.pack_start(lh, False, False, 0)

        def _spin(val: float, lo: float, hi: float, step: float, digits: int = 0) -> Any:
            adj = Gtk.Adjustment(value=val, lower=lo, upper=hi, step_increment=step, page_increment=step * 10)
            sb = Gtk.SpinButton(adjustment=adj, climb_rate=1.0, digits=digits)
            sb.connect("value-changed", lambda *_: self._recompute_monetization())
            return sb

        self.m_vf = _spin(float(st.get("verified_followers", 0)), 0, 10_000_000, 50)
        self.m_vhi = _spin(float(st.get("verified_home_impressions_90d", 0)), 0, 500_000_000, 25_000)
        self.m_toi = _spin(float(st.get("total_organic_impressions_90d", 0)), 0, 500_000_000, 100_000)
        self.m_age = _spin(float(st.get("account_age_months", 6)), 0, 240, 1)
        self.m_subs = _spin(float(st.get("target_subscribers", 100)), 0, 1_000_000, 10)
        self.m_price = _spin(float(st.get("monthly_price_usd", 10.0)), 1, 500, 1, digits=2)
        self.m_web_pct = _spin(float(st.get("web_checkout_share_pct", 80.0)), 0, 100, 5, digits=0)

        for lbl, w in (
            ("Verified Followers (500 OCR / 2,000 Subs)", self.m_vf),
            ("90d Verified Home Impressions (Non-Reply, 500K OCR)", self.m_vhi),
            ("90d Organic Impressions (5M Subs 2.0)", self.m_toi),
            ("Account Age (Months, >=3 Subs 2.0)", self.m_age),
            ("Target Paying Subscribers", self.m_subs),
            ("Monthly Tier Price ($5 / $10 / $50)", self.m_price),
            ("Web Checkout Share % (Avoids App Store Fee)", self.m_web_pct),
        ):
            fl = Gtk.Label(label=lbl, xalign=0)
            fl.get_style_context().add_class("gem-xax-sub")
            left.pack_start(fl, False, False, 0)
            left.pack_start(w, False, False, 0)

        save_snap_btn = Gtk.Button(label="Save Snapshot")
        save_snap_btn.set_can_focus(False)
        save_snap_btn.get_style_context().add_class("gem-xax-btn-primary")
        save_snap_btn.connect("clicked", lambda *_: self._save_monetization_snapshot())
        left.pack_start(save_snap_btn, False, False, 4)
        outer.pack_start(left, False, False, 0)

        sc = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.monet_out_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.monet_out_box.get_style_context().add_class("gem-xax-card")
        sc.add(self.monet_out_box)
        outer.pack_start(sc, True, True, 0)
        self._recompute_monetization()
        return outer

    def _recompute_monetization(self) -> dict[str, Any]:
        Gtk = self._Gtk
        res = evaluate_monetization_readiness(
            verified_followers=int(self.m_vf.get_value()),
            verified_home_impressions_90d=int(self.m_vhi.get_value()),
            total_organic_impressions_90d=int(self.m_toi.get_value()),
            account_age_months=int(self.m_age.get_value()),
            target_subscribers=int(self.m_subs.get_value()),
            monthly_price_usd=float(self.m_price.get_value()),
            web_checkout_share_pct=float(self.m_web_pct.get_value()),
        )
        ocr = res["original_content_rewards"]
        sub = res["creator_subscriptions"]

        for ch in list(self.monet_out_box.get_children()):
            self.monet_out_box.remove(ch)

        def _add_block(title: str, lines: Sequence[str], ok: bool) -> None:
            h = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            tl = Gtk.Label(label=title, xalign=0)
            tl.get_style_context().add_class("gem-xax-section-hdr")
            h.pack_start(tl, True, True, 0)
            bd = Gtk.Label(label="ELIGIBLE" if ok else "IN PROGRESS")
            bd.get_style_context().add_class("gem-xax-chip")
            bd.get_style_context().add_class("gem-xax-chip-ok" if ok else "gem-xax-chip-blue")
            h.pack_end(bd, False, False, 0)
            self.monet_out_box.pack_start(h, False, False, 0)
            for ln in lines:
                ll = Gtk.Label(label=ln, xalign=0)
                ll.set_line_wrap(True)
                self.monet_out_box.pack_start(ll, False, False, 0)

        _add_block(
            "1. Original Content Rewards Program (Biweekly Payouts)",
            (
                f"Verified Followers: {ocr['verified_followers']:,} / {ocr['verified_followers_target']:,} ({ocr['verified_followers_pct']}%)",
                f"90d Verified Home Timeline Impressions (Non-Reply): {ocr['verified_home_impressions_90d']:,} / {ocr['verified_home_impressions_target']:,} ({ocr['verified_home_impressions_pct']}%)",
                f"Run-rate needed: {ocr['daily_home_impressions_needed_30d']:,}/day (30d sprint) or {ocr['daily_home_impressions_needed_90d']:,}/day (90d pace).",
                "Remember: replies are excluded from the 500K bar; zero automation, zero payout-meta posts, zero Community Notes.",
            ),
            ocr["eligible_estimate"],
        )

        _add_block(
            "2. Creator Subscriptions 2.0 (0% X Platform Fee)",
            (
                f"Verified Followers: {sub['verified_followers']:,} / {sub['verified_followers_target']:,} ({sub['verified_followers_pct']}%)",
                f"90d Organic Impressions: {sub['organic_impressions_90d']:,} / {sub['organic_impressions_target']:,} ({sub['organic_impressions_pct']}%)",
                f"Estimated Gross Monthly: ${sub['gross_monthly_usd']:,.2f} | Blended Net: ${sub['est_net_blended_monthly_usd']:,.2f}/mo",
                f"100% Web Checkout Net (~3% Stripe): ${sub['est_net_all_web_monthly_usd']:,.2f}/mo vs 100% Mobile Store (~30%): ${sub['est_net_all_mobile_monthly_usd']:,.2f}/mo (+${sub['est_web_vs_mobile_monthly_gain_usd']:,.2f}/mo saved via web!).",
                f"Stripe payout minimum: ${sub['stripe_min_payout_usd']:.0f} (settled ~{sub['settle_days_after_month_end']} days after month-end).",
            ),
            sub["eligible_estimate"],
        )

        self.monet_out_box.show_all()
        return res

    def _save_monetization_snapshot(self) -> None:
        st = self.store.load()
        st["monetization_snapshot"] = {
            "verified_followers": int(self.m_vf.get_value()),
            "verified_home_impressions_90d": int(self.m_vhi.get_value()),
            "total_organic_impressions_90d": int(self.m_toi.get_value()),
            "account_age_months": int(self.m_age.get_value()),
            "target_subscribers": int(self.m_subs.get_value()),
            "monthly_price_usd": float(self.m_price.get_value()),
            "web_checkout_share_pct": float(self.m_web_pct.get_value()),
        }
        self.store.save(st)
        self._emit_status("Saved monetization snapshot to persistent GEM App Center app-data.")

    # ---- Tab 5: Persistent Saved Vault ----

    def _build_vault_tab(self) -> Any:
        Gtk = self._Gtk
        sc = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.vault_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        sc.add(self.vault_box)
        return sc

    def _refresh_vault(self) -> None:
        Gtk = self._Gtk
        for ch in list(self.vault_box.get_children()):
            self.vault_box.remove(ch)

        items = self.store.load().get("saved_items") or []
        if not items:
            empty = Gtk.Label(
                label="No saved drafts or blueprints yet. Save from Draft Auditor or Blueprints & Grok Lab; your data persists safely across App Center Offload and Restore.",
                xalign=0,
            )
            empty.set_line_wrap(True)
            empty.get_style_context().add_class("gem-xax-sub")
            self.vault_box.pack_start(empty, False, False, 4)
            self.vault_box.show_all()
            return

        for it in items:
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            card.get_style_context().add_class("gem-xax-card")
            top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            tl = Gtk.Label(label=f"[{it.get('kind', 'draft')}] {it.get('title', 'Untitled')}", xalign=0)
            tl.get_style_context().add_class("gem-xax-section-hdr")
            top.pack_start(tl, True, True, 0)

            copy_b = Gtk.Button(label="Copy")
            copy_b.set_can_focus(False)
            copy_b.get_style_context().add_class("gem-xax-btn")
            copy_b.connect("clicked", lambda _w, c=str(it.get("content", "")): self._copy_clipboard(c, "Vault Item"))
            del_b = Gtk.Button(label="Delete")
            del_b.set_can_focus(False)
            del_b.get_style_context().add_class("gem-xax-btn")
            del_b.connect("clicked", lambda _w, iid=str(it.get("id", "")): self._delete_vault_item(iid))
            top.pack_end(del_b, False, False, 0)
            top.pack_end(copy_b, False, False, 0)
            card.pack_start(top, False, False, 0)

            prev = Gtk.Label(label=str(it.get("content", ""))[:240], xalign=0)
            prev.set_line_wrap(True)
            prev.get_style_context().add_class("gem-xax-sub")
            card.pack_start(prev, False, False, 0)
            self.vault_box.pack_start(card, False, False, 0)
        self.vault_box.show_all()

    def _delete_vault_item(self, item_id: str) -> None:
        self.store.delete_vault_item(item_id)
        self._update_mastery_badge()
        self._refresh_vault()
        self._emit_status("Removed item from X Academy Vault.")

    def _update_mastery_badge(self) -> None:
        s = self.store.summary()
        self.mastery_badge.set_text(
            f"{s['completed_modules']}/{s['total_modules']} Modules · {s['checklist_pct']:.0f}% · {s['saved_count']} Saved"
        )

    def refresh(self) -> None:
        self._update_mastery_badge()
        self._select_track(self._active_track)
        self._render_module_detail()
        if self._active_tab == "vault":
            self._refresh_vault()


# ---------------------------------------------------------------------------
# Standalone 0-Token CLI (`python3 -m caustic.gem_x_academy_xpert`)
# ---------------------------------------------------------------------------

def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="x-academy-xpert",
        description="X Academy Xpert: 0-token X.com Creator Academy mastery workbench, auditor & calculator.",
    )
    sub = parser.add_subparsers(dest="action")

    p_curr = sub.add_parser("curriculum", help="List all 12 X Creator Academy modules.")
    p_curr.add_argument("--track", choices=("all", "tools", "monetization"), default="all")
    p_curr.add_argument("--json", action="store_true")

    p_mod = sub.add_parser("module", help="Inspect one module in detail.")
    p_mod.add_argument("module_id")
    p_mod.add_argument("--json", action="store_true")

    p_aud = sub.add_parser("audit", help="Run 0-token draft & Original Content Rewards audit.")
    p_aud.add_argument("--mode", choices=("post", "article", "exclusive_thread", "clip_caption"), default="post")
    p_aud.add_argument("--text", default="")
    p_aud.add_argument("--file", default="")
    p_aud.add_argument("--json", action="store_true")

    p_rev = sub.add_parser("revenue", help="Evaluate OCR & Creator Subscriptions 2.0 eligibility and take-home.")
    p_rev.add_argument("--verified-followers", type=int, default=0)
    p_rev.add_argument("--home-impressions-90d", type=int, default=0)
    p_rev.add_argument("--organic-impressions-90d", type=int, default=0)
    p_rev.add_argument("--subscribers", type=int, default=100)
    p_rev.add_argument("--price", type=float, default=10.0)
    p_rev.add_argument("--web-share", type=float, default=80.0)
    p_rev.add_argument("--json", action="store_true")

    p_bp = sub.add_parser("blueprint", help="Generate an Article, Exclusive Thread, or Grok Imagine prompt.")
    p_bp.add_argument("--kind", choices=("article", "exclusive_thread", "grok_image", "grok_i2v", "grok_extend"), default="article")
    p_bp.add_argument("--topic", default="Local AI Verification")
    p_bp.add_argument("--handle", default="nicholasplus")
    p_bp.add_argument("--json", action="store_true")

    args = parser.parse_args(argv)
    action = args.action or "curriculum"

    if action == "curriculum":
        mods = [m.to_dict() for m in X_ACADEMY_CURRICULUM if getattr(args, "track", "all") in ("all", m.track)]
        if getattr(args, "json", False):
            print(json.dumps({"ok": True, "contract": X_ACADEMY_CONTRACT, "modules": mods, "constitutional": constitutional_metadata()}, indent=2))
        else:
            print(f"X Academy Xpert v{X_ACADEMY_VERSION} ({len(mods)} modules)")
            for m in mods:
                print(f"  {m['number']:02d}. [{m['track']:12s}] {m['module_id']:24s} - {m['title']}")
        return 0

    if action == "module":
        mod = X_ACADEMY_BY_ID.get(args.module_id)
        if mod is None:
            print(f"Unknown module_id: {args.module_id}", file=sys.stderr)
            return 2
        if args.json:
            print(json.dumps({"ok": True, "module": mod.to_dict(), "constitutional": constitutional_metadata()}, indent=2))
        else:
            print(f"{mod.number:02d}. {mod.title} ({mod.track.title()})")
            print(f"    {mod.subtitle}")
            print("    Specs:", " | ".join(mod.key_specs))
            for i, p in enumerate(mod.principles, 1):
                print(f"    {i}. {p}")
        return 0

    if action == "audit":
        txt = args.text
        if args.file:
            txt = Path(args.file).read_text(encoding="utf-8")
        res = audit_x_draft(txt, mode=args.mode)
        if args.json:
            print(json.dumps(res, indent=2))
        else:
            print(f"Score: {res['score']}/100 ({res['grade']}) | OCR Eligible Est: {res['ocr_eligible_estimate']}")
            for f in res["findings"]:
                print(f"  [{f['severity']}] {f['code']}: {f['message']}")
        return 0

    if action == "revenue":
        res = evaluate_monetization_readiness(
            verified_followers=args.verified_followers,
            verified_home_impressions_90d=args.home_impressions_90d,
            total_organic_impressions_90d=args.organic_impressions_90d,
            target_subscribers=args.subscribers,
            monthly_price_usd=args.price,
            web_checkout_share_pct=args.web_share,
        )
        if args.json:
            print(json.dumps(res, indent=2))
        else:
            ocr = res["original_content_rewards"]
            sub = res["creator_subscriptions"]
            print(f"OCR: {ocr['verified_followers']}/{ocr['verified_followers_target']} VF, {ocr['verified_home_impressions_90d']:,}/{ocr['verified_home_impressions_target']:,} Home Imp")
            print(f"Subs 2.0: Net Web ${sub['est_net_all_web_monthly_usd']:,.2f}/mo vs Mobile ${sub['est_net_all_mobile_monthly_usd']:,.2f}/mo")
        return 0

    if action == "blueprint":
        if args.kind == "article":
            res = build_article_blueprint(topic=args.topic, handle=args.handle)
        elif args.kind == "exclusive_thread":
            res = build_exclusive_thread_blueprint(
                hook=args.topic, proof_point_1="Measured proof 1", proof_point_2="Measured proof 2",
                locked_deliverable="Complete deep breakdown", handle=args.handle,
            )
        else:
            m = {"grok_image": "text_to_image", "grok_i2v": "image_to_video", "grok_extend": "extend_video"}[args.kind]
            res = build_grok_imagine_prompt(mode=m, subject=args.topic)
        print(json.dumps(res, indent=2) if args.json else (res.get("markdown") or res.get("text") or res.get("prompt")))
        return 0

    return 0


__all__ = (
    "AcademyModule",
    "GemXAcademyXpertView",
    "XAcademyStateStore",
    "X_ACADEMY_APP_ID",
    "X_ACADEMY_BY_ID",
    "X_ACADEMY_CONTRACT",
    "X_ACADEMY_CSS",
    "X_ACADEMY_CURRICULUM",
    "X_ACADEMY_VERSION",
    "audit_x_draft",
    "build_article_blueprint",
    "build_exclusive_thread_blueprint",
    "build_grok_imagine_prompt",
    "default_x_academy_data_dir",
    "evaluate_monetization_readiness",
    "main",
)


if __name__ == "__main__":
    raise SystemExit(main())
