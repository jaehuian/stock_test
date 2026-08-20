"""FeatureResearch Markdown 최종 보고서."""

from __future__ import annotations

from pathlib import Path

import pandas as pd


def _percent(value: object) -> str:
    return f"{float(value):.2%}"


def _markdown(data: pd.DataFrame) -> str:
    if data.empty:
        return "선정 결과 없음"
    columns = [str(column) for column in data.columns]
    rows = [
        "| " + " | ".join(columns) + " |",
        "| " + " | ".join("---" for _ in columns) + " |",
    ]
    for values in data.itertuples(index=False, name=None):
        rows.append("| " + " | ".join(str(value) for value in values) + " |")
    return "\n".join(rows)


def build_report(
    output_path: Path,
    validation: pd.DataFrame,
    selected_features: list[str],
    walk_forward_selection: pd.DataFrame,
    strategy_results: pd.DataFrame,
    quality: pd.DataFrame,
    checks: dict[str, object],
) -> None:
    top_features = validation.head(20)[
        [
            "rank",
            "feature",
            "group",
            "validation_scope",
            "ic",
            "pearson",
            "mutual_information",
            "quantile_spread",
            "hit_rate",
            "hit_improvement",
            "sign_stability",
            "feature_importance",
            "passes_thresholds",
        ]
    ].copy()
    for column in (
        "ic",
        "pearson",
        "quantile_spread",
        "hit_rate",
        "hit_improvement",
        "sign_stability",
    ):
        top_features[column] = top_features[column].map(_percent)
    for column in ("mutual_information", "feature_importance"):
        top_features[column] = top_features[column].map(
            lambda value: f"{float(value):.4f}"
        )

    strategies = strategy_results.copy()

    def format_strategy_table(source: pd.DataFrame) -> pd.DataFrame:
        if source.empty:
            return pd.DataFrame()
        table = source[
            [
                "case",
                "description",
                "evaluation_scope",
                "cagr",
                "max_drawdown",
                "sharpe",
                "profit_factor",
                "win_rate",
                "trade_count",
                "avg_holding_days",
                "final_equity",
                "robustness_score",
                "meets_all_targets",
            ]
        ].copy()
        for column in ("cagr", "max_drawdown", "win_rate"):
            table[column] = table[column].map(_percent)
        for column in (
            "sharpe",
            "profit_factor",
            "avg_holding_days",
            "robustness_score",
        ):
            table[column] = table[column].map(
                lambda value: f"{float(value):.2f}"
            )
        table["final_equity"] = table["final_equity"].map(
            lambda value: f"{float(value):,.0f}"
        )
        return table

    final_strategies = strategies[
        strategies["eligible_for_final_selection"]
    ].sort_values(["robustness_score", "cagr"], ascending=False)
    exploratory_strategies = strategies[
        ~strategies["eligible_for_final_selection"]
    ].sort_values(["robustness_score", "cagr"], ascending=False)
    final_strategy_table = format_strategy_table(final_strategies)
    exploratory_strategy_table = format_strategy_table(exploratory_strategies)

    yearly_selection = (
        walk_forward_selection.groupby("test_year")["feature"]
        .apply(lambda values: ", ".join(values))
        .reset_index(name="selected_features")
        if not walk_forward_selection.empty
        else pd.DataFrame()
    )
    failed_sources = quality[quality["status"] != "ok"][
        ["source", "status", "message"]
    ]

    winner_text = "비교 가능한 전략 없음"
    if not final_strategies.empty:
        winner = final_strategies.iloc[0]
        winner_text = (
            f"`{winner['case']}`: CAGR {_percent(winner['cagr'])}, "
            f"MDD {_percent(winner['max_drawdown'])}, "
            f"Sharpe {float(winner['sharpe']):.2f}, "
            f"PF {float(winner['profit_factor']):.2f}, "
            f"전체 목표 충족 {bool(winner['meets_all_targets'])}"
        )

    lines = [
        "# FeatureResearch 최종 보고서",
        "",
        "## 연구 원칙",
        "",
        "- T일 장 종료 시점까지 확정된 Feature만 사용",
        "- 주 타깃: 다음 거래일 Open→Close",
        "- 보조 타깃: Close→다음 Close",
        "- 단독 검증 통과 Feature만 조합",
        "- 연도 Y 전략은 Y-1까지의 데이터로 Feature 재선정",
        "- 모든 전략 체결은 다음 거래일 Open",
        "",
        "## Feature 단독 검증 상위 20개",
        "",
        _markdown(top_features),
        "",
        "선정 기준: |IC|≥2%, 연도별 동일 부호 60%+, 상위 20% Hit 개선 2%p+.",
        "",
        "## 전체기간 기준 선정 Feature",
        "",
        ", ".join(selected_features) if selected_features else "기준 통과 Feature 없음",
        "",
        "## 연도별 Walk-forward 선정",
        "",
        _markdown(yearly_selection),
        "",
        "## 다음 거래일 시가 최종 비교 (Walk-forward/OOS)",
        "",
        _markdown(final_strategy_table),
        "",
        f"최종 비교 1위: {winner_text}",
        "",
        "목표는 CAGR 15% 이상, MDD 25% 이하, Sharpe 1.0 이상이다. "
        "반올림 표시와 무관하게 원시 수치로 판정했다.",
        "",
        "## 전체기간 단독 Feature 탐색 (In-sample, 최종 선정 제외)",
        "",
        _markdown(exploratory_strategy_table),
        "",
        "단독 Feature 결과는 Feature의 경제적 가능성을 확인하는 탐색용이며, "
        "동일 기간 선정·백테스트 결과이므로 최종 승자 선정에 사용하지 않았다.",
        "",
        "종합점수는 CAGR·Sharpe·낮은 MDD·PF 백분위를 동일가중했다. "
        "Feature 선정과 전략 비교에는 종가 체결 결과를 사용하지 않았다.",
        "",
        "## 외부 데이터 품질",
        "",
        _markdown(failed_sources),
        "",
        "## 미래정보·체결 검증",
        "",
    ]
    lines.extend(f"- {key}: {value}" for key, value in checks.items())
    output_path.write_text("\n".join(lines), encoding="utf-8")
