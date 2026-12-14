"""Работа с PostgreSQL. Драйвер pg8000 импортируется внутри connect(),
поэтому тесты и команда calc не требуют ни драйвера, ни базы."""
import logging
import time
from collections import defaultdict
from pathlib import Path

from .models import Downtime, Equipment, ProductionRecord, Rejected

log = logging.getLogger(__name__)


class DbError(Exception):
    """Ошибка подключения к базе - понятна остальному коду без знания драйвера."""


def connect(settings, attempts=5, pause=2.0, sleep=time.sleep):
    if not settings.db_password:
        raise DbError("DB_PASSWORD пуст: заполните файл .env")
    import pg8000.dbapi
    last = None
    for attempt in range(1, attempts + 1):
        try:
            return pg8000.dbapi.connect(
                host=settings.db_host, port=settings.db_port, database=settings.db_name,
                user=settings.db_user, password=settings.db_password)
        except Exception as exc:  # драйвер бросает разные типы ошибок
            last = exc
            log.warning("подключение к %s:%s, попытка %d из %d не удалась",
                        settings.db_host, settings.db_port, attempt, attempts)
            if attempt < attempts:
                sleep(pause)
    raise DbError("не удалось подключиться к PostgreSQL: %s" % last)


def split_script(text):
    """Режет скрипт на команды. Строки-комментарии (--) отбрасываются."""
    lines = [ln for ln in text.splitlines() if not ln.strip().startswith("--")]
    return [part.strip() for part in "\n".join(lines).split(";") if part.strip()]


def init_schema(conn, path="db/init.sql"):
    statements = split_script(Path(path).read_text(encoding="utf-8"))
    cur = conn.cursor()
    try:
        for sql in statements:
            cur.execute(sql)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    return len(statements)


def _id_map(cur, table):
    cur.execute("SELECT code, id FROM %s" % table)  # имя таблицы - константа из кода, не ввод пользователя
    return {code: ident for code, ident in cur.fetchall()}


def save_import(conn, result, source):
    """Записывает проверенные данные. Повторная загрузка того же файла
    обновляет записи, а не дублирует их."""
    cur = conn.cursor()
    try:
        for eq in result.equipment.values():
            cur.execute(
                "INSERT INTO equipment (code, name, ideal_cycle_sec) VALUES (%s, %s, %s) "
                "ON CONFLICT (code) DO UPDATE SET name = EXCLUDED.name, "
                "ideal_cycle_sec = EXCLUDED.ideal_cycle_sec",
                (eq.code, eq.name, eq.ideal_cycle_sec))
        for sh in result.shifts:
            cur.execute(
                "INSERT INTO shift (code, name) VALUES (%s, %s) "
                "ON CONFLICT (code) DO UPDATE SET name = EXCLUDED.name",
                (sh.code, sh.name))
        eq_ids = _id_map(cur, "equipment")
        sh_ids = _id_map(cur, "shift")

        by_key = defaultdict(list)
        for dt in result.downtimes:
            by_key[dt.key].append(dt)

        for rec in result.records:
            cur.execute(
                "INSERT INTO production_record "
                "(equipment_id, shift_id, shift_date, start_ts, end_ts, total, defects, ideal_cycle_sec) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s) "
                "ON CONFLICT (shift_date, shift_id, equipment_id) DO UPDATE SET "
                "start_ts = EXCLUDED.start_ts, end_ts = EXCLUDED.end_ts, "
                "total = EXCLUDED.total, defects = EXCLUDED.defects, "
                "ideal_cycle_sec = EXCLUDED.ideal_cycle_sec RETURNING id",
                (eq_ids[rec.equipment_code], sh_ids[rec.shift_code], rec.shift_date,
                 rec.start, rec.end, rec.total, rec.defects,
                 result.equipment[rec.equipment_code].ideal_cycle_sec))
            record_id = cur.fetchone()[0]
            # простои записи заменяются целиком: так повторная загрузка не плодит дубли
            cur.execute("DELETE FROM downtime WHERE record_id = %s", (record_id,))
            for dt in by_key[rec.key]:
                cur.execute(
                    "INSERT INTO downtime (record_id, start_ts, end_ts, reason) VALUES (%s, %s, %s, %s)",
                    (record_id, dt.start, dt.end, dt.reason))

        cur.execute("DELETE FROM rejected WHERE source_file = %s", (source,))
        for r in result.rejected:
            cur.execute(
                "INSERT INTO rejected (source_file, sheet, row_num, raw, reason) VALUES (%s, %s, %s, %s, %s)",
                (source, r.sheet, r.row, r.raw, r.reason))
        conn.commit()
    except Exception:
        conn.rollback()
        raise


def load_for_report(conn):
    """Читает из базы записи, простои и справочник оборудования для расчёта OEE."""
    cur = conn.cursor()
    cur.execute("SELECT code, name, ideal_cycle_sec FROM equipment ORDER BY code")
    equipment = {c: Equipment(c, n, float(t)) for c, n, t in cur.fetchall()}

    cur.execute(
        "SELECT r.id, r.shift_date, s.code, e.code, r.start_ts, r.end_ts, r.total, r.defects, "
        "COALESCE(r.ideal_cycle_sec, e.ideal_cycle_sec) "
        "FROM production_record r "
        "JOIN shift s ON s.id = r.shift_id JOIN equipment e ON e.id = r.equipment_id "
        "ORDER BY r.shift_date, s.code, e.code")
    records = [ProductionRecord(*row[:8], float(row[8])) for row in cur.fetchall()]

    cur.execute(
        "SELECT d.id, r.shift_date, s.code, e.code, d.start_ts, d.end_ts, d.reason "
        "FROM downtime d JOIN production_record r ON r.id = d.record_id "
        "JOIN shift s ON s.id = r.shift_id JOIN equipment e ON e.id = r.equipment_id "
        "ORDER BY d.id")
    downtimes = [Downtime(*row) for row in cur.fetchall()]
    return records, downtimes, equipment


def load_rejected(conn):
    cur = conn.cursor()
    cur.execute("SELECT sheet, row_num, raw, reason FROM rejected ORDER BY id")
    return [Rejected(*row) for row in cur.fetchall()]
