"""3일차 실습 C: (가상) 한빛식당 점심 기록 품질 진단(읽기 전용). 고치는 코드는 없다.

실행: uv run python scripts/lunch_quality.py
입력: labs/day3/lab-c/hanbit_lunch_log.csv (UTF-8 BOM, 읽기만)
출력: 콘솔 + workbench/day3/outputs/lunch_quality.md
기준: labs/day3/lab-c/lab_c_guide.md 「3. 데이터 진단」(불가능 식수 선 20%와 이름 통일 목록은 「4. 정제 규칙」 R6 · R9와 같게)
"""
import re
import sys
from datetime import date
from pathlib import Path

import pandas as pd

sys.stdout.reconfigure(encoding="utf-8")

SRC = Path("labs/day3/lab-c/hanbit_lunch_log.csv")
OUT = Path("workbench/day3/outputs/lunch_quality.md")

WEEKDAY_KO = ["월", "화", "수", "목", "금", "토", "일"]
WEEKDAY_ALIAS = {
    **{k: i for i, k in enumerate(WEEKDAY_KO)},
    **{k + "요일": i for i, k in enumerate(WEEKDAY_KO)},
    **{k: i for i, k in enumerate(["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"])},
}
WEATHER_OK = {"맑음", "흐림", "비", "눈"}
MENU_VARIANTS = ["돈까스", "카레라이스", "제육", "치킨마요덮밥", "김치 찌개"]  # R9 메뉴
EVENT_VARIANTS = ["외부손님", "전사교육"]  # R9 행사
LOW_RATIO = 0.2  # R6: 출근예정의 20% 미만

DATE_FORMATS = [
    ("YYYY-MM-DD", re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")),
    ("YYYY/MM/DD", re.compile(r"^(\d{4})/(\d{1,2})/(\d{1,2})$")),
    ("YYYY.M.D", re.compile(r"^(\d{4})\.(\d{1,2})\.(\d{1,2})$")),
    ("M월 D일", re.compile(r"^()(\d{1,2})월 (\d{1,2})일$")),
]

df = pd.read_csv(SRC, encoding="utf-8-sig", dtype=str, keep_default_na=False)
ORIG_COLS = list(df.columns)
df.insert(0, "줄", range(2, len(df) + 2))  # 원본 파일의 줄 번호(머리 줄 = 1)


def parse_date(s):
    """진단용 날짜 읽기 → (형식 이름, date). 연도 없으면 R1 기준(10–12월 2025, 1–9월 2026)."""
    for name, pat in DATE_FORMATS:
        m = pat.match(s.strip())
        if m:
            y, mo, d = m.groups()
            mo, d = int(mo), int(d)
            y = int(y) if y else (2025 if mo >= 10 else 2026)
            return name, date(y, mo, d)
    return "알 수 없음", None


parsed = df["날짜"].map(parse_date)
df["_fmt"] = parsed.map(lambda t: t[0])
df["_date"] = parsed.map(lambda t: t[1])
df["_wd_written"] = df["요일"].map(lambda s: WEEKDAY_ALIAS.get(s.strip()))
df["_wd_actual"] = df["_date"].map(lambda d: d.weekday() if d else None)
df["_num_plan"] = pd.to_numeric(df["출근예정"], errors="coerce")
df["_num_meal"] = pd.to_numeric(df["식수"], errors="coerce")

holiday = df["비고"].eq("휴무")
work = df[~holiday]


def examples(rows, col, n=2):
    """원본 글자 그대로 예시 n개(서로 다른 값 우선) — '값'(날짜) 꼴."""
    out, seen = [], set()
    for _, r in rows.iterrows():
        v = r[col]
        if v in seen:
            continue
        seen.add(v)
        shown = f"`{v}`" if v != "" else "(빈칸)"
        out.append(shown if col == "날짜" else f"{shown}({r['날짜']})")
        if len(out) == n:
            break
    return " · ".join(out)


issues = []  # (종류, 줄 수, 예시, 덧붙임)

# 1) 날짜 형식 섞임
bad_date = df[df["_fmt"] != "YYYY-MM-DD"]
fmt_cnt = bad_date["_fmt"].value_counts()
issues.append(("날짜 형식 섞임", len(bad_date), examples(bad_date, "날짜"),
               " · ".join(f"{k} {v}" for k, v in fmt_cnt.items())))

# 2) 요일 표기 섞임 + 적힌 요일 ≠ 실제 요일
bad_wd = df[~df["요일"].isin(WEEKDAY_KO)]
wd_cnt = bad_wd["요일"].value_counts()
wd_mismatch = df[df["_wd_written"].notna() & (df["_wd_written"] != df["_wd_actual"])]
issues.append(("요일 표기 섞임", len(bad_wd), examples(bad_wd, "요일"),
               " · ".join(f"{k} {v}" for k, v in wd_cnt.items())
               + f" / 적힌 요일 ≠ 실제 요일 {len(wd_mismatch)}줄"))

# 3) 같은 날짜가 두 줄
dup = df[df["_date"].notna() & df.duplicated("_date", keep=False)]
dup_groups = dup.groupby("_date")
n_exact = sum(1 for _, g in dup_groups if len(g.drop_duplicates(subset=ORIG_COLS)) == 1)
n_recount = sum(1 for _, g in dup_groups if g["비고"].str.contains("재집계").any())
issues.append(("같은 날짜가 두 줄", len(dup), examples(dup, "날짜"),
               f"날짜 {dup['_date'].nunique()}개 — 완전히 같은 줄 {n_exact}개 날짜 · '재집계' 줄 있는 날짜 {n_recount}개"))

# 4) 휴무 줄
hol = df[holiday]
issues.append(("휴무 줄", len(hol), examples(hol, "날짜"), "출근예정 0 · 식수 0"))

# 5) 식수 빈칸
meal_blank = df[df["식수"].str.strip().eq("")]
issues.append(("식수 빈칸", len(meal_blank), examples(meal_blank, "날짜"),
               " · ".join(f"비고 '{k}' {v}" for k, v in meal_blank["비고"].value_counts().items())))

# 6) 불가능해 보이는 식수(휴무 제외)
w = work
over = w[(w["_num_meal"] > w["_num_plan"])]
low = w[(w["_num_meal"] < w["_num_plan"] * LOW_RATIO)]
impossible = w.loc[sorted(set(over.index) | set(low.index))]
issues.append(("불가능해 보이는 식수", len(impossible), examples(impossible, "식수"),
               f"출근예정보다 많음 {len(over)} · 출근예정의 20% 미만 {len(low)}"))

# 7) 날씨 표기 섞임(휴무 제외, 빈칸 포함)
bad_wx = work[~work["날씨"].isin(WEATHER_OK)]
wx_cnt = bad_wx["날씨"].replace("", "(빈칸)").value_counts()
issues.append(("날씨 표기 섞임", len(bad_wx), examples(bad_wx, "날씨"),
               " · ".join(f"{k} {v}" for k, v in wx_cnt.items())))

# 8) 최고기온 단위 · 빈칸(휴무 제외)
t = work["최고기온"]
t_c1 = work[t.str.contains("℃", regex=False)]
t_c2 = work[t.str.contains("°C", regex=False)]
t_blank = work[t.str.strip().eq("")]
t_bad = work.loc[sorted(set(t_c1.index) | set(t_c2.index) | set(t_blank.index))]
issues.append(("최고기온의 단위(℃ · °C)와 빈칸", len(t_bad), examples(pd.concat([t_c1.head(1), t_c2.head(1)]), "최고기온"),
               f"℃ {len(t_c1)} · °C {len(t_c2)} · 빈칸 {len(t_blank)}"))

# 9) 메뉴 · 행사 이름 섞임
bad_menu = df[df["메인메뉴"].isin(MENU_VARIANTS)]
bad_event = df[df["행사"].isin(EVENT_VARIANTS)]
menu_cnt = bad_menu["메인메뉴"].value_counts()
event_cnt = bad_event["행사"].value_counts()
issues.append(("메뉴 · 행사 이름 섞임", len(bad_menu) + len(bad_event),
               examples(pd.concat([bad_menu.head(1)]), "메인메뉴") + " · " + examples(bad_event.head(1), "행사"),
               f"메뉴 {len(bad_menu)}(" + " · ".join(f"{k} {v}" for k, v in menu_cnt.items()) + ")"
               + f" / 행사 {len(bad_event)}(" + " · ".join(f"{k} {v}" for k, v in event_cnt.items()) + ")"))

# 10) 출근예정 빈칸
plan_blank = df[df["출근예정"].str.strip().eq("")]
issues.append(("출근예정 빈칸", len(plan_blank), examples(plan_blank, "날짜"), ""))

# 비고
memo = df.loc[df["비고"].ne(""), "비고"].value_counts()

# ---------- 보고서 ----------
dmin, dmax = df["_date"].dropna().min(), df["_date"].dropna().max()
L = []
L.append("# 한빛식당 점심 기록 품질 진단")
L.append("")
L.append("> (가상) 한빛정밀(주) 본사 구내식당 '한빛식당' 기록 — 실습용 가상 자료. 원본은 고치지 않고 진단만 했다.")
L.append(f"> 원본: `{SRC.as_posix()}` · 코드: `scripts/lunch_quality.py` · 숫자는 모두 이 코드가 계산했다.")
L.append("")
L.append("## 1. 기본")
L.append("")
L.append("| 항목 | 값 |")
L.append("|---|---|")
L.append(f"| 줄 수(머리 줄 제외) | {len(df)} |")
L.append(f"| 열 이름({len(ORIG_COLS)}개) | {' · '.join(ORIG_COLS)} |")
L.append(f"| 날짜 범위 | {dmin} ~ {dmax} (연도 없는 `M월 D일`은 10–12월 2025 · 1–9월 2026으로 읽음) |")
L.append("")
L.append("## 2. 엉망인 곳")
L.append("")
L.append("| 종류 | 줄 수 | 예시 2개(원본 글자 그대로) | 자세히 |")
L.append("|---|---:|---|---|")
for kind, n, ex, note in issues:
    L.append(f"| {kind} | {n} | {ex} | {note} |")
L.append("")
L.append("- 세는 기준: 불가능 식수 · 날씨 · 최고기온은 휴무 줄을 빼고 셌다. 불가능 식수 = 식수 > 출근예정 또는 식수 < 출근예정 × 20%(R6와 같은 선).")
L.append("- 메뉴 · 행사 이름 섞임은 「4. 정제 규칙」 R9의 다른 표기 목록과 일치하는 줄만 셌다.")
L.append("- 한 줄이 여러 종류에 함께 들 수 있어 줄 수를 더하면 전체보다 많을 수 있다.")
L.append("")
L.append("## 3. 비고 열")
L.append("")
L.append("| 비고(원본 그대로) | 줄 수 |")
L.append("|---|---:|")
for k, v in memo.items():
    L.append(f"| {k} | {v} |")
L.append("")
L.append("## 4. 사람이 정할 줄")
L.append("")
L.append("불가능해 보이는 식수 — 지울지 고칠지 사람이 정한다(정제 R6에서 이 결정을 프롬프트로 받는다).")
L.append("")
L.append("| 줄 | 날짜 | 출근예정 | 식수 | 비고 | 왜 |")
L.append("|---:|---|---:|---:|---|---|")
for _, r in impossible.iterrows():
    why = "출근예정보다 많음" if r["_num_meal"] > r["_num_plan"] else f"출근예정의 20%({r['_num_plan'] * LOW_RATIO:.1f}) 미만"
    L.append(f"| {r['줄']} | {r['날짜']} | {r['출근예정']} | {r['식수']} | {r['비고'] or '(없음)'} | {why} |")
L.append("")
L.append("참고 — 적힌 요일이 실제 요일과 다른 줄(R2가 날짜에서 다시 계산하지만, 날짜 자체가 맞는지 사람이 한 번 볼 만하다):")
L.append("")
L.append("| 줄 | 날짜 | 적힌 요일 | 실제 요일 | 메뉴 | 출근예정 | 식수 |")
L.append("|---:|---|---|---|---|---:|---:|")
for _, r in wd_mismatch.iterrows():
    L.append(f"| {r['줄']} | {r['날짜']} | {r['요일']} | {WEEKDAY_KO[r['_wd_actual']]} | {r['메인메뉴']} | {r['출근예정']} | {r['식수']} |")
L.append("")

report = "\n".join(L)
OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text(report, encoding="utf-8")
print(report)
print(f"\n→ 저장: {OUT.as_posix()}")
