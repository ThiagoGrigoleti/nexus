from datetime import datetime, timezone


def executive_report(store):
    with store.connect() as db:
        totals = dict(db.execute("SELECT state, count(*) FROM runs GROUP BY state").fetchall())
        federation = dict(db.execute("SELECT state, count(*) FROM federation_tasks GROUP BY state").fetchall())
        approvals = [dict(row) for row in db.execute(
            "SELECT id, operation, workflow FROM runs WHERE state='approval' ORDER BY created LIMIT 100")]
        reviews = [dict(row) for row in db.execute(
            "SELECT id, state, objective_id FROM federation_tasks WHERE state IN ('SUBMITTED','REVIEWING') ORDER BY created LIMIT 100")]
        blockers = [dict(row) for row in db.execute(
            "SELECT id, state, reason FROM federation_tasks WHERE state IN ('BLOCKED','FAILED') ORDER BY updated DESC LIMIT 100")]
        failed = [dict(row) for row in db.execute(
            "SELECT id, operation, workflow FROM runs WHERE state='failed' ORDER BY created DESC LIMIT 100")]
        waiting = [dict(row) for row in db.execute(
            "SELECT id, state FROM muse_jobs WHERE state IN ('pending','processing','missing_media') ORDER BY rowid LIMIT 100")]
        budget = store._budget(db).model_dump()
        stop = bool(db.execute("SELECT value FROM settings WHERE key='kill_switch'").fetchone()[0])
    return {"timestamp": datetime.now(timezone.utc).isoformat(), "totals": totals, "federation": federation,
            "budget": budget, "approvals": approvals, "reviews": reviews, "blockers": blockers,
            "failed_runs": failed, "awaiting_muse": waiting, "kill_switch": stop,
            "next": [x for x, active in (("Revisar entregas", reviews or approvals),
                                        ("Verificar retorno do Caju", waiting),
                                        ("Diagnosticar falhas e dependências", blockers or failed)) if active]}
