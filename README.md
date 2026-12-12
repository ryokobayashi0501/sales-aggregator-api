# 売上データ集計API（Python / FastAPI）

店舗のPOSレジとECサイトから出てくる**形式がばらばらな売上CSV**を取り込み、共通の形にそろえてデータベースに貯め、**日別・店舗別・商品別に集計してAPI・CSV・Googleスプレッドシートで提供する**ツールです。

> ポートフォリオ用に「想定案件」として制作したものです。店舗名・商品・金額はすべて架空のダミーデータです。

[![CI](https://github.com/ryokobayashi0501/sales-aggregator-api/actions/workflows/ci.yml/badge.svg)](https://github.com/ryokobayashi0501/sales-aggregator-api/actions/workflows/ci.yml)

## 想定した課題

| | 内容 |
|---|---|
| 依頼者 | 実店舗2つとECサイトを運営するカフェ（架空） |
| 困りごと | 毎週、レジとECの管理画面からCSVを出し、Excelに手で貼り合わせて集計している |
| 面倒な点 | レジは Shift_JIS・日本語の列名、ECは UTF-8・英語の列名で形式が違う。ECのCSVには送料の行が混ざる。同じファイルを2回貼って数字が倍になる事故がある |

## できること

1. **CSVの取り込み**（API `POST /imports` か、フォルダを丸ごと取り込むバッチ）
   - 文字コード（UTF-8 / Shift_JIS）を自動で判別
   - 列名・日時の形式の違いを吸収して、共通の「売上明細」に変換
   - `1,980`・`１９８０`・`¥1980` のような数値の表記ゆれを吸収
   - ECの送料の行は集計対象から外す。レジの返品（マイナスの数量）はそのまま受け入れる
   - **同じファイルを何度取り込んでも二重にならない**（取り込み元・伝票番号・行番号で一意）
   - おかしな行は取り込まずに「何行目が・なぜダメか」を返す。ほかの行は取り込む
2. **集計API**：日別 / 店舗別（構成比つき）/ 商品別ランキング。期間・店舗で絞り込み、`format=csv` でExcel用のCSV（BOM付き）も出せる
3. **Googleスプレッドシートへの書き出し**：月ごとに「日別・店舗別・商品TOP10」のシートを自動で作り直す
4. **APIキー認証**（環境変数 `API_KEY` を設定したときだけ有効）

## 構成

```mermaid
flowchart LR
  POS[店舗レジのCSV<br/>Shift_JIS] --> IN
  EC[ECサイトのCSV<br/>UTF-8・送料行あり] --> IN
  IN[取り込み<br/>API / バッチ] -->|検証・正規化・重複排除| DB[(PostgreSQL<br/>開発時は SQLite)]
  DB --> API[集計API<br/>FastAPI]
  API -->|JSON / CSV| U[社内ツール・Excel]
  DB --> SH[書き出しバッチ] -->|gspread| GS[Googleスプレッドシート]
```

## 使ってみる

### ローカル（Python 3.11以上）

```bash
pip install -r requirements-dev.txt
uvicorn app.main:app --reload
# → http://localhost:8000/docs で API ドキュメント（Swagger UI）が開く
```

### Docker（PostgreSQL つき）

```bash
docker compose up --build
```

### APIの例

```bash
# レジのCSVを取り込む
curl -F source=pos -F file=@sample-data/pos_2026-12-week1.csv localhost:8000/imports
# → {"inserted":101,"duplicated":0,"skipped":0,
#    "errors":[{"row":103,"message":"日時の形式が不正です: 2026/13/07 19:00"}]}

# ECのCSVを取り込む（送料の15行は対象外として飛ばす）
curl -F source=ec -F file=@sample-data/ec_2026-12-week1.csv localhost:8000/imports
# → {"inserted":22,"duplicated":0,"skipped":15,"errors":[]}

# 店舗別の売上と構成比
curl localhost:8000/reports/stores
# → [{"store":"渋谷店（架空）","quantity":120,"amount":122720,"share":43.9},
#    {"store":"横浜店（架空）","quantity":87,"amount":104040,"share":37.2},
#    {"store":"ECサイト","quantity":32,"amount":52860,"share":18.9}]

# 期間を絞った日別の売上を、Excel用のCSVで
curl -o daily.csv "localhost:8000/reports/daily?date_from=2026-12-01&date_to=2026-12-07&format=csv"
```

### バッチ（定期実行用）

```bash
# data/inbox に置いたCSV（pos_*.csv / ec_*.csv）をまとめて取り込み、done/ へ移す
python -m app.cli import-dir data/inbox
# 2026-12-12 12:59:41 INFO pos_2026-12-week1.csv: 追加 101 / 重複 0 / 対象外 0 / エラー 1
# 2026-12-12 12:59:41 WARNING   pos_2026-12-week1.csv 103行目: 日時の形式が不正です: 2026/13/07 19:00

# 12月の集計を Google スプレッドシートに書き出す
export GOOGLE_APPLICATION_CREDENTIALS=/path/to/service-account.json
python -m app.cli export-sheets --spreadsheet-id <ID> --month 2026-12
```

スプレッドシートへの書き出しの準備は [docs/operations.md](docs/operations.md) にまとめています。

## 品質面で工夫したこと

| 観点 | 実装 |
|---|---|
| 二重取り込みの防止 | 取り込み元・伝票番号・行番号の一意制約と、取り込み前の重複チェック。何度実行しても結果が同じ |
| 部分的な失敗 | 不正な行だけを除外して行番号と理由を返す。バッチでは失敗したファイルを `failed/` に移して残りを続ける |
| 本番と同じDBでテスト | テストはSQLiteに加えて、CIで PostgreSQL のサービスコンテナでも実行 |
| 秘密情報 | APIキー・DB接続先・Googleの鍵ファイルは環境変数で渡し、`.gitignore` で鍵ファイルを除外 |
| 外部サービスのテスト | Googleスプレッドシートは偽物のクライアントに差し替えてテスト（本物のAPIを呼ばない） |
| エラーの握りつぶし防止 | シートがない場合だけ作成し、認証エラーなどはそのまま失敗させる |
| コンテナ | root 以外のユーザーで実行。DBのヘルスチェック後にAPIを起動 |
| CI | GitHub Actions で ruff（静的解析）・pytest（Python 3.11〜3.13）・PostgreSQL・Dockerビルドを実行 |

## テスト

```bash
pytest -q                     # 28件（SQLite）
TEST_DATABASE_URL=postgresql+psycopg://user:pass@localhost:5432/sales pytest -q   # PostgreSQL
ruff check .
```

## ファイル構成

```
app/
  main.py          FastAPI アプリ・APIキー認証
  db.py            DB接続（DATABASE_URL で SQLite / PostgreSQL を切り替え）
  models.py        売上明細テーブル（一意制約で二重取り込みを防止）
  importers.py     CSVの読み込み・文字コード判別・正規化・行ごとの検証
  services.py      取り込み（重複排除）と集計
  routers/         取り込み・集計の API
  sheets.py        Googleスプレッドシートへの書き出し
  cli.py           フォルダ取り込み・シート書き出しのバッチ
tests/             pytest（28件）
sample-data/       ダミーの売上CSV（レジ：Shift_JIS、EC：UTF-8）
docs/operations.md 運用手順書
```

## 使用技術

Python 3.11+ ／ FastAPI ／ SQLAlchemy 2.0 ／ Pydantic v2 ／ PostgreSQL ／ gspread ／ pytest ／ ruff ／ Docker ／ GitHub Actions

## ライセンス

MIT
