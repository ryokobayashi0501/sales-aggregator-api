"""CSV の取り込み（形式の違いを吸収して、共通の売上明細に変換する）

現場でよくある「ばらばらのCSV」を想定している。
- 店舗のPOSレジ：Shift_JIS、日本語の列名、「2026/12/01 10:15」形式の日時
- ECサイト：UTF-8（BOM付き）、英語の列名、ISO形式の日時、送料の行が混ざる

1行ずつ検証し、問題のある行は取り込まずに「何行目が・なぜダメか」を返す。
"""

import csv
import io
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime


@dataclass
class ParsedRow:
    source: str
    order_id: str
    line_no: int
    store: str
    sold_on: date
    product: str
    quantity: int
    unit_price: int

    @property
    def amount(self) -> int:
        return self.quantity * self.unit_price

    @property
    def key(self) -> tuple[str, str, int]:
        return (self.source, self.order_id, self.line_no)


@dataclass
class RowError:
    row: int  # CSV上の行番号（見出しを1行目として数える）
    message: str


@dataclass
class ParseResult:
    rows: list[ParsedRow] = field(default_factory=list)
    errors: list[RowError] = field(default_factory=list)
    skipped: int = 0  # 送料など、売上明細ではないので意図的に飛ばした行


def decode(data: bytes) -> str:
    """UTF-8（BOM付きも可）を試し、だめなら Shift_JIS（cp932）として読む"""
    for enc in ("utf-8-sig", "cp932"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    raise ValueError("文字コードを判別できません（UTF-8 か Shift_JIS で保存してください）")


def to_int(value: str, label: str) -> int:
    """「1,980」「１９８０」「¥1980」のような表記ゆれを整数にする"""
    s = unicodedata.normalize("NFKC", str(value or "")).strip().replace(",", "").replace("¥", "").replace("円", "")
    if s == "":
        raise ValueError(f"{label}が空です")
    try:
        return int(s)
    except ValueError:
        raise ValueError(f"{label}が数値ではありません: {value}") from None


def to_date(value: str, formats: tuple[str, ...], label: str) -> date:
    s = unicodedata.normalize("NFKC", str(value or "")).strip()
    for fmt in formats:
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(s).date()
    except ValueError:
        raise ValueError(f"{label}の形式が不正です: {value}") from None


def _require_columns(reader: csv.DictReader, required: list[str]) -> None:
    missing = [c for c in required if c not in (reader.fieldnames or [])]
    if missing:
        raise ValueError("必要な列がありません: " + ", ".join(missing))


def parse_pos(text: str) -> ParseResult:
    reader = csv.DictReader(io.StringIO(text))
    _require_columns(reader, ["伝票番号", "行番号", "店舗", "日時", "商品名", "数量", "単価"])
    result = ParseResult()
    for i, r in enumerate(reader, start=2):
        try:
            qty = to_int(r["数量"], "数量")
            if qty == 0:
                raise ValueError("数量が0です")
            result.rows.append(
                ParsedRow(
                    source="pos",
                    order_id=r["伝票番号"].strip(),
                    line_no=to_int(r["行番号"], "行番号"),
                    store=r["店舗"].strip(),
                    sold_on=to_date(r["日時"], ("%Y/%m/%d %H:%M", "%Y/%m/%d"), "日時"),
                    product=r["商品名"].strip(),
                    quantity=qty,  # 返品はマイナスの数量で入ってくるのでそのまま受け入れる
                    unit_price=to_int(r["単価"], "単価"),
                )
            )
        except ValueError as e:
            result.errors.append(RowError(row=i, message=str(e)))
    return result


def parse_ec(text: str, store_name: str = "ECサイト") -> ParseResult:
    reader = csv.DictReader(io.StringIO(text))
    _require_columns(reader, ["order_id", "ordered_at", "sku", "item_name", "qty", "price"])
    result = ParseResult()
    line_counter: dict[str, int] = {}
    for i, r in enumerate(reader, start=2):
        if (r.get("sku") or "").strip().upper() == "SHIPPING":
            result.skipped += 1  # 送料は売上明細として集計しない
            continue
        try:
            order_id = r["order_id"].strip()
            if not order_id:
                raise ValueError("order_id が空です")
            line_counter[order_id] = line_counter.get(order_id, 0) + 1
            qty = to_int(r["qty"], "qty")
            if qty <= 0:
                raise ValueError("qty は1以上にしてください")
            result.rows.append(
                ParsedRow(
                    source="ec",
                    order_id=order_id,
                    line_no=line_counter[order_id],
                    store=store_name,
                    sold_on=to_date(r["ordered_at"], (), "ordered_at"),
                    product=r["item_name"].strip(),
                    quantity=qty,
                    unit_price=to_int(r["price"], "price"),
                )
            )
        except ValueError as e:
            result.errors.append(RowError(row=i, message=str(e)))
    return result


PARSERS = {"pos": parse_pos, "ec": parse_ec}


def parse(source: str, data: bytes) -> ParseResult:
    if source not in PARSERS:
        raise ValueError(f"source は {', '.join(PARSERS)} のいずれかを指定してください")
    return PARSERS[source](decode(data))
