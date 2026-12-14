"""Чтение входного Excel-файла (его формирует 1С).

Листы и колонки читаются по названиям, порядок колонок не важен.
Строка, которую не удалось разобрать, не роняет загрузку: она попадает
в список отклонённых с номером строки и причиной.
"""
import math
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

from openpyxl import load_workbook

from .models import Downtime, Equipment, ProductionRecord, Rejected, Shift

SHEETS = {
    "equipment": ("Оборудование", ["Код", "Наименование", "Идеальный такт, сек"]),
    "shifts": ("Смены", ["Код", "Наименование"]),
    "records": ("Выпуск", ["Дата", "Смена", "Оборудование", "Начало", "Конец", "Выпуск", "Брак"]),
    "downtimes": ("Простои", ["Дата", "Смена", "Оборудование", "Начало", "Конец", "Причина"]),
}


@dataclass
class LoadResult:
    equipment: list = field(default_factory=list)
    shifts: list = field(default_factory=list)
    records: list = field(default_factory=list)
    downtimes: list = field(default_factory=list)
    rejected: list = field(default_factory=list)


def _code(v):
    """Код нормализуется (пробелы, регистр), иначе 'cnc-01 ' и 'CNC-01' дадут дубли."""
    s = _text(v)
    return s.upper()


def _text(v):
    if v is None or str(v).strip() == "":
        raise ValueError("пустое значение")
    return str(v).strip()


def _datetime(v):
    if isinstance(v, datetime):
        return v
    if isinstance(v, date):
        return datetime(v.year, v.month, v.day)
    if isinstance(v, str):
        for fmt in ("%d.%m.%Y %H:%M:%S", "%d.%m.%Y %H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
            try:
                return datetime.strptime(v.strip(), fmt)
            except ValueError:
                pass
    raise ValueError("не дата и время: %r" % (v,))


def _date(v):
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    if isinstance(v, str):
        for fmt in ("%d.%m.%Y", "%Y-%m-%d"):
            try:
                return datetime.strptime(v.strip(), fmt).date()
            except ValueError:
                pass
    raise ValueError("не дата: %r" % (v,))


def _float(v):
    if isinstance(v, bool) or v is None:
        raise ValueError("не число: %r" % (v,))
    try:
        f = float(v) if isinstance(v, (int, float)) else float(str(v).strip().replace(",", "."))
    except ValueError:
        raise ValueError("не число: %r" % (v,))
    if not math.isfinite(f):  # 'nan' и 'inf' float() разбирает как числа, но считать с ними нельзя
        raise ValueError("не число: %r" % (v,))
    return f


def _int(v):
    f = _float(v)
    if not f.is_integer():
        raise ValueError("ожидалось целое число: %r" % (v,))
    return int(f)


def _read_sheet(wb, key):
    """Возвращает [(номер строки, {колонка: значение})]."""
    name, columns = SHEETS[key]
    if name not in wb.sheetnames:
        raise ValueError("в файле нет листа '%s'" % name)
    rows = wb[name].iter_rows(values_only=True)
    header = next(rows, None)
    if header is None:
        raise ValueError("лист '%s' пуст" % name)
    index = {str(h).strip(): i for i, h in enumerate(header) if h is not None}
    missing = [c for c in columns if c not in index]
    if missing:
        raise ValueError("на листе '%s' нет колонок: %s" % (name, ", ".join(missing)))
    result = []
    for n, row in enumerate(rows, start=2):
        if all(v is None or str(v).strip() == "" for v in row):
            continue  # пустая строка в конце - не ошибка
        result.append((n, {c: row[index[c]] if index[c] < len(row) else None for c in columns}))
    return result


def load_input(path):
    """Читает файл. Ошибка структуры файла (нет листа, колонки) - ValueError."""
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError("файл не найден: %s" % path)
    wb = load_workbook(path, read_only=True, data_only=True)
    try:
        out = LoadResult()
        builders = {
            "equipment": (out.equipment, lambda r, n: Equipment(
                _code(r["Код"]), _text(r["Наименование"]), _float(r["Идеальный такт, сек"]), n)),
            "shifts": (out.shifts, lambda r, n: Shift(_code(r["Код"]), _text(r["Наименование"]), n)),
            "records": (out.records, lambda r, n: ProductionRecord(
                n, _date(r["Дата"]), _code(r["Смена"]), _code(r["Оборудование"]),
                _datetime(r["Начало"]), _datetime(r["Конец"]), _int(r["Выпуск"]), _int(r["Брак"]))),
            "downtimes": (out.downtimes, lambda r, n: Downtime(
                n, _date(r["Дата"]), _code(r["Смена"]), _code(r["Оборудование"]),
                _datetime(r["Начало"]), _datetime(r["Конец"]), _text(r["Причина"]))),
        }
        for key, (target, build) in builders.items():
            for n, row in _read_sheet(wb, key):
                try:
                    target.append(build(row, n))
                except ValueError as exc:
                    raw = "; ".join("" if v is None else str(v) for v in row.values())
                    out.rejected.append(Rejected(SHEETS[key][0], n, raw, str(exc)))
        return out
    finally:
        wb.close()
