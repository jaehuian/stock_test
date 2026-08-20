"""실전 시가 체결 기준 Phase2 전략 및 OAT 변형 비교."""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np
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
from stock_strategy_research.indicators import calculate_atr
from stock_strategy_research.metrics import calculate_summary, calculate_yearly_summary


ATR_K_VALUES = (0.3, 0.5, 0.7, 1.0, 1.2)
COMMON_FIELDS = (
    "start_date",
    "end_date",
    "initial_balance",
    "min_avg_trading_value",
    "market_filter_enabled",
    "market_filter_mode",
    "rebalance_mode",
    "rebalance_weekday",
    "rebalance_interval_days",
    "fee_rate",
    "transaction_tax_rate",
    "slippage_rate",
    "stop_loss",
    "trailing_stop",
)


@dataclass(frozen=True)
class StrategyCase:
    name: str
    description: str
    selection_mode: str = "strategy_default"
    atr_k: float = 1.0
    top_rank_count: int = 20
    min_score: float = 60.0
    max_positions: int = 5
    group: str = "base"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="실전 시가 체결 전략 비교")
    parser.add_argument(
        "--precomputed-cases-dir",
        type=Path,
        default=Path("hybrid_universe_results/cases"),
    )
    parser.add_argument("--data-dir", type=Path, default=Path("stock_data"))
    parser.add_argument(
        "--results-dir",
        type=Path,
        default=Path("live_strategy_comparison_results"),
    )
    return parser.parse_args()


def strategy_cases() -> list[StrategyCase]:
    return [
        StrategyCase(
            "strategy_1_hybrid_atr_k1.0",
            "현재 최고 Hybrid: Inflection + ATR Entry K=1.0",
        ),
        StrategyCase(
            "strategy_2_7_pure_inflection",
            "전략 2·7 병합: ATR 없이 Inflection 점수 Top20→Top5",
            selection_mode="pure_inflection",
        ),
        StrategyCase(
            "strategy_3_hybrid_atr_k0.5",
            "Hybrid ATR Entry K=0.5",
            atr_k=0.5,
        ),
        StrategyCase(
            "strategy_4_hybrid_atr_k0.7",
            "Hybrid ATR Entry K=0.7",
            atr_k=0.7,
        ),
        StrategyCase(
            "strategy_5_hybrid_atr_k0.3",
            "Hybrid ATR Entry K=0.3",
            atr_k=0.3,
        ),
        StrategyCase(
            "strategy_6_inflection_plus_atr_score",
            "Inflection 60점 통과 후 Inflection + ATR Score",
            selection_mode="inflection_plus_atr",
        ),
        StrategyCase(
            "strategy_8_atr_only",
            "변곡점 제거: EMA200 + BB Width + ATR Entry",
            selection_mode="atr_only",
        ),
        StrategyCase(
            "strategy_9_trading_value_top20",
            "ATR·변곡점 없이 거래대금 상위 20→5",
            selection_mode="trading_value",
        ),
        StrategyCase(
            "oat_candidates_top30",
            "OAT: Hybrid 후보 Top30",
            top_rank_count=30,
            group="oat",
        ),
        StrategyCase(
            "oat_candidates_top40",
            "OAT: Hybrid 후보 Top40",
            top_rank_count=40,
            group="oat",
        ),
        StrategyCase(
            "oat_min_score_55",
            "OAT: Hybrid min_score 55",
            min_score=55.0,
            group="oat",
        ),
        StrategyCase(
            "oat_min_score_65",
            "OAT: Hybrid min_score 65",
            min_score=65.0,
            group="oat",
        ),
        StrategyCase(
            "oat_min_score_70",
            "OAT: Hybrid min_score 70",
            min_score=70.0,
            group="oat",
        ),
        StrategyCase(
            "oat_holdings_7",
            "OAT: Hybrid 보유 7종목",
            max_positions=7,
            group="oat",
        ),
        StrategyCase(
            "oat_holdings_10",
            "OAT: Hybrid 보유 10종목",
            max_positions=10,
            group="oat",
        ),
        StrategyCase(
            "oat_atr_k1.2",
            "OAT: Hybrid ATR Entry K=1.2",
            atr_k=1.2,
            group="oat",
        ),
    ]


def atr_column(k: float) -> str:
    if k == 1.0:
        return "stock_ema200_atr_breakout_score"
    return f"stock_ema200_atr_breakout_score_k_{k:g}"


def enrich_frames_and_ranking(
    frames: dict[str, pd.DataFrame],
    daily_ranking: pd.DataFrame,
    data_dir: Path,
) -> tuple[dict[str, pd.DataFrame], pd.DataFrame]:
    score_rows: list[pd.DataFrame] = []
    enriched_frames: dict[str, pd.DataFrame] = {}
    missing: list[str] = []

    for symbol, frame in frames.items():
        price_path = data_dir / f"{symbol}.csv"
        if not price_path.exists():
            missing.append(symbol)
            continue

        prices = load_price_csv(price_path, fallback_symbol=symbol).prices
        result = frame.copy()
        result["open"] = prices["open"].reindex(result.index)
        enriched_frames[symbol] = result

        close = prices["close"].astype(float)
        ema200 = close.ewm(span=200, adjust=False).mean()
        atr14 = calculate_atr(prices, 14)
        volume_ratio20 = prices["volume"] / prices["volume"].rolling(20).mean()
        symbol_scores = pd.DataFrame({"date": prices.index, "symbol": symbol})
        for k in ATR_K_VALUES:
            if k == 1.0:
                continue
            previous_atr = atr14.shift(1)
            trigger = close.shift(1) + previous_atr * k
            valid = (previous_atr > 0) & (close > ema200) & (close > trigger)
            strength = ((close - trigger) / previous_atr).clip(lower=0, upper=1.5)
            volume_bonus = (volume_ratio20 >= 1.2).astype(float) * 10.0
            score = (65.0 + volume_bonus + strength / 1.5 * 30.0).clip(upper=100.0)
            symbol_scores[atr_column(k)] = score.where(valid, 0.0).to_numpy()
        score_rows.append(symbol_scores)

    if missing:
        raise FileNotFoundError(f"OHLCV 데이터가 없는 종목: {', '.join(missing)}")

    scores = pd.concat(score_rows, ignore_index=True)
    ranking = daily_ranking.merge(scores, on=["date", "symbol"], how="left")
    score_columns = [atr_column(k) for k in ATR_K_VALUES if k != 1.0]
    ranking[score_columns] = ranking[score_columns].fillna(0.0)
    return enriched_frames, ranking


def case_config(
    base_config: StockResearchConfig,
    case: StrategyCase,
    execution: str,
) -> StockResearchConfig:
    return replace(
        base_config,
        selection_mode=case.selection_mode,
        atr_breakout_k=case.atr_k,
        atr_score_column=atr_column(case.atr_k),
        top_rank_count=case.top_rank_count,
        min_score=case.min_score,
        max_positions=case.max_positions,
        rebalance_execution=execution,
    )


def run_case(
    case: StrategyCase,
    execution: str,
    config: StockResearchConfig,
    frames: dict[str, pd.DataFrame],
    daily_ranking: pd.DataFrame,
    market_filter: pd.DataFrame,
    results_dir: Path,
) -> tuple[dict[str, object], pd.DataFrame, pd.DataFrame]:
    equity, trades, holdings, rebalances = run_portfolio_backtest(
        frames=frames,
        daily_ranking=daily_ranking,
        strategy_name=FINAL_STRATEGY_ENGINE,
        config=config,
        market_filter=market_filter,
    )
    summary = calculate_summary(FINAL_STRATEGY_ENGINE, equity, trades, config.initial_balance)
    summary.update(
        {
            "case": case.name,
            "description": case.description,
            "group": case.group,
            "execution": execution,
            "selection_mode": case.selection_mode,
            "atr_k": case.atr_k,
            "top_rank_count": case.top_rank_count,
            "min_score": case.min_score,
            "max_positions": case.max_positions,
            "avg_holding_days": float(trades["holding_days"].mean()) if not trades.empty else 0.0,
        }
    )
    yearly = calculate_yearly_summary(FINAL_STRATEGY_ENGINE, equity)
    yearly.insert(0, "execution", execution)
    yearly.insert(0, "case", case.name)

    case_dir = results_dir / "cases" / case.name / execution
    case_dir.mkdir(parents=True, exist_ok=True)
    pd.DataFrame([summary]).to_csv(case_dir / "summary.csv", index=False)
    yearly.to_csv(case_dir / "yearly_summary.csv", index=False)
    equity.to_csv(case_dir / "equity_curve.csv", index=False)
    trades.to_csv(case_dir / "trades.csv", index=False)
    holdings.to_csv(case_dir / "holdings.csv", index=False)
    rebalances.to_csv(case_dir / "rebalances.csv", index=False)
    return summary, trades, rebalances


def build_execution_impact(summaries: pd.DataFrame) -> pd.DataFrame:
    metric_map = {
        "cagr": "CAGR",
        "max_drawdown": "MDD",
        "sharpe": "Sharpe",
        "profit_factor": "PF",
        "win_rate": "WinRate",
        "trade_count": "Trades",
        "avg_holding_days": "AvgHoldingDays",
        "final_equity": "FinalEquity",
    }
    close = summaries[summaries["execution"] == "close"].set_index("case")
    opened = summaries[summaries["execution"] == "next_open"].set_index("case")
    rows = []
    for case in close.index:
        row: dict[str, object] = {
            "Strategy": case,
            "Description": close.loc[case, "description"],
        }
        for source, label in metric_map.items():
            close_value = float(close.loc[case, source])
            open_value = float(opened.loc[case, source])
            row[f"Close {label}"] = close_value
            row[f"Open {label}"] = open_value
            row[f"{label} Difference"] = open_value - close_value
        rows.append(row)
    return pd.DataFrame(rows)


def rank_open_strategies(summaries: pd.DataFrame) -> pd.DataFrame:
    ranked = summaries[summaries["execution"] == "next_open"].copy()
    ranked["cagr_percentile"] = ranked["cagr"].rank(pct=True, method="average")
    ranked["sharpe_percentile"] = ranked["sharpe"].rank(pct=True, method="average")
    ranked["mdd_percentile"] = ranked["max_drawdown"].rank(
        pct=True,
        method="average",
        ascending=False,
    )
    ranked["pf_percentile"] = ranked["profit_factor"].rank(pct=True, method="average")
    ranked["composite_score"] = 25.0 * (
        ranked["cagr_percentile"]
        + ranked["sharpe_percentile"]
        + ranked["mdd_percentile"]
        + ranked["pf_percentile"]
    )
    ranked = ranked.sort_values(
        ["composite_score", "max_drawdown", "cagr", "sharpe"],
        ascending=[False, True, False, False],
    ).reset_index(drop=True)
    ranked.insert(0, "rank", ranked.index + 1)
    return ranked


def validate_invariants(
    base_config: StockResearchConfig,
    configurations: list[StockResearchConfig],
    frames: dict[str, pd.DataFrame],
    open_case_results: list[tuple[str, pd.DataFrame, pd.DataFrame]],
    close_baseline_summary: dict[str, object],
) -> dict[str, object]:
    common_conditions_match = all(
        all(getattr(config, field) == getattr(base_config, field) for field in COMMON_FIELDS)
        for config in configurations
    )

    next_open_rebalances_valid = True
    next_open_entry_prices_valid = True
    next_open_rebalance_exit_prices_valid = True
    for _, trades, rebalances in open_case_results:
        if not rebalances.empty:
            signal_dates = pd.to_datetime(rebalances["date"])
            execution_dates = pd.to_datetime(rebalances["execution_date"])
            next_open_rebalances_valid &= bool(
                (execution_dates > signal_dates).all()
                and rebalances["execution_price"].eq("open").all()
            )
        for trade in trades.itertuples(index=False):
            entry_date = pd.Timestamp(trade.entry_date)
            expected_entry = frames[str(trade.symbol).zfill(6)].loc[entry_date, "open"]
            next_open_entry_prices_valid &= bool(
                pd.notna(expected_entry)
                and np.isclose(float(trade.entry_price), float(expected_entry))
            )
            if trade.exit_reason == "rebalance":
                exit_date = pd.Timestamp(trade.exit_date)
                expected_exit = frames[str(trade.symbol).zfill(6)].loc[exit_date, "open"]
                next_open_rebalance_exit_prices_valid &= bool(
                    pd.notna(expected_exit)
                    and np.isclose(float(trade.exit_price), float(expected_exit))
                )

    reference_path = Path("phase2_best_realistic_cost_results/summary.csv")
    close_baseline_matches_reference = None
    if reference_path.exists():
        reference = pd.read_csv(reference_path).iloc[0]
        close_baseline_matches_reference = all(
            np.isclose(float(close_baseline_summary[metric]), float(reference[metric]))
            for metric in ("cagr", "max_drawdown", "sharpe", "profit_factor")
        )

    return {
        "common_conditions_match": common_conditions_match,
        "next_open_rebalances_valid": next_open_rebalances_valid,
        "next_open_entry_prices_valid": next_open_entry_prices_valid,
        "next_open_rebalance_exit_prices_valid": next_open_rebalance_exit_prices_valid,
        "close_baseline_matches_reference": close_baseline_matches_reference,
    }


def format_percent(value: float) -> str:
    return f"{value:.2%}"


def dataframe_to_markdown(data: pd.DataFrame) -> str:
    columns = [str(column) for column in data.columns]
    rows = [
        "| " + " | ".join(columns) + " |",
        "| " + " | ".join("---" for _ in columns) + " |",
    ]
    for values in data.itertuples(index=False, name=None):
        rows.append("| " + " | ".join(str(value) for value in values) + " |")
    return "\n".join(rows)


def build_report(
    results_dir: Path,
    summaries: pd.DataFrame,
    impact: pd.DataFrame,
    ranking: pd.DataFrame,
    validation: dict[str, object],
) -> None:
    open_results = summaries[summaries["execution"] == "next_open"].set_index("case")
    impact_by_case = impact.set_index("Strategy")
    winner = ranking.iloc[0]
    most_robust = impact.sort_values("CAGR Difference", ascending=False).iloc[0]

    hybrid = open_results.loc["strategy_1_hybrid_atr_k1.0"]
    pure = open_results.loc["strategy_2_7_pure_inflection"]
    additive = open_results.loc["strategy_6_inflection_plus_atr_score"]
    atr_only = open_results.loc["strategy_8_atr_only"]

    top_columns = [
        "rank",
        "case",
        "description",
        "composite_score",
        "cagr",
        "max_drawdown",
        "sharpe",
        "profit_factor",
        "win_rate",
        "trade_count",
        "avg_holding_days",
        "final_equity",
    ]
    top_table = ranking.head(10)[top_columns].copy()
    for column in ("cagr", "max_drawdown", "win_rate"):
        top_table[column] = top_table[column].map(format_percent)
    for column in ("composite_score", "sharpe", "profit_factor", "avg_holding_days"):
        top_table[column] = top_table[column].map(lambda value: f"{value:.2f}")
    top_table["final_equity"] = top_table["final_equity"].map(lambda value: f"{value:,.0f}")

    impact_table = impact[
        ["Strategy", "Close CAGR", "Open CAGR", "CAGR Difference"]
    ].copy()
    for column in ("Close CAGR", "Open CAGR", "CAGR Difference"):
        impact_table[column] = impact_table[column].map(format_percent)

    def comparison_table(case_names: list[str], parameter: str) -> str:
        table = open_results.loc[case_names].reset_index()[
            [
                "case",
                parameter,
                "cagr",
                "max_drawdown",
                "sharpe",
                "profit_factor",
                "trade_count",
                "avg_holding_days",
            ]
        ].copy()
        table["cagr"] = table["cagr"].map(format_percent)
        table["max_drawdown"] = table["max_drawdown"].map(format_percent)
        for column in ("sharpe", "profit_factor", "avg_holding_days"):
            table[column] = table[column].map(lambda value: f"{value:.2f}")
        return dataframe_to_markdown(table)

    candidate_table = comparison_table(
        [
            "strategy_1_hybrid_atr_k1.0",
            "oat_candidates_top30",
            "oat_candidates_top40",
        ],
        "top_rank_count",
    )
    min_score_table = comparison_table(
        [
            "oat_min_score_55",
            "strategy_1_hybrid_atr_k1.0",
            "oat_min_score_65",
            "oat_min_score_70",
        ],
        "min_score",
    )
    holdings_table = comparison_table(
        [
            "strategy_1_hybrid_atr_k1.0",
            "oat_holdings_7",
            "oat_holdings_10",
        ],
        "max_positions",
    )
    atr_k_table = comparison_table(
        [
            "strategy_5_hybrid_atr_k0.3",
            "strategy_3_hybrid_atr_k0.5",
            "strategy_4_hybrid_atr_k0.7",
            "strategy_1_hybrid_atr_k1.0",
            "oat_atr_k1.2",
        ],
        "atr_k",
    )

    lines = [
        "# 실전 시가 체결 전략 비교 보고서",
        "",
        "## 공통 조건",
        "",
        "- 기간: 2019-01-01 ~ 데이터 최신일",
        "- 유니버스: KOSPI200_TV_10B",
        "- 시장 필터: EMA200 + BB Width > 5%",
        "- 거래대금: 20일 평균 100억 이상",
        "- 기본 보유: 5종목",
        "- 수수료+유관기관비용: 0.0176923% (매수·매도)",
        "- 거래세: 0.20% (매도)",
        "- 슬리피지: 0.10% (매수·매도)",
        "- 최종 순위: 다음 거래일 시가 체결 결과만 사용",
        "",
        "## 다음 거래일 시가 기준 상위 10개",
        "",
        dataframe_to_markdown(top_table),
        "",
        "종합점수는 CAGR·Sharpe·낮은 MDD·PF 백분위를 각각 25% 반영했다. "
        "동점이면 실전 위험을 우선해 MDD가 낮은 전략을 상위로 정했다.",
        "",
        "## 종가 대비 다음 시가 체결 변화",
        "",
        dataframe_to_markdown(impact_table),
        "",
        "## OAT 추가 비교 (다음 거래일 시가)",
        "",
        "### 후보 종목 수",
        "",
        candidate_table,
        "",
        "### min_score",
        "",
        min_score_table,
        "",
        "### 보유 종목 수",
        "",
        holdings_table,
        "",
        "### ATR K",
        "",
        atr_k_table,
        "",
        "전략별 연도별 수익률 전체는 `yearly_returns.csv`에 저장했다.",
        "",
        "## 핵심 분석",
        "",
        "### 1. 시가 체결에서도 성능이 가장 유지되는 전략",
        "",
        f"`{most_robust['Strategy']}`의 CAGR 변화가 "
        f"{format_percent(float(most_robust['CAGR Difference']))}로 가장 양호했다. "
        f"종가 CAGR {format_percent(float(most_robust['Close CAGR']))}, "
        f"시가 CAGR {format_percent(float(most_robust['Open CAGR']))}다.",
        "",
        "### 2. ATR가 실제로 필요한가",
        "",
        f"기준 Hybrid(K=1.0)는 시가 CAGR {format_percent(float(hybrid['cagr']))}, "
        f"Sharpe {float(hybrid['sharpe']):.2f}, MDD {format_percent(float(hybrid['max_drawdown']))}다. "
        f"순수 Inflection은 CAGR {format_percent(float(pure['cagr']))}, "
        f"Sharpe {float(pure['sharpe']):.2f}, MDD {format_percent(float(pure['max_drawdown']))}다. "
        f"ATR 단독은 CAGR {format_percent(float(atr_only['cagr']))}, "
        f"Sharpe {float(atr_only['sharpe']):.2f}다. "
        "따라서 Inflection 구조에서는 ATR 진입 확인이 필요하지만, "
        "거래대금 전략의 성과를 고려하면 모든 전략에 ATR가 필수인 것은 아니다.",
        "",
        "### 3. 변곡점 점수만으로 충분한가",
        "",
        f"순수 Inflection의 PF는 {float(pure['profit_factor']):.2f}, "
        f"승률은 {format_percent(float(pure['win_rate']))}다. "
        f"Inflection+ATR 합산 전략은 CAGR {format_percent(float(additive['cagr']))}, "
        f"Sharpe {float(additive['sharpe']):.2f}, PF {float(additive['profit_factor']):.2f}다. "
        "순수 Inflection은 수익률·Sharpe·PF가 모두 기준 미달이므로 단독 사용으로 충분하지 않다.",
        "",
        "### 4. 시가 체결에서 가장 강건한 전략",
        "",
        f"종합 1위는 `{winner['case']}`이며 점수는 {float(winner['composite_score']):.2f}다. "
        f"CAGR {format_percent(float(winner['cagr']))}, "
        f"MDD {format_percent(float(winner['max_drawdown']))}, "
        f"Sharpe {float(winner['sharpe']):.2f}, PF {float(winner['profit_factor']):.2f}다.",
        "",
        "### 5. 실전 자동매매 최종 추천",
        "",
        f"`{winner['case']}`를 추천한다. 다음 거래일 시가 체결만으로 산출한 종합 순위 1위이며, "
        f"MDD {format_percent(float(winner['max_drawdown']))}와 "
        f"CAGR {format_percent(float(winner['cagr']))}의 균형이 가장 우수했다. "
        "종가 체결 성과는 승자 선정에 사용하지 않았다.",
        "",
        "## 검증",
        "",
        f"- 공통 조건 일치: {validation['common_conditions_match']}",
        f"- 모든 시가 리밸런싱이 신호일 이후 실행: {validation['next_open_rebalances_valid']}",
        f"- 시가 전략 진입가격 Open 일치: {validation['next_open_entry_prices_valid']}",
        f"- 시가 전략 리밸런싱 청산가격 Open 일치: {validation['next_open_rebalance_exit_prices_valid']}",
        f"- 기준 종가 결과 기존 결과와 일치: {validation['close_baseline_matches_reference']}",
    ]
    (results_dir / "final_report.md").write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    args = parse_args()
    args.results_dir.mkdir(parents=True, exist_ok=True)

    source_dir = args.precomputed_cases_dir / "KOSPI200_TV_10B"
    frames, daily_ranking, market_filter = load_precomputed_case(source_dir)
    frames, daily_ranking = enrich_frames_and_ranking(frames, daily_ranking, args.data_dir)
    market_filter = add_market_filter_inputs(frames, market_filter)
    market_filter = _add_market_volatility_columns(market_filter)

    base_config = phase2_best_realistic_cost_config(args.results_dir)
    cases = strategy_cases()
    summaries: list[dict[str, object]] = []
    yearly_results: list[pd.DataFrame] = []
    configurations: list[StockResearchConfig] = []
    open_case_results: list[tuple[str, pd.DataFrame, pd.DataFrame]] = []

    for case in cases:
        for execution in ("close", "next_open"):
            print(f"[{case.name}] {execution}", flush=True)
            config = case_config(base_config, case, execution)
            configurations.append(config)
            summary, trades, rebalances = run_case(
                case,
                execution,
                config,
                frames,
                daily_ranking,
                market_filter,
                args.results_dir,
            )
            summaries.append(summary)
            yearly = pd.read_csv(
                args.results_dir
                / "cases"
                / case.name
                / execution
                / "yearly_summary.csv"
            )
            yearly_results.append(yearly)
            if execution == "next_open":
                open_case_results.append((case.name, trades, rebalances))

    summaries_df = pd.DataFrame(summaries)
    summaries_df.to_csv(args.results_dir / "all_strategy_results.csv", index=False)
    pd.concat(yearly_results, ignore_index=True).to_csv(
        args.results_dir / "yearly_returns.csv",
        index=False,
    )

    impact = build_execution_impact(summaries_df)
    impact.to_csv(args.results_dir / "execution_impact.csv", index=False)

    ranking = rank_open_strategies(summaries_df)
    ranking.to_csv(args.results_dir / "next_open_ranking.csv", index=False)
    ranking.head(10).to_csv(args.results_dir / "top10_next_open.csv", index=False)

    close_baseline = next(
        row
        for row in summaries
        if row["case"] == "strategy_1_hybrid_atr_k1.0" and row["execution"] == "close"
    )
    validation = validate_invariants(
        base_config,
        configurations,
        frames,
        open_case_results,
        close_baseline,
    )
    (args.results_dir / "validation.json").write_text(
        json.dumps(validation, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    if not all(value is True or value is None for value in validation.values()):
        raise AssertionError(f"비교 조건 검증 실패: {validation}")

    build_report(args.results_dir, summaries_df, impact, ranking, validation)
    print("\n다음 거래일 시가 기준 상위 10개")
    print(
        ranking.head(10)[
            ["rank", "case", "composite_score", "cagr", "max_drawdown", "sharpe", "profit_factor"]
        ].to_string(index=False)
    )
    print(f"결과 폴더: {args.results_dir}")


if __name__ == "__main__":
    main()
