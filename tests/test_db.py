"""Тесты слоя базы без настоящей базы: заглушка вместо соединения."""
import sys
import types
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

import pytest

from app import db, report
from app.config import Settings, read_env_file
from app.models import Equipment, Rejected, Shift
from app.pipeline import Result
from tests.helpers import make_downtime, make_record


class FakeCursor:
    def __init__(self, log, fail_on=None):
        self.log, self.fail_on, self.last = log, fail_on, ""

    def execute(self, sql, params=()):
        if self.fail_on and self.fail_on in sql:
            raise RuntimeError("сбой базы")
        self.last = sql
        self.log.append((sql, params))

    def fetchone(self):
        return (1,)

    def fetchall(self):
        return [("CNC-01", 1)] if "equipment" in self.last else [("S1", 1)]


class FakeConn:
    def __init__(self, fail_on=None):
        self.log, self.fail_on = [], fail_on
        self.commits = self.rollbacks = 0

    def cursor(self):
        return FakeCursor(self.log, self.fail_on)

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1


def make_result():
    return Result(
        records=[make_record()], downtimes=[make_downtime()],
        equipment={"CNC-01": Equipment("CNC-01", "Станок", 30.0)},
        rejected=[Rejected("Выпуск", 5, "данные", "причина")], shifts=[Shift("S1", "Смена 1")])


def test_split_script_drops_comments_and_empty_parts():
    text = "-- комментарий\nCREATE TABLE a (id INT);\n\n-- ещё\nCREATE TABLE b (id INT);\n"
    assert db.split_script(text) == ["CREATE TABLE a (id INT)", "CREATE TABLE b (id INT)"]


def test_init_sql_is_idempotent_and_splits_cleanly():
    statements = db.split_script(Path("db/init.sql").read_text(encoding="utf-8"))
    assert len(statements) == 7
    assert all(s.startswith(("CREATE", "ALTER")) and "IF NOT EXISTS" in s for s in statements)


def test_save_import_commits_and_writes_all_parts():
    conn = FakeConn()
    db.save_import(conn, make_result(), "input_oee.xlsx")
    sql = " ".join(s for s, _ in conn.log)
    for part in ("INTO equipment", "INTO shift", "INTO production_record", "INTO downtime", "INTO rejected"):
        assert part in sql
    assert conn.commits == 1 and conn.rollbacks == 0


def test_save_import_replaces_old_downtimes_before_insert():
    conn = FakeConn()
    db.save_import(conn, make_result(), "f.xlsx")
    sqls = [s for s, _ in conn.log]
    delete = next(i for i, s in enumerate(sqls) if s.startswith("DELETE FROM downtime"))
    insert = next(i for i, s in enumerate(sqls) if s.startswith("INSERT INTO downtime"))
    assert delete < insert


def test_save_import_rolls_back_on_error():
    conn = FakeConn(fail_on="INTO rejected")
    with pytest.raises(RuntimeError):
        db.save_import(conn, make_result(), "f.xlsx")
    assert conn.rollbacks == 1 and conn.commits == 0


def test_connect_without_password_raises():
    with pytest.raises(db.DbError, match="DB_PASSWORD"):
        db.connect(Settings())


def test_read_env_file_handles_comments_and_crlf(tmp_path):
    path = tmp_path / ".env"
    path.write_bytes("# комментарий\r\nDB_HOST=localhost\r\nDB_PASSWORD=\"abc\"\r\n\r\n".encode("utf-8"))
    assert read_env_file(path) == {"DB_HOST": "localhost", "DB_PASSWORD": "abc"}


def test_read_env_file_missing_returns_empty(tmp_path):
    assert read_env_file(tmp_path / "нет") == {}


def test_settings_from_env_dict():
    s = Settings.from_env({"DB_HOST": "db", "DB_PORT": "5433", "DB_PASSWORD": "x"})
    assert (s.db_host, s.db_port, s.db_password, s.db_name) == ("db", 5433, "x", "oee")


def test_connect_retries_and_raises_db_error_when_server_is_down():
    attempts = []

    def refuse(**kwargs):
        attempts.append(kwargs["host"])
        raise OSError("нет связи")

    driver = types.ModuleType("pg8000")
    dbapi = types.ModuleType("pg8000.dbapi")
    dbapi.connect = refuse
    driver.dbapi = dbapi
    with patch.dict(sys.modules, {"pg8000": driver, "pg8000.dbapi": dbapi}):
        with pytest.raises(db.DbError, match="не удалось подключиться"):
            db.connect(Settings(db_password="x"), attempts=3, pause=0, sleep=lambda s: None)
    assert len(attempts) == 3


def test_save_import_stores_ideal_cycle_with_record():
    conn = FakeConn()
    db.save_import(conn, make_result(), "f.xlsx")
    sql, params = next((s, p) for s, p in conn.log if s.startswith("INSERT INTO production_record"))
    assert "ideal_cycle_sec = EXCLUDED.ideal_cycle_sec" in sql
    assert params[-1] == 30.0        # такт станка из файла на момент проверки


def test_load_for_report_takes_cycle_from_record_not_from_directory():
    class Cur:
        def __init__(self):
            self.last = ""

        def execute(self, sql, params=()):
            self.last = sql

        def fetchall(self):
            if "FROM equipment" in self.last and "production_record" not in self.last:
                return [("CNC-01", "Станок", 90)]          # в справочнике уже новый такт
            if "FROM production_record" in self.last:
                return [(1, date(2026, 11, 20), "S1", "CNC-01", datetime(2026, 11, 20, 8),
                         datetime(2026, 11, 20, 16), 480, 0, Decimal("60.000"))]   # запись проверена при такте 60
            return []

    class Conn:
        def cursor(self):
            return Cur()

    records, _, equipment = db.load_for_report(Conn())
    assert equipment["CNC-01"].ideal_cycle_sec == 90.0
    assert records[0].ideal_cycle_sec == 60.0
    row = report.aggregate(records, [], equipment)[0]
    assert row.result.performance == pytest.approx(1.0)       # а не 1.5
