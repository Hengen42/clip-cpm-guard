"""Zero-dependency URL canonicalizer, view-bot anomaly scorer, and Decimal CPM calculator."""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from urllib.parse import urlparse

TIKTOK_VIDEO_RE = re.compile(r"/video/(\d+)")
IG_REEL_RE = re.compile(r"/(?:reel|reels|p)/([A-Za-z0-9_-]+)")
YT_SHORTS_RE = re.compile(r"/(?:shorts)/([A-Za-z0-9_-]{6,})")
YT_WATCH_RE = re.compile(r"(?:^|&)v=([A-Za-z0-9_-]{6,})")


@dataclass(frozen=True)
class ClipMetrics:
    url: str
    views: int
    likes: int
    comments: int
    shares: int = 0


@dataclass(frozen=True)
class AuditResult:
    canonical_key: str
    risk_score: int
    flags: tuple[str, ...]
    needs_manual_review: bool


def canonicalize_clip_url(raw_url: str) -> str:
    """Normalize TikTok, Instagram Reels, and YouTube Shorts URLs to a stable dedup key.

    Strips tracking params (is_from_webapp, igsh, utm_*, si) and mobile host aliases
    so the same clip cannot be submitted twice under different share links.
    """
    cleaned = (raw_url or "").strip()
    if not cleaned:
        raise ValueError("Clip URL cannot be empty")
    if "://" not in cleaned:
        cleaned = "https://" + cleaned

    parsed = urlparse(cleaned)
    host = (parsed.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    if host.startswith("m."):
        host = host[2:]
    path = parsed.path.rstrip("/")

    if host.endswith("tiktok.com"):
        m = TIKTOK_VIDEO_RE.search(path)
        if m:
            return f"tiktok:{m.group(1)}"
        return f"tiktok_raw:{host}{path}"

    if host.endswith("instagram.com"):
        m = IG_REEL_RE.search(path)
        if m:
            return f"instagram:{m.group(1)}"
        return f"instagram_raw:{host}{path}"

    if host in ("youtube.com", "youtu.be"):
        if host == "youtu.be" and path.strip("/"):
            return f"youtube:{path.strip('/').split('/')[0]}"
        m = YT_SHORTS_RE.search(path)
        if m:
            return f"youtube:{m.group(1)}"
        q = YT_WATCH_RE.search(parsed.query)
        if q:
            return f"youtube:{q.group(1)}"
        return f"youtube_raw:{host}{path}"

    return f"other:{host}{path}"


def score_bot_risk(
    clip: ClipMetrics,
    *,
    seen_keys: set[str] | None = None,
    review_threshold: int = 50,
) -> AuditResult:
    """Score a clip submission for common view-botting and duplicate-submission patterns."""
    if clip.views < 0 or clip.likes < 0 or clip.comments < 0 or clip.shares < 0:
        raise ValueError("Metric counts must be non-negative")

    key = canonicalize_clip_url(clip.url)
    score = 0
    flags: list[str] = []

    if seen_keys is not None and key in seen_keys:
        score += 100
        flags.append("duplicate_canonical_url")

    if clip.views >= 10_000:
        like_rate = clip.likes / clip.views
        comment_rate = clip.comments / clip.views
        if like_rate < 0.005:
            score += 45
            flags.append("abnormally_low_like_rate")
        elif like_rate < 0.01:
            score += 20
            flags.append("low_like_rate")

        if clip.views >= 25_000 and comment_rate < 0.0002:
            score += 30
            flags.append("near_zero_comments_at_scale")

    if clip.views > 0 and clip.likes > clip.views:
        score += 60
        flags.append("likes_exceed_views")

    if clip.views >= 50_000 and clip.likes == 0 and clip.comments == 0:
        score += 50
        flags.append("high_views_zero_engagement")

    capped = min(score, 100)
    return AuditResult(
        canonical_key=key,
        risk_score=capped,
        flags=tuple(flags),
        needs_manual_review=capped >= review_threshold,
    )


def calculate_cpm_payout(
    eligible_views: int,
    cpm_usd: str | Decimal,
    *,
    min_views: int = 1_000,
    max_payout_usd: str | Decimal | None = None,
) -> Decimal:
    """Compute exact USD payout using Decimal arithmetic (no float rounding drift)."""
    if eligible_views < 0:
        raise ValueError("eligible_views must be non-negative")
    rate = Decimal(str(cpm_usd))
    if rate < 0:
        raise ValueError("cpm_usd must be non-negative")
    if eligible_views < min_views:
        return Decimal("0.00")

    payout = (Decimal(eligible_views) / Decimal("1000")) * rate
    if max_payout_usd is not None:
        cap = Decimal(str(max_payout_usd))
        if payout > cap:
            payout = cap

    return payout.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
