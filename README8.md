# Market Feature Research

# 목적

현재 Hybrid 전략은

리밸런스일 종가 체결에서는 우수한 성과를 보였지만,

다음 거래일 시가 체결에서는 성과가 크게 감소하였다.

연구 결과,

전략 자체보다

입력 정보(Feature)가 부족한 것이

주요 원인일 가능성이 높다.

따라서

새로운 전략을 개발하지 않는다.

새로운 Feature를 연구한다.

---

# 연구 원칙

Feature 하나만 추가한다.

추가한 Feature는

반드시 단독으로 예측력을 검증한다.

예측력이 없는 Feature는

절대로 전략에 포함하지 않는다.

전략을 먼저 만들지 않는다.

Feature를 먼저 검증한다.

---

# 최종 목표

다음 거래일 시가 체결에서도

유효한 Feature를 찾는다.

Feature의 조합으로

실전 전략을 만든다.

---

# 연구 순서

## Phase 1

Feature Database 구축

새 프로젝트

FeatureResearch/

생성

모든 Feature를

독립적으로 관리한다.

---

## Phase 2

Feature 추가

다음 Feature를 구현한다.

### Price

- Gap %
- Gap Direction
- Previous Day Return
- 5일 수익률
- 20일 수익률
- 60일 수익률

---

### Trend

- EMA20
- EMA60
- EMA120
- EMA200

- EMA Slope

- EMA Distance

---

### Momentum

- RSI

- MACD

- ROC

- Price Velocity

- Price Acceleration

---

### Volatility

- ATR

- ATR Ratio

- BB Width

- Historical Volatility

---

### Volume

- 거래량 비율

- 거래대금

- OBV

- VWAP Distance

---

### Market

- KOSPI Return

- KOSDAQ Return

- Market Breadth

- Advance / Decline Ratio

- EMA200 Market Filter

---

### Sector

- 섹터 수익률

- 섹터 상대강도

- 업종 Momentum

---

### External Market

(전날 장 종료 전에 알 수 있는 정보만 사용)

- S&P500

- Nasdaq

- Russell2000

- SOX

- VIX

- USD/KRW

- DXY

- 미국 10년 국채금리

- WTI

- Gold

- KOSPI200 야간선물

---

## Phase 3

Feature Validation

각 Feature마다

다음을 계산한다.

### Information Coefficient (IC)

Spearman Rank Correlation

Feature

↓

다음 거래일 수익률

---

### Pearson Correlation

---

### Mutual Information

---

### Quantile Test

Feature를

10분위로 나눈다.

각 분위별

평균 수익률 계산

---

### Hit Ratio

Feature 상위 20%

↓

다음날 상승 확률

---

### Stability

연도별 IC

2019

2020

...

2026

---

## Phase 4

Feature Ranking

모든 Feature를

예측력 순으로 정렬한다.

출력

| Rank | Feature | IC | Hit Rate | Stability |
|------|---------|----|----------|-----------|

---

## Phase 5

Feature Selection

예측력이 높은 Feature만 선정한다.

중복 Feature 제거

상관관계 높은 Feature 제거

(예: EMA20과 EMA21)

---

## Phase 6

Feature Combination

선정된 Feature만 조합한다.

예시

EMA200

+

ATR Ratio

+

SOX

+

VIX

+

Market Breadth

↓

새로운 전략 생성

---

# 검증 방법

모든 Feature는

단독 검증

↓

조합 검증

↓

백테스트

순서로 진행한다.

---

# 출력

각 Feature마다

- IC
- Pearson
- Mutual Information
- Quantile Return
- Hit Ratio
- 연도별 안정성
- Feature Importance

를 CSV와 Markdown 보고서로 저장한다.

---

# 최종 목표

좋은 전략을 만드는 것이 아니라

좋은 Feature를 찾는 것이다.

좋은 Feature가 모이면

전략은 자연스럽게 만들어진다.