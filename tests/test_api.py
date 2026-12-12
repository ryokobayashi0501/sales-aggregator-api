def upload(client, source, data, name="x.csv"):
    return client.post("/imports", data={"source": source}, files={"file": (name, data, "text/csv")})


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_取り込みの結果を返す(client, pos_bytes):
    body = upload(client, "pos", pos_bytes).json()
    assert body["inserted"] > 50
    assert body["duplicated"] == 0
    assert body["errors"] == [{"row": body["errors"][0]["row"], "message": "日時の形式が不正です: 2026/13/07 19:00"}]


def test_同じファイルを2回取り込んでも二重にならない(client, pos_bytes):
    first = upload(client, "pos", pos_bytes).json()
    second = upload(client, "pos", pos_bytes).json()
    assert second["inserted"] == 0
    assert second["duplicated"] == first["inserted"]
    total1 = sum(r["amount"] for r in client.get("/reports/daily").json())
    upload(client, "pos", pos_bytes)
    assert sum(r["amount"] for r in client.get("/reports/daily").json()) == total1


def test_日別集計と期間の絞り込み(client, pos_bytes, ec_bytes):
    upload(client, "pos", pos_bytes)
    upload(client, "ec", ec_bytes)
    days = client.get("/reports/daily", params={"date_from": "2026-12-02", "date_to": "2026-12-03"}).json()
    assert [d["date"] for d in days] == ["2026-12-02", "2026-12-03"]
    assert all(d["amount"] > 0 and d["orders"] > 0 for d in days)


def test_店舗別の合計は日別の合計と一致し構成比は100になる(client, pos_bytes, ec_bytes):
    upload(client, "pos", pos_bytes)
    upload(client, "ec", ec_bytes)
    stores = client.get("/reports/stores").json()
    days = client.get("/reports/daily").json()
    assert {s["store"] for s in stores} == {"渋谷店（架空）", "横浜店（架空）", "ECサイト"}
    assert sum(s["amount"] for s in stores) == sum(d["amount"] for d in days)
    assert abs(sum(s["share"] for s in stores) - 100) < 0.5


def test_商品ランキング(client, pos_bytes):
    upload(client, "pos", pos_bytes)
    ranking = client.get("/reports/products", params={"limit": 3}).json()
    assert [r["rank"] for r in ranking] == [1, 2, 3]
    assert ranking[0]["amount"] >= ranking[1]["amount"] >= ranking[2]["amount"]


def test_CSVで出力するとExcelで開けるBOM付きになる(client, pos_bytes):
    upload(client, "pos", pos_bytes)
    res = client.get("/reports/stores", params={"format": "csv"})
    assert res.headers["content-type"].startswith("text/csv")
    assert res.content.startswith(b"\xef\xbb\xbf")
    assert res.content.decode("utf-8-sig").splitlines()[0] == "store,quantity,amount,share"


def test_入力の誤りは422で理由を返す(client):
    assert upload(client, "pos", "店舗\n渋谷\n".encode()).status_code == 422
    assert upload(client, "amazon", b"x").status_code == 422
    res = client.get("/reports/daily", params={"date_from": "2026-12-05", "date_to": "2026-12-01"})
    assert res.status_code == 422


def test_APIキーを設定すると認証が必要になる(client, monkeypatch):
    monkeypatch.setenv("API_KEY", "secret")
    assert client.get("/reports/daily").status_code == 401
    assert client.get("/reports/daily", headers={"X-API-Key": "secret"}).status_code == 200
    assert client.get("/health").status_code == 200  # 死活監視は認証なし
