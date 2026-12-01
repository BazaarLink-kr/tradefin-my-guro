"""2일차 정제 결과 검증 — workbench/day2/rules/정제규칙.md 의 실행 가능한 판.

실행: uv run pytest -q   (저장소 맨 위에서. 먼저 uv run python scripts/clean_buyers.py)
대상: workbench/day2/outputs/d2_buyers_clean.csv
"""
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[3]
CLEAN = ROOT / "workbench/day2/outputs/d2_buyers_clean.csv"
AMOUNT_COLS = ["amt_num", "ar_balance_usd"]


@pytest.fixture(scope="module")
def df():
    assert CLEAN.exists(), "정제 결과가 없습니다 — uv run python scripts/clean_buyers.py 를 먼저 실행"
    return pd.read_csv(CLEAN)


def test_row_count(df):
    assert len(df) == 150


def test_buyer_id_unique_and_first(df):
    assert df.columns[0] == "buyer_id"
    assert df.buyer_id.notna().all()
    assert df.buyer_id.is_unique


def test_currency_four_kinds(df):
    """R1: 표준 통화 4종만, 빈칸 없음."""
    assert df.ccy_clean.notna().all()
    assert set(df.ccy_clean) == {"USD", "EUR", "JPY", "CNY"}


@pytest.mark.parametrize("col", AMOUNT_COLS)
def test_amounts_numeric_and_non_negative(df, col):
    """R2: 금액은 모두 숫자(빈칸 없음)이고 0 이상."""
    assert pd.api.types.is_numeric_dtype(df[col])
    assert df[col].notna().all()
    assert (df[col] >= 0).all(), df.loc[df[col] < 0, ["buyer_id", col]].to_string()


def test_unit_flag_b072(df):
    """R4: 단위 의심(unit_flag=1)은 B072 한 곳이고, 잔액은 ÷1,000 된 8,320 EUR."""
    assert set(df.unit_flag.unique()) <= {0, 1}
    assert df.loc[df.unit_flag == 1, "buyer_id"].tolist() == ["B072"]
    b072 = df.set_index("buyer_id").loc["B072"]
    assert b072.amt_num == pytest.approx(8_320)
    assert b072.ccy_clean == "EUR"
