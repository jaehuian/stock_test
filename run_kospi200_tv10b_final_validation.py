"""README4.md 기준 KOSPI200_TV_10B 최종 검증."""

from __future__ import annotations

import argparse
from dataclasses import replace
from pathlib import Path

import pandas as pd

from stock_strategy_research.backtester import run_portfolio_backtest
from stock_strategy_research.config import StockResearchConfig
from stock_strategy_research.metrics import calculate_summary, calculate_yearly_summary


STRATEGY_NAME = "hybrid_inflection_atr"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="KOSPI200_TV_10B 최종 검증")
    parser.add_argument("--data-dir", type=Path, default=Path("stock_data"), help="종목별 OHLCV CSV 폴더")
    parser.add_argument(
        "--universe",
        type=Path,
        default=Path("hybrid_universe_results/universes/kospi200_tv_10b.csv"),
        help="KOSPI200_TV_10B 유니버스 CSV",
    )
    parser.add_argument(
        "--precomputed-cases-dir",
        type=Path,
        default=Path("hybrid_universe_results/cases"),
        help="기존 유니버스 백테스트 케이스 결과 폴더",
    )
    parser.add_argument("--start-date", default="2019-01-01", help="백테스트 시작일")
    parser.add_argument("--end-date", default=None, help="백테스트 종료일")
    parser.add_argument("--initial-balance", type=float, default=10_000_000.0, help="초기 자본")
    parser.add_argument("--results-dir", type=Path, default=Path("kospi200_tv10b_validation"), help="결과 저장 폴더")
    return parser.parse_args()


def load_precomputed_case(case_dir: Path) -> tuple[dict[str, pd.DataFrame], pd.DataFrame, pd.DataFrame]:
    if not case_dir.exists():
        raise FileNotFoundError(f"기존 케이스 결과 폴더가 없습니다: {case_dir}")
    daily_ranking = pd.read_csv(case_dir / "daily_ranking.csv", dtype={"symbol": str}, parse_dates=["date"])
    market_filter = pd.read_csv(case_dir / "market_filter.csv", parse_dates=["date"])
    daily_ranking["symbol"] = daily_ranking["symbol"].str.zfill(6)
    frames = {}
    for symbol, symbol_frame in daily_ranking.groupby("symbol", sort=False):
        frame = symbol_frame.sort_values("date").set_index("date")
        frames[symbol] = frame[["close", "name"]].copy()
    return frames, daily_ranking, market_filter


def base_config(args: argparse.Namespace) -> StockResearchConfig:
    return StockResearchConfig(
        start_date=args.start_date,
        end_date=args.end_date,
        initial_balance=args.initial_balance,
        data_dir=args.data_dir,
        results_dir=args.results_dir,
        max_positions=5,
        top_rank_count=20,
        min_score=60.0,
        min_avg_trading_value=10_000_000_000.0,
        stop_loss=0.08,
        trailing_stop=0.10,
        market_filter_enabled=True,
        market_filter_mode="current",
        rebalance_interval_days=7,
    )


def run_case(
    phase: str,
    case_name: str,
    config: StockResearchConfig,
    frames: dict[str, pd.DataFrame],
    daily_ranking: pd.DataFrame,
    market_filter: pd.DataFrame,
    results_dir: Path,
    parameter: float | int | str,
) -> dict[str, object]:
    case_dir = results_dir / "cases" / phase / case_name
    case_config = replace(config, results_dir=case_dir)
    equity_curve, trades, holdings, rebalances = run_portfolio_backtest(
        frames=frames,
        daily_ranking=daily_ranking,
        strategy_name=STRATEGY_NAME,
        config=case_config,
        market_filter=market_filter,
    )
    summary = pd.DataFrame([calculate_summary(STRATEGY_NAME, equity_curve, trades, case_config.initial_balance)])
    yearly_summary = calculate_yearly_summary(STRATEGY_NAME, equity_curve)
    case_dir.mkdir(parents=True, exist_ok=True)
    summary.to_csv(case_dir / "summary.csv", index=False)
    yearly_summary.to_csv(case_dir / "yearly_summary.csv", index=False)
    equity_curve.to_csv(case_dir / "equity_curve.csv", index=False)
    trades.to_csv(case_dir / "trades.csv", index=False)
    holdings.to_csv(case_dir / "holdings.csv", index=False)
    rebalances.to_csv(case_dir / "rebalances.csv", index=False)
    if summary.empty:
        raise ValueError(f"결과가 없습니다: {phase}/{case_name}")
    row = summary.iloc[0].to_dict()
    return {
        "phase": phase,
        "case": case_name,
        "parameter": parameter,
        "cagr": row.get("cagr", 0.0),
        "max_drawdown": row.get("max_drawdown", 0.0),
        "sharpe": row.get("sharpe", 0.0),
        "profit_factor": row.get("profit_factor", 0.0),
        "win_rate": row.get("win_rate", 0.0),
        "trade_count": row.get("trade_count", 0),
        "final_equity": row.get("final_equity", config.initial_balance),
        "avg_positions": holdings["holding_count"].mean() if not holdings.empty else 0.0,
        "avg_holding_days": trades["holding_days"].mean() if not trades.empty else 0.0,
        "passes_live_candidate": bool(
            row.get("cagr", 0.0) >= 0.15
            and row.get("max_drawdown", 1.0) <= 0.25
            and row.get("sharpe", 0.0) >= 1.0
        ),
    }


def period_case(
    phase: str,
    case_name: str,
    config: StockResearchConfig,
    base_frames: dict[str, pd.DataFrame],
    base_daily_ranking: pd.DataFrame,
    base_market_filter: pd.DataFrame,
    results_dir: Path,
    start_date: str,
    end_date: str | None,
) -> dict[str, object]:
    case_config = replace(config, start_date=start_date, end_date=end_date)
    start = pd.to_datetime(start_date)
    end = pd.to_datetime(end_date) if end_date else None
    frames = {}
    for symbol, frame in base_frames.items():
        sliced = frame[frame.index >= start]
        if end is not None:
            sliced = sliced[sliced.index <= end]
        if not sliced.empty:
            frames[symbol] = sliced
    daily_ranking = base_daily_ranking[base_daily_ranking["date"] >= start].copy()
    market_filter = base_market_filter[base_market_filter["date"] >= start].copy()
    if end is not None:
        daily_ranking = daily_ranking[daily_ranking["date"] <= end]
        market_filter = market_filter[market_filter["date"] <= end]
    return run_case(
        phase,
        case_name,
        case_config,
        frames,
        daily_ranking,
        market_filter,
        results_dir,
        f"{start_date}~{end_date or 'latest'}",
    )


def build_experiments(config: StockResearchConfig) -> list[tuple[str, str, StockResearchConfig, float | int | str]]:
    experiments: list[tuple[str, str, StockResearchConfig, float | int | str]] = []

    for value in [5_000_000_000, 10_000_000_000, 20_000_000_000, 30_000_000_000, 50_000_000_000, 100_000_000_000]:
        experiments.append(("phase1_trading_value", f"tv_{int(value / 100_000_000)}eok", replace(config, min_avg_trading_value=value), value))

    for value in [50, 55, 60, 65, 70, 75, 80]:
        experiments.append(("phase2_min_score", f"score_{value}", replace(config, min_score=float(value)), value))

    for value in [3, 5, 7, 10, 15]:
        experiments.append(("phase3_holdings", f"holdings_{value}", replace(config, max_positions=value), value))

    for label, days in [("weekly", 7), ("biweekly", 14), ("three_weeks", 21), ("monthly", 28)]:
        experiments.append(("phase4_rebalance", label, replace(config, rebalance_interval_days=days), days))

    for value in [0.05, 0.08, 0.10, 0.12, 0.15]:
        experiments.append(("phase5_stop_loss", f"stop_{int(value * 100)}", replace(config, stop_loss=value), value))

    for value in [0.05, 0.08, 0.10, 0.12, 0.15, 0.20]:
        experiments.append(("phase6_trailing_stop", f"trailing_{int(value * 100)}", replace(config, trailing_stop=value), value))

    filter_cases = [
        ("current", replace(config, market_filter_enabled=True, market_filter_mode="current"), "current"),
        ("ma20_ma60", replace(config, market_filter_enabled=True, market_filter_mode="ma20_ma60"), "ma20_ma60"),
        ("ema200", replace(config, market_filter_enabled=True, market_filter_mode="ema200"), "ema200"),
        ("ma60", replace(config, market_filter_enabled=True, market_filter_mode="ma60"), "ma60"),
        ("none", replace(config, market_filter_enabled=False, market_filter_mode="none"), "none"),
    ]
    for case_name, case_config, parameter in filter_cases:
        experiments.append(("phase7_market_filter", case_name, case_config, parameter))

    cost_cases = [
        ("baseline", replace(config), "fee_0.015_slip_0.10"),
        ("fee_0_05", replace(config, fee_rate=0.0005), "fee_0.05"),
        ("fee_0_10", replace(config, fee_rate=0.0010), "fee_0.10"),
        ("fee_0_20", replace(config, fee_rate=0.0020), "fee_0.20"),
        ("slip_0_10", replace(config, slippage_rate=0.0010), "slip_0.10"),
        ("slip_0_20", replace(config, slippage_rate=0.0020), "slip_0.20"),
        ("slip_0_50", replace(config, slippage_rate=0.0050), "slip_0.50"),
    ]
    for case_name, case_config, parameter in cost_cases:
        experiments.append(("phase9_costs", case_name, case_config, parameter))

    return experiments


def rank_phase(frame: pd.DataFrame) -> pd.DataFrame:
    ranked = frame.copy()
    ranked["mdd_rank_value"] = -ranked["max_drawdown"]
    ranked.sort_values(
        by=["passes_live_candidate", "sharpe", "mdd_rank_value", "cagr", "profit_factor"],
        ascending=[False, False, False, False, False],
        inplace=True,
    )
    ranked.drop(columns=["mdd_rank_value"], inplace=True)
    ranked.insert(0, "rank", range(1, len(ranked) + 1))
    return ranked


def write_report(results_dir: Path, all_results: pd.DataFrame, phase_best: pd.DataFrame) -> None:
    final = all_results[
        (all_results["phase"] == "baseline") | all_results["passes_live_candidate"]
    ].sort_values(["passes_live_candidate", "sharpe"], ascending=[False, False])
    lines = [
        "# KOSPI200_TV_10B Final Validation",
        "",
        "## Phase Best",
        "",
        phase_best.to_csv(index=False),
        "",
        "## Live Candidate Cases",
        "",
        final.to_csv(index=False),
        "",
    ]
    (results_dir / "validation_report.md").write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    args = parse_args()
    args.results_dir.mkdir(parents=True, exist_ok=True)
    config = base_config(args)
    print("기존 KOSPI200_TV_10B 계산 결과를 불러옵니다.", flush=True)
    frames, daily_ranking, market_filter = load_precomputed_case(args.precomputed_cases_dir / "KOSPI200_TV_10B")
    phase1_frames, phase1_daily_ranking, phase1_market_filter = load_precomputed_case(args.precomputed_cases_dir / "KOSPI200")
    market_filter.to_csv(args.results_dir / "baseline_market_filter.csv", index=False)

    rows = [run_case("baseline", "current", config, frames, daily_ranking, market_filter, args.results_dir, "current")]

    for phase, case_name, case_config, parameter in build_experiments(config):
        print(f"[{phase}] {case_name} 실행", flush=True)
        if phase == "phase1_trading_value":
            rows.append(
                run_case(
                    phase,
                    case_name,
                    case_config,
                    phase1_frames,
                    phase1_daily_ranking,
                    phase1_market_filter,
                    args.results_dir,
                    parameter,
                )
            )
        else:
            rows.append(run_case(phase, case_name, case_config, frames, daily_ranking, market_filter, args.results_dir, parameter))

    for case_name, start_date, end_date in [
        ("2019_2021", "2019-01-01", "2021-12-31"),
        ("2022_2024", "2022-01-01", "2024-12-31"),
        ("2025_latest", "2025-01-01", args.end_date),
    ]:
        print(f"[phase8_robustness] {case_name} 실행", flush=True)
        rows.append(
            period_case(
                "phase8_robustness",
                case_name,
                config,
                frames,
                daily_ranking,
                market_filter,
                args.results_dir,
                start_date,
                end_date,
            )
        )

    all_results = pd.DataFrame(rows)
    ranked_frames = []
    for phase, phase_frame in all_results.groupby("phase", sort=True):
        ranked = rank_phase(phase_frame)
        ranked.to_csv(args.results_dir / f"{phase}.csv", index=False)
        ranked_frames.append(ranked.assign(phase_rank=ranked["rank"]))

    phase_best = (
        pd.concat(ranked_frames, ignore_index=True)
        .sort_values(["phase", "phase_rank"])
        .groupby("phase", as_index=False)
        .head(1)
        .drop(columns=["rank"], errors="ignore")
    )
    all_results.to_csv(args.results_dir / "all_results.csv", index=False)
    phase_best.to_csv(args.results_dir / "phase_best.csv", index=False)

    baseline_summary = all_results[all_results["phase"] == "baseline"].copy()
    period_summary = all_results[all_results["phase"] == "phase8_robustness"].copy()
    live_candidates = all_results[all_results["passes_live_candidate"]].copy()
    final_decision = pd.DataFrame(
        [
            {
                "baseline_passes_live_candidate": bool(baseline_summary["passes_live_candidate"].iloc[0]),
                "robust_periods_total": len(period_summary),
                "robust_periods_passed": int(period_summary["passes_live_candidate"].sum()),
                "live_candidate_case_count": len(live_candidates),
                "final_status": "PASS" if bool(baseline_summary["passes_live_candidate"].iloc[0]) else "WATCH",
            }
        ]
    )
    final_decision.to_csv(args.results_dir / "final_decision.csv", index=False)
    write_report(args.results_dir, all_results, phase_best)

    print("KOSPI200_TV_10B 최종 검증 완료", flush=True)
    print(f"결과 폴더: {args.results_dir}", flush=True)
    print(final_decision.to_string(index=False), flush=True)
    print(phase_best[["phase", "case", "cagr", "max_drawdown", "sharpe", "profit_factor"]].to_string(index=False), flush=True)


if __name__ == "__main__":
    main()

