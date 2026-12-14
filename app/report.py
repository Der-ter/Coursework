"""Агрегация OEE и выгрузка отчёта в CSV для 1С.

Главное правило: сначала суммируются время и количества, и только потом
считаются коэффициенты. Среднее арифметическое готовых OEE даёт неверный
результат, потому что смены и станки имеют разный вес.
"""
import csv
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from . import oee

GROUPINGS = {
    "detail": ("shift_date", "shift_code", "equipment_code"),
    "shift": ("shift_code",),
    "equipment": ("equipment_code",),
    "date": ("shift_date",),
}


@dataclass(frozen=True)
class ReportRow:
    shift_date: object
    shift_code: object
    equipment_code: object
    planned_sec: float
    downtime_sec: float
    total: int
    defects: int
    result: oee.Oee


def aggregate(records, downtimes, equipment, by=GROUPINGS["detail"]):
    """equipment - словарь {код: Equipment}. by - по каким полям группировать."""
    down_by_key = defaultdict(float)
    for dt in downtimes:
        down_by_key[dt.key] += (dt.end - dt.start).total_seconds()

    sums = {}
    for rec in records:
        # такт, с которым запись была проверена, а не текущий такт справочника: иначе новая загрузка
        # с другим тактом меняет производительность старых записей
        cycle = rec.ideal_cycle_sec if rec.ideal_cycle_sec is not None \
            else equipment[rec.equipment_code].ideal_cycle_sec
        key = tuple(getattr(rec, field) for field in by)
        acc = sums.setdefault(key, [0.0, 0.0, 0.0, 0, 0])
        acc[0] += (rec.end - rec.start).total_seconds()
        acc[1] += down_by_key[rec.key]
        acc[2] += oee.ideal_time(cycle, rec.total)
        acc[3] += rec.total
        acc[4] += rec.defects

    rows = []
    for key in sorted(sums):
        planned, down, ideal, total, defects = sums[key]
        dims = dict(zip(by, key))
        rows.append(ReportRow(
            shift_date=dims.get("shift_date"),
            shift_code=dims.get("shift_code"),
            equipment_code=dims.get("equipment_code"),
            planned_sec=planned, downtime_sec=down, total=total, defects=defects,
            result=oee.calculate(planned, down, ideal, total, defects),
        ))
    return rows


REPORT_HEADER = ["Дата", "Смена", "Оборудование", "План, мин", "Простой, мин",
                 "Выпуск", "Брак", "Доступность", "Производительность", "Качество", "OEE"]


def _cell(value):
    return "" if value is None else value


def write_report_csv(rows, path):
    """Формат из методички 6: разделитель ;, кодировка UTF-8 с BOM, первая строка - заголовки."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(REPORT_HEADER)
        for r in rows:
            w.writerow([
                _cell(r.shift_date), _cell(r.shift_code), _cell(r.equipment_code),
                round(r.planned_sec / 60, 2), round(r.downtime_sec / 60, 2),
                r.total, r.defects,
                round(r.result.availability, 4), round(r.result.performance, 4),
                round(r.result.quality, 4), round(r.result.oee, 4),
            ])


def write_rejected_csv(rejected, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["Лист", "Строка", "Данные", "Причина"])
        for r in rejected:
            # ";" внутри текста заменяется, иначе 1С разобьёт строку не по тем колонкам
            w.writerow([r.sheet, r.row, r.raw.replace(";", ","), r.reason.replace(";", ",")])
