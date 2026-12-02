"""Формулы OEE: доступность, производительность, качество. Чистые функции.

Все времена - в секундах. Коэффициенты - доли от 0 до 1 (производительность
может превысить 1, если идеальный такт в справочнике задан слишком большим).
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Oee:
    availability: float
    performance: float
    quality: float
    oee: float


def availability(planned_sec, downtime_sec):
    """Доступность = время работы / плановое время."""
    if planned_sec < 0 or downtime_sec < 0:
        raise ValueError("время не может быть отрицательным")
    if downtime_sec > planned_sec:
        raise ValueError("простой больше планового времени")
    if planned_sec == 0:
        return 0.0
    return (planned_sec - downtime_sec) / planned_sec


def ideal_time(ideal_cycle_sec, total):
    """Время, за которое выпуск был бы сделан при идеальном такте."""
    return ideal_cycle_sec * total


def performance(ideal_time_sec, run_sec):
    """Производительность = (идеальный такт x выпуск) / время работы."""
    if run_sec <= 0:
        return 0.0
    return ideal_time_sec / run_sec


def quality(total, defects):
    """Качество = годные / выпуск."""
    if total < 0 or defects < 0 or defects > total:
        raise ValueError("некорректные количества")
    if total == 0:
        return 0.0
    return (total - defects) / total


def calculate(planned_sec, downtime_sec, ideal_time_sec, total, defects):
    """Все четыре показателя из суммарных величин.

    Принимает суммы, а не готовые коэффициенты: так одна и та же функция
    считает и одну запись, и агрегат по смене.
    """
    a = availability(planned_sec, downtime_sec)
    p = performance(ideal_time_sec, planned_sec - downtime_sec)
    q = quality(total, defects)
    return Oee(a, p, q, a * p * q)
