"""Resolve store_id for feedback records with missing store metadata.

Matches store names and localities from store_master.csv against feedback text
using the same locality extraction convention as evaluate.py:
    "Saffron Market Kothrud" -> "kothrud"

Designed to work dynamically on any disguised store_master.csv without
hardcoding store IDs or store names.
"""

from __future__ import annotations

import re
from pathlib import Path

import pandas as pd


def extract_localities(store_master: pd.DataFrame) -> list[dict]:
    """Build sorted matching rules from store_master DataFrame.

    Returns a list of dicts sorted longest-locality-first to avoid partial
    prefix collisions, each with precompiled left-word-boundary patterns.
    """
    rules = []
    for row in store_master.itertuples(index=False):
        store_id = str(getattr(row, "store_id", "")).strip().upper()
        store_name = str(getattr(row, "store_name", "")).strip()
        if not store_id or not store_name:
            continue
        parts = store_name.split(" ", 2)
        locality = parts[2].strip().lower() if len(parts) == 3 else store_name.lower()
        full_lower = store_name.lower()
        rules.append(
            {
                "store_id": store_id,
                "store_name": store_name,
                "locality": locality,
                "full_pat": re.compile(r"(?<!\w)" + re.escape(full_lower) + r"(?!\w)"),
                "loc_pat": re.compile(r"(?<!\w)" + re.escape(locality) + r"(?!\w)"),
            }
        )
    rules.sort(key=lambda r: len(r["locality"]), reverse=True)
    return rules


def load_locality_rules(store_master_path: str | Path) -> list[dict]:
    """Load store_master.csv and compile locality matching rules."""
    sm = pd.read_csv(store_master_path, dtype=str, keep_default_na=False)
    return extract_localities(sm)


def resolve_store_from_text(text: str, rules: list[dict]) -> str | None:
    """Infer an unambiguous store_id from feedback text, or None."""
    if not isinstance(text, str) or not text.strip():
        return None
    low = text.lower()

    full_hits = {r["store_id"] for r in rules if r["full_pat"].search(low)}
    if len(full_hits) == 1:
        return next(iter(full_hits))

    loc_hits = {r["store_id"] for r in rules if r["loc_pat"].search(low)}
    if len(loc_hits) == 1:
        return next(iter(loc_hits))
    return None


def resolve_store_ids(df: pd.DataFrame, store_master: pd.DataFrame) -> pd.DataFrame:
    """Add resolved_store_id and store_resolution_source columns to df.

    Preserves the original store_id column untouched.
    """
    out = df.copy()
    rules = extract_localities(store_master)

    raw_store = out["store_id"].fillna("").astype(str).str.strip().str.upper()
    resolved = raw_store.copy()
    source = pd.Series("unknown", index=out.index, dtype="object")

    has_meta = raw_store != ""
    source.loc[has_meta] = "metadata"

    missing_mask = ~has_meta
    if missing_mask.any() and rules:
        texts = out.loc[missing_mask, "text"].fillna("").astype(str)
        inferred = texts.map(lambda t: resolve_store_from_text(t, rules))
        hit_mask = inferred.notna()
        if hit_mask.any():
            hit_idx = inferred[hit_mask].index
            resolved.loc[hit_idx] = inferred.loc[hit_idx]
            source.loc[hit_idx] = "text_locality"

    resolved = resolved.replace("", pd.NA)
    out["resolved_store_id"] = resolved
    out["store_resolution_source"] = source
    return out
