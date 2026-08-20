"""README.md 기준 한국 주식 전략 비교 백테스트 실행 스크립트."""

from __future__ import annotations

import argparse
from pathlib import Path

from stock_strategy_research.config import StockResearchConfig
from stock_strategy_research.runner import run_stock_strategy_comparison


def print_data_help(data_dir: Path) -> None:
    print("백테스트를 실행할 주식 데이터가 아직 준비되지 않았습니다.")
    print(f"기본 데이터 폴더: {data_dir}")
    print("")
    print("아래처럼 종목별 일봉 CSV를 넣은 뒤 다시 실행하세요.")
    print("")
    print("stock_data/")
    print("  005930.csv")
    print("  000660.csv")
    print("")
    print("필수 컬럼 예시:")
    print("date,open,high,low,close,volume")
    print("2020-01-02,55500,56000,55000,55200,12993228")
    print("")
    print("한글 컬럼명도 지원합니다: 날짜,시가,고가,저가,종가,거래량,거래대금")
    print("자세한 설명은 README.md의 '주식 전략 비교 백테스트 프로그램' 섹션을 확인하세요.")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="한국 주식 전략 비교 포트폴리오 백테스트")
    parser.add_argument("--data-dir", type=Path, default=Path("stock_data"), help="종목별 OHLCV CSV 폴더")
    parser.add_argument("--universe", type=Path, default=None, help="선택: symbol,name 컬럼을 가진 투자대상 CSV")
    parser.add_argument("--start-date", default="2019-01-01", help="백테스트 시작일")
    parser.add_argument("--end-date", default=None, help="백테스트 종료일")
    parser.add_argument("--initial-balance", type=float, default=10_000_000.0, help="초기 자본")
    parser.add_argument("--max-positions", type=int, default=5, help="실제 보유 종목 수")
    parser.add_argument("--top-rank-count", type=int, default=10, help="랭킹 후보 상위 종목 수")
    parser.add_argument("--min-score", type=float, default=50.0, help="매수 후보 최소 전략 점수")
    parser.add_argument("--min-trading-value", type=float, default=5_000_000_000.0, help="20일 평균 거래대금 하한")
    parser.add_argument("--rebalance-weekday", type=int, default=4, help="리밸런싱 요일: 월=0, 금=4")
    parser.add_argument("--fee-rate", type=float, default=0.00015, help="거래 수수료율")
    parser.add_argument("--slippage-rate", type=float, default=0.001, help="슬리피지율")
    parser.add_argument("--stop-loss", type=float, default=0.08, help="종목 손절률")
    parser.add_argument("--trailing-stop", type=float, default=0.10, help="고점 대비 트레일링 스탑률")
    parser.add_argument("--atr-breakout-k", type=float, default=1.0, help="ATR 돌파 기준 배수")
    parser.add_argument("--atr-stop-multiplier", type=float, default=2.0, help="BTC 실전 전략 참고용 ATR 손절 배수")
    parser.add_argument("--disable-market-filter", action="store_true", help="코스피200 대용 시장 필터 비활성화")
    parser.add_argument("--results-dir", type=Path, default=Path("stock_results"), help="결과 저장 폴더")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    config = StockResearchConfig(
        start_date=args.start_date,
        end_date=args.end_date,
        initial_balance=args.initial_balance,
        max_positions=args.max_positions,
        top_rank_count=args.top_rank_count,
        min_score=args.min_score,
        min_avg_trading_value=args.min_trading_value,
        rebalance_weekday=args.rebalance_weekday,
        fee_rate=args.fee_rate,
        slippage_rate=args.slippage_rate,
        stop_loss=args.stop_loss,
        trailing_stop=args.trailing_stop,
        atr_breakout_k=args.atr_breakout_k,
        atr_stop_multiplier=args.atr_stop_multiplier,
        market_filter_enabled=not args.disable_market_filter,
        data_dir=args.data_dir,
        results_dir=args.results_dir,
    )
    try:
        summary, yearly_summary, equity_curve, trades, holdings, rebalances = run_stock_strategy_comparison(
            config,
            universe_path=args.universe,
        )
    except (FileNotFoundError, ValueError) as exc:
        print(f"오류: {exc}")
        print("")
        print_data_help(config.data_dir)
        raise SystemExit(1) from exc

    print("주식 전략 비교 백테스트 완료")
    print(f"요약 결과: {config.results_dir / 'summary.csv'}")
    print(f"연도별 결과: {config.results_dir / 'yearly_summary.csv'} ({len(yearly_summary)}행)")
    print(f"자산곡선: {config.results_dir / 'equity_curve.csv'} ({len(equity_curve)}행)")
    print(f"거래 로그: {config.results_dir / 'trades.csv'} ({len(trades)}건)")
    print(f"보유 로그: {config.results_dir / 'holdings.csv'} ({len(holdings)}행)")
    print(f"리밸런싱 로그: {config.results_dir / 'rebalances.csv'} ({len(rebalances)}행)")
    print(f"시장 필터: {'사용' if config.market_filter_enabled else '미사용'} ({config.results_dir / 'market_filter.csv'})")

    if not summary.empty:
        display_columns = [
            "rank",
            "strategy_name",
            "cagr",
            "total_return",
            "max_drawdown",
            "sharpe",
            "win_rate",
            "profit_factor",
            "trade_count",
        ]
        print(summary[display_columns].to_string(index=False))


if __name__ == "__main__":
    main()

