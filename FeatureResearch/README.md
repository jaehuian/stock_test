# FeatureResearch

README8의 원칙에 따라 전략보다 Feature를 먼저 검증하는 독립 프로젝트다.

## 핵심 원칙

- Feature는 T일 장 종료까지 확정된 정보만 사용한다.
- 주 타깃은 다음 거래일 `Open→Close`, 보조 타깃은 `Close→다음 Close`다.
- Feature를 단독 검증한 뒤 보수적 기준을 통과한 Feature만 조합한다.
- 최종 전략은 연도별 Walk-forward로 선정하며 모든 주문은 다음 거래일 Open에 체결한다.
- 외부 데이터 다운로드 실패는 기록하고 나머지 연구를 계속한다.

## 실행

```powershell
pip install -r FeatureResearch/requirements.txt
python FeatureResearch/run_feature_research.py
```

## 선정 기준

- 절대 IC 0.02 이상
- 연도별 IC 부호 안정성 60% 이상
- 상위 20% 상승확률이 전체 대비 2%p 이상
- 후보 간 절대 상관 0.80 이상이면 낮은 종합점수 Feature 제거

## 주요 산출물

- `feature_database.parquet`
- `feature_registry.csv`
- `feature_validation.csv`
- `yearly_ic.csv`
- `quantile_returns.csv`
- `correlation_removals.csv`
- `walk_forward_selection.csv`
- `strategy_comparison.csv`
- `yearly_strategy_returns.csv`
- `final_report.md`
- `validation.json`
