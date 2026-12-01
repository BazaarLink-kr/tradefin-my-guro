"""2일차: d2_start.xlsx buyers 시트 → 정제 결과(25열) + 전·후 비교 보고서.

실행: uv run python scripts/clean_buyers.py
규칙: workbench/day2/rules/정제규칙.md 1–7칸 (칸 번호를 주석에 R1~R7로 단다)
입력(읽기만): data/checkpoints/d2_start.xlsx (buyers · fx_at_ref) · data/checkpoints/fx_krw_daily.csv
출력: workbench/day2/outputs/d2_buyers_clean.csv · workbench/day2/outputs/dq_report.md

규칙 문서에 없는 파생 열의 정의(아래 상수와 보고서에 같이 적는다)
  pct_current / pct_ar_31p / pct_91plus = 구간 잔액 ÷ 5개 구간 합(미결 잔액). 합이 0이면 빈칸
  avg_days_late = avg_days_late_12m 그대로(외상 거래 0건이면 빈칸 유지 — 채우지 않음)
  late_ratio = late_invoices_12m ÷ invoices_12m, dispute_ratio = dispute_cnt_12m ÷ invoices_12m (0건이면 빈칸)
  dpd_trend = avg_dpd_last3m − avg_dpd_prev3m (+면 악화, 한쪽이라도 빈칸이면 빈칸)
"""
import re
import sys
from pathlib import Path

import pandas as pd

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data/checkpoints/d2_start.xlsx"
FX_DAILY = ROOT / "data/checkpoints/fx_krw_daily.csv"
OUT_DIR = ROOT / "workbench/day2/outputs"
OUT_CSV = OUT_DIR / "d2_buyers_clean.csv"
OUT_MD = OUT_DIR / "dq_report.md"

REF = pd.Timestamp("2026-08-31")  # 기준일(AsOf)
BUCKETS = ["ar_current", "ar_1_30", "ar_31_60", "ar_61_90", "ar_91p"]
AMOUNTS = ["ar_balance"] + BUCKETS
FIN_MISSING_COLS = ["current_assets", "current_liabilities", "total_liabilities", "equity", "revenue"]
RATIOS = ["current_ratio", "debt_to_equity", "dso_buyer", "op_margin"]
UNIT_MULT = 10       # R4: 잔액(USD) > 한도 × 10 이면 단위 의심
UNIT_DIV = 1_000     # R4: 단위 의심이면 ÷1,000
# R1: map_ccy 시트가 비어 있어(헤더만) 매핑표를 여기에 둔다. 키 = TRIM·UPPER 한 원천 표기
MAP_CCY = {"USD": "USD", "US$": "USD", "EUR": "EUR", "EURO": "EUR", "JPY": "JPY", "YEN": "JPY",
           "CNY": "CNY", "RMB": "CNY"}
FX_CCY = {"USD": "USD", "EUR": "EUR", "CNY": "CNY", "JPY": "JPY100"}       # fx_at_ref의 ccy
FX_DAILY_COL = {"USD": "usd_krw", "EUR": "eur_krw", "CNY": "cny_krw", "JPY": "jpy100_krw"}
FX_UNIT = {"USD": 1, "EUR": 1, "CNY": 1, "JPY": 100}                         # 엔화는 100엔 단위

COLUMNS = ["buyer_id", "payment_method", "ccy_clean", "amt_num", "ar_balance_usd", "pct_current",
           "pct_ar_31p", "pct_91plus", "max_dpd", "avg_days_late", "late_ratio", "dpd_trend",
           "dispute_ratio", "current_ratio", "debt_to_equity", "dso_buyer", "op_margin", "fin_missing",
           "neg_equity", "country_risk", "crc_unclassified", "unit_flag", "fx_chg_30d",
           "fx_chg_30d_lag30", "late_30d"]


def parse_amount(v):
    """R2: 금액 셀 → 숫자. 공백·쉼표·통화 글자(앞/뒤) 제거, k = ×1,000. 해석 못 하면 멈춘다."""
    if pd.isna(v):
        return float("nan")
    if not isinstance(v, str):
        return float(v)
    s = v.strip().replace(",", "")
    s = re.sub(r"^(USD|EUR|CNY|JPY)\s*|\s*(USD|EUR|CNY|JPY)$", "", s, flags=re.I).strip()
    m = re.fullmatch(r"(-?\d+(?:\.\d+)?)([kK]?)", s)
    if not m:
        raise ValueError(f"금액 해석 불가: {v!r}")
    return float(m.group(1)) * (1000 if m.group(2) else 1)


def safe_div(a, b):
    return (a / b).where(b != 0)


def fx_on_or_before(series, day):
    """day 당일 값, 없으면 직전 영업일 값."""
    s = series[:day]
    return s.iloc[-1]


def main():
    raw = pd.read_excel(SRC, sheet_name="buyers", dtype=object)  # 읽기만
    fx_ref = pd.read_excel(SRC, sheet_name="fx_at_ref")
    fx_ref = fx_ref[pd.to_datetime(fx_ref.ref_date) == REF].set_index("ccy")
    daily = pd.read_csv(FX_DAILY, encoding="utf-8-sig", parse_dates=["date"]).set_index("date").sort_index()
    out = pd.DataFrame({"buyer_id": raw.buyer_id, "payment_method": raw.payment_method})

    # R1 통화
    key = raw.currency.str.strip().str.upper()
    unknown = sorted(set(key) - set(MAP_CCY))
    if unknown:
        raise ValueError(f"MAP_CCY에 없는 통화 표기: {unknown}")
    out["ccy_clean"] = key.map(MAP_CCY)

    # R2 숫자 변환
    num = raw[AMOUNTS].map(parse_amount)

    # R7 환율: 기준일 krw_close로 1 통화단위당 USD
    usd_krw = fx_ref.loc["USD", "krw_close"]
    usd_per_unit = {c: fx_ref.loc[FX_CCY[c], "krw_close"] / FX_UNIT[c] / usd_krw for c in FX_CCY}
    rate = out.ccy_clean.map(usd_per_unit)

    # R4 단위 의심(변환 후 · 환산 후 비교)
    limit = pd.to_numeric(raw.credit_limit_usd)
    unit = num.ar_balance * rate > limit * UNIT_MULT
    out["amt_num"] = num.ar_balance.where(~unit, num.ar_balance / UNIT_DIV)
    out["ar_balance_usd"] = out.amt_num * rate
    out["unit_flag"] = unit.astype(int)

    # 잔액 구간 비중(미결 잔액 = 5개 구간 합)
    total = num[BUCKETS].sum(axis=1)
    out["pct_current"] = safe_div(num.ar_current, total)
    out["pct_ar_31p"] = safe_div(num[["ar_31_60", "ar_61_90", "ar_91p"]].sum(axis=1), total)
    out["pct_91plus"] = safe_div(num.ar_91p, total)

    # 지연 · 분쟁
    g = lambda c: pd.to_numeric(raw[c])  # noqa: E731
    out["max_dpd"] = g("max_dpd")
    out["avg_days_late"] = g("avg_days_late_12m")
    out["late_ratio"] = safe_div(g("late_invoices_12m"), g("invoices_12m"))
    out["dpd_trend"] = g("avg_dpd_last3m") - g("avg_dpd_prev3m")
    out["dispute_ratio"] = safe_div(g("dispute_cnt_12m"), g("invoices_12m"))

    # R3 · R5 재무 비율 → 자본잠식 빈칸 → 중위수 대체
    fin = raw[FIN_MISSING_COLS + ["accounts_receivable", "operating_income"]].apply(pd.to_numeric)
    out["current_ratio"] = fin.current_assets / fin.current_liabilities
    out["debt_to_equity"] = fin.total_liabilities / fin.equity
    out["dso_buyer"] = fin.accounts_receivable / fin.revenue * 365
    out["op_margin"] = fin.operating_income / fin.revenue
    neg = fin.equity <= 0
    out["neg_equity"] = neg.astype(int)
    out.loc[neg, "debt_to_equity"] = float("nan")                      # R5
    out["fin_missing"] = fin[FIN_MISSING_COLS].isna().any(axis=1).astype(int)  # R3
    before_na = out[RATIOS].isna().sum()
    medians = out[RATIOS].median()                                     # 대체 전 150행의 중위수
    for c in RATIOS:
        fill = out[c].isna()
        if c == "debt_to_equity":
            fill &= ~neg  # 자본잠식 빈칸은 그대로
        out.loc[fill, c] = medians[c]
    filled = before_na - out[RATIOS].isna().sum()

    # R6 국가위험
    unc = raw.oecd_crc.astype(str).str.strip().eq("-")
    out["country_risk"] = pd.to_numeric(raw.oecd_crc.where(~unc, 0)).astype(int)
    out["crc_unclassified"] = unc.astype(int)

    # R7 환율 변화
    out["fx_chg_30d"] = out.ccy_clean.map(lambda c: fx_ref.loc[FX_CCY[c], "chg_30d"])
    lag30 = {}
    for c, col in FX_DAILY_COL.items():
        v30 = fx_on_or_before(daily[col], REF - pd.Timedelta(days=30))
        v60 = fx_on_or_before(daily[col], REF - pd.Timedelta(days=60))
        lag30[c] = v30 / v60 - 1
    out["fx_chg_30d_lag30"] = out.ccy_clean.map(lag30)

    out["late_30d"] = g("late_30d")
    out = out[COLUMNS]
    assert len(out) == 150 and out.buyer_id.is_unique
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out.to_csv(OUT_CSV, index=False, encoding="utf-8")
    write_report(raw, num, out, unit, medians, before_na, filled, usd_per_unit, lag30, daily)
    print(f"저장: {OUT_CSV.relative_to(ROOT)} {out.shape} · {OUT_MD.relative_to(ROOT)}")


def write_report(raw, num, out, unit, medians, before_na, filled, usd_per_unit, lag30, daily):
    is_str = raw[AMOUNTS].map(lambda v: isinstance(v, str))
    after_str = out[["amt_num"]].map(lambda v: isinstance(v, str)).sum().sum()
    ratio_src_na = {
        "current_ratio": "유동자산 · 유동부채", "debt_to_equity": "총부채 · 자기자본(+자본잠식)",
        "dso_buyer": "매출채권 · 매출", "op_margin": "영업이익 · 매출"}
    L = []
    L += ["# 2일차 정제 전·후 비교(dq_report)", "",
          "- 입력(읽기만): `data/checkpoints/d2_start.xlsx` 시트 `buyers` · `fx_at_ref`, `data/checkpoints/fx_krw_daily.csv`",
          "- 규칙: `workbench/day2/rules/정제규칙.md` 1–7칸 · 코드: `scripts/clean_buyers.py`(`uv run python scripts/clean_buyers.py`)",
          f"- 결과: `workbench/day2/outputs/d2_buyers_clean.csv` — {len(out)}행 × {out.shape[1]}열, buyer_id 유일 {out.buyer_id.is_unique}",
          "- 이 보고서의 숫자는 모두 스크립트가 계산해 쓴 값입니다.", "",
          "## 1. 전·후 건수", "",
          "| 항목 | 전(원본) | 후(정제) | 처리(규칙) |", "|---|---:|---:|---|",
          f"| 통화 표기 종류 | {raw.currency.nunique()} | {out.ccy_clean.nunique()} | R1 TRIM·UPPER 후 매핑 |",
          f"| 금액 열에 글자 섞인 칸 | {int(is_str.sum().sum())} | {after_str} | R2 공백·쉼표·통화 글자 제거, k ×1,000 |",
          f"| 단위 의심(USD 잔액 > 한도 ×{UNIT_MULT}) | {int(unit.sum())} | {int((out.ar_balance_usd > pd.to_numeric(raw.credit_limit_usd) * UNIT_MULT).sum())} | R4 unit_flag=1 후 ÷{UNIT_DIV:,} |",
          f"| 재무 5항목 중 빈칸 있는 바이어 | {int(out.fin_missing.sum())} | {int(out.fin_missing.sum())} (fin_missing=1) | R3 원값은 채우지 않고 플래그 |",
          f"| 비율 4열 빈칸 합계 | {int(before_na.sum())} | {int(out[RATIOS].isna().sum().sum())} | R3 중위수 대체, R5 자본잠식 빈칸은 유지 |",
          f"| oecd_crc `-` | {int(out.crc_unclassified.sum())} | 0 (country_risk=0, crc_unclassified=1) | R6 |",
          f"| 자본잠식(자기자본 ≤ 0) | {int(out.neg_equity.sum())} | {int(out.neg_equity.sum())} (neg_equity=1, D/E 빈칸) | R5 |", ""]
    L += ["### 통화 표기 → ccy_clean", "", "| 원천 표기 | 건수 | ccy_clean |", "|---|---:|---|"]
    for v, n in raw.currency.value_counts().items():
        L.append(f"| `{v}` | {n} | {MAP_CCY[v.strip().upper()]} |")
    L += ["", "ccy_clean 분포: " + " · ".join(f"{k} {v}" for k, v in out.ccy_clean.value_counts().items()), ""]
    L += ["### 글자 섞인 금액 칸(원문 → 숫자)", "", "| buyer_id | 열 | 원문 | 숫자 |", "|---|---|---|---:|"]
    for c in AMOUNTS:
        for i in raw.index[is_str[c]]:
            L.append(f"| {raw.buyer_id[i]} | {c} | `{raw.at[i, c]}` | {num.at[i, c]:,.2f} |")
    L += ["", "### 단위 의심(R4)", "", "| buyer_id | 통화 | 원래 잔액 | 환산(÷전) USD | 한도 USD | 배율 | amt_num(후) | ar_balance_usd(후) |",
          "|---|---|---:|---:|---:|---:|---:|---:|"]
    lim = pd.to_numeric(raw.credit_limit_usd)
    for i in raw.index[unit]:
        before_usd = num.ar_balance[i] * usd_per_unit[out.ccy_clean[i]]
        L.append(f"| {raw.buyer_id[i]} | {out.ccy_clean[i]} | {num.ar_balance[i]:,.0f} | {before_usd:,.2f} | {lim[i]:,.0f} | "
                 f"{before_usd / lim[i]:.1f} | {out.amt_num[i]:,.2f} | {out.ar_balance_usd[i]:,.2f} |")
    L += ["", "## 2. 결측 대체(R3)", "",
          "| 비율 열 | 계산식 | 빈칸(대체 전) | 대체 전 150행 중위수 | 채운 칸 | 남은 빈칸 |", "|---|---|---:|---:|---:|---:|"]
    formula = {"current_ratio": "유동자산 ÷ 유동부채", "debt_to_equity": "총부채 ÷ 자기자본",
               "dso_buyer": "매출채권 ÷ 매출 × 365", "op_margin": "영업이익 ÷ 매출"}
    for c in RATIOS:
        L.append(f"| {c} | {formula[c]} (빈칸 원인: {ratio_src_na[c]}) | {int(before_na[c])} | {medians[c]:.4f} | "
                 f"{int(filled[c])} | {int(out[c].isna().sum())} |")
    L += ["", f"- fin_missing=1: {int(out.fin_missing.sum())}곳(유동자산·유동부채·총부채·자기자본·매출 중 하나라도 빈칸)",
          f"- 남은 빈칸은 자본잠식 바이어의 debt_to_equity({', '.join(out.buyer_id[out.neg_equity == 1])})뿐입니다.", ""]
    L += ["## 3. 환율(R7)", "", "| 통화 | 1단위당 USD(기준일 2026-08-31) | fx_chg_30d | fx_chg_30d_lag30 | 30일 전 관측일 | 60일 전 관측일 |",
          "|---|---:|---:|---:|---|---|"]
    for c in FX_CCY:
        col = FX_DAILY_COL[c]
        d30 = daily[col][:REF - pd.Timedelta(days=30)].index[-1].date()
        d60 = daily[col][:REF - pd.Timedelta(days=60)].index[-1].date()
        chg = out.fx_chg_30d[out.ccy_clean == c].iloc[0]
        L.append(f"| {c} | {usd_per_unit[c]:.6f} | {chg:.4f} | {lag30[c]:.4f} | {d30} | {d60} |")
    L += ["", "- JPY는 fx_at_ref·fx_krw_daily 모두 100엔 기준이라 1엔당 USD는 ÷100 했습니다. 변화율은 단위와 무관합니다.", ""]
    L += ["## 4. 정제 후 결측(빈칸) 현황", "", "| 열 | 빈칸 | 이유 |", "|---|---:|---|"]
    why = {"pct_current": "미결 잔액(5개 구간 합)이 0", "pct_ar_31p": "미결 잔액이 0", "pct_91plus": "미결 잔액이 0",
           "avg_days_late": "외상 거래 0건(채우지 않음)", "late_ratio": "외상 거래 0건", "dispute_ratio": "외상 거래 0건",
           "dpd_trend": "최근·직전 3개월 평균 DPD 중 하나라도 빈칸", "debt_to_equity": "자본잠식(R5)"}
    for c in COLUMNS:
        n = int(out[c].isna().sum())
        if n:
            L.append(f"| {c} | {n} | {why.get(c, '확인 필요')} |")
    L += ["", "## 5. 규칙 문서에 없던 파생 열 정의(이 스크립트에서 정함 · 확인 필요)", "",
          "| 열 | 정의 |", "|---|---|",
          "| ccy_clean · amt_num | R1 통화 · R2/R4를 거친 ar_balance(청구 통화) |",
          "| pct_current · pct_ar_31p · pct_91plus | 해당 구간 잔액 ÷ 5개 구간 합. 합이 0이면 빈칸 |",
          "| avg_days_late | avg_days_late_12m 그대로 |",
          "| late_ratio · dispute_ratio | late_invoices_12m · dispute_cnt_12m ÷ invoices_12m. 0건이면 빈칸 |",
          "| dpd_trend | avg_dpd_last3m − avg_dpd_prev3m(+면 악화). 한쪽이라도 빈칸이면 빈칸 |",
          "| late_30d | 원본 그대로(미래 라벨, 특성 계산에 쓰지 않음) |", ""]
    OUT_MD.write_text("\n".join(L), encoding="utf-8")


if __name__ == "__main__":
    main()
