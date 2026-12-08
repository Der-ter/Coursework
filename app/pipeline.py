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

    equipment = {}
    for eq in data.equipment:
        errors = validate.validate_equipment(eq)
        if errors:
            rejected.append(Rejected("Оборудование", 0, "%s; %s" % (eq.code, eq.name),
                                            "; ".join(errors)))
        else:
            equipment[eq.code] = eq

    records, downtimes, bad = validate.validate_batch(
        data.records, data.downtimes, set(equipment), {s.code for s in data.shifts}, now)
    rejected.extend(bad)
    return Result(records, downtimes, equipment, rejected, data.shifts)


def build_report(result, by="detail"):
    return report.aggregate(result.records, result.downtimes, result.equipment, report.GROUPINGS[by])
