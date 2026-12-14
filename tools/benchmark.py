"""Замер времени проверки файла с большим числом записей.

Запуск из корня проекта: python -m tools.benchmark [число_записей]
Создаёт временный файл Excel, проверяет его и считает отчёт, печатает время.
"""
import sys
import tempfile
import time
from datetime import date, datetime, timedelta
from pathlib import Path

from openpyxl import Workbook

from app import pipeline


def make_file(path, count):
    wb = Workbook()
    ws = wb.active
    ws.title = "Оборудование"
    ws.append(["Код", "Наименование", "Идеальный такт, сек"])
    equipment = [("CNC-01", 30), ("CNC-02", 45), ("PRESS-01", 20)]
    for code, cycle in equipment:
        ws.append([code, code, cycle])
    ws = wb.create_sheet("Смены")
    ws.append(["Код", "Наименование"])
    ws.append(["S1", "Смена 1"])
    ws.append(["S2", "Смена 2"])
    rec = wb.create_sheet("Выпуск")
    rec.append(["Дата", "Смена", "Оборудование", "Начало", "Конец", "Выпуск", "Брак"])
    down = wb.create_sheet("Простои")
    down.append(["Дата", "Смена", "Оборудование", "Начало", "Конец", "Причина"])
    n = 0
    day = date(2020, 1, 1)
    while n < count:
        for shift, hour in (("S1", 8), ("S2", 16)):
            for code, _ in equipment:
                if n >= count:
                    break
                start = datetime(day.year, day.month, day.day, hour)
                rec.append([day, shift, code, start, start + timedelta(hours=8), 300, 5])
                stop = start + timedelta(hours=1)
                down.append([day, shift, code, stop, stop + timedelta(minutes=20), "Поломка"])
                n += 1
        day += timedelta(days=1)
    wb.save(path)


def main():
    count = int(sys.argv[1]) if len(sys.argv) > 1 else 10000
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "bench.xlsx"
        make_file(path, count)
        started = time.perf_counter()
        result = pipeline.process(path, datetime.now())
        rows = pipeline.build_report(result, "shift")
        elapsed = time.perf_counter() - started
    print("записей: %d, принято: %d, отклонено: %d, строк отчёта: %d"
          % (count, len(result.records), len(result.rejected), len(rows)))
    print("время проверки и расчёта: %.2f с" % elapsed)


if __name__ == "__main__":
    main()
