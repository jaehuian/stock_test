"""Independent stock strategy scoring functions."""

from __future__ import annotations

import numpy as np
import pandas as pd


def _score(value: float, low: float, high: float) -> float:
    if pd.isna(value):
        return 0.0
    if high == low:
        return 0.0
    return float(np.clip((value - low) / (high - low), 0, 1) * 100)


def inflection_turning_point_score(row: pd.Series, prev_row: pd.Series | None = None) -> float:
    """Turning-point trend score from README2: slope turn, acceleration, higher lows, volume, trend state."""
    score = 0.0

    ma20_turn = row.get("ma_20_slope_prev", np.nan) <= 0.0 and row.get("ma_20_slope", np.nan) > 0.0
    ma60_improving = row.get("ma_60_slope", np.nan) > row.get("ma_60_slope_prev", np.nan)
    if ma20_turn:
        score += 20
    elif row.get("ma_20_slope_prev", np.nan) < row.get("ma_20_slope", np.nan) <= 0.015:
        score += 10
    if ma60_improving:
        score += 10

    acceleration = row.get("price_acceleration", np.nan)
    if pd.notna(acceleration) and acceleration > 0:
        score += _score(acceleration, 0.0, 0.08) * 0.3

    if row.get("last_low_label") == "HL":
        score += 15
    if row.get("trend_state") == "TREND_UP":
        score += 10

    volume_ratio = row.get("volume_ratio_20", np.nan)
    if pd.notna(volume_ratio) and volume_ratio >= 1.5:
        score += 15
    elif pd.notna(volume_ratio) and volume_ratio >= 1.1:
        score += 8

    # Avoid late-stage chasing: prefer early turns near MA20, not far extended moves.
    if pd.notna(row.get("ma_20")) and row["ma_20"] > 0:
        extension = row["close"] / row["ma_20"] - 1
        if 0 <= extension <= 0.12:
            score += 10
        elif extension > 0.25:
            score -= 20

    return float(np.clip(score, 0, 100))


def stock_ema200_atr_breakout_score(
    row: pd.Series,
    prev_row: pd.Series | None = None,
    atr_breakout_k: float = 1.0,
) -> float:
    """Daily stock EMA200 + ATR breakout strategy."""
    if prev_row is None:
        return 0.0
    if pd.isna(row.get("ema_200")) or pd.isna(prev_row.get("atr")) or prev_row["atr"] <= 0:
        return 0.0
    if row["close"] <= row["ema_200"]:
        return 0.0

    trigger = prev_row["close"] + (prev_row["atr"] * atr_breakout_k)
    if row["close"] <= trigger:
        return 0.0

    breakout_strength = (row["close"] - trigger) / prev_row["atr"]
    volume_bonus = 10 if pd.notna(row.get("volume_ratio_20")) and row["volume_ratio_20"] >= 1.2 else 0
    strength_bonus = _score(breakout_strength, 0.0, 1.5) * 0.3
    return float(np.clip(65 + volume_bonus + strength_bonus, 0, 100))


def add_strategy_scores(data: pd.DataFrame, atr_breakout_k: float = 1.0) -> pd.DataFrame:
    df = data.copy()
    inflection_scores = []
    stock_atr_scores = []

    for idx in range(len(df)):
        row = df.iloc[idx]
        prev_row = df.iloc[idx - 1] if idx > 0 else None
        inflection_scores.append(inflection_turning_point_score(row, prev_row))
        stock_atr_scores.append(stock_ema200_atr_breakout_score(row, prev_row, atr_breakout_k))

    df["stock_ema200_atr_breakout_score"] = stock_atr_scores
    df["inflection_turning_point_score"] = inflection_scores
    df["hybrid_inflection_atr_score"] = df["inflection_turning_point_score"].where(
        df["stock_ema200_atr_breakout_score"] > 0,
        0.0,
    )
    return df


SCORE_COLUMNS = {
    "stock_ema200_atr_breakout": "stock_ema200_atr_breakout_score",
    "inflection_turning_point": "inflection_turning_point_score",
    "hybrid_inflection_atr": "hybrid_inflection_atr_score",
}

