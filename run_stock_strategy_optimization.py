"""README.md 로드맵 기준 두 주식 전략 최적화 실험."""

from __future__ import annotations

import argparse
from dataclasses import replace
from pathlib import Path

import pandas as pd

from stock_strategy_research.config import StockResearchConfig
from stock_strategy_research.metrics import rank_summary
from stock_strategy_research.runner import run_stock_strategy_comparison


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="stock_ema200_atr_breakout / inflection_turning_point 최적화")
    parser.add_argument("--data-dir", type=Path, default=Path("stock_data"), help="종목별 OHLCV CSV 폴더")
    parser.add_argument("--universe", type=Path, default=Path("kospi200.csv"), help="symbol,name 컬럼을 가진 투자대상 CSV")
    parser.add_argument("--start-date", default="2019-01-01", help="백테스트 시작일")
    parser.add_argument("--end-date", default=None, help="백테스트 종료일")
    parser.add_argument("--initial-balance", type=float, default=10_000_000.0, help="초기 자본")
    parser.add_argument("--results-dir", type=Path, default=Path("stock_optimization_results"), help="최적화 결과 저장 폴더")
    return parser.parse_args()


def base_config(args: argparse.Namespace, results_dir: Path) -> StockResearchConfig:
    return StockResearchConfig(
        start_date=args.start_date,
        end_date=args.end_date,
        initial_balance=args.initial_balance,
        data_dir=args.data_dir,
        results_dir=results_dir,
    )


def run_case(
    experiment_name: str,
    case_name: str,
    config: StockResearchConfig,
    universe_path: Path | None,
) -> pd.DataFrame:
    case_dir = config.results_dir / experiment_name / case_name
    case_config = replace(config, results_dir=case_dir)
    summary, _, _, _, _, _ = run_stock_strategy_comparison(case_config, universe_path)
    result = summary.copy()
    result.insert(1, "experiment", experiment_name)
    result.insert(2, "case", case_name)
    return result


def run_experiment(
    experiment_name: str,
    cases: list[tuple[str, StockResearchConfig]],
    universe_path: Path | None,
    out_dir: Path,
) -> pd.DataFrame:
    rows = []
    for case_name, config in cases:
        print(f"[{experiment_name}] {case_name} 실행")
        rows.append(run_case(experiment_name, case_name, config, universe_path))
    result = pd.concat(rows, ignore_index=True) if rows else pd.DataFrame()
    result = rank_summary(result.drop(columns=["rank"], errors="ignore")) if not result.empty else result
    out_dir.mkdir(parents=True, exist_ok=True)
    result.to_csv(out_dir / f"{experiment_name}.csv", index=False)
    return result


def main() -> None:
    args = parse_args()
    args.results_dir.mkdir(parents=True, exist_ok=True)
    config = base_config(args, args.results_dir)

    experiments: dict[str, list[tuple[str, StockResearchConfig]]] = {
        "01_min_score": [(f"min_score_{value}", replace(config, min_score=float(value))) for value in [40, 50, 60, 70, 80]],
        "02_max_positions": [(f"positions_{value}", replace(config, max_positions=value)) for value in [3, 5, 7, 10]],
        "03_top_rank_count": [(f"top_{value}", replace(config, top_rank_count=value)) for value in [5, 10, 20, 30]],
        "04_stop_loss": [(f"stop_{int(value * 100)}", replace(config, stop_loss=value)) for value in [0.05, 0.08, 0.10, 0.12]],
        "05_trailing_stop": [
            (f"trailing_{int(value * 100)}", replace(config, trailing_stop=value)) for value in [0.08, 0.10, 0.12, 0.15]
        ],
        "06_market_filter": [
            ("market_filter_on", replace(config, market_filter_enabled=True)),
            ("market_filter_off", replace(config, market_filter_enabled=False)),
        ],
        "07_atr_breakout_k": [(f"atr_k_{value:g}", replace(config, atr_breakout_k=value)) for value in [0.8, 1.0, 1.2, 1.5]],
        "08_atr_stop_multiplier": [
            (f"atr_stop_{value:g}", replace(config, atr_stop_multiplier=value)) for value in [1.5, 2.0, 2.5, 3.0]
        ],
    }

    all_results = []
    for experiment_name, cases in experiments.items():
        all_results.append(run_experiment(experiment_name, cases, args.universe, args.results_dir))

    combined = pd.concat([df for df in all_results if not df.empty], ignore_index=True)
    combined = rank_summary(combined.drop(columns=["rank"], errors="ignore"))
    combined.to_csv(args.results_dir / "all_experiments.csv", index=False)

    print("최적화 실험 완료")
    print(f"전체 결과: {args.results_dir / 'all_experiments.csv'}")
    display_columns = ["rank", "strategy_name", "experiment", "case", "cagr", "max_drawdown", "sharpe", "profit_factor", "trade_count"]
    print(combined[display_columns].head(20).to_string(index=False))


if __name__ == "__main__":
    main()

