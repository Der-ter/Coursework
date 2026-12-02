import pytest

from app import oee


def test_availability_basic():
    assert oee.availability(28800, 7200) == 0.75


def test_availability_no_downtime_is_one():
    assert oee.availability(3600, 0) == 1.0


def test_availability_zero_planned_is_zero():
    assert oee.availability(0, 0) == 0.0


def test_availability_downtime_longer_than_plan_raises():
    with pytest.raises(ValueError):
        oee.availability(100, 101)


def test_availability_negative_raises():
    with pytest.raises(ValueError):
        oee.availability(-1, 0)


def test_performance_basic():
    # такт 30 с, 600 деталей = 18000 с идеального времени за 36000 с работы
    assert oee.performance(oee.ideal_time(30, 600), 36000) == 0.5


def test_performance_zero_run_time_is_zero():
    assert oee.performance(100, 0) == 0.0


@pytest.mark.parametrize("total, defects, expected", [
    (100, 0, 1.0),     # нет брака
    (100, 100, 0.0),   # весь выпуск - брак (граница)
    (100, 5, 0.95),
    (0, 0, 0.0),       # ничего не выпущено
])
def test_quality_bounds(total, defects, expected):
    assert oee.quality(total, defects) == pytest.approx(expected)


def test_quality_defects_more_than_total_raises():
    with pytest.raises(ValueError):
        oee.quality(10, 11)


def test_calculate_is_product_of_three():
    r = oee.calculate(planned_sec=28800, downtime_sec=7200,
                      ideal_time_sec=14400, total=500, defects=25)
    assert r.availability == pytest.approx(0.75)
    assert r.performance == pytest.approx(14400 / 21600)
    assert r.quality == pytest.approx(0.95)
    assert r.oee == pytest.approx(0.75 * (14400 / 21600) * 0.95)
