"""README8 FeatureResearch 전체 파이프라인."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict, replace
from pathlib import Path

import numpy as np
import pandas as pd

PROJECT_DIR = Path(__file__).resolve().parent
REPOSITORY_DIR = PROJECT_DIR.parent
sys.path.insert(0, str(PROJECT_DIR))
sys.path.insert(0, str(REPOSITORY_DIR))

from feature_research.backtest import run_feature_strategy  # noqa: E402
from feature_research.config import FeatureResearchConfig  # noqa: E402
from feature_research.features import build_feature_database  # noqa: E402
from feature_research.quality import DataQualityLog  # noqa: E402
from feature_research.report import build_report  # noqa: E402
from feature_research.validation import (  # noqa: E402
    remove_correlated_features,
    validate_features,
)
from feature_research.walk_forward import (  # noqa: E402
    build_static_feature_score,
    build_walk_forward_scores,
)
from run_kospi200_tv10b_ema_reliability import add_market_filter_inputs  # noqa: E402
from run_kospi200_tv10b_final_validation import load_precomputed_case  # noqa: E402
from stock_strategy_research.backtester import _add_market_volatility_columns  # noqa: E402
from stock_strategy_research.data import load_price_csv  # noqa: E402


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="README8 FeatureResearch 실행")
    parser.add_argument("--results-dir", type=Path, default=None)
    parser.add_argument("--end-date", default=None)
    parser.add_argument(
        "--finalize-only",
        action="store_true",
        help="기존 산출물을 재검증하고 보고서만 다시 생성",
    )
    return parser.parse_args()


def _add_open_prices(
    frames: dict[str, pd.DataFrame],
    data_dir: Path,
) -> dict[str, pd.DataFrame]:
    enriched = {}
    for symbol, frame in frames.items():
        prices = load_price_csv(
            data_dir / f"{symbol}.csv",
            fallback_symbol=symbol,
        ).prices
        result = frame.copy()
        result["open"] = prices["open"].reindex(result.index)
        enriched[symbol] = result
    return enriched


def _rank_strategy_results(
    results: pd.DataFrame,
    config: FeatureResearchConfig,
) -> pd.DataFrame:
    ranked = results.copy()
    ranked["eligible_for_final_selection"] = ranked["evaluation_scope"].str.startswith(
        "out_of_sample"
    )
    for eligible, group in ranked.groupby("eligible_for_final_selection"):
        index = group.index
        ranked.loc[index, "cagr_percentile"] = group["cagr"].rank(pct=True)
        ranked.loc[index, "sharpe_percentile"] = group["sharpe"].rank(pct=True)
        ranked.loc[index, "mdd_percentile"] = group["max_drawdown"].rank(
            pct=True,
            ascending=False,
        )
        ranked.loc[index, "pf_percentile"] = group["profit_factor"].rank(pct=True)
    ranked["robustness_score"] = 25.0 * (
        ranked["cagr_percentile"]
        + ranked["sharpe_percentile"]
        + ranked["mdd_percentile"]
        + ranked["pf_percentile"]
    )
    ranked["meets_cagr_target"] = ranked["cagr"] >= config.target_cagr
    ranked["meets_mdd_target"] = (
        ranked["max_drawdown"] <= config.target_max_drawdown
    )
    ranked["meets_sharpe_target"] = ranked["sharpe"] >= config.target_sharpe
    ranked["meets_all_targets"] = (
        ranked["meets_cagr_target"]
        & ranked["meets_mdd_target"]
        & ranked["meets_sharpe_target"]
    )
    return ranked.sort_values(
        [
            "eligible_for_final_selection",
            "robustness_score",
            "max_drawdown",
            "cagr",
        ],
        ascending=[False, False, True, False],
    ).reset_index(drop=True)


def _validate_pipeline(
    database: pd.DataFrame,
    registry: pd.DataFrame,
    walk_scores: pd.DataFrame,
    walk_selection: pd.DataFrame,
    strategy_artifacts: list[tuple[pd.DataFrame, pd.DataFrame]],
    frames: dict[str, pd.DataFrame],
) -> dict[str, object]:
    expected_open_close = (
        database.groupby("symbol")["close"].shift(-1)
        / database.groupby("symbol")["open"].shift(-1)
        - 1.0
    )
    expected_close_close = (
        database.groupby("symbol")["close"].shift(-1) / database["close"] - 1.0
    )
    valid_open = database["target_next_open_to_close"].notna() & expected_open_close.notna()
    valid_close = database["target_next_close_to_close"].notna() & expected_close_close.notna()
    targets_aligned = bool(
        np.allclose(
            database.loc[valid_open, "target_next_open_to_close"],
            expected_open_close[valid_open],
        )
        and np.allclose(
            database.loc[valid_close, "target_next_close_to_close"],
            expected_close_close[valid_close],
        )
    )

    external_source_columns = [
        column
        for column in database
        if column.startswith("external_") and column.endswith("_source_date")
    ]
    market_source_columns = [
        column
        for column in database
        if column.startswith("market_") and column.endswith("_source_date")
    ]
    external_asof_valid = all(
        bool(
            (
                pd.to_datetime(database[column]).isna()
                | (
                    pd.to_datetime(database[column])
                    < pd.to_datetime(database["date"])
                )
            ).all()
        )
        for column in external_source_columns
    ) and all(
        bool(
            (
                pd.to_datetime(database[column]).isna()
                | (
                    pd.to_datetime(database[column])
                    <= pd.to_datetime(database["date"])
                )
            ).all()
        )
        for column in market_source_columns
    )
    registry_uses_no_next_open = bool((~registry["uses_next_open"]).all())

    training_precedes_test = True
    if not walk_selection.empty:
        training_precedes_test = bool(
            (
                pd.to_datetime(walk_selection["training_last_signal_date"])
                < pd.to_datetime(
                    walk_selection["test_year"].astype(str) + "-01-01"
                )
            ).all()
        )
    score_years_match = True
    if not walk_scores.empty:
        score_years_match = bool(
            (walk_scores["date"].dt.year == walk_scores["test_year"]).all()
        )

    execution_after_signal = True
    entry_prices_match_open = True
    rebalance_exits_match_open = True
    for trades, rebalances in strategy_artifacts:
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
            entry_prices_match_open &= bool(
                np.isclose(
                    float(trade.entry_price),
                    float(frames[symbol].loc[entry_date, "open"]),
                )
            )
            if trade.exit_reason == "rebalance":
                exit_date = pd.Timestamp(trade.exit_date)
                rebalance_exits_match_open &= bool(
                    np.isclose(
                        float(trade.exit_price),
                        float(frames[symbol].loc[exit_date, "open"]),
                    )
                )
    return {
        "targets_shifted_to_next_trading_day": targets_aligned,
        "external_source_date_not_after_signal_date": external_asof_valid,
        "feature_registry_excludes_next_open": registry_uses_no_next_open,
        "walk_forward_training_precedes_test": training_precedes_test,
        "walk_forward_score_year_matches_test": score_years_match,
        "execution_date_after_signal_date": execution_after_signal,
        "entry_prices_equal_open": entry_prices_match_open,
        "rebalance_exit_prices_equal_open": rebalance_exits_match_open,
    }


def _finalize_existing_results(config: FeatureResearchConfig) -> None:
    results_dir = config.results_dir
    database = pd.read_parquet(results_dir / "feature_database.parquet")
    registry = pd.read_csv(results_dir / "feature_registry.csv")
    walk_scores = pd.read_parquet(results_dir / "walk_forward_scores.parquet")
    walk_selection = pd.read_csv(results_dir / "walk_forward_selection.csv")
    strategy_results = pd.read_csv(results_dir / "strategy_comparison.csv")
    strategy_results = _rank_strategy_results(strategy_results, config)
    strategy_results.to_csv(
        results_dir / "strategy_comparison.csv",
        index=False,
    )
    frames, _, _ = load_precomputed_case(config.precomputed_dir)
    frames = _add_open_prices(frames, config.data_dir)

    strategy_artifacts = []
    for case in strategy_results["case"]:
        case_dir = results_dir / "cases" / case
        strategy_artifacts.append(
            (
                pd.read_csv(case_dir / "trades.csv"),
                pd.read_csv(case_dir / "rebalances.csv"),
            )
        )
    checks = _validate_pipeline(
        database,
        registry,
        walk_scores,
        walk_selection,
        strategy_artifacts,
        frames,
    )
    (results_dir / "validation.json").write_text(
        json.dumps(checks, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    if not all(checks.values()):
        raise AssertionError(f"FeatureResearch 검증 실패: {checks}")

    validation = pd.read_csv(results_dir / "feature_validation.csv")
    primary = validation[
        validation["target"] == "target_next_open_to_close"
    ].copy()
    selected_features = pd.read_csv(
        results_dir / "selected_features.csv"
    )["feature"].tolist()
    quality = pd.read_csv(results_dir / "data_quality.csv")
    build_report(
        results_dir / "final_report.md",
        primary,
        selected_features,
        walk_selection,
        strategy_results,
        quality,
        checks,
    )
    print(json.dumps(checks, ensure_ascii=False, indent=2), flush=True)


def main() -> None:
    args = parse_args()
    config = FeatureResearchConfig()
    if args.results_dir:
        config = replace(config, results_dir=args.results_dir)
    if args.end_date:
        config = replace(config, end_date=args.end_date)
    config.results_dir.mkdir(parents=True, exist_ok=True)
    if args.finalize_only:
        _finalize_existing_results(config)
        return
    quality = DataQualityLog()

    print("[1/6] Feature Database 구축", flush=True)
    database, registry = build_feature_database(config, quality)
    database.to_parquet(
        config.results_dir / "feature_database.parquet",
        index=False,
    )
    registry.to_csv(config.results_dir / "feature_registry.csv", index=False)
    quality.save(config.results_dir / "data_quality.csv")
    (config.results_dir / "config.json").write_text(
        json.dumps(asdict(config), ensure_ascii=False, indent=2, default=str),
        encoding="utf-8",
    )

    print("[2/6] Feature 단독 검증", flush=True)
    primary, primary_yearly, primary_quantile = validate_features(
        database,
        registry,
        "target_next_open_to_close",
        config,
    )
    secondary, secondary_yearly, secondary_quantile = validate_features(
        database,
        registry,
        "target_next_close_to_close",
        config,
    )
    validation_all = pd.concat([primary, secondary], ignore_index=True)
    validation_all.to_csv(
        config.results_dir / "feature_validation.csv",
        index=False,
    )
    pd.concat([primary_yearly, secondary_yearly], ignore_index=True).to_csv(
        config.results_dir / "yearly_ic.csv",
        index=False,
    )
    pd.concat([primary_quantile, secondary_quantile], ignore_index=True).to_csv(
        config.results_dir / "quantile_returns.csv",
        index=False,
    )

    selected_features, removals = remove_correlated_features(
        database,
        primary,
        config,
    )
    removals.to_csv(
        config.results_dir / "correlation_removals.csv",
        index=False,
    )
    pd.DataFrame({"feature": selected_features}).to_csv(
        config.results_dir / "selected_features.csv",
        index=False,
    )

    print("[3/6] 연도별 Walk-forward 선정", flush=True)
    walk_scores, walk_selection = build_walk_forward_scores(
        database,
        registry,
        config,
    )
    walk_scores.to_parquet(
        config.results_dir / "walk_forward_scores.parquet",
        index=False,
    )
    walk_selection.to_csv(
        config.results_dir / "walk_forward_selection.csv",
        index=False,
    )

    print("[4/6] 시가 체결 비교 백테스트", flush=True)
    frames, daily_ranking, market_filter = load_precomputed_case(
        config.precomputed_dir
    )
    frames = _add_open_prices(frames, config.data_dir)
    market_filter = add_market_filter_inputs(frames, market_filter)
    market_filter = _add_market_volatility_columns(market_filter)

    valid_score_dates = (
        walk_scores.loc[
            walk_scores["feature_score"].notna(),
            "date",
        ]
        if not walk_scores.empty
        else pd.Series(dtype="datetime64[ns]")
    )
    if valid_score_dates.empty:
        test_start = pd.Timestamp("2021-01-01")
    else:
        test_start = pd.Timestamp(valid_score_dates.min())

    summaries: list[dict[str, object]] = []
    yearly_results: list[pd.DataFrame] = []
    strategy_artifacts: list[tuple[pd.DataFrame, pd.DataFrame]] = []

    baseline_summary, baseline_yearly, trades, rebalances = run_feature_strategy(
        "baseline_hybrid_next_open",
        "기존 Hybrid next-open 기준",
        None,
        frames,
        daily_ranking,
        market_filter,
        test_start,
        config,
        config.results_dir,
        baseline_hybrid=True,
        evaluation_scope="out_of_sample_comparison",
    )
    summaries.append(baseline_summary)
    yearly_results.append(baseline_yearly)
    strategy_artifacts.append((trades, rebalances))

    if not valid_score_dates.empty:
        ensemble_summary, ensemble_yearly, trades, rebalances = run_feature_strategy(
            "walk_forward_rank_ensemble",
            "연도별 보수적 선정 Feature 순위 앙상블",
            walk_scores,
            frames,
            daily_ranking,
            market_filter,
            test_start,
            config,
            config.results_dir,
            evaluation_scope="out_of_sample_walk_forward",
        )
        summaries.append(ensemble_summary)
        yearly_results.append(ensemble_yearly)
        strategy_artifacts.append((trades, rebalances))

    primary_lookup = primary.set_index("feature")
    for feature in selected_features:
        if primary_lookup.loc[feature, "validation_scope"] != "cross_sectional":
            continue
        score_data = build_static_feature_score(
            database,
            feature,
            float(primary_lookup.loc[feature, "direction"]),
        )
        summary, yearly, trades, rebalances = run_feature_strategy(
            f"single_{feature}",
            f"단독 Feature 탐색: {feature}",
            score_data,
            frames,
            daily_ranking,
            market_filter,
            test_start,
            config,
            config.results_dir,
            evaluation_scope="in_sample_exploratory",
        )
        summaries.append(summary)
        yearly_results.append(yearly)
        strategy_artifacts.append((trades, rebalances))

    strategy_results = _rank_strategy_results(pd.DataFrame(summaries), config)
    strategy_results.to_csv(
        config.results_dir / "strategy_comparison.csv",
        index=False,
    )
    pd.concat(yearly_results, ignore_index=True).to_csv(
        config.results_dir / "yearly_strategy_returns.csv",
        index=False,
    )

    print("[5/6] 미래정보·시가체결 검증", flush=True)
    checks = _validate_pipeline(
        database,
        registry,
        walk_scores,
        walk_selection,
        strategy_artifacts,
        frames,
    )
    (config.results_dir / "validation.json").write_text(
        json.dumps(checks, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    if not all(checks.values()):
        raise AssertionError(f"FeatureResearch 검증 실패: {checks}")

    print("[6/6] 최종 보고서", flush=True)
    quality_frame = quality.to_frame()
    build_report(
        config.results_dir / "final_report.md",
        primary,
        selected_features,
        walk_selection,
        strategy_results,
        quality_frame,
        checks,
    )
    print(
        strategy_results[
            [
                "case",
                "cagr",
                "max_drawdown",
                "sharpe",
                "profit_factor",
                "robustness_score",
            ]
        ].to_string(index=False),
        flush=True,
    )
    print(f"결과 폴더: {config.results_dir}", flush=True)


if __name__ == "__main__":
    main()
