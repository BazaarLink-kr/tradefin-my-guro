"""news_scored.jsonl을 정답(d2_news_answer.csv)과 비교한다.

사용 (저장소 맨 위 폴더에서):
    uv run python scripts/eval_scores.py

지표 (정답이 있는 news_id만, n = 정답 건수)
  MAE          = Σ|내 점수 − 정답 점수| / n
  ±2 이내 비율  = (|차이| ≤ 2 인 건수) / n
  라벨 일치율    = (label == label_true 인 건수) / n
출력: 지표와 행별 비교 표(Markdown). 차이가 큰 순서로 정렬한다.
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCORES = REPO / "workbench" / "day2" / "outputs" / "news_scored.jsonl"
ANSWER = REPO / "data" / "checkpoints" / "d2_news_answer.csv"


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    mine = {o["news_id"]: o for o in map(json.loads, SCORES.read_text(encoding="utf-8").splitlines())}
    with open(ANSWER, encoding="utf-8-sig", newline="") as f:
        answers = list(csv.DictReader(f))

    missing = [a["news_id"] for a in answers if a["news_id"] not in mine]
    if missing:
        print("채점 결과에 없는 정답 news_id:", ", ".join(missing))
        return 1

    rows = []
    for a in answers:
        o = mine[a["news_id"]]
        t = int(a["news_sent_0_10_true"])
        rows.append({"news_id": a["news_id"], "mine": o["news_sent_0_10"], "true": t,
                     "diff": o["news_sent_0_10"] - t, "label": o["label"], "label_true": a["label_true"],
                     "conf": o["confidence"]})

    n = len(rows)
    abs_sum = sum(abs(r["diff"]) for r in rows)
    within2 = sum(abs(r["diff"]) <= 2 for r in rows)
    label_hit = sum(r["label"] == r["label_true"] for r in rows)

    print(f"n = {n}")
    print(f"MAE = {abs_sum} / {n} = {abs_sum / n:.2f}")
    print(f"±2 이내 = {within2} / {n} = {within2 / n:.0%}")
    print(f"라벨 일치 = {label_hit} / {n} = {label_hit / n:.0%}")
    print()
    print("| news_id | 내 점수 | 정답 | 차이 | 내 label | 정답 label | confidence |")
    print("|---|---|---|---|---|---|---|")
    for r in sorted(rows, key=lambda r: (-abs(r["diff"]), r["news_id"])):
        mark = "" if r["label"] == r["label_true"] else " ✗"
        print(f"| {r['news_id']} | {r['mine']} | {r['true']} | {r['diff']:+d} | {r['label']}{mark} | {r['label_true']} | {r['conf']} |")
    return 0


if __name__ == "__main__":
    sys.exit(main())
