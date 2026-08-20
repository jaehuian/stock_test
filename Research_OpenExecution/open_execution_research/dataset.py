"""전일 장 종료 시점에 확정 가능한 연구 지표 데이터셋."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from stock_strategy_research.data import load_price_csv


ENTRY_COLUMNS = (
    "entry_previous_high_breakout",
    "entry_ema20_above",
    "entry_ema20_slope_positive",
    "entry_bb_width_maintained",
    "entry_price_velocity_positive",
    "entry_price_acceleration_positive",
)


def _signal_indicators(prices: pd.DataFrame, symbol: str) -> pd.DataFrame:
    close = prices["close"].astype(float)
    ema20 = close.ewm(span=20, adjust=False).mean()
    ema200 = close.ewm(span=200, adjust=False).mean()
    ema20_slope = ema20.pct_change(5)
    velocity = close.pct_change(5)
    acceleration = velocity - velocity.shift(5)
    bb_width = 4.0 * close.rolling(20).std() / close

    indicators = pd.DataFrame(
        {
            "date": prices.index,
            "symbol": symbol,
            "signal_open": prices["open"].to_numpy(),
            "signal_high": prices["high"].to_numpy(),
            "signal_previous_high": prices["high"].shift(1).to_numpy(),
            "signal_ema20": ema20.to_numpy(),
            "signal_ema200": ema200.to_numpy(),
            "signal_ema20_slope": ema20_slope.to_numpy(),
            "signal_bb_width": bb_width.to_numpy(),
            "signal_price_velocity": velocity.to_numpy(),
            "signal_price_acceleration": acceleration.to_numpy(),
        }
    )
    indicators["entry_previous_high_breakout"] = (
        close > prices["high"].shift(1)
    ).astype(float).to_numpy() * 100.0
    indicators["entry_ema20_above"] = (close > ema20).astype(float).to_numpy() * 100.0
    indicators["entry_ema20_slope_positive"] = (
        ema20_slope > 0
    ).astype(float).to_numpy() * 100.0
    indicators["entry_bb_width_maintained"] = (
        bb_width >= bb_width.shift(1)
    ).astype(float).to_numpy() * 100.0
    indicators["entry_price_velocity_positive"] = (
        velocity > 0
    ).astype(float).to_numpy() * 100.0
    indicators["entry_price_acceleration_positive"] = (
        acceleration > 0
    ).astype(float).to_numpy() * 100.0
    return indicators


def enrich_research_data(
    frames: dict[str, pd.DataFrame],
    daily_ranking: pd.DataFrame,
    data_dir: Path,
) -> tuple[dict[str, pd.DataFrame], pd.DataFrame]:
    """원본 OHLCV의 Open과 전일 종가 확정형 지표를 결합한다."""
    enriched_frames: dict[str, pd.DataFrame] = {}
    indicator_rows: list[pd.DataFrame] = []
    missing_symbols: list[str] = []

    for symbol, frame in frames.items():
        price_path = data_dir / f"{symbol}.csv"
        if not price_path.exists():
            missing_symbols.append(symbol)
            continue
        prices = load_price_csv(price_path, fallback_symbol=symbol).prices

        enriched = frame.copy()
        for column in ("open", "high", "low"):
            enriched[column] = prices[column].reindex(enriched.index)
        enriched_frames[symbol] = enriched
        indicator_rows.append(_signal_indicators(prices, symbol))

    if missing_symbols:
        raise FileNotFoundError(
            "OHLCV 데이터가 없는 종목: " + ", ".join(missing_symbols)
        )

    indicators = pd.concat(indicator_rows, ignore_index=True)
    ranking = daily_ranking.merge(indicators, on=["date", "symbol"], how="left")
    ranking[list(ENTRY_COLUMNS)] = ranking[list(ENTRY_COLUMNS)].fillna(0.0)
    return enriched_frames, ranking


def prepare_case_ranking(
    daily_ranking: pd.DataFrame,
    entry_signal_column: str | None,
) -> pd.DataFrame:
    """기존 백테스터의 ATR 확인 슬롯에 연구 진입 신호를 주입한다."""
    if entry_signal_column is None:
        return daily_ranking
    if entry_signal_column not in daily_ranking.columns:
        raise ValueError(f"진입 신호 컬럼이 없습니다: {entry_signal_column}")
    ranking = daily_ranking.copy()
    ranking["research_entry_score"] = ranking[entry_signal_column].astype(float)
    return ranking
