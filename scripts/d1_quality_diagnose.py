"""1일차: d1_buyers_raw.xlsx 품질 진단(읽기 전용). 원본은 수정하지 않고, 고치는 코드도 없다.

실행: uv run python scripts/d1_quality_diagnose.py
출력: 콘솔에 열별 유형·결측·표기 이상 집계 → workbench/day1/outputs/d1_quality_report.md 의 근거 숫자
"""
import re
import sys

import pandas as pd

sys.stdout.reconfigure(encoding="utf-8")

SRC = "data/day1/d1_buyers_raw.xlsx"
DICT = "data/data_dictionary.xlsx"

df = pd.read_excel(SRC, sheet_name="buyers", dtype=object)
print("shape", df.shape)

# 1) 열별 파이썬 유형 분포 · 결측 수
print("\n## 열별 유형·결측")
for c in df.columns:
    s = df[c]
    types = s.dropna().map(lambda v: type(v).__name__).value_counts().to_dict()
    lead_trail = s.map(lambda v: isinstance(v, str) and v != v.strip()).sum()
    print(f"{c}: na={s.isna().sum()} nunique={s.nunique()} types={types} 앞뒤공백={lead_trail}")

# 2) 중복
print("\n## 중복")
print("완전 중복 행:", df.duplicated(keep=False).sum())
print(df[df.duplicated(keep=False)][["buyer_id", "buyer_name"]].to_string())
print("buyer_id 중복:")
print(df[df.buyer_id.duplicated(keep=False)][["buyer_id", "buyer_name", "since_date"]].to_string())
print("고유 buyer_id:", df.buyer_id.nunique())

# 3) 숫자처럼 보이는 글자(숫자 열에 str로 들어온 값)
print("\n## 숫자 열의 텍스트 값")
for c in ["ar_balance", "max_dpd_days", "overdue_amount", "oecd_crc"]:
    t = df[df[c].map(lambda v: isinstance(v, str))]
    print(c, len(t), list(zip(t.buyer_id, t[c])))

# 4) 날짜 형식
print("\n## since_date 형식")
pats = {
    "YYYY-MM-DD": r"^\d{4}-\d{2}-\d{2}$",
    "YYYY.M.D": r"^\d{4}\.\d{1,2}\.\d{1,2}$",
    "DD/MM/YYYY": r"^\d{2}/\d{2}/\d{4}$",
    "Mon D YYYY": r"^[A-Z][a-z]{2} \d{1,2} \d{4}$",
}
fmt = df.since_date.map(lambda v: next((k for k, p in pats.items() if re.match(p, str(v))), "기타"))
print(fmt.value_counts().to_string())
for k in pats:
    print(k, "예:", df.since_date[fmt == k].head(3).tolist())
sl = df.since_date[fmt == "DD/MM/YYYY"]
a, b = sl.str[:2].astype(int), sl.str[3:5].astype(int)
print("슬래시형: 앞자리>12", (a > 12).sum(), "/ 뒷자리>12", (b > 12).sum(), "/ 둘 다 ≤12(모호)", ((a <= 12) & (b <= 12)).sum())

# 5) 범주 열 표기
print("\n## 범주 표기")
print(df.groupby("country_code").country.unique().to_string())
print(df.ar_currency.value_counts().to_string())
print(df.oecd_crc.map(str).value_counts().to_string())

# 6) 결제조건: 데이터 사전 payment_terms_map(TRIM·UPPER) 대조
print("\n## payment_terms_raw")
m = pd.read_excel(DICT, sheet_name="payment_terms_map", header=2)
keys = set(m["raw_upper"].dropna())
pt = df.payment_terms_raw
print("원천 고유 표기:", pt.nunique(), "/ TRIM·UPPER 후:", pt.str.strip().str.upper().nunique())
miss = pt[~pt.str.strip().str.upper().isin(keys)]
print("코드표에 없는 표기:", len(miss), miss.value_counts().to_dict())

# 7) 논리 점검
print("\n## 논리 점검")
num = lambda v: pd.to_numeric(v, errors="coerce")  # noqa: E731
nr = df.fin_summary_text.str.contains("not received")
print("재무 미수령 문장", nr.sum(), "/ revenue 결측", df.revenue_usd_fy2025.isna().sum(),
      "/ 둘이 어긋난 행", (nr != df.revenue_usd_fy2025.isna()).sum())
print("pay_score < 50:", df[num(df.pay_score) < 50][["buyer_id", "pay_score", "max_dpd_days"]].values.tolist())
print("부채비율 음수:", df[num(df.debt_to_equity_fy2025) < 0].buyer_id.tolist())
print("industry 결측:", df[df.industry.isna()].buyer_id.tolist())
print("소수점 금액:", df[df.ar_balance.map(lambda v: isinstance(v, float) and v == v and v != int(v))][["buyer_id", "ar_balance", "overdue_amount"]].values.tolist())
