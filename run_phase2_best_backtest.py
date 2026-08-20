"""Phase2 최고 설정(EMA200 + BB 5%, 60점, 주간) 재현 백테스트."""

from __future__ import annotations

import argparse
from dataclasses import replace
from pathlib import Path

import pandas as pd

from stock_strategy_research.backtester import (
    add_market_volatility_columns,
    run_portfolio_backtest,
)
from stock_strategy_research.config import (
    DEFAULT_PHASE2_RESULTS_DIR,
    FINAL_STRATEGY_ENGINE,
    PHASE2_BEST_STRATEGY_NAME,
    StockResearchConfig,
    phase2_best_config,
    phase2_best_realistic_cost_config,
)
from stock_strategy_research.metrics import calculate_summary, calculate_yearly_summary
from stock_strategy_research.precomputed import (
    add_market_filter_inputs,
    load_precomputed_case,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Phase2 최고 설정 재현 백테스트")
    parser.add_argument(
        "--precomputed-cases-dir",
        type=Path,
        default=Path("hybrid_universe_results/cases"),
        help="Phase2와 동일한 precomputed daily_ranking 폴더",
    )
    parser.add_argument("--start-date", default="2019-01-01")
    parser.add_argument("--end-date", default=None)
    parser.add_argument("--initial-balance", type=float, default=10_000_000.0)
    parser.add_argument("--results-dir", type=Path, default=DEFAULT_PHASE2_RESULTS_DIR)
    parser.add_argument(
        "--realistic-costs",
        action="store_true",
        help="한국투자증권 수수료/거래세/슬리피지 반영",
    )
    return parser.parse_args()


def enrich_market_filter(
    frames: dict[str, pd.DataFrame],
    market_filter: pd.DataFrame,
) -> pd.DataFrame:
    market = add_market_filter_inputs(frames, market_filter)
    return add_market_volatility_columns(market)


def build_report(
    results_dir: Path,
    summary: pd.DataFrame,
    yearly_summary: pd.DataFrame,
    config: StockResearchConfig,
) -> None:
    row = summary.iloc[0]
    lines = [
        "# Phase2 Best Settings Reproduction",
        "",
        "## Settings",
        "",
        "- Market Filter: KOSPI200 Market Proxy > EMA200",
        "- Sideways Filter: BB Width > 5%",
        "- min_score: 60",
        "- Candidates: top 20",
        "- Positions: 5",
        "- Rebalance: weekly (Friday, 7-day interval)",
        "- Stop Loss: -8%",
        "- Trailing Stop: -10%",
        f"- Buy Cost: {(config.fee_rate + config.slippage_rate):.6%}",
        f"- Sell Cost: {(config.fee_rate + config.slippage_rate + config.transaction_tax_rate):.6%}",
        f"- Fee: {config.fee_rate:.6%}",
        f"- Transaction Tax: {config.transaction_tax_rate:.6%}",
        f"- Slippage: {config.slippage_rate:.6%}",
        "- Universe: KOSPI200_TV_10B",
        "- Backtest: 2019-01-01 ~ latest",
        "",
        "## Performance",
        "",
        f"- CAGR: {row['cagr']:.2%}",
        f"- MDD: {row['max_drawdown']:.2%}",
        f"- Sharpe: {row['sharpe']:.2f}",
        f"- Profit Factor: {row['profit_factor']:.2f}",
        f"- Win Rate: {row['win_rate']:.2%}",
        f"- Trades: {int(row['trade_count'])}",
        f"- Final Equity: {row['final_equity']:,.0f}",
        "",
        "## Yearly Returns",
        "",
    ]
    if not yearly_summary.empty:
        yearly = yearly_summary.copy()
        yearly["year_return"] = yearly["year_return"].map(lambda value: f"{value:.2%}")
        lines.append(
            yearly[["year", "year_return", "max_drawdown"]].to_csv(index=False)
        )
    (results_dir / "phase2_best_report.md").write_text(
        "\n".join(lines),
        encoding="utf-8",
    )


def main() -> None:
    args = parse_args()
    args.results_dir.mkdir(parents=True, exist_ok=True)

    case_dir = args.precomputed_cases_dir / "KOSPI200_TV_10B"
    frames, daily_ranking, market_filter = load_precomputed_case(case_dir)
    market_filter = enrich_market_filter(frames, market_filter)

    config_factory = (
        phase2_best_realistic_cost_config
        if args.realistic_costs
        else phase2_best_config
    )
    config = replace(
        config_factory(args.results_dir),
        start_date=args.start_date,
        end_date=args.end_date,
        initial_balance=args.initial_balance,
    )

    print("Phase2 최고 설정 백테스트 실행", flush=True)
    equity, trades, holdings, rebalances = run_portfolio_backtest(
        frames=frames,
        daily_ranking=daily_ranking,
        strategy_name=FINAL_STRATEGY_ENGINE,
        config=config,
        market_filter=market_filter,
    )
    summary = pd.DataFrame(
        [
            calculate_summary(
                FINAL_STRATEGY_ENGINE,
                equity,
                trades,
                config.initial_balance,
            )
        ]
    )
    yearly_summary = calculate_yearly_summary(FINAL_STRATEGY_ENGINE, equity)
    summary["strategy_name"] = PHASE2_BEST_STRATEGY_NAME
    summary.to_csv(args.results_dir / "summary.csv", index=False)
    yearly_summary.to_csv(args.results_dir / "yearly_summary.csv", index=False)
    equity.to_csv(args.results_dir / "equity_curve.csv", index=False)
    trades.to_csv(args.results_dir / "trades.csv", index=False)
    holdings.to_csv(args.results_dir / "holdings.csv", index=False)
    rebalances.to_csv(args.results_dir / "rebalances.csv", index=False)
    build_report(args.results_dir, summary, yearly_summary, config)

    row = summary.iloc[0]
    print("Phase2 최고 설정 백테스트 완료", flush=True)
    print(f"결과 폴더: {args.results_dir}", flush=True)
    print(
        summary[
            [
                "strategy_name",
                "cagr",
                "max_drawdown",
                "sharpe",
                "profit_factor",
                "win_rate",
                "trade_count",
                "final_equity",
            ]
        ].to_string(index=False),
        flush=True,
    )
    print(
        f"재현 결과: CAGR {row['cagr']:.2%}, MDD {row['max_drawdown']:.2%}, "
        f"Sharpe {row['sharpe']:.2f}, Trades {int(row['trade_count'])}",
        flush=True,
    )


if __name__ == "__main__":
    main()
