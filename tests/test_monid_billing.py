import pytest

from nexus.integrations.monid import BASE, Blocked, Monid

RUN="fixture-reconciliation"
ROUTE={"provider":"sft","endpoint":"/free/youtube/search"}
PRICE={"type":"PER_CALL","amount":{"value":0,"currency":"USD"}}
COST={"value":0,"currency":"USD"}


@pytest.fixture
def env(app, monkeypatch):
    monkeypatch.setenv("MONID_API_KEY","fixture-key")
    with app.store.connect(True) as db:
        db.execute("""INSERT INTO monid_calls(endpoint,request_hash,requested_at,status,run_id)
                      VALUES (?, 'fixture', 0, 'billing_unverified', ?)""",(ROUTE["endpoint"],RUN))
    return Monid(app.store)


def response(changes):
    return ROUTE | {"runId":RUN,"status":"COMPLETED","providerResponse":{"httpStatus":200},
                    "price":PRICE,"cost":COST,"completedAt":"2026-12-10T12:00:00Z",
                    "output":{"videos":[{"url":"https://youtu.be/Example0001","viewCount":320}]}} | changes


@pytest.mark.parametrize("changes", [{"cost":None},{"cost":{"value":0.0001,"currency":"USD"}},
                                    {"endpoint":"/free/tiktok/search"},{"provider":"elsewhere"},
                                    {"price":PRICE | {"flatFee":{"value":0.01,"currency":"USD"}}}])
def test_billing_refuses_missing_positive_and_mismatched(app,env,monkeypatch,changes):
    monkeypatch.setattr("nexus.integrations.monid.request_json",lambda *a,**k:response(changes))
    with pytest.raises(Blocked):
        env.reconcile(RUN)
    with app.store.connect() as db:
        assert tuple(db.execute("SELECT status,cost_micro_usd FROM monid_calls").fetchone())==("billing_unverified",None)
        assert db.execute("SELECT count(*) FROM trend_snapshots").fetchone()[0]==0


def test_reconciliation_is_idempotent(app,env,monkeypatch):
    calls=[]
    def get(url,**kwargs):
        calls.append(url)
        return response({})
    monkeypatch.setattr("nexus.integrations.monid.request_json",get)
    assert env.reconcile(RUN)["inserted"]==1
    assert env.reconcile(RUN)["inserted"]==0
    assert calls==[BASE+"/runs/"+RUN]
    with app.store.connect() as db:
        assert tuple(db.execute("SELECT status,cost_micro_usd,result_count FROM monid_calls").fetchone())==("ok",0,1)
        assert db.execute("SELECT count(*) FROM trend_snapshots").fetchone()[0]==1


def test_persistent_inspection_expires_and_bad_refresh_invalidates(app,env,monkeypatch):
    now=[1000]
    monkeypatch.setattr("nexus.integrations.monid.time.time",lambda:now[0])
    calls=[]
    def inspect(*args,**kwargs):
        calls.append(1)
        return ROUTE | {"input":{"body":{"type":"object"}},"price":PRICE if now[0]<4600 else None}
    monkeypatch.setattr("nexus.integrations.monid.request_json",inspect)
    assert env.inspect(ROUTE["endpoint"])["price"]==PRICE
    assert Monid(app.store).inspect(ROUTE["endpoint"])["price"]==PRICE
    assert len(calls)==1
    now[0]=4600
    with pytest.raises(Blocked):
        env.inspect(ROUTE["endpoint"])
    with app.store.connect() as db:
        assert db.execute("SELECT count(*) FROM monid_inspections").fetchone()[0]==0


def test_collect_uses_get_when_run_omits_effective_cost(app, env, monkeypatch):
    with app.store.connect(True) as db:
        db.execute("DELETE FROM monid_calls")
    calls = []

    def request(url, *args, **kwargs):
        calls.append(url)
        if url.endswith("/inspect"):
            return ROUTE | {"input": {"body": {"type": "object"}}, "price": PRICE}
        if url.endswith("/run"):
            return response({"cost": None, "billing": {"reportedCost": COST | {"unit": "MICRO_DOLLAR"}}})
        return response({})

    monkeypatch.setattr("nexus.integrations.monid.request_json", request)
    items, cached = env.collect(ROUTE["endpoint"], {"query": "fixture"})
    assert len(items) == 1 and not cached
    assert calls == [BASE + "/inspect", BASE + "/run", BASE + "/runs/" + RUN]
