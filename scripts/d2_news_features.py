"""2일차 실습 B — 뉴스 창 특성 + 연체 특성을 실습 A 결과에 붙여 d2_end_features.csv를 만든다.

사용 (저장소 맨 위 폴더에서):
    uv run python scripts/d2_news_features.py

입력
  workbench/day2/outputs/d2_buyers_clean.csv   실습 A 결과(150행, buyer_id … fx_chg_30d_lag30, late_30d)
  workbench/day2/outputs/news_scored.jsonl      뉴스 점수(news_score_v1)
  data/checkpoints/d2_start.xlsx                buyer_features_raw(ref_date 2026-08-31 행만) · fx_at_ref(2026-08-31)

규칙
  기준일 2026-08-31, 뉴스 창 (2026-08-01, 2026-08-31] — 08-01은 빼고 08-31은 넣는다.
  바이어별 news_cnt_30d = 창 안 기사 수, news_sent_0_10_30d = 점수 평균, news_sent_min_30d = 점수 최솟값,
  news_risk_30d = 10 − news_sent_0_10_30d.
  창 안 기사가 없으면 news_cnt_30d=0, 평균 5, 최솟값 5, news_risk_30d 5, no_news_flag=1(있으면 0).
  overdue_usd = overdue_amount × (overdue_ccy krw_close ÷ USD krw_close), 엔화(JPY100)는 한 번 더 ÷100.
  cum_dpd_days는 원천 그대로.
  결과 열: 실습 A 열(late_30d 제외) + overdue_usd · cum_dpd_days · news_cnt_30d · news_sent_0_10_30d ·
           news_sent_min_30d · news_risk_30d · no_news_flag + late_30d (32열).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parent.parent
OUT_DIR = REPO / "workbench" / "day2" / "outputs"
CLEAN = OUT_DIR / "d2_buyers_clean.csv"
SCORES = OUT_DIR / "news_scored.jsonl"
NEWS = REPO / "data" / "checkpoints" / "d2_news.csv"
START = REPO / "data" / "checkpoints" / "d2_start.xlsx"
OUT = OUT_DIR / "d2_end_features.csv"

REF = pd.Timestamp("2026-08-31")
WIN_START = pd.Timestamp("2026-08-01")   # 창 (WIN_START, REF] — 시작일은 포함하지 않는다
NO_NEWS_SENT = 5
NEW_COLS = ["overdue_usd", "cum_dpd_days", "news_cnt_30d", "news_sent_0_10_30d",
            "news_sent_min_30d", "news_risk_30d", "no_news_flag"]
FX_CCY = {"USD": "USD", "EUR": "EUR", "CNY": "CNY", "JPY": "JPY100"}   # overdue_ccy → fx_at_ref ccy
FX_UNIT = {"JPY": 100}                                                  # 100엔 단위 환율


def news_features(buyers: pd.Series) -> pd.DataFrame:
    scored = pd.DataFrame(json.loads(l) for l in SCORES.read_text(encoding="utf-8").splitlines())
    scored["date"] = pd.to_datetime(scored["date"])

    # 원문 전체에서 창 안 기사가 모두 채점됐는지 확인(채점 파일은 원문 일부만 담고 있다)
    news = pd.read_csv(NEWS, encoding="utf-8-sig", parse_dates=["date"])
    in_win_all = news[(news["date"] > WIN_START) & (news["date"] <= REF)]
    unscored = set(in_win_all["news_id"]) - set(scored["news_id"])
    assert not unscored, f"창 안 기사 중 채점되지 않은 것: {sorted(unscored)}"

    win = scored[(scored["date"] > WIN_START) & (scored["date"] <= REF)]
    # 검사: 9월(기준일 뒤) 기사가 창에 0건 · 창 시작일 기사 0건
    assert (win["date"] > REF).sum() == 0, "기준일 뒤(9월) 기사가 창에 들어갔다"
    assert (win["date"].dt.month == 9).sum() == 0, "9월 기사가 창에 들어갔다"
    assert (win["date"] <= WIN_START).sum() == 0, "창 시작일(08-01) 이전 기사가 들어갔다"
    print(f"뉴스 창 {WIN_START.date()} 초과 ~ {REF.date()} 이하: 기사 {len(win)}건 · 바이어 {win['buyer_id'].nunique()}곳 · 9월 기사 0건")

    agg = (win.groupby("buyer_id")["news_sent_0_10"]
              .agg(news_cnt_30d="count", news_sent_0_10_30d="mean", news_sent_min_30d="min")
              .reindex(buyers))
    agg["no_news_flag"] = agg["news_cnt_30d"].isna().astype(int)
    agg["news_cnt_30d"] = agg["news_cnt_30d"].fillna(0).astype(int)
    agg["news_sent_0_10_30d"] = agg["news_sent_0_10_30d"].fillna(NO_NEWS_SENT)
    agg["news_sent_min_30d"] = agg["news_sent_min_30d"].fillna(NO_NEWS_SENT).astype(int)
    agg["news_risk_30d"] = 10 - agg["news_sent_0_10_30d"]
    return agg.rename_axis("buyer_id").reset_index()


def overdue_features() -> pd.DataFrame:
    raw = pd.read_excel(START, sheet_name="buyer_features_raw")
    raw = raw[pd.to_datetime(raw["ref_date"]) == REF]
    assert len(raw) == 150 and raw["buyer_id"].is_unique, "buyer_features_raw 08-31 행이 150개 고유가 아니다"

    fx = pd.read_excel(START, sheet_name="fx_at_ref")
    fx = fx[pd.to_datetime(fx["ref_date"]) == REF].set_index("ccy")["krw_close"]
    usd = fx["USD"]
    unknown = set(raw["overdue_ccy"]) - set(FX_CCY)
    assert not unknown, f"환율표에 없는 통화: {unknown}"

    rate = raw["overdue_ccy"].map(lambda c: fx[FX_CCY[c]] / usd / FX_UNIT.get(c, 1))
    out = raw[["buyer_id", "cum_dpd_days"]].copy()
    out["overdue_usd"] = raw["overdue_amount"] * rate
    return out


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    clean = pd.read_csv(CLEAN)
    base_cols = [c for c in clean.columns if c != "late_30d"]
    assert base_cols[0] == "buyer_id" and base_cols[-1] == "fx_chg_30d_lag30", "실습 A 열 순서가 예상과 다르다"

    df = (clean.merge(overdue_features(), on="buyer_id", how="left", validate="one_to_one")
               .merge(news_features(clean["buyer_id"]), on="buyer_id", how="left", validate="one_to_one"))
    df = df[base_cols + NEW_COLS + ["late_30d"]]

    # 검사
    assert len(df) == 150, f"행 수 {len(df)} ≠ 150"
    assert df["buyer_id"].is_unique, "buyer_id 중복"
    assert df.shape[1] == 32, f"열 수 {df.shape[1]} ≠ 32"
    assert df.columns[0] == "buyer_id" and df.columns[-1] == "late_30d", "첫 열/끝 열이 다르다"
    assert df[NEW_COLS].notna().all().all(), "새 열에 빈칸이 있다"
    assert (df.loc[df["no_news_flag"] == 1, "news_cnt_30d"] == 0).all()

    df.to_csv(OUT, index=False, encoding="utf-8")
    print(f"저장: {OUT.relative_to(REPO).as_posix()} — {df.shape[0]}행 × {df.shape[1]}열 · buyer_id 중복 0")
    print(f"뉴스 있음 {(df['no_news_flag'] == 0).sum()}곳 · 없음(평균 5 대입) {(df['no_news_flag'] == 1).sum()}곳")
    print(f"overdue_usd > 0: {(df['overdue_usd'] > 0).sum()}곳 · 합계 {df['overdue_usd'].sum():,.2f} USD")
    return 0


if __name__ == "__main__":
    sys.exit(main())
