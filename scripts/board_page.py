"""바이어 리스크 보드(v1) — CSV를 읽어 계산하고 HTML 한 장을 쓴다.

입력: labs/day3/lab-d/buyer_board.csv (읽기만)
출력: workbench/day3/outputs/buyer_board.html
실행: uv run python scripts/board_page.py
모양 값은 workbench/day3/outputs/design.md 의 토큰을 아래 TOKENS 한 곳에 옮겨 쓴다.
"""
import json
import re
import sys
from pathlib import Path

import pandas as pd

# ── design.md 토큰 (이 밖의 색 · 크기 · 간격은 쓰지 않는다) ─────────────
TOKENS = {
    # 색 6개
    "bg": "#F7F7F5",
    "surface": "#FFFFFF",
    "border": "#E3E2DE",
    "text": "#1C1C1A",
    "muted": "#5F5E5A",
    "accent": "#0F5C63",
    # 등급 색 4개
    "grade-s": "#1E7A46",
    "grade-a": "#5E7F1A",
    "grade-b": "#9A5B00",
    "grade-c": "#B3261E",
    # 글꼴
    "font": "'IBM Plex Sans KR', sans-serif",
    # 글자 크기 6단계
    "fs-xs": "12px",
    "fs-sm": "14px",
    "fs-md": "16px",
    "fs-lg": "20px",
    "fs-xl": "28px",
    "fs-2xl": "40px",
    # 간격(4의 배수)
    "sp-1": "4px",
    "sp-2": "8px",
    "sp-3": "12px",
    "sp-4": "16px",
    "sp-5": "24px",
    "sp-6": "32px",
    "sp-7": "48px",
    # 모서리 · 그림자 · 폭
    "radius-sm": "4px",
    "radius-md": "8px",
    "shadow": "none",
    "maxw": "1120px",
    "bp-phone": "600px",
}

REPO = Path(__file__).resolve().parent.parent
SRC = REPO / "labs/day3/lab-d/buyer_board.csv"
OUT = REPO / "workbench/day3/outputs/buyer_board.html"

BASE_LINE = 0.17
AS_OF = "2026-09-30"

COUNTRY_KO = {
    "USA": "미국", "MEX": "멕시코", "BRA": "브라질",
    "DEU": "독일", "NLD": "네덜란드", "GBR": "영국",
    "POL": "폴란드", "TUR": "튀르키예",
    "EGY": "이집트", "SAU": "사우디아라비아", "ARE": "아랍에미리트", "NGA": "나이지리아",
    "CHN": "중국", "JPN": "일본", "TWN": "대만",
    "IDN": "인도네시아", "VNM": "베트남", "MYS": "말레이시아", "THA": "태국", "IND": "인도",
}

ALLOWED_HOSTS = {"fonts.googleapis.com", "fonts.gstatic.com"}
EMOJI = re.compile("[\U0001F000-\U0001FAFF☀-➿️]")


def grade(p: float, line: float) -> str:
    """C부터 검사: 선 이상 C · 선/2 이상 B · 선/4 이상 A · 나머지 S."""
    if p >= line:
        return "C"
    if p >= line / 2:
        return "B"
    if p >= line / 4:
        return "A"
    return "S"


def _lum(h: str) -> float:
    c = [int(h.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def contrast(a: str, b: str) -> float:
    hi, lo = sorted([_lum(a), _lum(b)], reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def load() -> pd.DataFrame:
    df = pd.read_csv(SRC, encoding="utf-8-sig")
    unknown = sorted(set(df["country_code"]) - set(COUNTRY_KO))
    if unknown:
        print("경고: 한글 이름이 없는 나라 코드(확인 필요):", unknown)
    df["country_ko"] = df["country_code"].map(COUNTRY_KO).fillna("확인 필요")
    return df.sort_values("buyer_id").reset_index(drop=True)


def to_records(df: pd.DataFrame) -> list[dict]:
    cols = {
        "buyer_id": "id", "buyer_name": "name", "country_ko": "country",
        "region": "region", "open_ar_usd": "ar", "overdue_usd": "od",
        "pd_30d": "pd", "signal_1": "sig",
    }
    sub = df[list(cols)].rename(columns=cols)
    recs = []
    for row in sub.to_dict("records"):
        recs.append({k: (None if pd.isna(v) else (v.item() if hasattr(v, "item") else v))
                     for k, v in row.items()})
    return recs


def checks(df: pd.DataFrame) -> None:
    regraded = df["pd_30d"].map(lambda p: grade(p, BASE_LINE))
    match = int((regraded == df["grade"]).sum())
    counts = df["grade"].value_counts().reindex(list("SABC"), fill_value=0)
    total = int(df["open_ar_usd"].sum())
    c_ar = int(df.loc[df["grade"] == "C", "open_ar_usd"].sum())
    od = df[df["overdue_usd"] > 0]
    print(f"행 수: {len(df)}")
    print("등급별 곳 수(grade 열):", " · ".join(f"{g} {int(n)}" for g, n in counts.items()))
    print(f"C등급 채권: ${c_ar:,} / 전체 채권: ${total:,} ({c_ar / total * 100:.1f}%)")
    print(f"연체 금액: ${int(od['overdue_usd'].sum()):,} ({len(od)}곳)")
    print(f"grade 열 = 17% 규칙 등급: {match}/{len(df)}줄 일치")
    if match != len(df):
        print("경고: grade 열과 17% 규칙이 다른 줄이 있습니다(확인 필요).")

    T = TOKENS
    pairs = [("본문/면", T["text"], T["surface"]), ("본문/바탕", T["text"], T["bg"]),
             ("보조/면", T["muted"], T["surface"]), ("보조/바탕", T["muted"], T["bg"]),
             ("강조/면", T["accent"], T["surface"]), ("강조/바탕", T["accent"], T["bg"])]
    pairs += [(f"등급 {g.upper()} 라벨", T["surface"], T[f"grade-{g}"]) for g in "sabc"]
    low = min(pairs, key=lambda p: contrast(p[1], p[2]))
    bad = [p[0] for p in pairs if contrast(p[1], p[2]) < 4.5]
    print(f"대비 최저: {low[0]} {contrast(low[1], low[2]):.2f} : 1")
    if bad:
        sys.exit(f"대비 4.5 미만: {bad}")


CSS = """
:root { __ROOT__ }
* { box-sizing: border-box; }
html, body { margin: 0; }
body { background: var(--bg); color: var(--text); font-family: var(--font);
  font-size: var(--fs-md); line-height: 1.5; word-break: keep-all; overflow-wrap: break-word; }
.wrap { max-width: var(--maxw); margin: 0 auto; padding: var(--sp-6); }
h1, h2, p { margin: 0; }
h1 { font-size: var(--fs-xl); font-weight: 600; color: var(--text); }
h2 { font-size: var(--fs-lg); font-weight: 600; color: var(--text); margin-bottom: var(--sp-4); }
section { margin-top: var(--sp-7); }
.muted { color: var(--muted); }
.sm { font-size: var(--fs-sm); }
.xs { font-size: var(--fs-xs); }
.num { font-variant-numeric: tabular-nums; white-space: nowrap; }
.card { background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius-md);
  box-shadow: var(--shadow); padding: var(--sp-5); min-width: 0; }

header { display: flex; justify-content: space-between; align-items: baseline; flex-wrap: wrap;
  gap: var(--sp-2) var(--sp-5); }
header .sub { flex-basis: 100%; }

.kpis { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: var(--sp-5); margin-top: var(--sp-6); }
.kpi .label { font-size: var(--fs-sm); color: var(--muted); }
.kpi .value { font-size: var(--fs-2xl); font-weight: 600; color: var(--text); margin-top: var(--sp-1);
  overflow: hidden; }
.kpi .note { font-size: var(--fs-sm); color: var(--muted); margin-top: var(--sp-1); }

.split { display: grid; grid-template-columns: minmax(0, 2fr) minmax(0, 1fr); gap: var(--sp-5); }
.split section, .split .card { margin-top: 0; }
.dist { display: flex; height: var(--sp-5); border-radius: var(--radius-sm); overflow: hidden;
  background: var(--border); }
.dist span { display: block; height: 100%; }
.legend { margin-top: var(--sp-4); display: grid; gap: var(--sp-2); }
.legend .row { display: flex; align-items: center; gap: var(--sp-3); font-size: var(--fs-sm); color: var(--text); }
.legend .row .num { margin-left: auto; }
.legend .row .cnt { min-width: var(--sp-7); text-align: right; }
.legend .row .amt { min-width: calc(var(--sp-7) * 2); text-align: right; margin-left: var(--sp-3); }

.chip { display: inline-block; min-width: var(--sp-5); padding: 0 var(--sp-2); border-radius: var(--radius-sm);
  color: var(--surface); font-size: var(--fs-xs); font-weight: 600; text-align: center; line-height: var(--sp-5); }
.g-S { background: var(--grade-s); }
.g-A { background: var(--grade-a); }
.g-B { background: var(--grade-b); }
.g-C { background: var(--grade-c); }

.slider-head { display: flex; justify-content: space-between; align-items: baseline; color: var(--text); }
.slider-head .val { font-size: var(--fs-xl); font-weight: 600; color: var(--accent); }
input[type=range] { width: 100%; accent-color: var(--accent); margin: var(--sp-3) 0 var(--sp-1); }
.range-ends { display: flex; justify-content: space-between; font-size: var(--fs-xs); color: var(--muted); }
.delta { margin-top: var(--sp-4); font-size: var(--fs-md); color: var(--text); }
.rule { margin-top: var(--sp-2); font-size: var(--fs-xs); color: var(--muted); }
input[type=range]:focus-visible { outline: 1px solid var(--accent); outline-offset: var(--sp-1); }

table { width: 100%; border-collapse: collapse; font-size: var(--fs-sm); color: var(--text); }
th { text-align: left; font-weight: 600; color: var(--muted); padding: var(--sp-2) var(--sp-3);
  border-bottom: 1px solid var(--border); white-space: nowrap; }
td { padding: var(--sp-3); border-bottom: 1px solid var(--border); vertical-align: top; color: var(--text); }
tr:last-child td { border-bottom: 0; }
th.r, td.r { text-align: right; }
td.sig { color: var(--muted); }
.cards { display: none; }

.regions { display: grid; gap: var(--sp-4); }
.region .line { display: flex; justify-content: space-between; gap: var(--sp-3); font-size: var(--fs-sm); color: var(--text); }
.region .cpart { font-size: var(--fs-xs); color: var(--muted); }
.region .track { margin-top: var(--sp-1); height: var(--sp-3); }
.region .bar { display: flex; height: 100%; border-radius: var(--radius-sm); overflow: hidden; background: var(--border); }
.region .bar span { display: block; height: 100%; background: var(--grade-c); }

footer { margin-top: var(--sp-7); padding-top: var(--sp-4); border-top: 1px solid var(--border);
  font-size: var(--fs-xs); color: var(--muted); }

@media (max-width: __BP__) {
  .wrap { padding: var(--sp-4); }
  section { margin-top: var(--sp-6); }
  .card { padding: var(--sp-4); }
  .kpis { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: var(--sp-3); margin-top: var(--sp-5); }
  .kpi .value { font-size: var(--fs-xl); }
  .split { grid-template-columns: minmax(0, 1fr); }
  .split > :last-child { margin-top: var(--sp-6); }
  .tablebox { display: none; }
  .cards { display: grid; gap: var(--sp-3); }
  .bcard .top { display: flex; align-items: center; gap: var(--sp-2); font-weight: 600; color: var(--text); }
  .bcard .meta { font-size: var(--fs-sm); color: var(--muted); margin-top: var(--sp-1); }
  .bcard .nums { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: var(--sp-2); margin-top: var(--sp-3); }
  .bcard .nums .k { font-size: var(--fs-xs); color: var(--muted); }
  .bcard .nums .v { font-size: var(--fs-sm); color: var(--text); }
  .bcard .sig { font-size: var(--fs-sm); color: var(--muted); margin-top: var(--sp-2); }
  .legend .row .amt { min-width: 0; }
}
"""

BODY = """
<div class="wrap">
  <header>
    <h1>바이어 리스크 한눈에</h1>
    <p class="sm muted num">기준일 __ASOF__</p>
    <p class="sub sm muted">(가상) 한빛정밀(주) 바이어 150곳 · 합성 데이터</p>
  </header>

  <div class="kpis" id="kpis">
    <div class="card kpi"><div class="label">위험 바이어</div><div class="value num" id="k-cn"></div><div class="note" id="k-cn-note"></div></div>
    <div class="card kpi"><div class="label">C등급 채권</div><div class="value num" id="k-car"></div><div class="note" id="k-car-note"></div></div>
    <div class="card kpi"><div class="label">전체 채권</div><div class="value num" id="k-tot"></div><div class="note" id="k-tot-note"></div></div>
    <div class="card kpi"><div class="label">연체 금액</div><div class="value num" id="k-od"></div><div class="note" id="k-od-note"></div></div>
  </div>

  <section class="split">
    <div class="card">
      <h2>신호등 등급 분포</h2>
      <div class="dist" id="dist" role="img" aria-label="등급별 곳 수 막대"></div>
      <div class="legend" id="legend"></div>
    </div>
    <div class="card">
      <h2>위험 선</h2>
      <div class="slider-head">
        <label for="line" class="sm">pd_30d가 이 값 이상이면 C등급</label>
        <span class="val num" id="line-val"></span>
      </div>
      <input type="range" id="line" min="5" max="30" step="1" value="17">
      <div class="range-ends num"><span>5%</span><span>30%</span></div>
      <p class="delta num" id="delta"></p>
      <p class="rule">선의 절반 이상 B · 4분의 1 이상 A · 나머지 S</p>
    </div>
  </section>

  <section>
    <h2>위험 상위 10 — 이번 주 전화할 곳</h2>
    <div class="card tablebox">
      <table>
        <thead><tr><th>바이어</th><th>나라</th><th>등급</th><th class="r">위험 점수</th><th class="r">채권</th><th class="r">연체</th><th>위험 신호</th></tr></thead>
        <tbody id="top-rows"></tbody>
      </table>
    </div>
    <div class="cards" id="top-cards"></div>
  </section>

  <section>
    <h2>지역별 채권</h2>
    <div class="card"><div class="regions" id="regions"></div></div>
  </section>

  <footer>(가상) 합성 데이터 · 기준일 __ASOF__ · 위험 점수는 판단을 돕는 값이고 결정은 사람이 합니다</footer>
</div>
"""

JS = """
const D = __DATA__;
const BASE = __BASE__;
const N = D.length;
const GRADES = ['S', 'A', 'B', 'C'];
function grade(p, L) { return p >= L ? 'C' : p >= L / 2 ? 'B' : p >= L / 4 ? 'A' : 'S'; }
const money = n => '$' + Math.round(n).toLocaleString('en-US');
const pct = x => (x * 100).toFixed(1) + '%';
const sign = n => (n < 0 ? '\\u2212' : '+');
function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined && text !== null) e.textContent = text;
  return e;
}
function chip(g) { return el('span', 'chip g-' + g, g); }

const TOTAL = D.reduce((s, b) => s + b.ar, 0);
const OD = D.filter(b => b.od > 0);
const OD_SUM = OD.reduce((s, b) => s + b.od, 0);
const TOP10 = [...D].sort((a, b) => b.pd - a.pd || a.id.localeCompare(b.id)).slice(0, 10);

function stats(L) {
  const g = {}; GRADES.forEach(k => g[k] = { n: 0, ar: 0 });
  D.forEach(b => { const k = grade(b.pd, L); g[k].n++; g[k].ar += b.ar; });
  return g;
}
const BASE_C = stats(BASE).C;

const REGIONS = (() => {
  const m = {};
  D.forEach(b => { m[b.region] = (m[b.region] || 0) + b.ar; });
  return Object.keys(m).map(r => ({ r, ar: m[r] }))
    .sort((a, b) => b.ar - a.ar || a.r.localeCompare(b.r));
})();
const MAX_REGION = REGIONS[0].ar;

function fitNums() {
  const phone = window.matchMedia('(max-width: __BP__)').matches;
  const steps = phone ? ['var(--fs-xl)', 'var(--fs-lg)', 'var(--fs-md)']
                      : ['var(--fs-2xl)', 'var(--fs-xl)', 'var(--fs-lg)'];
  document.querySelectorAll('.kpi .value').forEach(v => {
    let i = 0; v.style.fontSize = steps[0];
    while (v.scrollWidth > v.clientWidth && i < steps.length - 1) { i++; v.style.fontSize = steps[i]; }
  });
}

function render(L) {
  const lp = Math.round(L * 100);
  const g = stats(L), c = g.C;

  // 2. KPI
  document.getElementById('k-cn').textContent = c.n + '곳';
  document.getElementById('k-cn-note').textContent = 'C등급 · 위험 선 ' + lp + '% 이상';
  document.getElementById('k-car').textContent = money(c.ar);
  document.getElementById('k-car-note').textContent = '전체 채권의 ' + pct(c.ar / TOTAL);
  document.getElementById('k-tot').textContent = money(TOTAL);
  document.getElementById('k-tot-note').textContent = N + '곳';
  document.getElementById('k-od').textContent = money(OD_SUM);
  document.getElementById('k-od-note').textContent = '연체가 있는 곳 ' + OD.length + '곳';

  // 3. 등급 분포
  const dist = document.getElementById('dist'); dist.replaceChildren();
  const legend = document.getElementById('legend'); legend.replaceChildren();
  GRADES.forEach(k => {
    const s = el('span', 'g-' + k); s.style.width = (g[k].n / N * 100) + '%'; dist.appendChild(s);
    const row = el('div', 'row');
    row.appendChild(chip(k));
    row.appendChild(el('span', 'num cnt', g[k].n + '곳'));
    row.appendChild(el('span', 'num amt', money(g[k].ar)));
    legend.appendChild(row);
  });
  dist.setAttribute('aria-label', '등급별 곳 수: ' + GRADES.map(k => k + ' ' + g[k].n + '곳').join(', '));

  // 4. 슬라이더 한 줄
  document.getElementById('line-val').textContent = lp + '%';
  const dn = c.n - BASE_C.n, da = c.ar - BASE_C.ar;
  document.getElementById('delta').textContent =
    '처음 17%보다 C등급 ' + sign(dn) + Math.abs(dn) + '곳 · ' + sign(da) + money(Math.abs(da));

  // 5. 위험 상위 10
  const tb = document.getElementById('top-rows'); tb.replaceChildren();
  const cards = document.getElementById('top-cards'); cards.replaceChildren();
  TOP10.forEach(b => {
    const gk = grade(b.pd, L);
    const tr = el('tr');
    tr.appendChild(el('td', null, b.name));
    tr.appendChild(el('td', null, b.country));
    const tg = el('td'); tg.appendChild(chip(gk)); tr.appendChild(tg);
    tr.appendChild(el('td', 'r num', pct(b.pd)));
    tr.appendChild(el('td', 'r num', money(b.ar)));
    tr.appendChild(el('td', 'r num', money(b.od)));
    tr.appendChild(el('td', 'sig', b.sig ?? '–'));
    tb.appendChild(tr);

    const cd = el('div', 'card bcard');
    const top = el('div', 'top'); top.appendChild(chip(gk)); top.appendChild(el('span', null, b.name));
    cd.appendChild(top);
    cd.appendChild(el('div', 'meta', b.country + ' · ' + b.region));
    const nums = el('div', 'nums');
    [['위험 점수', pct(b.pd)], ['채권', money(b.ar)], ['연체', money(b.od)]].forEach(([k, v]) => {
      const box = el('div'); box.appendChild(el('div', 'k', k)); box.appendChild(el('div', 'v num', v));
      nums.appendChild(box);
    });
    cd.appendChild(nums);
    cd.appendChild(el('div', 'sig', b.sig ?? '–'));
    cards.appendChild(cd);
  });

  // 6. 지역별 채권
  const rg = document.getElementById('regions'); rg.replaceChildren();
  REGIONS.forEach(({ r, ar }) => {
    const car = D.filter(b => b.region === r && grade(b.pd, L) === 'C').reduce((s, b) => s + b.ar, 0);
    const box = el('div', 'region');
    const line = el('div', 'line');
    line.appendChild(el('span', null, r));
    line.appendChild(el('span', 'num', money(ar)));
    box.appendChild(line);
    box.appendChild(el('div', 'cpart num', 'C등급 ' + money(car) + (ar ? ' (' + pct(car / ar) + ')' : '')));
    const track = el('div', 'track');
    const bar = el('div', 'bar'); bar.style.width = (ar / MAX_REGION * 100) + '%';
    const cp = el('span'); cp.style.width = (ar ? car / ar * 100 : 0) + '%';
    bar.appendChild(cp); track.appendChild(bar); box.appendChild(track);
    rg.appendChild(box);
  });

  fitNums();
}

const slider = document.getElementById('line');
slider.addEventListener('input', () => render(Number(slider.value) / 100));
window.addEventListener('resize', fitNums);
if (document.fonts && document.fonts.ready) document.fonts.ready.then(fitNums);
render(Number(slider.value) / 100);
"""

FONT_URL = "https://fonts.googleapis.com/css2?family=IBM+Plex+Sans+KR:wght@400;600&display=swap"


def build_html(records: list[dict]) -> str:
    root = " ".join(f"--{k}: {v};" for k, v in TOKENS.items())
    css = CSS.replace("__ROOT__", root).replace("__BP__", TOKENS["bp-phone"])
    data = json.dumps(records, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    js = (JS.replace("__DATA__", data).replace("__BASE__", str(BASE_LINE))
            .replace("__BP__", TOKENS["bp-phone"]))
    body = BODY.replace("__ASOF__", AS_OF)
    return f"""<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>바이어 리스크 한눈에</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="{FONT_URL}">
<style>{css}</style>
</head>
<body>{body}
<script>{js}</script>
</body>
</html>
"""


def page_checks(html: str) -> None:
    hosts = sorted(set(re.findall(r"https?://([^/\"'\s)]+)", html)))
    print("외부 주소:", ", ".join(hosts))
    if set(hosts) - ALLOWED_HOSTS:
        sys.exit(f"허용 밖 외부 주소: {set(hosts) - ALLOWED_HOSTS}")
    for bad in ("fetch(", "localStorage", "sessionStorage", "XMLHttpRequest"):
        if bad in html:
            sys.exit(f"금지된 호출: {bad}")
    if EMOJI.search(html):
        sys.exit("이모지가 있습니다.")
    print("외부 주소 · 저장 · 이모지 검사: 통과")


def main() -> None:
    df = load()
    checks(df)
    html = build_html(to_records(df))
    page_checks(html)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(html, encoding="utf-8", newline="\n")
    print(f"저장: {OUT.relative_to(REPO)}")


if __name__ == "__main__":
    main()
