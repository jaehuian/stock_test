"""Build symbol-to-sector mapping for Korean stocks."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from time import sleep
from urllib.parse import parse_qs, urlparse

import pandas as pd
import requests
from bs4 import BeautifulSoup

from stock_strategy_research.data import load_universe, normalize_symbol


NAVER_UPJONG_URL = "https://finance.naver.com/sise/sise_group.naver?type=upjong"
NAVER_INTEGRATION_URL = "https://m.stock.naver.com/api/stock/{symbol}/integration"
DEFAULT_HEADERS = {"User-Agent": "Mozilla/5.0"}


@dataclass(frozen=True)
class SectorMapResult:
    sector_map: pd.DataFrame
    failed_symbols: pd.DataFrame
    industry_catalog: pd.DataFrame


def _get_text(response: requests.Response) -> str:
    response.encoding = response.apparent_encoding or "utf-8"
    return response.text


def fetch_naver_industry_catalog(session: requests.Session | None = None) -> pd.DataFrame:
    client = session or requests.Session()
    response = client.get(NAVER_UPJONG_URL, headers=DEFAULT_HEADERS, timeout=20)
    response.raise_for_status()
    soup = BeautifulSoup(_get_text(response), "html.parser")
    rows = []
    for anchor in soup.select("table.type_1 a"):
        href = anchor.get("href", "")
        if "no=" not in href:
            continue
        query = parse_qs(urlparse(href).query)
        industry_code = query.get("no", [""])[0]
        if not industry_code:
            continue
        rows.append({"industry_code": industry_code, "sector": anchor.get_text(strip=True)})
    catalog = pd.DataFrame(rows).drop_duplicates("industry_code")
    if catalog.empty:
        raise ValueError("네이버 업종 목록을 가져오지 못했습니다.")
    return catalog.sort_values("industry_code").reset_index(drop=True)


def fetch_symbol_industry_code(symbol: str, session: requests.Session | None = None) -> str | None:
    client = session or requests.Session()
    response = client.get(
        NAVER_INTEGRATION_URL.format(symbol=normalize_symbol(symbol)),
        headers=DEFAULT_HEADERS,
        timeout=20,
    )
    if response.status_code != 200:
        return None
    payload = response.json()
    industry_code = payload.get("industryCode")
    if industry_code is None:
        return None
    return str(industry_code).strip()


def load_symbols(
    universe_path: Path | None = None,
    data_dir: Path | None = None,
) -> list[str]:
    if universe_path is not None and universe_path.exists():
        universe = load_universe(universe_path)
        if universe is not None and not universe.empty:
            return universe["symbol"].map(normalize_symbol).tolist()
    if data_dir is not None and data_dir.exists():
        return sorted(normalize_symbol(path.stem) for path in data_dir.glob("*.csv"))
    raise FileNotFoundError("유니버스 CSV 또는 stock_data 폴더가 필요합니다.")


def build_sector_map(
    symbols: list[str],
    sleep_seconds: float = 0.2,
    session: requests.Session | None = None,
) -> SectorMapResult:
    client = session or requests.Session()
    catalog = fetch_naver_industry_catalog(client)
    catalog_lookup = dict(zip(catalog["industry_code"], catalog["sector"], strict=False))

    rows = []
    failed = []
    for index, symbol in enumerate(symbols, start=1):
        normalized = normalize_symbol(symbol)
        try:
            industry_code = fetch_symbol_industry_code(normalized, client)
            sector = catalog_lookup.get(industry_code, "UNKNOWN") if industry_code else "UNKNOWN"
            rows.append(
                {
                    "symbol": normalized,
                    "sector": sector,
                    "industry_code": industry_code or "",
                    "source": "naver",
                }
            )
            if industry_code is None:
                failed.append({"symbol": normalized, "reason": "industry_code_missing"})
        except Exception as exc:
            rows.append({"symbol": normalized, "sector": "UNKNOWN", "industry_code": "", "source": "naver"})
            failed.append({"symbol": normalized, "reason": str(exc)})
        if sleep_seconds > 0 and index < len(symbols):
            sleep(sleep_seconds)

    sector_map = pd.DataFrame(rows).drop_duplicates("symbol").sort_values("symbol").reset_index(drop=True)
    failed_symbols = pd.DataFrame(failed).drop_duplicates("symbol") if failed else pd.DataFrame(columns=["symbol", "reason"])
    return SectorMapResult(sector_map=sector_map, failed_symbols=failed_symbols, industry_catalog=catalog)


def save_sector_map(result: SectorMapResult, output_path: Path) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    result.sector_map[["symbol", "sector"]].to_csv(output_path, index=False, encoding="utf-8-sig")
    result.sector_map.to_csv(output_path.with_name(f"{output_path.stem}_detail.csv"), index=False, encoding="utf-8-sig")
    result.industry_catalog.to_csv(output_path.with_name("industry_catalog.csv"), index=False, encoding="utf-8-sig")
    if not result.failed_symbols.empty:
        result.failed_symbols.to_csv(output_path.with_name("sector_map_failed.csv"), index=False, encoding="utf-8-sig")
    return output_path
