# clip-cpm-guard

Zero-dependency Python core for short-form clipping agencies and creator payout pipelines:

- **URL Canonicalization:** Normalizes TikTok (`www`/`m` + tracking params), Instagram Reels (`/reel/` vs `/reels/` + `igsh`), and YouTube Shorts (`shorts/` vs `youtu.be` vs `watch?v=`) into a single deduplication key so the same clip cannot be paid twice.
- **View-Bot Anomaly Scoring:** Flags suspicious view-to-like and view-to-comment ratios, impossible engagement counts, and duplicate submissions before payout release.
- **Exact Decimal CPM Math:** Computes payouts with `decimal.Decimal` and `ROUND_HALF_UP` (supporting minimum view thresholds and per-clip payout caps) without IEEE-754 floating-point drift.

## Quickstart

```python
from clip_cpm_guard import ClipMetrics, calculate_cpm_payout, score_bot_risk

seen = set()
clip = ClipMetrics(
    url="https://www.tiktok.com/@creator/video/7456789012345678901?is_from_webapp=1",
    views=120_000,
    likes=180,
    comments=4,
)

audit = score_bot_risk(clip, seen_keys=seen)
print(audit)
# AuditResult(canonical_key='tiktok:7456789012345678901', risk_score=75,
#             flags=('abnormally_low_like_rate', 'near_zero_comments_at_scale'),
#             needs_manual_review=True)

if not audit.needs_manual_review:
    payout = calculate_cpm_payout(clip.views, cpm_usd="1.25", max_payout_usd="250.00")
    print(f"Pay ${payout}")
```

## Run tests

```bash
pip install -e ".[dev]"
pytest -v
```

## Full article & agency toolkit

- **Technical deep-dive on Dev.to:** [Catching view-botted clips and duplicate URLs in Python before CPM payday](https://dev.to/hengen/catching-view-botted-clips-and-duplicate-urls-in-python-before-cpm-payday-2pf7)
- **Need the ready-to-run agency stack?** The full [Clipping Agency Bot-Audit & CPM Payout Toolkit](https://whop.com/hengen/clipping-agency-cpm-audit-kit/) packages batch CSV auditing, an importable n8n workflow JSON, Google Sheets payout ledger templates, and full pytest suite out of the box.
- **Custom automation & backend engineering:** [hengen.com.tr](https://hengen.com.tr)

- **Free n8n + Python Automation Vault ($0 bundle with 3 n8n templates + both MIT guards):** [whop.com/hengen/free-automation-vault](https://whop.com/hengen/free-automation-vault/)

## License

MIT
