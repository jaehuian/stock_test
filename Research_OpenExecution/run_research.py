"""Research_OpenExecution 전체 연구 실행기."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

import numpy as np
import pandas as pd

PROJECT_DIR = Path(__file__).resolve().parent
REPOSITORY_DIR = PROJECT_DIR.parent
sys.path.insert(0, str(PROJECT_DIR))
sys.path.insert(0, str(REPOSITORY_DIR))

from open_execution_research.analysis import (  # noqa: E402
    build_entry_gap_events,
    rank_open_strategies,
    summarize_gap_events,
)
from open_execution_research.config import (  # noqa: E402
    DEFAULT_DATA_DIR,
    DEFAULT_PRECOMPUTED_DIR,
    DEFAULT_RESULTS_DIR,
    ResearchCase,
    ResearchSettings,
    research_cases,
)
from open_execution_research.dataset import enrich_research_data  # noqa: E402
from open_execution_research.engine import run_research_case  # noqa: E402
from open_execution_research.report import build_final_report  # noqa: E402
from run_kospi200_tv10b_ema_reliability import (  # noqa: E402
    add_market_filter_inputs,
)
from run_kospi200_tv10b_final_validation import (  # noqa: E402
    load_precomputed_case,
)
from stock_strategy_research.backtester import (  # noqa: E402
    _add_market_volatility_columns,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="다음 거래일 시가 체결 전용 전략 연구")
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR)
    parser.add_argument(
        "--precomputed-dir",
        type=Path,
        default=DEFAULT_PRECOMPUTED_DIR,
    )
    parser.add_argument("--results-dir", type=Path, default=DEFAULT_RESULTS_DIR)
    return parser.parse_args()


def _summarize_exit_reasons(
    trades: pd.DataFrame,
    execution: str,
) -> pd.DataFrame:
    if trades.empty:
        return pd.DataFrame()
    normalized = trades.rename(columns={"return": "realized_return"}).copy()
    normalized["won"] = normalized["profit"] > 0
    summary = (
        normalized.groupby("exit_reason", as_index=False)
        .agg(
            trade_count=("symbol", "count"),
            average_return=("realized_return", "mean"),
            win_rate=("won", "mean"),
            total_profit=("profit", "sum"),
        )
        .sort_values("trade_count", ascending=False)
    )
    summary.insert(0, "execution", execution)
    return summary


def _validate_open_execution(
    cases: tuple[ResearchCase, ...],
    results: pd.DataFrame,
    case_artifacts: dict[str, tuple[pd.DataFrame, pd.DataFrame]],
    frames: dict[str, pd.DataFrame],
    baseline_close: pd.Series,
) -> dict[str, object]:
    all_cases_next_open = bool(results["execution"].eq("next_open").all())
    execution_after_signal = True
    entry_prices_match_open = True
    rebalance_exit_prices_match_open = True

    for trades, rebalances in case_artifacts.values():
        if not rebalances.empty:
            execution_after_signal &= bool(
                (
                    pd.to_datetime(rebalances["execution_date"])
                    > pd.to_datetime(rebalances["date"])
                ).all()
                and rebalances["execution_price"].eq("open").all()
            )
        for trade in trades.itertuples(index=False):
            symbol = str(trade.symbol).zfill(6)
            entry_date = pd.Timestamp(trade.entry_date)
            expected_entry = frames[symbol].loc[entry_date, "open"]
            entry_prices_match_open &= bool(
                pd.notna(expected_entry)
                and np.isclose(float(trade.entry_price), float(expected_entry))
            )
            if trade.exit_reason == "rebalance":
                exit_date = pd.Timestamp(trade.exit_date)
                expected_exit = frames[symbol].loc[exit_date, "open"]
                rebalance_exit_prices_match_open &= bool(
                    pd.notna(expected_exit)
                    and np.isclose(float(trade.exit_price), float(expected_exit))
                )

    signal_columns = [case.entry_signal_column or "" for case in cases]
    open_information_excluded = not any(
        "gap" in column.lower() or "opening" in column.lower()
        for column in signal_columns
    )

    reference_path = (
        REPOSITORY_DIR / "phase2_best_realistic_cost_results" / "summary.csv"
    )
    baseline_close_matches_reference = None
    if reference_path.exists():
        reference = pd.read_csv(reference_path).iloc[0]
        baseline_close_matches_reference = all(
            np.isclose(float(baseline_close[metric]), float(reference[metric]))
            for metric in ("cagr", "max_drawdown", "sharpe", "profit_factor")
        )

    return {
        "all_cases_next_open": all_cases_next_open,
        "execution_after_signal": execution_after_signal,
        "entry_prices_match_open": entry_prices_match_open,
        "rebalance_exit_prices_match_open": rebalance_exit_prices_match_open,
        "open_information_excluded_from_signals": open_information_excluded,
        "baseline_close_matches_reference": baseline_close_matches_reference,
    }


def main() -> None:
    args = parse_args()
    args.results_dir.mkdir(parents=True, exist_ok=True)
    settings = ResearchSettings()
    cases = research_cases()

    frames, daily_ranking, market_filter = load_precomputed_case(
        args.precomputed_dir
    )
    frames, daily_ranking = enrich_research_data(
        frames,
        daily_ranking,
        args.data_dir,
    )
    market_filter = add_market_filter_inputs(frames, market_filter)
    market_filter = _add_market_volatility_columns(market_filter)

    pd.DataFrame([asdict(case) for case in cases]).to_csv(
        args.results_dir / "strategy_definitions.csv",
        index=False,
    )
    (args.results_dir / "settings.json").write_text(
        json.dumps(asdict(settings), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    summaries: list[dict[str, object]] = []
    yearly_rows: list[pd.DataFrame] = []
    gap_events: list[pd.DataFrame] = []
    gap_summaries: list[dict[str, object]] = []
    case_artifacts: dict[str, tuple[pd.DataFrame, pd.DataFrame]] = {}

    for case in cases:
        print(f"[next_open] {case.name}", flush=True)
        summary, yearly, _, trades, rebalances = run_research_case(
            case,
            settings,
            frames,
            daily_ranking,
            market_filter,
            args.results_dir,
            execution="next_open",
        )
        summaries.append(summary)
        yearly_rows.append(yearly)
        case_artifacts[case.name] = (trades, rebalances)

        events = build_entry_gap_events(
            case.name,
            trades,
            frames,
            daily_ranking,
            settings,
        )
        gap_events.append(events)
        gap_summaries.append(summarize_gap_events(case.name, events))
        events.to_csv(
            args.results_dir / "cases" / case.name / "next_open" / "gap_events.csv",
            index=False,
        )

    baseline_case = cases[0]
    print("[diagnostic_close_reference] baseline_hybrid_atr_entry", flush=True)
    close_summary, close_yearly, _, close_trades, _ = run_research_case(
        baseline_case,
        settings,
        frames,
        daily_ranking,
        market_filter,
        args.results_dir,
        execution="close",
    )

    results = pd.DataFrame(summaries)
    results.to_csv(args.results_dir / "strategy_results.csv", index=False)
    pd.concat(yearly_rows, ignore_index=True).to_csv(
        args.results_dir / "yearly_returns.csv",
        index=False,
    )

    all_gap_events = pd.concat(gap_events, ignore_index=True)
    all_gap_events.to_csv(args.results_dir / "all_gap_events.csv", index=False)
    baseline_events = all_gap_events[
        all_gap_events["case"] == baseline_case.name
    ]
    baseline_events.to_csv(
        args.results_dir / "baseline_gap_events.csv",
        index=False,
    )
    gap_summary = pd.DataFrame(gap_summaries)
    gap_summary.to_csv(
        args.results_dir / "gap_analysis_by_strategy.csv",
        index=False,
    )

    baseline_open = results.set_index("case").loc[baseline_case.name]
    close_comparison = pd.DataFrame(
        [
            {
                "execution": "diagnostic_close_reference",
                **close_summary,
                "avg_holding_days": float(close_trades["holding_days"].mean())
                if not close_trades.empty
                else 0.0,
            },
            baseline_open.to_dict(),
        ]
    )
    close_comparison.to_csv(
        args.results_dir / "baseline_close_vs_open.csv",
        index=False,
    )
    close_yearly.to_csv(
        args.results_dir / "baseline_close_yearly_reference.csv",
        index=False,
    )
    baseline_open_trades = case_artifacts[baseline_case.name][0]
    exit_reason_comparison = pd.concat(
        [
            _summarize_exit_reasons(
                close_trades,
                "diagnostic_close_reference",
            ),
            _summarize_exit_reasons(
                baseline_open_trades,
                "next_open",
            ),
        ],
        ignore_index=True,
    )
    exit_reason_comparison.to_csv(
        args.results_dir / "baseline_exit_reason_comparison.csv",
        index=False,
    )

    ranked = rank_open_strategies(results, settings)
    ranked.to_csv(args.results_dir / "open_strategy_ranking.csv", index=False)
    ranked.head(5).to_csv(
        args.results_dir / "top5_open_strategies.csv",
        index=False,
    )

    validation = _validate_open_execution(
        cases,
        results,
        case_artifacts,
        frames,
        pd.Series(close_summary),
    )
    (args.results_dir / "validation.json").write_text(
        json.dumps(validation, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    if not all(value is True or value is None for value in validation.values()):
        raise AssertionError(f"시가 체결 연구 검증 실패: {validation}")

    build_final_report(
        args.results_dir / "final_report.md",
        settings,
        ranked,
        gap_summary,
        pd.Series(close_summary),
        baseline_open,
        exit_reason_comparison,
        validation,
    )

    print("\n다음 거래일 시가 기준 상위 5개")
    print(
        ranked.head(5)[
            [
                "rank",
                "case",
                "robustness_score",
                "cagr",
                "max_drawdown",
                "sharpe",
                "profit_factor",
                "meets_all_targets",
            ]
        ].to_string(index=False)
    )
    print(f"결과 폴더: {args.results_dir}")


if __name__ == "__main__":
    main()
