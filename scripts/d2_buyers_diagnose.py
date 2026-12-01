"""2일차: data/checkpoints/d2_start.xlsx buyers 시트 품질 진단(읽기 전용). 고치는 코드는 없다.

실행: uv run python scripts/d2_buyers_diagnose.py
출력: 콘솔 → workbench/day2/outputs/d2_buyers_diagnosis.md 의 근거 숫자
대조: 같은 파일의 dictionary(열 정의) · dirty_list(알려진 문제) · fx_at_ref(환율) 시트, day1 원천
"""
import re
import sys

import pandas as pd

sys.stdout.reconfigure(encoding="utf-8")

SRC = "data/checkpoints/d2_start.xlsx"
D1 = "data/day1/d1_buyers_raw.xlsx"
REF = "2026-08-31"  # dictionary: ar_balance 기준일
BUCKETS = ["ar_current", "ar_1_30", "ar_31_60", "ar_61_90", "ar_91p"]
AMOUNTS = ["ar_balance"] + BUCKETS
FIN = ["current_assets", "current_liabilities", "total_liabilities", "equity",
       "accounts_receivable", "revenue", "operating_income"]
LATE = ["avg_days_late_12m", "avg_dpd_last3m", "avg_dpd_prev3m"]

df = pd.read_excel(SRC, sheet_name="buyers", dtype=object)
print("shape", df.shape)


def to_num(v):
    """진단용 숫자 읽기: 숫자 셀은 그대로, 문자열은 공백·쉼표만 걷어 순수 숫자일 때만. 나머지는 NaN."""
    if pd.isna(v):
        return float("nan")
    if not isinstance(v, str):
        return float(v)
    s = v.strip().replace(",", "")
    return float(s) if re.fullmatch(r"-?\d+(\.\d+)?", s) else float("nan")


def ids(mask, n=None):
    out = df.loc[mask, "buyer_id"].tolist()
    return out if n is None else out[:n]


# 1) 열별 유형·결측·고유값·앞뒤 공백
print("\n## 1. 열별 유형·결측")
for c in df.columns:
    s = df[c]
    types = s.dropna().map(lambda v: type(v).__name__).value_counts().to_dict()
    ws = s.map(lambda v: isinstance(v, str) and v != v.strip()).sum()
    na = ids(s.isna())
    print(f"{c}: types={types} na={len(na)} nunique={s.nunique()} 앞뒤공백={ws}"
          + (f" 결측ID(앞5)={na[:5]}" if na else ""))

# 2) 범주 열 표기
print("\n## 2. 범주 표기")
for c in ["country_code", "region", "payment_method", "currency", "late_30d"]:
    print(c, df[c].map(repr).value_counts().to_dict())
print("oecd_crc", df.oecd_crc.map(repr).value_counts().to_dict())
print("region ↔ country_code 1:N 위반:", (df.groupby("country_code").region.nunique() > 1).sum())
crc = df.groupby("country_code").oecd_crc.agg(lambda s: sorted(set(map(str, s))))
print("국가별 oecd_crc 값:", crc[crc.map(len) > 1].to_dict() or "모두 국가별 1종")
print("'-' 국가:", sorted(df.loc[df.oecd_crc.eq("-"), "country_code"].unique()))
print("국가별 currency 표기:", df.groupby("country_code").currency.agg(lambda s: sorted(set(s))).to_dict())

# 3) 숫자 열 속 문자열(원문 그대로)
print("\n## 3. 숫자 열의 문자열")
num_cols = [c for c in df.columns if c not in ["buyer_id", "country_code", "region", "payment_method", "currency"]]
for c in num_cols:
    t = df[df[c].map(lambda v: isinstance(v, str))]
    if len(t) and c != "oecd_crc":
        print(c, len(t), [(b, repr(v), "순수숫자" if not pd.isna(to_num(v)) else "해석필요")
                          for b, v in zip(t.buyer_id, t[c])])
print("oecd_crc 문자열:", df.oecd_crc.map(lambda v: isinstance(v, str)).sum(), "건, 값", set(df.oecd_crc[df.oecd_crc.map(lambda v: isinstance(v, str))]))

N = df[AMOUNTS].map(to_num)
# 4) 소수점 금액
print("\n## 4. 소수점 금액")
for c in AMOUNTS:
    m = N[c].notna() & (N[c] % 1 != 0)
    if m.any():
        print(c, list(zip(ids(m), N.loc[m, c])))

# 5) 연체 구간 합 = ar_balance ?
print("\n## 5. 연체 구간 합 점검(숫자로 읽히는 행만)")
ok = N.notna().all(axis=1)
diff = (N.ar_balance - N[BUCKETS].sum(axis=1))
print("비교 가능", int(ok.sum()), "/ 불가", int((~ok).sum()), ids(~ok))
bad = ok & (diff.abs() > 0.5)
print("불일치", int(bad.sum()))
for i in df.index[bad]:
    print("  ", df.buyer_id[i], repr(df.ar_balance[i]), df.currency[i], "balance", N.ar_balance[i], "구간합", N.loc[i, BUCKETS].sum(),
          "비율", round(N.ar_balance[i] / N.loc[i, BUCKETS].sum(), 3) if N.loc[i, BUCKETS].sum() else "-")
neg = (N < 0).any(axis=1)
print("음수 금액 행:", ids(neg))

# 6) max_dpd ↔ 가장 오래된 연체 구간
print("\n## 6. max_dpd ↔ 구간")
dpd = df.max_dpd.map(to_num)


def bucket_of(d):
    return "ar_current" if d <= 0 else "ar_1_30" if d <= 30 else "ar_31_60" if d <= 60 else "ar_61_90" if d <= 90 else "ar_91p"


def oldest(i):
    nz = [b for b in BUCKETS if N.loc[i, b] and N.loc[i, b] > 0]
    return nz[-1] if nz else None


mism = []
for i in df.index:
    if pd.isna(N.loc[i, BUCKETS]).any():
        continue
    exp, got = bucket_of(dpd[i]), oldest(i)
    if got is None:  # 잔액 0이면 max_dpd도 0이어야
        if dpd[i] != 0:
            mism.append((df.buyer_id[i], dpd[i], "잔액0"))
    elif exp != got and not (exp == "ar_current" and got == "ar_current"):
        mism.append((df.buyer_id[i], dpd[i], f"기대 {exp} / 실제 최고 구간 {got}"))
print("불일치", len(mism), mism)
print("max_dpd>0 바이어", int((dpd > 0).sum()), "/ 91일+", ids(dpd > 90))

# 7) 건수 논리 · 지연 지표 결측
print("\n## 7. 건수·지연 지표")
inv, late = df.invoices_12m.map(to_num), df.late_invoices_12m.map(to_num)
print("late > invoices:", ids(late > inv))
print("dispute > invoices:", ids(df.dispute_cnt_12m.map(to_num) > inv))
for c in LATE:
    m = df[c].isna()
    print(c, "결측", int(m.sum()), "| 그중 invoices_12m=0", int((m & (inv == 0)).sum()),
          "| invoices>0인데 결측", ids(m & (inv > 0), 8), "| 음수", ids(df[c].map(to_num) < 0))
print("invoices_12m=0 바이어 수", int((inv == 0).sum()), "→ 그중 avg_days_late_12m 결측",
      int((inv.eq(0) & df.avg_days_late_12m.isna()).sum()))
print("결제방식별 invoices_12m=0:", df[inv == 0].payment_method.value_counts().to_dict())
print("late_invoices>0 인데 avg_days_late_12m=0:", ids((late > 0) & (df.avg_days_late_12m.map(to_num) == 0)))

# 8) 재무
print("\n## 8. 재무")
F = df[FIN].map(to_num)
print("결측 패턴(열 묶음):", F.isna().apply(lambda r: tuple(c for c in FIN if r[c]), axis=1).map(len).value_counts().sort_index().to_dict())
allna = F.isna().all(axis=1)
print("재무 7열 모두 결측:", int(allna.sum()), ids(allna))
print("equity ≤ 0:", list(zip(ids(F.equity <= 0), F.equity[F.equity <= 0])))
print("operating_income < 0:", int((F.operating_income < 0).sum()))
for c in FIN:
    s = F[c].dropna()
    print(f"  {c}: min {s.min():,.0f} / 중앙 {s.median():,.0f} / max {s.max():,.0f} / 0값 {int((s == 0).sum())}")
print("AR > revenue:", ids(F.accounts_receivable > F.revenue))
print("current_liab > total_liab:", ids(F.current_liabilities > F.total_liabilities))
crc_num = pd.to_numeric(df.oecd_crc, errors="coerce")
grp = pd.Series(["미분류(-)" if v == "-" else ("CRC≥3" if crc_num[i] >= 3 else "CRC 0~2")
                 for i, v in df.oecd_crc.items()])
anyna = F.isna().any(axis=1)
print("재무 결측 1개 이상 비율(국가위험 그룹별):",
      {g: f"{int(anyna[grp == g].sum())}/{int((grp == g).sum())}" for g in grp.unique()})

# 9) 단위 의심: USD 환산 잔액 > 신용한도 × 10
print("\n## 9. 단위 의심(잔액 USD 환산 > 한도×10)")
fx = pd.read_excel(SRC, sheet_name="fx_at_ref")
fx = fx[fx.ref_date == REF].set_index("ccy").krw_close
usd_per = {"USD": 1.0, "EUR": fx["EUR"] / fx["USD"], "CNY": fx["CNY"] / fx["USD"], "JPY": fx["JPY100"] / 100 / fx["USD"]}
print("환율(USD per 1 단위, 2026-08-31):", {k: round(v, 6) for k, v in usd_per.items()})
# 진단용 임시 해석(정제 아님 — 정식 통일은 map_ccy 시트를 채워서 한다)
ccy_guess = df.currency.str.strip().str.upper().replace({"US$": "USD", "EURO": "EUR", "RMB": "CNY", "YEN": "JPY"})
print("진단용 통화 해석 후:", ccy_guess.value_counts().to_dict())
lim = df.credit_limit_usd.map(to_num)
usd = N.ar_balance * ccy_guess.map(usd_per)
r = usd / lim
print("환산 불가(통화 미해석/금액 해석필요):", ids(usd.isna()))
flag = r > 10
for i in df.index[flag]:
    print("  ", df.buyer_id[i], repr(df.ar_balance[i]), df.currency[i], f"USD≈{usd[i]:,.0f}", f"한도 {lim[i]:,.0f}", f"×{r[i]:.1f}")
print("> 10배 바이어 수:", int(flag.sum()))
print("한도 대비 배율 상위 8:", [(df.buyer_id[i], round(r[i], 1)) for i in r.sort_values(ascending=False).index[:8]])

# 10) day1 원천과 대조(참고)
print("\n## 10. day1 원천 대조")
d1 = pd.read_excel(D1, sheet_name="buyers", dtype=object).drop_duplicates("buyer_id")
m = df.merge(d1[["buyer_id", "country_code", "ar_currency"]], on="buyer_id", how="outer", suffixes=("", "_d1"), indicator=True)
print("ID 일치:", m._merge.value_counts().to_dict())
print("country_code 불일치:", m.loc[m.country_code != m.country_code_d1, ["buyer_id", "country_code", "country_code_d1"]].values.tolist())
