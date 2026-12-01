"""news_scored.jsonl 검사 — news_score_v1 규칙의 형식 조건을 확인한다.

사용 (저장소 맨 위 폴더에서):
    uv run python scripts/validate_scores.py
    uv run python scripts/validate_scores.py --scores workbench/day2/outputs/news_scored.jsonl --news data/checkpoints/d2_news.csv --n 100

검사 항목
  1. 줄 수가 --n(기본 100)과 같은가
  2. news_sent_0_10이 0–10 정수인가(bool은 정수로 치지 않는다)
  3. label이 점수 대역과 맞는가: 0–2 severe · 3–4 high · 5 watch · 6–10 low
  4. evidence가 원문 headline 또는 body_short 안에 글자 그대로 있는가(news_id로 원문 행을 찾는다)
위반이 있으면 행 번호 · news_id · 이유를 출력하고 종료 코드 1, 없으면 0.
이 스크립트는 검사만 한다 — 점수를 고치거나 다시 매기지 않는다.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
DEFAULT_SCORES = REPO / "workbench" / "day2" / "outputs" / "news_scored.jsonl"
DEFAULT_NEWS = REPO / "data" / "checkpoints" / "d2_news.csv"


def band(score: int) -> str:
    if score <= 2:
        return "severe"
    if score <= 4:
        return "high"
    if score == 5:
        return "watch"
    return "low"


def load_news(path: Path) -> dict[str, dict]:
    with open(path, encoding="utf-8-sig", newline="") as f:  # 원본 CSV는 BOM이 있다
        return {r["news_id"]: r for r in csv.DictReader(f)}


def check(scores_path: Path, news_path: Path, n: int) -> list[str]:
    news = load_news(news_path)
    lines = scores_path.read_text(encoding="utf-8").splitlines()
    problems: list[str] = []

    if len(lines) != n:
        problems.append(f"줄 수: {len(lines)}줄 (기대 {n}줄)")

    for i, line in enumerate(lines, 1):
        try:
            o = json.loads(line)
        except json.JSONDecodeError as e:
            problems.append(f"{i}행: JSON 형식 오류 ({e.msg})")
            continue
        nid = o.get("news_id", "?")
        why: list[str] = []

        s = o.get("news_sent_0_10")
        score_ok = isinstance(s, int) and not isinstance(s, bool) and 0 <= s <= 10
        if not score_ok:
            why.append(f"점수가 0–10 정수가 아님({s!r})")
        elif o.get("label") != band(s):
            why.append(f"label '{o.get('label')}' ≠ 점수 {s}의 대역 '{band(s)}'")

        src = news.get(nid)
        ev = o.get("evidence")
        if src is None:
            why.append("원문에 없는 news_id")
        elif not isinstance(ev, str) or not ev.strip():
            why.append("evidence가 비어 있음")
        elif ev not in src["headline"] and ev not in src["body_short"]:
            why.append("evidence가 headline · body_short 안에 그대로 있지 않음")

        if why:
            problems.append(f"{i}행 {nid}: " + " / ".join(why))
    return problems


def main() -> int:
    for stream in (sys.stdout, sys.stderr):  # Windows 터미널 한글
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser(description="news_scored.jsonl 검사")
    ap.add_argument("--scores", type=Path, default=DEFAULT_SCORES)
    ap.add_argument("--news", type=Path, default=DEFAULT_NEWS)
    ap.add_argument("--n", type=int, default=100, help="기대 줄 수")
    args = ap.parse_args()

    problems = check(args.scores, args.news, args.n)
    print(f"검사 파일: {args.scores}")
    if problems:
        print(f"위반 {len(problems)}건")
        for p in problems:
            print("  - " + p)
        return 1
    print("위반 0건 — 줄 수 · 점수 범위 · label 대역 · evidence 원문 일치 모두 통과")
    return 0


if __name__ == "__main__":
    sys.exit(main())
