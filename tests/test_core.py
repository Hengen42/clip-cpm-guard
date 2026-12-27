from decimal import Decimal
import pytest

from clip_cpm_guard import (
    ClipMetrics,
    calculate_cpm_payout,
    canonicalize_clip_url,
    score_bot_risk,
)


@pytest.mark.parametrize(
    ("url_a", "url_b", "expected"),
    [
        (
            "https://www.tiktok.com/@creator/video/7456789012345678901?is_from_webapp=1&sender_device=pc",
            "https://m.tiktok.com/@other/video/7456789012345678901?utm_source=copy",
            "tiktok:7456789012345678901",
        ),
        (
            "https://www.instagram.com/reel/CxYz123AbC/?igsh=abc123",
            "https://instagram.com/reels/CxYz123AbC/",
            "instagram:CxYz123AbC",
        ),
        (
            "https://www.youtube.com/shorts/dQw4w9WgXcQ?feature=share",
            "https://youtu.be/dQw4w9WgXcQ?si=xyz",
            "youtube:dQw4w9WgXcQ",
        ),
        (
            "https://youtube.com/watch?v=dQw4w9WgXcQ&t=12s",
            "https://m.youtube.com/shorts/dQw4w9WgXcQ",
            "youtube:dQw4w9WgXcQ",
        ),
    ],
)
def test_canonicalize_deduplicates_share_variants(url_a: str, url_b: str, expected: str) -> None:
    assert canonicalize_clip_url(url_a) == expected
    assert canonicalize_clip_url(url_b) == expected


def test_empty_url_raises() -> None:
    with pytest.raises(ValueError):
        canonicalize_clip_url("   ")


def test_organic_clip_passes_cleanly() -> None:
    clip = ClipMetrics(
        url="https://www.tiktok.com/@c/video/7456789012345678901",
        views=45_000,
        likes=2_700,
        comments=85,
        shares=140,
    )
    res = score_bot_risk(clip, seen_keys=set())
    assert res.risk_score == 0
    assert res.flags == ()
    assert res.needs_manual_review is False


def test_view_botted_clip_flagged_for_review() -> None:
    clip = ClipMetrics(
        url="https://www.tiktok.com/@c/video/7456789012345678902",
        views=120_000,
        likes=180,
        comments=4,
    )
    res = score_bot_risk(clip, seen_keys=set())
    assert res.risk_score >= 70
    assert "abnormally_low_like_rate" in res.flags
    assert "near_zero_comments_at_scale" in res.flags
    assert res.needs_manual_review is True


def test_duplicate_canonical_url_scores_100() -> None:
    seen = {"tiktok:7456789012345678901"}
    clip = ClipMetrics(
        url="https://m.tiktok.com/@repost/video/7456789012345678901?utm_medium=android",
        views=20_000,
        likes=1_500,
        comments=50,
    )
    res = score_bot_risk(clip, seen_keys=seen)
    assert res.risk_score == 100
    assert "duplicate_canonical_url" in res.flags
    assert res.needs_manual_review is True


def test_likes_exceed_views_flagged() -> None:
    clip = ClipMetrics(url="https://youtu.be/abc12345", views=500, likes=700, comments=1)
    res = score_bot_risk(clip)
    assert "likes_exceed_views" in res.flags
    assert res.needs_manual_review is True


def test_negative_metrics_rejected() -> None:
    clip = ClipMetrics(url="https://youtu.be/abc12345", views=-1, likes=0, comments=0)
    with pytest.raises(ValueError):
        score_bot_risk(clip)


@pytest.mark.parametrize(
    ("views", "cpm", "min_views", "cap", "expected"),
    [
        (999, "1.25", 1000, None, Decimal("0.00")),
        (1000, "1.25", 1000, None, Decimal("1.25")),
        (123_456, "1.50", 1000, None, Decimal("185.18")),
        (500_000, "2.00", 1000, "250.00", Decimal("250.00")),
        (33_333, "0.75", 1000, None, Decimal("25.00")),
    ],
)
def test_calculate_cpm_payout_exact_decimal(views, cpm, min_views, cap, expected) -> None:
    assert calculate_cpm_payout(views, cpm, min_views=min_views, max_payout_usd=cap) == expected


def test_calculate_cpm_rejects_negative() -> None:
    with pytest.raises(ValueError):
        calculate_cpm_payout(-10, "1.00")
    with pytest.raises(ValueError):
        calculate_cpm_payout(5000, "-1.00")
