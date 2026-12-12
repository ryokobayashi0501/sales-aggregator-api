"""集計結果を Google スプレッドシートに書き出す

サービスアカウント（JSONの鍵ファイル）で認証し、指定したシートを上書きする。
鍵ファイルのパスは環境変数 GOOGLE_APPLICATION_CREDENTIALS で渡す（リポジトリには入れない）。
スプレッドシート側で、サービスアカウントのメールアドレスに「編集者」の共有が必要。
"""

import os
from datetime import datetime
from zoneinfo import ZoneInfo

try:
    from gspread.exceptions import WorksheetNotFound
except ImportError:  # gspread を入れていない環境（集計APIだけ使う場合）

    class WorksheetNotFound(Exception):
        pass


HEADERS_JA = {
    "date": "日付",
    "store": "店舗",
    "product": "商品",
    "rank": "順位",
    "quantity": "数量",
    "amount": "売上（円）",
    "orders": "注文数",
    "share": "構成比（%）",
}


def to_values(rows: list[dict]) -> list[list]:
    """dict の一覧を、見出し付きの2次元配列（シートにそのまま書ける形）にする"""
    if not rows:
        return [["データがありません"]]
    keys = list(rows[0])
    return [[HEADERS_JA.get(k, k) for k in keys]] + [[r[k] for k in keys] for r in rows]


def write_report(client, spreadsheet_id: str, worksheet_title: str, rows: list[dict]) -> int:
    """シートを作り直して書き込み、最終更新時刻をメモとして残す。書き込んだ行数を返す"""
    book = client.open_by_key(spreadsheet_id)
    values = to_values(rows)
    try:
        ws = book.worksheet(worksheet_title)
        ws.clear()
    except WorksheetNotFound:  # シートがなければ作る（認証エラーなどは握りつぶさない）
        ws = book.add_worksheet(title=worksheet_title, rows=max(len(values) + 10, 100), cols=len(values[0]) + 2)
    ws.update(values, "A1")
    stamp = datetime.now(ZoneInfo("Asia/Tokyo")).strftime("%Y-%m-%d %H:%M")
    ws.update([[f"最終更新 {stamp}"]], f"{chr(ord('A') + len(values[0]) + 1)}1")
    return len(values) - 1


def make_client():
    import gspread  # Sheets を使うときだけ読み込む

    path = os.getenv("GOOGLE_APPLICATION_CREDENTIALS")
    if not path:
        raise RuntimeError("環境変数 GOOGLE_APPLICATION_CREDENTIALS にサービスアカウントの鍵ファイルを指定してください")
    return gspread.service_account(filename=path)
