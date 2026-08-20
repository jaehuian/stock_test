"""README3.md 기준 hybrid_inflection_atr 상위 유니버스 심층 분석."""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd


DEFAULT_UNIVERSES = ("KOSPI200_TV_10B", "AVAILABLE_MARKET")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="hybrid_inflection_atr 유니버스 심층 분석")
    parser.add_argument("--results-dir", type=Path, default=Path("hybrid_universe_results"), help="유니버스 연구 결과 폴더")
    parser.add_argument("--out-dir", type=Path, default=Path("hybrid_deep_analysis"), help="심층 분석 결과 폴더")
    parser.add_argument("--universes", nargs="*", default=list(DEFAULT_UNIVERSES), help="분석할 유니버스 이름")
    parser.add_argument("--sector-map", type=Path, default=Path("sector_map.csv"), help="선택: symbol,sector 컬럼 CSV")
    return parser.parse_args()


def read_case(results_dir: Path, universe: str) -> dict[str, pd.DataFrame]:
    case_dir = results_dir / "cases" / universe
    if not case_dir.exists():
        raise FileNotFoundError(f"유니버스 결과 폴더가 없습니다: {case_dir}")
    return {
        "summary": pd.read_csv(case_dir / "summary.csv"),
        "yearly": pd.read_csv(case_dir / "yearly_summary.csv"),
        "equity": pd.read_csv(case_dir / "equity_curve.csv", parse_dates=["date"]),
        "trades": pd.read_csv(case_dir / "trades.csv", dtype={"symbol": str}, parse_dates=["entry_date", "exit_date"]),
        "holdings": pd.read_csv(case_dir / "holdings.csv", parse_dates=["date"]),
        "rebalances": pd.read_csv(case_dir / "rebalances.csv", parse_dates=["date"]),
        "daily_ranking": pd.read_csv(case_dir / "daily_ranking.csv", dtype={"symbol": str}, parse_dates=["date"]),
        "market_filter": pd.read_csv(case_dir / "market_filter.csv", parse_dates=["date"]),
    }


def load_sector_map(path: Path) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame(columns=["symbol", "sector"])
    sector_map = pd.read_csv(path, dtype={"symbol": str})
    if "symbol" not in sector_map.columns or "sector" not in sector_map.columns:
        return pd.DataFrame(columns=["symbol", "sector"])
    sector_map["symbol"] = sector_map["symbol"].str.zfill(6)
    return sector_map[["symbol", "sector"]].drop_duplicates("symbol")


def mdd_period(equity: pd.DataFrame) -> dict[str, object]:
    data = equity.sort_values("date").copy()
    data["cummax"] = data["equity"].cummax()
    data["drawdown"] = data["equity"] / data["cummax"] - 1
    trough_idx = data["drawdown"].idxmin()
    trough = data.loc[trough_idx]
    peak_candidates = data.loc[:trough_idx]
    peak_idx = peak_candidates["equity"].idxmax()
    peak = data.loc[peak_idx]
    return {
        "mdd_start": peak["date"],
        "mdd_end": trough["date"],
        "mdd": abs(float(trough["drawdown"])),
    }


def market_filter_stats(market_filter: pd.DataFrame) -> dict[str, object]:
    market = market_filter.sort_values("date").copy()
    on_days = int(market["market_filter_on"].sum())
    off_days = int((~market["market_filter_on"].astype(bool)).sum())
    market["proxy_return"] = market["market_proxy"].pct_change().fillna(0.0)
    off_return = float((1 + market.loc[~market["market_filter_on"].astype(bool), "proxy_return"]).prod() - 1)
    return {
        "market_filter_on_days": on_days,
        "market_filter_off_days": off_days,
        "market_filter_on_ratio": on_days / max(on_days + off_days, 1),
        "market_proxy_return_during_filter_off": off_return,
    }


def entry_context(trades: pd.DataFrame, daily_ranking: pd.DataFrame) -> pd.DataFrame:
    if trades.empty:
        return trades.copy()
    ranking_cols = [
        "date",
        "symbol",
        "trading_value_ma_20",
        "inflection_turning_point_score",
        "stock_ema200_atr_breakout_score",
        "hybrid_inflection_atr_score",
    ]
    context = daily_ranking[ranking_cols].copy()
    merged = trades.copy()
    merged["symbol"] = merged["symbol"].astype(str).str.zfill(6)
    context["symbol"] = context["symbol"].astype(str).str.zfill(6)
    return merged.merge(
        context,
        left_on=["entry_date", "symbol"],
        right_on=["date", "symbol"],
        how="left",
    ).drop(columns=["date"], errors="ignore")


def score_distribution(trades_with_context: pd.DataFrame) -> pd.DataFrame:
    if trades_with_context.empty or "inflection_turning_point_score" not in trades_with_context.columns:
        return pd.DataFrame(columns=["score_range", "count", "avg_return", "total_profit"])
    bins = [0, 50, 60, 70, 80, 90, 100]
    labels = ["0~50", "50~60", "60~70", "70~80", "80~90", "90~100"]
    data = trades_with_context.copy()
    data["score_range"] = pd.cut(
        data["inflection_turning_point_score"],
        bins=bins,
        labels=labels,
        include_lowest=True,
        right=False,
    )
    return (
        data.groupby("score_range", observed=False)
        .agg(count=("profit", "size"), avg_return=("return", "mean"), total_profit=("profit", "sum"))
        .reset_index()
    )


def analyze_universe(universe: str, frames: dict[str, pd.DataFrame], sector_map: pd.DataFrame) -> dict[str, pd.DataFrame]:
    summary = frames["summary"].copy()
    yearly = frames["yearly"].copy()
    equity = frames["equity"].copy()
    trades = frames["trades"].copy()
    holdings = frames["holdings"].copy()
    rebalances = frames["rebalances"].copy()
    market_filter = frames["market_filter"].copy()
    trades_ctx = entry_context(trades, frames["daily_ranking"])

    mdd = mdd_period(equity)
    mdd_mask = (holdings["date"] >= mdd["mdd_start"]) & (holdings["date"] <= mdd["mdd_end"])
    market_mdd_mask = (market_filter["date"] >= mdd["mdd_start"]) & (market_filter["date"] <= mdd["mdd_end"])

    summary_row = summary.iloc[0].to_dict() if not summary.empty else {}
    mf_stats = market_filter_stats(market_filter)
    overview = pd.DataFrame(
        [
            {
                "universe": universe,
                "cagr": summary_row.get("cagr", 0.0),
                "max_drawdown": summary_row.get("max_drawdown", 0.0),
                "sharpe": summary_row.get("sharpe", 0.0),
                "profit_factor": summary_row.get("profit_factor", 0.0),
                "win_rate": summary_row.get("win_rate", 0.0),
                "trade_count": summary_row.get("trade_count", 0),
                "mdd_start": mdd["mdd_start"],
                "mdd_end": mdd["mdd_end"],
                "mdd": mdd["mdd"],
                "avg_positions": holdings["holding_count"].mean(),
                "min_positions": holdings["holding_count"].min(),
                "max_positions": holdings["holding_count"].max(),
                "avg_holding_days": trades["holding_days"].mean() if not trades.empty else 0.0,
                "mdd_avg_positions": holdings.loc[mdd_mask, "holding_count"].mean() if mdd_mask.any() else 0.0,
                "mdd_market_filter_on_ratio": market_filter.loc[market_mdd_mask, "market_filter_on"].mean()
                if market_mdd_mask.any()
                else 0.0,
                **mf_stats,
            }
        ]
    )

    yearly_out = yearly.copy()
    yearly_out.insert(0, "universe", universe)

    exit_reasons = (
        trades.groupby("exit_reason").agg(count=("profit", "size"), total_profit=("profit", "sum"), avg_return=("return", "mean"))
        .reset_index()
        .sort_values("count", ascending=False)
        if not trades.empty
        else pd.DataFrame(columns=["exit_reason", "count", "total_profit", "avg_return"])
    )
    exit_reasons.insert(0, "universe", universe)

    contributors = (
        trades.groupby(["symbol", "name"])
        .agg(total_profit=("profit", "sum"), trade_count=("profit", "size"), avg_return=("return", "mean"))
        .reset_index()
        .sort_values("total_profit", ascending=False)
        if not trades.empty
        else pd.DataFrame(columns=["symbol", "name", "total_profit", "trade_count", "avg_return"])
    )
    contributors["profit_share"] = contributors["total_profit"] / contributors["total_profit"].clip(lower=0).sum()
    contributors.insert(0, "universe", universe)

    sector = contributors.merge(sector_map, on="symbol", how="left") if not contributors.empty else contributors
    if "sector" not in sector.columns:
        sector["sector"] = "UNKNOWN"
    sector["sector"] = sector["sector"].fillna("UNKNOWN")
    sector_summary = (
        sector.groupby("sector")
        .agg(total_profit=("total_profit", "sum"), trade_count=("trade_count", "sum"))
        .reset_index()
        .sort_values("total_profit", ascending=False)
    )
    sector_summary.insert(0, "universe", universe)

    tv_stats = pd.DataFrame(
        [
            {
                "universe": universe,
                "entry_trading_value_mean": trades_ctx["trading_value_ma_20"].mean(),
                "entry_trading_value_median": trades_ctx["trading_value_ma_20"].median(),
                "entry_trading_value_min": trades_ctx["trading_value_ma_20"].min(),
                "entry_trading_value_max": trades_ctx["trading_value_ma_20"].max(),
            }
        ]
    )

    score_dist = score_distribution(trades_ctx)
    score_dist.insert(0, "universe", universe)

    final_comparison = overview[
        [
            "universe",
            "cagr",
            "max_drawdown",
            "sharpe",
            "profit_factor",
            "win_rate",
            "avg_holding_days",
            "avg_positions",
            "trade_count",
            "market_filter_on_ratio",
        ]
    ].copy()

    return {
        "overview": overview,
        "yearly": yearly_out,
        "exit_reasons": exit_reasons,
        "top_contributors": contributors.head(30),
        "sector_summary": sector_summary,
        "trading_value_stats": tv_stats,
        "score_distribution": score_dist,
        "final_comparison": final_comparison,
    }


def write_markdown_report(out_dir: Path, tables: dict[str, pd.DataFrame]) -> None:
    overview = tables["overview"]
    comparison = tables["final_comparison"]
    top_contributors = tables["top_contributors"]
    yearly = tables["yearly_pivot"]

    def to_markdown_table(frame: pd.DataFrame) -> str:
        if frame.empty:
            return ""
        display = frame.copy()
        for column in display.columns:
            if pd.api.types.is_float_dtype(display[column]):
                display[column] = display[column].map(lambda value: f"{value:.4f}" if pd.notna(value) else "")
        headers = [str(column) for column in display.columns]
        rows = [[str(value) for value in row] for row in display.to_numpy()]
        lines = [
            "| " + " | ".join(headers) + " |",
            "| " + " | ".join(["---"] * len(headers)) + " |",
        ]
        lines.extend("| " + " | ".join(row) + " |" for row in rows)
        return "\n".join(lines)

    lines = [
        "# Hybrid Deep Analysis",
        "",
        "## Final Comparison",
        "",
        to_markdown_table(comparison),
        "",
        "## Yearly Returns",
        "",
        to_markdown_table(yearly),
        "",
        "## MDD / Position / Market Filter Overview",
        "",
        to_markdown_table(overview),
        "",
        "## Top Contributors",
        "",
        to_markdown_table(top_contributors.head(20)),
        "",
    ]
    (out_dir / "analysis_report.md").write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    args = parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)
    sector_map = load_sector_map(args.sector_map)

    collected: dict[str, list[pd.DataFrame]] = {
        "overview": [],
        "yearly": [],
        "exit_reasons": [],
        "top_contributors": [],
        "sector_summary": [],
        "trading_value_stats": [],
        "score_distribution": [],
        "final_comparison": [],
    }

    for universe in args.universes:
        print(f"[{universe}] 심층 분석")
        analysis = analyze_universe(universe, read_case(args.results_dir, universe), sector_map)
        for key, frame in analysis.items():
            collected[key].append(frame)

    output_tables = {key: pd.concat(frames, ignore_index=True) for key, frames in collected.items()}
    yearly_pivot = output_tables["yearly"].pivot_table(index="year", columns="universe", values="year_return").reset_index()
    output_tables["yearly_pivot"] = yearly_pivot

    for key, frame in output_tables.items():
        frame.to_csv(args.out_dir / f"{key}.csv", index=False)
    write_markdown_report(args.out_dir, output_tables)

    print("심층 분석 완료")
    print(f"결과 폴더: {args.out_dir}")
    print(output_tables["final_comparison"].to_string(index=False))


if __name__ == "__main__":
    main()

