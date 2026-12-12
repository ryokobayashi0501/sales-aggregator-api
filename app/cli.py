"""バッチ処理用のコマンド（cron やタスクスケジューラから定期実行する想定）

  # inbox フォルダのCSVをまとめて取り込み、終わったファイルを done/ へ移す
  python -m app.cli import-dir data/inbox

  # 今月の集計を Google スプレッドシートに書き出す
  python -m app.cli export-sheets --spreadsheet-id XXXX --month 2026-12

ファイル名の先頭（pos_ / ec_）で取り込み元を判別する。
"""

import argparse
import calendar
import logging
import shutil
import sys
from datetime import date
from pathlib import Path

from app import db
from app.services import daily_report, import_csv, product_report, store_report

log = logging.getLogger("sales")


def detect_source(path: Path) -> str | None:
    name = path.name.lower()
    for source in ("pos", "ec"):
        if name.startswith(source + "_"):
            return source
    return None


def import_dir(inbox: Path) -> int:
    """取り込みに失敗したファイルは failed/ に移し、残りの処理は続ける。失敗件数を返す"""
    done, failed = inbox / "done", inbox / "failed"
    done.mkdir(exist_ok=True)
    failed.mkdir(exist_ok=True)
    failures = 0
    with db.SessionLocal() as session:
        for path in sorted(inbox.glob("*.csv")):
            source = detect_source(path)
            if not source:
                log.warning("取り込み元を判別できないため飛ばしました: %s", path.name)
                log.warning("  ファイル名を pos_ か ec_ で始めてください")
                continue
            try:
                s = import_csv(session, source, path.read_bytes())
            except Exception as e:
                session.rollback()
                failures += 1
                log.error("取り込み失敗: %s（%s）", path.name, e)
                shutil.move(path, failed / path.name)
                continue
            log.info(
                "%s: 追加 %d / 重複 %d / 対象外 %d / エラー %d",
                path.name,
                s.inserted,
                s.duplicated,
                s.skipped,
                len(s.errors),
            )
            for err in s.errors:
                log.warning("  %s %d行目: %s", path.name, err["row"], err["message"])
            shutil.move(path, done / path.name)
    return failures


def month_range(month: str) -> tuple[date, date]:
    y, m = (int(x) for x in month.split("-"))
    return date(y, m, 1), date(y, m, calendar.monthrange(y, m)[1])


def export_sheets(spreadsheet_id: str, month: str) -> None:
    from app.sheets import make_client, write_report

    date_from, date_to = month_range(month)
    client = make_client()
    with db.SessionLocal() as session:
        reports = {
            f"{month} 日別": daily_report(session, date_from, date_to),
            f"{month} 店舗別": store_report(session, date_from, date_to),
            f"{month} 商品TOP10": product_report(session, date_from, date_to),
        }
    for title, rows in reports.items():
        n = write_report(client, spreadsheet_id, title, rows)
        log.info("シート「%s」に %d 行を書き出しました", title, n)


def main(argv=None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description="売上データの取り込み・書き出し")
    sub = parser.add_subparsers(dest="command", required=True)
    p_imp = sub.add_parser("import-dir", help="フォルダ内のCSVをまとめて取り込む")
    p_imp.add_argument("inbox", type=Path)
    p_exp = sub.add_parser("export-sheets", help="集計を Google スプレッドシートに書き出す")
    p_exp.add_argument("--spreadsheet-id", required=True)
    p_exp.add_argument("--month", required=True, help="YYYY-MM")
    args = parser.parse_args(argv)

    db.init_db()
    if args.command == "import-dir":
        return 1 if import_dir(args.inbox) else 0
    export_sheets(args.spreadsheet_id, args.month)
    return 0


if __name__ == "__main__":
    sys.exit(main())
