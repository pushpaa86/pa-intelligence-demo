import pytest

from app.data_pipeline import clean, find_change, load_records, weekly_table


def test_a_missing_figure_is_dropped_not_guessed():
    raw = load_records("sales")
    assert raw["value"].isna().sum() == 1
    assert clean(raw)["value"].isna().sum() == 0 and len(clean(raw)) == len(raw) - 1


def test_change_compares_averages():
    r = find_change(weekly_table("sales"), region="North", product="Widget A")
    assert (r["average_before"], r["average_now"], r["pct_change"]) == (1780, 1050, -41.0)


def test_unknown_item_is_refused():
    with pytest.raises(ValueError):
        find_change(weekly_table("sales"), region="East", product="Widget Z")
