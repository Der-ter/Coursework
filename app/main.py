"""Точка входа: команды приложения.

  calc    проверить файл и рассчитать OEE (без базы данных)
  init    создать таблицы в PostgreSQL (db/init.sql)
  import  проверить файл и записать данные в базу
  export  рассчитать OEE по данным из базы и выгрузить CSV для 1С
  sync    import файла из 1С (exchange/from_1c.xlsx) и сразу export: для кнопки в 1С
"""
import argparse
import logging
import sys
from datetime import datetime
from pathlib import Path

from . import db, pipeline, report
from .config import Settings

log = logging.getLogger("app")


def print_report(rows):
    print("%-10s %-8s %-10s %9s %9s %7s %6s %7s %7s %7s %7s" % (
        "дата", "смена", "станок", "план,мин", "прост,мин", "выпуск", "брак", "A", "P", "Q", "OEE"))
    for r in rows:
        print("%-10s %-8s %-10s %9.0f %9.0f %7d %6d %7.3f %7.3f %7.3f %7.3f" % (
            r.shift_date or "-", r.shift_code or "-", r.equipment_code or "-",
            r.planned_sec / 60, r.downtime_sec / 60, r.total, r.defects,
            r.result.availability, r.result.performance, r.result.quality, r.result.oee))


def write_outputs(rows, rejected, exchange):
    print_report(rows)
    report.write_report_csv(rows, exchange / "oee_report_for_1c.csv")
    report.write_rejected_csv(rejected, exchange / "out" / "rejected_for_1c.csv")
    log.info("отчёт: %s", exchange / "oee_report_for_1c.csv")
    log.info("отклонённые: %s", exchange / "out" / "rejected_for_1c.csv")


def source_file(args, settings):
    return Path(args.file) if args.file else Path(settings.exchange_dir) / "input_oee.xlsx"


def cmd_calc(args, settings):
    try:
        result = pipeline.process(source_file(args, settings), datetime.now())
    except (FileNotFoundError, ValueError) as exc:
        log.error("%s", exc)
        return 2
    log.info("принято записей: %d, простоев: %d, отклонено строк: %d",
             len(result.records), len(result.downtimes), len(result.rejected))
    write_outputs(pipeline.build_report(result, args.by), result.rejected, Path(settings.exchange_dir))
    return 0


def cmd_init(args, settings):
    conn = db.connect(settings)
    try:
        count = db.init_schema(conn)
    finally:
        conn.close()
    log.info("схема применена, команд выполнено: %d", count)
    return 0


def cmd_import(args, settings):
    src = source_file(args, settings)
    try:
        result = pipeline.process(src, datetime.now())
    except (FileNotFoundError, ValueError) as exc:
        log.error("%s", exc)
        return 2
    conn = db.connect(settings)
    try:
        db.save_import(conn, result, src.name)
    finally:
        conn.close()
    log.info("в базу записано: выпуск %d, простоев %d; отклонено строк: %d",
             len(result.records), len(result.downtimes), len(result.rejected))
    return 0


def cmd_export(args, settings):
    conn = db.connect(settings)
    try:
        records, downtimes, equipment = db.load_for_report(conn)
        rejected = db.load_rejected(conn)
    finally:
        conn.close()
    rows = report.aggregate(records, downtimes, equipment, report.GROUPINGS[args.by])
    log.info("из базы прочитано записей: %d, простоев: %d", len(records), len(downtimes))
    write_outputs(rows, rejected, Path(settings.exchange_dir))
    return 0


def cmd_sync(args, settings):
    """Одна команда для 1С: загрузить выгрузку из 1С в базу и построить отчёт."""
    args.file = args.file or str(Path(settings.exchange_dir) / "from_1c.xlsx")
    code = cmd_import(args, settings)
    if code != 0:
        return code
    return cmd_export(args, settings)


def build_parser():
    p = argparse.ArgumentParser(prog="app.main", description="Сервис расчёта OEE")
    sub = p.add_subparsers(dest="command", required=True)
    for name, helptext in (("calc", "проверить файл и рассчитать OEE (без базы)"),
                           ("import", "записать данные из файла в базу"),
                           ("export", "рассчитать OEE по базе и выгрузить CSV"),
                           ("sync", "import файла из 1С и сразу export")):
        sp = sub.add_parser(name, help=helptext)
        if name != "export":
            sp.add_argument("--file", help="входной xlsx (по умолчанию exchange/input_oee.xlsx)")
        if name != "import":
            sp.add_argument("--by", choices=sorted(report.GROUPINGS), default="detail",
                            help="группировка отчёта: detail, shift, equipment, date")
    sub.add_parser("init", help="создать таблицы в базе")
    return p


COMMANDS = {"calc": cmd_calc, "init": cmd_init, "import": cmd_import, "export": cmd_export, "sync": cmd_sync}


def main(argv=None):
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    args = build_parser().parse_args(argv)
    try:
        return COMMANDS[args.command](args, Settings.from_env())
    except db.DbError as exc:
        log.error("%s", exc)
        return 2


if __name__ == "__main__":
    sys.exit(main())
