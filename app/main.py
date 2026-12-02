"""Точка входа: команды приложения.

Сейчас работает команда calc (файл -> проверка -> расчёт -> отчёт).
Команды для базы данных (init, import, export) появятся после схемы PostgreSQL.
"""
import argparse
import logging
import sys
from datetime import datetime
from pathlib import Path

from . import pipeline, report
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


def cmd_calc(args, settings):
    exchange = Path(settings.exchange_dir)
    src = Path(args.file) if args.file else exchange / "input_oee.xlsx"
    try:
        result = pipeline.process(src, datetime.now())
    except (FileNotFoundError, ValueError) as exc:
        log.error("%s", exc)
        return 2
    rows = pipeline.build_report(result, args.by)
    log.info("принято записей: %d, простоев: %d, отклонено строк: %d",
             len(result.records), len(result.downtimes), len(result.rejected))
    print_report(rows)
    report.write_report_csv(rows, exchange / "oee_report_for_1c.csv")
    report.write_rejected_csv(result.rejected, exchange / "out" / "rejected_for_1c.csv")
    log.info("отчёт: %s", exchange / "oee_report_for_1c.csv")
    log.info("отклонённые: %s", exchange / "out" / "rejected_for_1c.csv")
    return 0


def build_parser():
    p = argparse.ArgumentParser(prog="app.main", description="Сервис расчёта OEE")
    sub = p.add_subparsers(dest="command", required=True)
    calc = sub.add_parser("calc", help="проверить файл и рассчитать OEE")
    calc.add_argument("--file", help="входной xlsx (по умолчанию exchange/input_oee.xlsx)")
    calc.add_argument("--by", choices=sorted(report.GROUPINGS), default="detail",
                      help="группировка отчёта: detail, shift, equipment, date")
    return p


def main(argv=None):
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    args = build_parser().parse_args(argv)
    settings = Settings.from_env()
    if args.command == "calc":
        return cmd_calc(args, settings)
    return 1


if __name__ == "__main__":
    sys.exit(main())
