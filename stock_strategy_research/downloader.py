"""Download and filter Korean stock data for the backtester."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re
from time import sleep

import pandas as pd
import requests
from bs4 import BeautifulSoup

from stock_strategy_research.data import normalize_symbol


KOSPI200_INDEX_CODE = "1028"


@dataclass(frozen=True)
class DownloadConfig:
    start_date: str = "2019-01-01"
    end_date: str | None = None
    data_dir: Path = Path("stock_data")
    universe_out: Path = Path("kospi200.csv")
    universe_all_out: Path = Path("kospi200_all.csv")
    universe_source: str = "kospi200"
    min_avg_trading_value: float = 5_000_000_000.0
    avg_window: int = 20
    sleep_seconds: float = 0.25
    universe_lookback_days: int = 30
    refresh: bool = False


@dataclass(frozen=True)
class DownloadResult:
    universe_all: pd.DataFrame
    universe_filtered: pd.DataFrame
    downloaded_count: int
    skipped_count: int
    failed_count: int


def _format_yyyymmdd(value: str | None) -> str:
    if value is None:
        return pd.Timestamp.today().strftime("%Y%m%d")
    return pd.to_datetime(value).strftime("%Y%m%d")


def _load_pykrx_stock():
    try:
        from pykrx import stock
    except ImportError as exc:
        raise RuntimeError(
            "pykrx가 설치되어 있지 않습니다. 먼저 `pip install -r requirements.txt`를 실행하세요."
        ) from exc
    return stock


def _load_finance_datareader():
    try:
        import FinanceDataReader as fdr
    except ImportError as exc:
        raise RuntimeError(
            "FinanceDataReader가 설치되어 있지 않습니다. 먼저 `pip install -r requirements.txt`를 실행하세요."
        ) from exc
    return fdr


def _extract_tickers(raw_tickers) -> list[str]:
    if raw_tickers is None:
        return []
    if isinstance(raw_tickers, pd.DataFrame):
        if raw_tickers.empty:
            return []
        for column in ["티커", "종목코드", "ticker", "symbol", "code"]:
            if column in raw_tickers.columns:
                return [normalize_symbol(value) for value in raw_tickers[column].dropna().astype(str)]
        if raw_tickers.index.size > 0:
            return [normalize_symbol(value) for value in raw_tickers.index.astype(str)]
        return []
    if isinstance(raw_tickers, pd.Series):
        return [normalize_symbol(value) for value in raw_tickers.dropna().astype(str)]
    return [normalize_symbol(value) for value in raw_tickers if pd.notna(value)]


def _find_column(columns, candidates: tuple[str, ...]) -> str | None:
    lowered = {str(column).strip().lower(): column for column in columns}
    for candidate in candidates:
        if candidate.lower() in lowered:
            return lowered[candidate.lower()]
    return None


def _extract_universe_from_frame(frame: pd.DataFrame) -> pd.DataFrame:
    if frame.empty:
        return pd.DataFrame(columns=["symbol", "name"])

    symbol_column = _find_column(
        frame.columns,
        ("symbol", "code", "ticker", "종목코드", "단축코드", "isu_srt_cd", "isu_cd"),
    )
    name_column = _find_column(
        frame.columns,
        ("name", "종목명", "종목약명", "isu_abbrv", "kor_sec_nam", "corp_name"),
    )

    if symbol_column is None:
        symbols = pd.Series(frame.index.astype(str), index=frame.index)
    else:
        symbols = frame[symbol_column].astype(str)

    if name_column is None:
        names = symbols
    else:
        names = frame[name_column].astype(str)

    universe = pd.DataFrame({"symbol": symbols.map(normalize_symbol), "name": names})
    universe = universe[universe["symbol"].str.fullmatch(r"\d{6}", na=False)]
    return universe.drop_duplicates("symbol").sort_values("symbol")


def get_fdr_kospi200_universe() -> pd.DataFrame:
    fdr = _load_finance_datareader()
    universe = _extract_universe_from_frame(fdr.SnapDataReader("KRX/INDEX/STOCK/1028"))
    if universe.empty:
        raise RuntimeError("FinanceDataReader에서 코스피200 구성 종목을 조회하지 못했습니다.")
    universe["index_date"] = ""
    universe["universe_source"] = "kospi200_fdr"
    return universe


def get_fdr_kospi_universe() -> pd.DataFrame:
    fdr = _load_finance_datareader()
    universe = _extract_universe_from_frame(fdr.StockListing("KOSPI"))
    if universe.empty:
        raise RuntimeError("FinanceDataReader에서 코스피 종목 목록을 조회하지 못했습니다.")
    universe["index_date"] = ""
    universe["universe_source"] = "kospi_fdr"
    return universe


def get_naver_kospi200_universe(max_pages: int = 30) -> pd.DataFrame:
    rows = []
    headers = {"User-Agent": "Mozilla/5.0"}
    for page in range(1, max_pages + 1):
        url = f"https://finance.naver.com/sise/entryJongmok.naver?type=KPI200&page={page}"
        response = requests.get(url, headers=headers, timeout=10)
        response.raise_for_status()
        text = response.content.decode(response.apparent_encoding or "euc-kr", errors="replace")
        soup = BeautifulSoup(text, "html.parser")
        links = soup.select("td.ctg a[href*='item']")
        if not links:
            break

        for link in links:
            href = link.get("href", "")
            match = re.search(r"code=(\d{6})", href)
            if match is None:
                continue
            rows.append({"symbol": match.group(1), "name": link.get_text(strip=True)})

    universe = pd.DataFrame(rows)
    if universe.empty:
        raise RuntimeError("네이버 금융에서 코스피200 구성 종목을 조회하지 못했습니다.")
    universe = universe.drop_duplicates("symbol").sort_values("symbol")
    universe["index_date"] = ""
    universe["universe_source"] = "kospi200_naver"
    return universe


def get_kospi200_universe(index_date: str, lookback_days: int = 30) -> pd.DataFrame:
    stock = _load_pykrx_stock()
    base_date = pd.to_datetime(index_date)
    tickers = []
    used_date = None

    for offset in range(lookback_days + 1):
        lookup_date = (base_date - pd.Timedelta(days=offset)).strftime("%Y%m%d")
        try:
            tickers = _extract_tickers(stock.get_index_portfolio_deposit_file(KOSPI200_INDEX_CODE, lookup_date))
        except (IndexError, KeyError, ValueError):
            tickers = []
        if len(tickers) > 0:
            used_date = lookup_date
            break

    if not tickers:
        raise RuntimeError(
            f"코스피200 구성 종목을 조회하지 못했습니다. 기준일 {index_date}부터 "
            f"{lookback_days}일 전까지 pykrx 조회 결과가 비어 있습니다."
        )

    rows = []
    for ticker in tickers:
        symbol = normalize_symbol(ticker)
        rows.append({"symbol": symbol, "name": stock.get_market_ticker_name(symbol)})
    universe = pd.DataFrame(rows).drop_duplicates("symbol").sort_values("symbol")
    universe["index_date"] = used_date
    universe["universe_source"] = "kospi200_pykrx"
    return universe


def get_universe(config: DownloadConfig, end_yyyymmdd: str) -> pd.DataFrame:
    if config.universe_source == "kospi":
        return get_fdr_kospi_universe()
    if config.universe_source != "kospi200":
        raise ValueError("universe_source는 kospi200 또는 kospi만 지원합니다.")

    errors = []
    try:
        return get_kospi200_universe(end_yyyymmdd, config.universe_lookback_days)
    except Exception as exc:
        errors.append(str(exc))

    try:
        return get_fdr_kospi200_universe()
    except Exception as exc:
        errors.append(str(exc))

    try:
        return get_naver_kospi200_universe()
    except Exception as exc:
        errors.append(str(exc))

    raise RuntimeError("코스피200 투자대상 조회에 실패했습니다.\n" + "\n".join(f"- {error}" for error in errors))


def normalize_ohlcv(raw: pd.DataFrame) -> pd.DataFrame:
    if raw.empty:
        return pd.DataFrame(columns=["date", "open", "high", "low", "close", "volume", "trading_value"])

    df = raw.reset_index().rename(
        columns={
            "날짜": "date",
            "시가": "open",
            "고가": "high",
            "저가": "low",
            "종가": "close",
            "거래량": "volume",
            "거래대금": "trading_value",
        }
    )

    required = ["date", "open", "high", "low", "close", "volume"]
    if not set(required).issubset(df.columns) and len(df.columns) >= 6:
        positional = df.iloc[:, :6].copy()
        positional.columns = required
        df = positional
    else:
        missing = sorted(set(required) - set(df.columns))
        if missing:
            raise ValueError(f"pykrx OHLCV 결과에 필요한 컬럼이 없습니다: {', '.join(missing)}")
        keep_columns = required + (["trading_value"] if "trading_value" in df.columns else [])
        df = df[keep_columns].copy()

    df["date"] = pd.to_datetime(df["date"]).dt.strftime("%Y-%m-%d")
    for column in ["open", "high", "low", "close", "volume"]:
        df[column] = pd.to_numeric(df[column], errors="coerce")
    if "trading_value" in df.columns:
        df["trading_value"] = pd.to_numeric(df["trading_value"], errors="coerce")
    else:
        df["trading_value"] = df["close"] * df["volume"]
    df = df.dropna()
    df = df[df[["open", "high", "low", "close"]].gt(0).all(axis=1)]
    return df


def download_stock_ohlcv(symbol: str, start_yyyymmdd: str, end_yyyymmdd: str) -> pd.DataFrame:
    stock = _load_pykrx_stock()
    raw = stock.get_market_ohlcv_by_date(start_yyyymmdd, end_yyyymmdd, symbol)
    return normalize_ohlcv(raw)


def build_universe_row(symbol: str, name: str, prices: pd.DataFrame, avg_window: int) -> dict[str, object]:
    trading_value_ma = prices["trading_value"].rolling(avg_window).mean()
    latest_avg_trading_value = float(trading_value_ma.dropna().iloc[-1]) if trading_value_ma.notna().any() else 0.0
    return {
        "symbol": symbol,
        "name": name,
        "rows": len(prices),
        "first_date": prices["date"].iloc[0] if not prices.empty else "",
        "last_date": prices["date"].iloc[-1] if not prices.empty else "",
        "latest_close": float(prices["close"].iloc[-1]) if not prices.empty else 0.0,
        "avg_trading_value_20": latest_avg_trading_value,
        "is_tradeable": bool(not prices.empty and latest_avg_trading_value > 0),
    }


def download_and_filter_data(config: DownloadConfig) -> DownloadResult:
    config.data_dir.mkdir(parents=True, exist_ok=True)
    start_yyyymmdd = _format_yyyymmdd(config.start_date)
    end_yyyymmdd = _format_yyyymmdd(config.end_date)
    universe = get_universe(config, end_yyyymmdd)

    rows = []
    downloaded_count = 0
    skipped_count = 0
    failed_count = 0

    for stock_row in universe.itertuples(index=False):
        symbol = normalize_symbol(stock_row.symbol)
        name = str(stock_row.name)
        out_path = config.data_dir / f"{symbol}.csv"

        try:
            if out_path.exists() and not config.refresh:
                prices = pd.read_csv(out_path)
                skipped_count += 1
            else:
                prices = download_stock_ohlcv(symbol, start_yyyymmdd, end_yyyymmdd)
                if prices.empty:
                    failed_count += 1
                    rows.append(
                        {
                            "symbol": symbol,
                            "name": name,
                            "rows": 0,
                            "first_date": "",
                            "last_date": "",
                            "latest_close": 0.0,
                            "avg_trading_value_20": 0.0,
                            "is_tradeable": False,
                        }
                    )
                    continue
                prices.to_csv(out_path, index=False)
                downloaded_count += 1
                sleep(config.sleep_seconds)

            rows.append(build_universe_row(symbol, name, prices, config.avg_window))
        except Exception as exc:  # pykrx/network errors should not stop the whole batch.
            failed_count += 1
            rows.append(
                {
                    "symbol": symbol,
                    "name": name,
                    "rows": 0,
                    "first_date": "",
                    "last_date": "",
                    "latest_close": 0.0,
                    "avg_trading_value_20": 0.0,
                    "is_tradeable": False,
                    "error": str(exc),
                }
            )

    universe_all = pd.DataFrame(rows).sort_values(["is_tradeable", "avg_trading_value_20"], ascending=[False, False])
    universe_filtered = universe_all[
        (universe_all["is_tradeable"])
        & (universe_all["avg_trading_value_20"] >= config.min_avg_trading_value)
    ].copy()

    universe_all.to_csv(config.universe_all_out, index=False)
    universe_filtered[["symbol", "name"]].to_csv(config.universe_out, index=False)
    return DownloadResult(
        universe_all=universe_all,
        universe_filtered=universe_filtered,
        downloaded_count=downloaded_count,
        skipped_count=skipped_count,
        failed_count=failed_count,
    )

