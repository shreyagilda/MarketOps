"""Pure-pandas analytics: financials, schedule health, vendor scoring and rule-based insights."""
from datetime import date

import numpy as np
import pandas as pd

DEFAULT_WEIGHTS = {"quality": .35, "delivery": .25, "expertise": .20, "cost_eff": .20}
UTIL_WARN = 0.90          # budget utilisation warning level
SCHEDULE_GAP = 25         # points: elapsed timeline % minus reported progress %
HIGH_PTS, MED_PTS = 40, 20
V_HIGH_SCORE, V_MED_SCORE, V_HIGH_DIM, V_MED_DIM = 6.5, 7.5, 6.0, 6.0
CONCENTRATION = 0.35
ACTUAL_KINDS = ("invoice", "expense")
SEV = {"High": 0, "Medium": 1, "Info": 2}


def _d(s):
    return pd.to_datetime(s, errors="coerce")


def _today(t):
    return pd.Timestamp(t or date.today()).normalize()


def study_financials(studies, tx):
    """actual = invoices + expenses; committed = open commitments; forecast = actual + committed."""
    s = studies.copy()
    sums = (tx.groupby(["study_id", "kind"])["amount"].sum().unstack(fill_value=0)
            if not tx.empty else pd.DataFrame())
    sums = sums.reindex(columns=["commitment", "invoice", "expense"], fill_value=0).reindex(s["id"].values).fillna(0)
    s["committed"] = sums["commitment"].values.astype(float)
    s["actual"] = (sums["invoice"] + sums["expense"]).values.astype(float)
    s["forecast"] = s["actual"] + s["committed"]
    s["utilization"] = (s["actual"] / s["budget"].replace(0, np.nan)).fillna(0.0)
    s["remaining"] = s["budget"] - s["forecast"]
    return s


def study_health(s, ms, today=None):
    """Additive rule-based risk score per study (see Governance page for the rules)."""
    t = _today(today)
    s = s.copy()
    new = ["planned_pct", "schedule_gap", "overdue", "late_milestones", "risk_score", "risk_level", "at_risk", "risk_reasons"]
    if s.empty:
        for c in new:
            s[c] = pd.Series(dtype=float)
        return s
    st_, dl = _d(s.start_date), _d(s.deadline)
    span = (dl - st_).dt.days.clip(lower=1)
    s["planned_pct"] = (((t - st_).dt.days / span) * 100).clip(0, 100)
    s["schedule_gap"] = np.where(s.status == "Completed", 0.0, s.planned_pct - s.progress)
    s["overdue"] = (dl < t) & (s.status != "Completed")
    late = (ms[(~ms.done.astype(bool)) & (_d(ms.due_date) < t)].groupby("study_id").size()
            if not ms.empty else pd.Series(dtype=int))
    s["late_milestones"] = s["id"].map(late).fillna(0).astype(int)
    pts, why = [], []
    for r in s.itertuples():
        p, w = 0, []
        if r.status != "Completed":
            if r.overdue:
                p += 40; w.append("past deadline")
            if r.actual > r.budget:
                p += 40; w.append("actual spend exceeds budget")
            elif r.forecast > r.budget:
                p += 25; w.append("forecast exceeds budget")
            elif r.utilization > UTIL_WARN:
                p += 15; w.append(f"utilisation above {UTIL_WARN:.0%}")
            if r.schedule_gap > SCHEDULE_GAP:
                p += 25; w.append(f"progress {r.schedule_gap:.0f} pts behind timeline")
            if r.late_milestones:
                p += 10; w.append(f"{r.late_milestones} late milestone(s)")
            if r.status == "On Hold":
                p += 10; w.append("on hold")
        pts.append(p)
        why.append("; ".join(w) if w else "no rules triggered")
    s["risk_score"] = pts
    s["risk_level"] = ["High" if p >= HIGH_PTS else "Medium" if p >= MED_PTS else "Low" for p in pts]
    s["at_risk"] = s.risk_level.isin(["High", "Medium"]) & (s.status != "Completed")
    s["risk_reasons"] = why
    return s


def portfolio_view(d, today=None):
    return study_health(study_financials(d["studies"], d["transactions"]), d["milestones"], today)


def overdue_actions(a, today=None):
    return a[(a.status != "Done") & (_d(a.due_date) < _today(today))]


def kpis(h, a, today=None):
    bud, act = float(h.budget.sum()), float(h.actual.sum())
    return dict(total=len(h), active=int((h.status == "Active").sum()), budget=bud, actual=act,
                committed=float(h.committed.sum()), forecast=float(h.forecast.sum()),
                util=act / bud if bud else 0.0, overdue_actions=len(overdue_actions(a, today)),
                overdue_milestones=int(h.late_milestones.sum()), at_risk=int(h.at_risk.sum()),
                overdue_studies=int(h.overdue.sum()))


def monthly_spend(tx):
    a = tx[tx.kind.isin(ACTUAL_KINDS)]
    if a.empty:
        return pd.DataFrame(columns=["month", "spend", "cumulative"])
    m = a.assign(month=_d(a.txn_date).dt.strftime("%Y-%m")).groupby("month", as_index=False)["amount"].sum()
    m = m.rename(columns={"amount": "spend"})
    m["cumulative"] = m.spend.cumsum()
    return m


def vendor_scorecard(v, weights=None):
    w = dict(weights or DEFAULT_WEIGHTS)
    if any(x < 0 for x in w.values()) or sum(w.values()) <= 0:
        raise ValueError("Weights must be non-negative and sum to a positive number")
    tot = sum(w.values())
    d = v.copy()
    d["score"] = sum(d[k] * x / tot for k, x in w.items()).round(2)
    risk = []
    for r in d.itertuples():
        low = min(r.quality, r.delivery, r.expertise, r.cost_eff)
        if r.score < V_HIGH_SCORE or min(r.quality, r.delivery) < V_HIGH_DIM:
            risk.append("High")
        elif r.score < V_MED_SCORE or low < V_MED_DIM:
            risk.append("Medium")
        else:
            risk.append("Low")
    d["risk"] = risk
    d = d.sort_values("score", ascending=False).reset_index(drop=True)
    d["rank"] = d.score.rank(ascending=False, method="min").astype(int)
    return d


def generate_insights(h, vendors, tx, actions, today=None, seg=None, comp=None, findings=None, reviews=None):
    """Deterministic rules only. Every insight carries the rule that produced it."""
    out = []

    def add(cat, sev, title, finding, how):
        out.append(dict(category=cat, severity=sev, title=title, finding=finding, how=how))

    live = h[h.status != "Completed"]
    for r in live.itertuples():
        if r.actual > r.budget:
            add("Budget", "High", f"{r.name}: spend exceeds budget",
                f"Actual spend ${r.actual:,.0f} vs budget ${r.budget:,.0f} ({r.utilization:.0%}).",
                "Rule: actual (invoices + expenses) > budget.")
        elif r.forecast > r.budget:
            add("Budget", "Medium", f"{r.name}: forecast exceeds budget",
                f"Actual ${r.actual:,.0f} + open commitments ${r.committed:,.0f} = ${r.forecast:,.0f}, "
                f"${r.forecast - r.budget:,.0f} over budget.", "Rule: forecast > budget while actual <= budget.")
        elif r.utilization > UTIL_WARN:
            add("Budget", "Info", f"{r.name}: utilisation {r.utilization:.0%}",
                "Little headroom remains.", f"Rule: actual / budget > {UTIL_WARN:.0%}.")
        if r.overdue:
            add("Schedule", "High", f"{r.name}: past deadline",
                f"Deadline {r.deadline} has passed; reported progress is {r.progress}%.",
                "Rule: deadline < today and status != Completed.")
        elif r.schedule_gap > SCHEDULE_GAP:
            add("Schedule", "Medium", f"{r.name}: behind timeline",
                f"{r.planned_pct:.0f}% of the timeline has elapsed but progress is {r.progress}%.",
                f"Rule: elapsed timeline % - progress % > {SCHEDULE_GAP} points.")
    sc = vendor_scorecard(vendors) if not vendors.empty else vendors.assign(score=[], risk=[])
    for v in sc[sc.risk == "High"].itertuples():
        n = int((live.vendor_id == v.id).sum())
        add("Vendor", "High", f"{v.name}: high vendor risk",
            f"Weighted score {v.score:.1f}/10 (quality {v.quality:g}, delivery {v.delivery:g}); assigned to {n} live stud{'y' if n == 1 else 'ies'}.",
            f"Rule: weighted score < {V_HIGH_SCORE} or quality/delivery < {V_HIGH_DIM:g}.")
    act = tx[tx.kind.isin(ACTUAL_KINDS)]
    if not act.empty:
        byv = act.dropna(subset=["vendor_id"]).groupby("vendor_id").amount.sum()
        if len(byv) and byv.max() / act.amount.sum() > CONCENTRATION:
            nm = vendors.set_index("id").name.get(byv.idxmax(), "Unknown vendor")
            add("Vendor", "Info", f"Spend concentration: {nm}",
                f"{byv.max() / act.amount.sum():.0%} of actual spend is invoiced by one vendor.",
                f"Rule: single-vendor share of actual spend > {CONCENTRATION:.0%}.")
        cat = act.groupby("category").amount.sum()
        add("Portfolio", "Info", f"Largest cost category: {cat.idxmax()}",
            f"{cat.max() / cat.sum():.0%} of actual spend (${cat.max():,.0f}).", "Descriptive: category with the highest actual spend.")
    bud = live.budget.sum()
    if bud > 0:
        sp, pg = live.actual.sum() / bud, (live.budget * live.progress).sum() / bud / 100
        if sp - pg > .15:
            add("Portfolio", "Medium", "Spend is running ahead of delivery",
                f"Live studies have used {sp:.0%} of budget but are {pg:.0%} complete (budget-weighted).",
                "Rule: budget-weighted spend % - budget-weighted progress % > 15 points.")
    od = overdue_actions(actions, today)
    for o, n in od.groupby("owner").size().items():
        if n >= 2:
            add("Delivery", "Medium", f"{o} has {n} overdue actions", "Open actions past their due date.",
                "Rule: >= 2 actions per owner with status != Done and due date < today.")
    if len(od):
        add("Delivery", "Info", f"{len(od)} overdue action items portfolio-wide", "See Research Workspace for details.",
            "Count of actions with status != Done and due date < today.")
    if seg is not None and comp is not None and findings is not None and not seg.empty:
        op = opportunity_scores(seg, comp, findings)
        t = op.iloc[0]
        add("Opportunity", "Info", f"Top opportunity: {t['name']}",
            f"Score {t.score:.0f}/100 ({t.tier}); SAM ${t.sam:,.0f}M growing {t.growth_pct:.1f}% p.a. with competitive intensity {t.intensity:.0%}.",
            "Rule: weighted blend of market size, growth, low competitive intensity and evidence confidence (see Governance).")
        for r in op[op.evidence_gap].itertuples():
            add("Opportunity", "Medium", f"{r.name}: attractive but thinly evidenced",
                f"Score {r.score:.0f}/100 but evidence strength is {r.evidence:.0%} from {r.n_findings} finding(s).",
                f"Rule: opportunity score >= {OPP_VALIDATE} and mean confidence weight < 0.5.")
        names = seg.set_index("id").name
        for r in own_vs_peers(comp).itertuples():
            if r.price_gap > 1.5 and r.feature_gap < 0:
                add("Competition", "Medium", f"{names.get(r.segment_id, 'Segment')}: priced above peers, trails on features",
                    f"Own price index +{r.price_gap:.1f} vs peers while feature score is {r.feature_gap:.1f}.",
                    "Rule: own price index - peer mean > 1.5 and own feature score - peer mean < 0.")
    if seg is not None and comp is not None and not comp.empty:
        sn_ = seg.set_index("id").name
        for r in share_check(comp).itertuples():
            if r.status == "Over-allocated":
                add("Data quality", "Medium", f"{sn_.get(r.segment_id, 'Segment')}: competitor shares total {r.total_share:.0f}%",
                    f"Shares exceed 100% by {-r.unallocated:.1f} pts, so share-based metrics are unreliable.",
                    "Rule: sum of tracked market shares in a segment > 100%.")
    if findings is not None and not findings.empty:
        n_orph = int((trace_links(findings) == 0).sum())
        if n_orph:
            add("Evidence", "Medium", f"{n_orph} finding(s) not linked to any study, segment or competitor",
                "Orphaned findings cannot be traced to the research that produced them.", "Rule: study, segment and competitor links are all empty.")
    if findings is not None and not findings.empty:
        for r in findings[(findings.impact == "High") & (findings.confidence == "Low")].itertuples():
            add("Evidence", "Medium", f"High-impact finding on weak evidence: {r.title}",
                f"Evidence: {r.evidence_source} ({r.evidence_type}, n={r.sample_size}).",
                "Rule: impact = High and confidence = Low.")
    if reviews is not None and not reviews.empty:
        ts = vendor_trend_summary(reviews, vendors)
        for r in ts[ts.trend == "Declining"].itertuples():
            add("Vendor", "Medium", f"{r.name}: performance declining",
                f"Review score moved {r.delta:+.1f} (earlier {r.earlier:.1f} -> recent {r.recent:.1f}).",
                f"Rule: mean of latest reviews minus mean of earliest reviews <= -{TREND_DELTA}.")
    if not any(i["severity"] in ("High", "Medium") for i in out):
        add("Portfolio", "Info", "No material risks detected", "No High/Medium rules were triggered.", "All rules evaluated; none fired.")
    return sorted(out, key=lambda i: SEV[i["severity"]])


def management_summary(h, k, ins):
    if h.empty:
        return "No studies are recorded yet."
    hi = [i["title"] for i in ins if i["severity"] == "High"]
    return (f"The portfolio holds **{k['total']}** studies (**{k['active']}** active) with a combined budget of "
            f"**${k['budget']:,.0f}**. Actual spend is **${k['actual']:,.0f}** ({k['util']:.0%}); open commitments lift forecast spend to "
            f"**${k['forecast']:,.0f}**.\n\n**{k['at_risk']}** non-completed studies are flagged at risk, **{k['overdue_studies']}** are past deadline "
            f"and **{k['overdue_actions']}** action items are overdue.\n\n"
            + (f"High-severity findings: {'; '.join(hi[:4])}." if hi else "No high-severity findings were triggered."))


# ---------------- market intelligence, findings and vendor trends ----------------
CONF_W = {"Low": .3, "Medium": .6, "High": 1.0}
IMPACT_W = {"Low": 1, "Medium": 2, "High": 3}
OPP_WEIGHTS = {"size": .3, "growth": .3, "competition": .2, "evidence": .2}
OPP_PURSUE, OPP_VALIDATE = 60, 45
TREND_DELTA = 0.3


def _norm_w(w, default):
    w = dict(w or default)
    if any(x < 0 for x in w.values()) or sum(w.values()) <= 0:
        raise ValueError("Weights must be non-negative and sum to a positive number")
    return w, sum(w.values())


def project_sam(seg, years=5):
    """Compound the serviceable market forward: sam * (1 + growth)^t."""
    rows = [dict(segment=r.name, year=int(r.base_year) + t, sam=r.sam * (1 + r.growth_pct / 100) ** t)
            for r in seg.itertuples() for t in range(years + 1)]
    return pd.DataFrame(rows, columns=["segment", "year", "sam"])


def segment_competition(comp):
    cols = ["segment_id", "total_share", "n_players", "hhi", "whitespace", "intensity"]
    c = comp.dropna(subset=["segment_id"])
    if c.empty:
        return pd.DataFrame(columns=cols)
    g = c.groupby("segment_id").agg(total_share=("market_share", "sum"), n_players=("market_share", "size"),
                                    hhi=("market_share", lambda x: float((x ** 2).sum()))).reset_index()
    g["whitespace"] = (100 - g.total_share).clip(lower=0)
    g["intensity"] = 0.5 * g.total_share.clip(upper=100) / 100 + 0.5 * (g.hhi / 2500).clip(upper=1)
    return g[cols]


def own_vs_peers(comp):
    rows = []
    for sid, g in comp.groupby("segment_id"):
        own, peers = g[g.is_own == 1], g[g.is_own != 1]
        if own.empty or peers.empty:
            continue
        rows.append(dict(segment_id=sid, own_share=own.market_share.sum(), peer_share=peers.market_share.mean(),
                         price_gap=own.price_index.mean() - peers.price_index.mean(),
                         feature_gap=own.feature_score.mean() - peers.feature_score.mean(),
                         brand_gap=own.brand_score.mean() - peers.brand_score.mean()))
    return pd.DataFrame(rows, columns=["segment_id", "own_share", "peer_share", "price_gap", "feature_gap", "brand_gap"])


def opportunity_scores(seg, comp, findings, weights=None):
    """0-100 score = weighted size, growth, white space and evidence strength (each scaled 0-1)."""
    w, tot = _norm_w(weights, OPP_WEIGHTS)
    d = seg.copy()
    new = ["whitespace", "intensity", "evidence", "n_findings", "score", "tier", "evidence_gap", "rank"] + [k + "_pts" for k in w]
    if d.empty:
        for c in new:
            d[c] = pd.Series(dtype=float)
        return d
    sc = segment_competition(comp).set_index("segment_id")
    d["whitespace"] = d["id"].map(sc.whitespace).fillna(50.0)
    d["intensity"] = d["id"].map(sc.intensity).fillna(0.5)
    f = findings.dropna(subset=["segment_id"])
    d["evidence"] = d["id"].map(f.assign(w=f.confidence.map(CONF_W)).groupby("segment_id").w.mean()).fillna(0.0)
    d["n_findings"] = d["id"].map(f.groupby("segment_id").size()).fillna(0).astype(int)
    size = d.sam / d.sam.max() if d.sam.max() > 0 else d.sam * 0
    parts = dict(size=size, growth=d.growth_pct.clip(0, 30) / 30, competition=1 - d.intensity, evidence=d.evidence)
    for k in parts:
        d[k + "_pts"] = (100 * parts[k] * w[k] / tot).round(1)
    d["score"] = (100 * sum(parts[k] * w[k] for k in parts) / tot).round(1)
    d["tier"] = ["Pursue" if s >= OPP_PURSUE else "Validate" if s >= OPP_VALIDATE else "Monitor" for s in d.score]
    d["evidence_gap"] = (d.score >= OPP_VALIDATE) & (d.evidence < .5)
    d = d.sort_values("score", ascending=False).reset_index(drop=True)
    d["rank"] = d.score.rank(ascending=False, method="min").astype(int)
    return d


def recommendation_priority(f):
    d = f[f.recommendation.str.strip() != ""].copy()
    d["priority"] = (d.impact.map(IMPACT_W) * d.confidence.map(CONF_W)).round(2)
    d["readiness"] = ["Validate first" if c == "Low" else "Ready to act" if (c == "High" and i != "Low") else "Review"
                      for c, i in zip(d.confidence, d.impact)]
    return d.sort_values("priority", ascending=False)


def vendor_review_scores(reviews, weights=None):
    w, tot = _norm_w(weights, DEFAULT_WEIGHTS)
    r = reviews.copy()
    r["score"] = sum(r[k] * x / tot for k, x in w.items()).round(2)
    r["review_date"] = _d(r.review_date)
    return r.sort_values(["vendor_id", "review_date"])


def vendor_trend_summary(reviews, vendors, weights=None):
    """Mean of the latest reviews minus mean of the earliest (2 each when >= 4 reviews, else 1)."""
    r, rows = vendor_review_scores(reviews, weights), []
    for vid, g in r.groupby("vendor_id"):
        s = g.score.values
        n = len(s)
        if n < 2:
            rows.append(dict(vendor_id=vid, reviews=n, earlier=np.nan, recent=s[-1], delta=np.nan, trend="Insufficient data"))
            continue
        k = 2 if n >= 4 else 1
        e, rc = s[:k].mean(), s[-k:].mean()
        dl = rc - e
        rows.append(dict(vendor_id=vid, reviews=n, earlier=e, recent=rc, delta=dl,
                         trend="Improving" if dl >= TREND_DELTA else "Declining" if dl <= -TREND_DELTA else "Stable"))
    out = pd.DataFrame(rows, columns=["vendor_id", "reviews", "earlier", "recent", "delta", "trend"])
    return out.merge(vendors[["id", "name"]].rename(columns={"id": "vendor_id"}), on="vendor_id", how="left")


def share_check(comp):
    """Compare tracked competitor shares per segment with 100%. unallocated < 0 means over-allocated."""
    cols = ["segment_id", "total_share", "unallocated", "status"]
    sc = segment_competition(comp)
    if sc.empty:
        return pd.DataFrame(columns=cols)
    sc["unallocated"] = 100 - sc.total_share
    sc["status"] = ["Over-allocated" if t > 100.05 else "Fully allocated" if t >= 99.95 else "Under-allocated" for t in sc.total_share]
    return sc[cols]


def trace_links(f):
    return f.reindex(columns=["study_id", "segment_id", "competitor_id"]).notna().sum(axis=1)


def traceability(f, studies, seg, comp):
    """Attach linked names and a trace level: Full (>= 2 links), Partial (1), Orphan (0)."""
    d = f.copy()
    for col, df_, nm in (("study_id", studies, "study"), ("segment_id", seg, "segment"), ("competitor_id", comp, "competitor")):
        d[nm] = d[col].map(df_.set_index("id").name) if col in d else None
    d["links"] = trace_links(d)
    d["trace"] = ["Full" if n >= 2 else "Partial" if n == 1 else "Orphan" for n in d.links]
    d["chain"] = [" → ".join(p for p in (f"Source: {r.evidence_source}", f"Study: {r.study}" if pd.notna(r.study) else "",
                                         f"Segment: {r.segment}" if pd.notna(r.segment) else "",
                                         f"Competitor: {r.competitor}" if pd.notna(r.competitor) else "") if p) for r in d.itertuples()]
    return d
