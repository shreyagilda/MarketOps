from datetime import date

import pandas as pd
import pytest
import sqlite3

from marketops import analytics as an
from marketops import db

TODAY = date(2026, 6, 1)


def test_seed_intel_and_legacy_upgrade(tmp_path):
    p = str(tmp_path / "x.db")
    db.seed_if_empty(p, TODAY)
    for t in ("market_segments", "competitors", "findings", "vendor_reviews"):
        df = db.fetch(t, p)
        assert len(df) > 0 and set(df.source) == {"synthetic"}
    for t in ("vendor_reviews", "findings", "competitors", "market_segments"):
        for i in db.fetch(t, p).id:
            db.delete(t, i, p)
    db._exec(p, "DELETE FROM meta WHERE key='seeded_intel'")
    assert db.seed_if_empty(p, TODAY) is True and len(db.fetch("findings", p)) > 0
    assert db.seed_if_empty(p, TODAY) is False


def test_segment_constraints(tmp_path):
    p = str(tmp_path / "c.db")
    db.init_db(p)
    with pytest.raises(sqlite3.IntegrityError):
        db.insert("market_segments", dict(name="X", base_year=2026, tam=100, sam=200, som=10, growth_pct=5), p)
    with pytest.raises(sqlite3.IntegrityError):
        db.insert("findings", dict(title="t", finding="f", evidence_source="s", evidence_type="Primary survey", confidence="Certain", finding_date="2026-01-01"), p)


def test_opportunity_scores_and_projection():
    seg = pd.DataFrame([dict(id=1, name="A", base_year=2026, sam=100, growth_pct=30), dict(id=2, name="B", base_year=2026, sam=50, growth_pct=0)])
    comp = pd.DataFrame([dict(segment_id=1, market_share=20)])
    f = pd.DataFrame([dict(segment_id=1, confidence="High")])
    op = an.opportunity_scores(seg, comp, f).set_index("name")
    assert op.loc["A", "score"] == 96.4 and op.loc["A", "tier"] == "Pursue"
    assert op.loc["B", "score"] == 25.0 and op.loc["B", "tier"] == "Monitor" and op.loc["B", "whitespace"] == 50
    assert an.opportunity_scores(seg, comp, f, {"size": 1, "growth": 0, "competition": 0, "evidence": 0}).set_index("name").loc["B", "score"] == 50.0
    with pytest.raises(ValueError):
        an.opportunity_scores(seg, comp, f, {"size": 0, "growth": 0, "competition": 0, "evidence": 0})
    pj = an.project_sam(seg.iloc[[0]].assign(growth_pct=10, sam=100), 2)
    assert pj.sam.round(2).tolist() == [100, 110, 121]


def test_competition_and_gaps():
    c = pd.DataFrame([dict(segment_id=1, is_own=1, market_share=10, price_index=8, feature_score=5, brand_score=5),
                      dict(segment_id=1, is_own=0, market_share=30, price_index=5, feature_score=8, brand_score=7)])
    sc = an.segment_competition(c).iloc[0]
    assert sc.total_share == 40 and sc.whitespace == 60 and sc.hhi == 1000
    g = an.own_vs_peers(c).iloc[0]
    assert g.price_gap == 3 and g.feature_gap == -3


def test_vendor_trends_and_recommendations():
    rows = []
    for m, (a, b) in enumerate(zip([6, 6.5, 7, 8], [8, 7.5, 7, 6])):
        rows += [dict(vendor_id=1, review_date=f"2026-0{m + 1}-01", quality=a, delivery=a, expertise=a, cost_eff=a),
                 dict(vendor_id=2, review_date=f"2026-0{m + 1}-01", quality=b, delivery=b, expertise=b, cost_eff=b)]
    v = pd.DataFrame([dict(id=1, name="Up"), dict(id=2, name="Down")])
    t = an.vendor_trend_summary(pd.DataFrame(rows), v).set_index("name")
    assert t.loc["Up", "trend"] == "Improving" and t.loc["Down", "trend"] == "Declining"
    f = pd.DataFrame([dict(recommendation="a", impact="High", confidence="High"), dict(recommendation="b", impact="High", confidence="Low"),
                      dict(recommendation=" ", impact="High", confidence="High")])
    rp = an.recommendation_priority(f)
    assert len(rp) == 2 and rp.iloc[0].readiness == "Ready to act" and rp.iloc[1].readiness == "Validate first"


def test_seed_insights_cover_new_modules(tmp_path):
    p = str(tmp_path / "i.db")
    db.seed_if_empty(p, TODAY)
    d = {t: db.fetch(t, p) for t in db.TABLES}
    h = an.portfolio_view(d, TODAY)
    ins = an.generate_insights(h, d["vendors"], d["transactions"], d["actions"], TODAY, seg=d["market_segments"], comp=d["competitors"],
                               findings=d["findings"], reviews=d["vendor_reviews"])
    cats = {i["category"] for i in ins}
    assert {"Opportunity", "Evidence"} <= cats
    assert any("declining" in i["title"] for i in ins)


def test_share_check_and_intensity():
    c = pd.DataFrame([dict(segment_id=1, market_share=60), dict(segment_id=1, market_share=55),
                      dict(segment_id=2, market_share=30), dict(segment_id=3, market_share=100)])
    r = an.share_check(c).set_index("segment_id")
    assert r.loc[1, "status"] == "Over-allocated" and r.loc[1, "unallocated"] == -15
    assert r.loc[2, "status"] == "Under-allocated" and r.loc[2, "unallocated"] == 70 and r.loc[3, "status"] == "Fully allocated"
    assert an.segment_competition(c).set_index("segment_id").loc[2, "intensity"] == pytest.approx(0.5 * .3 + 0.5 * .36)


def test_traceability_and_migration(tmp_path):
    f = pd.DataFrame([dict(id=1, study_id=1, segment_id=1, competitor_id=None, evidence_source="S"),
                      dict(id=2, study_id=None, segment_id=1, competitor_id=None, evidence_source="S"),
                      dict(id=3, study_id=None, segment_id=None, competitor_id=None, evidence_source="S")])
    n = pd.DataFrame([dict(id=1, name="X")])
    t = an.traceability(f, n, n, n)
    assert list(t.trace) == ["Full", "Partial", "Orphan"] and "Study: X" in t.chain[0] and t.chain[2] == "Source: S"
    p = str(tmp_path / "old.db")
    c = db.connect(p)
    c.execute("CREATE TABLE findings(id INTEGER PRIMARY KEY, title TEXT)")
    c.commit(); c.close()
    db.init_db(p)
    assert "competitor_id" in db._cols("findings", p)
    q = str(tmp_path / "new.db")
    db.seed_if_empty(q, TODAY)
    assert db.fetch("findings", q).competitor_id.notna().sum() >= 3
