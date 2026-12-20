"""SQLite schema, connection helpers, generic CRUD and the synthetic seed dataset."""
import os
import random
import sqlite3
from datetime import date, timedelta

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = ("synthetic", "unverified", "verified")
STATUSES = ("Planning", "Active", "On Hold", "Completed")
PRIORITIES = ("Low", "Medium", "High", "Critical")
CATEGORIES = ("Fieldwork", "Panel / Sample", "Analysis", "Incentives", "Software & Tools", "Reporting")
KINDS = ("commitment", "invoice", "expense")
NOTE_KINDS = ("Note", "Meeting Summary", "Decision", "Deliverable")
ACTION_STATUS = ("Open", "In Progress", "Done")
EVIDENCE_TYPES = ("Primary survey", "Qualitative interviews", "Secondary data", "Expert opinion", "Vendor report")
CONFIDENCE = ("Low", "Medium", "High")
FINDING_STATUS = ("Draft", "In Review", "Validated")
METHODS = ("Online Survey", "In-depth Interviews", "Focus Groups", "Conjoint Analysis",
           "Ethnography", "Tracking Study", "Concept Test")
REGIONS = ("North America", "EMEA", "APAC", "LATAM", "India", "Global")
TABLES = ("vendors", "studies", "market_segments", "competitors", "milestones", "transactions", "notes", "actions", "findings", "vendor_reviews")


def _in(vals):
    return ",".join(f"'{v}'" for v in vals)


_SRC = f"source TEXT NOT NULL DEFAULT 'unverified' CHECK(source IN ({_in(SRC)}))"
_ID = "id INTEGER PRIMARY KEY AUTOINCREMENT"
SCHEMA = f"""
CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS vendors({_ID},
 name TEXT NOT NULL UNIQUE CHECK(length(trim(name))>0),
 specialty TEXT NOT NULL DEFAULT '', region TEXT NOT NULL DEFAULT '',
 quality REAL NOT NULL CHECK(quality BETWEEN 1 AND 10),
 delivery REAL NOT NULL CHECK(delivery BETWEEN 1 AND 10),
 expertise REAL NOT NULL CHECK(expertise BETWEEN 1 AND 10),
 cost_eff REAL NOT NULL CHECK(cost_eff BETWEEN 1 AND 10), {_SRC});
CREATE TABLE IF NOT EXISTS studies({_ID},
 name TEXT NOT NULL CHECK(length(trim(name))>0), objective TEXT NOT NULL DEFAULT '',
 methodology TEXT NOT NULL DEFAULT '', region TEXT NOT NULL DEFAULT '', owner TEXT NOT NULL DEFAULT '',
 budget REAL NOT NULL CHECK(budget>=0), start_date TEXT NOT NULL,
 deadline TEXT NOT NULL CHECK(deadline>=start_date),
 status TEXT NOT NULL CHECK(status IN ({_in(STATUSES)})),
 priority TEXT NOT NULL DEFAULT 'Medium' CHECK(priority IN ({_in(PRIORITIES)})),
 progress INTEGER NOT NULL DEFAULT 0 CHECK(progress BETWEEN 0 AND 100),
 vendor_id INTEGER REFERENCES vendors(id) ON DELETE SET NULL, {_SRC});
CREATE TABLE IF NOT EXISTS milestones({_ID},
 study_id INTEGER NOT NULL REFERENCES studies(id) ON DELETE CASCADE,
 title TEXT NOT NULL CHECK(length(trim(title))>0), due_date TEXT NOT NULL,
 done INTEGER NOT NULL DEFAULT 0 CHECK(done IN (0,1)), {_SRC});
CREATE TABLE IF NOT EXISTS transactions({_ID},
 study_id INTEGER NOT NULL REFERENCES studies(id) ON DELETE CASCADE,
 vendor_id INTEGER REFERENCES vendors(id) ON DELETE SET NULL,
 category TEXT NOT NULL, kind TEXT NOT NULL CHECK(kind IN ({_in(KINDS)})),
 amount REAL NOT NULL CHECK(amount>0), txn_date TEXT NOT NULL,
 description TEXT NOT NULL DEFAULT '', {_SRC});
CREATE TABLE IF NOT EXISTS notes({_ID},
 study_id INTEGER REFERENCES studies(id) ON DELETE CASCADE,
 kind TEXT NOT NULL CHECK(kind IN ({_in(NOTE_KINDS)})),
 title TEXT NOT NULL CHECK(length(trim(title))>0), body TEXT NOT NULL DEFAULT '',
 note_date TEXT NOT NULL, {_SRC});
CREATE TABLE IF NOT EXISTS actions({_ID},
 study_id INTEGER REFERENCES studies(id) ON DELETE CASCADE,
 title TEXT NOT NULL CHECK(length(trim(title))>0), owner TEXT NOT NULL DEFAULT '',
 priority TEXT NOT NULL DEFAULT 'Medium' CHECK(priority IN ({_in(PRIORITIES)})),
 due_date TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'Open' CHECK(status IN ({_in(ACTION_STATUS)})), {_SRC});
CREATE TABLE IF NOT EXISTS market_segments({_ID},
 name TEXT NOT NULL UNIQUE CHECK(length(trim(name))>0), region TEXT NOT NULL DEFAULT '',
 base_year INTEGER NOT NULL CHECK(base_year BETWEEN 2000 AND 2100),
 tam REAL NOT NULL CHECK(tam>=0), sam REAL NOT NULL CHECK(sam>=0), som REAL NOT NULL CHECK(som>=0),
 growth_pct REAL NOT NULL CHECK(growth_pct BETWEEN -50 AND 100),
 {_SRC}, CHECK(sam<=tam AND som<=sam));
CREATE TABLE IF NOT EXISTS competitors({_ID},
 name TEXT NOT NULL CHECK(length(trim(name))>0),
 segment_id INTEGER REFERENCES market_segments(id) ON DELETE SET NULL,
 region TEXT NOT NULL DEFAULT '', is_own INTEGER NOT NULL DEFAULT 0 CHECK(is_own IN (0,1)),
 market_share REAL NOT NULL CHECK(market_share BETWEEN 0 AND 100),
 price_index REAL NOT NULL CHECK(price_index BETWEEN 1 AND 10),
 feature_score REAL NOT NULL CHECK(feature_score BETWEEN 1 AND 10),
 brand_score REAL NOT NULL CHECK(brand_score BETWEEN 1 AND 10),
 growth_pct REAL NOT NULL DEFAULT 0 CHECK(growth_pct BETWEEN -50 AND 100),
 notes TEXT NOT NULL DEFAULT '', {_SRC});
CREATE TABLE IF NOT EXISTS findings({_ID},
 study_id INTEGER REFERENCES studies(id) ON DELETE SET NULL,
 segment_id INTEGER REFERENCES market_segments(id) ON DELETE SET NULL,
 competitor_id INTEGER REFERENCES competitors(id) ON DELETE SET NULL,
 title TEXT NOT NULL CHECK(length(trim(title))>0), finding TEXT NOT NULL CHECK(length(trim(finding))>0),
 evidence_source TEXT NOT NULL CHECK(length(trim(evidence_source))>0),
 evidence_type TEXT NOT NULL CHECK(evidence_type IN ({_in(EVIDENCE_TYPES)})),
 confidence TEXT NOT NULL CHECK(confidence IN ({_in(CONFIDENCE)})),
 sample_size INTEGER NOT NULL DEFAULT 0 CHECK(sample_size>=0),
 recommendation TEXT NOT NULL DEFAULT '',
 impact TEXT NOT NULL DEFAULT 'Medium' CHECK(impact IN ({_in(CONFIDENCE)})),
 status TEXT NOT NULL DEFAULT 'Draft' CHECK(status IN ({_in(FINDING_STATUS)})),
 finding_date TEXT NOT NULL, {_SRC});
CREATE TABLE IF NOT EXISTS vendor_reviews({_ID},
 vendor_id INTEGER NOT NULL REFERENCES vendors(id) ON DELETE CASCADE,
 study_id INTEGER REFERENCES studies(id) ON DELETE SET NULL, review_date TEXT NOT NULL,
 quality REAL NOT NULL CHECK(quality BETWEEN 1 AND 10), delivery REAL NOT NULL CHECK(delivery BETWEEN 1 AND 10),
 expertise REAL NOT NULL CHECK(expertise BETWEEN 1 AND 10), cost_eff REAL NOT NULL CHECK(cost_eff BETWEEN 1 AND 10),
 comment TEXT NOT NULL DEFAULT '', {_SRC});
"""


def default_path():
    return os.environ.get("MARKETOPS_DB") or os.path.join(ROOT, "data", "marketops.db")


def connect(path=None):
    p = path or default_path()
    os.makedirs(os.path.dirname(os.path.abspath(p)), exist_ok=True)
    c = sqlite3.connect(p)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    return c


def _exec(path, sql, params=()):
    c = connect(path)
    try:
        with c:
            return c.execute(sql, params).lastrowid
    finally:
        c.close()


def init_db(path=None):
    c = connect(path)
    try:
        c.executescript(SCHEMA)
        if "competitor_id" not in [r[1] for r in c.execute("PRAGMA table_info(findings)")]:
            c.execute("ALTER TABLE findings ADD COLUMN competitor_id INTEGER REFERENCES competitors(id) ON DELETE SET NULL")
        c.commit()
    finally:
        c.close()


def _check(table):
    if table not in TABLES:
        raise ValueError(f"Unknown table: {table}")


def _cols(table, path):
    c = connect(path)
    try:
        return [r[1] for r in c.execute(f"PRAGMA table_info({table})")]
    finally:
        c.close()


def fetch(table, path=None):
    _check(table)
    c = connect(path)
    try:
        return pd.read_sql_query(f"SELECT * FROM {table} ORDER BY id", c)
    finally:
        c.close()


def insert(table, data, path=None):
    _check(table)
    cols = _cols(table, path)
    ks = [k for k in data if k in cols and k != "id"]
    if not ks:
        raise ValueError("No valid fields supplied")
    sql = f"INSERT INTO {table}({','.join(ks)}) VALUES({','.join('?' * len(ks))})"
    return _exec(path, sql, [data[k] for k in ks])


def update(table, row_id, data, path=None):
    _check(table)
    cols = _cols(table, path)
    ks = [k for k in data if k in cols and k != "id"]
    if not ks:
        raise ValueError("No valid fields supplied")
    _exec(path, f"UPDATE {table} SET {','.join(k + '=?' for k in ks)} WHERE id=?",
          [data[k] for k in ks] + [int(row_id)])


def delete(table, row_id, path=None):
    _check(table)
    _exec(path, f"DELETE FROM {table} WHERE id=?", (int(row_id),))


def _flag(path, key):
    c = connect(path)
    try:
        return c.execute("SELECT 1 FROM meta WHERE key=?", (key,)).fetchone() is not None
    finally:
        c.close()


def _seed_core(path, today):
    today = today or date.today()
    rng = random.Random(42)
    S = {"source": "synthetic"}
    vend = [
        ("Meridian Fieldwork", "Quantitative fieldwork", "North America", 8.6, 8.2, 7.8, 6.4),
        ("Lumen Analytics", "Advanced analytics & conjoint", "EMEA", 9.1, 7.4, 9.3, 5.6),
        ("Corvid Qualitative", "Qualitative & ethnography", "EMEA", 8.8, 7.9, 8.9, 6.1),
        ("Atlas Panel Group", "Online panels & sampling", "Global", 7.2, 8.8, 6.8, 8.4),
        ("Helix Consumer Labs", "Concept & product testing", "APAC", 7.9, 7.1, 7.5, 7.7),
        ("Orbit Data Collection", "Mobile & CATI fieldwork", "India", 6.4, 5.2, 6.0, 8.9),
        ("Pinecrest Advisory", "Strategy & category research", "North America", 8.0, 8.5, 8.2, 5.9),
        ("Solace Behavioral", "Behavioral & tracking", "LATAM", 5.8, 6.2, 6.5, 7.0),
    ]
    vids = [insert("vendors", dict(zip(("name", "specialty", "region", "quality", "delivery", "expertise",
                                         "cost_eff"), v), **S), path) for v in vend]
    # name, objective, method, region, owner, budget, start_offset_days, duration, status, priority, progress, spend_factor, vendor#
    st = [
        ("Brand Health Tracker Q4", "Track awareness and consideration vs top competitors", "Tracking Study", "North America", "Amara Okafor", 180000, 120, 150, "Active", "High", 72, .68, 4),
        ("Premium Tier Pricing Conjoint", "Quantify willingness-to-pay for premium bundles", "Conjoint Analysis", "EMEA", "Lucas Meyer", 95000, 100, 110, "Active", "Critical", 55, .97, 2),
        ("SMB Onboarding Journey Interviews", "Identify friction in the first 30 days", "In-depth Interviews", "North America", "Priya Raman", 42000, 90, 75, "Active", "Medium", 60, .52, 3),
        ("APAC Concept Screening", "Screen 8 product concepts with urban consumers", "Concept Test", "APAC", "Kenji Watanabe", 68000, 60, 90, "Active", "High", 48, .55, 5),
        ("India Rural Usage Survey", "Understand mobile usage in tier-3 markets", "Online Survey", "India", "Priya Raman", 54000, 75, 80, "Active", "Medium", 70, 1.12, 6),
        ("LATAM Loyalty Behaviour Study", "Segment loyalty program members", "Tracking Study", "LATAM", "Diego Morales", 76000, 70, 120, "Active", "Medium", 20, .33, 8),
        ("Retail Shopper Ethnography", "In-store shopper observation", "Ethnography", "EMEA", "Lucas Meyer", 88000, 30, 100, "Active", "Low", 30, .28, 3),
        ("Customer Satisfaction Pulse 2026", "Annual CSAT benchmark", "Online Survey", "North America", "Amara Okafor", 36000, 200, 180, "Completed", "Medium", 100, .94, 4),
        ("Competitor Messaging Test", "Test four messaging platforms", "Concept Test", "North America", "Amara Okafor", 48000, 150, 120, "Completed", "High", 100, 1.03, 1),
        ("Gen Z Media Habits Diary", "Capture daily media consumption", "Ethnography", "APAC", "Kenji Watanabe", 59000, -20, 90, "Planning", "Medium", 0, 0, 5),
        ("Healthcare Provider Needs Assessment", "Unmet needs among specialists", "In-depth Interviews", "EMEA", "Priya Raman", 120000, 50, 140, "On Hold", "High", 25, .30, 7),
        ("Sustainability Perception Survey", "Attitudes to sustainable packaging", "Online Survey", "India", "Diego Morales", 31000, 40, 60, "Active", "Low", 65, .62, 4),
    ]
    sids = []
    for n, obj, me, rg, ow, bu, off, du, stt, pr, pg, sf, vi in st:
        start = today - timedelta(days=off)
        sid = insert("studies", dict(name=n, objective=obj, methodology=me, region=rg, owner=ow, budget=bu,
                                     start_date=start.isoformat(), deadline=(start + timedelta(days=du)).isoformat(),
                                     status=stt, priority=pr, progress=pg, vendor_id=vids[vi - 1], **S), path)
        sids.append(sid)
        elapsed = max(0, min((today - start).days, du))
        if sf > 0:
            k = rng.randint(2, 4)
            w = [rng.random() + .5 for _ in range(k)]
            for i in range(k):
                kind = "invoice" if rng.random() < .7 else "expense"
                cat = rng.choice(CATEGORIES)
                insert("transactions", dict(study_id=sid, vendor_id=vids[vi - 1] if kind == "invoice" else None,
                                            category=cat, kind=kind, amount=round(bu * sf * w[i] / sum(w), 2),
                                            txn_date=(start + timedelta(days=int(elapsed * (i + 1) / k))).isoformat(),
                                            description=f"{cat} {kind} (synthetic)", **S), path)
        if stt != "Completed":
            insert("transactions", dict(study_id=sid, vendor_id=vids[vi - 1], category=rng.choice(CATEGORIES),
                                        kind="commitment", amount=round(bu * rng.uniform(.05, .2), 2),
                                        txn_date=min(start, today).isoformat(),
                                        description="Open purchase order (synthetic)", **S), path)
        for title, f in (("Kickoff", 0), ("Design sign-off", .3), ("Fieldwork complete", .7), ("Final report", 1)):
            insert("milestones", dict(study_id=sid, title=title, due_date=(start + timedelta(days=int(du * f))).isoformat(),
                                      done=int(f * 100 <= pg and stt != "Planning"), **S), path)
    owners = sorted({s[4] for s in st})
    tpl = ["Finalize questionnaire", "Review vendor invoice", "Prepare steering committee deck", "Validate data quality checks",
           "Draft topline readout", "Confirm sample feasibility", "Renegotiate rate card", "Schedule stakeholder debrief"]
    for i in range(22):
        off = -rng.randint(3, 12) if i < 5 else rng.randint(-10, 25)
        insert("actions", dict(study_id=rng.choice(sids[:7] + sids[10:]), title=tpl[i % len(tpl)], owner=rng.choice(owners),
                               priority=rng.choice(PRIORITIES), due_date=(today + timedelta(days=off)).isoformat(),
                               status="Open" if i < 5 else rng.choice(["Done", "Done", "Open", "In Progress"]), **S), path)
    bodies = {"Note": "Working observation recorded during analysis.", "Meeting Summary": "Attendees aligned on scope, timing and next steps.",
              "Decision": "Team agreed to proceed with the recommended option.", "Deliverable": "Deliverable drafted and shared for review."}
    for i in range(16):
        k = NOTE_KINDS[i % 4]
        insert("notes", dict(study_id=sids[i % len(sids)], kind=k, title=f"{k}: {st[i % len(st)][0]}",
                             body=bodies[k] + " (synthetic demo record)",
                             note_date=(today - timedelta(days=rng.randint(1, 60))).isoformat(), **S), path)
    _exec(path, "INSERT OR REPLACE INTO meta(key,value) VALUES('seeded','1')")
    return True


def reset_demo(path=None):
    """Delete ALL data and reload the synthetic dataset."""
    init_db(path)
    for t in reversed(TABLES):
        _exec(path, f"DELETE FROM {t}")
    _exec(path, "DELETE FROM meta")
    return seed_if_empty(path)


def _seed_intel(path, today):
    """Synthetic market segments, competitors, findings and vendor reviews."""
    today = today or date.today()
    rng = random.Random(7)
    S = {"source": "synthetic"}
    sid = {r.name: r.id for r in fetch("studies", path).itertuples()}
    vend = {r.name: r.id for r in fetch("vendors", path).itertuples()}
    segs = [("SMB Onboarding Software", "North America", 5200, 1800, 140, 11.5, 8, [30, 22, 15]),
            ("Premium Pricing Tiers (SaaS)", "EMEA", 3800, 1250, 95, 8.2, 10, [26, 20, 14]),
            ("Rural Mobile Services", "India", 2600, 900, 70, 17.8, 3, [14, 9, 6]),
            ("Urban Consumer Concepts", "APAC", 6100, 2100, 160, 13.4, 5, [18, 16, 12]),
            ("Loyalty & Retention Platforms", "LATAM", 1900, 640, 45, 9.6, 4, [20, 15, 8]),
            ("Healthcare Provider Tools", "EMEA", 3300, 980, 60, 6.1, 7, [34, 24, 17])]
    pool = ["Northbeam", "Quillstone", "Vantora", "Zephyrix", "Brightwell", "Kestrel Labs", "Oakmere", "Tidalwave", "Ironleaf",
            "Solstice Co", "Marlowe", "Pavilion", "Halcyon", "Redfern", "Cobalt Row", "Fenwick", "Umbra", "Lattice"]
    seg_id, top_comp = {}, {}
    for i, (n, rg, tam, sam, som, g, own, sh) in enumerate(segs):
        seg_id[n] = insert("market_segments", dict(name=n, region=rg, base_year=today.year, tam=tam, sam=sam, som=som, growth_pct=g, **S), path)
        insert("competitors", dict(name="Our Brand", segment_id=seg_id[n], region=rg, is_own=1, market_share=own,
                                   price_index=round(rng.uniform(5.5, 8.5), 1), feature_score=round(rng.uniform(5, 7.5), 1),
                                   brand_score=round(rng.uniform(4, 6.5), 1), growth_pct=round(rng.uniform(2, 14), 1),
                                   notes="Own brand (synthetic)", **S), path)
        for j, share in enumerate(sh):
            cid = insert("competitors", dict(name=pool[i * 3 + j], segment_id=seg_id[n], region=rg, market_share=share,
                                       price_index=round(rng.uniform(3, 8), 1), feature_score=round(rng.uniform(5, 9), 1),
                                       brand_score=round(rng.uniform(5, 9), 1), growth_pct=round(rng.uniform(-2, 18), 1),
                                       notes="Competitor profile (synthetic)", **S), path)
            if j == 0:
                top_comp[n] = cid
    F = [("Premium Tier Pricing Conjoint", "Premium Pricing Tiers (SaaS)", "Willingness-to-pay peaks at the mid-premium bundle", "Analytics add-ons were valued ~18% above base; price sensitivity rises sharply beyond that point.", "Conjoint wave 2 (synthetic)", "Primary survey", "High", 1200, "Launch the mid-premium bundle; defer top-tier pricing.", "High", "Validated"),
         ("SMB Onboarding Journey Interviews", "SMB Onboarding Software", "Setup complexity is the main churn driver", "14 of 20 interviewees cited data-import friction in the first 30 days.", "Interview batch A (synthetic)", "Qualitative interviews", "Medium", 20, "Prioritise guided data-import tooling.", "High", "In Review"),
         ("India Rural Usage Survey", "Rural Mobile Services", "Prepaid weekly bundles dominate usage", "Over 70% of respondents buy prepaid weekly data bundles.", "Field survey (synthetic)", "Primary survey", "Medium", 860, "Design low-denomination weekly offers.", "Medium", "In Review"),
         ("India Rural Usage Survey", "Rural Mobile Services", "Fieldwork quality flags in regional splits", "Straight-lining rates exceed the benchmark in two states.", "Vendor QC report (synthetic)", "Vendor report", "Low", 860, "Re-contact a subset before relying on regional splits.", "High", "Draft"),
         ("APAC Concept Screening", "Urban Consumer Concepts", "Two of eight concepts clear the purchase-intent bar", "Concepts C3 and C7 exceed the 40% top-2-box threshold.", "Concept test topline (synthetic)", "Primary survey", "High", 1500, "Advance C3 and C7 to refinement.", "High", "Validated"),
         ("Brand Health Tracker Q4", None, "Consideration trails the category leader by 6 points", "Awareness is comparable but consideration lags.", "Tracker wave data (synthetic)", "Primary survey", "High", 2400, "Shift spend toward consideration drivers.", "Medium", "Validated"),
         ("LATAM Loyalty Behaviour Study", "Loyalty & Retention Platforms", "Tiered rewards may lift repeat purchase", "Directional signal from industry data; no primary test yet.", "Industry reports (synthetic)", "Secondary data", "Low", 0, "Run a primary pilot before committing investment.", "High", "Draft"),
         ("Healthcare Provider Needs Assessment", "Healthcare Provider Tools", "Workflow integration outranks price", "Specialists ranked EHR integration above licence cost.", "Expert panel (synthetic)", "Expert opinion", "Medium", 12, "Position the product on integration depth.", "Medium", "In Review"),
         ("Retail Shopper Ethnography", None, "In-store signage is underused", "Most observed shoppers did not read promotional signage.", "Field observation notes (synthetic)", "Qualitative interviews", "Medium", 40, "Test simplified shelf-edge messaging.", "Low", "Draft"),
         ("Sustainability Perception Survey", None, "Premium for sustainable packaging is modest", "Median accepted premium is below 5%.", "Online survey (synthetic)", "Primary survey", "Medium", 1100, "Avoid price premiums above 5% for sustainable packs.", "Medium", "Validated")]
    LINK = {"Willingness-to-pay peaks at the mid-premium bundle", "Workflow integration outranks price", "Tiered rewards may lift repeat purchase"}
    for st_, sg, t, f, es, et, cf, n, rec, im, ss in F:
        insert("findings", dict(study_id=sid.get(st_), segment_id=seg_id.get(sg), competitor_id=top_comp.get(sg) if t in LINK else None, title=t, finding=f, evidence_source=es, evidence_type=et,
                                confidence=cf, sample_size=n, recommendation=rec, impact=im, status=ss,
                                finding_date=(today - timedelta(days=rng.randint(2, 70))).isoformat(), **S), path)
    slope = {"Lumen Analytics": .1, "Atlas Panel Group": .25, "Helix Consumer Labs": .15, "Orbit Data Collection": -.3, "Solace Behavioral": -.2}
    for r in fetch("vendors", path).itertuples():
        if r.source != "synthetic":
            continue
        for m in range(6):
            v = {k: round(min(10, max(1, getattr(r, k) - slope.get(r.name, 0) * (5 - m) + rng.uniform(-.2, .2))), 1)
                 for k in ("quality", "delivery", "expertise", "cost_eff")}
            insert("vendor_reviews", dict(vendor_id=r.id, review_date=(today - timedelta(days=(5 - m) * 30)).isoformat(),
                                          comment="Periodic review (synthetic)", **v, **S), path)
    _exec(path, "INSERT OR REPLACE INTO meta(key,value) VALUES('seeded_intel','1')")


def seed_if_empty(path=None, today=None):
    """Load synthetic demo data once per dataset. Returns True if anything was seeded."""
    init_db(path)
    did = False
    if not _flag(path, "seeded"):
        _seed_core(path, today)
        did = True
    if not _flag(path, "seeded_intel"):
        _seed_intel(path, today)
        did = True
    return did
