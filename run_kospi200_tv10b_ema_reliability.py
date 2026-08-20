"""README5.md 기준 KOSPI200_TV_10B + EMA 필터 신뢰성 검증."""

from __future__ import annotations

import argparse
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

from run_kospi200_tv10b_final_validation import load_precomputed_case, run_case
from stock_strategy_research.config import StockResearchConfig


INITIAL_BALANCE = 10_000_000.0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="KOSPI200_TV_10B + EMA200 신뢰성 검증")
    parser.add_argument("--precomputed-cases-dir", type=Path, default=Path("hybrid_universe_results/cases"))
    parser.add_argument("--results-dir", type=Path, default=Path("kospi200_tv10b_ema_reliability"))
    parser.add_argument("--monte-carlo-runs", type=int, default=1000)
    parser.add_argument("--seed", type=int, default=42)
    return parser.parse_args()


def base_config(results_dir: Path) -> StockResearchConfig:
    return StockResearchConfig(
        initial_balance=INITIAL_BALANCE,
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


def add_market_filter_inputs(
    frames: dict[str, pd.DataFrame],
    market_filter: pd.DataFrame,
) -> pd.DataFrame:
    market = market_filter.copy().sort_values("date")
    for period in [100, 150, 200, 250, 300]:
        market[f"market_ema{period}"] = market["market_proxy"].ewm(span=period, adjust=False).mean()

    trend_rows = []
    for symbol, frame in frames.items():
        stock = frame[["close"]].copy().sort_index()
        stock["trend_up"] = stock["close"] > stock["close"].ewm(span=200, adjust=False).mean()
        trend_rows.append(stock["trend_up"].rename(symbol))
    if trend_rows:
        trend = pd.concat(trend_rows, axis=1).mean(axis=1).reset_index()
        trend.columns = ["date", "trend_up_ratio"]
        market = market.merge(trend, on="date", how="left")
    else:
        market["trend_up_ratio"] = 0.0
    market["trend_up_ratio"] = pd.to_numeric(market["trend_up_ratio"], errors="coerce").fillna(0.0)
    return market


def slice_data(
    frames: dict[str, pd.DataFrame],
    daily_ranking: pd.DataFrame,
    market_filter: pd.DataFrame,
    start_date: str,
    end_date: str | None,
) -> tuple[dict[str, pd.DataFrame], pd.DataFrame, pd.DataFrame]:
    start = pd.to_datetime(start_date)
    end = pd.to_datetime(end_date) if end_date else None
    sliced_frames = {}
    for symbol, frame in frames.items():
        sliced = frame[frame.index >= start]
        if end is not None:
            sliced = sliced[sliced.index <= end]
        if not sliced.empty:
            sliced_frames[symbol] = sliced
    ranking = daily_ranking[daily_ranking["date"] >= start].copy()
    market = market_filter[market_filter["date"] >= start].copy()
    if end is not None:
        ranking = ranking[ranking["date"] <= end]
        market = market[market["date"] <= end]
    return sliced_frames, ranking, market


def run_period_case(
    phase: str,
    case_name: str,
    config: StockResearchConfig,
    frames: dict[str, pd.DataFrame],
    daily_ranking: pd.DataFrame,
    market_filter: pd.DataFrame,
    results_dir: Path,
    start_date: str,
    end_date: str | None,
) -> dict[str, object]:
    period_frames, period_ranking, period_market = slice_data(frames, daily_ranking, market_filter, start_date, end_date)
    return run_case(
        phase,
        case_name,
        replace(config, start_date=start_date, end_date=end_date),
        period_frames,
        period_ranking,
        period_market,
        results_dir,
        f"{start_date}~{end_date or 'latest'}",
    )


def monte_carlo_from_trades(trades: pd.DataFrame, runs: int, seed: int) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    profits = trades["profit"].dropna().to_numpy(dtype=float)
    if profits.size == 0:
        return pd.DataFrame()
    entry_dates = pd.to_datetime(trades["entry_date"], errors="coerce")
    exit_dates = pd.to_datetime(trades["exit_date"], errors="coerce")
    years = max((exit_dates.max() - entry_dates.min()).days / 365.25, 1 / 365.25)
    rows = []
    for run in range(runs):
        sample = rng.permutation(profits)
        equity_before = INITIAL_BALANCE + np.r_[0.0, np.cumsum(sample[:-1])]
        returns = np.divide(sample, equity_before, out=np.zeros_like(sample), where=equity_before != 0)
        equity = INITIAL_BALANCE + np.cumsum(sample)
        drawdown = equity / np.maximum.accumulate(equity) - 1
        cagr = (equity[-1] / INITIAL_BALANCE) ** (1 / years) - 1
        sharpe = 0.0
        if np.std(returns) > 0:
            sharpe = float(np.mean(returns) / np.std(returns) * np.sqrt(252))
        rows.append(
            {
                "run": run + 1,
                "cagr": float(cagr),
                "max_drawdown": abs(float(np.min(drawdown))),
                "sharpe": sharpe,
                "final_equity": float(equity[-1]),
            }
        )
    return pd.DataFrame(rows)


def summarize_distribution(frame: pd.DataFrame, phase: str) -> pd.DataFrame:
    rows = []
    for column in ["cagr", "max_drawdown", "sharpe", "final_equity"]:
        values = frame[column].dropna()
        rows.append(
            {
                "phase": phase,
                "metric": column,
                "p05": values.quantile(0.05),
                "p50": values.quantile(0.50),
                "p95": values.quantile(0.95),
                "mean": values.mean(),
            }
        )
    return pd.DataFrame(rows)


def market_regime_cases(
    config: StockResearchConfig,
    frames: dict[str, pd.DataFrame],
    daily_ranking: pd.DataFrame,
    market_filter: pd.DataFrame,
    results_dir: Path,
) -> list[dict[str, object]]:
    market = market_filter.copy().sort_values("date")
    market["ma60_slope"] = market["market_ma60"].diff(20)
    regimes = {
        "up": market[market["ma60_slope"] > 0]["date"],
        "down": market[market["ma60_slope"] < 0]["date"],
        "sideways": market[market["ma60_slope"].abs() <= market["ma60_slope"].abs().quantile(0.25)]["date"],
    }
    rows = []
    for regime, dates in regimes.items():
        allowed_dates = set(pd.to_datetime(dates))
        regime_frames = {symbol: frame[frame.index.isin(allowed_dates)] for symbol, frame in frames.items()}
        regime_frames = {symbol: frame for symbol, frame in regime_frames.items() if not frame.empty}
        regime_ranking = daily_ranking[daily_ranking["date"].isin(allowed_dates)].copy()
        regime_market = market_filter[market_filter["date"].isin(allowed_dates)].copy()
        if not regime_frames:
            continue
        rows.append(
            run_case(
                "phase14_market_regime",
                regime,
                config,
                regime_frames,
                regime_ranking,
                regime_market,
                results_dir,
                regime,
            )
        )
    return rows


def top_contributors(trades: pd.DataFrame) -> pd.DataFrame:
    if trades.empty:
        return pd.DataFrame()
    trades = trades.copy()
    trades["symbol"] = trades["symbol"].astype(str).str.zfill(6)
    result = (
        trades.groupby(["symbol", "name"], as_index=False)
        .agg(total_profit=("profit", "sum"), trade_count=("profit", "size"), avg_return=("return", "mean"))
        .sort_values("total_profit", ascending=False)
    )
    positive_total = result["total_profit"].clip(lower=0).sum()
    result["profit_contribution"] = result["total_profit"] / positive_total if positive_total else 0.0
    result.insert(0, "rank", range(1, len(result) + 1))
    return result


def exclude_symbols(
    frames: dict[str, pd.DataFrame],
    daily_ranking: pd.DataFrame,
    symbols: set[str],
) -> tuple[dict[str, pd.DataFrame], pd.DataFrame]:
    return (
        {symbol: frame for symbol, frame in frames.items() if symbol not in symbols},
        daily_ranking[~daily_ranking["symbol"].isin(symbols)].copy(),
    )


def write_final_decision(results_dir: Path, all_results: pd.DataFrame, mc_summary: pd.DataFrame) -> None:
    live = all_results[
        (all_results["cagr"] >= 0.15) & (all_results["max_drawdown"] <= 0.25) & (all_results["sharpe"] >= 1.0)
    ]
    walk = all_results[all_results["phase"] == "phase12_walk_forward"]
    slippage_results = all_results[all_results["phase"] == "phase15_slippage"].copy()
    slippage_values = pd.to_numeric(slippage_results["parameter"], errors="coerce")
    slippage = slippage_results[slippage_values <= 0.002]
    mc_cagr_p05 = float(mc_summary[(mc_summary["metric"] == "cagr")]["p05"].iloc[0]) if not mc_summary.empty else 0.0
    decision = pd.DataFrame(
        [
            {
                "live_candidate_cases": len(live),
                "walk_forward_passed": int(walk["passes_live_candidate"].sum()) if not walk.empty else 0,
                "walk_forward_total": len(walk),
                "slippage_core_passed": int(slippage["passes_live_candidate"].sum()) if not slippage.empty else 0,
                "slippage_core_total": len(slippage),
                "monte_carlo_cagr_p05": mc_cagr_p05,
                "final_status": "PASS" if len(live) > 0 and mc_cagr_p05 > 0 else "WATCH",
            }
        ]
    )
    decision.to_csv(results_dir / "final_decision.csv", index=False)


def main() -> None:
    args = parse_args()
    args.results_dir.mkdir(parents=True, exist_ok=True)
    config = base_config(args.results_dir)
    print("기존 KOSPI200_TV_10B 계산 결과를 불러옵니다.", flush=True)
    frames, daily_ranking, market_filter = load_precomputed_case(args.precomputed_cases_dir / "KOSPI200_TV_10B")
    market_filter = add_market_filter_inputs(frames, market_filter)

    rows = []
    for period in [100, 150, 200, 250, 300]:
        print(f"[phase10_ema_filter] EMA{period} 실행", flush=True)
        rows.append(
            run_case(
                "phase10_ema_filter",
                f"ema{period}",
                replace(config, market_filter_mode=f"ema{period}"),
                frames,
                daily_ranking,
                market_filter,
                args.results_dir,
                period,
            )
        )

    for threshold in [30, 40, 50, 60, 70]:
        print(f"[phase11_breadth] breadth_{threshold} 실행", flush=True)
        rows.append(
            run_case(
                "phase11_breadth",
                f"breadth_{threshold}",
                replace(config, market_filter_mode=f"breadth_{threshold}"),
                frames,
                daily_ranking,
                market_filter,
                args.results_dir,
                threshold,
            )
        )

    for train, test_start, test_end in [
        ("2019_2021", "2022-01-01", "2022-12-31"),
        ("2019_2022", "2023-01-01", "2023-12-31"),
        ("2019_2023", "2024-01-01", "2024-12-31"),
        ("2019_2024", "2025-01-01", "2025-12-31"),
    ]:
        print(f"[phase12_walk_forward] {train} -> {test_start[:4]} 실행", flush=True)
        row = run_period_case(
            "phase12_walk_forward",
            f"{train}_test_{test_start[:4]}",
            config,
            frames,
            daily_ranking,
            market_filter,
            args.results_dir,
            test_start,
            test_end,
        )
        row["train"] = train
        row["test"] = test_start[:4]
        rows.append(row)

    ema200_trades = pd.read_csv(
        args.results_dir / "cases" / "phase10_ema_filter" / "ema200" / "trades.csv",
        dtype={"symbol": str},
    )
    ema200_trades["symbol"] = ema200_trades["symbol"].str.zfill(6)
    mc = monte_carlo_from_trades(ema200_trades, args.monte_carlo_runs, args.seed)
    mc.to_csv(args.results_dir / "phase13_monte_carlo_runs.csv", index=False)
    mc_summary = summarize_distribution(mc, "phase13_monte_carlo")
    mc_summary.to_csv(args.results_dir / "phase13_monte_carlo_summary.csv", index=False)

    print("[phase14_market_regime] 실행", flush=True)
    rows.extend(market_regime_cases(config, frames, daily_ranking, market_filter, args.results_dir))

    for slippage in [0.0005, 0.0010, 0.0020, 0.0030, 0.0050, 0.0100]:
        print(f"[phase15_slippage] {slippage:.4f} 실행", flush=True)
        case_name = f"slip_{slippage * 100:.2f}".replace(".", "_")
        rows.append(
            run_case(
                "phase15_slippage",
                case_name,
                replace(config, slippage_rate=slippage),
                frames,
                daily_ranking,
                market_filter,
                args.results_dir,
                slippage,
            )
        )

    contributors = top_contributors(ema200_trades)
    contributors.head(30).to_csv(args.results_dir / "phase16_top_contributors.csv", index=False)
    top10 = set(contributors.head(10)["symbol"].astype(str).str.zfill(6))
    ex_frames, ex_ranking = exclude_symbols(frames, daily_ranking, top10)
    rows.append(
        run_case(
            "phase16_concentration",
            "exclude_top10_symbols",
            config,
            ex_frames,
            ex_ranking,
            market_filter,
            args.results_dir,
            "exclude_top10_symbols",
        )
    )

    sector_map = Path("sector_map.csv")
    if sector_map.exists():
        sectors = pd.read_csv(sector_map, dtype={"symbol": str})
        sectors["symbol"] = sectors["symbol"].str.zfill(6)
        sector_profit = contributors.merge(sectors[["symbol", "sector"]], on="symbol", how="left")
        sector_profit = sector_profit.groupby("sector", as_index=False).agg(total_profit=("total_profit", "sum"))
        sector_profit.to_csv(args.results_dir / "phase17_sector_contribution.csv", index=False)
    else:
        pd.DataFrame([{"sector": "UNKNOWN", "note": "sector_map.csv not found"}]).to_csv(
            args.results_dir / "phase17_sector_contribution.csv",
            index=False,
        )

    stress_cases = [
        ("high_fee_slip", replace(config, fee_rate=0.0010, slippage_rate=0.0030), "fee_0.10_slip_0.30"),
        ("very_high_slip", replace(config, slippage_rate=0.0050), "slip_0.50"),
        ("rebalance_delay", replace(config, rebalance_interval_days=14), "rebalance_14d"),
        ("monthly_rebalance_high_slip", replace(config, slippage_rate=0.0030, rebalance_interval_days=28), "monthly_slip_0.30"),
    ]
    for case_name, case_config, parameter in stress_cases:
        print(f"[phase18_stress] {case_name} 실행", flush=True)
        rows.append(run_case("phase18_stress", case_name, case_config, frames, daily_ranking, market_filter, args.results_dir, parameter))

    all_results = pd.DataFrame(rows)
    all_results.to_csv(args.results_dir / "all_results.csv", index=False)
    for phase, phase_frame in all_results.groupby("phase", sort=True):
        phase_frame.sort_values(["passes_live_candidate", "sharpe"], ascending=[False, False]).to_csv(
            args.results_dir / f"{phase}.csv",
            index=False,
        )
    write_final_decision(args.results_dir, all_results, mc_summary)
    print("KOSPI200_TV_10B + EMA 신뢰성 검증 완료", flush=True)
    print(f"결과 폴더: {args.results_dir}", flush=True)
    print(pd.read_csv(args.results_dir / "final_decision.csv").to_string(index=False), flush=True)


if __name__ == "__main__":
    main()

