# cursor_stock

한국 주식 퀀트 전략 연구 저장소입니다.  
현재 초점은 **다음 거래일 시가 체결**에서도 유효한 Feature·전략을 찾는 것입니다.

## 현재 구조

```text
cursor_stock/
  stock_strategy_research/   # 공용 백테스트 엔진
  FeatureResearch/           # Feature 단독 검증 + Walk-forward (메인)
  Research_OpenExecution/    # 시가 체결 전략 비교 연구
  docs/                      # 전략·연구 문서
  hybrid_universe_results/   # KOSPI200_TV_10B precomputed 입력
  phase2_best_realistic_cost_results/  # Hybrid 실전비용 기준 결과
  stock_data/                # 로컬 시세 (gitignore)
  _archive/                  # 구버전 스크립트·실험 결과 (로컬 보관)
```

## 핵심 전략 기준선 (Hybrid)

- Universe: KOSPI200_TV_10B
- Market: EMA200 + BB Width > 5%
- Score ≥ 60, Top20 → 보유 5
- 주간 리밸런싱, 손절 -8%, 트레일링 -10%
- 실전 비용: 수수료+유관기관비용 / 거래세 / 슬리피지 반영

재현:

```powershell
python run_phase2_best_backtest.py --realistic-costs
```

상세 명세: [docs/hybrid_strategy.md](docs/hybrid_strategy.md)

## Feature Research (현재 메인)

```powershell
pip install -r FeatureResearch/requirements.txt
python FeatureResearch/run_feature_research.py
```

원칙과 방법: [docs/feature_research.md](docs/feature_research.md)

## 시가 체결 비교 연구

```powershell
python Research_OpenExecution/run_research.py
```

## 데이터 준비

```powershell
python run_download_stock_data.py
python run_build_sector_map.py
```

## GitHub에 올리지 않는 것

`.gitignore` 기준으로 아래는 제외됩니다.

- `stock_data/`
- 각종 백테스트 `results/`
- `_archive/`
- Feature/외부 캐시, parquet
- `.env` 및 인증 정보

## 문서

- [Hybrid 전략 명세](docs/hybrid_strategy.md)
- [Feature Research 명세](docs/feature_research.md)
- [과거 로드맵 이력](docs/history/)
