# Research_OpenExecution

장 종료 후 신호를 생성하고 **다음 거래일 시가(Open)**에 체결하는 전략만 연구한다.

기존 Hybrid 프로젝트와 결과는 변경하지 않는다. 기존 종가 체결 결과는 Step 1의 성과 감소
원인 분석을 위한 참조값으로만 사용하며, 전략 선정과 최적화에는 사용하지 않는다.

## 공통 조건

- 기간: 2019-01-01 ~ 데이터 최신일
- 유니버스: KOSPI200_TV_10B
- 시장 필터: EMA200 + BB Width > 5%
- 20일 평균 거래대금: 100억 이상
- 신호 계산: 장 종료 후
- 체결: 다음 거래일 시가
- 수수료+유관기관비용: 0.0176923%
- 거래세: 0.20% (매도)
- 슬리피지: 0.10%
- 기본 보유: 5종목
- 주간 리밸런싱
- 손절: -8%
- 트레일링 스탑: -10%

## 미래정보 방지 원칙

Gap과 Opening Strength는 다음 거래일 시가가 확정된 뒤 알 수 있으므로 매수 조건으로 사용하지
않는다. 연구 보고서의 사후 설명 변수로만 사용한다. 모든 매수 신호는 전일 장 종료 시점에
확정 가능한 가격·지표만 사용한다.

## 비교 전략

1. 기존 Hybrid ATR Entry
2. 순수 Inflection
3. Inflection + ATR Score
4. 전일 고가 돌파
5. EMA20 위 유지
6. EMA20 기울기 양수
7. BB Width 유지
8. Price Velocity 양수
9. Price Acceleration 양수

각 전략은 Inflection 기반 후보 구조를 유지하고, 명시된 진입 조건 하나만 비교한다.

## 실행

상위 저장소 루트에서:

```powershell
python Research_OpenExecution/run_research.py
```

결과는 `Research_OpenExecution/results/`에 저장된다.

## 주요 결과 파일

- `strategy_results.csv`: 전략별 전체 성과
- `yearly_returns.csv`: 전략별 연도별 수익률
- `gap_analysis_by_strategy.csv`: 전략별 갭과 갭 이후 성과
- `baseline_gap_events.csv`: 기존 Hybrid 진입별 갭 상세
- `baseline_exit_reason_comparison.csv`: 종가/시가 청산 사유 비교
- `top5_open_strategies.csv`: 시가 체결 기준 상위 5개
- `final_report.md`: 최종 연구 보고서
- `validation.json`: 시가 체결 및 공통 조건 검증
