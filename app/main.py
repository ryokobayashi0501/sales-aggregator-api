"""売上データ集計API

起動：uvicorn app.main:app --reload
APIドキュメント：http://localhost:8000/docs
"""

import os
import secrets
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Security
from fastapi.security import APIKeyHeader

from app.db import init_db
from app.routers import imports, reports

api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


def require_api_key(key: str | None = Security(api_key_header)) -> None:
    """環境変数 API_KEY が設定されていれば、ヘッダー X-API-Key で認証する"""
    expected = os.getenv("API_KEY")
    if expected and not (key and secrets.compare_digest(key, expected)):
        raise HTTPException(status_code=401, detail="APIキーが正しくありません")


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="売上データ集計API",
    description="店舗レジとECサイトのばらばらな売上CSVを取り込み、日別・店舗別・商品別に集計します。",
    version="1.0.0",
    lifespan=lifespan,
)

protected = [Depends(require_api_key)]
app.include_router(imports.router, dependencies=protected)
app.include_router(reports.router, dependencies=protected)


@app.get("/health", tags=["死活監視"])
def health():
    return {"status": "ok"}
