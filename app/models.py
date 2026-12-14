"""Предметные объекты. Ничего не знают ни о Excel, ни о базе."""
from dataclasses import dataclass
from datetime import date, datetime


@dataclass(frozen=True)
class Equipment:
    code: str
    name: str
    ideal_cycle_sec: float  # идеальный такт: секунд на одну деталь
    row: int = 0            # номер строки в Excel


@dataclass(frozen=True)
class Shift:
    code: str
    name: str
    row: int = 0


@dataclass(frozen=True)
class ProductionRecord:
    """Работа одного оборудования в одной смене."""
    row: int                # номер строки в Excel (для сообщений об ошибках)
    shift_date: date
    shift_code: str
    equipment_code: str
    start: datetime         # плановый интервал работы
    end: datetime
    total: int              # выпуск, шт
    defects: int            # брак, шт
    ideal_cycle_sec: float = None  # такт, действовавший при проверке записи (None - брать из справочника)

    @property
    def key(self):
        return (self.shift_date, self.shift_code, self.equipment_code)


@dataclass(frozen=True)
class Downtime:
    row: int
    shift_date: date
    shift_code: str
    equipment_code: str
    start: datetime
    end: datetime
    reason: str

    @property
    def key(self):
        return (self.shift_date, self.shift_code, self.equipment_code)


@dataclass(frozen=True)
class Rejected:
    """Строка, не прошедшая проверку: сохраняется вместе с причиной."""
    sheet: str
    row: int
    raw: str
    reason: str
