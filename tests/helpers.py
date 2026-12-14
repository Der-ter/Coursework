from datetime import date, datetime

from app.models import Downtime, ProductionRecord

D = date(2026, 11, 20)
NOW = datetime(2026, 11, 28, 12, 0)


def at(hour, minute=0, day=20):
    return datetime(2026, 11, day, hour, minute)


def make_record(row=2, shift="S1", eq="CNC-01", start=None, end=None, total=100, defects=5, shift_date=D,
                ideal_cycle_sec=None):
    day = shift_date.day
    return ProductionRecord(
        row, shift_date, shift, eq, start or datetime(shift_date.year, shift_date.month, day, 8),
        end or datetime(shift_date.year, shift_date.month, day, 16), total, defects, ideal_cycle_sec)


def make_downtime(row=2, start=None, end=None, shift="S1", eq="CNC-01", shift_date=D):
    return Downtime(row, shift_date, shift, eq, start or at(10), end or at(11), "Поломка")
