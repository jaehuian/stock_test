"""Download KOSPI200 daily OHLCV data for stock strategy backtests."""

from __future__ import annotations

import argparse
from pathlib import Path

from stock_strategy_research.downloader import DownloadConfig, download_and_filter_data


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="코스피200 일봉 데이터 다운로드 및 백테스트용 필터링")
    parser.add_argument("--start-date", default="2019-01-01", help="다운로드 시작일")
    parser.add_argument("--end-date", default=None, help="다운로드 종료일. 기본값은 오늘")
    parser.add_argument("--data-dir", type=Path, default=Path("stock_data"), help="종목별 CSV 저장 폴더")
    parser.add_argument("--universe-out", type=Path, default=Path("kospi200.csv"), help="필터 통과 종목 CSV")
    parser.add_argument("--universe-all-out", type=Path, default=Path("kospi200_all.csv"), help="전체 다운로드/필터 상태 CSV")
    parser.add_argument("--universe-source", choices=["kospi200", "kospi"], default="kospi200", help="투자대상 원본")
    parser.add_argument("--min-trading-value", type=float, default=5_000_000_000.0, help="20일 평균 거래대금 하한")
    parser.add_argument("--avg-window", type=int, default=20, help="거래대금 평균 계산 기간")
    parser.add_argument("--sleep", type=float, default=0.25, help="종목별 요청 사이 대기 시간")
    parser.add_argument("--universe-lookback-days", type=int, default=30, help="코스피200 구성 종목 조회 실패 시 이전 날짜 재시도 기간")
    parser.add_argument("--refresh", action="store_true", help="기존 CSV가 있어도 다시 다운로드")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    config = DownloadConfig(
        start_date=args.start_date,
        end_date=args.end_date,
        data_dir=args.data_dir,
        universe_out=args.universe_out,
        universe_all_out=args.universe_all_out,
        universe_source=args.universe_source,
        min_avg_trading_value=args.min_trading_value,
        avg_window=args.avg_window,
        sleep_seconds=args.sleep,
        universe_lookback_days=args.universe_lookback_days,
        refresh=args.refresh,
    )

    try:
        result = download_and_filter_data(config)
    except (RuntimeError, ValueError, IndexError) as exc:
        print(f"오류: {exc}")
        raise SystemExit(1) from exc

    print("주식 데이터 다운로드 및 필터링 완료")
    print(f"종목별 CSV 폴더: {config.data_dir}")
    print(f"백테스트 투자대상 CSV: {config.universe_out} ({len(result.universe_filtered)}종목)")
    print(f"전체 상태 CSV: {config.universe_all_out} ({len(result.universe_all)}종목)")
    print(f"신규 다운로드: {result.downloaded_count}종목")
    print(f"기존 파일 사용: {result.skipped_count}종목")
    print(f"실패/데이터 없음: {result.failed_count}종목")
    print("")
    print("다음 명령으로 백테스트를 실행할 수 있습니다.")
    print(f"python run_stock_strategy_comparison.py --data-dir {config.data_dir} --universe {config.universe_out}")


if __name__ == "__main__":
    main()

