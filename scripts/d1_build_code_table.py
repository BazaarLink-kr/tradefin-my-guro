"""1일차: payment_terms_raw 원천 표기 → 표준 결제 코드 7종 매핑표 작성.

실행: uv run python scripts/d1_build_code_table.py
입력: data/day1/d1_buyers_raw.xlsx (읽기만) · 대조용 data/data_dictionary.xlsx payment_terms_map
출력: workbench/day1/outputs/d1_code_table.csv (utf-8-sig)

판단은 원천 표기를 TRIM·UPPER 한 키 단위로 사람이 읽고 적은 RULES 표를 따른다.
키워드 자동 추론은 하지 않는다. 애매한 표기는 '검토 필요'로 둔다.
"""
import csv
import sys

import pandas as pd

sys.stdout.reconfigure(encoding="utf-8")

SRC = "data/day1/d1_buyers_raw.xlsx"
DICT = "data/data_dictionary.xlsx"
OUT = "workbench/day1/outputs/d1_code_table.csv"

H, L, R = "높음", "낮음", "검토 필요"

# 키 = 원천 표기 TRIM + UPPER. 값 = (표준 코드, 판단 근거, 확신)
RULES = {
    # TT_ADV — 선적 전 전액 송금
    "T/T IN ADVANCE": ("TT_ADV", "'in advance' = 선적 전 송금", H),
    "100% T/T BEFORE SHIPMENT": ("TT_ADV", "'100%' + 'before shipment' = 전액 선적 전 송금", H),
    "TT": (R, "'TT'(송금 방식)만 있고 시점(선적 전/후)·일수가 없음. 데이터 사전 payment_terms_map은 TT_ADV로 지정 — 계약서 확인 후 확정", R),
    # TT_SPLIT_30_70 — 30% 선수 + 70% 잔금
    "T/T 30/70": ("TT_SPLIT_30_70", "'30/70' 비율 표기. 잔금 시점은 표기에 없음(코드 정의상 B/L 후 30일)", H),
    "T/T 30:70": ("TT_SPLIT_30_70", "'30:70' 비율 표기. 잔금 시점은 표기에 없음(코드 정의상 B/L 후 30일)", H),
    "30% T/T ADVANCE, 70% WITHIN 30 DAYS AFTER B/L": ("TT_SPLIT_30_70", "'30% advance' + '70% within 30 days after B/L' = 코드 정의와 글자 그대로 일치", H),
    "10% T/T ADVANCE + 90% O/A 90 DAYS": (R, "'10% advance' + '90% O/A 90 days' — 선수 비율이 30/70이 아니고 잔금도 90일. 7종 중 맞는 코드 없음", R),
    # OA — 선적 후 송금(오픈어카운트)
    "O/A 30": ("OA", "'O/A' = Open Account, 30일", H),
    "O/A30": ("OA", "'O/A' = Open Account, 30일", H),
    "OA 30 DAYS": ("OA", "'OA' = Open Account, 30일", H),
    "30 DAYS OPEN ACCOUNT": ("OA", "'Open Account', 30일", H),
    "O/A 60": ("OA", "'O/A' = Open Account, 60일", H),
    "O/A60": ("OA", "'O/A' = Open Account, 60일", H),
    "OA 60 DAYS": ("OA", "'OA' = Open Account, 60일", H),
    "60 DAYS O/A": ("OA", "'O/A' = Open Account, 60일(어순만 다름)", H),
    "OPEN ACCOUNT 60 DAYS": ("OA", "'Open account', 60일", H),
    "O/A 90": ("OA", "'O/A' = Open Account, 90일", H),
    "OA90": ("OA", "'OA' = Open Account, 90일", H),
    "OA 90 DAYS": ("OA", "'OA' = Open Account, 90일", H),
    "OPEN ACCT 90D": ("OA", "'open acct' = Open Account 약어, '90d' = 90일", H),
    "T/T 30 DAYS AFTER B/L": ("OA", "'T/T' + '30 days after B/L' = 선적 후 송금", H),
    "T/T 60 DAYS AFTER B/L": ("OA", "'T/T' + '60 days after B/L' = 선적 후 송금", H),
    "T/T 90 DAYS AFTER B/L": ("OA", "'T/T' + '90 days after B/L' = 선적 후 송금", H),
    "T/T 60DAYS": ("OA", "'T/T' + '60days' — 기산점(B/L·인보이스)은 없지만 일수가 있어 사후송금. 데이터 사전 codes 시트 OA 설명에 이 표기 예시가 있음", H),
    "NET 30 DAYS AFTER RECEIPT OF INVOICE": ("OA", "'Net 30 days after receipt of invoice' = 인보이스 수령 후 30일 송금(사전: 공공 Net30 포함)", H),
    "NET 60": ("OA", "'Net 60' = 인보이스 후 60일 외상(Net N 조건)", H),
    "NET 90": ("OA", "'Net 90' = 인보이스 후 90일 외상(Net N 조건)", H),
    # DA — 인수인도조건
    "D/A 60": ("DA", "'D/A' = Documents against Acceptance, 60일", H),
    "DA60": ("DA", "'DA' = Documents against Acceptance, 60일", H),
    "D/A 60 DAYS": ("DA", "'D/A', 60일", H),
    "D/A 60 DAYS AFTER B/L": ("DA", "'D/A', B/L 후 60일", H),
    "DOCUMENTS AGAINST ACCEPTANCE 60 DAYS": ("DA", "'Documents against acceptance'(D/A 풀네임), 60일", H),
    "D/A 90": ("DA", "'D/A', 90일", H),
    "DA90": ("DA", "'DA', 90일", H),
    "D/A 90 DAYS": ("DA", "'D/A', 90일", H),
    # DP — 지급인도조건
    "D/P": ("DP", "'D/P' = Documents against Payment", H),
    "D/P AT SIGHT": ("DP", "'D/P' + 'at sight'", H),
    "DP SIGHT": ("DP", "'DP' + 'sight' = D/P at sight", H),
    # LC_SIGHT — 일람불 신용장
    "L/C AT SIGHT": ("LC_SIGHT", "'L/C' + 'at sight'", H),
    "LC AT SIGHT": ("LC_SIGHT", "'LC' + 'at sight'", H),
    "IRREVOCABLE L/C AT SIGHT": ("LC_SIGHT", "'Irrevocable L/C' + 'at sight'", H),
    "CONFIRMED L/C AT SIGHT": ("LC_SIGHT", "'Confirmed L/C' + 'at sight'(확인신용장도 일람불)", H),
    "신용장 일람불": ("LC_SIGHT", "'신용장' = L/C, '일람불' = at sight", H),
    # LC_USANCE — 기한부 신용장
    "USANCE L/C 90 DAYS": ("LC_USANCE", "'Usance L/C', 90일", H),
    "L/C 60 DAYS": ("LC_USANCE", "'L/C' + '60 days' — 'usance' 단어는 없지만 일수가 붙은 L/C = 기한부", H),
    "L/C 90 DAYS": ("LC_USANCE", "'L/C' + '90 days' — 'usance' 단어는 없지만 일수가 붙은 L/C = 기한부", H),
}

# 사람 판단(검토 후 확정) — 원래 표기 단위로 RULES보다 우선. 근거 끝에 '(사람 판단)'
HUMAN = {
    "10% T/T advance + 90% O/A 90 days": ("OA", "'90% O/A 90 days' · 대금의 90%가 O/A(사후송금)이므로 OA로 판정 (사람 판단)", H),
    "TT": ("TT_ADV", "'TT' · 'TT'라고만 쓴 표기는 TT_ADV로 하기로 함 (사람 판단)", H),
    "tt": ("TT_ADV", "'tt' · 'TT'와 같은 표기(소문자) — 'TT'만 쓴 표기는 TT_ADV로 하기로 함 (사람 판단)", H),
}

CODES = {"TT_ADV", "TT_SPLIT_30_70", "LC_SIGHT", "LC_USANCE", "DP", "DA", "OA", R}
assert all(v[0] in CODES for v in RULES.values())

raw = pd.read_excel(SRC, sheet_name="buyers", dtype=object)["payment_terms_raw"]
variants = sorted(raw.unique(), key=lambda s: (s.strip().upper(), s))
key = lambda s: s.strip().upper()  # noqa: E731

missing = sorted({key(v) for v in variants} - RULES.keys())
assert not missing, f"규칙 없는 표기: {missing}"
unused = sorted(RULES.keys() - {key(v) for v in variants})
assert not unused, f"데이터에 없는 규칙: {unused}"

assert set(HUMAN) <= set(variants), "HUMAN에 데이터에 없는 표기"
assert all(v[0] in CODES for v in HUMAN.values())
judge = lambda v: HUMAN.get(v, RULES[key(v)])  # noqa: E731

rows = [{"원래 표기": v, "표준 코드": judge(v)[0], "판단 근거": judge(v)[1],
         "확신": judge(v)[2]} for v in variants]
out = pd.DataFrame(rows)
order = ["TT_ADV", "TT_SPLIT_30_70", "OA", "DA", "DP", "LC_SIGHT", "LC_USANCE", R]
out = out.sort_values("표준 코드", key=lambda s: s.map(order.index), kind="stable")
# 사람 판단 행은 맨 끝에(검토 후 확정한 행을 한눈에 보도록)
human = out[out["원래 표기"].isin(HUMAN)].set_index("원래 표기").loc[list(HUMAN)].reset_index()  # HUMAN 적은 순서
out = pd.concat([out[~out["원래 표기"].isin(HUMAN)], human])
out.to_csv(OUT, index=False, encoding="utf-8-sig", quoting=csv.QUOTE_ALL)  # 앞뒤 공백 보존

# 요약 · 데이터 사전과 대조
cnt = raw.map(lambda v: judge(v)[0]).value_counts()
print("원래 표기", len(out), "종 / TRIM·UPPER 키", len(RULES), "종")
print(pd.DataFrame({"표기 수": out["표준 코드"].value_counts(), "행 수": cnt}).reindex(order).to_string())
print("확신:", out["확신"].value_counts().to_dict())
m = pd.read_excel(DICT, sheet_name="payment_terms_map", header=2).dropna(subset=["raw_upper"])
dmap = dict(zip(m["raw_upper"], m["payment_method"]))
for k in sorted({key(v) for v in variants}):
    c = judge(next(v for v in variants if key(v) == k))[0]
    if k in dmap and dmap[k] != c:
        print("사전과 다름:", k, "사전", dmap[k], "/ 이 표", c)
    if k not in dmap:
        print("사전에 없음:", k, "→", c)
print("저장:", OUT)
