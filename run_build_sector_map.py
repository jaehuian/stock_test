"""Build sector_map.csv for stock strategy analysis."""

from __future__ import annotations

import argparse
from pathlib import Path

from stock_strategy_research.sector_mapper import build_sector_map, load_symbols, save_sector_map


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="종목별 섹터 매핑 CSV 생성")
    parser.add_argument(
        "--universe",
        type=Path,
        default=Path("hybrid_universe_results/universes/kospi200_tv_10b.csv"),
        help="symbol,name 유니버스 CSV",
    )
    parser.add_argument("--data-dir", type=Path, default=Path("stock_data"), help="유니버스가 없을 때 CSV 파일명에서 종목 추출")
    parser.add_argument("--output", type=Path, default=Path("sector_map.csv"), help="출력 CSV 경로")
    parser.add_argument("--sleep", type=float, default=0.2, help="종목별 API 요청 간 대기 시간")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    symbols = load_symbols(args.universe if args.universe.exists() else None, args.data_dir)
    print(f"섹터 매핑 대상 종목 수: {len(symbols)}", flush=True)
    result = build_sector_map(symbols, sleep_seconds=args.sleep)
    output_path = save_sector_map(result, args.output)
    unknown_count = int((result.sector_map["sector"] == "UNKNOWN").sum())
    print("섹터 매핑 생성 완료", flush=True)
    print(f"출력: {output_path}", flush=True)
    print(f"상세: {output_path.with_name(f'{output_path.stem}_detail.csv')}", flush=True)
    print(f"업종 목록: {output_path.with_name('industry_catalog.csv')}", flush=True)
    print(f"매핑 성공: {len(result.sector_map) - unknown_count} / {len(result.sector_map)}", flush=True)
    if unknown_count:
        print(f"UNKNOWN: {unknown_count}", flush=True)
    if not result.failed_symbols.empty:
        print(f"실패 목록: {output_path.with_name('sector_map_failed.csv')}", flush=True)


if __name__ == "__main__":
    main()
