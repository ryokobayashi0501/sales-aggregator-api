import csv
import io
from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.db import get_session
from app.services import daily_report, product_report, store_report

router = APIRouter(prefix="/reports", tags=["集計"])

Format = Literal["json", "csv"]


def _check_range(date_from: date | None, date_to: date | None) -> None:
    if date_from and date_to and date_from > date_to:
        raise HTTPException(status_code=422, detail="date_from は date_to 以前の日付にしてください")


def _respond(rows: list[dict], fmt: Format, filename: str):
    if fmt == "json":
        return rows
    buf = io.StringIO()
    if rows:
        writer = csv.DictWriter(buf, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    # Excel でそのまま開けるよう BOM 付き UTF-8 にする
    return Response(
        content=("﻿" + buf.getvalue()).encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/daily", summary="日別の売上")
def get_daily(
    date_from: date | None = None,
    date_to: date | None = None,
    store: str | None = None,
    format: Format = "json",
    session: Session = Depends(get_session),
):
    _check_range(date_from, date_to)
    return _respond(daily_report(session, date_from, date_to, store), format, "daily.csv")


@router.get("/stores", summary="店舗別の売上と構成比")
def get_stores(
    date_from: date | None = None,
    date_to: date | None = None,
    format: Format = "json",
    session: Session = Depends(get_session),
):
    _check_range(date_from, date_to)
    return _respond(store_report(session, date_from, date_to), format, "stores.csv")


@router.get("/products", summary="商品別の売上ランキング")
def get_products(
    date_from: date | None = None,
    date_to: date | None = None,
    store: str | None = None,
    limit: int = Query(10, ge=1, le=100),
    format: Format = "json",
    session: Session = Depends(get_session),
):
    _check_range(date_from, date_to)
    return _respond(product_report(session, date_from, date_to, store, limit), format, "products.csv")
