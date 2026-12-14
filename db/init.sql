-- Схема базы данных сервиса OEE (PostgreSQL).
-- Скрипт идемпотентный: повторный запуск ничего не ломает и не дублирует.
-- Сама база oee и пользователь создаются отдельно (см. README).
-- Не ставьте точку с запятой внутри комментариев: приложение режет скрипт по ней.

CREATE TABLE IF NOT EXISTS equipment (
    id              SERIAL PRIMARY KEY,
    code            VARCHAR(32)   NOT NULL UNIQUE,
    name            VARCHAR(128)  NOT NULL,
    ideal_cycle_sec NUMERIC(10,3) NOT NULL CHECK (ideal_cycle_sec > 0)
);

CREATE TABLE IF NOT EXISTS shift (
    id   SERIAL PRIMARY KEY,
    code VARCHAR(32)  NOT NULL UNIQUE,
    name VARCHAR(128) NOT NULL
);

CREATE TABLE IF NOT EXISTS production_record (
    id           BIGSERIAL PRIMARY KEY,
    equipment_id INT       NOT NULL REFERENCES equipment (id),
    shift_id     INT       NOT NULL REFERENCES shift (id),
    shift_date   DATE      NOT NULL,
    start_ts     TIMESTAMP NOT NULL,
    end_ts       TIMESTAMP NOT NULL,
    total        INT       NOT NULL CHECK (total >= 0),
    defects      INT       NOT NULL CHECK (defects >= 0),
    CHECK (end_ts > start_ts),
    CHECK (defects <= total),
    UNIQUE (shift_date, shift_id, equipment_id)
);

-- Такт, с которым запись была проверена: смена такта в справочнике не меняет старые записи.
-- Для баз, созданных раньше, колонка добавляется здесь, у старых записей она пустая (берётся такт справочника)
ALTER TABLE production_record
    ADD COLUMN IF NOT EXISTS ideal_cycle_sec NUMERIC(10,3) CHECK (ideal_cycle_sec > 0);

CREATE TABLE IF NOT EXISTS downtime (
    id        BIGSERIAL PRIMARY KEY,
    record_id BIGINT       NOT NULL REFERENCES production_record (id) ON DELETE CASCADE,
    start_ts  TIMESTAMP    NOT NULL,
    end_ts    TIMESTAMP    NOT NULL,
    reason    VARCHAR(256) NOT NULL,
    CHECK (end_ts > start_ts)
);

CREATE INDEX IF NOT EXISTS ix_downtime_record ON downtime (record_id);

-- Строки, не прошедшие проверку: хранятся вместе с причиной
CREATE TABLE IF NOT EXISTS rejected (
    id          BIGSERIAL PRIMARY KEY,
    source_file VARCHAR(260) NOT NULL,
    sheet       VARCHAR(64)  NOT NULL,
    row_num     INT          NOT NULL,
    raw         TEXT         NOT NULL,
    reason      TEXT         NOT NULL,
    created_at  TIMESTAMP    NOT NULL DEFAULT now()
);
