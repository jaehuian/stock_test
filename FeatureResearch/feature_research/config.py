"""README8 FeatureResearch 공통 설정."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


PROJECT_DIR = Path(__file__).resolve().parents[1]
REPOSITORY_DIR = PROJECT_DIR.parent
DEFAULT_DATA_DIR = REPOSITORY_DIR / "stock_data"
DEFAULT_UNIVERSE = (
    REPOSITORY_DIR
    / "hybrid_universe_results"
    / "universes"
    / "kospi200_tv_10b.csv"
)
DEFAULT_PRECOMPUTED = (
    REPOSITORY_DIR
    / "hybrid_universe_results"
    / "cases"
    / "KOSPI200_TV_10B"
)
DEFAULT_SECTOR_MAP = REPOSITORY_DIR / "sector_map.csv"
DEFAULT_CACHE_DIR = PROJECT_DIR / "data" / "external"
DEFAULT_RESULTS_DIR = PROJECT_DIR / "results"


EXTERNAL_SYMBOLS = {
    "sp500": "^GSPC",
    "nasdaq": "^IXIC",
    "russell2000": "^RUT",
    "sox": "^SOX",
    "vix": "^VIX",
    "usdkrw": "KRW=X",
    "dxy": "DX-Y.NYB",
    "us10y": "^TNX",
    "wti": "CL=F",
    "gold": "GC=F",
}

MARKET_SYMBOLS = {
    "kospi": "KS11",
    "kosdaq": "KQ11",
}


@dataclass(frozen=True)
class FeatureResearchConfig:
    start_date: str = "2019-01-01"
    end_date: str | None = None
    min_cross_section: int = 20
    min_feature_observations: int = 1_000
    mutual_information_sample: int = 100_000
    random_seed: int = 42

    ic_threshold: float = 0.02
    sign_stability_threshold: float = 0.60
    hit_improvement_threshold: float = 0.02
    correlation_threshold: float = 0.80
    quantiles: int = 10
    top_fraction: float = 0.20

    walk_forward_min_years: int = 2
    max_positions: int = 5
    top_rank_count: int = 20
    min_avg_trading_value: float = 10_000_000_000.0
    rebalance_weekday: int = 4
    rebalance_interval_days: int = 7
    stop_loss: float = 0.08
    trailing_stop: float = 0.10
    market_filter_mode: str = "ema200_bb_0.05"

    initial_balance: float = 10_000_000.0
    fee_rate: float = 0.000176923
    transaction_tax_rate: float = 0.002
    slippage_rate: float = 0.001
    target_cagr: float = 0.15
    target_max_drawdown: float = 0.25
    target_sharpe: float = 1.0

    data_dir: Path = DEFAULT_DATA_DIR
    universe_path: Path = DEFAULT_UNIVERSE
    precomputed_dir: Path = DEFAULT_PRECOMPUTED
    sector_map_path: Path = DEFAULT_SECTOR_MAP
    external_cache_dir: Path = DEFAULT_CACHE_DIR
    results_dir: Path = DEFAULT_RESULTS_DIR
