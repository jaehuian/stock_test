# 한국 주식 변곡점 전략 개선 로드맵

## 목표

현재 성과

### stock_ema200_atr_breakout

* CAGR 16.8%
* MDD -38.5%
* Sharpe 0.76

### inflection_turning_point

* CAGR 8.8%
* MDD -27.1%
* Sharpe 0.50

최종 목표

* CAGR 15% 이상
* MDD 30% 이하
* Sharpe 0.8 이상
* 실거래 가능 수준 확보

---

# 개발 원칙

## 절대 금지

한 번에 여러 요소 수정

예시

❌

* 점수 변경
* 손절 변경
* 트레일링 변경
* 시장필터 변경

동시에 진행

---

## 반드시 지킬 것

한 번에 하나만 변경

예시

1차 실험

점수 기준만 변경

2차 실험

트레일링만 변경

3차 실험

시장필터만 변경

---

# Phase 1

현재 전략 최적화

목표

현재 전략 자체의 잠재력 확인

---

## 실험 1

최소 점수 최적화

현재

```text
min_score = 50
```

실험

```text
40
50
60
70
80
```

비교

측정

* CAGR
* MDD
* Sharpe
* 승률

목표

최적 점수 확인

---

## 실험 2

보유 종목 수 최적화

현재

```text
5개
```

실험

```text
3개
5개
7개
10개
```

측정

* CAGR
* MDD
* 변동성

---

## 실험 3

상위 후보 개수

현재

```text
상위 10개 후보
```

실험

```text
상위 5
상위 10
상위 20
상위 30
```

---

## 실험 4

리밸런싱 주기

현재

```text
주 1회
```

실험

```text
주 1회
2주 1회
월 1회
```

---

# Phase 2

매도 전략 최적화

목표

MDD 감소

---

## 실험 5

손절

현재

```text
-8%
```

실험

```text
-5%
-8%
-10%
-12%
```

---

## 실험 6

트레일링 스탑

현재

```text
-10%
```

실험

```text
-8%
-10%
-12%
-15%
```

---

## 실험 7

시간 기반 청산

추가 실험

```text
보유기간 60일 초과

자동 매도
```

---

# Phase 3

변곡점 점수 엔진 개선

목표

좋은 종목 선별 능력 향상

---

## 실험 8

점수 변화량 추가

현재

절대 점수만 사용

---

추가

```text
오늘 점수

-

5일 전 점수
```

상승 폭 계산

---

예시

```text
80점
5일 전 50점

+30
```

가산점

---

## 실험 9

MA20 기울기 강화

현재

최대 20점

---

실험

```text
20점
30점
40점
```

---

## 실험 10

가격 가속도 가중치

현재

최대 30점

---

실험

```text
20점
30점
40점
```

---

## 실험 11

거래량 가중치

현재

15점

---

실험

```text
15점
20점
30점
```

---

## 실험 12

과열 감점 강화

현재

```text
-20점
```

실험

```text
-20
-30
-40
```

---

# Phase 4

시장 필터 개선

목표

하락장 회피

---

## 실험 13

현재 필터

```text
Market > MA20
AND
MA20 > MA60
```

---

## 실험 14

EMA200 필터

추가

```text
Market > EMA200
```

---

## 실험 15

시장 강도

추가

코스피200 종목 중

```text
TREND_UP 비율
```

계산

---

예시

```text
70% 이상

매수 허용
```

---

# Phase 5

하이브리드 전략 개발

목표

변곡점 + ATR 결합

---

## 전략 구조

1단계

변곡점 점수 계산

---

2단계

상위 종목 선별

---

3단계

ATR 돌파 확인

---

4단계

최종 진입

---

구조

```text
전체 종목

↓

변곡점 점수

↓

상위 20개

↓

ATR 돌파 발생

↓

매수
```

---

## 기대 효과

변곡점 전략

↓

무엇을 살까

결정

---

ATR 전략

↓

언제 살까

결정

---

# 백테스트 기준

모든 실험 공통

---

기간

2019 ~ 현재

---

측정

* CAGR
* MDD
* Sharpe
* Profit Factor
* 승률
* 거래 횟수

---

# 성공 조건

1차 목표

```text
CAGR 12%
MDD 30% 이하
```

---

2차 목표

```text
CAGR 15%
MDD 30% 이하
```

---

최종 목표

```text
CAGR 15~20%
MDD 20~30%
Sharpe 1.0 이상
```

---

# 개발 우선순위

1순위

현재 inflection_turning_point 최적화

---

2순위

시장 필터 개선

---

3순위

매도 로직 개선

---

4순위

ATR + 변곡점 하이브리드 전략

---

5순위

실거래 검증

---

결론

현재 가장 유망한 전략은 inflection_turning_point이다.

새로운 전략을 계속 추가하지 말고,

현재 전략의 점수 체계, 시장 필터, 매도 규칙을 체계적으로 최적화한 후 ATR 전략과 결합한 하이브리드 전략을 개발한다.

---

# 현재 구현

비교 대상 전략은 아래 2개만 유지한다.

* `stock_ema200_atr_breakout`
* `inflection_turning_point`
* `hybrid_inflection_atr`

기존 `market_structure_breakout`, `atr_volatility_breakout`, `failure_swing` 전략은 주식 개선 프로그램의 비교 대상에서 제거했다.

## hybrid_inflection_atr

변곡점 전략과 ATR 진입 타이밍을 결합한 하이브리드 전략이다.

규칙:

1. `inflection_turning_point_score` 상위 20개 종목 선정
2. 점수 60점 이상만 유지
3. `stock_ema200_atr_breakout_score > 0`이면 ATR 돌파 발생으로 판단
4. 시장 필터는 `Market > MA20 > MA60` 및 `Market > EMA200`
5. 최대 5종목 보유
6. 손절 -8%
7. 트레일링 스탑 -10%

최신 백테스트 결과:

```text
1. stock_ema200_atr_breakout  CAGR 15.83%, MDD 32.03%, Sharpe 0.75
2. hybrid_inflection_atr      CAGR 14.23%, MDD 27.41%, Sharpe 0.82
3. inflection_turning_point   CAGR 9.29%,  MDD 27.12%, Sharpe 0.54
```

해석:

`hybrid_inflection_atr`는 단순 ATR 전략보다 수익률은 낮지만 MDD, Sharpe, 승률, Profit Factor가 개선되었다.

현재 목표인 `MDD 30% 이하`와 `Sharpe 0.8 이상`을 가장 잘 만족하는 전략은 `hybrid_inflection_atr`이다.

## 기본 백테스트

```powershell
python run_stock_strategy_comparison.py --data-dir stock_data --universe kospi200.csv
```

결과 저장:

* `stock_results/summary.csv`
* `stock_results/yearly_summary.csv`
* `stock_results/equity_curve.csv`
* `stock_results/trades.csv`
* `stock_results/holdings.csv`
* `stock_results/rebalances.csv`
* `stock_results/market_filter.csv`

## 최적화 실험

`run_stock_strategy_optimization.py`는 이 문서의 원칙처럼 한 번에 하나의 요소만 바꿔 실험한다.

```powershell
python run_stock_strategy_optimization.py --data-dir stock_data --universe kospi200.csv
```

실험 항목:

* 최소 점수: 40, 50, 60, 70, 80
* 보유 종목 수: 3, 5, 7, 10
* 상위 후보 개수: 5, 10, 20, 30
* 손절: -5%, -8%, -10%, -12%
* 트레일링 스탑: -8%, -10%, -12%, -15%
* 시장 필터 사용/미사용
* ATR 돌파 배수: 0.8, 1.0, 1.2, 1.5
* ATR 손절 배수: 1.5, 2.0, 2.5, 3.0

전체 결과:

* `stock_optimization_results/all_experiments.csv`
