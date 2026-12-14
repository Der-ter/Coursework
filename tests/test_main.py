from unittest.mock import patch

from app import main
from app.config import Settings


def test_sync_parser_accepts_file_and_by():
    args = main.build_parser().parse_args(["sync", "--by", "shift"])
    assert args.command == "sync" and args.by == "shift" and args.file is None


def test_sync_uses_1c_file_by_default_and_runs_import_then_export():
    args = main.build_parser().parse_args(["sync"])
    calls = []
    with patch.object(main, "cmd_import", lambda a, s: calls.append(("import", a.file)) or 0), \
            patch.object(main, "cmd_export", lambda a, s: calls.append(("export", None)) or 0):
        assert main.cmd_sync(args, Settings()) == 0
    assert calls[0][0] == "import" and calls[0][1].endswith("from_1c.xlsx")
    assert calls[1][0] == "export"


def test_sync_skips_export_if_import_failed():
    args = main.build_parser().parse_args(["sync"])
    calls = []
    with patch.object(main, "cmd_import", lambda a, s: 2), \
            patch.object(main, "cmd_export", lambda a, s: calls.append("export") or 0):
        assert main.cmd_sync(args, Settings()) == 2
    assert calls == []


def test_calc_with_missing_file_returns_error_code(tmp_path):
    args = main.build_parser().parse_args(["calc", "--file", str(tmp_path / "нет.xlsx")])
    assert main.cmd_calc(args, Settings(exchange_dir=str(tmp_path))) == 2
