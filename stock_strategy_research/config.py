"""Stock strategy comparison default settings."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class StockResearchConfig:
    start_date: str = "2019-01-01"
    end_date: str | None = None
    initial_balance: float = 10_000_000.0
    max_positions: int = 5
    top_rank_count: int = 20
    min_score: float = 60.0
    min_avg_trading_value: float = 5_000_000_000.0
    rebalance_weekday: int = 4  # Friday
    rebalance_interval_days: int = 7
    rebalance_mode: str = "weekly"
    rebalance_execution: str = "close"
    fee_rate: float = 0.00015
    transaction_tax_rate: float = 0.0
    slippage_rate: float = 0.001
    stop_loss: float = 0.08
    trailing_stop: float = 0.10
    atr_period: int = 14
    atr_breakout_k: float = 1.0
    atr_score_column: str = "stock_ema200_atr_breakout_score"
    atr_stop_multiplier: float = 2.0
    pivot_length: int = 5
    selection_mode: str = "strategy_default"
    market_filter_enabled: bool = True
    market_filter_mode: str = "current"
    data_dir: Path = Path("stock_data")
    results_dir: Path = Path("stock_results")


STRATEGY_NAMES = (
    "stock_ema200_atr_breakout",
    "inflection_turning_point",
    "hybrid_inflection_atr",
)

FINAL_STRATEGY_NAME = "kospi200_tv10b_ema200_bbw5"
PHASE2_BEST_STRATEGY_NAME = "kospi200_tv10b_ema200_bbw5_phase2"
FINAL_STRATEGY_ENGINE = "hybrid_inflection_atr"
DEFAULT_UNIVERSE_PATH = Path("hybrid_universe_results/universes/kospi200_tv_10b.csv")
DEFAULT_FINAL_RESULTS_DIR = Path("final_strategy_results")
DEFAULT_PHASE2_RESULTS_DIR = Path("phase2_best_results")


def final_strategy_config(results_dir: Path = DEFAULT_FINAL_RESULTS_DIR) -> StockResearchConfig:
    """README7.md 최종 전략 KOSPI200_TV_10B_EMA200_BBW5 기본 설정."""
    return StockResearchConfig(
        max_positions=5,
        top_rank_count=10,
        min_score=70.0,
        min_avg_trading_value=10_000_000_000.0,
        rebalance_mode="monthly",
        rebalance_interval_days=28,
        stop_loss=0.05,
        trailing_stop=0.05,
        market_filter_enabled=True,
        market_filter_mode="ema200_bb_0.05",
        results_dir=results_dir,
    )


def phase2_best_config(results_dir: Path = DEFAULT_PHASE2_RESULTS_DIR) -> StockResearchConfig:
    """Phase2 검증 최고 성과(ema200_bb_0.05) 재현 설정."""
    return StockResearchConfig(
        max_positions=5,
        top_rank_count=20,
        min_score=60.0,
        min_avg_trading_value=10_000_000_000.0,
        rebalance_mode="weekly",
        rebalance_interval_days=7,
        stop_loss=0.08,
        trailing_stop=0.10,
        market_filter_enabled=True,
        market_filter_mode="ema200_bb_0.05",
        results_dir=results_dir,
    )


def phase2_best_realistic_cost_config(results_dir: Path = DEFAULT_PHASE2_RESULTS_DIR) -> StockResearchConfig:
    """Phase2 최고 설정에 한국투자증권 국내주식 실전 비용을 반영."""
    return StockResearchConfig(
        max_positions=5,
        top_rank_count=20,
        min_score=60.0,
        min_avg_trading_value=10_000_000_000.0,
        rebalance_mode="weekly",
        rebalance_interval_days=7,
        fee_rate=0.000176923,
        transaction_tax_rate=0.002,
        slippage_rate=0.001,
        stop_loss=0.08,
        trailing_stop=0.10,
        market_filter_enabled=True,
        market_filter_mode="ema200_bb_0.05",
        results_dir=results_dir,
    )

