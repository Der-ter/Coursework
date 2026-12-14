"""Правила проверки данных. Чистые функции: данные на входе, список ошибок на выходе."""
import math
from collections import defaultdict

from .models import Rejected

MAX_PERFORMANCE = 1.0      # производительность выше 100% - признак ошибки в данных или в такте
_TOLERANCE = 1e-9          # запас на погрешность вычислений с дробными числами


def validate_equipment(eq):
    errors = []
    if not math.isfinite(eq.ideal_cycle_sec):
        errors.append("идеальный такт должен быть числом")
    elif eq.ideal_cycle_sec <= 0:
        errors.append("идеальный такт должен быть больше нуля")
    return errors


def validate_record(rec, equipment_codes, shift_codes, now):
    """Проверка одной записи выпуска. now передаётся аргументом ради тестов."""
    errors = []
    if rec.end <= rec.start:
        errors.append("конец интервала не позже начала")
    if rec.total < 0:
        errors.append("выпуск отрицательный")
    if rec.defects < 0:
        errors.append("брак отрицательный")
    if rec.defects > rec.total:
        errors.append("брак больше выпуска")
    if rec.equipment_code not in equipment_codes:
        errors.append("оборудование %s нет в справочнике" % rec.equipment_code)
    if rec.shift_code not in shift_codes:
        errors.append("смена %s нет в справочнике" % rec.shift_code)
    if rec.shift_date > now.date():
        errors.append("дата смены из будущего")
    if rec.start.date() != rec.shift_date:
        errors.append("дата смены %s не совпадает с датой начала %s" % (rec.shift_date, rec.start.date()))
    return errors


def split_duplicates(items, sheet):
    """Справочник: первая строка с кодом остаётся, повторные отклоняются с причиной."""
    first_by_code = {}
    unique, rejected = [], []
    for item in items:
        first = first_by_code.get(item.code)
        if first is None:
            first_by_code[item.code] = item
            unique.append(item)
        else:
            rejected.append(Rejected(
                sheet, item.row, "%s; %s" % (item.code, item.name),
                "дубль кода %s: он уже есть в строке %d" % (item.code, first.row)))
    return unique, rejected


def validate_performance(rec, downtime_sec, ideal_cycle_sec):
    """Производительность выше 100% невозможна: выпуск больше, чем при идеальном такте."""
    run_sec = (rec.end - rec.start).total_seconds() - downtime_sec
    if run_sec <= 0:
        return ["выпуск указан, а времени работы нет"] if rec.total > 0 else []
    performance = ideal_cycle_sec * rec.total / run_sec
    if performance > MAX_PERFORMANCE + _TOLERANCE:
        return ["производительность %.0f%% выше 100%%: выпуск больше возможного при идеальном такте"
                % (performance * 100)]
    return []


def validate_downtime(dt, rec):
    """Проверка одного простоя относительно своей записи выпуска."""
    errors = []
    if dt.end <= dt.start:
        errors.append("конец простоя не позже начала")
    if dt.start < rec.start or dt.end > rec.end:
        errors.append("простой выходит за интервал смены")
    return errors


def validate_downtimes(rec, downtimes):
    """Простои одной записи: возвращает (принятые, [(простой, причины)]).

    Пересечение ищется по порядку начала: простой, начавшийся раньше
    окончания предыдущего принятого, отклоняется. Касание границ допустимо.
    """
    accepted, rejected = [], []
    last_end = None
    for dt in sorted(downtimes, key=lambda d: (d.start, d.end)):
        errors = validate_downtime(dt, rec)
        if not errors and last_end is not None and dt.start < last_end:
            errors.append("пересекается с другим простоем")
        if errors:
            rejected.append((dt, errors))
        else:
            accepted.append(dt)
            last_end = dt.end
    return accepted, rejected


def _describe(obj):
    return "%s; %s; %s; %s - %s" % (
        obj.shift_date, obj.shift_code, obj.equipment_code,
        obj.start.strftime("%d.%m.%Y %H:%M"), obj.end.strftime("%d.%m.%Y %H:%M"))


def validate_batch(records, downtimes, equipment_codes, shift_codes, now, ideal_cycles=None):
    """Проверяет весь пакет. Возвращает (годные записи, годные простои, отклонённые).

    ideal_cycles - словарь {код оборудования: идеальный такт, с}. Если он передан,
    дополнительно проверяется, что производительность не выше 100%.
    """
    rejected = []
    good_records = {}
    for rec in records:
        errors = validate_record(rec, equipment_codes, shift_codes, now)
        if not errors and rec.key in good_records:
            errors.append("дубль: запись за эту дату, смену и оборудование уже есть (строка %d)"
                          % good_records[rec.key].row)
        if errors:
            rejected.append(Rejected("Выпуск", rec.row, _describe(rec), "; ".join(errors)))
        else:
            good_records[rec.key] = rec

    by_key = defaultdict(list)
    for dt in downtimes:
        by_key[dt.key].append(dt)

    good_downtimes = []
    for key, items in by_key.items():
        rec = good_records.get(key)
        if rec is None:
            for dt in items:
                rejected.append(Rejected("Простои", dt.row, _describe(dt),
                                         "нет принятой записи выпуска за эту дату, смену и оборудование"))
            continue
        accepted, bad = validate_downtimes(rec, items)
        good_downtimes.extend(accepted)
        for dt, errors in bad:
            rejected.append(Rejected("Простои", dt.row, _describe(dt), "; ".join(errors)))

    if ideal_cycles is not None:
        down_sec = defaultdict(float)
        for dt in good_downtimes:
            down_sec[dt.key] += (dt.end - dt.start).total_seconds()
        too_fast = {}
        for key, rec in list(good_records.items()):
            if rec.equipment_code not in ideal_cycles:
                continue
            errors = validate_performance(rec, down_sec[key], ideal_cycles[rec.equipment_code])
            if errors:
                rejected.append(Rejected("Выпуск", rec.row, _describe(rec), "; ".join(errors)))
                too_fast[key] = rec
                del good_records[key]
        kept = []
        for dt in good_downtimes:
            if dt.key in too_fast:
                rejected.append(Rejected("Простои", dt.row, _describe(dt),
                                         "запись выпуска (строка %d) отклонена" % too_fast[dt.key].row))
            else:
                kept.append(dt)
        good_downtimes = kept

    rejected.sort(key=lambda r: (r.sheet, r.row))
    return list(good_records.values()), good_downtimes, rejected
