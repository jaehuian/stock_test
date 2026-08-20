"""시장·해외 일봉 자동 다운로드와 한국 거래일 as-of 정렬."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

import pandas as pd

from feature_research.config import EXTERNAL_SYMBOLS, MARKET_SYMBOLS
from feature_research.quality import DataQualityLog


def _normalize_download(data: pd.DataFrame) -> pd.DataFrame:
    if data.empty:
        return data
    frame = data.copy()
    if isinstance(frame.columns, pd.MultiIndex):
        frame.columns = frame.columns.get_level_values(0)
    frame = frame.reset_index()
    date_column = next(
        (column for column in frame.columns if str(column).lower() in {"date", "datetime"}),
        frame.columns[0],
    )
    close_column = next(
        (column for column in frame.columns if str(column).lower() in {"close", "adj close"}),
        None,
    )
    if close_column is None:
        raise ValueError("다운로드 데이터에 Close 컬럼이 없습니다.")
    result = frame[[date_column, close_column]].copy()
    result.columns = ["date", "close"]
    result["date"] = pd.to_datetime(result["date"]).dt.tz_localize(None).dt.normalize()
    result["close"] = pd.to_numeric(result["close"], errors="coerce")
    return result.dropna().drop_duplicates("date").sort_values("date")


def _read_cache(path: Path) -> pd.DataFrame:
    data = pd.read_csv(path)
    data["date"] = pd.to_datetime(data["date"])
    return data.sort_values("date")


def _download_yfinance(
    name: str,
    symbol: str,
    start_date: str,
    end_date: str | None,
    cache_dir: Path,
) -> pd.DataFrame:
    cache_path = cache_dir / f"{name}.csv"
    try:
        import yfinance as yf

        end = pd.Timestamp(end_date or pd.Timestamp.today().normalize()) + timedelta(days=1)
        raw = yf.download(
            symbol,
            start=start_date,
            end=end.strftime("%Y-%m-%d"),
            auto_adjust=False,
            progress=False,
            threads=False,
        )
        data = _normalize_download(raw)
        if data.empty:
            raise ValueError("빈 데이터")
        data.to_csv(cache_path, index=False)
        return data
    except Exception:
        if cache_path.exists():
            return _read_cache(cache_path)
        raise


def _download_fdr(
    name: str,
    symbol: str,
    start_date: str,
    end_date: str | None,
    cache_dir: Path,
) -> pd.DataFrame:
    cache_path = cache_dir / f"{name}.csv"
    try:
        import FinanceDataReader as fdr

        raw = fdr.DataReader(symbol, start_date, end_date)
        data = _normalize_download(raw)
        if data.empty:
            raise ValueError("빈 데이터")
        data.to_csv(cache_path, index=False)
        return data
    except Exception:
        if cache_path.exists():
            return _read_cache(cache_path)
        raise


def _series_features(data: pd.DataFrame, prefix: str) -> pd.DataFrame:
    frame = data.copy()
    close = frame["close"].astype(float)
    return pd.DataFrame(
        {
            "date": frame["date"],
            f"{prefix}_source_date": frame["date"],
            f"{prefix}_level": close,
            f"{prefix}_return_1d": close.pct_change(),
            f"{prefix}_return_5d": close.pct_change(5),
            f"{prefix}_volatility_20d": close.pct_change().rolling(20).std()
            * (252**0.5),
        }
    )


def _asof_join(
    calendar: pd.DataFrame,
    feature_data: pd.DataFrame,
    allow_exact_matches: bool,
) -> pd.DataFrame:
    return pd.merge_asof(
        calendar.sort_values("date"),
        feature_data.sort_values("date"),
        on="date",
        direction="backward",
        allow_exact_matches=allow_exact_matches,
    )


def load_external_features(
    korean_dates: pd.DatetimeIndex,
    start_date: str,
    end_date: str | None,
    cache_dir: Path,
    quality: DataQualityLog,
) -> pd.DataFrame:
    cache_dir.mkdir(parents=True, exist_ok=True)
    calendar = pd.DataFrame({"date": pd.DatetimeIndex(korean_dates).sort_values()})
    combined = calendar.copy()

    for name, symbol in EXTERNAL_SYMBOLS.items():
        try:
            data = _download_yfinance(
                name,
                symbol,
                start_date,
                end_date,
                cache_dir,
            )
            quality.success(f"external:{name}", data)
            features = _series_features(data, f"external_{name}")
            aligned = _asof_join(
                calendar,
                features,
                allow_exact_matches=False,
            )
            combined = combined.merge(aligned, on="date", how="left")
        except Exception as error:
            quality.failure(f"external:{name}", error)

    for name, symbol in MARKET_SYMBOLS.items():
        try:
            data = _download_fdr(
                name,
                symbol,
                start_date,
                end_date,
                cache_dir,
            )
            quality.success(f"market:{name}", data)
            features = _series_features(data, f"market_{name}")
            aligned = _asof_join(
                calendar,
                features,
                allow_exact_matches=True,
            )
            combined = combined.merge(aligned, on="date", how="left")
        except Exception as error:
            quality.failure(f"market:{name}", error)

    night_path = cache_dir / "kospi200_night_futures.csv"
    if night_path.exists():
        try:
            night = _normalize_download(pd.read_csv(night_path))
            quality.success("external:kospi200_night_futures", night)
            features = _series_features(night, "external_kospi200_night")
            combined = combined.merge(
                _asof_join(
                    calendar,
                    features,
                    allow_exact_matches=True,
                ),
                on="date",
                how="left",
            )
        except Exception as error:
            quality.failure("external:kospi200_night_futures", error)
    else:
        quality.skipped(
            "external:kospi200_night_futures",
            "선택적 CSV가 없어 제외했습니다.",
        )
    return combined
