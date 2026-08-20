# Hybrid 전략 상위 3개 유니버스 심층 분석

## 목적

현재 유니버스 비교 결과

1위 KOSPI200_TV_10B

2위 AVAILABLE_MARKET

3위 TV_TOP_300

으로 확인되었다.

현재 단계에서는 새로운 전략을 추가하지 않는다.

목표는

"왜 이 3개가 좋은 결과를 냈는가?"

를 분석하는 것이다.

## 2026-06-20 추가 분석 결과

요청에 따라 우선 아래 2개 유니버스를 심층 비교했다.

1. `KOSPI200_TV_10B`
2. `AVAILABLE_MARKET`

분석 프로그램:

```powershell
python run_hybrid_deep_analysis.py --results-dir hybrid_universe_results --out-dir hybrid_deep_analysis --universes KOSPI200_TV_10B AVAILABLE_MARKET
```

생성 파일:

* `hybrid_deep_analysis/final_comparison.csv`
* `hybrid_deep_analysis/yearly_pivot.csv`
* `hybrid_deep_analysis/overview.csv`
* `hybrid_deep_analysis/exit_reasons.csv`
* `hybrid_deep_analysis/top_contributors.csv`
* `hybrid_deep_analysis/trading_value_stats.csv`
* `hybrid_deep_analysis/score_distribution.csv`
* `hybrid_deep_analysis/analysis_report.md`

핵심 결론:

`KOSPI200_TV_10B`가 `AVAILABLE_MARKET`보다 CAGR, MDD, Sharpe, Profit Factor가 모두 우수했다.

특히 20일 평균 거래대금 100억 이상 필터가 손실 구간을 줄이고 수익 품질을 높인 것으로 보인다.

---

# 분석 원칙

## 금지

* 새로운 지표 추가
* AI 모델 추가
* 전략 변경
* 점수 로직 변경

---

## 허용

* 데이터 분석
* 성과 비교
* 원인 분석

---

# 분석 1

연도별 성과 비교

## 목적

특정 연도 운빨 여부 확인

---

각 유니버스별

연도 수익률 출력

예시

| Year | KOSPI200_TV_10B | AVAILABLE_MARKET | TV_TOP_300 |
| ---- | --------------- | ---------------- | ---------- |
| 2019 | 0.48% | 2.48% | |
| 2020 | 23.61% | 24.06% | |
| 2021 | 3.02% | 14.07% | |
| 2022 | -4.23% | -3.82% | |
| 2023 | 82.09% | 70.57% | |
| 2024 | -20.69% | -18.61% | |
| 2025 | 5.25% | -8.29% | |
| 2026 | 64.15% | 54.44% | |

---

확인할 내용

### 좋은 결과

대부분 연도 플러스

---

### 나쁜 결과

특정 1~2년에만 집중

---

# 분석 2

MDD 발생 시점

## 목적

어떤 시장에서 손실이 발생했는지 확인

---

출력

| Universe | MDD Start | MDD End | MDD |
| -------- | --------- | ------- | --- |
| KOSPI200_TV_10B | 2023-12-28 | 2024-10-24 | 22.85% |
| AVAILABLE_MARKET | 2023-12-28 | 2025-10-14 | 27.51% |

---

추가 분석

MDD 기간 동안

시장 필터 상태

보유 종목

섹터

확인

---

# 분석 3

보유 종목 수

## 목적

실제 자금 집중도 확인

---

출력

| Universe | Avg Positions |
| -------- | ------------- |
| KOSPI200_TV_10B | 1.49 |
| AVAILABLE_MARKET | 1.53 |

---

확인

평균

최소

최대

---

# 분석 4

평균 보유 기간

## 목적

전략 성격 파악

---

출력

| Universe | Avg Holding Days |
| -------- | ---------------- |
| KOSPI200_TV_10B | 6.22 |
| AVAILABLE_MARKET | 6.19 |

---

판단

5일 이하

매우 단기

---

10~20일

중기 추세

---

20일 이상

장기 추세

---

# 분석 5

매도 사유 분석

## 목적

수익 발생 원인 확인

---

출력

| Exit Reason | Count |
| ----------- | ----- |
| KOSPI200_TV_10B / rebalance | 550 |
| KOSPI200_TV_10B / stop_loss | 53 |
| KOSPI200_TV_10B / trailing_stop | 12 |
| AVAILABLE_MARKET / rebalance | 563 |
| AVAILABLE_MARKET / stop_loss | 57 |
| AVAILABLE_MARKET / trailing_stop | 16 |

---

분석

리밸런싱

손절

트레일링

시장 필터

비율 계산

---

확인

현재 전략이

손절 중심인지

추세 중심인지

확인

---

# 분석 6

최고 기여 종목

## 목적

특정 종목 의존도 확인

---

출력

상위 30종목

| Rank | Symbol | Total Profit |
| ---- | ------ | ------------ |
| 1 | 071970 | 3,011,511 |
| 2 | 047040 | 2,846,822 |
| 3 | 011070 | 2,382,558 |
| 4 | 298040 | 2,335,856 |
| 5 | 064400 | 1,590,321 |

상위 1개 종목의 이익 비중은 약 6.7%로, 특정 한 종목 의존도는 높지 않다.

---

확인

특정 종목 의존 여부

---

예시

한 종목이

전체 수익의 30%

이상

차지하면 위험

---

# 분석 7

섹터 분석

## 목적

어떤 산업군이 성과를 만들었는지 확인

---

출력

| Sector | Total Profit |
| ------ | ------------ |
| UNKNOWN | 24,034,146 |

현재 `sector_map.csv`가 없어서 섹터 분석은 수행하지 못했다.

섹터 분석을 하려면 아래 형식의 파일이 필요하다.

```csv
symbol,sector
005930,반도체
000660,반도체
```

---

예상 후보

반도체

방산

전력

조선

AI

바이오

---

# 분석 8

거래대금 분석

## 목적

1등 유니버스 원인 확인

---

출력

보유 종목들의

평균 거래대금

분포

분석 결과:

| Universe | Mean | Median | Min | Max |
| -------- | ---- | ------ | --- | --- |
| KOSPI200_TV_10B | 858억 | 312억 | 50억 | 36,083억 |
| AVAILABLE_MARKET | 718억 | 282억 | 50억 | 17,834억 |

`KOSPI200_TV_10B`는 진입 당시 평균/중앙 거래대금이 더 높다.

이는 100억 유동성 필터가 실제 성과 개선에 기여했을 가능성을 높인다.

---

비교

KOSPI200

vs

KOSPI200_TV_10B

---

확인

100억 필터가

실제 성과에 기여했는지

분석

---

# 분석 9

점수 분포 분석

## 목적

변곡점 점수 품질 확인

---

출력

매수 당시 점수

분포

---

예시

| Score Range | Count |
| ----------- | ----- |
| 50~60       | 0 |
| 60~70       | KOSPI200_TV_10B 118 / AVAILABLE_MARKET 126 |
| 70~80       | KOSPI200_TV_10B 181 / AVAILABLE_MARKET 176 |
| 80~90       | KOSPI200_TV_10B 201 / AVAILABLE_MARKET 213 |
| 90~100      | KOSPI200_TV_10B 81 / AVAILABLE_MARKET 85 |

점수별 평균 수익률:

| Score Range | KOSPI200_TV_10B | AVAILABLE_MARKET |
| ----------- | --------------- | ---------------- |
| 60~70 | 1.20% | 0.81% |
| 70~80 | 1.32% | 1.28% |
| 80~90 | 1.38% | 1.60% |
| 90~100 | 0.41% | -0.19% |

90점 이상 구간의 성과가 오히려 약해 과열 점수 구간에 대한 추가 점검이 필요하다.

---

추가

점수별 평균 수익률

출력

---

확인

높은 점수가

실제로 더 높은 수익을 내는지

검증

---

# 분석 10

시장 필터 분석

## 목적

시장 필터 기여도 확인

---

출력

| Universe | Market Filter ON Days | OFF Days |
| -------- | --------------------- | -------- |
| KOSPI200_TV_10B | 745 | 1087 |
| AVAILABLE_MARKET | 742 | 1090 |

---

추가

시장 필터 OFF 기간 동안

회피한 손실 계산

---

# 분석 11

상위 3개 유니버스 비교

최종 표

| Metric              | KOSPI200_TV_10B | AVAILABLE_MARKET | TV_TOP_300 |
| ------------------- | --------------- | ---------------- | ---------- |
| CAGR                | 16.68% | 15.00% | |
| MDD                 | 22.85% | 27.51% | |
| Sharpe              | 0.94 | 0.84 | |
| PF                  | 1.50 | 1.40 | |
| Win Rate            | 51.06% | 50.94% | |
| Avg Holding Days    | 6.22 | 6.19 | |
| Avg Positions       | 1.49 | 1.53 | |
| Trades              | 615 | 636 | |
| Market Filter Usage | 40.67% | 40.50% | |

---

# 최종 목표

현재 목표는

더 복잡한 전략을 만드는 것이 아니다.

1위 전략이 왜 좋은 성과를 냈는지 이해하는 것이다.

원인을 이해하지 못한 상태에서 전략을 추가하면 과최적화 가능성이 높아진다.

분석 결과를 기반으로

실제로 성과에 기여한 요소

(거래대금 필터, 시장 필터, 섹터 효과, 점수 품질)

를 식별한 후 다음 실험을 진행한다.
