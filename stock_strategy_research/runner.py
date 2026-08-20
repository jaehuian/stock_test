"""Run stock strategy comparisons and save CSV reports."""

from __future__ import annotations

from pathlib import Path
import warnings

import pandas as pd

from stock_strategy_research.backtester import build_daily_ranking, build_market_filter, prepare_stock_frames, run_portfolio_backtest
from stock_strategy_research.config import STRATEGY_NAMES, StockResearchConfig
from stock_strategy_research.data import load_stock_data
from stock_strategy_research.metrics import calculate_summary, calculate_yearly_summary, rank_summary


def concat_non_empty(frames: list[pd.DataFrame]) -> pd.DataFrame:
    non_empty = [frame for frame in frames if not frame.empty]
    if not non_empty:
        return pd.DataFrame()
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", category=FutureWarning, message=".*DataFrame concatenation.*")
        return pd.concat(non_empty, ignore_index=True)


def run_stock_strategy_comparison(
    config: StockResearchConfig,
    universe_path: Path | None = None,
    strategy_names: tuple[str, ...] = STRATEGY_NAMES,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    stocks = load_stock_data(config.data_dir, universe_path)
    frames = prepare_stock_frames(stocks, config)
    if not frames:
        raise ValueError("설정한 기간 안에 백테스트 가능한 주식 데이터가 없습니다.")

    daily_ranking = build_daily_ranking(frames)
    market_filter = build_market_filter(frames)
    summaries = []
    yearly_summaries = []
    equity_curves = []
    trades = []
    holdings = []
    rebalances = []

    for strategy_name in strategy_names:
        equity_curve, trade_log, holding_log, rebalance_log = run_portfolio_backtest(
            frames=frames,
            daily_ranking=daily_ranking,
            strategy_name=strategy_name,
            config=config,
            market_filter=market_filter,
        )
        summaries.append(calculate_summary(strategy_name, equity_curve, trade_log, config.initial_balance))
        yearly_summaries.append(calculate_yearly_summary(strategy_name, equity_curve))
        equity_curves.append(equity_curve)
        trades.append(trade_log)
        holdings.append(holding_log)
        rebalances.append(rebalance_log)

    summary_df = rank_summary(pd.DataFrame(summaries))
    yearly_summary_df = concat_non_empty(yearly_summaries)
    equity_curve_df = concat_non_empty(equity_curves)
    trades_df = concat_non_empty(trades)
    holdings_df = concat_non_empty(holdings)
    rebalance_df = concat_non_empty(rebalances)

    save_results(
        config.results_dir,
        summary_df,
        yearly_summary_df,
        equity_curve_df,
        trades_df,
        holdings_df,
        rebalance_df,
        daily_ranking,
        market_filter,
    )
    return summary_df, yearly_summary_df, equity_curve_df, trades_df, holdings_df, rebalance_df


def save_results(
    results_dir: Path,
    summary: pd.DataFrame,
    yearly_summary: pd.DataFrame,
    equity_curve: pd.DataFrame,
    trades: pd.DataFrame,
    holdings: pd.DataFrame,
    rebalances: pd.DataFrame,
    daily_ranking: pd.DataFrame,
    market_filter: pd.DataFrame,
) -> None:
    results_dir.mkdir(parents=True, exist_ok=True)
    summary.to_csv(results_dir / "summary.csv", index=False)
    yearly_summary.to_csv(results_dir / "yearly_summary.csv", index=False)
    equity_curve.to_csv(results_dir / "equity_curve.csv", index=False)
    trades.to_csv(results_dir / "trades.csv", index=False)
    holdings.to_csv(results_dir / "holdings.csv", index=False)
    rebalances.to_csv(results_dir / "rebalances.csv", index=False)
    daily_ranking.to_csv(results_dir / "daily_ranking.csv", index=False)
    market_filter.to_csv(results_dir / "market_filter.csv", index=False)

