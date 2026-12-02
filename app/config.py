"""Настройки приложения: только из переменных окружения (пароли в коде не хранятся)."""
import os
from dataclasses import dataclass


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
        """env можно подменить словарём - так настройки проверяются в тесте."""
        env = os.environ if env is None else env
        return cls(
            db_host=env.get("DB_HOST", cls.db_host),
            db_port=int(env.get("DB_PORT", cls.db_port)),
            db_name=env.get("DB_NAME", cls.db_name),
            db_user=env.get("DB_USER", cls.db_user),
            db_password=env.get("DB_PASSWORD", cls.db_password),
            exchange_dir=env.get("EXCHANGE_DIR", cls.exchange_dir),
        )
