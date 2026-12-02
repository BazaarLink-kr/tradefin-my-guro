"""3일차 실습 C: (가상) 한빛식당 밥 예보 페이지 만들기.

실행: uv run python scripts/lunch_page.py
입력: workbench/day3/outputs/lunch_clean.csv · labs/day3/lab-c/nutritionist_memo.md (읽기만)
출력: workbench/day3/outputs/hanbit_lunch.html (한 장 · 데이터는 페이지 안 JSON · fetch 없음)
구역: 머리 → 아침 브리핑(요일마다 하루 치 5개) → 만약에(AI · 공식 나란히) → 다음 주 메뉴판(일러스트) → 다음 주 예보 → 예보 성적표 → 영양사님 감 검증
      ('만약에'를 브리핑 아래로 둔 것은 수강생 요청 — 안내서 「10」의 순서와 다름)
기준: labs/day3/lab-c/lab_c_guide.md 「5」 · 「6」 · 「7」 · 「8」 · 「9-②」 · 「9-③」
"""
import html
import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from lightgbm import LGBMRegressor
from sklearn.linear_model import LinearRegression

sys.stdout.reconfigure(encoding="utf-8")

CLEAN = Path("workbench/day3/outputs/lunch_clean.csv")
MEMO = Path("labs/day3/lab-c/nutritionist_memo.md")
OUT = Path("workbench/day3/outputs/hanbit_lunch.html")

THRESHOLD = 2.0  # 100명당 2명 — 사람이 정한 '차이 있음' 선
HOT, WARM = 31.0, 25.0

ACCENT, WARN, GRAY = "#1f6feb", "#d9480f", "#868e96"
BADGE_COLOR = {"맞음": ACCENT, "반만": GRAY, "틀림": WARN}

# ---------------------------------------------------------------- 데이터
df = pd.read_csv(CLEAN, encoding="utf-8-sig", dtype={"행사": str, "비고": str})
df["행사"] = df["행사"].fillna("")
df["rate"] = df["식수"] / df["출근예정"] * 100  # 출근 100명당 식수
PERIOD = (df["날짜"].min(), df["날짜"].max())

base = df[(df["행사"] == "") & (df["월급날"] == 0)]  # 행사 없고 월급날 아닌 날

memo_text = MEMO.read_text(encoding="utf-8")
BELIEFS = {int(n): (head.strip(), tail.strip())
           for n, head, tail in re.findall(r"^(\d)\. \*\*(.+?)\*\*\s*(.*)$", memo_text, flags=re.M)}
assert len(BELIEFS) == 5, BELIEFS


def mean_rate(rows):
    return float(rows["rate"].mean())


def iga(word):
    """받침이 있으면 '이', 없으면 '가'."""
    ch = word[-1]
    if "가" <= ch <= "힣":
        return word + ("이" if (ord(ch) - 0xAC00) % 28 else "가")
    return word + "이"


def judge(diff_in_belief_direction):
    """믿음 방향으로 잰 차이(양수 = 믿음대로) → 맞음 · 반만 · 틀림."""
    if diff_in_belief_direction >= THRESHOLD:
        return "맞음"
    if diff_in_belief_direction <= -THRESHOLD:
        return "틀림"
    return "반만"


def pair_card(no, a_label, a_rows, b_label, b_rows, belief_sign, extra=""):
    """a(믿음의 주인공) vs b. belief_sign: +1 이면 a가 많아야 믿음대로, -1 이면 a가 적어야 믿음대로."""
    a, b = mean_rate(a_rows), mean_rate(b_rows)
    diff = a - b
    verdict = judge(belief_sign * diff)
    return {
        "no": no, "head": BELIEFS[no][0], "tail": BELIEFS[no][1],
        "labels": [f"{a_label} ({len(a_rows)}일)", f"{b_label} ({len(b_rows)}일)"],
        "values": [round(a, 1), round(b, 1)],
        "verdict": verdict,
        "summary": f"{a_label} {a:.1f}명 · {b_label} {b:.1f}명 — {iga(a_label)} 100명당 {abs(diff):.1f}명 {'많음' if diff > 0 else '적음'}",
        "extra": extra,
    }


cards = []
# 믿음 1 비 vs 맑음 (비가 많아야 믿음대로)
cards.append(pair_card(1, "비 오는 날", base[base["날씨"] == "비"], "맑은 날", base[base["날씨"] == "맑음"], +1))
# 믿음 2 금요일 vs 월–목 (금요일이 적어야)
cards.append(pair_card(2, "금요일", base[base["요일"] == "금"], "월–목", base[base["요일"].isin(["월", "화", "수", "목"])], -1))
# 믿음 3 메뉴별
menu = base.groupby("메인메뉴")["rate"].agg(["mean", "size"]).sort_values("mean", ascending=False)
top_name, top_val = menu.index[0], float(menu["mean"].iloc[0])
second_val = float(menu["mean"].iloc[1])
don = float(menu.loc["돈가스", "mean"])
don_rank = list(menu.index).index("돈가스") + 1
if top_name == "돈가스" and top_val - second_val >= THRESHOLD:
    v3 = "맞음"
elif top_val - don < THRESHOLD:
    v3 = "반만"
else:
    v3 = "틀림"
cards.append({
    "no": 3, "head": BELIEFS[3][0], "tail": BELIEFS[3][1],
    "labels": [f"{m} ({int(n)}일)" for m, n in menu["size"].items()],
    "values": [round(float(v), 1) for v in menu["mean"]],
    "highlight": "돈가스",
    "verdict": v3,
    "summary": f"1등 {top_name} {top_val:.1f}명 · 돈가스 {don:.1f}명({len(menu)}개 메뉴 중 {don_rank}등) — 1등과 {top_val - don:.1f}명 차이",
    "extra": "",
})
# 믿음 4 31도 이상 vs 25–31도 (더우면 적어야)
t = base["최고기온"]
hot, warm = base[t >= HOT], base[(t >= WARM) & (t < HOT)]
cards.append(pair_card(4, "31도 이상", hot, "25–31도", warm, -1, extra=f"31도 이상인 날 {len(hot)}일"))
# 믿음 5 월요일 vs 화–목 (월요일이 적어야)
cards.append(pair_card(5, "월요일", base[base["요일"] == "월"], "화–목", base[base["요일"].isin(["화", "수", "목"])], -1))
# 메모에 없던 규칙: 월급날(모두) vs 보통 날
pay = df[df["월급날"] == 1]
p, q = mean_rate(pay), mean_rate(base)
pdiff = p - q
pay_card = {
    "no": 0, "head": "월급날엔?", "tail": "메모에 없던 규칙 — 데이터에서 따로 견주어 본 것",
    "labels": [f"월급날 ({len(pay)}일)", f"보통 날 ({len(base)}일)"],
    "values": [round(p, 1), round(q, 1)],
    "verdict": "차이 있음" if abs(pdiff) >= THRESHOLD else "차이 작음",
    "summary": f"월급날 {p:.1f}명 · 보통 날 {q:.1f}명 — 월급날이 100명당 {abs(pdiff):.1f}명 {'많음' if pdiff > 0 else '적음'}",
    "extra": "",
}
cards.append(pay_card)

# ---------------------------------------------------------------- 예보관 시험(「7」)
TEST_START = "2026-09-14"
EXTRA_SERVINGS = 10  # AI 준비 = 예보 + 10
COST_PER_SERVING = 4500  # 1인분 원가(가정)
MENU_MULT = {"돈가스": 1.1, "카레": 1.1, "샐러드": 0.9}  # 나머지 1.0
TEXT_COLS = ["요일", "날씨", "메인메뉴", "행사"]
NUM_COLS = ["최고기온", "월급날", "출근예정"]
EVENTS = {
    "2026-09-23": "추석 연휴 전날 · 돈가스",
    "2026-09-30": "비 오는 수요일 · 카레",
}

train = df[df["날짜"] < TEST_START].copy()
test = df[df["날짜"] >= TEST_START].copy()
assert len(test) == 20, len(test)
TEMP_FILL = float(train["최고기온"].median())  # 빈칸은 배우는 기간의 가운데 값


def make_X(frame, columns=None):
    """재료 → 0/1 열(drop_first 없이). columns를 주면 그 열로 맞추고 없는 열은 0."""
    f = frame[TEXT_COLS + NUM_COLS].copy()
    f["최고기온"] = f["최고기온"].fillna(TEMP_FILL)
    f["행사"] = f["행사"].replace("", "없음").fillna("없음")
    X = pd.get_dummies(f, columns=TEXT_COLS).astype(float)
    if columns is not None:
        X = X.reindex(columns=columns, fill_value=0.0)
    return X


X_train = make_X(train)
FEATURES = list(X_train.columns)
X_test = make_X(test, FEATURES)
y_train, y_test = train["식수"].to_numpy(float), test["식수"].to_numpy(float)

forecasters = {
    "선형 회귀": LinearRegression(),
    "LightGBM": LGBMRegressor(n_estimators=300, learning_rate=0.05, num_leaves=15,
                              min_child_samples=5, random_state=42, verbose=-1),
}
preds, scores = {}, {}
for name, model in forecasters.items():
    model.fit(X_train.to_numpy(), y_train)
    preds[name] = model.predict(X_test.to_numpy())
    scores[name] = float(np.mean(np.abs(preds[name] - y_test)))  # 하루 평균 몇 인분 차이
OUR = min(scores, key=scores.get)
OTHER = [n for n in scores if n != OUR][0]
our_model = forecasters[OUR]


def nutritionist_formula(day, weekday, menu_name):
    """그날 전 같은 요일 실제 식수 4개(깨끗한 표, 가장 가까운 날부터)의 평균 × 메뉴 배수."""
    prev = df[(df["날짜"] < day) & (df["요일"] == weekday)].sort_values("날짜").tail(4)
    return float(prev["식수"].mean()) * MENU_MULT.get(menu_name, 1.0)


test["AI예보"] = preds[OUR]
test["공식"] = [nutritionist_formula(d, w, m) for d, w, m in zip(test["날짜"], test["요일"], test["메인메뉴"])]
test["AI준비"] = test["AI예보"] + EXTRA_SERVINGS


def outcome(prep):
    left = (prep - test["식수"]).clip(lower=0)
    short = (test["식수"] - prep).clip(lower=0)
    return {"left": float(left.sum()), "short": float(short.sum()), "short_days": int((short > 0).sum())}


res_ai, res_f = outcome(test["AI준비"]), outcome(test["공식"])
mae_ai = scores[OUR]
mae_f = float(np.mean(np.abs(test["공식"] - test["식수"])))

score_data = {
    "dates": [d[5:].replace("-", "/") for d in test["날짜"]],
    "actual": [int(v) for v in test["식수"]],
    "ai": [round(float(v), 1) for v in test["AI예보"]],
    "formula": [round(float(v), 1) for v in test["공식"]],
    "marks": [i for i, d in enumerate(test["날짜"]) if d in EVENTS],
    "our": OUR,
}

# ---------------------------------------------------------------- 다음 주 예보(「8」)
PLAN = Path("labs/day3/lab-c/next_week_plan.csv")
plan = pd.read_csv(PLAN, encoding="utf-8-sig", dtype={"행사": str, "월급날": str})
nw = pd.DataFrame({
    "날짜": plan["날짜"], "요일": plan["요일"], "메인메뉴": plan["메인메뉴"],
    "날씨": plan["날씨예보"], "최고기온": plan["최고기온예보"].astype(float),
    "행사": plan["행사"].fillna(""), "월급날": plan["월급날"].fillna("").str.strip().eq("Y").astype(int),
    "출근예정": plan["출근예정"].astype(int),
})
nw["예보_원값"] = our_model.predict(make_X(nw, FEATURES).to_numpy())
nw["예보"] = [int(np.floor(v + 0.5)) for v in nw["예보_원값"]]  # 반올림
nw["준비"] = nw["예보"] + EXTRA_SERVINGS
nw["공식"] = [int(np.floor(nutritionist_formula(d, w, m) + 0.5)) for d, w, m in zip(nw["날짜"], nw["요일"], nw["메인메뉴"])]
nw_max, nw_min = nw["예보"].idxmax(), nw["예보"].idxmin()


def eunneun(word):
    ch = word[-1]
    if "가" <= ch <= "힣":
        return word + ("은" if (ord(ch) - 0xAC00) % 28 else "는")
    return word + "은"


belief_by_no = {c["no"]: c for c in cards}
menu_rank = {m: i + 1 for i, m in enumerate(menu.index)}


def comment(r):
    """그날 조건 + 영양사님 공식과의 차이로 한 줄. 근거 숫자는 위에서 계산한 값만."""
    hints = []
    if r["월급날"] == 1:
        hints.append(f"월급날은 기록상 100명당 {abs(pdiff):.1f}명 {'적게' if pdiff < 0 else '많이'} 오셨어요")
    if r["날씨"] == "비" and belief_by_no[1]["verdict"] == "맞음":
        hints.append(f"비 예보가 있어요(비 오는 날 100명당 {belief_by_no[1]['values'][0]}명 · 맑은 날 {belief_by_no[1]['values'][1]}명)")
    if r["요일"] == "금" and belief_by_no[2]["verdict"] == "맞음":
        hints.append(f"금요일이에요(금요일 100명당 {belief_by_no[2]['values'][0]}명 · 월–목 {belief_by_no[2]['values'][1]}명)")
    if r["행사"]:
        hints.append(f"{r['행사']} 날이라 출근예정이 {r['출근예정']}명이에요")
    m = r["메인메뉴"]
    if m in menu_rank:
        hints.append(f"{eunneun(m)} 메뉴 {len(menu_rank)}개 중 {menu_rank[m]}등(100명당 {menu.loc[m, 'mean']:.1f}명)이에요")
    diff = r["예보"] - r["공식"]
    if diff == 0:
        tail = f"영양사님 공식({r['공식']}인분)과 같아요."
    else:
        tail = f"영양사님 공식({r['공식']}인분)보다 {abs(diff)}명 {'많게' if diff > 0 else '적게'} 봤어요."
    return "영양사님, " + " · ".join(hints[:2]) + ". " + tail


nw["코멘트"] = [comment(r) for _, r in nw.iterrows()]

# ---------------------------------------------------------------- 콘솔 요약
print("[다음 주 예보] (우리 예보관: " + OUR + ")")
for i, r in nw.iterrows():
    mark = " ← 가장 많음" if i == nw_max else (" ← 가장 적음" if i == nw_min else "")
    print(f"  {r['날짜']}({r['요일']}) 예보 {r['예보']}명 · 준비 {r['준비']}인분 · 공식 {r['공식']}인분{mark}")
    print(f"    {r['코멘트']}")
print(f"\n[예보관 시험] 배우는 기간 {len(train)}일(~{train['날짜'].max()}) · 시험 {len(test)}일({test['날짜'].min()}~{test['날짜'].max()})")
for n, s in scores.items():
    print(f"  {n}: 하루 평균 {s:.1f}인분 차이" + ("  ← 우리 예보관" if n == OUR else ""))
print(f"  영양사님 공식: 하루 평균 {mae_f:.1f}인분 차이")
for d in EVENTS:
    r = test[test["날짜"] == d].iloc[0]
    print(f"  {d}: 실제 {r['식수']} · AI 예보 {r['AI예보']:.1f}(준비 {r['AI준비']:.1f}) · 공식 {r['공식']:.1f}")
print(f"  남은 밥 AI {res_ai['left']:.0f}인분({res_ai['left'] * COST_PER_SERVING:,.0f}원) · 공식 {res_f['left']:.0f}인분({res_f['left'] * COST_PER_SERVING:,.0f}원)")
print(f"  모자란 밥 AI {res_ai['short']:.0f}인분 {res_ai['short_days']}일 · 공식 {res_f['short']:.0f}인분 {res_f['short_days']}일")
print()
print(f"기록 기간 {PERIOD[0]} ~ {PERIOD[1]} · 깨끗한 표 {len(df)}줄 · 비교에 쓴 보통 날 {len(base)}일")
for c in cards:
    print(f"[{c['no'] or '월급날'}] {c['head']} → {c['verdict']} | {c['summary']}" + (f" | {c['extra']}" if c["extra"] else ""))
print("메뉴별:", dict(zip(menu.index, [round(float(v), 1) for v in menu["mean"]])))

# ---------------------------------------------------------------- 페이지
def esc(s):
    return html.escape(str(s))


def span_nw(a, b):
    """'시작 ~ 끝' 날짜를 한 덩어리로(줄바꿈이 날짜 가운데서 일어나지 않게)."""
    return f'<span class="nw">{esc(a)} ~ {esc(b)}</span>'


def md(d):
    """'2026-10-19' → '10/19'"""
    return f"{int(d[5:7])}/{int(d[8:])}"


def badge_html(verdict):
    color = BADGE_COLOR.get(verdict, GRAY)
    return f'<span class="badge" style="background:{color}">{esc(verdict)}</span>'


def card_html(i, c):
    title = f"믿음 {c['no']}" if c["no"] else "메모에 없던 규칙"
    tall = " tall" if "highlight" in c else ""
    extra = f'<p class="extra">{esc(c["extra"])}</p>' if c["extra"] else ""
    return f"""
<article class="card{' wide' if tall else ''}">
  <div class="card-top"><span class="tag">{esc(title)}</span>{badge_html(c['verdict'])}</div>
  <h3>{esc(c['head'])}</h3>
  <p class="quote">{esc(c['tail'])}</p>
  <p class="nums">{esc(c['summary'])}</p>
  {extra}
  <div class="chart{tall}"><canvas id="belief-chart-{i}" aria-label="{esc(title)} 막대 그래프"></canvas></div>
</article>"""


page_data = {
    "colors": {"accent": ACCENT, "warn": WARN, "gray": GRAY, "light": "#d0d5dc"},
    "beliefs": [{"labels": c["labels"], "values": c["values"], "verdict": c["verdict"],
                 "highlight": c.get("highlight")} for c in cards],
    "score": score_data,
}


def won(servings):
    return f"{servings * COST_PER_SERVING:,.0f}원"


def event_note(d):
    r = test[test["날짜"] == d].iloc[0]
    return (f'<li><b>{int(d[5:7])}/{int(d[8:])}({esc(EVENTS[d])})</b> — 실제 {int(r["식수"])}명 · '
            f'우리 예보관 {r["AI예보"]:.0f}명(준비 {r["AI준비"]:.0f}인분) · 영양사님 공식 {r["공식"]:.0f}인분</li>')


def compare_card(title, ai_main, ai_sub, f_main, f_sub, note=""):
    return f"""
<article class="card stat">
  <h3>{esc(title)}</h3>
  <div class="vs">
    <div><span class="who ai">AI({esc(OUR)})</span><span class="big">{esc(ai_main)}</span><span class="small">{esc(ai_sub)}</span></div>
    <div><span class="who">영양사님 공식</span><span class="big">{esc(f_main)}</span><span class="small">{esc(f_sub)}</span></div>
  </div>
  {f'<p class="extra">{esc(note)}</p>' if note else ''}
</article>"""


models_html = "".join(
    f'<div class="model{" chosen" if n == OUR else ""}"><span class="mname">{esc(n)}</span>'
    f'<span class="big">{scores[n]:.1f}<small>인분</small></span>'
    f'<span class="small">{"우리 예보관으로 고름" if n == OUR else "이번 시험에서는 짐"}</span></div>'
    for n in forecasters)

def day_card(i, r):
    mmdd = f"{int(r['날짜'][5:7])}/{int(r['날짜'][8:])}"
    flag = ""
    if i == nw_max:
        flag = '<span class="flag hi">이번 주 가장 많음</span>'
    elif i == nw_min:
        flag = '<span class="flag lo">이번 주 가장 적음</span>'
    chips = [r["날씨"], r["메인메뉴"]] + ([r["행사"]] if r["행사"] else []) + (["월급날"] if r["월급날"] == 1 else [])
    return f"""
<article class="day{' is-hi' if i == nw_max else ''}{' is-lo' if i == nw_min else ''}">
  <div class="day-top"><span class="date">{esc(mmdd)} <b>{esc(r['요일'])}</b></span>{flag}</div>
  <div class="ppl">{r['예보']}<small>명</small></div>
  <div class="prep">준비 {r['준비']}인분</div>
  <div class="small">영양사님 공식이면 {r['공식']}인분</div>
  <div class="chips">{''.join(f'<span class="chip">{esc(c)}</span>' for c in chips)}</div>
  <p class="cmt">{esc(r['코멘트'])}</p>
</article>"""


week_html = f"""
<section class="section" id="nextweek">
  <h2>다음 주 예보 <span class="nw">({esc(md(nw['날짜'].min()))}–{esc(md(nw['날짜'].max()))})</span></h2>
  <p class="lead">우리 예보관({esc(OUR)})에게 다음 주 계획(메뉴 · 날씨예보 · 최고기온예보 · 행사 · 월급날 · 출근예정)을 물었습니다. 예보는 반올림했고, 준비는 예보 + {EXTRA_SERVINGS}인분입니다.</p>
  <div class="week">{''.join(day_card(i, r) for i, r in nw.iterrows())}
  </div>
</section>"""

score_html = f"""
<section class="section" id="scorecard">
  <h2>예보 성적표</h2>
  <p class="lead">{span_nw(train['날짜'].min(), train['날짜'].max())}의 기록({len(train)}일)으로 배우고, 그 뒤 {len(test)}일({span_nw(test['날짜'].min(), test['날짜'].max())})로 시험했습니다. 시험 기간은 배울 때 쓰지 않았습니다.
  성적은 <b>하루 평균 몇 인분 차이</b>(날마다 예보와 실제의 차이를 크기만 재어 평균)입니다.</p>
  <div class="models">{models_html}</div>
  <p class="note">복잡한 쪽이 늘 이기지는 않는다 — 시험으로 고른다. 예보관 설정은 모두 같은 결과를 보려고 고정했습니다.</p>
  <article class="card">
    <h3>시험 {len(test)}일 — 실제 · 우리 예보관({esc(OUR)}) · 영양사님 공식</h3>
    <div class="chart line"><canvas id="score-chart" aria-label="시험 기간 선 그래프"></canvas></div>
    <ul class="events">{''.join(event_note(d) for d in EVENTS)}</ul>
  </article>
  <p class="lead">준비량: AI = 우리 예보관의 예보 + {EXTRA_SERVINGS}인분, 영양사님 = 공식. 1인분 원가 {COST_PER_SERVING:,}원(가정).</p>
  <div class="grid three">
    {compare_card("하루 평균 몇 인분 차이", f"{mae_ai:.1f}인분", "예보와 실제", f"{mae_f:.1f}인분", "공식과 실제")}
    {compare_card(f"남은 밥({len(test)}일 합계)", f"{res_ai['left']:.0f}인분", won(res_ai['left']), f"{res_f['left']:.0f}인분", won(res_f['left']))}
    {compare_card(f"모자란 밥({len(test)}일 합계)", f"{res_ai['short']:.0f}인분", f"모자란 날 {res_ai['short_days']}일", f"{res_f['short']:.0f}인분", f"모자란 날 {res_f['short_days']}일", "모자란 밥 = 컵라면을 드신 분")}
  </div>
</section>"""

# ---------------------------------------------------------------- 9-② '만약에' 시뮬레이터
SIM_NAME = "선형 회귀"
sim_model = forecasters[SIM_NAME]  # 우리 예보관이 LightGBM이면 이 구역만 선형 회귀
SIM_NOTE = "" if OUR == SIM_NAME else f"우리 예보관은 {OUR}이지만, 이 구역만 선형 회귀로 계산합니다."
BASE_DAY = {"요일": "화", "날씨": "맑음", "최고기온": 22.0, "메인메뉴": "비빔밥", "행사": "", "월급날": 0, "출근예정": 470}


def sim_x(day):
    """JS와 같은 방법: 고른 글자 값은 그 열만 1, 나머지 0 · 숫자는 그대로."""
    ev = day["행사"] or "없음"
    on = {f"요일_{day['요일']}", f"날씨_{day['날씨']}", f"메인메뉴_{day['메인메뉴']}", f"행사_{ev}"}
    num = {"최고기온": float(day["최고기온"]), "월급날": float(day["월급날"]), "출근예정": float(day["출근예정"])}
    return [num[f] if f in num else (1.0 if f in on else 0.0) for f in FEATURES]


def sim_predict(day):
    y = float(sim_model.intercept_)
    for c, v in zip(sim_model.coef_, sim_x(day)):
        y += float(c) * v
    return y


def r_half(v):
    return int(np.floor(v + 0.5))


# 스스로 확인: '절편 + 계수×값' 계산이 모델 예보와 같은지
assert abs(sim_predict(BASE_DAY) - float(sim_model.predict(make_X(pd.DataFrame([BASE_DAY]), FEATURES).to_numpy())[0])) < 1e-6
presets = []
for _, r in nw.iterrows():
    day = {k: r[k] for k in ["요일", "날씨", "최고기온", "메인메뉴", "행사", "월급날", "출근예정"]}
    day = {**day, "최고기온": float(day["최고기온"]), "월급날": int(day["월급날"]), "출근예정": int(day["출근예정"])}
    if SIM_NAME == OUR:
        assert r_half(sim_predict(day)) == r["예보"], (r["날짜"], sim_predict(day), r["예보"])
    presets.append({"label": f"{int(r['날짜'][5:7])}/{int(r['날짜'][8:])}({r['요일']})", **day,
                    "행사": day["행사"] or "없음", "card": int(r["예보"]) if SIM_NAME == OUR else None})
base_pred = r_half(sim_predict(BASE_DAY))
print(f"[만약에] 기준 하루 예보 {base_pred}명 · 다음 주 불러오기 5일 모두 카드 숫자와 같음({SIM_NAME})")

# 영양사님 공식(고른 조건): 다음 주 첫날 전 같은 요일 최근 4개 평균 × 메뉴 배수 — 다음 주 카드의 공식과 같은 기준
F_CUTOFF = nw["날짜"].min()
f_avg = {w: nutritionist_formula(F_CUTOFF, w, "") for w in ["월", "화", "수", "목", "금"]}
for p, (_, r) in zip(presets, nw.iterrows()):
    assert r_half(f_avg[p["요일"]] * MENU_MULT.get(p["메인메뉴"], 1.0)) == r["공식"], (r["날짜"], r["공식"])
    p["cardFormula"] = int(r["공식"])
base_formula = r_half(f_avg[BASE_DAY["요일"]] * MENU_MULT.get(BASE_DAY["메인메뉴"], 1.0))
print(f"[만약에] 기준 하루 공식 {base_formula}인분 · 다음 주 5일 공식도 카드와 같음")

sim_data = {
    "formulaAvg": f_avg,
    "menuMult": MENU_MULT,
    "intercept": float(sim_model.intercept_),
    "coef": [[f, float(c)] for f, c in zip(FEATURES, sim_model.coef_)],
    "base": {**BASE_DAY, "행사": "없음"},
    "basePred": base_pred,
    "extra": EXTRA_SERVINGS,
    "presets": presets,
}
page_data["sim"] = sim_data

sel_opts = {
    "요일": ["월", "화", "수", "목", "금"],
    "날씨": ["맑음", "흐림", "비", "눈"],
    "메인메뉴": sorted(df["메인메뉴"].unique()),
    "행사": ["없음"] + sorted(e for e in df["행사"].unique() if e),
}


def select_html(key, label, options):
    opts = "".join(f'<option value="{esc(o)}">{esc(o)}</option>' for o in options)
    return f'<label class="field"><span>{esc(label)}</span><select data-k="{esc(key)}">{opts}</select></label>'


whatif_html = f"""
<section class="section" id="whatif">
  <h2>만약에 — 조건을 골라 보기</h2>
  <p class="lead">조건을 바꾸면 우리 예보관의 예보가 바로 다시 계산됩니다(배운 모델의 절편과 열마다의 계수를 페이지에 넣어 두고 '절편 + 계수 × 값'으로 더합니다). 처음 값은 기준 하루(화 · 맑음 · 22도 · 비빔밥 · 행사 없음 · 월급날 아님 · 출근 470명)입니다.</p>
  {f'<p class="note">{esc(SIM_NOTE)}</p>' if SIM_NOTE else ''}
  <article class="card">
    <div class="presets"><span class="small">다음 주 하루 불러오기</span>{''.join(f'<button type="button" class="preset" data-i="{i}">{esc(p["label"])}</button>' for i, p in enumerate(presets))}</div>
    <div class="fields">
      {select_html("요일", "요일", sel_opts["요일"])}
      {select_html("날씨", "날씨", sel_opts["날씨"])}
      {select_html("메인메뉴", "메인메뉴", sel_opts["메인메뉴"])}
      {select_html("행사", "행사", sel_opts["행사"])}
      <label class="field"><span>월급날</span><select data-k="월급날"><option value="0">아님</option><option value="1">맞음</option></select></label>
      <label class="field"><span>출근 인원(명)</span><input type="number" data-k="출근예정" min="0" step="1" inputmode="numeric"></label>
      <label class="field"><span>최고기온(도)</span><input type="number" data-k="최고기온" step="0.1" inputmode="decimal"></label>
    </div>
    <div class="sim-out">
      <div class="sim-col ai">
        <span class="who ai">우리 예보관({esc(SIM_NAME)})</span>
        <div class="sim-big" id="sim-big">-</div>
        <div class="sim-sub" id="sim-sub">-</div>
      </div>
      <div class="sim-col">
        <span class="who">영양사님 공식이면</span>
        <div class="sim-big" id="sim-f">-</div>
        <div class="sim-sub" id="sim-fsub">-</div>
        <div class="small">공식은 요일과 메뉴만 봅니다 — 최근 같은 요일 4번의 평균 × 메뉴 배수(돈가스 · 카레 1.1, 샐러드 0.9, 나머지 1.0). 날씨 · 행사 · 월급날 · 출근 인원 · 기온은 바꿔도 그대로입니다.</div>
      </div>
    </div>
    <div class="small" id="sim-check"></div>
  </article>
</section>"""

# ---------------------------------------------------------------- 9-③ 아침 브리핑(말투: 상냥하게)
def wd_full(w):
    return w + "요일"


nw["차이"] = nw["예보"] - nw["공식"]


def josa(word, with_batchim, without):
    ch = word[-1]
    if "가" <= ch <= "힣":
        return word + (with_batchim if (ord(ch) - 0xAC00) % 28 else without)
    return word + with_batchim


def why_diff(r):
    """공식과 다른 까닭 — 감 검증에서 계산한 방향과 같은 조건만 고른다."""
    sign = 1 if r["차이"] > 0 else -1
    conds = []
    if r["요일"] == "금" and belief_by_no[2]["verdict"] == "맞음" and sign < 0:
        conds.append("금요일")
    if r["월급날"] == 1 and np.sign(pdiff) == sign:
        conds.append("월급날")
    if r["날씨"] == "비" and belief_by_no[1]["verdict"] == "맞음" and sign > 0:
        conds.append("비 예보")
    c_phrase = ""
    if conds:
        joined = " · ".join(conds)
        lead = josa(joined, "이", "가") + " 겹치는 날이라" if len(conds) > 1 else josa(joined, "이라", "라")
        c_phrase = f"{lead} 기록상 {'적게' if sign < 0 else '많이'} 오시는 조건"
    mult = MENU_MULT.get(r["메인메뉴"], 1.0)
    m_phrase = ""
    if mult != 1.0 and (mult - 1) * sign < 0:
        m_phrase = f"공식은 {josa(r['메인메뉴'], '이라서', '라서')} {mult:g}배로 {'늘려' if mult > 1 else '줄여'} 잡거든요"
    if c_phrase and m_phrase:
        return f"{c_phrase}이고, {m_phrase}"
    if c_phrase:
        return f"{c_phrase}이거든요"
    if m_phrase:
        return m_phrase
    return "같은 요일 최근 평균과 오늘 조건(메뉴 · 행사 · 출근예정)이 달라서예요"


def traits(r):
    t = [wd_full(r["요일"])]
    if r["날씨"] in ("비", "눈"):
        t.append(r["날씨"])
    t.append(r["메인메뉴"])
    if r["행사"]:
        t.append(r["행사"])
    if int(r["월급날"]) == 1:
        t.append("월급날")
    return t


similar = {d: [] for d in nw["날짜"]}  # 지난달 9/23 · 9/30과 2가지 이상 겹치는 날
for d in EVENTS:
    past = test[test["날짜"] == d].iloc[0]
    for _, r in nw.iterrows():
        shared = [x for x in traits(r) if x in traits(past)]
        if len(shared) >= 2:
            similar[r["날짜"]].append(f"지난달 {md(d)}처럼 {' · '.join(shared)} 날이에요(그날 공식 {r_half(past['공식'])}인분 · 실제 {int(past['식수'])}명).")


def daily_lines(i, r):
    cond = [r["날씨"], r["메인메뉴"]] + ([r["행사"]] if r["행사"] else []) + (["월급날"] if r["월급날"] == 1 else [])
    rank = " 이번 주에서 가장 많이 오시는 날이에요." if i == nw_max else (" 이번 주에서 가장 적게 오시는 날이에요." if i == nw_min else "")
    diff = ("공식과 같게 봤어요." if r["차이"] == 0 else
            f"공식보다 {abs(r['차이'])}명 {'적게' if r['차이'] < 0 else '많게'} 봤는데, {why_diff(r)}.")
    return ([f"영양사님, 좋은 아침이에요! 총무팀 최 대리(가상)예요. 오늘 {md(r['날짜'])}({r['요일']}) 점심 예보 보내 드려요.",
             f"오늘은 {r['예보']}명쯤 오실 것 같아요. AI 기준 준비는 {r['준비']}인분이고, 영양사님 공식이면 {r['공식']}인분이에요.",
             f"오늘 조건은 {' · '.join(cond)} · 출근예정 {r['출근예정']}명이에요.{rank}",
             diff]
            + similar[r["날짜"]]
            + ["준비량은 영양사님이 정해 주세요. 오늘도 좋은 하루 보내세요!"])


daily = [(r, daily_lines(i, r)) for i, r in nw.iterrows()]
page_data["brief"] = ["\n".join(lines) for _, lines in daily]
print("[아침 브리핑 — 요일마다 하루 치]")
for r, lines in daily:
    print(f"  ({r['날짜']})")
    for ln in lines:
        print("    " + ln)

brief_cols = ["날짜", "요일", "메뉴", "예보", "준비 인분", "공식이면"]
brief_rows = [[md(r["날짜"]), r["요일"], r["메인메뉴"], f"{r['예보']}명", f"{r['준비']}인분", f"{r['공식']}인분"]
              for _, r in nw.iterrows()]


def daily_card(k, r, lines):
    return f"""
    <article class="card brief-day">
      <div class="brief-top"><h3>{esc(md(r['날짜']))}({esc(r['요일'])}) 아침에 보낼 글</h3>
        <button type="button" class="copy" data-i="{k}">브리핑 복사</button></div>
      <details class="bd"{' open' if k == 0 else ''}><summary>{esc(lines[1])}</summary>
        <div class="bubble" id="brief-text-{k}">{''.join(f'<p>{esc(ln)}</p>' for ln in lines)}</div>
      </details>
      <span class="small brief-msg" id="brief-msg-{k}"></span>
    </article>"""


brief_html = f"""
<section class="section" id="brief">
  <h2>아침 브리핑</h2>
  <p class="lead">영양사님께 매일 아침 메신저로 그대로 보낼 글 5개입니다(요일마다 하루 치). 숫자는 모두 위 계산에서 가져왔습니다.</p>
  <div class="briefs">{''.join(daily_card(k, r, lines) for k, (r, lines) in enumerate(daily))}
  </div>
  <article class="card">
    <h3>이번 주 한눈에</h3>
    <table class="btable">
      <thead><tr>{''.join(f'<th>{esc(c)}</th>' for c in brief_cols)}</tr></thead>
      <tbody>{''.join('<tr>' + ''.join(f'<td>{esc(v)}</td>' for v in row) + '</tr>' for row in brief_rows)}</tbody>
    </table>
  </article>
</section>"""



# ---------------------------------------------------------------- 다음 주 메뉴판(일러스트 · 수강생 요청)
import random as _random

INK, LIGHT, LINE = "#1d2329", "#d0d5dc", "#e3e6ea"


def _plate(rx=100, ry=42):
    return (f'<ellipse cx="120" cy="112" rx="{rx}" ry="{ry - 4}" fill="{LINE}"/>'
            f'<ellipse cx="120" cy="104" rx="{rx}" ry="{ry}" fill="#fff" stroke="{INK}" stroke-width="2.5"/>'
            f'<ellipse cx="120" cy="104" rx="{rx - 22}" ry="{ry - 12}" fill="none" stroke="{LIGHT}" stroke-width="2"/>')


def _jeyuk(rng):
    s = _plate()
    for _ in range(10):
        x, y, a = rng.uniform(62, 150), rng.uniform(84, 108), rng.uniform(-35, 35)
        s += (f'<rect x="{x:.1f}" y="{y:.1f}" width="28" height="12" rx="6" fill="{WARN}" stroke="{INK}" stroke-width="1.8" '
              f'transform="rotate({a:.0f} {x + 14:.1f} {y + 6:.1f})"/>')
    for _ in range(5):
        x, y = rng.uniform(70, 160), rng.uniform(86, 112)
        s += f'<path d="M{x:.1f} {y:.1f} q10 -8 20 0" fill="none" stroke="{INK}" stroke-width="2" stroke-linecap="round" opacity=".55"/>'
    for _ in range(14):
        x, y = rng.uniform(70, 168), rng.uniform(84, 114)
        s += f'<ellipse cx="{x:.1f}" cy="{y:.1f}" rx="2.2" ry="1.2" fill="#fff" stroke="{INK}" stroke-width=".8"/>'
    return s


def _salad(rng):
    s = f'<ellipse cx="120" cy="138" rx="70" ry="10" fill="{LINE}"/>'
    for i in range(9):
        x = 44 + i * 19 + rng.uniform(-4, 4)
        a = rng.uniform(-40, 40)
        s += (f'<path d="M{x:.1f} 84 q-14 -34 4 -50 q18 16 4 50 z" fill="{LIGHT}" stroke="{INK}" stroke-width="2" '
              f'transform="rotate({a:.0f} {x:.1f} 84)"/>')
    for x, y in [(78, 70), (122, 62), (160, 72), (100, 76)]:
        s += (f'<circle cx="{x}" cy="{y}" r="9" fill="{WARN}" stroke="{INK}" stroke-width="2"/>'
              f'<path d="M{x - 3} {y - 8} l3 3 l3 -3" fill="none" stroke="{INK}" stroke-width="1.5"/>')
    s += (f'<path d="M28 82 Q120 176 212 82 Z" fill="#fff" stroke="{INK}" stroke-width="2.5"/>'
          f'<path d="M44 104 Q120 150 196 104" fill="none" stroke="{WARN}" stroke-width="5" opacity=".8"/>'
          f'<ellipse cx="120" cy="82" rx="92" ry="12" fill="none" stroke="{INK}" stroke-width="2.5"/>')
    return s


def _curry(rng):
    s = _plate(104, 44)
    s += f'<path d="M100 72 C150 64 196 84 196 104 C196 126 150 134 112 126 Z" fill="{WARN}" stroke="{INK}" stroke-width="2.2"/>'
    s += f'<ellipse cx="88" cy="98" rx="50" ry="26" fill="#fff" stroke="{INK}" stroke-width="2.2"/>'
    for _ in range(16):
        x, y, a = rng.uniform(52, 124), rng.uniform(84, 112), rng.uniform(-60, 60)
        s += (f'<ellipse cx="{x:.1f}" cy="{y:.1f}" rx="3.2" ry="1.6" fill="none" stroke="{INK}" stroke-width="1" '
              f'opacity=".5" transform="rotate({a:.0f} {x:.1f} {y:.1f})"/>')
    for x, y, f in [(150, 92, "#fff"), (172, 106, LIGHT), (146, 114, "#fff"), (180, 90, LIGHT)]:
        s += f'<rect x="{x}" y="{y}" width="13" height="11" rx="3" fill="{f}" stroke="{INK}" stroke-width="1.8"/>'
    return s


def _fish(rng):
    s = _plate(106, 40)
    s += (f'<path d="M48 100 Q108 62 168 100 Q108 136 48 100 Z" fill="{LIGHT}" stroke="{INK}" stroke-width="2.5"/>'
          f'<path d="M166 100 L198 80 L192 100 L198 120 Z" fill="{LIGHT}" stroke="{INK}" stroke-width="2.5" stroke-linejoin="round"/>'
          f'<circle cx="68" cy="96" r="4.5" fill="#fff" stroke="{INK}" stroke-width="2"/><circle cx="68" cy="96" r="1.8" fill="{INK}"/>'
          f'<path d="M84 86 q-6 14 0 28" fill="none" stroke="{INK}" stroke-width="2"/>')
    for i in range(5):
        x = 98 + i * 14
        s += f'<path d="M{x} 84 l-10 32" stroke="{INK}" stroke-width="2.4" opacity=".7" stroke-linecap="round"/>'
    for _ in range(7):
        x, y = rng.uniform(92, 158), rng.uniform(90, 110)
        s += f'<ellipse cx="{x:.1f}" cy="{y:.1f}" rx="4" ry="2.4" fill="{WARN}" opacity=".55"/>'
    s += (f'<path d="M184 128 a14 14 0 0 1 28 0 z" fill="{WARN}" stroke="{INK}" stroke-width="2"/>'
          f'<path d="M198 128 v-12 M190 120 l8 8 M206 120 l-8 8" stroke="#fff" stroke-width="1.6"/>')
    return s


def _donkatsu(rng):
    s = _plate()
    s += f'<rect x="44" y="78" width="118" height="42" rx="16" fill="{WARN}" fill-opacity=".6" stroke="{INK}" stroke-width="2.5"/>'
    for _ in range(46):
        x, y = rng.uniform(52, 156), rng.uniform(84, 114)
        s += f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{rng.uniform(1, 2.2):.1f}" fill="{WARN}" stroke="{INK}" stroke-width=".6"/>'
    for x in (72, 98, 124, 146):
        s += f'<path d="M{x} 79 l-4 40" stroke="{INK}" stroke-width="2"/>'
    s += (f'<path d="M52 92 l10 -6 l10 6 l10 -6 l10 6 l10 -6 l10 6 l10 -6 l10 6 l10 -6 l10 6" fill="none" stroke="{INK}" '
          f'stroke-width="3.5" stroke-linejoin="round" opacity=".85"/>')
    for _ in range(14):
        x, y = rng.uniform(168, 204), rng.uniform(84, 116)
        s += f'<path d="M{x:.1f} {y:.1f} q8 -4 14 2" fill="none" stroke="{INK}" stroke-width="1.6" opacity=".55" stroke-linecap="round"/>'
    return s


def _bowl(rng):  # 그림이 없는 메뉴용
    return (f'<ellipse cx="120" cy="138" rx="66" ry="9" fill="{LINE}"/>'
            f'<path d="M48 88 Q120 170 192 88 Z" fill="#fff" stroke="{INK}" stroke-width="2.5"/>'
            f'<path d="M58 88 Q120 40 182 88 Z" fill="{LIGHT}" stroke="{INK}" stroke-width="2.2"/>')


FOOD_DRAW = {"제육볶음": _jeyuk, "샐러드": _salad, "카레": _curry, "생선구이": _fish, "돈가스": _donkatsu}


def food_svg(menu_name):
    rng = _random.Random(menu_name)  # 메뉴 이름으로 고정 — 같은 입력이면 같은 그림
    body = FOOD_DRAW.get(menu_name, _bowl)(rng)
    return (f'<svg viewBox="0 20 240 134" role="img" aria-label="{esc(menu_name)} 그림" '
            f'xmlns="http://www.w3.org/2000/svg">{body}</svg>')


def menu_card(i, r):
    flag = ""
    if i == nw_max:
        flag = '<span class="flag hi">가장 많음</span>'
    elif i == nw_min:
        flag = '<span class="flag lo">가장 적음</span>'
    return f"""
    <article class="menu-item">
      <div class="menu-top"><span class="date">{esc(md(r['날짜']))} <b>{esc(wd_full(r['요일']))}</b></span>{flag}</div>
      <div class="menu-art">{food_svg(r['메인메뉴'])}</div>
      <h3 class="menu-name">{esc(r['메인메뉴'])}</h3>
      <p class="menu-meta"><span class="nw">예보 {r['예보']}명</span> · <span class="nw">준비 {r['준비']}인분</span></p>
    </article>"""


menu_html = f"""
<section class="section" id="menuboard">
  <h2>다음 주 메뉴판 <span class="nw">({esc(md(nw['날짜'].min()))}–{esc(md(nw['날짜'].max()))})</span></h2>
  <p class="lead">한빛식당(가상) 다음 주 점심 메뉴입니다. 그림은 메뉴를 알아보기 쉽게 그린 일러스트이고, 실제 음식 사진이 아닙니다.</p>
  <div class="menu-board">{''.join(menu_card(i, r) for i, r in nw.iterrows())}
  </div>
</section>"""

# ---------------------------------------------------------------- 「10」 바로가기 · 만든 방법
NAV_ITEMS = [("brief", "아침 브리핑"), ("whatif", "만약에"), ("menuboard", "메뉴판"), ("nextweek", "다음 주 예보"),
             ("scorecard", "예보 성적표"), ("beliefs", "감 검증"), ("method", "만든 방법")]
nav_html = ('<nav class="jump" aria-label="구역 바로가기">'
            + "".join(f'<a href="#{k}">{esc(t)}</a>' for k, t in NAV_ITEMS) + "</nav>")

method_html = f"""
<footer class="section method" id="method">
  <h2>만든 방법</h2>
  <ul>
    <li>데이터: (가상) 한빛정밀(주) 본사 구내식당 '한빛식당' 점심 기록 — 실습용 가상 자료. 기록 기간 {span_nw(PERIOD[0], PERIOD[1])}, 정제 뒤 {len(df)}줄(영업일).</li>
    <li>예보관 두 명: 선형 회귀 · LightGBM. 시험 {len(test)}일 성적으로 <b>{esc(OUR)}</b>를 골랐습니다(하루 평균 {scores[OUR]:.1f}인분 차이 · {esc(OTHER)} {scores[OTHER]:.1f}인분).</li>
    <li>설정은 모두 같은 결과를 보려고 고정했습니다.</li>
    <li>1인분 원가 {COST_PER_SERVING:,}원은 가정입니다. 만든 사람: 총무팀 최 대리(가상).</li>
    <li><b>결정은 영양사님이 합니다.</b> 이 페이지는 준비량을 정하는 데 참고하는 자료입니다.</li>
  </ul>
</footer>"""

data_json = json.dumps(page_data, ensure_ascii=False, sort_keys=True).replace("</", "<\\/")

header_html = f"""
<header class="head">
  <h1>한빛식당 밥 예보</h1>
  <p class="intro">(가상) 한빛정밀(주) 본사 구내식당 · 기록 기간 {span_nw(PERIOD[0], PERIOD[1])} · 만든 사람 총무팀 최 대리(가상)</p>
</header>"""

beliefs_html = f"""
<section class="section" id="beliefs">
  <h2>영양사님 감 검증</h2>
  <p class="lead">출근 인원이 다른 날도 견줄 수 있게 <b>출근 100명당 식수</b>(식수 ÷ 출근예정 × 100)로 비교했습니다. 행사가 없고 월급날이 아닌 날 {len(base)}일만 썼습니다(월급날 카드는 월급날 모두).
  100명당 {THRESHOLD:g}명 이상 차이 나면 '차이 있음'(사람이 정한 선) — 믿음대로면 <b>맞음</b>, 차이가 {THRESHOLD:g}명보다 작으면 <b>반만</b>, 반대면 <b>틀림</b>.</p>
  <div class="grid">{''.join(card_html(i, c) for i, c in enumerate(cards))}
  </div>
</section>"""

PAGE = """<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>한빛식당 밥 예보</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Noto+Sans+KR:wght@400;500;700&display=swap" rel="stylesheet">
<script src="https://cdnjs.cloudflare.com/ajax/libs/Chart.js/4.4.1/chart.umd.min.js"></script>
<style>
  :root { --accent: __ACCENT__; --warn: __WARN__; --gray: __GRAY__; --bg: #f5f6f8; --card: #ffffff; --ink: #1d2329; --sub: #5c6670; --line: #e3e6ea; }
  * { box-sizing: border-box; }
  html, body { margin: 0; padding: 0; }
  body { background: var(--bg); color: var(--ink); font-family: "Noto Sans KR", sans-serif; font-size: 16px; line-height: 1.6;
         word-break: keep-all; overflow-wrap: break-word; }
  main { max-width: 1080px; margin: 0 auto; padding: 24px 16px 48px; }
  .head h1 { margin: 0 0 4px; font-size: 28px; }
  .intro { margin: 0; color: var(--sub); font-size: 15px; }
  .section { margin-top: 32px; }
  .section h2 { font-size: 22px; margin: 0 0 8px; padding-left: 10px; border-left: 4px solid var(--accent); }
  .lead { color: var(--sub); font-size: 15px; margin: 0 0 16px; }
  .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(100%, 320px), 1fr)); gap: 16px; }
  .card { background: var(--card); border: 1px solid var(--line); border-radius: 12px; padding: 16px; min-width: 0; }
  .card.wide { grid-column: 1 / -1; }
  .card-top { display: flex; justify-content: space-between; align-items: center; gap: 8px; }
  .tag { color: var(--sub); font-size: 14px; font-weight: 500; }
  .badge { color: #fff; font-size: 14px; font-weight: 700; padding: 2px 12px; border-radius: 999px; white-space: nowrap; }
  .card h3 { margin: 8px 0 2px; font-size: 18px; }
  .quote { margin: 0 0 8px; color: var(--sub); font-size: 15px; }
  .nums { margin: 0; font-size: 15px; font-weight: 500; }
  .extra { margin: 2px 0 0; font-size: 14px; color: var(--sub); }
  .chart { position: relative; height: 130px; margin-top: 10px; }
  .chart.tall { height: 340px; }
  .chart.line { height: 280px; }
  .models { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 220px), 1fr)); gap: 12px; }
  .model { background: var(--card); border: 1px solid var(--line); border-radius: 12px; padding: 14px 16px; display: flex; flex-direction: column; }
  .model.chosen { border: 2px solid var(--accent); }
  .mname { font-weight: 700; }
  .big { font-size: 30px; font-weight: 700; line-height: 1.3; }
  .big small { font-size: 16px; font-weight: 500; margin-left: 2px; }
  .small { font-size: 14px; color: var(--sub); }
  .note { font-size: 15px; margin: 10px 0 16px; }
  .events { margin: 10px 0 0; padding-left: 18px; font-size: 15px; }
  .events li { margin-top: 4px; }
  .grid.three { grid-template-columns: repeat(auto-fit, minmax(min(100%, 280px), 1fr)); }
  .stat .vs { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; margin-top: 8px; }
  .stat .vs > div { display: flex; flex-direction: column; min-width: 0; }
  .who { font-size: 14px; color: var(--sub); font-weight: 500; }
  .who.ai { color: var(--accent); }
  .stat .big { font-size: 26px; }
  .week { display: grid; grid-template-columns: 1fr; gap: 12px; }
  @media (min-width: 960px) { .week { grid-template-columns: repeat(5, minmax(0, 1fr)); } }
  .day { background: var(--card); border: 1px solid var(--line); border-radius: 14px; padding: 16px; display: flex; flex-direction: column; gap: 4px; min-width: 0; }
  .day.is-hi { border: 2px solid var(--accent); }
  .day.is-lo { border: 2px solid var(--warn); }
  .day-top { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 6px; }
  .date { font-size: 16px; color: var(--sub); }
  .date b { color: var(--ink); }
  .flag { font-size: 14px; font-weight: 700; color: #fff; padding: 1px 10px; border-radius: 999px; white-space: nowrap; }
  .flag.hi { background: var(--accent); }
  .flag.lo { background: var(--warn); }
  .ppl { font-size: 44px; font-weight: 700; line-height: 1.15; }
  .ppl small { font-size: 20px; font-weight: 500; margin-left: 2px; }
  .prep { font-size: 18px; font-weight: 700; color: var(--accent); }
  .chips { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 6px; }
  .chip { font-size: 14px; border: 1px solid var(--line); background: var(--bg); border-radius: 999px; padding: 1px 10px; }
  .cmt { font-size: 14px; margin: 8px 0 0; color: var(--ink); }
  .presets { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-bottom: 12px; }
  .preset, .copy { font: inherit; font-size: 15px; border: 1px solid var(--accent); color: var(--accent); background: #fff; border-radius: 999px; padding: 4px 14px; cursor: pointer; }
  .preset.on { background: var(--accent); color: #fff; }
  .fields { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 150px), 1fr)); gap: 10px; }
  .field { display: flex; flex-direction: column; gap: 4px; font-size: 14px; color: var(--sub); min-width: 0; }
  .field select, .field input { font: inherit; font-size: 16px; color: var(--ink); padding: 8px 10px; border: 1px solid var(--line); border-radius: 8px; background: #fff; width: 100%; }
  .sim-out { margin-top: 16px; padding-top: 12px; border-top: 1px solid var(--line); display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 240px), 1fr)); gap: 12px; }
  .sim-col { background: var(--bg); border-radius: 12px; padding: 12px 14px; min-width: 0; display: flex; flex-direction: column; gap: 2px; }
  .sim-col.ai { border: 2px solid var(--accent); background: #fff; }
  #sim-check { margin-top: 10px; }
  .sim-big { font-size: 34px; font-weight: 700; line-height: 1.3; }
  .nw { white-space: nowrap; }
  .menu-board { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 136px), 1fr)); gap: 10px; background: #fff; border: 2px solid var(--ink); border-radius: 16px; padding: 16px; }
  @media (min-width: 960px) { .menu-board { grid-template-columns: repeat(5, minmax(0, 1fr)); } }
  .menu-item { display: flex; flex-direction: column; align-items: center; text-align: center; min-width: 0; padding: 8px 4px; border-radius: 12px; background: var(--bg); }
  .menu-top { display: flex; justify-content: space-between; align-items: center; gap: 6px; width: 100%; flex-wrap: wrap; padding: 0 6px; }
  .menu-art { width: 100%; max-width: 240px; }
  .menu-art svg { display: block; width: 100%; height: auto; }
  .menu-name { margin: 2px 0 0; font-size: 22px; }
  .menu-meta { margin: 2px 0 4px; font-size: 14px; color: var(--sub); }
  .jump { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 14px; }
  .jump a { font-size: 14px; color: var(--accent); text-decoration: none; border: 1px solid var(--line); background: #fff; border-radius: 999px; padding: 4px 12px; }
  .section { scroll-margin-top: 12px; }
  .bd summary { cursor: pointer; font-size: 15px; color: var(--sub); padding: 4px 0 8px; }
  .bd[open] summary { color: var(--accent); }
  .method ul { margin: 0; padding-left: 18px; font-size: 15px; color: var(--ink); }
  .method li { margin-top: 6px; }
  @media (max-width: 480px) {
    main { padding: 18px 14px 40px; }
    .head h1 { font-size: 26px; }
    .sim-big { font-size: 28px; }
    .ppl { font-size: 40px; }
  }
  .sim-sub { font-size: 16px; color: var(--ink); }
  .bubble { background: var(--bg); border-radius: 14px; padding: 12px 16px; }
  .bubble p { margin: 4px 0; font-size: 16px; }
  .btable { width: 100%; border-collapse: collapse; margin-top: 12px; font-size: 14px; }
  .btable th, .btable td { border-bottom: 1px solid var(--line); padding: 6px 4px; text-align: left; }
  .btable th { color: var(--sub); font-weight: 500; }
  .briefs { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 320px), 1fr)); gap: 12px; margin-bottom: 12px; }
  .brief-top { display: flex; justify-content: space-between; align-items: center; gap: 8px; flex-wrap: wrap; margin-bottom: 8px; }
  .brief-top h3 { margin: 0; font-size: 17px; }
  .brief-msg { display: block; margin-top: 6px; }
  .copy { background: var(--accent); color: #fff; font-weight: 700; }
</style>
</head>
<body>
<main>
__HEADER__
__NAV__
__BRIEF__
__WHATIF__
__MENU__
__WEEK__
__SCORE__
__BELIEFS__
__METHOD__
</main>
<script id="page-data" type="application/json">__DATA__</script>
<script>
(function () {
  const D = JSON.parse(document.getElementById("page-data").textContent);
  const C = D.colors;
  const verdictColor = { "맞음": C.accent, "반만": C.gray, "틀림": C.warn };
  if (typeof Chart === "undefined") return;
  Chart.defaults.font.family = '"Noto Sans KR", sans-serif';
  Chart.defaults.font.size = 14;
  Chart.defaults.color = "#5c6670";
  D.beliefs.forEach(function (b, i) {
    const main = verdictColor[b.verdict] || C.gray;
    const colors = b.labels.map(function (l, j) {
      if (b.highlight) return l.indexOf(b.highlight + " ") === 0 ? main : C.light;
      return j === 0 ? main : C.light;
    });
    new Chart(document.getElementById("belief-chart-" + i), {
      type: "bar",
      data: { labels: b.labels, datasets: [{ data: b.values, backgroundColor: colors, borderRadius: 4, barThickness: b.highlight ? 18 : 26 }] },
      options: {
        indexAxis: "y", responsive: true, maintainAspectRatio: false, animation: false,
        plugins: { legend: { display: false },
                   tooltip: { callbacks: { label: function (c) { return "100명당 " + c.parsed.x + "명"; } } } },
        scales: { x: { min: 0, max: 100, ticks: { stepSize: 25 }, grid: { color: "#eef0f3" } },
                  y: { grid: { display: false } } }
      }
    });
  });

  // 예보 성적표 — 시험 20일 선 그래프(9/23 · 9/30 표시)
  const S = D.score;
  const marked = function (base, big) {
    return S.dates.map(function (_, i) { return S.marks.indexOf(i) >= 0 ? big : base; });
  };
  new Chart(document.getElementById("score-chart"), {
    type: "line",
    data: { labels: S.dates, datasets: [
      { label: "실제", data: S.actual, borderColor: "#1d2329", backgroundColor: "#1d2329", borderWidth: 2.5,
        pointRadius: marked(2, 7), pointBackgroundColor: marked("#1d2329", C.warn), pointBorderColor: marked("#1d2329", C.warn) },
      { label: "우리 예보관(" + S.our + ")", data: S.ai, borderColor: C.accent, backgroundColor: C.accent, borderWidth: 2, pointRadius: 2 },
      { label: "영양사님 공식", data: S.formula, borderColor: C.gray, backgroundColor: C.gray, borderWidth: 2, borderDash: [6, 4], pointRadius: 2 }
    ] },
    options: {
      responsive: true, maintainAspectRatio: false, animation: false,
      interaction: { mode: "index", intersect: false },
      plugins: { legend: { position: "bottom", labels: { boxWidth: 14 } },
                 tooltip: { callbacks: { label: function (c) { return c.dataset.label + " " + Math.round(c.parsed.y) + "명"; } } } },
      scales: { y: { title: { display: true, text: "명(인분)" }, grid: { color: "#eef0f3" } },
                x: { ticks: { maxRotation: 0, autoSkip: true }, grid: { display: false } } }
    }
  });
})();
</script>
<script>
(function () {
  const D = JSON.parse(document.getElementById("page-data").textContent);

  // 9-② 만약에 — 절편 + (계수 × 값)의 합
  const M = D.sim;
  const box = document.getElementById("whatif");
  const el = function (k) { return box.querySelector('[data-k="' + k + '"]'); };
  const KEYS = ["요일", "날씨", "메인메뉴", "행사", "월급날", "출근예정", "최고기온"];
  function read() {
    return { "요일": el("요일").value, "날씨": el("날씨").value, "메인메뉴": el("메인메뉴").value, "행사": el("행사").value,
             "월급날": Number(el("월급날").value), "출근예정": Number(el("출근예정").value), "최고기온": Number(el("최고기온").value) };
  }
  function predict(s) {
    const on = {};
    on["요일_" + s["요일"]] = 1; on["날씨_" + s["날씨"]] = 1; on["메인메뉴_" + s["메인메뉴"]] = 1; on["행사_" + s["행사"]] = 1;
    let y = M.intercept;
    M.coef.forEach(function (fc) {
      const f = fc[0];
      const v = (f === "최고기온" || f === "월급날" || f === "출근예정") ? s[f] : (on[f] ? 1 : 0);
      y += fc[1] * v;
    });
    return y;
  }
  function formula(s) {
    const m = Object.prototype.hasOwnProperty.call(M.menuMult, s["메인메뉴"]) ? M.menuMult[s["메인메뉴"]] : 1.0;
    return Math.round(M.formulaAvg[s["요일"]] * m);
  }
  let loaded = null;
  function render() {
    const s = read();
    const n = Math.round(predict(s));
    const prep = n + M.extra;
    document.getElementById("sim-big").innerHTML = '<span class="nw">' + n + '명</span> · <span class="nw">준비 ' + prep + '인분</span>';
    const d = n - M.basePred;
    document.getElementById("sim-sub").textContent =
      d === 0 ? "기준 하루와 같음" : "기준 하루보다 " + Math.abs(d) + "명 " + (d > 0 ? "많음" : "적음");
    const f = formula(s);
    document.getElementById("sim-f").textContent = f + "인분";
    const g = f - prep;
    document.getElementById("sim-fsub").textContent =
      g === 0 ? "AI 준비량과 같음" : "AI 준비량보다 " + Math.abs(g) + "인분 " + (g > 0 ? "많음" : "적음");
    const chk = document.getElementById("sim-check");
    if (loaded !== null && M.presets[loaded].card !== null) {
      const p = M.presets[loaded];
      const ok = (p.card === n) && (p.cardFormula === f);
      chk.textContent = p.label + " 다음 주 예보 카드: " + p.card + "명 · 공식 " + p.cardFormula + "인분 — " + (ok ? "같음" : "다름(계산 확인 필요)");
    } else { chk.textContent = ""; }
  }
  function fill(s) { KEYS.forEach(function (k) { el(k).value = String(s[k]); }); }
  fill(M.base);
  box.querySelectorAll("select, input").forEach(function (x) {
    x.addEventListener("input", function () { loaded = null; box.querySelectorAll(".preset").forEach(function (b) { b.classList.remove("on"); }); render(); });
  });
  box.querySelectorAll(".preset").forEach(function (b) {
    b.addEventListener("click", function () {
      loaded = Number(b.dataset.i); fill(M.presets[loaded]);
      box.querySelectorAll(".preset").forEach(function (x) { x.classList.toggle("on", x === b); });
      render();
    });
  });
  render();

  // 9-③ 브리핑 복사 — 요일마다 하루 치
  document.querySelectorAll("#brief .copy").forEach(function (btn) {
    const k = btn.dataset.i;
    const msg = document.getElementById("brief-msg-" + k);
    function done() { btn.textContent = "복사됨"; setTimeout(function () { btn.textContent = "브리핑 복사"; }, 1500); }
    function fallback() {
      const r = document.createRange(); const t = document.getElementById("brief-text-" + k); t.closest("details").open = true; r.selectNodeContents(t);
      const s = window.getSelection(); s.removeAllRanges(); s.addRange(r);
      msg.textContent = "선택됨 — Ctrl+C";
    }
    btn.addEventListener("click", function () {
      msg.textContent = "";
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(D.brief[Number(k)]).then(done, fallback);
      } else { fallback(); }
    });
  });
})();
</script>
</body>
</html>
"""

page = (PAGE.replace("__ACCENT__", ACCENT).replace("__WARN__", WARN).replace("__GRAY__", GRAY)
            .replace("__HEADER__", header_html).replace("__NAV__", nav_html).replace("__METHOD__", method_html).replace("__BRIEF__", brief_html)
            .replace("__MENU__", menu_html).replace("__WEEK__", week_html).replace("__WHATIF__", whatif_html)
            .replace("__SCORE__", score_html)
            .replace("__BELIEFS__", beliefs_html)
            .replace("__DATA__", data_json))
OUT.write_text(page, encoding="utf-8")
print(f"→ 저장: {OUT.as_posix()} ({OUT.stat().st_size:,} bytes)")
