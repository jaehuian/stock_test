"""다음 거래일 시가 전용 연구 백테스트 실행."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pandas as pd

from open_execution_research.config import ResearchCase, ResearchSettings
from open_execution_research.dataset import prepare_case_ranking
from stock_strategy_research.backtester import run_portfolio_backtest
from stock_strategy_research.config import (
    FINAL_STRATEGY_ENGINE,
    StockResearchConfig,
    phase2_best_realistic_cost_config,
)
from stock_strategy_research.metrics import calculate_summary, calculate_yearly_summary


def build_case_config(
    settings: ResearchSettings,
    case: ResearchCase,
    results_dir: Path,
    execution: str = "next_open",
) -> StockResearchConfig:
    selection_modes = {
        "hybrid": "strategy_default",
        "pure_inflection": "pure_inflection",
        "inflection_plus_atr": "inflection_plus_atr",
    }
    if case.selection_mode not in selection_modes:
        raise ValueError(f"지원하지 않는 연구 선택 모드: {case.selection_mode}")

    atr_score_column = "stock_ema200_atr_breakout_score"
    if case.selection_mode == "hybrid" and case.entry_signal_column:
        atr_score_column = (
            "stock_ema200_atr_breakout_score"
            if case.entry_signal_column == "stock_ema200_atr_breakout_score"
            else "research_entry_score"
        )

    base = phase2_best_realistic_cost_config(results_dir)
    return replace(
        base,
        start_date=settings.start_date,
        end_date=settings.end_date,
        initial_balance=settings.initial_balance,
        max_positions=settings.max_positions,
        top_rank_count=settings.top_rank_count,
        min_score=settings.min_score,
        min_avg_trading_value=settings.min_avg_trading_value,
        stop_loss=settings.stop_loss,
        trailing_stop=settings.trailing_stop,
        fee_rate=settings.fee_rate,
        transaction_tax_rate=settings.transaction_tax_rate,
        slippage_rate=settings.slippage_rate,
        market_filter_mode=settings.market_filter_mode,
        rebalance_interval_days=settings.rebalance_interval_days,
        rebalance_weekday=settings.rebalance_weekday,
        rebalance_execution=execution,
        selection_mode=selection_modes[case.selection_mode],
        atr_score_column=atr_score_column,
        results_dir=results_dir,
    )


def run_research_case(
    case: ResearchCase,
    settings: ResearchSettings,
    frames: dict[str, pd.DataFrame],
    daily_ranking: pd.DataFrame,
    market_filter: pd.DataFrame,
    results_dir: Path,
    execution: str = "next_open",
) -> tuple[dict[str, object], pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    case_dir = results_dir / "cases" / case.name / execution
    case_dir.mkdir(parents=True, exist_ok=True)
    config = build_case_config(settings, case, case_dir, execution)
    ranking = prepare_case_ranking(daily_ranking, case.entry_signal_column)

    equity, trades, holdings, rebalances = run_portfolio_backtest(
        frames=frames,
        daily_ranking=ranking,
        strategy_name=FINAL_STRATEGY_ENGINE,
        config=config,
        market_filter=market_filter,
    )
    summary = calculate_summary(
        FINAL_STRATEGY_ENGINE,
        equity,
        trades,
        config.initial_balance,
    )
    summary.update(
        {
            "case": case.name,
            "description": case.description,
            "execution": execution,
            "selection_mode": case.selection_mode,
            "entry_signal_column": case.entry_signal_column or "",
            "avg_holding_days": float(trades["holding_days"].mean())
            if not trades.empty
            else 0.0,
        }
    )
    yearly = calculate_yearly_summary(FINAL_STRATEGY_ENGINE, equity)
    yearly.insert(0, "execution", execution)
    yearly.insert(0, "case", case.name)

    pd.DataFrame([summary]).to_csv(case_dir / "summary.csv", index=False)
    yearly.to_csv(case_dir / "yearly_summary.csv", index=False)
    equity.to_csv(case_dir / "equity_curve.csv", index=False)
    trades.to_csv(case_dir / "trades.csv", index=False)
    holdings.to_csv(case_dir / "holdings.csv", index=False)
    rebalances.to_csv(case_dir / "rebalances.csv", index=False)
    return summary, yearly, equity, trades, rebalances
