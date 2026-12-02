"""Создаёт образец входного файла exchange/input_oee.xlsx (формат обмена с 1С).

Запуск из корня проекта: python tools/make_sample.py
В образец намеренно добавлены некорректные строки, чтобы показать работу проверки.
"""
import random
from datetime import date, datetime, timedelta
from pathlib import Path

from openpyxl import Workbook

OUT = Path("exchange/input_oee.xlsx")
EQUIPMENT = [("CNC-01", "Станок ЧПУ 1", 30), ("CNC-02", "Станок ЧПУ 2", 45), ("PRESS-01", "Пресс 1", 20)]
SHIFTS = [("S1", "Смена 1", 8), ("S2", "Смена 2", 16)]


def build():
    rnd = random.Random(42)
    wb = Workbook()
    ws = wb.active
    ws.title = "Оборудование"
    ws.append(["Код", "Наименование", "Идеальный такт, сек"])
    for row in EQUIPMENT:
        ws.append(list(row))
    ws = wb.create_sheet("Смены")
    ws.append(["Код", "Наименование"])
    for code, name, _ in SHIFTS:
        ws.append([code, name])

    rec = wb.create_sheet("Выпуск")
    rec.append(["Дата", "Смена", "Оборудование", "Начало", "Конец", "Выпуск", "Брак"])
    down = wb.create_sheet("Простои")
    down.append(["Дата", "Смена", "Оборудование", "Начало", "Конец", "Причина"])

    reasons = ["Переналадка", "Поломка", "Нет материала", "Обслуживание"]
    for day in range(5):
        d = date(2026, 11, 20) + timedelta(days=day)
        for scode, _, hour in SHIFTS:
            start = datetime(d.year, d.month, d.day, hour)
            end = start + timedelta(hours=8)
            for code, _, cycle in EQUIPMENT:
                stops, t = [], start + timedelta(minutes=rnd.randint(30, 90))
                for _ in range(rnd.randint(0, 2)):
                    length = timedelta(minutes=rnd.randint(10, 40))
                    stops.append((t, t + length))
                    t = t + length + timedelta(minutes=rnd.randint(60, 120))
                run = (end - start).total_seconds() - sum((b - a).total_seconds() for a, b in stops)
                total = int(run / cycle * rnd.uniform(0.80, 0.95))
                rec.append([d, scode, code, start, end, total, int(total * rnd.uniform(0, 0.05))])
                for a, b in stops:
                    down.append([d, scode, code, a, b, rnd.choice(reasons)])

    d = date(2026, 11, 20)
    s1 = datetime(2026, 11, 20, 8)
    # --- намеренно плохие строки ---
    rec.append([d, "S1", "CNC-99", s1, s1 + timedelta(hours=8), 500, 5])          # нет станка в справочнике
    rec.append([d, "S1", "CNC-01", s1, s1 + timedelta(hours=8), 500, 5])          # дубль
    rec.append([d, "S2", "CNC-01", s1 + timedelta(hours=16), s1 + timedelta(hours=8), 500, 5])  # конец раньше начала
    d2, f = date(2026, 11, 21), date(2027, 1, 15)
    rec.append([d2, "S1", "CNC-01", datetime(2026, 11, 21, 8), datetime(2026, 11, 21, 16), 100, 150])  # брак > выпуска
    rec.append([f, "S1", "CNC-01", datetime(2027, 1, 15, 8), datetime(2027, 1, 15, 16), 500, 5])  # дата из будущего
    rec.append(["abc", "S1", "CNC-01", s1, s1 + timedelta(hours=8), 500, 5])      # не дата
    down.append([d, "S1", "CNC-01", s1 + timedelta(hours=7), s1 + timedelta(hours=9), "Выход за смену"])
    down.append([d, "S1", "PRESS-99", s1, s1 + timedelta(hours=1), "Нет записи выпуска"])
    return wb


if __name__ == "__main__":
    OUT.parent.mkdir(exist_ok=True)
    build().save(OUT)
    print("создан", OUT)
