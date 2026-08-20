"""CSV based Korean stock OHLCV loading utilities."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd


@dataclass(frozen=True)
class StockData:
    symbol: str
    name: str
    prices: pd.DataFrame


COLUMN_ALIASES = {
    "date": "date",
    "datetime": "date",
    "날짜": "date",
    "일자": "date",
    "open": "open",
    "시가": "open",
    "high": "high",
    "고가": "high",
    "low": "low",
    "저가": "low",
    "close": "close",
    "종가": "close",
    "adj close": "close",
    "volume": "volume",
    "거래량": "volume",
    "trading_value": "trading_value",
    "amount": "trading_value",
    "value": "trading_value",
    "거래대금": "trading_value",
    "symbol": "symbol",
    "ticker": "symbol",
    "code": "symbol",
    "종목코드": "symbol",
    "name": "name",
    "종목명": "name",
}


def normalize_symbol(symbol: str) -> str:
    text = str(symbol).strip()
    if text.endswith(".0") and text[:-2].isdigit():
        text = text[:-2]
    return text.zfill(6) if text.isdigit() and len(text) <= 6 else text


def _normalize_columns(data: pd.DataFrame) -> pd.DataFrame:
    normalized = {}
    for column in data.columns:
        key = str(column).strip().lower()
        normalized[column] = COLUMN_ALIASES.get(key, key)
    return data.rename(columns=normalized)


def load_universe(universe_path: Path | None) -> pd.DataFrame | None:
    if universe_path is None:
        return None

    universe = _normalize_columns(pd.read_csv(universe_path, dtype={"symbol": str, "code": str, "종목코드": str}))
    if "symbol" not in universe.columns:
        raise ValueError("universe CSV에는 symbol 또는 종목코드 컬럼이 필요합니다.")
    universe["symbol"] = universe["symbol"].map(normalize_symbol)
    if "name" not in universe.columns:
        universe["name"] = universe["symbol"]
    return universe[["symbol", "name"]].drop_duplicates("symbol")


def load_price_csv(path: Path, fallback_symbol: str | None = None, fallback_name: str | None = None) -> StockData:
    raw = _normalize_columns(pd.read_csv(path, dtype={"symbol": str, "code": str, "종목코드": str}))
    required = {"date", "open", "high", "low", "close", "volume"}
    missing = sorted(required - set(raw.columns))
    if missing:
        raise ValueError(f"{path} CSV에 필수 컬럼이 없습니다: {', '.join(missing)}")

    symbol = fallback_symbol
    if symbol is None and "symbol" in raw.columns and raw["symbol"].notna().any():
        symbol = normalize_symbol(raw["symbol"].dropna().iloc[0])
    if symbol is None:
        symbol = normalize_symbol(path.stem)

    name = fallback_name or symbol
    if fallback_name is None and "name" in raw.columns and raw["name"].notna().any():
        name = str(raw["name"].dropna().iloc[0])

    prices = raw.copy()
    prices["date"] = pd.to_datetime(prices["date"])
    prices = prices.sort_values("date").drop_duplicates("date").set_index("date")
    for column in ["open", "high", "low", "close", "volume"]:
        prices[column] = pd.to_numeric(prices[column], errors="coerce")
    if "trading_value" in prices.columns:
        prices["trading_value"] = pd.to_numeric(prices["trading_value"], errors="coerce")
    else:
        prices["trading_value"] = prices["close"] * prices["volume"]

    prices = prices[["open", "high", "low", "close", "volume", "trading_value"]].dropna()
    prices = prices[prices[["open", "high", "low", "close"]].gt(0).all(axis=1)]
    return StockData(symbol=symbol, name=name, prices=prices)


def load_stock_data(data_dir: Path, universe_path: Path | None = None) -> dict[str, StockData]:
    if not data_dir.exists():
        raise FileNotFoundError(f"주식 데이터 폴더가 없습니다: {data_dir}")

    universe = load_universe(universe_path)
    universe_by_symbol = {}
    if universe is not None:
        universe_by_symbol = {row.symbol: row.name for row in universe.itertuples(index=False)}

    stocks: dict[str, StockData] = {}
    for path in sorted(data_dir.glob("*.csv")):
        fallback_symbol = normalize_symbol(path.stem)
        if universe_by_symbol and fallback_symbol not in universe_by_symbol:
            continue
        stock = load_price_csv(path, fallback_symbol, universe_by_symbol.get(fallback_symbol))
        if stock.prices.empty:
            continue
        stocks[stock.symbol] = stock

    if not stocks:
        raise ValueError("백테스트할 CSV 데이터를 찾지 못했습니다.")
    return stocks

