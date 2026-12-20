import os
import sqlite3
from datetime import date

import pandas as pd
import pytest

from marketops import analytics as an
from marketops import db

TODAY = date(2026, 6, 1)


@pytest.fixture
def path(tmp_path):
    p = str(tmp_path / "t.db")
    db.init_db(p)
    return p


def mk_study(p, **kw):
    base = dict(name="S", owner="O", budget=1000, start_date="2026-01-01", deadline="2026-12-31", status="Active", progress=50)
    return db.insert("studies", {**base, **kw}, p)


def test_seed_idempotent_and_synthetic(tmp_path):
    p = str(tmp_path / "s.db")
    assert db.seed_if_empty(p, TODAY) is True
    assert db.seed_if_empty(p, TODAY) is False
    for t in db.TABLES:
        df = db.fetch(t, p)
        assert len(df) > 0 and set(df.source) == {"synthetic"}


def test_seed_not_reloaded_after_deleting_everything(tmp_path):
    p = str(tmp_path / "s.db")
    db.seed_if_empty(p, TODAY)
    for i in db.fetch("studies", p).id:
        db.delete("studies", i, p)
    assert db.seed_if_empty(p, TODAY) is False and db.fetch("studies", p).empty


def test_crud_cycle_and_cascade(path):
    sid = mk_study(path)
    db.insert("milestones", dict(study_id=sid, title="M", due_date="2026-02-01"), path)
    db.update("studies", sid, dict(name="Renamed", progress=80), path)
    row = db.fetch("studies", path).iloc[0]
    assert row["name"] == "Renamed" and row.progress == 80 and row.source == "unverified"
    db.delete("studies", sid, path)
    assert db.fetch("studies", path).empty and db.fetch("milestones", path).empty


def test_constraints_reject_bad_data(path):
    with pytest.raises(sqlite3.IntegrityError):
        mk_study(path, budget=-5)
    with pytest.raises(sqlite3.IntegrityError):
        mk_study(path, deadline="2025-01-01")
    with pytest.raises(sqlite3.IntegrityError):
        db.insert("vendors", dict(name="V", quality=11, delivery=5, expertise=5, cost_eff=5), path)
    with pytest.raises(ValueError):
        db.insert("nope", {"a": 1}, path)


def _frames(path):
    return {t: db.fetch(t, path) for t in db.TABLES}


def test_financials_and_risk_rules(path):
    over = mk_study(path, name="Over", budget=1000, deadline="2026-12-31")
    late = mk_study(path, name="Late", budget=1000, deadline="2026-03-01", progress=40)
    ok = mk_study(path, name="Fine", budget=1000, start_date="2026-05-01", progress=20)
    db.insert("transactions", dict(study_id=over, category="Analysis", kind="invoice", amount=1100, txn_date="2026-02-01"), path)
    db.insert("transactions", dict(study_id=ok, category="Analysis", kind="expense", amount=100, txn_date="2026-05-10"), path)
    db.insert("transactions", dict(study_id=ok, category="Analysis", kind="commitment", amount=200, txn_date="2026-05-10"), path)
    h = an.portfolio_view(_frames(path), TODAY).set_index("name")
    assert h.loc["Over", "actual"] == 1100 and h.loc["Over", "utilization"] == pytest.approx(1.1)
    assert h.loc["Fine", "forecast"] == 300 and h.loc["Fine", "remaining"] == 700
    assert h.loc["Over", "risk_level"] in ("High", "Medium") and h.loc["Over", "at_risk"]
    assert bool(h.loc["Late", "overdue"]) and h.loc["Late", "risk_level"] == "High"
    assert h.loc["Fine", "risk_level"] == "Low" and not h.loc["Fine", "at_risk"]


def test_completed_study_never_at_risk(path):
    mk_study(path, status="Completed", deadline="2026-02-01", progress=100, budget=10)
    h = an.portfolio_view(_frames(path), TODAY)
    assert not h.at_risk.any() and not h.overdue.any()


def test_kpis_and_monthly_spend(path):
    s = mk_study(path)
    db.insert("transactions", dict(study_id=s, category="Analysis", kind="invoice", amount=100, txn_date="2026-01-05"), path)
    db.insert("transactions", dict(study_id=s, category="Analysis", kind="expense", amount=50, txn_date="2026-02-05"), path)
    db.insert("actions", dict(title="A", due_date="2026-05-01", status="Open"), path)
    db.insert("actions", dict(title="B", due_date="2026-05-01", status="Done"), path)
    f = _frames(path)
    k = an.kpis(an.portfolio_view(f, TODAY), f["actions"], TODAY)
    assert k["actual"] == 150 and k["overdue_actions"] == 1 and k["total"] == 1
    m = an.monthly_spend(f["transactions"])
    assert list(m.spend) == [100, 50] and list(m.cumulative) == [100, 150]


def test_vendor_scorecard_weights_ranking_risk():
    v = pd.DataFrame([dict(id=1, name="A", quality=9, delivery=9, expertise=9, cost_eff=9),
                      dict(id=2, name="B", quality=5, delivery=5, expertise=5, cost_eff=10)])
    sc = an.vendor_scorecard(v)
    assert sc.iloc[0]["name"] == "A" and sc.iloc[0].score == 9 and sc.iloc[0].risk == "Low"
    assert sc.set_index("name").loc["B", "risk"] == "High"
    only_cost = an.vendor_scorecard(v, {"quality": 0, "delivery": 0, "expertise": 0, "cost_eff": 1})
    assert only_cost.iloc[0]["name"] == "B"
    with pytest.raises(ValueError):
        an.vendor_scorecard(v, {"quality": 0, "delivery": 0, "expertise": 0, "cost_eff": 0})


def test_insights_explain_rules_and_seed_has_findings(tmp_path):
    p = str(tmp_path / "s.db")
    db.seed_if_empty(p, TODAY)
    f = _frames(p)
    h = an.portfolio_view(f, TODAY)
    ins = an.generate_insights(h, f["vendors"], f["transactions"], f["actions"], TODAY)
    assert ins and all(i["how"] and i["finding"] for i in ins)
    assert {"Budget", "Schedule", "Vendor"} <= {i["category"] for i in ins}
    assert ins[0]["severity"] == "High"
    assert "portfolio holds" in an.management_summary(h, an.kpis(h, f["actions"], TODAY), ins)


def test_app_renders_every_page(tmp_path, monkeypatch):
    from streamlit.testing.v1 import AppTest
    monkeypatch.setenv("MARKETOPS_DB", str(tmp_path / "app.db"))
    app = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app.py")
    at = AppTest.from_file(app, default_timeout=60).run()
    assert not at.exception
    for opt in at.sidebar.radio[0].options:
        at.sidebar.radio[0].set_value(opt).run()
        assert not at.exception, f"{opt}: {at.exception}"
