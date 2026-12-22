"""Transparent topic ranking: the model's judgement + measured data, with weights in a file
(data/research_weights.json) that the owner can edit and that analytics will calibrate later."""
from __future__ import annotations

import json
from pathlib import Path

DEFAULT_WEIGHTS = {
    "judgement": {
        "demand": 0.12, "curiosity_gap": 0.12, "originality": 0.08, "ease_of_visuals": 0.08,
        "global_appeal": 0.08, "india_appeal": 0.05, "evergreen_value": 0.05, "shorts_potential": 0.05,
        "accuracy_safety": 0.07,
    },
    "measured": {
        "wiki_interest": 0.10, "wiki_hindi": 0.04, "wiki_trend": 0.04,
        "yt_outlier": 0.08, "yt_demand": 0.04, "yt_low_saturation": 0.04,
        "market_category": 0.06,
    },
    "penalties": {"not_visualisable": 15, "no_loading_source": 10, "low_confidence": 5},
    "_note": "Edit freely. Weights are renormalised over the data available for each run.",
}


def load_weights(path: Path) -> dict:
    if not path.exists():
        path.write_text(json.dumps(DEFAULT_WEIGHTS, indent=2), encoding="utf-8")
        return json.loads(json.dumps(DEFAULT_WEIGHTS))
    w = json.loads(path.read_text(encoding="utf-8"))
    for k, v in DEFAULT_WEIGHTS.items():        # tolerate older files missing new keys
        if isinstance(v, dict):
            w.setdefault(k, {})
            for kk, vv in v.items():
                w[k].setdefault(kk, vv)
    return w


def measured_features(sig: dict) -> dict[str, float | None]:
    wk, yt = sig.get("wikipedia") or {}, sig.get("youtube") or {}
    return {
        "wiki_interest": wk.get("en_views_90d"),
        "wiki_hindi": wk.get("hi_views_90d"),
        "wiki_trend": wk.get("trend"),
        "yt_outlier": yt.get("best_outlier"),
        "yt_demand": yt.get("median_views_per_day"),
        "yt_low_saturation": -yt["uploads_last_12m"] if "uploads_last_12m" in yt else None,
        "market_category": (sig.get("market") or {}).get("score"),   # 3-hourly market scan, 0-100
    }


def _pct(v: float, pop: list[float]) -> float:
    if not pop:
        return 0.5
    below = sum(1 for p in pop if p < v)
    equal = sum(1 for p in pop if p == v)
    return (below + 0.5 * equal) / len(pop)


def rank(topics: list[dict], signals: dict, weights: dict) -> list[tuple[float, dict]]:
    """topics: final topic dicts (with candidate_id, scores, ...). Population for percentiles = all candidates."""
    pop_feats = [measured_features(s) for s in signals.get("candidates", {}).values()]
    populations = {k: [f[k] for f in pop_feats if f[k] is not None] for k in weights["measured"]}
    active_measured = {k: w for k, w in weights["measured"].items() if populations.get(k)}
    results = []
    for t in topics:
        parts: dict[str, float] = {}
        total_w = 0.0
        sc = t["scores"]
        for k, w in weights["judgement"].items():
            raw = (6 - sc["accuracy_risk"]) if k == "accuracy_safety" else sc[k]
            parts[k] = w * (raw - 1) / 4
            total_w += w
        feats = measured_features(signals.get("candidates", {}).get(t["candidate_id"], {}))
        for k, w in active_measured.items():
            v = feats.get(k)
            parts[k] = w * (_pct(v, populations[k]) if v is not None else 0.5)
            total_w += w
        breakdown = {k: round(100 * v / total_w, 1) for k, v in parts.items()}
        score = sum(breakdown.values())
        pen = weights["penalties"]
        if not t["visualisable_without_presenter"]:
            breakdown["penalty_not_visualisable"] = -pen["not_visualisable"]
        if t.get("sources") and t.get("_sources_loading", 1) == 0:
            breakdown["penalty_no_loading_source"] = -pen["no_loading_source"]
        if t["confidence"] == "low":
            breakdown["penalty_low_confidence"] = -pen["low_confidence"]
        score += sum(v for k, v in breakdown.items() if k.startswith("penalty_"))
        results.append((round(score, 1), breakdown))
    return results
