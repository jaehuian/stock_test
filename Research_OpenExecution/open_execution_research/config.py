"""다음 거래일 시가 체결 전용 연구 설정."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


PROJECT_DIR = Path(__file__).resolve().parents[1]
REPOSITORY_DIR = PROJECT_DIR.parent
DEFAULT_DATA_DIR = REPOSITORY_DIR / "stock_data"
DEFAULT_PRECOMPUTED_DIR = (
    REPOSITORY_DIR / "hybrid_universe_results" / "cases" / "KOSPI200_TV_10B"
)
DEFAULT_RESULTS_DIR = PROJECT_DIR / "results"


@dataclass(frozen=True)
class ResearchSettings:
    start_date: str = "2019-01-01"
    end_date: str | None = None
    initial_balance: float = 10_000_000.0
    max_positions: int = 5
    top_rank_count: int = 20
    min_score: float = 60.0
    min_avg_trading_value: float = 10_000_000_000.0
    stop_loss: float = 0.08
    trailing_stop: float = 0.10
    fee_rate: float = 0.000176923
    transaction_tax_rate: float = 0.002
    slippage_rate: float = 0.001
    market_filter_mode: str = "ema200_bb_0.05"
    rebalance_interval_days: int = 7
    rebalance_weekday: int = 4
    gap_event_threshold: float = 0.01
    target_cagr: float = 0.15
    target_max_drawdown: float = 0.25
    target_sharpe: float = 1.0


@dataclass(frozen=True)
class ResearchCase:
    name: str
    description: str
    selection_mode: str
    entry_signal_column: str | None = None


def research_cases() -> tuple[ResearchCase, ...]:
    """단일 조건만 비교해 과도한 조합 최적화를 피한다."""
    return (
        ResearchCase(
            "baseline_hybrid_atr_entry",
            "기존 Hybrid: Inflection 60 + ATR Entry",
            "hybrid",
            "stock_ema200_atr_breakout_score",
        ),
        ResearchCase(
            "pure_inflection",
            "Inflection 60 이상 Top20→Top5",
            "pure_inflection",
        ),
        ResearchCase(
            "inflection_plus_atr_score",
            "Inflection 60 통과 후 Inflection + ATR Score",
            "inflection_plus_atr",
        ),
        ResearchCase(
            "previous_high_breakout",
            "종가가 전일 고가를 돌파",
            "hybrid",
            "entry_previous_high_breakout",
        ),
        ResearchCase(
            "ema20_above",
            "종가가 EMA20 위에서 유지",
            "hybrid",
            "entry_ema20_above",
        ),
        ResearchCase(
            "ema20_slope_positive",
            "EMA20 5일 기울기가 양수",
            "hybrid",
            "entry_ema20_slope_positive",
        ),
        ResearchCase(
            "bb_width_maintained",
            "종목 BB Width가 전일 이상으로 유지",
            "hybrid",
            "entry_bb_width_maintained",
        ),
        ResearchCase(
            "price_velocity_positive",
            "5일 Price Velocity가 양수",
            "hybrid",
            "entry_price_velocity_positive",
        ),
        ResearchCase(
            "price_acceleration_positive",
            "Price Acceleration이 양수",
            "hybrid",
            "entry_price_acceleration_positive",
        ),
    )
