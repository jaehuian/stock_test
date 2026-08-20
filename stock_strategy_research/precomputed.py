"""Precomputed ranking/market-filter loaders shared by research runners."""

from __future__ import annotations

from pathlib import Path

import pandas as pd


def load_precomputed_case(
    case_dir: Path,
) -> tuple[dict[str, pd.DataFrame], pd.DataFrame, pd.DataFrame]:
    if not case_dir.exists():
        raise FileNotFoundError(f"기존 케이스 결과 폴더가 없습니다: {case_dir}")
    daily_ranking = pd.read_csv(
        case_dir / "daily_ranking.csv",
        dtype={"symbol": str},
        parse_dates=["date"],
    )
    market_filter = pd.read_csv(case_dir / "market_filter.csv", parse_dates=["date"])
    daily_ranking["symbol"] = daily_ranking["symbol"].str.zfill(6)
    frames: dict[str, pd.DataFrame] = {}
    for symbol, symbol_frame in daily_ranking.groupby("symbol", sort=False):
        frame = symbol_frame.sort_values("date").set_index("date")
        frames[symbol] = frame[["close", "name"]].copy()
    return frames, daily_ranking, market_filter


def add_market_filter_inputs(
    frames: dict[str, pd.DataFrame],
    market_filter: pd.DataFrame,
) -> pd.DataFrame:
    market = market_filter.copy().sort_values("date")
    for period in (100, 150, 200, 250, 300):
        market[f"market_ema{period}"] = market["market_proxy"].ewm(
            span=period,
            adjust=False,
        ).mean()

    trend_rows = []
    for symbol, frame in frames.items():
        stock = frame[["close"]].copy().sort_index()
        stock["trend_up"] = stock["close"] > stock["close"].ewm(
            span=200,
            adjust=False,
        ).mean()
        trend_rows.append(stock["trend_up"].rename(symbol))
    if trend_rows:
        trend = pd.concat(trend_rows, axis=1).mean(axis=1).reset_index()
        trend.columns = ["date", "trend_up_ratio"]
        market = market.merge(trend, on="date", how="left")
    else:
        market["trend_up_ratio"] = 0.0
    market["trend_up_ratio"] = pd.to_numeric(
        market["trend_up_ratio"],
        errors="coerce",
    ).fillna(0.0)
    return market
