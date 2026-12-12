from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db import get_session
from app.services import import_csv

router = APIRouter(prefix="/imports", tags=["取り込み"])

MAX_BYTES = 10 * 1024 * 1024  # 10MB


class RowErrorOut(BaseModel):
    row: int
    message: str


class ImportOut(BaseModel):
    inserted: int
    duplicated: int
    skipped: int
    errors: list[RowErrorOut]


@router.post("", response_model=ImportOut, summary="売上CSVを取り込む")
async def upload_csv(
    source: Literal["pos", "ec"] = Form(..., description="pos=店舗レジ（Shift_JIS）/ ec=ECサイト（UTF-8）"),
    file: UploadFile = File(...),
    session: Session = Depends(get_session),
):
    data = await file.read()
    if len(data) > MAX_BYTES:
        raise HTTPException(status_code=413, detail="ファイルが大きすぎます（10MBまで）")
    try:
        summary = import_csv(session, source, data)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from None
    return summary.__dict__
