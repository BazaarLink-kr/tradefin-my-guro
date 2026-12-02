"""3일차 실습 C: (가상) 한빛식당 밥 예보 페이지 만들기.

실행: uv run python scripts/lunch_page.py
입력: workbench/day3/outputs/lunch_clean.csv · labs/day3/lab-c/nutritionist_memo.md (읽기만)
출력: workbench/day3/outputs/hanbit_lunch.html (한 장 · 데이터는 페이지 안 JSON · fetch 없음)
구역: 머리 → 영양사님 감 검증
기준: labs/day3/lab-c/lab_c_guide.md 「5. 감 검증」 · 「6. 페이지 규칙」
"""
import html
import json
import re
import sys
from pathlib import Path

import pandas as pd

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

# ---------------------------------------------------------------- 콘솔 요약
print(f"기록 기간 {PERIOD[0]} ~ {PERIOD[1]} · 깨끗한 표 {len(df)}줄 · 비교에 쓴 보통 날 {len(base)}일")
for c in cards:
    print(f"[{c['no'] or '월급날'}] {c['head']} → {c['verdict']} | {c['summary']}" + (f" | {c['extra']}" if c["extra"] else ""))
print("메뉴별:", dict(zip(menu.index, [round(float(v), 1) for v in menu["mean"]])))

# ---------------------------------------------------------------- 페이지
def esc(s):
    return html.escape(str(s))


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
}
data_json = json.dumps(page_data, ensure_ascii=False, sort_keys=True).replace("</", "<\\/")

header_html = f"""
<header class="head">
  <h1>한빛식당 밥 예보</h1>
  <p class="intro">(가상) 한빛정밀(주) 본사 구내식당 · 기록 기간 {esc(PERIOD[0])} ~ {esc(PERIOD[1])} · 만든 사람 총무팀 최 대리(가상)</p>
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
</style>
</head>
<body>
<main>
__HEADER__
__BELIEFS__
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
})();
</script>
</body>
</html>
"""

page = (PAGE.replace("__ACCENT__", ACCENT).replace("__WARN__", WARN).replace("__GRAY__", GRAY)
            .replace("__HEADER__", header_html).replace("__BELIEFS__", beliefs_html)
            .replace("__DATA__", data_json))
OUT.write_text(page, encoding="utf-8")
print(f"→ 저장: {OUT.as_posix()} ({OUT.stat().st_size:,} bytes)")
