"""1일차: d1_buyers_raw.xlsx 데이터 사전용 관측값 집계(읽기 전용).

실행: uv run python scripts/d1_dictionary_stats.py
출력: 열별 결측 수(원본 153행 / buyer_id 중복 제거 150행) · 숫자 열 관측 범위 · 범주 열 값 목록
      → workbench/day1/outputs/d1_data_dictionary.md 의 근거 숫자
"""
import sys

import pandas as pd

sys.stdout.reconfigure(encoding="utf-8")

df = pd.read_excel("data/day1/d1_buyers_raw.xlsx", sheet_name="buyers", dtype=object)
dd = df.drop_duplicates("buyer_id")  # 중복 3행(B047·B094·B114) 제외, 첫 행 유지
print("rows", len(df), "/ dedup", len(dd))

print("\n## 결측 수(원본 / 중복 제거)")
for c in df.columns:
    print(f"{c}: {df[c].isna().sum()} / {dd[c].isna().sum()}")

print("\n## 숫자 열 관측 범위(숫자로 읽히는 값만, 중복 제거 150행)")
num_cols = ["ar_balance", "max_dpd_days", "overdue_amount", "pay_score", "oecd_crc",
            "revenue_usd_fy2025", "current_ratio_fy2025", "debt_to_equity_fy2025",
            "dso_fy2025", "op_margin_fy2025"]
for c in num_cols:
    x = pd.to_numeric(dd[c], errors="coerce")
    text = dd[c].notna() & x.isna()
    print(f"{c}: min={x.min()} median={x.median()} max={x.max()} 음수={int((x < 0).sum())} "
          f"0={int((x == 0).sum())} 텍스트={int(text.sum())}")

print("\n## 재무 지표: 원천·사전에 정의가 있는 경계만 집계(중복 제거 150행)")
cr = pd.to_numeric(dd.current_ratio_fy2025)
de = pd.to_numeric(dd.debt_to_equity_fy2025)
om = pd.to_numeric(dd.op_margin_fy2025)
print("유동비율 < 1.0(요약문 'Current ratio below 1.0'):", int((cr < 1).sum()))
print("부채비율 < 0(사전: 자본잠식):", int((de < 0).sum()))
print("영업이익률 < 0(요약문 'operating loss'):", int((om < 0).sum()))

print("\n## 요약문 숫자 ↔ 숫자 열 대조(중복 제거 150행)")
t = dd.fin_summary_text
rev_t = t.str.extract(r"USD ([\d.]+)M")[0].astype(float)
rev_n = pd.to_numeric(dd.revenue_usd_fy2025) / 1e6
both = rev_t.notna() & rev_n.notna()
print("매출: 대조", int(both.sum()), "건 / 차이 > 0.05M", int(((rev_t - rev_n).abs() > 0.05)[both].sum()))
om_t = t.str.extract(r"(-?[\d.]+)% margin|margin (-?[\d.]+)%|negative \((-?[\d.]+)%\)").astype(float).bfill(axis=1)[0] / 100
both = om_t.notna() & om.notna()
# 요약문은 % 소수 첫째 자리 반올림 → 끝자리 5(예: 0.1375 → 13.7%)는 차이가 정확히 0.0005. 부동소수 오차 1e-9 허용
diff = (om_t - om).abs()[both]
print("영업이익률: 대조", int(both.sum()), "건 / 차이 = 0.0005(반올림 경계)", int(((diff - 0.0005).abs() < 1e-9).sum()),
      "/ 차이 > 0.0005", int((diff > 0.0005 + 1e-9).sum()))
cr_t = t.str.extract(r"Current ratio below 1\.0 \(([\d.]+)\)")[0].astype(float)
both = cr_t.notna() & cr.notna()
print("유동비율: 대조", int(both.sum()), "건 / 차이 > 0.005", int(((cr_t - cr).abs() > 0.005)[both].sum()))

print("\n## ar_balance 통화별 범위(통화가 달라 합계·비교 불가)")
x = pd.to_numeric(dd.ar_balance, errors="coerce")
print(dd.assign(x=x).groupby("ar_currency").x.agg(["count", "min", "median", "max"]).to_string())
print("USD 계열 최대 2건:", dd.assign(x=x)[dd.ar_currency.isin(["USD", "usd", "US$"])]
      .nlargest(2, "x")[["buyer_id", "ar_currency", "x"]].values.tolist())

print("\n## 범주 열 값(중복 제거 150행)")
for c in ["region", "industry", "segment", "buyer_type", "ar_currency", "ksure_insured", "oecd_crc"]:
    print(c, dd[c].map(str).value_counts().to_dict())
print("country 표기 수", dd.country.nunique(), "/ country_code 수", dd.country_code.nunique())
print("payment_terms_raw 표기 수", dd.payment_terms_raw.nunique())
print("buyer_id 범위", dd.buyer_id.min(), "~", dd.buyer_id.max())
