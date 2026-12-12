"""Сквозной сценарий: файл -> проверка -> расчёт. Без базы данных."""
from dataclasses import dataclass

from . import loader, report, validate
from .models import Rejected


@dataclass
class Result:
    records: list
    downtimes: list
    equipment: dict
    rejected: list
    shifts: list


def process(path, now):
    """Читает файл и проверяет данные. now передаётся аргументом (ради тестов)."""
    data = loader.load_input(path)
    rejected = list(data.rejected)

    valid_equipment = []
    for eq in data.equipment:
        errors = validate.validate_equipment(eq)
        if errors:
            rejected.append(Rejected("Оборудование", eq.row, "%s; %s" % (eq.code, eq.name), "; ".join(errors)))
        else:
            valid_equipment.append(eq)
    unique_equipment, dup_equipment = validate.split_duplicates(valid_equipment, "Оборудование")
    shifts, dup_shifts = validate.split_duplicates(data.shifts, "Смены")
    rejected.extend(dup_equipment)
    rejected.extend(dup_shifts)
    equipment = {eq.code: eq for eq in unique_equipment}

    records, downtimes, bad = validate.validate_batch(
        data.records, data.downtimes, set(equipment), {s.code for s in shifts}, now,
        {code: eq.ideal_cycle_sec for code, eq in equipment.items()})
    rejected.extend(bad)
    return Result(records, downtimes, equipment, rejected, shifts)


def build_report(result, by="detail"):
    return report.aggregate(result.records, result.downtimes, result.equipment, report.GROUPINGS[by])
