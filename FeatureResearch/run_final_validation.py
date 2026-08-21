"""동결된 Walk-forward Feature Ensemble의 OOS 신뢰성 검증."""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

PROJECT_DIR = Path(__file__).resolve().parent
REPOSITORY_DIR = PROJECT_DIR.parent
sys.path.insert(0, str(PROJECT_DIR))
sys.path.insert(0, str(REPOSITORY_DIR))

from stock_strategy_research.data import load_price_csv  # noqa: E402
from stock_strategy_research.metrics import (  # noqa: E402
    calculate_summary,
    calculate_yearly_summary,
)


RESULTS_DIR = PROJECT_DIR / "results"
ENSEMBLE_CASE = "walk_forward_rank_ensemble"
BASELINE_CASE = "baseline_hybrid_next_open"
OOS_START = pd.Timestamp("2021-01-04")

EXPECTED_FEE_RATE = 0.000176923
EXPECTED_TAX_RATE = 0.002
EXPECTED_SLIPPAGE_RATE = 0.001


def _read_case(case: str) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    case_dir = RESULTS_DIR / "cases" / case
    equity = pd.read_csv(case_dir / "equity_curve.csv", parse_dates=["date"])
    trades = pd.read_csv(
        case_dir / "trades.csv",
        dtype={"symbol": str},
        parse_dates=["entry_date", "exit_date"],
    )
    rebalances = pd.read_csv(
        case_dir / "rebalances.csv",
        parse_dates=["date", "execution_date"],
    )
    trades["symbol"] = trades["symbol"].str.zfill(6)
    return equity, trades, rebalances


def _markdown(data: pd.DataFrame) -> str:
    if data.empty:
        return "결과 없음"
    display = data.copy().fillna("")
    columns = [str(column) for column in display.columns]
    rows = [
        "| " + " | ".join(columns) + " |",
        "| " + " | ".join("---" for _ in columns) + " |",
    ]
    for values in display.itertuples(index=False, name=None):
        rows.append(
            "| "
            + " | ".join(str(value).replace("|", "\\|") for value in values)
            + " |"
        )
    return "\n".join(rows)


def _percent(value: object) -> str:
    return f"{float(value):.2%}"


def _cost_percent(value: object) -> str:
    return f"{float(value):.7%}"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _recompute_performance(
    case: str,
    equity: pd.DataFrame,
    trades: pd.DataFrame,
    initial_balance: float,
) -> tuple[dict[str, object], pd.DataFrame]:
    summary = calculate_summary(case, equity, trades, initial_balance)
    yearly = calculate_yearly_summary(case, equity)
    yearly.insert(0, "case", case)
    yearly["profit"] = yearly["end_equity"] - yearly["start_equity"]
    return summary, yearly


def _verify_open_prices(
    case_artifacts: dict[str, tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]],
    data_dir: Path,
) -> tuple[dict[str, object], pd.DataFrame]:
    symbols = sorted(
        {
            symbol
            for _, trades, _ in case_artifacts.values()
            for symbol in trades["symbol"].dropna().astype(str)
        }
    )
    open_lookup: dict[str, pd.Series] = {}
    for symbol in symbols:
        prices = load_price_csv(
            data_dir / f"{symbol}.csv",
            fallback_symbol=symbol,
        ).prices
        open_lookup[symbol] = prices["open"].astype(float)

    detail_rows: list[dict[str, object]] = []
    all_entries_match = True
    all_rebalance_exits_match = True
    all_execution_rows_open = True
    all_execution_dates_after_signal = True
    for case, (_, trades, rebalances) in case_artifacts.items():
        entry_matches = []
        rebalance_matches = []
        for trade in trades.itertuples(index=False):
            expected_entry = open_lookup[trade.symbol].get(trade.entry_date, np.nan)
            entry_matches.append(
                bool(
                    pd.notna(expected_entry)
                    and np.isclose(float(trade.entry_price), float(expected_entry))
                )
            )
            if trade.exit_reason == "rebalance":
                expected_exit = open_lookup[trade.symbol].get(trade.exit_date, np.nan)
                rebalance_matches.append(
                    bool(
                        pd.notna(expected_exit)
                        and np.isclose(float(trade.exit_price), float(expected_exit))
                    )
                )
        execution_open = bool(
            rebalances.empty or rebalances["execution_price"].eq("open").all()
        )
        execution_after_signal = bool(
            rebalances.empty
            or (rebalances["execution_date"] > rebalances["date"]).all()
        )
        entries_match = bool(entry_matches and all(entry_matches))
        rebalance_exits_match = bool(
            not rebalance_matches or all(rebalance_matches)
        )
        all_entries_match &= entries_match
        all_rebalance_exits_match &= rebalance_exits_match
        all_execution_rows_open &= execution_open
        all_execution_dates_after_signal &= execution_after_signal
        detail_rows.append(
            {
                "case": case,
                "entries_checked": len(entry_matches),
                "entry_open_match": entries_match,
                "rebalance_exits_checked": len(rebalance_matches),
                "rebalance_exit_open_match": rebalance_exits_match,
                "execution_price_open": execution_open,
                "execution_after_signal": execution_after_signal,
            }
        )
    return {
        "all_entry_prices_equal_raw_open": all_entries_match,
        "all_rebalance_exit_prices_equal_raw_open": all_rebalance_exits_match,
        "all_rebalance_execution_price_open": all_execution_rows_open,
        "all_execution_dates_after_signal": all_execution_dates_after_signal,
    }, pd.DataFrame(detail_rows)


def _verify_lookahead(
    database: pd.DataFrame,
    registry: pd.DataFrame,
    walk_scores: pd.DataFrame,
    selection: pd.DataFrame,
) -> dict[str, bool]:
    expected_open_close = (
        database.groupby("symbol")["close"].shift(-1)
        / database.groupby("symbol")["open"].shift(-1)
        - 1.0
    )
    expected_close_close = (
        database.groupby("symbol")["close"].shift(-1) / database["close"] - 1.0
    )
    valid_open = (
        database["target_next_open_to_close"].notna()
        & expected_open_close.notna()
    )
    valid_close = (
        database["target_next_close_to_close"].notna()
        & expected_close_close.notna()
    )
    targets_shifted = bool(
        np.allclose(
            database.loc[valid_open, "target_next_open_to_close"],
            expected_open_close.loc[valid_open],
        )
        and np.allclose(
            database.loc[valid_close, "target_next_close_to_close"],
            expected_close_close.loc[valid_close],
        )
    )

    external_columns = [
        column
        for column in database.columns
        if column.startswith("external_") and column.endswith("_source_date")
    ]
    external_asof = all(
        bool(
            (
                pd.to_datetime(database[column]).isna()
                | (
                    pd.to_datetime(database[column])
                    < pd.to_datetime(database["date"])
                )
            ).all()
        )
        for column in external_columns
    )
    training_precedes_test = bool(
        (
            pd.to_datetime(selection["training_last_signal_date"])
            < pd.to_datetime(selection["test_year"].astype(str) + "-01-01")
        ).all()
    )
    score_year_matches_test = bool(
        walk_scores.empty
        or (walk_scores["date"].dt.year == walk_scores["test_year"]).all()
    )
    no_open_feature = bool(
        (~registry["uses_next_open"].astype(bool)).all()
        and not registry["feature"].str.contains(
            "target_next|next_open|opening",
            case=False,
            regex=True,
        ).any()
    )
    return {
        "targets_shifted_to_next_trading_day": targets_shifted,
        "external_source_strictly_before_signal_date": external_asof,
        "feature_registry_excludes_next_open": no_open_feature,
        "walk_forward_training_precedes_test_year": training_precedes_test,
        "walk_forward_score_year_matches_test_year": score_year_matches_test,
    }


def _feature_stability(
    selection: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    ranked = selection.copy()
    ranked["selection_rank"] = ranked.groupby("test_year").cumcount() + 1
    years = sorted(ranked["test_year"].unique())
    total_years = len(years)

    feature_rows = []
    for feature, group in ranked.groupby("feature"):
        signs = np.sign(group["direction"].astype(float))
        dominant_sign_share = float(signs.value_counts(normalize=True).iloc[0])
        feature_rows.append(
            {
                "feature": feature,
                "group": group["group"].iloc[0],
                "scope": group["validation_scope"].iloc[0],
                "selection_count": len(group),
                "year_coverage": len(group) / total_years,
                "average_rank": group["selection_rank"].mean(),
                "best_rank": group["selection_rank"].min(),
                "worst_rank": group["selection_rank"].max(),
                "direction_consistency": dominant_sign_share,
                "selected_years": ", ".join(
                    str(year) for year in sorted(group["test_year"])
                ),
            }
        )
    feature_summary = pd.DataFrame(feature_rows).sort_values(
        ["selection_count", "average_rank"],
        ascending=[False, True],
    )

    annual_rows = []
    prior_features: set[str] | None = None
    for year, group in ranked.groupby("test_year", sort=True):
        current = set(group["feature"])
        jaccard = (
            len(prior_features & current) / len(prior_features | current)
            if prior_features is not None and prior_features | current
            else np.nan
        )
        annual_rows.append(
            {
                "test_year": year,
                "selected_count": len(group),
                "cross_sectional_count": int(
                    group["validation_scope"].eq("cross_sectional").sum()
                ),
                "time_series_count": int(
                    group["validation_scope"].eq("time_series").sum()
                ),
                "prior_year_jaccard": jaccard,
                "new_vs_prior": (
                    len(current - prior_features)
                    if prior_features is not None
                    else np.nan
                ),
                "dropped_vs_prior": (
                    len(prior_features - current)
                    if prior_features is not None
                    else np.nan
                ),
            }
        )
        prior_features = current
    annual_stability = pd.DataFrame(annual_rows)

    annual_lists = (
        ranked.sort_values(["test_year", "selection_rank"])
        .groupby("test_year", as_index=False)
        .agg(
            training_period=(
                "training_start",
                lambda values: str(values.iloc[0]),
            ),
            training_end=("training_end", "first"),
            selected_features=(
                "feature",
                lambda values: ", ".join(values),
            ),
        )
    )
    annual_lists["training_period"] = (
        annual_lists["training_period"]
        + " ~ "
        + annual_lists["training_end"].astype(str)
    )
    annual_lists = annual_lists.drop(columns=["training_end"])
    return feature_summary, annual_stability, annual_lists


def main() -> None:
    config = json.loads((RESULTS_DIR / "config.json").read_text(encoding="utf-8"))
    initial_balance = float(config["initial_balance"])
    data_dir = Path(config["data_dir"])

    comparison = pd.read_csv(RESULTS_DIR / "strategy_comparison.csv")
    selection = pd.read_csv(
        RESULTS_DIR / "walk_forward_selection.csv",
        parse_dates=["training_last_signal_date"],
    )
    registry = pd.read_csv(RESULTS_DIR / "feature_registry.csv")
    database = pd.read_parquet(RESULTS_DIR / "feature_database.parquet")
    walk_scores = pd.read_parquet(RESULTS_DIR / "walk_forward_scores.parquet")
    database["date"] = pd.to_datetime(database["date"])
    walk_scores["date"] = pd.to_datetime(walk_scores["date"])

    case_artifacts = {
        case: _read_case(case)
        for case in (ENSEMBLE_CASE, BASELINE_CASE)
    }

    performance_rows = []
    yearly_rows = []
    metric_consistency = True
    for case, (equity, trades, _) in case_artifacts.items():
        summary, yearly = _recompute_performance(
            case,
            equity,
            trades,
            initial_balance,
        )
        stored = comparison.set_index("case").loc[case]
        metric_consistency &= all(
            np.isclose(float(summary[metric]), float(stored[metric]))
            for metric in (
                "cagr",
                "max_drawdown",
                "sharpe",
                "profit_factor",
                "win_rate",
                "trade_count",
            )
        )
        performance_rows.append(
            {
                "strategy": (
                    "Walk-forward Feature Ensemble"
                    if case == ENSEMBLE_CASE
                    else "기존 Hybrid"
                ),
                "case": case,
                "period": (
                    f"{equity['date'].min().date()} ~ "
                    f"{equity['date'].max().date()}"
                ),
                "CAGR": _percent(summary["cagr"]),
                "MDD": _percent(summary["max_drawdown"]),
                "Sharpe": f"{float(summary['sharpe']):.3f}",
                "PF": f"{float(summary['profit_factor']):.3f}",
                "Win Rate": _percent(summary["win_rate"]),
                "Trades": int(summary["trade_count"]),
            }
        )
        yearly_rows.append(yearly)
    performance = pd.DataFrame(performance_rows)
    yearly = pd.concat(yearly_rows, ignore_index=True)
    yearly["year_return"] = yearly["year_return"].map(_percent)
    yearly["max_drawdown"] = yearly["max_drawdown"].map(_percent)
    yearly["profit"] = yearly["profit"].map(lambda value: f"{value:,.0f}")
    yearly["start_equity"] = yearly["start_equity"].map(
        lambda value: f"{value:,.0f}"
    )
    yearly["end_equity"] = yearly["end_equity"].map(
        lambda value: f"{value:,.0f}"
    )
    yearly = yearly.rename(
        columns={
            "year_return": "return",
            "max_drawdown": "MDD",
            "profit": "profit(KRW)",
            "start_equity": "start_equity(KRW)",
            "end_equity": "end_equity(KRW)",
        }
    )

    feature_summary, annual_stability, annual_lists = _feature_stability(
        selection
    )
    feature_display = feature_summary.copy()
    feature_display["year_coverage"] = feature_display["year_coverage"].map(
        _percent
    )
    feature_display["average_rank"] = feature_display["average_rank"].map(
        lambda value: f"{value:.2f}"
    )
    feature_display["direction_consistency"] = feature_display[
        "direction_consistency"
    ].map(_percent)
    annual_stability_display = annual_stability.copy()
    annual_stability_display["prior_year_jaccard"] = annual_stability_display[
        "prior_year_jaccard"
    ].map(lambda value: "" if pd.isna(value) else f"{value:.2%}")

    open_checks, open_detail = _verify_open_prices(case_artifacts, data_dir)
    lookahead_checks = _verify_lookahead(
        database,
        registry,
        walk_scores,
        selection,
    )

    fee_rate = float(config["fee_rate"])
    tax_rate = float(config["transaction_tax_rate"])
    slippage_rate = float(config["slippage_rate"])
    costs_exact = bool(
        np.isclose(fee_rate, EXPECTED_FEE_RATE)
        and np.isclose(tax_rate, EXPECTED_TAX_RATE)
        and np.isclose(slippage_rate, EXPECTED_SLIPPAGE_RATE)
    )
    sell_cost_rate = fee_rate + tax_rate + slippage_rate
    trade_cost_formula_valid = True
    for _, trades, _ in case_artifacts.values():
        expected_exit = (
            trades["shares"]
            * trades["exit_price"]
            * (1.0 - sell_cost_rate)
        )
        trade_cost_formula_valid &= bool(
            np.allclose(expected_exit, trades["exit_value"])
        )

    oos_dates_identical = bool(
        all(
            equity["date"].min() == OOS_START
            for equity, _, _ in case_artifacts.values()
        )
        and len(
            {
                (equity["date"].min(), equity["date"].max())
                for equity, _, _ in case_artifacts.values()
            }
        )
        == 1
    )
    checks = {
        "frozen_metrics_match_saved_results": metric_consistency,
        "identical_oos_period_2021_01_04_to_latest": oos_dates_identical,
        "exact_requested_cost_parameters": costs_exact,
        "sell_cost_formula_matches_all_trades": trade_cost_formula_valid,
        **open_checks,
        **lookahead_checks,
    }
    all_checks_pass = all(checks.values())

    average_jaccard = annual_stability["prior_year_jaccard"].dropna().mean()
    persistent = feature_summary[
        feature_summary["selection_count"] >= max(2, len(annual_stability) // 2)
    ]
    hashes = pd.DataFrame(
        [
            {
                "artifact": path.relative_to(REPOSITORY_DIR).as_posix(),
                "sha256": _sha256(path),
            }
            for path in (
                PROJECT_DIR / "feature_research" / "config.py",
                PROJECT_DIR / "feature_research" / "validation.py",
                PROJECT_DIR / "feature_research" / "walk_forward.py",
                PROJECT_DIR / "feature_research" / "backtest.py",
                RESULTS_DIR / "walk_forward_selection.csv",
            )
        ]
    )
    check_table = pd.DataFrame(
        [{"validation": name, "passed": value} for name, value in checks.items()]
    )

    report_lines = [
        "# Frozen Walk-forward Feature Ensemble 최종 검증 보고서",
        "",
        "## 검증 원칙",
        "",
        "- Feature 구성, 선정 기준, 동일가중 방식, Walk-forward 로직을 변경하지 않음",
        "- 성과 개선이나 추가 파라미터 최적화를 수행하지 않음",
        "- 저장된 거래·자산곡선·Feature 선정 산출물을 독립적으로 재계산 및 대조",
        f"- 전체 검증 통과: **{all_checks_pass}**",
        "",
        "## 1. 동일 OOS 조건 성과 비교",
        "",
        _markdown(performance),
        "",
        "두 전략은 동일하게 2021-01-04부터 데이터 최신일까지 비교했다.",
        "",
        "## 2. 실제 거래 비용",
        "",
        f"- 수수료 + 유관기관비용: {_cost_percent(fee_rate)}",
        f"- 거래세: {_cost_percent(tax_rate)}",
        f"- 슬리피지: {_cost_percent(slippage_rate)}",
        f"- 매수 적용 비용률: {_cost_percent(fee_rate + slippage_rate)}",
        f"- 매도 적용 비용률: {_cost_percent(sell_cost_rate)}",
        f"- 요청 비용과 정확히 일치: **{costs_exact}**",
        f"- 전체 거래의 매도 순수령액 공식 일치: **{trade_cost_formula_valid}**",
        "",
        "## 3. 연도별 수익률·MDD·손익",
        "",
        _markdown(
            yearly[
                [
                    "case",
                    "year",
                    "return",
                    "MDD",
                    "profit(KRW)",
                    "start_equity(KRW)",
                    "end_equity(KRW)",
                ]
            ]
        ),
        "",
        "## 4. Walk-forward 기간별 선택 Feature",
        "",
        _markdown(annual_lists),
        "",
        "## 5. Feature별 선택 횟수와 선택 순위",
        "",
        _markdown(feature_display),
        "",
        "선택 순위는 각 연도 학습 구간에서 계산된 Feature importance 내림차순 순위다.",
        "",
        "## 6. 연도별 Feature 선택 안정성",
        "",
        _markdown(annual_stability_display),
        "",
        f"- 전년 대비 평균 Jaccard 유사도: {average_jaccard:.2%}",
        f"- 전체 {len(annual_stability)}개 OOS 연도 중 절반 이상 선택된 Feature: "
        + (
            ", ".join(persistent["feature"].tolist())
            if not persistent.empty
            else "없음"
        ),
        "- Jaccard가 낮거나 신규/제외 Feature 수가 크면 연도별 선정 구성이 민감하다는 뜻이다.",
        "- 방향 일관성은 해당 Feature가 선택된 연도들에서 IC 방향 부호가 같았던 비율이다.",
        "",
        "## 7. 실제 Open 체결가 검증",
        "",
        _markdown(open_detail),
        "",
        "- 모든 진입가는 원본 OHLCV의 해당 거래일 Open과 직접 대조했다.",
        "- 리밸런싱 청산은 원본 Open과 대조했다. 손절·시장필터 청산은 전략 정의상 "
        "일봉 Close 청산이므로 Open 검증 대상이 아니다.",
        "",
        "## 8. Look-ahead bias 및 재현성 검증",
        "",
        _markdown(check_table),
        "",
        "외부 데이터는 한국 신호일보다 엄격히 이전에 확정된 값만 허용하고, "
        "연도 Y의 Feature는 Y-1까지의 학습 데이터로만 선정했는지 확인했다.",
        "",
        "## 9. 동결 아티팩트 해시",
        "",
        _markdown(hashes),
        "",
        "이 해시는 이후 전략 로직이나 Feature 선정 산출물 변경 여부를 확인하기 위한 기준값이다.",
        "",
        "## 최종 판단",
        "",
        (
            "요청한 비용·OOS 기간·Open 체결·Look-ahead 검증이 모두 통과했다. "
            "이번 결과는 추가 최적화 없이 기존 동결 전략 산출물을 검증한 결과다."
            if all_checks_pass
            else "하나 이상의 검증이 실패했다. 실패 항목을 해결하기 전에는 현재 OOS "
            "성과를 신뢰 가능한 최종 결과로 간주하면 안 된다."
        ),
    ]
    output_path = RESULTS_DIR / "final_validation_report.md"
    output_path.write_text("\n".join(report_lines), encoding="utf-8")
    print(_markdown(performance))
    print()
    print(_markdown(check_table))
    print(f"\n보고서: {output_path}")
    if not all_checks_pass:
        raise AssertionError(f"최종 검증 실패: {checks}")


if __name__ == "__main__":
    main()
