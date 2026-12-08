"""Настройки приложения: из переменных окружения и файла .env (пароли в коде не хранятся)."""
import os
from dataclasses import dataclass
from pathlib import Path


def read_env_file(path=".env"):
    """Простой разбор .env: строки КЛЮЧ=ЗНАЧЕНИЕ, комментарии # пропускаются. Нет файла - пустой словарь."""
    path = Path(path)
    if not path.exists():
        return {}
    result = {}
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        result[key.strip()] = value.strip().strip('"').strip("'")
    return result


@dataclass(frozen=True)
class Settings:
    db_host: str = "localhost"
    db_port: int = 5432
    db_name: str = "oee"
    db_user: str = "oee_user"
    db_password: str = ""
    exchange_dir: str = "exchange"

    @classmethod
    def from_env(cls, env=None):
        """Без аргумента: .env + переменные окружения (окружение главнее).
        Со словарём - только он (так настройки проверяются в тесте)."""
        if env is None:
            env = {**read_env_file(), **os.environ}
        return cls(
            db_host=env.get("DB_HOST", cls.db_host),
            db_port=int(env.get("DB_PORT", cls.db_port)),
            db_name=env.get("DB_NAME", cls.db_name),
            db_user=env.get("DB_USER", cls.db_user),
            db_password=env.get("DB_PASSWORD", cls.db_password),
            exchange_dir=env.get("EXCHANGE_DIR", cls.exchange_dir),
        )
