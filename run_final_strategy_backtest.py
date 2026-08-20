"""README7.md 최종 전략 KOSPI200_TV_10B_EMA200_BBW5 백테스트."""

from __future__ import annotations

import argparse
from dataclasses import replace
from pathlib import Path

import pandas as pd

from stock_strategy_research.backtester import (
    _add_market_volatility_columns,
    build_daily_ranking,
    build_market_filter,
    prepare_stock_frames,
    run_portfolio_backtest,
)
from stock_strategy_research.config import (
    DEFAULT_FINAL_RESULTS_DIR,
    DEFAULT_UNIVERSE_PATH,
    FINAL_STRATEGY_ENGINE,
    FINAL_STRATEGY_NAME,
    StockResearchConfig,
    final_strategy_config,
)
from stock_strategy_research.data import load_stock_data
from stock_strategy_research.metrics import calculate_summary, calculate_yearly_summary
from stock_strategy_research.runner import save_results


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="KOSPI200_TV_10B_EMA200_BBW5 최종 전략 백테스트")
    parser.add_argument("--data-dir", type=Path, default=Path("stock_data"))
    parser.add_argument("--universe", type=Path, default=DEFAULT_UNIVERSE_PATH)
    parser.add_argument("--start-date", default="2019-01-01")
    parser.add_argument("--end-date", default=None)
    parser.add_argument("--initial-balance", type=float, default=10_000_000.0)
    parser.add_argument("--results-dir", type=Path, default=DEFAULT_FINAL_RESULTS_DIR)
    parser.add_argument("--compare-ema200", action="store_true", help="EMA200 단독 필터와 비교")
    return parser.parse_args()


def rename_strategy(summary: pd.DataFrame, frames: list[pd.DataFrame]) -> None:
    for frame in [summary, *frames]:
        if not frame.empty and "strategy_name" in frame.columns:
            frame["strategy_name"] = FINAL_STRATEGY_NAME


def run_backtest(
    config: StockResearchConfig,
    universe_path: Path,
    label: str,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    stocks = load_stock_data(config.data_dir, universe_path)
    frames = prepare_stock_frames(stocks, config)
    if not frames:
        raise ValueError("백테스트 가능한 데이터가 없습니다.")

    daily_ranking = build_daily_ranking(frames)
    market_filter = _add_market_volatility_columns(build_market_filter(frames))
    equity_curve, trades, holdings, rebalances = run_portfolio_backtest(
        frames=frames,
        daily_ranking=daily_ranking,
        strategy_name=FINAL_STRATEGY_ENGINE,
        config=config,
        market_filter=market_filter,
    )

    summary = pd.DataFrame([calculate_summary(FINAL_STRATEGY_ENGINE, equity_curve, trades, config.initial_balance)])
    yearly_summary = calculate_yearly_summary(FINAL_STRATEGY_ENGINE, equity_curve)
    rename_strategy(summary, [yearly_summary, equity_curve, trades, holdings, rebalances])

    case_dir = config.results_dir / label
    save_results(
        case_dir,
        summary,
        yearly_summary,
        equity_curve,
        trades,
        holdings,
        rebalances,
        daily_ranking,
        market_filter,
    )
    return summary, yearly_summary, equity_curve, trades, holdings, rebalances, market_filter


def build_report(
    results_dir: Path,
    final_summary: pd.DataFrame,
    yearly_summary: pd.DataFrame,
    trades: pd.DataFrame,
    rebalances: pd.DataFrame,
    compare_summary: pd.DataFrame | None,
) -> None:
    row = final_summary.iloc[0]
    market_on_ratio = 0.0
    if not rebalances.empty:
        market_on_ratio = float(rebalances["market_filter_on"].mean())

    lines = [
        "# KOSPI200_TV_10B_EMA200_BBW5 Final Backtest",
        "",
        "## Strategy Rules",
        "",
        "- Universe: KOSPI200 + 20일 평균 거래대금 100억 이상",
        "- Market Filter: Market Proxy > EMA200",
        "- Sideways Filter: BB Width > 5%",
        "- Entry: 변곡점 점수 70점 이상, ATR 돌파 확인, 상위 10개 중 5종목",
        "- Rebalance: 월 1회",
        "- Stop Loss: -5%",
        "- Trailing Stop: -5%",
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
        f"- Market Filter ON Ratio: {market_on_ratio:.2%}",
        "",
        "## Yearly Returns",
        "",
    ]
    if not yearly_summary.empty:
        yearly = yearly_summary.copy()
        yearly["year_return"] = yearly["year_return"].map(lambda value: f"{value:.2%}")
        lines.append(yearly[["year", "year_return", "max_drawdown"]].to_csv(index=False))
    if compare_summary is not None and not compare_summary.empty:
        compare_row = compare_summary.iloc[0]
        lines.extend(
            [
                "",
                "## Comparison vs EMA200 Only",
                "",
                f"- Final CAGR: {row['cagr']:.2%} vs {compare_row['cagr']:.2%}",
                f"- Final MDD: {row['max_drawdown']:.2%} vs {compare_row['max_drawdown']:.2%}",
                f"- Final Sharpe: {row['sharpe']:.2f} vs {compare_row['sharpe']:.2f}",
            ]
        )
    if not trades.empty:
        exit_counts = trades["exit_reason"].value_counts().reset_index()
        exit_counts.columns = ["exit_reason", "count"]
        lines.extend(["", "## Exit Reasons", ""])
        lines.append(exit_counts.to_csv(index=False))
    (results_dir / "final_backtest_report.md").write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    args = parse_args()
    args.results_dir.mkdir(parents=True, exist_ok=True)
    config = replace(
        final_strategy_config(args.results_dir),
        start_date=args.start_date,
        end_date=args.end_date,
        initial_balance=args.initial_balance,
        data_dir=args.data_dir,
    )

    if not args.universe.exists():
        raise FileNotFoundError(f"유니버스 CSV가 없습니다: {args.universe}")

    print("최종 전략 백테스트 실행", flush=True)
    summary, yearly, equity, trades, holdings, rebalances, _ = run_backtest(config, args.universe, "final")

    compare_summary = None
    if args.compare_ema200:
        print("EMA200 단독 필터 비교 실행", flush=True)
        compare_config = replace(config, market_filter_mode="ema200", results_dir=args.results_dir)
        compare_summary, _, _, _, _, _, _ = run_backtest(compare_config, args.universe, "compare_ema200")
        pd.concat([summary, compare_summary], ignore_index=True).to_csv(args.results_dir / "comparison.csv", index=False)

    build_report(args.results_dir, summary, yearly, trades, rebalances, compare_summary)
    summary.to_csv(args.results_dir / "summary.csv", index=False)
    yearly.to_csv(args.results_dir / "yearly_summary.csv", index=False)

    print("최종 전략 백테스트 완료", flush=True)
    print(f"결과 폴더: {args.results_dir}", flush=True)
    display = summary[
        ["strategy_name", "cagr", "max_drawdown", "sharpe", "profit_factor", "win_rate", "trade_count", "final_equity"]
    ]
    print(display.to_string(index=False), flush=True)


if __name__ == "__main__":
    main()
