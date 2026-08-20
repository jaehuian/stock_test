"""Phase2 최고 전략의 종가 체결과 다음 거래일 시가 체결 비교."""

from __future__ import annotations

import argparse
from dataclasses import replace
from pathlib import Path

import pandas as pd

from run_kospi200_tv10b_ema_reliability import add_market_filter_inputs
from run_kospi200_tv10b_final_validation import load_precomputed_case
from stock_strategy_research.backtester import (
    _add_market_volatility_columns,
    run_portfolio_backtest,
)
from stock_strategy_research.config import (
    FINAL_STRATEGY_ENGINE,
    StockResearchConfig,
    phase2_best_realistic_cost_config,
)
from stock_strategy_research.data import load_price_csv
from stock_strategy_research.metrics import calculate_summary, calculate_yearly_summary


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Phase2 최고 전략 체결 시점 비교")
    parser.add_argument(
        "--precomputed-cases-dir",
        type=Path,
        default=Path("hybrid_universe_results/cases"),
    )
    parser.add_argument("--data-dir", type=Path, default=Path("stock_data"))
    parser.add_argument(
        "--results-dir",
        type=Path,
        default=Path("phase2_execution_comparison_results"),
    )
    return parser.parse_args()


def add_open_prices(
    frames: dict[str, pd.DataFrame],
    data_dir: Path,
) -> dict[str, pd.DataFrame]:
    enriched: dict[str, pd.DataFrame] = {}
    missing: list[str] = []
    for symbol, frame in frames.items():
        price_path = data_dir / f"{symbol}.csv"
        if not price_path.exists():
            missing.append(symbol)
            continue
        prices = load_price_csv(price_path, fallback_symbol=symbol).prices
        result = frame.copy()
        result["open"] = prices["open"].reindex(result.index)
        enriched[symbol] = result
    if missing:
        raise FileNotFoundError(f"시가 데이터가 없는 종목: {', '.join(missing)}")
    return enriched


def run_case(
    label: str,
    config: StockResearchConfig,
    frames: dict[str, pd.DataFrame],
    daily_ranking: pd.DataFrame,
    market_filter: pd.DataFrame,
    results_dir: Path,
) -> pd.DataFrame:
    equity, trades, holdings, rebalances = run_portfolio_backtest(
        frames=frames,
        daily_ranking=daily_ranking,
        strategy_name=FINAL_STRATEGY_ENGINE,
        config=config,
        market_filter=market_filter,
    )
    summary = pd.DataFrame(
        [calculate_summary(FINAL_STRATEGY_ENGINE, equity, trades, config.initial_balance)]
    )
    summary.insert(0, "execution_rule", label)

    case_dir = results_dir / label
    case_dir.mkdir(parents=True, exist_ok=True)
    summary.to_csv(case_dir / "summary.csv", index=False)
    calculate_yearly_summary(FINAL_STRATEGY_ENGINE, equity).to_csv(
        case_dir / "yearly_summary.csv",
        index=False,
    )
    equity.to_csv(case_dir / "equity_curve.csv", index=False)
    trades.to_csv(case_dir / "trades.csv", index=False)
    holdings.to_csv(case_dir / "holdings.csv", index=False)
    rebalances.to_csv(case_dir / "rebalances.csv", index=False)
    return summary


def main() -> None:
    args = parse_args()
    args.results_dir.mkdir(parents=True, exist_ok=True)

    case_dir = args.precomputed_cases_dir / "KOSPI200_TV_10B"
    frames, daily_ranking, market_filter = load_precomputed_case(case_dir)
    frames = add_open_prices(frames, args.data_dir)
    market_filter = add_market_filter_inputs(frames, market_filter)
    market_filter = _add_market_volatility_columns(market_filter)

    base_config = phase2_best_realistic_cost_config(args.results_dir)
    close_summary = run_case(
        "rebalance_close",
        replace(base_config, rebalance_execution="close"),
        frames,
        daily_ranking,
        market_filter,
        args.results_dir,
    )
    next_open_summary = run_case(
        "next_trading_day_open",
        replace(base_config, rebalance_execution="next_open"),
        frames,
        daily_ranking,
        market_filter,
        args.results_dir,
    )

    comparison = pd.concat([close_summary, next_open_summary], ignore_index=True)
    metrics = ["cagr", "max_drawdown", "sharpe", "profit_factor"]
    baseline = comparison.iloc[0]
    changed = comparison.iloc[1]
    delta = {"execution_rule": "delta_next_open_minus_close"}
    for metric in metrics:
        delta[metric] = float(changed[metric]) - float(baseline[metric])
    comparison = pd.concat([comparison, pd.DataFrame([delta])], ignore_index=True)
    comparison.to_csv(args.results_dir / "comparison.csv", index=False)

    print("Phase2 최고 전략 체결 규칙 비교")
    print(
        comparison[
            ["execution_rule", "cagr", "max_drawdown", "sharpe", "profit_factor"]
        ].to_string(index=False)
    )
    print(f"결과 폴더: {args.results_dir}")


if __name__ == "__main__":
    main()
