"""Тесты слоя базы без настоящей базы: заглушка вместо соединения."""
from pathlib import Path

import pytest

from app import db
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
    assert len(statements) == 6
    assert all(s.startswith("CREATE") and "IF NOT EXISTS" in s for s in statements)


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
