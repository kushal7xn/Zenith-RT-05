"""Engine 4: Multilingual Sentiment, Emotional Intensity, Urgency & Recovery Analysis.

Decouples emotional tone from operational severity so polite safety complaints
can still be flagged critical while angry minor complaints are tracked accurately.
"""

from __future__ import annotations

import re

import numpy as np
import pandas as pd

POS_WORDS = {
    "good", "great", "nice", "love", "loved", "best", "thank", "thanks", "thankyou",
    "excellent", "awesome", "helpful", "fresh", "clean", "happy", "satisfied", "polite",
    "smooth", "fast", "quick", "wonderful", "super", "accha", "achha", "badhiya",
    "shukriya", "dhanyavaad", "taarif", "nalla", "nandri", "chhan", "mast", "uttam",
}

NEG_WORDS = {
    "bad", "worst", "terrible", "horrible", "awful", "poor", "disappointed", "disappointing",
    "useless", "pathetic", "dirty", "filthy", "rotten", "stale", "broken", "damaged",
    "failed", "fail", "missing", "wrong", "delay", "delayed", "late", "rude", "abusive",
    "harass", "harassed", "cheat", "cheated", "scam", "bekar", "bekaar", "kharab",
    "ganda", "bura", "nuksaan", "bakwas", "mosam", "kettu", "thappu", "emaatram",
    "azhugi", "sade", "sadle", "vait", "chukicha", "beemar", "sick", "poisoning",
    "infection", "worm", "keeda", "cockroach", "rat", "overcharged", "expired", "slow",
}

NEGATIONS = {"not", "no", "never", "neither", "nahi", "naahi", "illa", "illai", "nako", "nt"}

INTENSIFIERS = {
    "very", "extremely", "totally", "completely", "absolutely", "worst", "ever",
    "bahut", "bohot", "romba", "khup", "asap", "immediately", "urgent", "urgently",
}

URGENCY_CUES = {
    "asap", "immediately", "urgent", "urgently", "emergency", "hospital", "doctor",
    "poisoning", "sick", "beemar", "vaanthi", "aajari", "injury", "injured", "stitch",
    "fire", "shock", "short circuit", "exposed wire", "threat", "police", "consumer court",
    "rbi", "escalate", "pending", "since yesterday", "for a week", "days",
}

EMOJI_WEIGHTS = {
    "😡": -0.60, "🤬": -0.65, "😠": -0.55, "😤": -0.45, "🤢": -0.60,
    "👎": -0.40, "😞": -0.35, "😒": -0.30, "😢": -0.35, "🙄": -0.25,
    "😱": -0.35, "😳": -0.15, "😐": 0.0, "🤔": -0.05,
    "🔥": 0.35, "❤": 0.45, "👌": 0.40, "👍": 0.35, "😊": 0.40, "😍": 0.50, "🙏": 0.25,
}

TOKEN_RE = re.compile(r"[a-zA-Z]+")
CALL_TURN_RE = re.compile(
    r"(?:^|\s)(?:customer|cust|caller)\s*[:\-]\s*(.*?)(?=\s*(?:agent|rep|executive|advisor)\s*[:\-]|$)",
    re.I | re.S,
)


def _extract_customer_text(raw: str) -> str:
    """For call-centre transcripts, score customer turns rather than polite agent greetings."""
    if not raw:
        return ""
    if re.search(r"\b(?:customer|cust|caller)\s*[:\-]", raw, re.I):
        turns = [m.group(1).strip() for m in CALL_TURN_RE.finditer(raw) if m.group(1).strip()]
        if turns:
            return " ".join(turns)
    return raw


def analyze_sentiment(
    text: str,
    rating: float | None = None,
    channel: str | None = None,
) -> dict:
    """Compute sentiment polarity, emotional intensity, and urgency for one record."""
    raw = text if isinstance(text, str) else ""
    scored_text = _extract_customer_text(raw)
    tokens = TOKEN_RE.findall(scored_text.lower())

    pos_hits = 0.0
    neg_hits = 0.0
    int_hits = 0
    urg_hits = 0

    for idx, tok in enumerate(tokens):
        prev = tokens[idx - 1] if idx > 0 else ""
        negated = prev in NEGATIONS
        if tok in POS_WORDS:
            if negated:
                neg_hits += 0.8
            else:
                pos_hits += 1.0
        elif tok in NEG_WORDS:
            if negated:
                pos_hits += 0.4
            else:
                neg_hits += 1.0
        if tok in INTENSIFIERS:
            int_hits += 1
        if tok in URGENCY_CUES:
            urg_hits += 1

    low = raw.lower()
    for phrase in ("consumer court", "short circuit", "exposed wire", "since yesterday", "for a week"):
        if phrase in low:
            urg_hits += 1

    emoji_sum = sum(EMOJI_WEIGHTS.get(ch, 0.0) for ch in raw)
    emoji_sum = float(np.clip(emoji_sum, -0.8, 0.8))

    denom = pos_hits + neg_hits + 1.0
    lex_score = (pos_hits - neg_hits) / denom
    text_score = float(np.clip(lex_score + 0.5 * emoji_sum, -1.0, 1.0))

    has_rating = rating is not None and not pd.isna(rating)
    if has_rating:
        r_val = float(np.clip((float(rating) - 3.0) / 2.0, -1.0, 1.0))
        polarity = float(np.clip(0.55 * text_score + 0.45 * r_val, -1.0, 1.0))
    else:
        polarity = text_score

    if polarity >= 0.15:
        label = "positive"
    elif polarity <= -0.15:
        label = "negative"
    else:
        label = "neutral"

    excl = min(raw.count("!"), 4) * 0.07
    letters = [c for c in raw if c.isalpha()]
    caps_ratio = (sum(1 for c in letters if c.isupper()) / len(letters)) if len(letters) >= 12 else 0.0
    caps_boost = 0.15 if caps_ratio > 0.45 else 0.0
    strong_emoji = min(sum(1 for c in raw if c in {"😡", "🤬", "😠", "😤", "🤢", "😱"}), 3) * 0.12
    intensity = float(np.clip(abs(polarity) * 0.65 + min(int_hits, 3) * 0.08 + excl + caps_boost + strong_emoji, 0.0, 1.0))

    ch = (channel or "").strip().lower()
    channel_boost = 0.15 if ch in {"call_centre_ticket", "staff_shift_note"} else 0.0
    urg_score = min(urg_hits, 3) * 0.25 + (0.25 if polarity <= -0.4 else 0.0) + intensity * 0.25 + channel_boost
    if urg_score >= 0.70 or urg_hits >= 2:
        urgency = "high"
    elif urg_score >= 0.35 or urg_hits >= 1 or polarity <= -0.35:
        urgency = "medium"
    else:
        urgency = "low"

    return {
        "sentiment_label": label,
        "sentiment_score": round(polarity, 4),
        "emotional_intensity": round(intensity, 4),
        "urgency_level": urgency,
    }


def add_sentiment_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Enrich a feedback DataFrame with sentiment, intensity, and urgency columns."""
    out = df.copy()
    texts = out["text"].fillna("").astype(str).tolist()
    ratings = pd.to_numeric(out["rating"], errors="coerce").tolist() if "rating" in out.columns else [None] * len(out)
    channels = out["channel"].fillna("").astype(str).tolist() if "channel" in out.columns else [""] * len(out)

    results = [analyze_sentiment(t, r, c) for t, r, c in zip(texts, ratings, channels)]
    res_df = pd.DataFrame(results, index=out.index)
    for col in res_df.columns:
        out[col] = res_df[col]
    return out


def compute_recovery_tracking(
    enriched_df: pd.DataFrame,
    emerging_flags: pd.DataFrame | None = None,
    fix_events: list[dict] | None = None,
) -> list[dict]:
    """Track post-fix (if fix_events provided) or post-alert sentiment trajectory."""
    store_col = "resolved_store_id" if "resolved_store_id" in enriched_df.columns else "store_id"
    work = enriched_df[enriched_df[store_col].notna() & (enriched_df[store_col] != "")].copy()
    if work.empty:
        return []
    work["week"] = pd.to_datetime(work["created_at"], errors="coerce").dt.to_period("W-SUN").dt.start_time.dt.strftime("%Y-%m-%d")
    store_weekly = (
        work.groupby([store_col, "week"])
        .agg(avg_sentiment=("sentiment_score", "mean"), count=("feedback_id", "count"))
        .reset_index()
    )
    weeks_sorted = sorted(store_weekly["week"].dropna().unique())
    w_to_idx = {w: i for i, w in enumerate(weeks_sorted)}

    targets = []
    if fix_events:
        basis = "recorded_operational_fix"
        for ev in fix_events:
            targets.append((str(ev["store_id"]).upper(), str(ev["issue_type_id"]).upper(), str(ev["fix_week"])))
    elif emerging_flags is not None and not emerging_flags.empty:
        basis = "post_alert_window"
        for r in emerging_flags.itertuples(index=False):
            targets.append((str(r.store_id), str(r.issue_type_id), str(r.as_of_week_start)))
    else:
        return []

    recoveries = []
    for store_id, issue_id, wk in targets:
        idx = w_to_idx.get(wk)
        if idx is None:
            continue
        sub = store_weekly[store_weekly[store_col] == store_id]
        cur_row = sub[sub["week"] == wk]
        if cur_row.empty:
            continue
        spike_sent = float(cur_row["avg_sentiment"].iloc[0])

        pre_weeks = weeks_sorted[max(0, idx - 3):idx]
        post_weeks = weeks_sorted[idx + 1:idx + 3]
        pre_vals = sub[sub["week"].isin(pre_weeks)]["avg_sentiment"]
        post_vals = sub[sub["week"].isin(post_weeks)]["avg_sentiment"]

        pre_sent = round(float(pre_vals.mean()), 4) if len(pre_vals) else None
        post_sent = round(float(post_vals.mean()), 4) if len(post_vals) else None

        if post_sent is None:
            status = "pending_followup"
            delta = None
        else:
            delta = round(post_sent - spike_sent, 4)
            if delta >= 0.08:
                status = "recovering"
            elif delta <= -0.08:
                status = "deteriorating"
            else:
                status = "stabilized"

        recoveries.append(
            {
                "store_id": store_id,
                "issue_type_id": issue_id,
                "anchor_week": wk,
                "tracking_basis": basis,
                "pre_sentiment": pre_sent,
                "anchor_sentiment": round(spike_sent, 4),
                "post_sentiment": post_sent,
                "post_alert_delta": delta,
                "recovery_status": status,
            }
        )
    return recoveries


def summarize_sentiment(
    enriched_df: pd.DataFrame,
    store_master: pd.DataFrame | None = None,
    emerging_flags: pd.DataFrame | None = None,
    fix_events: list[dict] | None = None,
) -> dict:
    """Aggregate sentiment by overall, channel, region, week, and recovery."""
    work = enriched_df.copy()
    if "sentiment_score" not in work.columns:
        work = add_sentiment_columns(work)
    work["week"] = pd.to_datetime(work["created_at"], errors="coerce").dt.to_period("W-SUN").dt.start_time.dt.strftime("%Y-%m-%d")

    by_channel = {}
    if "channel" in work.columns:
        for ch, g in work.groupby("channel"):
            by_channel[str(ch)] = {
                "count": int(len(g)),
                "avg_sentiment": round(float(g["sentiment_score"].mean()), 4),
                "negative_pct": round(float((g["sentiment_label"] == "negative").mean()), 4),
                "high_urgency_pct": round(float((g["urgency_level"] == "high").mean()), 4),
            }

    by_region = {}
    store_col = "resolved_store_id" if "resolved_store_id" in work.columns else "store_id"
    if store_master is not None and not store_master.empty:
        reg_map = dict(zip(store_master["store_id"].str.upper(), store_master["region"]))
        work["_region"] = work[store_col].fillna("").astype(str).str.upper().map(reg_map).fillna("Unknown")
        for reg, g in work[work["_region"] != "Unknown"].groupby("_region"):
            by_region[str(reg)] = {
                "count": int(len(g)),
                "avg_sentiment": round(float(g["sentiment_score"].mean()), 4),
                "negative_pct": round(float((g["sentiment_label"] == "negative").mean()), 4),
            }

    weekly_trend = [
        {
            "week_start": str(wk),
            "count": int(len(g)),
            "avg_sentiment": round(float(g["sentiment_score"].mean()), 4),
            "negative_pct": round(float((g["sentiment_label"] == "negative").mean()), 4),
        }
        for wk, g in work.groupby("week")
    ]
    weekly_trend.sort(key=lambda x: x["week_start"])

    tracking = compute_recovery_tracking(work, emerging_flags, fix_events=fix_events)
    return {
        "overall": {
            "total": int(len(work)),
            "avg_sentiment": round(float(work["sentiment_score"].mean()), 4) if len(work) else 0.0,
            "distribution": {k: int(v) for k, v in work["sentiment_label"].value_counts().items()},
            "urgency_distribution": {k: int(v) for k, v in work["urgency_level"].value_counts().items()},
        },
        "by_channel": by_channel,
        "by_region": by_region,
        "weekly_trend": weekly_trend,
        "post_alert_sentiment_tracking": tracking,
    }
