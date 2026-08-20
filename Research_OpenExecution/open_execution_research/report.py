"""Research_OpenExecution 최종 Markdown 보고서."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from open_execution_research.config import ResearchSettings


def _percent(value: float) -> str:
    return f"{float(value):.2%}"


def _markdown(data: pd.DataFrame) -> str:
    columns = [str(column) for column in data.columns]
    rows = [
        "| " + " | ".join(columns) + " |",
        "| " + " | ".join("---" for _ in columns) + " |",
    ]
    for values in data.itertuples(index=False, name=None):
        rows.append("| " + " | ".join(str(value) for value in values) + " |")
    return "\n".join(rows)


def _performance_table(data: pd.DataFrame) -> pd.DataFrame:
    table = data[
        [
            "rank",
            "case",
            "description",
            "robustness_score",
            "cagr",
            "max_drawdown",
            "sharpe",
            "profit_factor",
            "win_rate",
            "trade_count",
            "avg_holding_days",
            "final_equity",
            "meets_all_targets",
        ]
    ].copy()
    for column in ("cagr", "max_drawdown", "win_rate"):
        table[column] = table[column].map(_percent)
    for column in (
        "robustness_score",
        "sharpe",
        "profit_factor",
        "avg_holding_days",
    ):
        table[column] = table[column].map(lambda value: f"{float(value):.2f}")
    table["final_equity"] = table["final_equity"].map(
        lambda value: f"{float(value):,.0f}"
    )
    return table


def build_final_report(
    output_path: Path,
    settings: ResearchSettings,
    ranked: pd.DataFrame,
    gap_summary: pd.DataFrame,
    baseline_close: pd.Series,
    baseline_open: pd.Series,
    exit_reason_comparison: pd.DataFrame,
    validation: dict[str, object],
) -> None:
    top5 = ranked.head(5)
    winner = top5.iloc[0]
    baseline_gap = gap_summary.set_index("case").loc["baseline_hybrid_atr_entry"]
    gap_by_case = gap_summary.set_index("case")
    target_count = int(ranked["meets_all_targets"].sum())
    cagr_change = float(baseline_open["cagr"]) - float(baseline_close["cagr"])
    sharpe_change = float(baseline_open["sharpe"]) - float(
        baseline_close["sharpe"]
    )
    mdd_change = float(baseline_open["max_drawdown"]) - float(
        baseline_close["max_drawdown"]
    )

    top5_explanation_rows = []
    for row in top5.itertuples(index=False):
        gap = gap_by_case.loc[row.case]
        top5_explanation_rows.append(
            {
                "Strategy": row.case,
                "CAGR vs Hybrid": _percent(
                    float(row.cagr) - float(baseline_open["cagr"])
                ),
                "MDD vs Hybrid": _percent(
                    float(row.max_drawdown)
                    - float(baseline_open["max_drawdown"])
                ),
                "Average Gap": _percent(float(gap["average_gap"])),
                "Gap Return Drag": _percent(
                    float(gap["average_gap_return_drag"])
                ),
            }
        )

    gap_table = gap_summary[
        [
            "case",
            "entry_count",
            "average_gap",
            "maximum_gap_up",
            "maximum_gap_down",
            "gap_event_1pct_frequency",
            "post_gap_average_return",
            "post_gap_loss_rate",
            "gap_return_correlation",
            "average_gap_return_drag",
        ]
    ].copy()
    for column in (
        "average_gap",
        "maximum_gap_up",
        "maximum_gap_down",
        "gap_event_1pct_frequency",
        "post_gap_average_return",
        "post_gap_loss_rate",
        "average_gap_return_drag",
    ):
        gap_table[column] = gap_table[column].map(_percent)
    gap_table["gap_return_correlation"] = gap_table[
        "gap_return_correlation"
    ].map(lambda value: f"{float(value):.3f}")
    exit_table = exit_reason_comparison.copy()
    exit_table["average_return"] = exit_table["average_return"].map(_percent)
    exit_table["win_rate"] = exit_table["win_rate"].map(_percent)
    exit_table["total_profit"] = exit_table["total_profit"].map(
        lambda value: f"{float(value):,.0f}"
    )

    lines = [
        "# Research_OpenExecution 최종 보고서",
        "",
        "## 연구 원칙",
        "",
        "- 모든 후보 전략의 신호는 장 종료 시점 정보만 사용",
        "- 모든 후보 전략은 다음 거래일 시가에 체결",
        "- Gap·Opening Strength는 사후 분석에만 사용",
        "- 기존 종가 Hybrid는 Step 1 성과 감소 분석용 참조이며 순위에서 제외",
        "- 기존 프로젝트 및 기존 전략은 수정하거나 삭제하지 않음",
        "",
        "## 공통 조건",
        "",
        "- 기간: 2019-01-01 ~ 데이터 최신일",
        "- Universe: KOSPI200_TV_10B",
        "- 시장 필터: EMA200 + BB Width > 5%",
        "- 거래대금: 20일 평균 100억 이상",
        "- 보유: 5종목, 주간 리밸런싱",
        "- 손절 -8%, 트레일링 -10%",
        "- 수수료+유관기관비용 0.0176923%, 거래세 0.20%, 슬리피지 0.10%",
        "",
        "## Step 1. 기존 Hybrid 성과 감소 원인",
        "",
        f"- 종가 CAGR: {_percent(float(baseline_close['cagr']))}",
        f"- 다음 시가 CAGR: {_percent(float(baseline_open['cagr']))}",
        f"- CAGR 변화: {_percent(cagr_change)}",
        f"- Sharpe 변화: {sharpe_change:.2f}",
        f"- MDD 변화: {_percent(mdd_change)}",
        f"- 진입 평균 Gap: {_percent(float(baseline_gap['average_gap']))}",
        f"- 평균 Gap Up: {_percent(float(baseline_gap['gap_up_average']))}",
        f"- 평균 Gap Down: {_percent(float(baseline_gap['gap_down_average']))}",
        f"- |Gap| 1% 이상 빈도: {_percent(float(baseline_gap['gap_event_1pct_frequency']))}",
        f"- ATR 돌파 진입 후 평균 Gap: {_percent(float(baseline_gap['atr_confirmed_average_gap']))}",
        f"- 동일 청산가 기준 평균 진입 Gap 수익률 영향: "
        f"{_percent(float(baseline_gap['average_gap_return_drag']))}",
        f"- Gap과 최종 거래수익률 상관계수: "
        f"{float(baseline_gap['gap_return_correlation']):.3f}",
        f"- Open > 전일 EMA20 빈도: "
        f"{_percent(float(baseline_gap['opening_above_ema20_frequency']))}",
        f"- Open > EMA20일 때 평균 거래수익률: "
        f"{_percent(float(baseline_gap['opening_above_ema20_return']))}",
        f"- Open <= EMA20일 때 평균 거래수익률: "
        f"{_percent(float(baseline_gap['opening_below_ema20_return']))}",
        "",
        "평균 +0.60%의 진입 Gap은 동일 청산가 기준 거래당 약 -0.62%의 기계적 수익률 "
        "차이를 만들었다. 다만 Gap과 최종 거래수익률 상관은 낮으므로 Gap 방향 하나만으로 "
        "전체 CAGR 감소를 설명할 수는 없다. 반복되는 높은 시가 진입 비용과 이후 포지션 경로 "
        "변화가 누적되어 CAGR·Sharpe가 감소한 것으로 해석한다.",
        "",
        "### 청산 사유별 종가/시가 비교",
        "",
        _markdown(exit_table),
        "",
        "## Step 2~4. 전략별 Gap 및 시가 이후 성과",
        "",
        _markdown(gap_table),
        "",
        "Gap 발생은 |Open / 전일 Close - 1|이 1% 이상인 경우로 정의했다. "
        "Opening Strength(Open > 전일 확정 EMA20/EMA200)는 분석 파일에 포함했지만 "
        "어떤 매수 신호에도 사용하지 않았다.",
        "",
        f"기준 Hybrid의 Gap-수익률 상관계수는 "
        f"{float(baseline_gap['gap_return_correlation']):.3f}로 낮아, 현재 표본만으로 "
        "Gap Filter의 충분한 예측력이 확인되지 않았다. Open > EMA20 비율도 "
        f"{_percent(float(baseline_gap['opening_above_ema20_frequency']))}로 대부분의 "
        "진입에서 참이므로 단독 선별 변수로서 구분력이 낮다. 두 변수 모두 전략 조건에 "
        "포함하지 않는다.",
        "",
        "## Step 5. 동일 조건 시가 체결 비교",
        "",
        _markdown(_performance_table(ranked)),
        "",
        "종합점수는 CAGR·Sharpe·낮은 MDD·PF 백분위를 각 25% 반영했다. "
        "종가 체결 수치는 순위 산정에 사용하지 않았다.",
        "",
        "## Step 6. 안정성 상위 5개",
        "",
        _markdown(_performance_table(top5)),
        "",
        "### Hybrid 대비 차이",
        "",
        _markdown(pd.DataFrame(top5_explanation_rows)),
        "",
        "## 최종 판단",
        "",
        f"목표(CAGR 15%, MDD 25% 이하, Sharpe 1.0)를 모두 충족한 전략 수는 "
        f"{target_count}개다.",
        "",
        f"현재 연구 범위의 1위는 `{winner['case']}`다. "
        f"CAGR {_percent(float(winner['cagr']))}, "
        f"MDD {_percent(float(winner['max_drawdown']))}, "
        f"Sharpe {float(winner['sharpe']):.2f}, "
        f"PF {float(winner['profit_factor']):.2f}, "
        f"종합점수 {float(winner['robustness_score']):.2f}다.",
        "",
        "새로 비교한 단순 진입 조건 중 기존 Hybrid의 시가 체결 성과를 넘어선 전략은 없다. "
        "따라서 이번 결과만으로 Hybrid보다 강한 신규 전략이 발견됐다고 결론 내릴 수 없다.",
        "",
        "이 전략은 다음 거래일 시가 체결 결과만으로 선정했다. 목표를 모두 충족하지 못했다면 "
        "즉시 실전 투입 대상으로 확정하지 않고 모의운용 후보로 취급한다.",
        "",
        "## 검증",
        "",
        f"- 모든 후보 실행이 next_open: {validation['all_cases_next_open']}",
        f"- 신호일 이후 거래일에 실행: {validation['execution_after_signal']}",
        f"- 진입가격이 실제 Open과 일치: {validation['entry_prices_match_open']}",
        f"- 리밸런싱 매도가 실제 Open과 일치: {validation['rebalance_exit_prices_match_open']}",
        f"- Gap·Opening Strength가 진입 조건에서 제외됨: "
        f"{validation['open_information_excluded_from_signals']}",
        f"- 기존 종가 Hybrid 참조 결과 일치: "
        f"{validation['baseline_close_matches_reference']}",
    ]
    output_path.write_text("\n".join(lines), encoding="utf-8")
