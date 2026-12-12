"""取り込みと集計の処理（APIとCLIの両方から使う）"""

from dataclasses import dataclass
from datetime import date

from sqlalchemy import func, select, tuple_
from sqlalchemy.orm import Session

from app.importers import ParseResult, parse
from app.models import Sale


@dataclass
class ImportSummary:
    inserted: int
    duplicated: int
    skipped: int
    errors: list[dict]


def import_csv(session: Session, source: str, data: bytes) -> ImportSummary:
    """CSV を取り込む。すでに取り込み済みの明細は飛ばす（何度実行しても結果が同じになる）"""
    result: ParseResult = parse(source, data)

    # ファイルの中で同じ明細が重複している場合は1つにまとめる
    unique = {row.key: row for row in result.rows}
    keys = list(unique)

    existing: set[tuple] = set()
    for start in range(0, len(keys), 500):  # IN 句が長くなりすぎないよう分割する
        chunk = keys[start : start + 500]
        stmt = select(Sale.source, Sale.order_id, Sale.line_no).where(
            tuple_(Sale.source, Sale.order_id, Sale.line_no).in_(chunk)
        )
        existing.update(tuple(r) for r in session.execute(stmt))

    new_rows = [row for key, row in unique.items() if key not in existing]
    session.add_all(
        Sale(
            source=r.source,
            order_id=r.order_id,
            line_no=r.line_no,
            store=r.store,
            sold_on=r.sold_on,
            product=r.product,
            quantity=r.quantity,
            unit_price=r.unit_price,
            amount=r.amount,
        )
        for r in new_rows
    )
    session.commit()

    return ImportSummary(
        inserted=len(new_rows),
        duplicated=len(result.rows) - len(new_rows),
        skipped=result.skipped,
        errors=[{"row": e.row, "message": e.message} for e in result.errors],
    )


def _filtered(stmt, date_from: date | None, date_to: date | None, store: str | None):
    if date_from:
        stmt = stmt.where(Sale.sold_on >= date_from)
    if date_to:
        stmt = stmt.where(Sale.sold_on <= date_to)
    if store:
        stmt = stmt.where(Sale.store == store)
    return stmt


def daily_report(session: Session, date_from=None, date_to=None, store=None) -> list[dict]:
    stmt = (
        select(
            Sale.sold_on,
            func.sum(Sale.quantity),
            func.sum(Sale.amount),
            func.count(func.distinct(Sale.order_id)),
        )
        .group_by(Sale.sold_on)
        .order_by(Sale.sold_on)
    )
    stmt = _filtered(stmt, date_from, date_to, store)
    return [
        {"date": d.isoformat(), "quantity": int(q), "amount": int(a), "orders": int(o)}
        for d, q, a, o in session.execute(stmt)
    ]


def store_report(session: Session, date_from=None, date_to=None) -> list[dict]:
    stmt = select(Sale.store, func.sum(Sale.quantity), func.sum(Sale.amount)).group_by(Sale.store)
    stmt = _filtered(stmt, date_from, date_to, None).order_by(func.sum(Sale.amount).desc())
    rows = list(session.execute(stmt))
    total = sum(int(a) for _, _, a in rows) or 1
    return [
        {"store": s, "quantity": int(q), "amount": int(a), "share": round(int(a) / total * 100, 1)} for s, q, a in rows
    ]


def product_report(session: Session, date_from=None, date_to=None, store=None, limit: int = 10) -> list[dict]:
    stmt = select(Sale.product, func.sum(Sale.quantity), func.sum(Sale.amount)).group_by(Sale.product)
    stmt = _filtered(stmt, date_from, date_to, store).order_by(func.sum(Sale.amount).desc()).limit(limit)
    return [
        {"rank": i, "product": p, "quantity": int(q), "amount": int(a)}
        for i, (p, q, a) in enumerate(session.execute(stmt), start=1)
    ]
