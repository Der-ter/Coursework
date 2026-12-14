import pytest

from app import report
from app.models import Equipment, Rejected
from tests.helpers import at, make_downtime, make_record

EQ = {"CNC-01": Equipment("CNC-01", "Станок", 60.0)}


def test_aggregate_sums_first_then_divides():
    # запись 1: 1 час, 60 деталей при такте 60 с -> OEE = 1
    r1 = make_record(row=2, start=at(8), end=at(9), total=60, defects=0)
    # запись 2: 10 часов, 100 деталей -> OEE = 1/6
    r2 = make_record(row=3, shift="S2", start=at(10), end=at(20), total=100, defects=0)
    rows = report.aggregate([r1, r2], [], EQ, report.GROUPINGS["equipment"])
    assert len(rows) == 1
    # (3600 + 6000) / 39600; среднее двух OEE дало бы 0.583
    assert rows[0].result.oee == pytest.approx(9600 / 39600)


def test_aggregate_subtracts_downtime():
    rec = make_record(start=at(8), end=at(16), total=100, defects=0)
    down = make_downtime(start=at(10), end=at(12))
    row = report.aggregate([rec], [down], EQ)[0]
    assert row.downtime_sec == 7200
    assert row.result.availability == pytest.approx(0.75)


def test_aggregate_groups_by_shift():
    recs = [make_record(row=2, shift="S1"), make_record(row=3, shift="S2")]
    rows = report.aggregate(recs, [], EQ, report.GROUPINGS["shift"])
    assert [r.shift_code for r in rows] == ["S1", "S2"]


def test_csv_format_for_1c(tmp_path):
    rows = report.aggregate([make_record()], [], EQ)
    path = tmp_path / "out" / "report.csv"
    report.write_report_csv(rows, path)
    raw = path.read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf")                      # UTF-8 с BOM
    first = raw.decode("utf-8-sig").splitlines()[0]
    assert first.startswith("Дата;Смена;Оборудование")


def test_rejected_csv_has_no_semicolons_inside_fields(tmp_path):
    path = tmp_path / "rejected.csv"
    report.write_rejected_csv([Rejected("Выпуск", 5, "a; b; c", "x; y")], path)
    line = path.read_text(encoding="utf-8-sig").splitlines()[1]
    assert line.count(";") == 3          # ровно 4 колонки
    assert line == "Выпуск;5;a, b, c;x, y"


def test_aggregate_uses_cycle_stored_in_record():
    # такт станка потом изменили с 60 на 90 с: старая запись (480 деталей за 8 ч при такте 60 с) остаётся на 100%
    eq_now = {"CNC-01": Equipment("CNC-01", "Станок", 90.0)}
    old = make_record(row=2, total=480, defects=0, ideal_cycle_sec=60.0)
    rows = report.aggregate([old], [], eq_now)
    assert rows[0].result.performance == pytest.approx(1.0)       # а не 1.5
    # запись без слепка такта (старая база) считается по справочнику
    legacy = make_record(row=2, total=480, defects=0)
    assert report.aggregate([legacy], [], eq_now)[0].result.performance == pytest.approx(1.5)
