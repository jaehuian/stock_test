"""README8 Feature registry와 date×symbol Feature DB 생성."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from feature_research.config import FeatureResearchConfig
from feature_research.external import load_external_features
from feature_research.quality import DataQualityLog
from stock_strategy_research.data import load_stock_data
from stock_strategy_research.indicators import calculate_atr


TARGET_COLUMNS = (
    "target_next_open_to_close",
    "target_next_close_to_close",
)
ID_COLUMNS = ("date", "symbol", "name", "sector")


def _rsi(close: pd.Series, period: int = 14) -> pd.Series:
    delta = close.diff()
    gain = delta.clip(lower=0).rolling(period).mean()
    loss = (-delta.clip(upper=0)).rolling(period).mean()
    relative_strength = gain / loss.replace(0, np.nan)
    return 100.0 - 100.0 / (1.0 + relative_strength)


def _stock_features(
    symbol: str,
    name: str,
    prices: pd.DataFrame,
) -> pd.DataFrame:
    close = prices["close"].astype(float)
    high = prices["high"].astype(float)
    low = prices["low"].astype(float)
    open_price = prices["open"].astype(float)
    volume = prices["volume"].astype(float)
    trading_value = prices["trading_value"].astype(float)

    ema20 = close.ewm(span=20, adjust=False).mean()
    ema60 = close.ewm(span=60, adjust=False).mean()
    ema120 = close.ewm(span=120, adjust=False).mean()
    ema200 = close.ewm(span=200, adjust=False).mean()
    return1 = close.pct_change()
    velocity = close.pct_change(5)
    atr14 = calculate_atr(prices, 14)

    ema12 = close.ewm(span=12, adjust=False).mean()
    ema26 = close.ewm(span=26, adjust=False).mean()
    macd = ema12 - ema26
    macd_signal = macd.ewm(span=9, adjust=False).mean()

    signed_volume = np.sign(close.diff()).fillna(0.0) * volume
    obv = signed_volume.cumsum()
    typical_price = (high + low + close) / 3.0
    rolling_vwap = (
        (typical_price * volume).rolling(20).sum()
        / volume.rolling(20).sum().replace(0, np.nan)
    )

    frame = pd.DataFrame(
        {
            "date": prices.index,
            "symbol": symbol,
            "name": name,
            "close": close,
            "open": open_price,
            "trading_value_ma20": trading_value.rolling(20).mean(),
            "price_gap_pct": open_price / close.shift(1) - 1.0,
            "price_gap_direction": np.sign(open_price / close.shift(1) - 1.0),
            "price_return_1d": return1,
            "price_return_5d": close.pct_change(5),
            "price_return_20d": close.pct_change(20),
            "price_return_60d": close.pct_change(60),
            "trend_ema20": ema20,
            "trend_ema60": ema60,
            "trend_ema120": ema120,
            "trend_ema200": ema200,
            "trend_ema20_slope_5d": ema20.pct_change(5),
            "trend_ema60_slope_10d": ema60.pct_change(10),
            "trend_ema120_slope_20d": ema120.pct_change(20),
            "trend_ema200_slope_20d": ema200.pct_change(20),
            "trend_ema20_distance": close / ema20 - 1.0,
            "trend_ema60_distance": close / ema60 - 1.0,
            "trend_ema120_distance": close / ema120 - 1.0,
            "trend_ema200_distance": close / ema200 - 1.0,
            "momentum_rsi14": _rsi(close, 14),
            "momentum_macd": macd,
            "momentum_macd_signal": macd_signal,
            "momentum_macd_histogram": macd - macd_signal,
            "momentum_roc20": close.pct_change(20),
            "momentum_price_velocity": velocity,
            "momentum_price_acceleration": velocity - velocity.shift(5),
            "volatility_atr14": atr14,
            "volatility_atr_ratio": atr14 / close,
            "volatility_bb_width20": 4.0 * close.rolling(20).std() / close,
            "volatility_historical20": return1.rolling(20).std() * (252**0.5),
            "volume_ratio20": volume / volume.rolling(20).mean(),
            "volume_trading_value20": trading_value.rolling(20).mean(),
            "volume_obv": obv,
            "volume_obv_change20": obv.diff(20),
            "volume_vwap_distance20": close / rolling_vwap - 1.0,
            "target_next_open_to_close": close.shift(-1) / open_price.shift(-1)
            - 1.0,
            "target_next_close_to_close": close.shift(-1) / close - 1.0,
        }
    )
    return frame.reset_index(drop=True)


def _market_features(database: pd.DataFrame) -> pd.DataFrame:
    working = database[
        ["date", "symbol", "price_return_1d", "price_return_20d", "close", "trend_ema200"]
    ].copy()
    working["advanced"] = working["price_return_1d"] > 0
    working["declined"] = working["price_return_1d"] < 0
    working["above_ema200"] = working["close"] > working["trend_ema200"]

    grouped = working.groupby("date", sort=True)
    result = grouped.agg(
        market_equal_return_1d=("price_return_1d", "mean"),
        market_equal_return_20d=("price_return_20d", "mean"),
        market_breadth_ema200=("above_ema200", "mean"),
        market_advance_count=("advanced", "sum"),
        market_decline_count=("declined", "sum"),
    ).reset_index()
    result["market_advance_decline_ratio"] = (
        result["market_advance_count"]
        / result["market_decline_count"].replace(0, np.nan)
    )
    result["market_equal_ema200"] = (
        (1.0 + result["market_equal_return_1d"].fillna(0.0)).cumprod()
        .ewm(span=200, adjust=False)
        .mean()
    )
    proxy = (1.0 + result["market_equal_return_1d"].fillna(0.0)).cumprod()
    result["market_equal_above_ema200"] = (proxy > result["market_equal_ema200"]).astype(float)
    return result


def _sector_features(database: pd.DataFrame) -> pd.DataFrame:
    valid = database.dropna(subset=["sector"]).copy()
    grouped = valid.groupby(["date", "sector"], sort=True)
    result = grouped.agg(
        sector_return_1d=("price_return_1d", "mean"),
        sector_momentum_20d=("price_return_20d", "mean"),
    ).reset_index()
    market = (
        valid.groupby("date", as_index=False)["price_return_20d"]
        .mean()
        .rename(columns={"price_return_20d": "sector_market_return_20d"})
    )
    result = result.merge(market, on="date", how="left")
    result["sector_relative_strength_20d"] = (
        result["sector_momentum_20d"] - result["sector_market_return_20d"]
    )
    return result.drop(columns=["sector_market_return_20d"])


def _feature_group(column: str) -> tuple[str, str]:
    prefixes = {
        "price_": ("Price", "cross_sectional"),
        "trend_": ("Trend", "cross_sectional"),
        "momentum_": ("Momentum", "cross_sectional"),
        "volatility_": ("Volatility", "cross_sectional"),
        "volume_": ("Volume", "cross_sectional"),
        "market_": ("Market", "time_series"),
        "sector_": ("Sector", "cross_sectional"),
        "external_": ("External Market", "time_series"),
    }
    for prefix, metadata in prefixes.items():
        if column.startswith(prefix):
            return metadata
    return "Other", "cross_sectional"


def build_feature_registry(database: pd.DataFrame) -> pd.DataFrame:
    excluded = set(ID_COLUMNS) | set(TARGET_COLUMNS) | {
        "close",
        "open",
        "trading_value_ma20",
    }
    rows = []
    for column in database.columns:
        if column in excluded or column.endswith("_source_date"):
            continue
        group, scope = _feature_group(column)
        rows.append(
            {
                "feature": column,
                "group": group,
                "validation_scope": scope,
                "signal_time": "T_close_or_earlier",
                "uses_next_open": False,
                "coverage": float(database[column].notna().mean()),
            }
        )
    return pd.DataFrame(rows)


def build_feature_database(
    config: FeatureResearchConfig,
    quality: DataQualityLog,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    stocks = load_stock_data(config.data_dir, config.universe_path)
    quality.add("local:stock_data", "ok", rows=len(stocks), message="종목 수")

    sector_map = pd.read_csv(config.sector_map_path, dtype={"symbol": str})
    sector_map["symbol"] = sector_map["symbol"].str.zfill(6)
    sector_lookup = sector_map.drop_duplicates("symbol").set_index("symbol")["sector"]
    quality.add(
        "local:sector_map",
        "ok",
        rows=len(sector_lookup),
        message="종목-섹터 매핑 수",
    )

    rows = [_stock_features(symbol, stock.name, stock.prices) for symbol, stock in stocks.items()]
    database = pd.concat(rows, ignore_index=True)
    database["date"] = pd.to_datetime(database["date"])
    database["sector"] = database["symbol"].map(sector_lookup)
    database = database[
        database["date"] >= pd.Timestamp(config.start_date)
    ].copy()
    if config.end_date:
        database = database[database["date"] <= pd.Timestamp(config.end_date)]

    market = _market_features(database)
    database = database.merge(market, on="date", how="left")
    sectors = _sector_features(database)
    database = database.merge(sectors, on=["date", "sector"], how="left")

    external = load_external_features(
        pd.DatetimeIndex(database["date"].drop_duplicates().sort_values()),
        config.start_date,
        config.end_date,
        config.external_cache_dir,
        quality,
    )
    database = database.merge(external, on="date", how="left")
    database = database.sort_values(["date", "symbol"]).reset_index(drop=True)
    registry = build_feature_registry(database)
    return database, registry
