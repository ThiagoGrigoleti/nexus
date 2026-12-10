import pytest

from nexus.integrations.http import RateLimited
from nexus.integrations.monid import BASE, Blocked, Monid
from nexus.operations.media_factory.trend_radar import import_document, ranking


PATH = "/free/youtube/search"
PARAMS = {"query": "useful websites", "limit": 5}
PRICE = {"amount": 0, "type": "PER_CALL", "currency": "USD"}
ZERO = {"value": 0, "currency": "USD", "unit": "MICRO_DOLLAR"}
SCHEMA = {"type": "object", "required": ["query"],
          "properties": {"query": {"type": "string"}, "limit": {"type": "integer", "maximum": 10}}}


@pytest.fixture
def client(app, monkeypatch):
    monkeypatch.setenv("MONID_API_KEY", "synthetic-test-key")
    calls = []

    def request(url, data, headers, timeout):
        calls.append(url)
        route = {"provider": "sft", "endpoint": PATH}
        if url == BASE + "/inspect":
            return route | {"price": PRICE.copy(), "inputSchema": SCHEMA}
        assert url == BASE + "/run" and data["input"] == PARAMS
        return route | {"status": "COMPLETED", "runId": "fixture-run", "price": PRICE,
                        "providerResponse": {"httpStatus": 200},
                        "billing": {name: ZERO for name in ("calculatedCost","actualCost","reportedCost")},
                        "output": {"videos": [
                            {"url":"https://www.youtube.com/shorts/Example0001","author":{"handle":"test"},
                             "viewCount":200,"likeCount":10,"durationSeconds":12},
                            {"url":"https://youtu.be/Example0001","viewCount":200}]}}

    monkeypatch.setattr("nexus.integrations.monid.request_json", request)
    return Monid(app.store), calls


def test_normalizes_deduplicates_and_reuses_snapshot(app, client):
    monid,calls=client
    rows,cached=monid.collect(PATH,PARAMS)
    assert not cached and len(rows)==1
    row=rows[0]
    assert (row["views"],row["likes"],row["comments"],row["shares"],row["duration_seconds"])==(200,10,None,None,12)
    assert row["creator"]=="test" and row["quality"]=="reported"
    assert Monid(app.store).collect(PATH,PARAMS)==(rows,True)
    assert len(calls)==2
    for expected in (1,0):
        assert import_document(app.store,"monid",{"items":rows})["inserted"]==expected
    assert ranking(app.store)["items"][0]["classification"]=="UNVERIFIED"
    with app.store.connect() as db:
        assert tuple(db.execute("SELECT status,cost_micro_usd FROM monid_calls").fetchone())==("ok",0)


@pytest.mark.parametrize("price", [None, PRICE | {"amount": 0.001}, PRICE | {"flatFee": 0.1}])
def test_unknown_or_nonzero_price_prevents_execution(client, monkeypatch, price):
    monid,calls=client
    def inspect_only(url,*args,**kwargs):
        calls.append(url)
        assert url == BASE + "/inspect"
        return {"provider":"sft","endpoint":PATH,"price":price,"inputSchema":SCHEMA}
    monkeypatch.setattr("nexus.integrations.monid.request_json",inspect_only)
    with pytest.raises(Blocked):
        monid.collect(PATH,PARAMS)
    assert calls==[BASE+"/inspect"]


def test_rate_limit_and_persistent_quota(app, client, monkeypatch):
    monid,_=client
    def limited(url,*args,**kwargs):
        if url.endswith("/inspect"):
            return {"provider":"sft","endpoint":PATH,"price":PRICE,"inputSchema":SCHEMA}
        raise RateLimited("fixture")
    monkeypatch.setattr("nexus.integrations.monid.request_json",limited)
    with pytest.raises(RateLimited):
        monid.collect(PATH,PARAMS)
    with pytest.raises(Blocked,match="backoff"):
        Monid(app.store).collect(PATH,PARAMS)
    with app.store.connect(True) as db:
        db.execute("UPDATE monid_calls SET retry_after=NULL")
    monkeypatch.setattr("nexus.integrations.monid.MAX_HOUR",1)
    with pytest.raises(Blocked,match="quota"):
        Monid(app.store).collect(PATH,PARAMS)
    with pytest.raises(Blocked,match="allowlist"):
        monid.inspect("/paid/youtube/search")


def test_utc_day_quota_and_rollover(app, client, monkeypatch):
    monid, calls = client
    tomorrow = 21_000 * 86400
    monkeypatch.setattr("nexus.integrations.monid.time.time", lambda: tomorrow - 20)
    monkeypatch.setattr("nexus.integrations.monid.MAX_DAY", 1)
    with app.store.connect(True) as db:
        db.execute("""INSERT INTO monid_calls(endpoint,request_hash,requested_at,status)
                   VALUES (?,?,?,'ok')""", (PATH, "previous", tomorrow - 7200))
    with pytest.raises(Blocked, match="quota"):
        monid.collect(PATH, PARAMS)
    assert calls == []
    monkeypatch.setattr("nexus.integrations.monid.time.time", lambda: tomorrow + 20)
    assert monid.collect(PATH, PARAMS)[0]
