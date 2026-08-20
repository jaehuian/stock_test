"""Feature 순위 전략의 다음 거래일 시가 체결 백테스트."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pandas as pd

from feature_research.config import FeatureResearchConfig
from stock_strategy_research.backtester import run_portfolio_backtest
from stock_strategy_research.config import (
    FINAL_STRATEGY_ENGINE,
    phase2_best_realistic_cost_config,
)
from stock_strategy_research.metrics import calculate_summary, calculate_yearly_summary


def _slice_inputs(
    frames: dict[str, pd.DataFrame],
    daily_ranking: pd.DataFrame,
    market_filter: pd.DataFrame,
    start_date: pd.Timestamp,
) -> tuple[dict[str, pd.DataFrame], pd.DataFrame, pd.DataFrame]:
    sliced_frames = {
        symbol: frame[frame.index >= start_date].copy()
        for symbol, frame in frames.items()
    }
    sliced_frames = {
        symbol: frame for symbol, frame in sliced_frames.items() if not frame.empty
    }
    ranking = daily_ranking[daily_ranking["date"] >= start_date].copy()
    market = market_filter[market_filter["date"] >= start_date].copy()
    return sliced_frames, ranking, market


def _save_case(
    case_name: str,
    output_dir: Path,
    summary: dict[str, object],
    yearly: pd.DataFrame,
    equity: pd.DataFrame,
    trades: pd.DataFrame,
    holdings: pd.DataFrame,
    rebalances: pd.DataFrame,
) -> None:
    case_dir = output_dir / "cases" / case_name
    case_dir.mkdir(parents=True, exist_ok=True)
    pd.DataFrame([summary]).to_csv(case_dir / "summary.csv", index=False)
    yearly.to_csv(case_dir / "yearly_summary.csv", index=False)
    equity.to_csv(case_dir / "equity_curve.csv", index=False)
    trades.to_csv(case_dir / "trades.csv", index=False)
    holdings.to_csv(case_dir / "holdings.csv", index=False)
    rebalances.to_csv(case_dir / "rebalances.csv", index=False)


def run_feature_strategy(
    case_name: str,
    description: str,
    score_data: pd.DataFrame | None,
    frames: dict[str, pd.DataFrame],
    daily_ranking: pd.DataFrame,
    market_filter: pd.DataFrame,
    start_date: pd.Timestamp,
    config: FeatureResearchConfig,
    output_dir: Path,
    baseline_hybrid: bool = False,
    evaluation_scope: str = "out_of_sample",
) -> tuple[dict[str, object], pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    sliced_frames, ranking, market = _slice_inputs(
        frames,
        daily_ranking,
        market_filter,
        start_date,
    )
    if not baseline_hybrid:
        if score_data is None:
            raise ValueError("Feature 전략에는 score_data가 필요합니다.")
        scores = score_data[score_data["date"] >= start_date].copy()
        ranking = ranking.merge(
            scores[["date", "symbol", "feature_score", "feature_market_gate"]],
            on=["date", "symbol"],
            how="left",
        )
        ranking.loc[
            ~ranking["feature_market_gate"].fillna(False),
            "feature_score",
        ] = pd.NA
        ranking["inflection_turning_point_score"] = ranking["feature_score"]

    case_config = phase2_best_realistic_cost_config(output_dir)
    case_config = replace(
        case_config,
        start_date=str(start_date.date()),
        end_date=config.end_date,
        initial_balance=config.initial_balance,
        max_positions=config.max_positions,
        top_rank_count=config.top_rank_count,
        min_score=0.0 if not baseline_hybrid else 60.0,
        min_avg_trading_value=config.min_avg_trading_value,
        rebalance_weekday=config.rebalance_weekday,
        rebalance_interval_days=config.rebalance_interval_days,
        stop_loss=config.stop_loss,
        trailing_stop=config.trailing_stop,
        market_filter_mode=config.market_filter_mode,
        fee_rate=config.fee_rate,
        transaction_tax_rate=config.transaction_tax_rate,
        slippage_rate=config.slippage_rate,
        rebalance_execution="next_open",
        selection_mode="strategy_default" if baseline_hybrid else "pure_inflection",
    )

    equity, trades, holdings, rebalances = run_portfolio_backtest(
        frames=sliced_frames,
        daily_ranking=ranking,
        strategy_name=FINAL_STRATEGY_ENGINE,
        config=case_config,
        market_filter=market,
    )
    summary = calculate_summary(
        FINAL_STRATEGY_ENGINE,
        equity,
        trades,
        case_config.initial_balance,
    )
    summary.update(
        {
            "case": case_name,
            "description": description,
            "execution": "next_open",
            "evaluation_scope": evaluation_scope,
            "test_start_date": str(start_date.date()),
            "avg_holding_days": float(trades["holding_days"].mean())
            if not trades.empty
            else 0.0,
        }
    )
    yearly = calculate_yearly_summary(FINAL_STRATEGY_ENGINE, equity)
    yearly.insert(0, "case", case_name)
    _save_case(
        case_name,
        output_dir,
        summary,
        yearly,
        equity,
        trades,
        holdings,
        rebalances,
    )
    return summary, yearly, trades, rebalances
