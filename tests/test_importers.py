from datetime import date

import pytest

from app.importers import decode, parse, parse_ec, parse_pos, to_int

POS_HEADER = "伝票番号,行番号,店舗,日時,商品名,数量,単価\n"
EC_HEADER = "order_id,ordered_at,sku,item_name,qty,price\n"


def test_文字コードを自動で判別する():
    text = "伝票番号\n"
    assert decode(text.encode("cp932")) == text
    assert decode(("﻿" + text).encode("utf-8")) == text


@pytest.mark.parametrize(
    "raw,expected", [("1,980", 1980), ("１９８０", 1980), ("¥1980", 1980), (" 12 ", 12), ("-1", -1)]
)
def test_数値の表記ゆれを吸収する(raw, expected):
    assert to_int(raw, "単価") == expected


def test_POSの行を共通の形に変換する():
    r = parse_pos(POS_HEADER + 'P1,1,渋谷店,2026/12/01 10:15,カフェラテ,2,"1,200"\n')
    assert r.errors == []
    row = r.rows[0]
    assert (row.store, row.sold_on, row.quantity, row.amount) == ("渋谷店", date(2026, 12, 1), 2, 2400)


def test_POSの不正な行は取り込まずに行番号と理由を返す():
    r = parse_pos(
        POS_HEADER
        + "P1,1,渋谷店,2026/12/01 10:15,カフェラテ,1,500\n"
        + "P2,1,渋谷店,2026/13/01 10:15,カフェラテ,1,500\n"
        + "P3,1,渋谷店,2026/12/01 10:15,カフェラテ,abc,500\n"
    )
    assert len(r.rows) == 1
    assert [(e.row, e.message[:2]) for e in r.errors] == [(3, "日時"), (4, "数量")]


def test_返品はマイナスの数量として受け入れる():
    r = parse_pos(POS_HEADER + "P1,1,渋谷店,2026/12/01,マグカップ,-1,1980\n")
    assert r.rows[0].amount == -1980


def test_必要な列がなければファイルごとエラーにする():
    with pytest.raises(ValueError, match="必要な列"):
        parse_pos("伝票番号,店舗\nP1,渋谷店\n")


def test_ECは送料の行を飛ばし行番号を振る():
    r = parse_ec(
        EC_HEADER
        + "EC-1,2026-12-01T10:00:00+09:00,SKU001,豆,1,1480\n"
        + "EC-1,2026-12-01T10:00:00+09:00,SKU002,ドリップ,2,980\n"
        + "EC-1,2026-12-01T10:00:00+09:00,SHIPPING,送料,1,550\n"
    )
    assert r.skipped == 1
    assert [(x.line_no, x.amount) for x in r.rows] == [(1, 1480), (2, 1960)]
    assert r.rows[0].store == "ECサイト"


def test_サンプルデータを読み込める(pos_bytes, ec_bytes):
    pos = parse("pos", pos_bytes)
    assert len(pos.rows) > 50
    assert len(pos.errors) == 1  # 2026/13/07 の行だけがエラー
    ec = parse("ec", ec_bytes)
    assert ec.errors == []
    assert ec.skipped == 15  # 送料の行


def test_未対応のsourceはエラー():
    with pytest.raises(ValueError, match="source"):
        parse("amazon", b"")
