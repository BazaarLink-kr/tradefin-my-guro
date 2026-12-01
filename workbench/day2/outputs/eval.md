# 뉴스 점수 평가 — news_score_v1 vs 정답 20건

- 평가 대상: `workbench/day2/outputs/news_scored.jsonl` (100행 중 정답이 있는 20건)
- 정답: `data/checkpoints/d2_news_answer.csv` (`news_sent_0_10_true` · `label_true`)
- 채점 규칙: `workbench/day2/prompts/news_score_v1.md`
- 계산 코드: `scripts/eval_scores.py` → `uv run python scripts/eval_scores.py`

## 지표

| 지표 | 계산식 | 값 |
|---|---|---|
| MAE | Σ\|내 점수 − 정답\| / n = 8 / 20 | **0.40** |
| ±2 이내 비율 | (\|차이\| ≤ 2 건수) / n = 20 / 20 | **100%** |
| 라벨 일치율 | (label = label_true 건수) / n = 19 / 20 | **95%** |

- 차이가 0인 건은 12건, ±1인 건은 8건이며, 2 이상 벌어진 건은 없습니다.
- ±1인 8건 중 6건은 내 점수가 정답보다 1 낮고(−1), 2건은 1 높습니다(+1).
- 낮게 준 6건 가운데 5건은 중립·긍정 소식입니다(6–8 · 9–10 대역). 이런 소식에 점수를 보수적으로 준 경향이 있습니다.

## 행별 비교

| news_id | 내 점수 | 정답 | 차이 | 내 label | 정답 label | confidence |
|---|---|---|---|---|---|---|
| N01314 | 4 | 3 | +1 | high | high | 0.6 |
| N01321 | 7 | 8 | −1 | low | low | 0.85 |
| N01339 | 4 | 5 | −1 | high ✗ | watch | 0.55 |
| N01347 | 9 | 10 | −1 | low | low | 0.75 |
| N01356 | 7 | 8 | −1 | low | low | 0.75 |
| N01360 | 8 | 9 | −1 | low | low | 0.6 |
| N01361 | 7 | 8 | −1 | low | low | 0.85 |
| N01371 | 4 | 3 | +1 | high | high | 0.6 |
| N01295 | 7 | 7 | 0 | low | low | 0.5 |
| N01311 | 0 | 0 | 0 | severe | severe | 0.9 |
| N01312 | 7 | 7 | 0 | low | low | 0.5 |
| N01327 | 7 | 7 | 0 | low | low | 0.5 |
| N01334 | 5 | 5 | 0 | watch | watch | 0.7 |
| N01343 | 5 | 5 | 0 | watch | watch | 0.6 |
| N01351 | 9 | 9 | 0 | low | low | 0.7 |
| N01354 | 0 | 0 | 0 | severe | severe | 0.85 |
| N01357 | 7 | 7 | 0 | low | low | 0.5 |
| N01374 | 2 | 2 | 0 | severe | severe | 0.75 |
| N01381 | 9 | 9 | 0 | low | low | 0.9 |
| N01383 | 7 | 7 | 0 | low | low | 0.8 |

## 차이가 가장 큰 2건

차이가 가장 큰 값은 |1|이고 8건이 동점입니다. 그래서 ① 라벨이 어긋난 건과 ② 위험을 낮게 본 쪽(+1, 실제보다 안전하게 본 쪽)을 우선해 골랐습니다.

| news_id | 원문 (`data/checkpoints/d2_news.csv`) | 내 점수 → 정답 | 이유 |
|---|---|---|---|
| N01339 (B032) | headline: "Nilora Water & Wastewater Authority warns margins will narrow on higher input costs" / body_short: "Management expects operating margin to fall by about 19 points this year." | 4 → 5 (high → **watch**) | 원가 상승에 따른 이익률 하락 '전망'은 척도 5(원가 상승 · 실적 둔화 전망)에 해당합니다. 그런데 '19 points'라는 크기만 보고 3–4 대역으로 올려 라벨까지 틀렸습니다. |
| N01314 (B088) | headline: "Tareon Contracting LLC loses its largest customer contract" / body_short: "The contract accounted for about 5% of revenue." | 4 → 3 | '주요 고객 이탈'은 척도 3–4에 해당하는데, 매출 비중 5%를 보고 대역 안에서 덜 나쁜 4로 낮췄습니다. 정답은 '가장 큰 고객' 이탈 자체를 기준으로 3을 줬습니다. |

## 다음 판(v2)에 넣을 후보

- '전망 · 예상(expects, warns)'처럼 아직 일어나지 않은 부정 신호는 크기와 관계없이 5로 둔다는 규칙을 명시합니다(N01339).
- 주요 고객 이탈이나 감원은 비중 · 규모와 관계없이 기본 3으로 둔다는 규칙을 명시합니다(N01314 · N01371).
- 대형 수주 · 프레임워크 계약(N01360)이나 지급 조건 개선(N01347)은 9–10의 위쪽으로 줄 수 있습니다. 앵커 예시를 더하는 것을 검토합니다.
