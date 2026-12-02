from datetime import datetime

import pytest
from openpyxl import Workbook

from app import loader, pipeline

NOW = datetime(2026, 11, 28, 12, 0)


def make_file(path, records=None, equipment_rows=None, skip_sheet=None):
    wb = Workbook()
    ws = wb.active
    ws.title = "Оборудование"
    ws.append(["Код", "Наименование", "Идеальный такт, сек"])
    for row in (equipment_rows if equipment_rows is not None else [["cnc-01 ", "Станок", "30,5"]]):
        ws.append(row)
    sheets = {
        "Смены": [["Код", "Наименование"], ["S1", "Смена 1"]],
        "Выпуск": [["Дата", "Смена", "Оборудование", "Начало", "Конец", "Выпуск", "Брак"]]
        + (records if records is not None else
           [["20.11.2026", "S1", "CNC-01", "20.11.2026 08:00", "20.11.2026 16:00", 500, 5]]),
        "Простои": [["Дата", "Смена", "Оборудование", "Начало", "Конец", "Причина"]],
    }
    for name, rows in sheets.items():
        if name == skip_sheet:
            continue
        s = wb.create_sheet(name)
        for r in rows:
            s.append(r)
    wb.save(path)
    return path


def test_loader_normalizes_codes_and_parses_strings(tmp_path):
    data = loader.load_input(make_file(tmp_path / "a.xlsx"))
    assert data.equipment[0].code == "CNC-01"
    assert data.equipment[0].ideal_cycle_sec == 30.5      # запятая как десятичный знак
    assert data.records[0].total == 500
    assert data.rejected == []


def test_loader_rejects_bad_row_with_row_number(tmp_path):
    bad = [["20.11.2026", "S1", "CNC-01", "20.11.2026 08:00", "20.11.2026 16:00", "много", 5]]
    data = loader.load_input(make_file(tmp_path / "b.xlsx", records=bad))
    assert data.records == []
    assert data.rejected[0].row == 2 and "не число" in data.rejected[0].reason


def test_loader_rejects_fractional_quantity(tmp_path):
    bad = [["20.11.2026", "S1", "CNC-01", "20.11.2026 08:00", "20.11.2026 16:00", 10.5, 0]]
    data = loader.load_input(make_file(tmp_path / "c.xlsx", records=bad))
    assert "целое" in data.rejected[0].reason


def test_loader_missing_sheet_raises(tmp_path):
    with pytest.raises(ValueError, match="Простои"):
        loader.load_input(make_file(tmp_path / "d.xlsx", skip_sheet="Простои"))


def test_loader_missing_file_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        loader.load_input(tmp_path / "нет.xlsx")


def test_pipeline_end_to_end(tmp_path):
    result = pipeline.process(make_file(tmp_path / "e.xlsx"), NOW)
    rows = pipeline.build_report(result)
    assert len(rows) == 1 and result.rejected == []
    assert rows[0].result.quality == pytest.approx(0.99)


def test_pipeline_rejects_zero_cycle_equipment(tmp_path):
    path = make_file(tmp_path / "f.xlsx", equipment_rows=[["CNC-01", "Станок", 0]])
    result = pipeline.process(path, NOW)
    # станок отклонён, поэтому запись выпуска по нему тоже отклонена
    assert {r.sheet for r in result.rejected} == {"Оборудование", "Выпуск"}
