# 2일차 정제 전·후 비교(dq_report)

- 입력(읽기만): `data/checkpoints/d2_start.xlsx` 시트 `buyers` · `fx_at_ref`, `data/checkpoints/fx_krw_daily.csv`
- 규칙: `workbench/day2/rules/정제규칙.md` 1–7칸 · 코드: `scripts/clean_buyers.py`(`uv run python scripts/clean_buyers.py`)
- 결과: `workbench/day2/outputs/d2_buyers_clean.csv` — 150행 × 25열, buyer_id 유일 True
- 이 보고서의 숫자는 모두 스크립트가 계산해 쓴 값입니다.

## 1. 전·후 건수

| 항목 | 전(원본) | 후(정제) | 처리(규칙) |
|---|---:|---:|---|
| 통화 표기 종류 | 9 | 4 | R1 TRIM·UPPER 후 매핑 |
| 금액 열에 글자 섞인 칸 | 13 | 0 | R2 공백·쉼표·통화 글자 제거, k ×1,000 |
| 단위 의심(USD 잔액 > 한도 ×10) | 1 | 0 | R4 unit_flag=1 후 ÷1,000 |
| 재무 5항목 중 빈칸 있는 바이어 | 47 | 47 (fin_missing=1) | R3 원값은 채우지 않고 플래그 |
| 비율 4열 빈칸 합계 | 151 | 2 | R3 중위수 대체, R5 자본잠식 빈칸은 유지 |
| oecd_crc `-` | 57 | 0 (country_risk=0, crc_unclassified=1) | R6 |
| 자본잠식(자기자본 ≤ 0) | 2 | 2 (neg_equity=1, D/E 빈칸) | R5 |

### 통화 표기 → ccy_clean

| 원천 표기 | 건수 | ccy_clean |
|---|---:|---|
| `USD` | 81 | USD |
| `EUR` | 18 | EUR |
| `US$` | 15 | USD |
| `usd` | 14 | USD |
| `JPY` | 8 | JPY |
| `CNY` | 5 | CNY |
| `euro` | 5 | EUR |
| `RMB` | 2 | CNY |
| `yen` | 2 | JPY |

ccy_clean 분포: USD 110 · EUR 23 · JPY 10 · CNY 7

### 글자 섞인 금액 칸(원문 → 숫자)

| buyer_id | 열 | 원문 | 숫자 |
|---|---|---|---:|
| B005 | ar_balance | ` 195900 ` | 195,900.00 |
| B009 | ar_balance | `CNY 317,000` | 317,000.00 |
| B015 | ar_balance | `7,680` | 7,680.00 |
| B034 | ar_balance | `200,520` | 200,520.00 |
| B043 | ar_balance | `155,200 CNY` | 155,200.00 |
| B083 | ar_balance | `2,200` | 2,200.00 |
| B086 | ar_balance | `EUR 143,620` | 143,620.00 |
| B114 | ar_balance | ` 1458000 ` | 1,458,000.00 |
| B141 | ar_balance | `47.0k` | 47,000.00 |
| B076 | ar_current | `51,970` | 51,970.00 |
| B091 | ar_current | `7,980` | 7,980.00 |
| B008 | ar_1_30 | `6,850` | 6,850.00 |
| B072 | ar_1_30 | `8,320` | 8,320.00 |

### 단위 의심(R4)

| buyer_id | 통화 | 원래 잔액 | 환산(÷전) USD | 한도 USD | 배율 | amt_num(후) | ar_balance_usd(후) |
|---|---|---:|---:|---:|---:|---:|---:|
| B072 | EUR | 8,320,000 | 9,665,368.17 | 10,000 | 966.5 | 8,320.00 | 9,665.37 |

## 2. 결측 대체(R3)

| 비율 열 | 계산식 | 빈칸(대체 전) | 대체 전 150행 중위수 | 채운 칸 | 남은 빈칸 |
|---|---|---:|---:|---:|---:|
| current_ratio | 유동자산 ÷ 유동부채 (빈칸 원인: 유동자산 · 유동부채) | 39 | 1.4218 | 39 | 0 |
| debt_to_equity | 총부채 ÷ 자기자본 (빈칸 원인: 총부채 · 자기자본(+자본잠식)) | 36 | 1.4579 | 34 | 2 |
| dso_buyer | 매출채권 ÷ 매출 × 365 (빈칸 원인: 매출채권 · 매출) | 39 | 66.4395 | 39 | 0 |
| op_margin | 영업이익 ÷ 매출 (빈칸 원인: 영업이익 · 매출) | 37 | 0.0654 | 37 | 0 |

- fin_missing=1: 47곳(유동자산·유동부채·총부채·자기자본·매출 중 하나라도 빈칸)
- 남은 빈칸은 자본잠식 바이어의 debt_to_equity(B013, B048)뿐입니다.

## 3. 환율(R7)

| 통화 | 1단위당 USD(기준일 2026-08-31) | fx_chg_30d | fx_chg_30d_lag30 | 30일 전 관측일 | 60일 전 관측일 |
|---|---:|---:|---:|---|---|
| USD | 1.000000 | -0.0477 | -0.0658 | 2026-07-31 | 2026-07-02 |
| EUR | 1.161703 | -0.0396 | -0.0600 | 2026-07-31 | 2026-07-02 |
| CNY | 0.148818 | -0.0433 | -0.0606 | 2026-07-31 | 2026-07-02 |
| JPY | 0.006260 | -0.0512 | -0.0556 | 2026-07-31 | 2026-07-02 |

- JPY는 fx_at_ref·fx_krw_daily 모두 100엔 기준이라 1엔당 USD는 ÷100 했습니다. 변화율은 단위와 무관합니다.

## 4. 정제 후 결측(빈칸) 현황

| 열 | 빈칸 | 이유 |
|---|---:|---|
| pct_current | 51 | 미결 잔액(5개 구간 합)이 0 |
| pct_ar_31p | 51 | 미결 잔액이 0 |
| pct_91plus | 51 | 미결 잔액이 0 |
| avg_days_late | 11 | 외상 거래 0건(채우지 않음) |
| late_ratio | 11 | 외상 거래 0건 |
| dpd_trend | 55 | 최근·직전 3개월 평균 DPD 중 하나라도 빈칸 |
| dispute_ratio | 11 | 외상 거래 0건 |
| debt_to_equity | 2 | 자본잠식(R5) |

## 5. 규칙 문서에 없던 파생 열 정의(이 스크립트에서 정함 · 확인 필요)

| 열 | 정의 |
|---|---|
| ccy_clean · amt_num | R1 통화 · R2/R4를 거친 ar_balance(청구 통화) |
| pct_current · pct_ar_31p · pct_91plus | 해당 구간 잔액 ÷ 5개 구간 합. 합이 0이면 빈칸 |
| avg_days_late | avg_days_late_12m 그대로 |
| late_ratio · dispute_ratio | late_invoices_12m · dispute_cnt_12m ÷ invoices_12m. 0건이면 빈칸 |
| dpd_trend | avg_dpd_last3m − avg_dpd_prev3m(+면 악화). 한쪽이라도 빈칸이면 빈칸 |
| late_30d | 원본 그대로(미래 라벨, 특성 계산에 쓰지 않음) |
