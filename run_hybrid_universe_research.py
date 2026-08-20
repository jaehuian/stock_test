"""README2.md 기준 hybrid_inflection_atr 유니버스 비교 연구."""

from __future__ import annotations

import argparse
from dataclasses import replace
from pathlib import Path

import pandas as pd

from stock_strategy_research.config import StockResearchConfig
from stock_strategy_research.backtester import build_daily_ranking, build_market_filter, prepare_stock_frames, run_portfolio_backtest
from stock_strategy_research.data import load_price_csv, load_stock_data, load_universe, normalize_symbol
from stock_strategy_research.metrics import calculate_summary, calculate_yearly_summary
from stock_strategy_research.runner import save_results


HYBRID_STRATEGY = ("hybrid_inflection_atr",)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="hybrid_inflection_atr 유니버스 비교 연구")
    parser.add_argument("--data-dir", type=Path, default=Path("stock_data"), help="종목별 OHLCV CSV 폴더")
    parser.add_argument("--kospi200", type=Path, default=Path("kospi200.csv"), help="코스피200 유니버스 CSV")
    parser.add_argument("--kosdaq150", type=Path, default=Path("kosdaq150.csv"), help="코스닥150 유니버스 CSV")
    parser.add_argument("--start-date", default="2019-01-01", help="백테스트 시작일")
    parser.add_argument("--end-date", default=None, help="백테스트 종료일")
    parser.add_argument("--initial-balance", type=float, default=10_000_000.0, help="초기 자본")
    parser.add_argument("--results-dir", type=Path, default=Path("hybrid_universe_results"), help="결과 저장 폴더")
    return parser.parse_args()


def read_universe(path: Path) -> pd.DataFrame:
    universe = load_universe(path)
    if universe is None:
        return pd.DataFrame(columns=["symbol", "name"])
    return universe


def write_universe(universe: pd.DataFrame, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    cleaned = universe.copy()
    cleaned["symbol"] = cleaned["symbol"].map(normalize_symbol)
    if "name" not in cleaned.columns:
        cleaned["name"] = cleaned["symbol"]
    cleaned = cleaned[["symbol", "name"]].drop_duplicates("symbol").sort_values("symbol")
    cleaned.to_csv(path, index=False)
    return path


def available_data_universe(data_dir: Path) -> pd.DataFrame:
    rows = []
    for path in sorted(data_dir.glob("*.csv")):
        symbol = normalize_symbol(path.stem)
        try:
            stock = load_price_csv(path, fallback_symbol=symbol)
        except Exception:
            continue
        if not stock.prices.empty:
            rows.append({"symbol": stock.symbol, "name": stock.name})
    return pd.DataFrame(rows).drop_duplicates("symbol").sort_values("symbol")


def latest_trading_value_table(data_dir: Path, base_universe: pd.DataFrame | None = None) -> pd.DataFrame:
    allowed = None
    if base_universe is not None and not base_universe.empty:
        allowed = set(base_universe["symbol"].map(normalize_symbol))

    rows = []
    for path in sorted(data_dir.glob("*.csv")):
        symbol = normalize_symbol(path.stem)
        if allowed is not None and symbol not in allowed:
            continue
        try:
            stock = load_price_csv(path, fallback_symbol=symbol)
        except Exception:
            continue
        prices = stock.prices
        if prices.empty:
            continue
        trading_value_ma20 = prices["trading_value"].rolling(20).mean().dropna()
        if trading_value_ma20.empty:
            continue
        rows.append(
            {
                "symbol": stock.symbol,
                "name": stock.name,
                "avg_trading_value_20": float(trading_value_ma20.iloc[-1]),
                "last_date": prices.index[-1],
            }
        )
    if not rows:
        return pd.DataFrame(columns=["symbol", "name", "avg_trading_value_20", "last_date"])
    return pd.DataFrame(rows).sort_values("avg_trading_value_20", ascending=False)


def top_trading_value_universe(data_dir: Path, top_n: int, base_universe: pd.DataFrame | None = None) -> pd.DataFrame:
    table = latest_trading_value_table(data_dir, base_universe)
    return table.head(top_n)[["symbol", "name"]] if not table.empty else pd.DataFrame(columns=["symbol", "name"])


def min_trading_value_universe(data_dir: Path, min_value: float, base_universe: pd.DataFrame) -> pd.DataFrame:
    table = latest_trading_value_table(data_dir, base_universe)
    if table.empty:
        return pd.DataFrame(columns=["symbol", "name"])
    return table[table["avg_trading_value_20"] >= min_value][["symbol", "name"]]


def build_universe_cases(args: argparse.Namespace, universe_dir: Path) -> list[tuple[str, Path, str]]:
    cases: list[tuple[str, Path, str]] = []
    available = available_data_universe(args.data_dir)
    if available.empty:
        raise ValueError(f"사용 가능한 종목 CSV가 없습니다: {args.data_dir}")

    if args.kospi200.exists():
        kospi200 = read_universe(args.kospi200)
        cases.append(("KOSPI200", write_universe(kospi200, universe_dir / "kospi200.csv"), "provided"))
        kospi200_tv100 = min_trading_value_universe(args.data_dir, 10_000_000_000.0, kospi200)
        if not kospi200_tv100.empty:
            cases.append(("KOSPI200_TV_10B", write_universe(kospi200_tv100, universe_dir / "kospi200_tv_10b.csv"), "generated"))
    else:
        kospi200 = pd.DataFrame(columns=["symbol", "name"])

    if args.kosdaq150.exists():
        kosdaq150 = read_universe(args.kosdaq150)
        cases.append(("KOSDAQ150", write_universe(kosdaq150, universe_dir / "kosdaq150.csv"), "provided"))
        kosdaq150_tv100 = min_trading_value_universe(args.data_dir, 10_000_000_000.0, kosdaq150)
        if not kosdaq150_tv100.empty:
            cases.append(("KOSDAQ150_TV_10B", write_universe(kosdaq150_tv100, universe_dir / "kosdaq150_tv_10b.csv"), "generated"))
    else:
        kosdaq150 = pd.DataFrame(columns=["symbol", "name"])

    if not kospi200.empty and not kosdaq150.empty:
        combined = pd.concat([kospi200, kosdaq150], ignore_index=True).drop_duplicates("symbol")
        cases.append(("KOSPI200_KOSDAQ150", write_universe(combined, universe_dir / "kospi200_kosdaq150.csv"), "generated"))

    cases.append(("AVAILABLE_MARKET", write_universe(available, universe_dir / "available_market.csv"), "generated"))

    for top_n in [300, 500]:
        top_universe = top_trading_value_universe(args.data_dir, top_n, available)
        if not top_universe.empty:
            cases.append((f"TV_TOP_{top_n}", write_universe(top_universe, universe_dir / f"tv_top_{top_n}.csv"), "generated"))

    return cases


def filter_frames_by_universe(frames: dict[str, pd.DataFrame], universe_path: Path) -> dict[str, pd.DataFrame]:
    universe = read_universe(universe_path)
    allowed = set(universe["symbol"].map(normalize_symbol))
    return {symbol: frame for symbol, frame in frames.items() if symbol in allowed}


def evaluate_case(
    args: argparse.Namespace,
    universe_name: str,
    universe_path: Path,
    source: str,
    base_config: StockResearchConfig,
    all_frames: dict[str, pd.DataFrame],
) -> dict[str, object]:
    case_dir = args.results_dir / "cases" / universe_name
    config = replace(base_config, results_dir=case_dir)
    frames = filter_frames_by_universe(all_frames, universe_path)
    if not frames:
        return {"universe": universe_name, "source": source, "status": "no_data"}

    daily_ranking = build_daily_ranking(frames)
    market_filter = build_market_filter(frames)
    equity_curve, trades, holdings, rebalances = run_portfolio_backtest(
        frames=frames,
        daily_ranking=daily_ranking,
        strategy_name=HYBRID_STRATEGY[0],
        config=config,
        market_filter=market_filter,
    )
    summary = pd.DataFrame([calculate_summary(HYBRID_STRATEGY[0], equity_curve, trades, config.initial_balance)])
    yearly_summary = calculate_yearly_summary(HYBRID_STRATEGY[0], equity_curve)
    save_results(case_dir, summary, yearly_summary, equity_curve, trades, holdings, rebalances, daily_ranking, market_filter)
    if summary.empty:
        return {"universe": universe_name, "source": source, "status": "no_result"}

    row = summary.iloc[0].to_dict()
    return {
        "universe": universe_name,
        "source": source,
        "status": "ok",
        "cagr": row.get("cagr", 0.0),
        "max_drawdown": row.get("max_drawdown", 0.0),
        "sharpe": row.get("sharpe", 0.0),
        "profit_factor": row.get("profit_factor", 0.0),
        "win_rate": row.get("win_rate", 0.0),
        "trade_count": row.get("trade_count", 0),
        "final_equity": row.get("final_equity", args.initial_balance),
        "passes_failure_filter": bool(row.get("max_drawdown", 1.0) <= 0.40 and row.get("sharpe", 0.0) >= 0.60),
        "passes_final_goal": bool(
            row.get("cagr", 0.0) >= 0.15
            and row.get("max_drawdown", 1.0) <= 0.30
            and row.get("sharpe", 0.0) >= 0.80
        ),
    }


def rank_results(results: pd.DataFrame) -> pd.DataFrame:
    ranked = results.copy()
    ranked["mdd_rank_value"] = -ranked["max_drawdown"].fillna(1.0)
    ranked.sort_values(
        by=["passes_final_goal", "passes_failure_filter", "sharpe", "mdd_rank_value", "cagr"],
        ascending=[False, False, False, False, False],
        inplace=True,
    )
    ranked.drop(columns=["mdd_rank_value"], inplace=True)
    ranked.insert(0, "rank", range(1, len(ranked) + 1))
    return ranked


def main() -> None:
    args = parse_args()
    args.results_dir.mkdir(parents=True, exist_ok=True)
    base_config = StockResearchConfig(
        start_date=args.start_date,
        end_date=args.end_date,
        initial_balance=args.initial_balance,
        data_dir=args.data_dir,
        results_dir=args.results_dir,
    )

    print("전체 데이터와 지표를 1회 준비합니다.")
    stocks = load_stock_data(args.data_dir, None)
    all_frames = prepare_stock_frames(stocks, base_config)

    universe_dir = args.results_dir / "universes"
    cases = build_universe_cases(args, universe_dir)

    rows = []
    for universe_name, universe_path, source in cases:
        print(f"[{universe_name}] hybrid_inflection_atr 백테스트")
        rows.append(evaluate_case(args, universe_name, universe_path, source, base_config, all_frames))

    results = pd.DataFrame(rows)
    ok_results = results[results["status"] == "ok"].copy()
    ranked = rank_results(ok_results) if not ok_results.empty else ok_results
    results.to_csv(args.results_dir / "universe_results_raw.csv", index=False)
    ranked.to_csv(args.results_dir / "universe_results.csv", index=False)

    print("하이브리드 유니버스 연구 완료")
    print(f"결과: {args.results_dir / 'universe_results.csv'}")
    if not ranked.empty:
        columns = [
            "rank",
            "universe",
            "cagr",
            "max_drawdown",
            "sharpe",
            "profit_factor",
            "trade_count",
            "passes_final_goal",
        ]
        print(ranked[columns].to_string(index=False))


if __name__ == "__main__":
    main()

