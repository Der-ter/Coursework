# Сервис расчёта OEE

Курсовой проект по МДК 02.02 «Инструментальные средства разработки ПО».

**Тема:** разработка сервиса расчёта OEE (общей эффективности оборудования) с валидацией данных
и агрегацией по сменам на Python.

## Состав системы

| Часть | Роль |
|-------|------|
| 1С | интерфейс: ввод и загрузка данных из Excel, отчёт OEE, список отклонённых строк |
| Python | логика: проверка данных, расчёт A, P, Q и OEE, агрегация по сменам |
| PostgreSQL | хранение данных |
| Docker | запуск Python и PostgreSQL одной командой |

## Слои проекта

| Слой | Где в коде |
|------|-----------|
| Вход | `exchange/` (файл из 1С) |
| Проверка | `app/validate.py` |
| Расчёт OEE | `app/oee.py` |
| Хранение | `db/init.sql`, `app/db.py` |
| Отчёт и интерфейс | 1С |
| Тесты | `tests/` |

## Схема архитектуры

```mermaid
flowchart LR
  ONEC[1С: ввод и отчёт] -->|файл| EX[exchange/]
  EX --> APP[Python: проверка, расчёт, агрегация]
  APP --> DB[(PostgreSQL)]
  APP -->|результат| EX
  EX --> ONEC
```

## Структура проекта

```
app/        код приложения
db/         схема базы данных
tests/      автотесты
exchange/   файлы обмена с 1С
```

## Формат файла обмена (exchange/input_oee.xlsx)

Файл формирует 1С. Листы и колонки читаются по названиям, порядок колонок не важен.
Даты: `ДД.ММ.ГГГГ` или ячейка-дата Excel; время: `ДД.ММ.ГГГГ ЧЧ:ММ` (ночная смена может заканчиваться на следующие сутки).

| Лист | Колонки |
|------|---------|
| Оборудование | Код, Наименование, Идеальный такт, сек |
| Смены | Код, Наименование |
| Выпуск | Дата, Смена, Оборудование, Начало, Конец, Выпуск, Брак |
| Простои | Дата, Смена, Оборудование, Начало, Конец, Причина |

Ключ записи выпуска: Дата + Смена + Оборудование. Коды нормализуются (пробелы убираются, регистр верхний).
Выгрузки для 1С: `exchange/oee_report_for_1c.csv` (отчёт) и `exchange/out/rejected_for_1c.csv` (отклонённые строки);
формат: разделитель `;`, кодировка UTF-8 с BOM.

## Правила проверки

| Код | Правило |
|-----|---------|
| R-01 | конец интервала позже начала |
| R-02 | выпуск и брак не отрицательные |
| R-03 | брак не больше выпуска |
| R-04, R-05 | оборудование и смена есть в справочнике |
| R-06 | дата смены не из будущего |
| R-07 | дата смены совпадает с датой начала интервала |
| R-08 | нет дубля записи за дату, смену и оборудование (остаётся первая строка) |
| R-09 | простой внутри интервала смены, конец позже начала |
| R-10 | простои одной записи не пересекаются |
| R-11 | у простоя есть принятая запись выпуска |
| R-12 | идеальный такт - конечное число больше нуля (`nan` и `inf` отклоняются при чтении файла) |
| R-13 | код в справочнике не повторяется: повторная строка отклоняется, остаётся первая |
| R-14 | производительность не выше 100% с учётом простоев; выпуск при нулевом времени работы отклоняется |

Такт, с которым запись прошла проверку R-14, сохраняется в `production_record.ideal_cycle_sec`. Поэтому загрузка
файла с другим тактом для того же станка не меняет производительность уже записанных смен. У записей, созданных до
появления колонки, берётся такт из справочника. Колонка добавляется командой `init` (можно запускать повторно).

## Формулы

Доступность A = (план - простой) / план; производительность P = (идеальный такт x выпуск) / время работы;
качество Q = годные / выпуск; OEE = A x P x Q. При агрегации суммируются время и количества, коэффициенты
считаются после суммирования.

## Как запустить (без Docker)

```
pip install -r requirements.txt
python tools/make_sample.py          # образец входного файла
python -m app.main calc              # проверка и расчёт, отчёт в консоль и CSV
python -m app.main calc --by shift   # группировка: detail, shift, equipment, date
python -m pytest -v                  # тесты
```

## База данных PostgreSQL (без Docker)

1. Установите PostgreSQL с postgresql.org (при установке задайте пароль пользователя `postgres`).
2. Создайте базу и пользователя (pgAdmin, Query Tool, или `psql -U postgres`):

```
CREATE USER oee_user WITH PASSWORD 'ваш_пароль';
CREATE DATABASE oee OWNER oee_user;
```

3. В файле `.env` задайте `DB_HOST=localhost`, `DB_PORT=5432`, `DB_NAME=oee`, `DB_USER=oee_user`, `DB_PASSWORD=ваш_пароль`.
4. Команды:

```
python -m app.main init      # создать таблицы (можно запускать повторно)
python -m app.main import    # проверить файл и записать данные в базу
python -m app.main export    # посчитать OEE по базе, выгрузить CSV для 1С
```

Повторный `import` того же файла не создаёт дублей: записи обновляются, простои и отклонённые строки заменяются.

### ER-диаграмма

```mermaid
erDiagram
    equipment ||--o{ production_record : "выпускает"
    shift ||--o{ production_record : "в смене"
    production_record ||--o{ downtime : "имеет простои"
    equipment { int id PK
        string code UK
        string name
        numeric ideal_cycle_sec }
    shift { int id PK
        string code UK
        string name }
    production_record { bigint id PK
        int equipment_id FK
        int shift_id FK
        date shift_date
        timestamp start_ts
        timestamp end_ts
        int total
        int defects
        numeric ideal_cycle_sec }
    downtime { bigint id PK
        bigint record_id FK
        timestamp start_ts
        timestamp end_ts
        string reason }
    rejected { bigint id PK
        string source_file
        string sheet
        int row_num
        string raw
        string reason }
```

## Запуск через Docker

Нужен Docker Desktop (проверка: `docker info`) и файл `.env` (см. `.env.example`, обязательно задайте `DB_PASSWORD`).

```
copy .env.example .env
docker compose up --build --abort-on-container-exit
```

Команда поднимает PostgreSQL в контейнере `db`, ждёт его готовности и запускает приложение: создаёт таблицы,
загружает образец `exchange/input_oee.xlsx`, считает OEE и выгружает CSV для 1С в папку `exchange`.

Данные из 1С (файл `exchange/from_1c.xlsx`):

```
docker compose run --rm app python -m app.main import --file exchange/from_1c.xlsx
docker compose run --rm app python -m app.main export --by shift
```

Тесты в контейнере:

```
docker compose run --rm --no-deps app pytest -q
```

| Команда | Что делает |
|---------|-----------|
| `docker compose down` | останавливает контейнеры, данные базы сохраняются |
| `docker compose down -v` | то же и удаляет данные базы (чистая база с нуля) |
| `docker compose logs db` | журнал базы |

База из контейнера доступна снаружи на порту 5433 (`localhost:5433`, пользователь и пароль из `.env`).
Папка `exchange` подключена к контейнеру томом, поэтому файлы из 1С видны приложению, а выгрузки видны 1С.

