from app.agents.forecaster import forecast_next_period


def test_forecast_too_little_history():
    series = [
        {"date": "2026-01-01", "value": 1000},
        {"date": "2026-01-08", "value": 900},
    ]
    result = forecast_next_period(series)
    assert result["forecast"] is None
    assert result["confidence"] == "low"


def test_forecast_noisy_data_has_lower_confidence():
    series = [
        {"date": "2026-01-01", "value": 1000},
        {"date": "2026-01-08", "value": 300},
        {"date": "2026-01-15", "value": 950},
        {"date": "2026-01-22", "value": 250},
    ]
    result = forecast_next_period(series)
    assert result["confidence"] in ("low", "medium")


def test_long_clean_history_can_be_high():
    series = [{"date": str(i), "value": 1000 + 10 * i} for i in range(12)]
    result = forecast_next_period(series)
    assert result["confidence"] == "high" and result["tested_on_weeks"] == 8


def test_sudden_drop_is_low_confidence_and_warned():
    series = [{"date": str(i), "value": r} for i, r in enumerate([2400, 2360, 1200, 1100, 1000])]
    result = forecast_next_period(series)
    assert result["confidence"] == "low" and result["warning"]


def test_forecast_never_negative():
    series = [{"date": str(i), "value": 1000 - 100 * i} for i in range(11)]
    assert forecast_next_period(series)["forecast"] == 0


def _weeks(values):
    return [{"date": str(i), "value": v} for i, v in enumerate(values)]


def test_method_is_chosen_to_suit_the_business():
    growing = forecast_next_period(_weeks([100 + 20 * i for i in range(20)]))
    assert growing["method"] == "straight line" and growing["forecast"] == 500
    zigzag = forecast_next_period(_weeks([100, 200] * 10))  # for example, an offer every other week
    assert zigzag["method"] == "average of the last 4 weeks" and zigzag["forecast"] == 150


def test_past_weeks_are_forecast_without_seeing_the_answer():
    calm = [100.0] * 15
    result = forecast_next_period(_weeks(calm + [200.0]))
    assert result["average_miss"] == round(100 / 12, 2)  # one surprise in twelve tested weeks


def test_short_history_is_low_confidence():
    result = forecast_next_period(_weeks([10, 11, 12, 13, 14]))
    assert result["confidence"] == "low" and result["average_miss_pct"] is None
