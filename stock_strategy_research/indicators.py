"""Daily stock indicators used by the scoring engine."""

from __future__ import annotations

import numpy as np
import pandas as pd


def calculate_atr(data: pd.DataFrame, period: int) -> pd.Series:
    high_low = data["high"] - data["low"]
    high_close_prev = (data["high"] - data["close"].shift(1)).abs()
    low_close_prev = (data["low"] - data["close"].shift(1)).abs()
    true_range = pd.concat([high_low, high_close_prev, low_close_prev], axis=1).max(axis=1)
    return true_range.rolling(window=period).mean()


def calculate_adx(data: pd.DataFrame, period: int = 14) -> pd.Series:
    high = data["high"]
    low = data["low"]
    close = data["close"]

    up_move = high.diff()
    down_move = -low.diff()
    plus_dm = up_move.where((up_move > down_move) & (up_move > 0), 0.0)
    minus_dm = down_move.where((down_move > up_move) & (down_move > 0), 0.0)

    high_low = high - low
    high_close_prev = (high - close.shift(1)).abs()
    low_close_prev = (low - close.shift(1)).abs()
    true_range = pd.concat([high_low, high_close_prev, low_close_prev], axis=1).max(axis=1)

    atr = true_range.rolling(window=period).mean()
    plus_di = 100 * (plus_dm.rolling(window=period).mean() / atr)
    minus_di = 100 * (minus_dm.rolling(window=period).mean() / atr)
    dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di)
    return dx.rolling(window=period).mean()


def _is_strict_pivot_high(values: pd.Series, center_idx: int, length: int) -> bool:
    center = values.iloc[center_idx]
    left = values.iloc[center_idx - length : center_idx]
    right = values.iloc[center_idx + 1 : center_idx + length + 1]
    return bool(center > left.max() and center > right.max())


def _is_strict_pivot_low(values: pd.Series, center_idx: int, length: int) -> bool:
    center = values.iloc[center_idx]
    left = values.iloc[center_idx - length : center_idx]
    right = values.iloc[center_idx + 1 : center_idx + length + 1]
    return bool(center < left.min() and center < right.min())


def add_pivots(data: pd.DataFrame, length: int) -> pd.DataFrame:
    df = data.copy()
    df["pivot_high"] = np.nan
    df["pivot_low"] = np.nan
    df["confirmed_pivot_high"] = np.nan
    df["confirmed_pivot_low"] = np.nan

    for center_idx in range(length, len(df) - length):
        confirm_idx = center_idx + length
        if _is_strict_pivot_high(df["high"], center_idx, length):
            df.iloc[confirm_idx, df.columns.get_loc("confirmed_pivot_high")] = float(df["high"].iloc[center_idx])
            df.iloc[center_idx, df.columns.get_loc("pivot_high")] = float(df["high"].iloc[center_idx])
        if _is_strict_pivot_low(df["low"], center_idx, length):
            df.iloc[confirm_idx, df.columns.get_loc("confirmed_pivot_low")] = float(df["low"].iloc[center_idx])
            df.iloc[center_idx, df.columns.get_loc("pivot_low")] = float(df["low"].iloc[center_idx])
    return df


def add_market_structure(data: pd.DataFrame) -> pd.DataFrame:
    df = data.copy()
    df["last_pivot_high"] = np.nan
    df["last_pivot_low"] = np.nan
    df["last_high_label"] = None
    df["last_low_label"] = None
    df["trend_state"] = "TREND_NEUTRAL"

    previous_high = np.nan
    previous_low = np.nan
    last_high = np.nan
    last_low = np.nan
    last_high_label = None
    last_low_label = None

    for row_idx, (_, row) in enumerate(df.iterrows()):
        if pd.notna(row["confirmed_pivot_high"]):
            last_high = float(row["confirmed_pivot_high"])
            last_high_label = "HH" if pd.notna(previous_high) and last_high > previous_high else "LH"
            previous_high = last_high
        if pd.notna(row["confirmed_pivot_low"]):
            last_low = float(row["confirmed_pivot_low"])
            last_low_label = "HL" if pd.notna(previous_low) and last_low > previous_low else "LL"
            previous_low = last_low

        if last_high_label == "HH" and last_low_label == "HL":
            trend_state = "TREND_UP"
        elif last_high_label == "LH" and last_low_label == "LL":
            trend_state = "TREND_DOWN"
        else:
            trend_state = "TREND_NEUTRAL"

        df.iloc[row_idx, df.columns.get_loc("last_pivot_high")] = last_high
        df.iloc[row_idx, df.columns.get_loc("last_pivot_low")] = last_low
        df.iloc[row_idx, df.columns.get_loc("last_high_label")] = last_high_label
        df.iloc[row_idx, df.columns.get_loc("last_low_label")] = last_low_label
        df.iloc[row_idx, df.columns.get_loc("trend_state")] = trend_state

    return df


def prepare_stock_indicators(data: pd.DataFrame, atr_period: int, pivot_length: int) -> pd.DataFrame:
    df = data.copy()
    df["return_1d"] = df["close"].pct_change()
    df["ma_5"] = df["close"].rolling(5).mean()
    df["ma_20"] = df["close"].rolling(20).mean()
    df["ma_60"] = df["close"].rolling(60).mean()
    df["ma_120"] = df["close"].rolling(120).mean()
    df["ema_200"] = df["close"].ewm(span=200, adjust=False).mean()
    df["ma_20_slope"] = df["ma_20"].pct_change(5)
    df["ma_60_slope"] = df["ma_60"].pct_change(10)
    df["ma_20_slope_prev"] = df["ma_20_slope"].shift(5)
    df["ma_60_slope_prev"] = df["ma_60_slope"].shift(10)
    df["price_velocity"] = df["close"].pct_change(5)
    df["price_acceleration"] = df["price_velocity"] - df["price_velocity"].shift(5)
    df["high_20"] = df["high"].rolling(20).max()
    df["low_20"] = df["low"].rolling(20).min()
    df["low_20_prev"] = df["low_20"].shift(20)
    df["atr"] = calculate_atr(df, atr_period)
    df["atr_pct"] = df["atr"] / df["close"]
    df["adx_14"] = calculate_adx(df, 14)
    df["std_20"] = df["return_1d"].rolling(20).std()
    df["std_60"] = df["return_1d"].rolling(60).std()
    df["volume_ma_20"] = df["volume"].rolling(20).mean()
    df["volume_ratio_20"] = df["volume"] / df["volume_ma_20"]
    df["trading_value_ma_20"] = df["trading_value"].rolling(20).mean()
    df = add_pivots(df, pivot_length)
    return add_market_structure(df)

