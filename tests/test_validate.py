from datetime import date

import pytest

from app import validate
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
