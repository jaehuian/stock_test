"""README6.md 기준 KOSPI200_TV_10B + EMA200 Phase 2 검증."""

from __future__ import annotations

import argparse
from dataclasses import replace
from pathlib import Path

import pandas as pd

from run_kospi200_tv10b_ema_reliability import add_market_filter_inputs, top_contributors
from run_kospi200_tv10b_final_validation import load_precomputed_case, run_case
from stock_strategy_research.backtester import _add_market_volatility_columns
from stock_strategy_research.config import StockResearchConfig


STRATEGY_NAME = "hybrid_inflection_atr"
SECTOR_GROUPS = {
    "반도체": ("반도체",),
    "방산": ("우주항공", "국방"),
    "전력": ("전기유틸리티", "전기장비", "전기제품"),
    "조선": ("조선",),
    "바이오": ("제약", "생명", "바이오"),
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="KOSPI200_TV_10B + EMA200 Phase 2 검증")
    parser.add_argument("--precomputed-cases-dir", type=Path, default=Path("hybrid_universe_results/cases"))
    parser.add_argument("--results-dir", type=Path, default=Path("kospi200_tv10b_phase2_validation"))
    parser.add_argument("--sector-map", type=Path, default=Path("sector_map.csv"))
    parser.add_argument("--paper-months", type=int, default=6, help="Phase 26 모의 운용 기간(월)")
    return parser.parse_args()


def base_config(results_dir: Path) -> StockResearchConfig:
    return StockResearchConfig(
        initial_balance=10_000_000.0,
        results_dir=results_dir,
        max_positions=5,
        top_rank_count=20,
        min_score=60.0,
        min_avg_trading_value=10_000_000_000.0,
        stop_loss=0.08,
        trailing_stop=0.10,
        market_filter_enabled=True,
        market_filter_mode="ema200",
        rebalance_interval_days=7,
    )


def enrich_market_filter(frames: dict[str, pd.DataFrame], market_filter: pd.DataFrame) -> pd.DataFrame:
    market = add_market_filter_inputs(frames, market_filter)
    return _add_market_volatility_columns(market)


def run_filter_case(
    phase: str,
    case_name: str,
    config: StockResearchConfig,
    frames: dict[str, pd.DataFrame],
    daily_ranking: pd.DataFrame,
    market_filter: pd.DataFrame,
    results_dir: Path,
    parameter: str,
    indicator: str = "",
    threshold: str = "",
) -> dict[str, object]:
    row = run_case(phase, case_name, config, frames, daily_ranking, market_filter, results_dir, parameter)
    row["indicator"] = indicator
    row["threshold"] = threshold
    row["passes_live_candidate"] = bool(
        row.get("cagr", 0.0) >= 0.15
        and row.get("max_drawdown", 1.0) <= 0.25
        and row.get("sharpe", 0.0) >= 1.0
    )
    return row


def exclude_symbols(
    frames: dict[str, pd.DataFrame],
    daily_ranking: pd.DataFrame,
    symbols: set[str],
) -> tuple[dict[str, pd.DataFrame], pd.DataFrame]:
    return (
        {symbol: frame for symbol, frame in frames.items() if symbol not in symbols},
        daily_ranking[~daily_ranking["symbol"].isin(symbols)].copy(),
    )


def exclude_sectors(
    frames: dict[str, pd.DataFrame],
    daily_ranking: pd.DataFrame,
    sector_map: pd.DataFrame,
    keywords: tuple[str, ...],
) -> tuple[dict[str, pd.DataFrame], pd.DataFrame]:
    blocked = sector_map[sector_map["sector"].str.contains("|".join(keywords), regex=True)]["symbol"].astype(str).str.zfill(6)
    blocked_set = set(blocked)
    return exclude_symbols(frames, daily_ranking, blocked_set)


def build_paper_trading_log(trades: pd.DataFrame, rebalances: pd.DataFrame, months: int) -> pd.DataFrame:
    if trades.empty:
        return pd.DataFrame()
    trades = trades.copy()
    trades["entry_date"] = pd.to_datetime(trades["entry_date"])
    trades["exit_date"] = pd.to_datetime(trades["exit_date"])
    cutoff = trades["entry_date"].max() - pd.DateOffset(months=months)
    recent = trades[trades["entry_date"] >= cutoff].copy()
    if recent.empty:
        return recent

    market = rebalances.copy()
    market["date"] = pd.to_datetime(market["date"])
    market_lookup = market.set_index("date")["market_filter_on"].to_dict()

    def market_on(entry_date: pd.Timestamp) -> bool:
        previous = market[market["date"] <= entry_date]
        if previous.empty:
            return False
        return bool(previous.iloc[-1]["market_filter_on"])

    recent["market_filter_on"] = recent["entry_date"].map(market_on)
    return recent[
        [
            "symbol",
            "name",
            "entry_date",
            "exit_date",
            "return",
            "profit",
            "holding_days",
            "exit_reason",
            "market_filter_on",
        ]
    ].sort_values("entry_date")


def summarize_paper_trading(log: pd.DataFrame, months: int) -> dict[str, object]:
    if log.empty:
        return {
            "months": months,
            "trade_count": 0,
            "win_rate": 0.0,
            "total_return": 0.0,
            "avg_return": 0.0,
            "passes_paper_trading": False,
        }
    total_return = float((1 + log["return"]).prod() - 1)
    return {
        "months": months,
        "trade_count": len(log),
        "win_rate": float((log["return"] > 0).mean()),
        "total_return": total_return,
        "avg_return": float(log["return"].mean()),
        "passes_paper_trading": bool(total_return > 0 and (log["return"] > 0).mean() >= 0.45),
    }


def write_final_decision(results_dir: Path, all_results: pd.DataFrame, paper_summary: dict[str, object]) -> None:
    sideways = all_results[all_results["phase"].isin(["phase20_adx", "phase21_bb", "phase22_atr", "phase23_composite"])]
    sideways_pass = sideways[sideways["passes_live_candidate"]]
    best = sideways.sort_values(["passes_live_candidate", "sharpe"], ascending=[False, False]).head(1)
    decision = pd.DataFrame(
        [
            {
                "baseline_ema200_passes": bool(
                    all_results[(all_results["phase"] == "baseline") & (all_results["case"] == "ema200")]["passes_live_candidate"].iloc[0]
                ),
                "sideways_filter_candidates": len(sideways_pass),
                "best_sideways_filter": best.iloc[0]["case"] if not best.empty else "",
                "best_sideways_sharpe": best.iloc[0]["sharpe"] if not best.empty else 0.0,
                "paper_trading_passes": paper_summary.get("passes_paper_trading", False),
                "final_status": "PASS"
                if len(sideways_pass) > 0 and paper_summary.get("passes_paper_trading", False)
                else "WATCH",
            }
        ]
    )
    decision.to_csv(results_dir / "final_decision.csv", index=False)


def main() -> None:
    args = parse_args()
    args.results_dir.mkdir(parents=True, exist_ok=True)
    config = base_config(args.results_dir)
    frames, daily_ranking, market_filter = load_precomputed_case(args.precomputed_cases_dir / "KOSPI200_TV_10B")
    market_filter = enrich_market_filter(frames, market_filter)

    rows: list[dict[str, object]] = []
    adx_thresholds = [15, 20, 25, 30]
    bb_thresholds = [0.05, 0.08, 0.10, 0.12]
    atr_thresholds = [0.01, 0.02, 0.03, 0.04, 0.05]

    rows.append(
        run_filter_case(
            "baseline",
            "ema200",
            replace(config, market_filter_mode="ema200"),
            frames,
            daily_ranking,
            market_filter,
            args.results_dir,
            "ema200",
        )
    )

    for threshold in adx_thresholds:
        for phase, mode in [
            ("phase19_indicator", f"ema200_adx_{threshold}"),
            ("phase20_adx", f"adx_{threshold}"),
            ("phase20_adx", f"ema200_adx_{threshold}"),
        ]:
            print(f"[{phase}] {mode}", flush=True)
            rows.append(
                run_filter_case(
                    phase,
                    mode,
                    replace(config, market_filter_mode=mode),
                    frames,
                    daily_ranking,
                    market_filter,
                    args.results_dir,
                    mode,
                    indicator="ADX",
                    threshold=str(threshold),
                )
            )

    for threshold in bb_thresholds:
        mode = f"ema200_bb_{threshold:g}"
        print(f"[phase21_bb] {mode}", flush=True)
        rows.append(
            run_filter_case(
                "phase21_bb",
                mode,
                replace(config, market_filter_mode=mode),
                frames,
                daily_ranking,
                market_filter,
                args.results_dir,
                mode,
                indicator="BB_WIDTH",
                threshold=f"{threshold:.0%}",
            )
        )
        rows.append(
            run_filter_case(
                "phase23_composite",
                mode,
                replace(config, market_filter_mode=mode),
                frames,
                daily_ranking,
                market_filter,
                args.results_dir,
                mode,
                indicator="BB_WIDTH",
                threshold=f"{threshold:.0%}",
            )
        )
        rows.append(
            run_filter_case(
                "phase19_indicator",
                mode,
                replace(config, market_filter_mode=mode),
                frames,
                daily_ranking,
                market_filter,
                args.results_dir,
                mode,
                indicator="BB_WIDTH",
                threshold=f"{threshold:.0%}",
            )
        )

    for threshold in atr_thresholds:
        mode = f"ema200_atr_{threshold:g}"
        print(f"[phase22_atr] {mode}", flush=True)
        rows.append(
            run_filter_case(
                "phase22_atr",
                mode,
                replace(config, market_filter_mode=mode),
                frames,
                daily_ranking,
                market_filter,
                args.results_dir,
                mode,
                indicator="ATR_RATIO",
                threshold=f"{threshold:.0%}",
            )
        )
        rows.append(
            run_filter_case(
                "phase23_composite",
                mode,
                replace(config, market_filter_mode=mode),
                frames,
                daily_ranking,
                market_filter,
                args.results_dir,
                mode,
                indicator="ATR_RATIO",
                threshold=f"{threshold:.0%}",
            )
        )
        rows.append(
            run_filter_case(
                "phase19_indicator",
                f"market_atr_{threshold:g}",
                replace(config, market_filter_mode=mode),
                frames,
                daily_ranking,
                market_filter,
                args.results_dir,
                mode,
                indicator="MARKET_ATR",
                threshold=f"{threshold:.0%}",
            )
        )

    ema200_trades = pd.read_csv(
        args.results_dir / "cases" / "baseline" / "ema200" / "trades.csv",
        dtype={"symbol": str},
        parse_dates=["entry_date", "exit_date"],
    )
    contributors = top_contributors(ema200_trades)
    for removed_count in [5, 10, 20]:
        blocked = set(contributors.head(removed_count)["symbol"].astype(str).str.zfill(6))
        ex_frames, ex_ranking = exclude_symbols(frames, daily_ranking, blocked)
        print(f"[phase24_concentration] remove_top_{removed_count}", flush=True)
        rows.append(
            run_filter_case(
                "phase24_concentration",
                f"remove_top_{removed_count}",
                replace(config, market_filter_mode="ema200"),
                ex_frames,
                ex_ranking,
                market_filter,
                args.results_dir,
                f"remove_top_{removed_count}",
            )
        )

    sector_map = pd.read_csv(args.sector_map, dtype={"symbol": str})
    sector_map["symbol"] = sector_map["symbol"].str.zfill(6)
    for sector_name, keywords in SECTOR_GROUPS.items():
        ex_frames, ex_ranking = exclude_sectors(frames, daily_ranking, sector_map, keywords)
        print(f"[phase25_sector] exclude_{sector_name}", flush=True)
        rows.append(
            run_filter_case(
                "phase25_sector",
                f"exclude_{sector_name}",
                replace(config, market_filter_mode="ema200"),
                ex_frames,
                ex_ranking,
                market_filter,
                args.results_dir,
                sector_name,
            )
        )

    rebalances = pd.read_csv(args.results_dir / "cases" / "baseline" / "ema200" / "rebalances.csv", parse_dates=["date"])
    paper_log = build_paper_trading_log(ema200_trades, rebalances, args.paper_months)
    paper_log.to_csv(args.results_dir / "phase26_paper_trading_log.csv", index=False)
    paper_summary = summarize_paper_trading(paper_log, args.paper_months)
    pd.DataFrame([paper_summary]).to_csv(args.results_dir / "phase26_paper_trading_summary.csv", index=False)

    all_results = pd.DataFrame(rows)
    all_results.to_csv(args.results_dir / "all_results.csv", index=False)
    for phase, phase_frame in all_results.groupby("phase", sort=True):
        ranked = phase_frame.sort_values(["passes_live_candidate", "sharpe"], ascending=[False, False])
        ranked.to_csv(args.results_dir / f"{phase}.csv", index=False)

    write_final_decision(args.results_dir, all_results, paper_summary)
    print("Phase 2 검증 완료", flush=True)
    print(f"결과 폴더: {args.results_dir}", flush=True)
    print(pd.read_csv(args.results_dir / "final_decision.csv").to_string(index=False), flush=True)


if __name__ == "__main__":
    main()
