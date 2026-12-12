import shutil

from app import cli
from app.services import store_report
from app.sheets import WorksheetNotFound, to_values, write_report


class FakeWorksheet:
    def __init__(self):
        self.cells = {}
        self.cleared = False

    def clear(self):
        self.cleared = True
        self.cells = {}

    def update(self, values, start):
        self.cells[start] = values


class FakeBook:
    def __init__(self, existing=()):
        self.sheets = {t: FakeWorksheet() for t in existing}

    def worksheet(self, title):
        if title not in self.sheets:
            raise WorksheetNotFound(title)
        return self.sheets[title]

    def add_worksheet(self, title, rows, cols):
        self.sheets[title] = FakeWorksheet()
        return self.sheets[title]


class FakeClient:
    def __init__(self, book):
        self.book = book

    def open_by_key(self, key):
        return self.book


def test_inboxのCSVを取り込み処理済みフォルダへ移す(tmp_path, session_factory, pos_bytes, ec_bytes):
    (tmp_path / "pos_week1.csv").write_bytes(pos_bytes)
    (tmp_path / "ec_week1.csv").write_bytes(ec_bytes)
    (tmp_path / "unknown.csv").write_text("x")
    (tmp_path / "pos_broken.csv").write_bytes(b"\xff\xfe\x00broken")

    failures = cli.import_dir(tmp_path)

    assert failures == 1
    assert sorted(p.name for p in (tmp_path / "done").iterdir()) == ["ec_week1.csv", "pos_week1.csv"]
    assert [p.name for p in (tmp_path / "failed").iterdir()] == ["pos_broken.csv"]
    assert (tmp_path / "unknown.csv").exists()  # 判別できないファイルは触らない
    with session_factory() as s:
        assert len(store_report(s)) == 3


def test_2回目の実行で同じファイルを置いても重複しない(tmp_path, session_factory, pos_bytes):
    (tmp_path / "pos_a.csv").write_bytes(pos_bytes)
    cli.import_dir(tmp_path)
    shutil.copy(tmp_path / "done" / "pos_a.csv", tmp_path / "pos_a_again.csv")
    cli.import_dir(tmp_path)
    with session_factory() as s:
        totals = {r["store"]: r["amount"] for r in store_report(s)}
    (tmp_path / "pos_b.csv").write_bytes(pos_bytes)
    cli.import_dir(tmp_path)
    with session_factory() as s:
        assert {r["store"]: r["amount"] for r in store_report(s)} == totals


def test_month_range():
    assert [d.isoformat() for d in cli.month_range("2026-02")] == ["2026-02-01", "2026-02-28"]


def test_シート用の配列に日本語の見出しを付ける():
    values = to_values([{"store": "渋谷店", "amount": 1000, "share": 100.0}])
    assert values == [["店舗", "売上（円）", "構成比（%）"], ["渋谷店", 1000, 100.0]]
    assert to_values([]) == [["データがありません"]]


def test_既存のシートは消してから書き直す():
    book = FakeBook(existing=["12月 店舗別"])
    n = write_report(FakeClient(book), "id", "12月 店舗別", [{"store": "A", "amount": 1}, {"store": "B", "amount": 2}])
    ws = book.sheets["12月 店舗別"]
    assert n == 2 and ws.cleared
    assert ws.cells["A1"][0] == ["店舗", "売上（円）"]
    assert ws.cells["D1"][0][0].startswith("最終更新")


def test_シートがなければ作る():
    book = FakeBook()
    write_report(FakeClient(book), "id", "新しいシート", [{"date": "2026-12-01", "amount": 1}])
    assert "新しいシート" in book.sheets
