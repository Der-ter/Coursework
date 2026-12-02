from datetime import date, datetime

from app.models import Downtime, ProductionRecord

D = date(2026, 11, 20)
NOW = datetime(2026, 11, 28, 12, 0)


def at(hour, minute=0, day=20):
    return datetime(2026, 11, day, hour, minute)


def make_record(row=2, shift="S1", eq="CNC-01", start=None, end=None, total=100, defects=5, shift_date=D):
    return ProductionRecord(row, shift_date, shift, eq, start or at(8), end or at(16), total, defects)


def make_downtime(row=2, start=None, end=None, shift="S1", eq="CNC-01", shift_date=D):
    return Downtime(row, shift_date, shift, eq, start or at(10), end or at(11), "Поломка")
