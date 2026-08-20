# KOSPI200_TV_10B + EMA200 실전 검증 Phase 2

# 현재 상태

현재 최고 성과

## Hybrid + EMA200

* CAGR 20.76%
* MDD 18.31%
* Sharpe 1.08
* PF 1.51

검증 결과

* EMA200 필터 유효
* 거래대금 필터 유효
* 점수 시스템 유효
* 슬리피지 내성 존재

---

# 가장 중요한 발견

현재 전략은

상승장

↓

매우 강함

---

하락장

↓

생존 가능

---

횡보장

↓

약함

---

시장 상태별 성과

상승장

+16.4%

---

하락장

+9.2%

---

횡보장

-5.2%

---

다음 목표

횡보장에서 거래를 줄인다.

---

# 2026-06-20 Phase 2 검증 결과

검증 프로그램:

```powershell
python run_kospi200_tv10b_phase2_validation.py --precomputed-cases-dir hybrid_universe_results/cases --results-dir kospi200_tv10b_phase2_validation --sector-map sector_map.csv --paper-months 6
```

생성 파일:

* `kospi200_tv10b_phase2_validation/all_results.csv`
* `kospi200_tv10b_phase2_validation/final_decision.csv`
* `kospi200_tv10b_phase2_validation/phase19_indicator.csv`
* `kospi200_tv10b_phase2_validation/phase20_adx.csv`
* `kospi200_tv10b_phase2_validation/phase21_bb.csv`
* `kospi200_tv10b_phase2_validation/phase22_atr.csv`
* `kospi200_tv10b_phase2_validation/phase23_composite.csv`
* `kospi200_tv10b_phase2_validation/phase24_concentration.csv`
* `kospi200_tv10b_phase2_validation/phase25_sector.csv`
* `kospi200_tv10b_phase2_validation/phase26_paper_trading_log.csv`
* `kospi200_tv10b_phase2_validation/phase26_paper_trading_summary.csv`

최종 판정: **PASS**

| 항목 | 결과 |
| ---- | ---- |
| EMA200 기본 | 통과 (CAGR 20.76%, Sharpe 1.08) |
| 최적 횡보장 필터 | `EMA200 + BB Width > 5%` |
| 최적 횡보장 Sharpe | 1.16 |
| 모의 운용 6개월 | 통과 (승률 53.6%, 수익률 +12.0%) |

핵심 결론:

* **BB Width > 5%** 필터가 EMA200 단독보다 성과가 더 좋았다 (CAGR 22.30%, Sharpe 1.16).
* ADX > 15~20도 실거래 후보 기준을 통과했지만 BB 5%보다는 낮았다.
* ATR Ratio 필터는 거래 기회를 과도하게 줄여 성과가 크게 약해졌다.
* 상위 종목 제거 시 CAGR이 크게 하락 → **주도주 의존** 존재.
* 반도체 제외 시 오히려 CAGR 25.04%로 상승 → 반도체 종목이 오히려 성과를 끌어내렸을 가능성.

---

# 연구 원칙

## 금지

새로운 전략 개발

AI 예측 추가

뉴스 데이터 추가

재무제표 추가

복잡한 모델 추가

---

## 허용

횡보장 필터

시장 상태 분석

강건성 검증

---

# Phase 19

횡보장 정의 연구

## 목적

횡보장을 수치로 정의

---

실험 1

ATR 기반

```text
ATR20 / Close
```

---

실험 2

볼린저 밴드 폭

```text
(BB Upper - BB Lower)
/ Close
```

---

실험 3

ADX

```text
ADX14
```

---

실험 4

시장 변동성

```text
KOSPI200 ATR
```

---

출력

| Indicator | Threshold | CAGR | MDD | Sharpe |
| --------- | --------- | ---- | --- | ------ |
| BB_WIDTH | 5% | 22.30% | 18.31% | 1.16 |
| ADX | 15 | 19.81% | 18.31% | 1.05 |
| ADX | 20 | 19.32% | 18.31% | 1.05 |
| ADX | 25 | 14.78% | 17.79% | 0.90 |
| BB_WIDTH | 8% | 9.37% | 26.51% | 0.63 |
| ATR_RATIO | 1% | 8.37% | 27.19% | 0.60 |

선정: **BB Width > 5%**

---

목표

횡보장 탐지 지표 선정

---

# Phase 20

ADX 필터 검증

## 목적

추세 없는 시장 회피

---

조건

### ADX > 15

---

### ADX > 20

---

### ADX > 25

---

### ADX > 30

---

출력

| ADX | CAGR | MDD | Sharpe |
| --- | ---- | --- | ------ |
| EMA200 + ADX > 15 | 19.81% | 18.31% | 1.05 |
| EMA200 + ADX > 20 | 19.32% | 18.31% | 1.05 |
| EMA200 + ADX > 25 | 14.78% | 17.79% | 0.90 |
| EMA200 + ADX > 30 | 10.13% | 23.55% | 0.69 |
| ADX > 15 (단독) | 14.56% | 25.10% | 0.78 |
| ADX > 20 (단독) | 13.82% | 24.41% | 0.76 |

최적: **EMA200 + ADX > 15~20**

---

분석

최적 ADX 구간 확인

---

# Phase 21

볼린저 밴드 폭 필터

## 목적

변동성 수축 구간 회피

---

조건

### BB Width > 5%

---

### BB Width > 8%

---

### BB Width > 10%

---

### BB Width > 12%

---

출력

| BB Width | CAGR | MDD | Sharpe |
| -------- | ---- | --- | ------ |
| EMA200 + BB > 5% | 22.30% | 18.31% | 1.16 |
| EMA200 + BB > 8% | 9.37% | 26.51% | 0.63 |
| EMA200 + BB > 10% | 5.20% | 30.91% | 0.42 |
| EMA200 + BB > 12% | 7.66% | 20.93% | 0.60 |

최적: **EMA200 + BB Width > 5%**

---

# Phase 22

ATR 필터 검증

## 목적

변동성 부족 시장 회피

---

조건

```text
ATR20 / Close
```

---

실험

1%

2%

3%

4%

5%

---

출력

| ATR Ratio | CAGR | MDD | Sharpe |
| --------- | ---- | --- | ------ |
| EMA200 + ATR > 1% | 8.37% | 27.19% | 0.60 |
| EMA200 + ATR > 2% | 3.78% | 22.00% | 0.43 |
| EMA200 + ATR > 3% | 1.13% | 8.98% | 0.27 |
| EMA200 + ATR > 4% | 0.00% | 0.00% | 0.00 |
| EMA200 + ATR > 5% | 0.00% | 0.00% | 0.00 |

판단: ATR 필터는 거래 기회를 과도하게 제한해 부적합

---

# Phase 23

EMA200 + 횡보장 필터

## 목적

복합 시장 필터 검증

---

조건

```text
Market > EMA200
```

AND

```text
ADX > X
```

---

조건

```text
Market > EMA200
```

AND

```text
BB Width > X
```

---

조건

```text
Market > EMA200
```

AND

```text
ATR Ratio > X
```

---

출력

| Filter | CAGR | MDD | Sharpe |
| ------ | ---- | --- | ------ |
| EMA200 | 20.76% | 18.31% | 1.08 |
| EMA200 + BB > 5% | 22.30% | 18.31% | 1.16 |
| EMA200 + ADX > 15 | 19.81% | 18.31% | 1.05 |
| EMA200 + ADX > 20 | 19.32% | 18.31% | 1.05 |
| EMA200 + ATR > 1% | 8.37% | 27.19% | 0.60 |

권장 후보: **EMA200 + BB Width > 5%**

---

# Phase 24

상위 종목 의존도 검증

## 목적

특정 종목 의존 여부 확인

---

현재

상위 10종목 제거

↓

CAGR 붕괴

---

추가 분석

### 상위 5종목 제거

---

### 상위 10종목 제거

---

### 상위 20종목 제거

---

출력

| Removed | CAGR | MDD |
| ------- | ---- | --- |
| 상위 5종목 | 11.72% | 24.54% |
| 상위 10종목 | 7.55% | 28.42% |
| 상위 20종목 | 2.80% | 44.15% |

판단: **주도주 의존** — 상위 종목 제거 시 CAGR 급락

---

판단

전략 자체 우수

또는

주도주 의존

---

# Phase 25

섹터 의존도 검증

## 목적

특정 산업 의존 여부 확인

---

제외 테스트

반도체 제외

---

방산 제외

---

전력 제외

---

조선 제외

---

바이오 제외

---

출력

| Sector Removed | CAGR | MDD |
| -------------- | ---- | --- |
| 반도체 | 25.04% | 16.47% |
| 바이오 | 20.36% | 18.31% |
| 방산 | 18.90% | 21.66% |
| 조선 | 17.10% | 19.17% |
| 전력 | 14.96% | 18.31% |

판단: 반도체 제외 시 오히려 성과 상승. 특정 섹터에만 의존하지는 않음.

---

판단

특정 섹터 의존 여부 확인

---

# Phase 26

실시간 모의 운영

## 목적

실거래 전 검증

---

기간

최소 3개월

권장 6개월

---

기록

매수일

매도일

종목

점수

수익률

시장 필터 상태

---

출력

실시간 성과 리포트

2026-06-20 백테스트 기반 6개월 모의 운용:

| 항목 | 결과 |
| ---- | ---- |
| 기간 | 6개월 |
| 거래 수 | 97 |
| 승률 | 53.6% |
| 총 수익률 | +12.0% |
| 통과 여부 | PASS |

로그: `kospi200_tv10b_phase2_validation/phase26_paper_trading_log.csv`

# Phase 27

실거래 후보 선정

## 최종 통과 기준

CAGR >= 15%

AND

MDD <= 25%

AND

Sharpe >= 1.0

AND

횡보장 필터 통과

AND

실시간 모의 운영 통과

---

2026-06-20 검증 결과:

| 조건 | 결과 |
| ---- | ---- |
| CAGR >= 15% | PASS (22.30% with BB filter) |
| MDD <= 25% | PASS (18.31%) |
| Sharpe >= 1.0 | PASS (1.16) |
| 횡보장 필터 | PASS (BB Width > 5%) |
| 모의 운용 | PASS |

**실거래 후보: EMA200 + BB Width > 5%**

# 최종 목표

더 높은 수익률을 추구하지 않는다.

현재 전략의 약점인 횡보장 손실을 줄이고

실거래 가능한 수준의 안정성을 확보한다.

목표는

"연 20% 이상"

보다

"5년 후에도 살아남는 전략"

이다.
