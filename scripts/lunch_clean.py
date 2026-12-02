"""3일차 실습 C: (가상) 한빛식당 점심 기록 정제 — workbench/day3/outputs/lunch_rules.md 의 규칙 표 그대로.

실행: uv run python scripts/lunch_clean.py
입력: labs/day3/lab-c/hanbit_lunch_log.csv (UTF-8 BOM, 읽기만)
출력: workbench/day3/outputs/lunch_clean.csv (UTF-8 BOM, 원본과 같은 10개 열, 날짜순)
      workbench/day3/outputs/lunch_clean_log.md (규칙별 고친/뺀 줄 수)
적용 순서: R1 → R2 → R3 → R4 → R5 → R10 → R6 → R7 → R8 → R9
'수기 집계' 줄 결정(수강생): 뺀다
"""
import math
import re
import sys
from datetime import date
from pathlib import Path

import pandas as pd

sys.stdout.reconfigure(encoding="utf-8")

SRC = Path("labs/day3/lab-c/hanbit_lunch_log.csv")
OUT_CSV = Path("workbench/day3/outputs/lunch_clean.csv")
OUT_LOG = Path("workbench/day3/outputs/lunch_clean_log.md")

HANDWRITTEN_DECISION = "뺀다"  # 수강생 결정: '수기 집계' 줄을 뺀다
LOW_RATIO = 0.2

WEEKDAY_KO = ["월", "화", "수", "목", "금", "토", "일"]
WEEKDAY_ALIAS = {
    **{k: i for i, k in enumerate(WEEKDAY_KO)},
    **{k + "요일": i for i, k in enumerate(WEEKDAY_KO)},
    **{k: i for i, k in enumerate(["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"])},
}
WEATHER_MAP = {
    "맑음": "맑음", "맑": "맑음", "sunny": "맑음",
    "흐림": "흐림", "구름많음": "흐림", "cloudy": "흐림",
    "비": "비", "rain": "비", "우천": "비", "소나기": "비", "흐리고 비": "비",
    "눈": "눈", "snow": "눈",
    "": "모름",
}
MENU_MAP = {"돈까스": "돈가스", "카레라이스": "카레", "제육": "제육볶음",
            "치킨마요덮밥": "치킨마요", "김치 찌개": "김치찌개"}
EVENT_MAP = {"외부손님": "외부 손님 방문", "전사교육": "전사 교육"}

DATE_PATTERNS = [
    re.compile(r"^(\d{4})-(\d{1,2})-(\d{1,2})$"),
    re.compile(r"^(\d{4})/(\d{1,2})/(\d{1,2})$"),
    re.compile(r"^(\d{4})\.(\d{1,2})\.(\d{1,2})$"),
    re.compile(r"^()(\d{1,2})월 (\d{1,2})일$"),
]


def round_half_up(x):
    return int(math.floor(x + 0.5))


def to_iso(s):
    for pat in DATE_PATTERNS:
        m = pat.match(s.strip())
        if m:
            y, mo, d = m.groups()
            mo, d = int(mo), int(d)
            y = int(y) if y else (2025 if mo >= 10 else 2026)
            return date(y, mo, d).isoformat()
    raise ValueError(f"날짜를 읽을 수 없음: {s!r}")


df = pd.read_csv(SRC, encoding="utf-8-sig", dtype=str, keep_default_na=False)
COLS = list(df.columns)
n_start = len(df)
log = []  # (순서, 규칙, 할 일, 고친/뺀 줄 수, 남은 줄 수)


def record(order, rule, what, n):
    log.append((order, rule, what, n, len(df)))
    print(f"{order:>2} {rule:<4} {what}: {n} → 남은 줄 {len(df)}")


# 1) R1 날짜
new_date = df["날짜"].map(to_iso)
n = int((new_date != df["날짜"]).sum())
df["날짜"] = new_date
record(1, "R1", "날짜를 YYYY-MM-DD로 바꾼 줄", n)

# 2) R2 요일 다시 계산(실제와 달랐던 줄만 셈)
actual = df["날짜"].map(lambda s: WEEKDAY_KO[date.fromisoformat(s).weekday()])
written = df["요일"].map(lambda s: WEEKDAY_ALIAS.get(s.strip()))
written_ko = written.map(lambda i: WEEKDAY_KO[int(i)] if pd.notna(i) else None)
n = int((written_ko != actual).sum())
wd_fixed = df.loc[written_ko != actual, ["날짜", "요일"]].assign(실제=actual[written_ko != actual])
df["요일"] = actual
record(2, "R2", "적힌 요일이 실제 요일과 달랐던 줄", n)

# 3) R3 휴무 빼기
mask = df["비고"].eq("휴무")
df = df[~mask]
record(3, "R3", "휴무 줄 뺌", int(mask.sum()))

# 4) R4 같은 날짜 두 줄: '재집계' 줄 우선, 없으면 나중 줄
df = df.reset_index(drop=True)
df["_pos"] = range(len(df))
df["_recount"] = df["비고"].str.contains("재집계")
keep_idx = (df.sort_values(["날짜", "_recount", "_pos"])
              .groupby("날짜").tail(1).index)
n = len(df) - len(keep_idx)
df = df.loc[sorted(keep_idx)].drop(columns=["_pos", "_recount"])
record(4, "R4", "같은 날짜 두 줄 중 뺀 줄", n)

# 5) R5 식수 빈칸 빼기
mask = df["식수"].str.strip().eq("")
df = df[~mask]
record(5, "R5", "식수 빈칸 줄 뺌", int(mask.sum()))

# 6) R10 출근예정 빈칸 채우기: 같은 요일의 바로 앞 기록 4개(출근예정 있는 줄) median 반올림
df = df.sort_values("날짜").reset_index(drop=True)
filled = []
for i in df.index[df["출근예정"].str.strip().eq("")]:
    prev = df.loc[:i - 1]
    prev = prev[(prev["요일"] == df.at[i, "요일"]) & prev["출근예정"].str.strip().ne("")]
    last4 = prev["출근예정"].astype(int).tail(4)
    val = round_half_up(last4.median())
    filled.append((df.at[i, "날짜"], df.at[i, "요일"], last4.tolist(), val))
    df.at[i, "출근예정"] = str(val)
record(6, "R10", "출근예정 빈칸을 채운 줄", len(filled))

# 7) R6 불가능해 보이는 식수 빼기('수기 집계' 줄은 결정대로)
plan = df["출근예정"].astype(int)
meal = df["식수"].astype(int)
impossible = (meal > plan) | (meal < plan * LOW_RATIO)
hand = df["비고"].eq("수기 집계")
removed_r6 = df.loc[impossible | hand, ["날짜", "출근예정", "식수", "비고"]]
if HANDWRITTEN_DECISION == "뺀다":
    drop = impossible | hand
else:  # '×10 보정'
    df.loc[hand, "식수"] = (meal[hand] * 10).astype(str)
    drop = impossible & ~hand
df = df[~drop]
record(7, "R6", f"불가능해 보이는 식수 줄 뺌('수기 집계' = {HANDWRITTEN_DECISION})", int(drop.sum()))

# 8) R7 날씨 넷으로
raw = df["날씨"].str.strip()
unknown = sorted(set(raw) - set(WEATHER_MAP))
if unknown:
    raise ValueError(f"날씨 표에 없는 값: {unknown}")
new = raw.map(WEATHER_MAP)
n = int((new != df["날씨"]).sum())
df["날씨"] = new
record(8, "R7", "날씨 표기를 바꾼 줄", n)

# 9) R8 최고기온 단위 · 공백 떼기
new = df["최고기온"].str.replace("℃", "", regex=False).str.replace("°C", "", regex=False).str.replace(r"\s+", "", regex=True)
bad = new[(new != "") & ~new.str.fullmatch(r"-?\d+(\.\d+)?")]
if len(bad):
    raise ValueError(f"숫자가 아닌 최고기온: {bad.tolist()}")
n = int((new != df["최고기온"]).sum())
df["최고기온"] = new
record(9, "R8", "최고기온 단위 · 공백을 뗀 줄", n)

# 10) R9 이름 통일(메뉴 · 행사 따로 세어 더함)
n_menu = int(df["메인메뉴"].isin(MENU_MAP).sum())
n_event = int(df["행사"].isin(EVENT_MAP).sum())
df["메인메뉴"] = df["메인메뉴"].replace(MENU_MAP)
df["행사"] = df["행사"].replace(EVENT_MAP)
record(10, "R9", f"이름을 통일한 줄(메뉴 {n_menu} + 행사 {n_event})", n_menu + n_event)

# 마지막 정리
df["월급날"] = df["월급날"].map(lambda v: 1 if v.strip() == "Y" else 0)
df["출근예정"] = df["출근예정"].astype(int)
df["식수"] = df["식수"].astype(int)
df = df.sort_values("날짜").reset_index(drop=True)[COLS]
assert df["날짜"].is_unique
OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
df.to_csv(OUT_CSV, index=False, encoding="utf-8-sig")

# 기록 md
L = ["# 한빛식당 점심 기록 정제 기록", "",
     "> (가상) 한빛식당 기록 — 실습용 가상 자료. 숫자는 모두 `scripts/lunch_clean.py`가 계산했다.",
     "> 규칙: `workbench/day3/outputs/lunch_rules.md` · 결과: `workbench/day3/outputs/lunch_clean.csv`", "",
     f"처음 줄 수 **{n_start}** → 남은 줄 수 **{len(df)}** · 날짜 범위 {df['날짜'].min()} ~ {df['날짜'].max()}", "",
     "| 순서 | 규칙 | 할 일 | 고친(뺀) 줄 수 | 적용 뒤 남은 줄 |",
     "|---:|---|---|---:|---:|"]
L += [f"| {o} | {r} | {w} | {n} | {left} |" for o, r, w, n, left in log]
L += ["", "세는 법: 각 규칙을 적용할 때 남아 있는 줄에서 셌다. R2는 적힌 요일이 실제와 달랐던 줄만, R9는 메뉴와 행사를 따로 세어 더했다.", "",
      "## 자세히", "",
      "R2 — 적힌 요일이 실제와 달랐던 줄", "",
      "| 날짜 | 적힌 요일 | 실제 요일 |", "|---|---|---|"]
L += [f"| {r['날짜']} | {r['요일']} | {r['실제']} |" for _, r in wd_fixed.iterrows()]
L += ["", "R10 — 출근예정을 채운 줄", "",
      "| 날짜 | 요일 | 같은 요일 바로 앞 4개 | 채운 값(median 반올림) |", "|---|---|---|---:|"]
L += [f"| {d} | {w} | {' · '.join(map(str, v4))} | {v} |" for d, w, v4, v in filled]
L += ["", f"R6 — 뺀 줄('수기 집계' 줄 결정: {HANDWRITTEN_DECISION})", "",
      "| 날짜 | 출근예정 | 식수 | 비고 |", "|---|---:|---:|---|"]
L += [f"| {r['날짜']} | {r['출근예정']} | {r['식수']} | {r['비고'] or '(없음)'} |" for _, r in removed_r6.iterrows()]
L.append("")
OUT_LOG.write_text("\n".join(L), encoding="utf-8")

print(f"\n처음 {n_start}줄 → 남은 {len(df)}줄")
print(f"→ 저장: {OUT_CSV.as_posix()} · {OUT_LOG.as_posix()}")
