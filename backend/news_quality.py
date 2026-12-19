"""Structural quality signals for retrieved article text, never factual accuracy."""
from __future__ import annotations

import re

_BOILERPLATE = re.compile(r"\b(?:subscribe now|sign up for our newsletter|accept all cookies|privacy policy|terms of service|related articles|read more stories|all rights reserved)\b", re.I)


def article_text_quality(text, source="unknown", truncated=False):
    """Return transparent length and structure signals for a saved article copy."""
    raw = str(text or "")
    paragraphs = [re.sub(r"\s+", " ", part).strip() for part in re.split(r"\n\s*\n|(?<=[.!?])\s{2,}", raw)]
    paragraphs = [part for part in paragraphs if len(part) >= 35]
    normalized = [part.casefold() for part in paragraphs]
    unique = len(set(normalized))
    repeated_ratio = (len(normalized) - unique) / len(normalized) if normalized else 0.0
    alpha_num = sum(1 for char in raw if char.isalnum())
    useful_ratio = alpha_num / max(1, len(raw))
    boilerplate_hits = len(_BOILERPLATE.findall(raw))

    length_points = 35 if len(raw) >= 1800 else 28 if len(raw) >= 1000 else 18 if len(raw) >= 600 else 9 if len(raw) >= 350 else 0
    structure_points = 25 if len(paragraphs) >= 8 else 20 if len(paragraphs) >= 5 else 14 if len(paragraphs) >= 3 else 8 if paragraphs else 0
    repetition_points = round(20 * (1 - min(1.0, repeated_ratio)))
    readability_points = 20 if useful_ratio >= .58 else 15 if useful_ratio >= .45 else 8 if useful_ratio >= .30 else 0
    score = max(0, min(100, length_points + structure_points + repetition_points + readability_points - min(15, boilerplate_hits * 5) - (8 if truncated else 0)))
    band = "substantial text" if score >= 75 else "usable text" if score >= 50 else "limited text"
    signals = [f"{len(raw):,} characters in {len(paragraphs)} readable text blocks"]
    if repeated_ratio >= .25:
        signals.append("Repeated text blocks lowered this signal")
    if boilerplate_hits:
        signals.append("Common subscription or navigation text was detected")
    if truncated:
        signals.append("The stored article copy was capped")
    return {
        "version": 1,
        "score": score,
        "band": band,
        "source": str(source or "unknown")[:60],
        "character_count": len(raw),
        "paragraph_count": len(paragraphs),
        "repeated_block_ratio": round(repeated_ratio, 3),
        "truncated": bool(truncated),
        "signals": signals[:5],
        "scope_note": "This is a structural extraction signal only. It does not establish factual accuracy, complete article coverage, or source credibility.",
    }
