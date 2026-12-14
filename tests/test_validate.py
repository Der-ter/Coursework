from datetime import date, datetime, timedelta

import pytest

from app import validate
from app.models import Equipment, Shift
from tests.helpers import NOW, at, make_downtime, make_record

EQ = {"CNC-01"}
SH = {"S1"}


def check(rec):
    return validate.validate_record(rec, EQ, SH, NOW)


def test_correct_record_has_no_errors():
    assert check(make_record()) == []


@pytest.mark.parametrize("start, end, ok", [
    (at(8), at(16), True),
    (at(8), at(8, 1), True),    # минимальный интервал
    (at(8), at(8), False),      # ровно ноль - граница
    (at(16), at(8), False),
])
def test_interval_order(start, end, ok):
    assert (check(make_record(start=start, end=end)) == []) == ok


@pytest.mark.parametrize("total, defects, ok", [
    (100, 100, True),    # брак ровно равен выпуску
    (100, 101, False),   # на единицу больше
    (0, 0, True),
    (-1, 0, False),
    (100, -1, False),
])
def test_quantities(total, defects, ok):
    assert (check(make_record(total=total, defects=defects)) == []) == ok


def test_unknown_equipment_and_shift():
    errors = check(make_record(eq="X", shift="Z"))
    assert len(errors) == 2


@pytest.mark.parametrize("day, ok", [
    (date(2026, 11, 28), True),   # сегодня - можно
    (date(2026, 11, 29), False),  # завтра - нельзя
])
def test_date_not_in_future(day, ok):
    assert (check(make_record(shift_date=day)) == []) == ok


def test_downtime_inside_shift_ok():
    rec = make_record()
    accepted, bad = validate.validate_downtimes(rec, [make_downtime(start=at(8), end=at(16))])
    assert len(accepted) == 1 and bad == []   # ровно по границам смены


def test_downtime_outside_shift_rejected():
    rec = make_record()
    _, bad = validate.validate_downtimes(rec, [make_downtime(start=at(15), end=at(17))])
    assert "выходит за интервал" in bad[0][1][0]


def test_overlapping_downtimes_second_rejected():
    rec = make_record()
    a = make_downtime(row=2, start=at(9), end=at(10))
    b = make_downtime(row=3, start=at(9, 30), end=at(11))
    accepted, bad = validate.validate_downtimes(rec, [b, a])
    assert accepted == [a] and bad[0][0] == b


def test_touching_downtimes_are_not_overlap():
    rec = make_record()
    a = make_downtime(row=2, start=at(9), end=at(10))
    b = make_downtime(row=3, start=at(10), end=at(11))
    accepted, bad = validate.validate_downtimes(rec, [a, b])
    assert len(accepted) == 2 and bad == []


def test_batch_splits_good_and_bad():
    good = make_record(row=2)
    bad_qty = make_record(row=3, eq="CNC-01", shift="S1", shift_date=date(2026, 11, 21), total=1, defects=5)
    orphan = make_downtime(row=2, eq="CNC-01", shift="S1", shift_date=date(2026, 11, 21))
    ok_down = make_downtime(row=3)
    records, downs, rejected = validate.validate_batch([good, bad_qty], [orphan, ok_down], EQ, SH, NOW)
    assert records == [good] and downs == [ok_down]
    assert {(r.sheet, r.row) for r in rejected} == {("Выпуск", 3), ("Простои", 2)}


def test_batch_duplicate_record_rejected():
    first, second = make_record(row=2), make_record(row=3)
    records, _, rejected = validate.validate_batch([first, second], [], EQ, SH, NOW)
    assert records == [first] and "дубль" in rejected[0].reason


@pytest.mark.parametrize("start, ok", [
    (datetime(2026, 11, 20, 8, 0), True),       # тот же день
    (datetime(2026, 11, 20, 23, 59), True),     # последняя минута суток
    (datetime(2026, 11, 21, 0, 0), False),      # на минуту позже
    (datetime(2026, 11, 19, 23, 59), False),    # накануне
    (datetime(2027, 5, 10, 8, 0), False),       # случай из отзыва: другая дата вообще
])
def test_shift_date_must_match_start_date(start, ok):
    rec = make_record(start=start, end=start + timedelta(hours=8))
    errors = check(rec)
    assert (errors == []) == ok
    if not ok:
        assert any("не совпадает" in e for e in errors)


def test_split_duplicates_keeps_first_equipment():
    items = [Equipment("A", "Первый", 30.0, 2), Equipment("B", "Другой", 10.0, 3),
             Equipment("A", "Второй", 5.0, 4)]
    unique, rejected = validate.split_duplicates(items, "Оборудование")
    assert [e.row for e in unique] == [2, 3]
    assert unique[0].ideal_cycle_sec == 30.0           # такт первого не заменён вторым
    assert (rejected[0].sheet, rejected[0].row) == ("Оборудование", 4)
    assert "строке 2" in rejected[0].reason


def test_split_duplicates_works_for_shifts():
    unique, rejected = validate.split_duplicates([Shift("S1", "A", 2), Shift("S1", "B", 3)], "Смены")
    assert len(unique) == 1 and rejected[0].sheet == "Смены"


CYCLES = {"CNC-01": 60.0}


def batch(records, downtimes=()):
    return validate.validate_batch(records, list(downtimes), EQ, SH, NOW, CYCLES)


@pytest.mark.parametrize("total, ok", [
    (480, True),     # ровно 100%: 8 часов при такте 60 с
    (481, False),    # на деталь больше возможного
    (0, True),
    (5000, False),   # около 1000%
])
def test_performance_limit(total, ok):
    records, _, rejected = batch([make_record(total=total, defects=0)])
    assert (len(records) == 1) == ok
    if not ok:
        assert "производительность" in rejected[0].reason


def test_performance_counts_downtime():
    # 8 часов, простой 2 часа: за 6 часов возможно 360 деталей
    down = make_downtime(start=at(10), end=at(12))
    records, _, _ = batch([make_record(total=360, defects=0)], [down])
    assert len(records) == 1                           # ровно 100% - принято
    rec = make_record(total=361, defects=0)
    records, downs, rejected = batch([rec], [down])
    assert records == [] and downs == []
    assert {(r.sheet, r.row) for r in rejected} == {("Выпуск", rec.row), ("Простои", down.row)}


def test_output_without_run_time_rejected():
    down = make_downtime(start=at(8), end=at(16))      # простой на всю смену
    records, _, rejected = batch([make_record(total=10, defects=0)], [down])
    assert records == [] and "времени работы нет" in rejected[0].reason


def test_performance_not_checked_without_ideal_cycles():
    records, _, _ = validate.validate_batch([make_record(total=5000, defects=0)], [], EQ, SH, NOW)
    assert len(records) == 1


@pytest.mark.parametrize("cycle", [float("nan"), float("inf"), float("-inf"), 0.0, -1.0])
def test_equipment_cycle_must_be_finite_and_positive(cycle):
    assert validate.validate_equipment(Equipment("A", "Станок", cycle, 2)) != []


def test_equipment_with_normal_cycle_is_valid():
    assert validate.validate_equipment(Equipment("A", "Станок", 30.5, 2)) == []
