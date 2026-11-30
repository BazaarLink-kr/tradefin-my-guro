"""1일차: d1_buyers_raw.xlsx → 분석용 바이어 표(메모리). 원본 파일은 읽기만 하고 고치지 않는다.

사용: sys.path에 scripts/ 를 넣고 from d1_clean_buyers import build_buyers (노트북 d1_eda.ipynb 첫 셀)
단독 실행: uv run python scripts/d1_clean_buyers.py      (요약만 출력, 파일은 쓰지 않음)

정리 규칙 — workbench/day1/outputs/d1_quality_report.md 진단 결과를 반영
  R1 중복: buyer_id 기준 첫 행만 남긴다(153행 → 150곳). B047 완전 중복, B094·B114 이름 표기만 다름.
  R2 결제방식: payment_terms_raw 원래 표기를 d1_code_table.csv '원래 표기'와 글자 그대로 대조해
     '표준 코드'를 붙인다. 글자 그대로 없으면 TRIM·UPPER 키로 한 번 더 대조. 끝내 없으면 멈춘다(추측 금지).
  R3 연체일: max_dpd_days 의 '90일'·'381 days'는 단위를 떼고 정수. '-'·'확인중'은 0으로 두지 않고
     결측(NaN) + dpd_check=True. 연체 바이어 is_overdue = max_dpd_days > 0 (결측이면 NA = 판정 보류).
  R4 금액: ar_balance·overdue_amount 의 'USD '·쉼표 제거, 'k' = ×1000, '약 11만9천' = 119000.
     k 표기·'약' 어림수는 amt_check=True(원래 값 확인 필요). 빈칸은 0으로 채우지 않는다.
  R5 통화: USD/usd/US$ → USD, €→EUR, ¥→JPY(JPN 바이어 2건, 확인 필요 플래그는 cur_check).
  R6 국가: 분석 키는 country_code. 표시용 이름은 아래 COUNTRY_KO(사람이 적은 표)로 붙인다.
  R7 기타: since_date 4종 형식을 날짜로(슬래시는 일/월/년), oecd_crc '-' → 결측 + oecd_na=True.
"""
import re
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data/day1/d1_buyers_raw.xlsx"
CODE_TABLE = ROOT / "workbench/day1/outputs/d1_code_table.csv"

COUNTRY_KO = {
    "ARE": "아랍에미리트", "BRA": "브라질", "CHN": "중국", "DEU": "독일", "EGY": "이집트",
    "GBR": "영국", "IDN": "인도네시아", "IND": "인도", "JPN": "일본", "MEX": "멕시코",
    "MYS": "말레이시아", "NGA": "나이지리아", "NLD": "네덜란드", "POL": "폴란드",
    "SAU": "사우디아라비아", "THA": "태국", "TUR": "튀르키예", "TWN": "대만", "USA": "미국",
    "VNM": "베트남",
}
# 데이터 사전 codes 시트 payment_method 표기 순서
PAY_CODES = ["TT_ADV", "TT_SPLIT_30_70", "OA", "DA", "DP", "LC_SIGHT", "LC_USANCE"]
CURRENCY = {"USD": "USD", "US$": "USD", "EUR": "EUR", "€": "EUR", "JPY": "JPY", "¥": "JPY", "CNY": "CNY"}


def parse_amount(v):
    """금액 셀 → (숫자, 확인필요 여부). 빈칸은 (NaN, False)."""
    if pd.isna(v):
        return float("nan"), False
    if not isinstance(v, str):
        return float(v), False
    s = v.strip().replace("USD", "").replace(",", "").strip()
    if s.startswith("약"):  # 한국어 어림수: '약 11만9천', '약 7천'
        m = re.fullmatch(r"약\s*(?:(\d+)만)?\s*(?:(\d+)천)?", s)
        if not m:
            raise ValueError(f"금액 해석 불가: {v!r}")
        return int(m.group(1) or 0) * 10000 + int(m.group(2) or 0) * 1000, True
    if s.lower().endswith("k"):
        return round(float(s[:-1]) * 1000), True
    return float(s), False


def parse_dpd(v):
    """연체일 셀 → (정수 또는 NaN, 확인필요 여부)."""
    if pd.isna(v):
        return float("nan"), True
    if not isinstance(v, str):
        return int(v), False
    m = re.fullmatch(r"\s*(\d+)\s*(일|days?)?\s*", v)
    if m:
        return int(m.group(1)), False
    return float("nan"), True  # '-', '확인중'


def parse_date(v):
    s = str(v).strip()
    if re.fullmatch(r"\d{2}/\d{2}/\d{4}", s):
        return pd.to_datetime(s, format="%d/%m/%Y")
    if re.fullmatch(r"\d{4}\.\d{1,2}\.\d{1,2}", s):
        return pd.to_datetime(s, format="%Y.%m.%d")
    if re.fullmatch(r"[A-Z][a-z]{2} \d{1,2} \d{4}", s):
        return pd.to_datetime(s, format="%b %d %Y")
    return pd.to_datetime(s, format="%Y-%m-%d")


def build_buyers(src=SRC, code_table=CODE_TABLE):
    raw = pd.read_excel(src, sheet_name="buyers", dtype=object)
    df = raw.drop_duplicates(subset="buyer_id", keep="first").reset_index(drop=True)  # R1

    # R2 결제방식
    ct = pd.read_csv(code_table, encoding="utf-8-sig", dtype=str, keep_default_na=False)
    exact = dict(zip(ct["원래 표기"], ct["표준 코드"]))
    by_key = dict(zip(ct["원래 표기"].str.strip().str.upper(), ct["표준 코드"]))
    df["payment_code"] = df.payment_terms_raw.map(
        lambda r: exact.get(r) or by_key.get(str(r).strip().upper()))
    miss = df.loc[df.payment_code.isna() | ~df.payment_code.isin(PAY_CODES), "payment_terms_raw"]
    if len(miss):
        raise ValueError(f"코드표에 없거나 표준 코드가 아닌 결제 표기: {miss.unique().tolist()}")

    # R3 연체일
    dpd = df.max_dpd_days.map(parse_dpd)
    df["max_dpd_days_raw"] = df.max_dpd_days
    df["max_dpd_days"] = pd.array([d for d, _ in dpd], dtype="Float64").astype("Int64")
    df["dpd_check"] = [c for _, c in dpd]
    df["is_overdue"] = (df.max_dpd_days > 0).astype("boolean")  # 결측이면 NA

    # R4 금액
    for c in ["ar_balance", "overdue_amount"]:
        p = df[c].map(parse_amount)
        df[c + "_raw"] = df[c]
        df[c] = [a for a, _ in p]
        df[c + "_check"] = [f for _, f in p]

    # R5 통화 · R6 국가 · R7 기타
    df["ar_currency_raw"] = df.ar_currency
    df["ar_currency"] = df.ar_currency.str.strip().str.upper().map(CURRENCY)
    if df.ar_currency.isna().any():
        raise ValueError(f"모르는 통화 표기: {df.loc[df.ar_currency.isna(), 'ar_currency_raw'].unique().tolist()}")
    df["cur_check"] = df.ar_currency_raw.eq("¥")
    df["country_name"] = df.country_code.map(COUNTRY_KO)
    df["since_date"] = df.since_date.map(parse_date)
    df["oecd_na"] = df.oecd_crc.eq("-")
    df["oecd_crc"] = pd.to_numeric(df.oecd_crc.where(~df.oecd_na), errors="coerce").astype("Int64")
    return raw, df


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raw, df = build_buyers()
    print("원본", raw.shape, "→ 분석용", df.shape)
    print(df.payment_code.value_counts().reindex(PAY_CODES).to_string())
    print("연체일 결측(확인 필요):", df.loc[df.max_dpd_days.isna(), "buyer_id"].tolist())
    print("연체 바이어:", int(df.is_overdue.sum()), "/ 판정 가능", int(df.is_overdue.notna().sum()))
