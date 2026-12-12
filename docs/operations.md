# 運用手順書

## 1. 毎週の流れ

| 手順 | 操作 |
|---|---|
| 1 | レジの管理画面から売上CSVを出力し、`pos_` で始まる名前で `data/inbox` に置く |
| 2 | ECサイトの管理画面から注文CSVを出力し、`ec_` で始まる名前で `data/inbox` に置く |
| 3 | `python -m app.cli import-dir data/inbox` を実行（または定期実行に任せる） |
| 4 | ログに `エラー` があれば、その行を元のCSVで確認して直し、もう一度 inbox に置く（取り込み済みの行は二重にならない） |
| 5 | 月初に `python -m app.cli export-sheets --spreadsheet-id <ID> --month YYYY-MM` で前月分をシートに書き出す |

### 定期実行の例（Linux の cron）

```
# 毎朝6時に取り込み、毎月1日の7時に前月分をシートへ
0 6 * * * cd /opt/sales && python -m app.cli import-dir data/inbox >> logs/import.log 2>&1
0 7 1 * * cd /opt/sales && python -m app.cli export-sheets --spreadsheet-id <ID> --month $(date -d 'last month' +\%Y-\%m) >> logs/export.log 2>&1
```

## 2. Google スプレッドシートへの書き出しの準備

1. Google Cloud でプロジェクトを作り、Google Sheets API と Google Drive API を有効にする
2. サービスアカウントを作り、JSON の鍵を発行する（**リポジトリには入れない**）
3. 書き出し先のスプレッドシートを、サービスアカウントのメールアドレスに「編集者」で共有する
4. 環境変数 `GOOGLE_APPLICATION_CREDENTIALS` に鍵ファイルのパスを入れる

## 3. 障害対応表

| 症状・メッセージ | 原因 | 対応 |
|---|---|---|
| 必要な列がありません | 管理画面の出力設定が変わった、または別のCSVを置いた | 列名を確認する。仕様が変わった場合は `importers.py` の列の対応を修正 |
| 文字コードを判別できません | UTF-8・Shift_JIS 以外で保存された | どちらかで保存し直す |
| 日時の形式が不正です | 入力ミス（例：13月） | 元データを直して再取り込み |
| 取り込み元を判別できないため飛ばしました | ファイル名が `pos_` / `ec_` で始まっていない | 名前を変える |
| ファイルが `failed/` に移った | ファイル全体が読めなかった | ログの理由を見て直し、inbox に戻す |
| 401 APIキーが正しくありません | `X-API-Key` ヘッダーの値が違う | 環境変数 `API_KEY` と同じ値を送る |
| シートへの書き出しで権限エラー | スプレッドシートを共有していない | 2-3 の共有を行う |

## 4. 設定値の一覧（環境変数）

| 名前 | 必須 | 内容 |
|---|---|---|
| DATABASE_URL | | 既定は `sqlite:///./sales.db`。本番は `postgresql+psycopg://...` |
| API_KEY | | 設定すると API に `X-API-Key` ヘッダーが必要になる（`/health` は除く） |
| GOOGLE_APPLICATION_CREDENTIALS | 書き出し時 | サービスアカウントの鍵ファイルのパス |

## 5. 手作業に戻す手順

ツールが使えないときは、`GET /reports/*?format=csv` か、レジ・ECのCSVを Excel で開いて集計します。データベースの中身は `sales` テーブル1つなので、SQL で直接確認することもできます。

## 6. 既知の制約

- 取り込み元はレジ（pos）と EC（ec）の2形式。別の形式を足すときは `importers.py` に読み込み関数を追加する
- 送料・割引の行は集計対象外（ECの `sku` が `SHIPPING` の行）
- 税込・税抜の区別はCSVの単価のまま（変換しない）
