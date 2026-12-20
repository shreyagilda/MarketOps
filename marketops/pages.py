"""Page renderers. Each function reads from SQLite, calls analytics, and draws UI."""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from . import analytics as an
from . import db, ui

CC = st.column_config
SRC_COL = {"source": dict(kind="sel", options=db.SRC, index=1, label="Data provenance")}


def load():
    return {t: db.fetch(t) for t in db.TABLES}


def _names(df, col="name", none=True):
    m = {0: "— None —"} if none else {}
    m.update(dict(zip(df["id"], df[col])))
    return m


def _ins(d, h):
    return an.generate_insights(h, d["vendors"], d["transactions"], d["actions"], seg=d["market_segments"],
                                comp=d["competitors"], findings=d["findings"], reviews=d["vendor_reviews"])


def _share_msg(r, name=""):
    if r.status == "Over-allocated":
        st.warning(f"{name}Tracked competitor shares total {r.total_share:.1f}%, over by {-r.unallocated:.1f} pts. Review the share inputs.")
    elif r.status == "Under-allocated":
        st.info(f"{name}{r.unallocated:.1f}% of the segment is unallocated (not attributed to any tracked player).")


def _short(s, n=24):
    return s if len(s) <= n else s[:n - 1] + "…"


# ---------------------------------------------------------------- dashboard
def dashboard():
    ui.header("Executive Dashboard", "Portfolio health, spend and priority alerts — computed live from the database.")
    d = load()
    if d["studies"].empty:
        return ui.empty("No studies yet. Create one under Research Portfolio to populate the dashboard.")
    h = an.portfolio_view(d)
    k = an.kpis(h, d["actions"])
    c = st.columns(5)
    ui.kpi(c[0], "Active studies", k["active"], f"{k['total']} studies in portfolio")
    ui.kpi(c[1], "Total budget", ui.money(k["budget"]), f"Forecast {ui.money(k['forecast'])}")
    ui.kpi(c[2], "Actual spend", ui.money(k["actual"]), f"{k['util']:.0%} of budget", "bad" if k["util"] > 1 else "warn" if k["util"] > an.UTIL_WARN else "good")
    ui.kpi(c[3], "Overdue tasks", k["overdue_actions"], f"{k['overdue_milestones']} late milestones", "bad" if k["overdue_actions"] else "good")
    ui.kpi(c[4], "At-risk projects", k["at_risk"], f"{k['overdue_studies']} past deadline", "bad" if k["at_risk"] else "good")
    a, b = st.columns(2)
    cnt = h.status.value_counts().reindex(list(db.STATUSES), fill_value=0)
    f = go.Figure(go.Bar(x=cnt.values, y=cnt.index, orientation="h", marker_color=ui.PAL[0]))
    f.update_yaxes(autorange="reversed")
    f.update_layout(title="Research pipeline (studies by status)")
    a.plotly_chart(ui.style(f))
    m = an.monthly_spend(d["transactions"])
    f = go.Figure()
    f.add_bar(x=m.month, y=m.spend, name="Monthly spend", marker_color=ui.PAL[0])
    f.add_scatter(x=m.month, y=m.cumulative, name="Cumulative", yaxis="y2", line=dict(color=ui.PAL[1], width=3))
    f.update_layout(title="Spending trend (invoices + expenses)", yaxis2=dict(overlaying="y", side="right", showgrid=False))
    b.plotly_chart(ui.style(f))
    a, b = st.columns([3, 2])
    live = h[h.status != "Completed"]
    f = go.Figure()
    for col, nm, colr in (("budget", "Budget", "#3a4a6b"), ("actual", "Actual", ui.PAL[0]), ("forecast", "Forecast", ui.PAL[2])):
        f.add_bar(x=[_short(x) for x in live.name], y=live[col], name=nm, marker_color=colr)
    f.update_layout(title="Budget vs actual vs forecast (live studies)", barmode="group")
    a.plotly_chart(ui.style(f, 360))
    with b:
        st.markdown("**Priority alerts**")
        ins = [i for i in _ins(d, h) if i["severity"] == "High"]
        for i in ins[:5]:
            ui.alert(i["severity"], i["title"], i["finding"])
        if not ins:
            ui.empty("No high-severity alerts.")
    st.markdown("**At-risk studies**")
    r = h[h.at_risk].sort_values("risk_score", ascending=False)
    if r.empty:
        ui.empty("No studies are currently at risk.")
    else:
        st.dataframe(r[["name", "owner", "status", "risk_level", "progress", "utilization", "risk_reasons"]], hide_index=True,
                     column_config={"progress": CC.ProgressColumn("Progress", min_value=0, max_value=100, format="%d%%"),
                                    "utilization": CC.NumberColumn("Utilisation", format="percent")})


# ---------------------------------------------------------------- portfolio
def portfolio():
    ui.header("Research Portfolio", "Studies, methodology, ownership, milestones and progress.")
    d = load()
    S, V = d["studies"], d["vendors"]
    t1, t2, t3 = st.tabs(["Studies", "Milestones", "Manage studies"])
    h = an.portfolio_view(d)
    with t1:
        if S.empty:
            ui.empty("No studies yet. Use the Manage studies tab to create the first one.")
        else:
            c = st.columns(4)
            fs = c[0].multiselect("Status", db.STATUSES)
            fr = c[1].multiselect("Region", sorted(S.region.unique()))
            fo = c[2].multiselect("Owner", sorted(S.owner.unique()))
            q = c[3].text_input("Search name / objective")
            v = h.copy()
            if fs: v = v[v.status.isin(fs)]
            if fr: v = v[v.region.isin(fr)]
            if fo: v = v[v.owner.isin(fo)]
            if q: v = v[v.name.str.contains(q, case=False) | v.objective.str.contains(q, case=False)]
            if v.empty:
                ui.empty("No studies match the current filters.")
            else:
                st.dataframe(v[["name", "methodology", "region", "owner", "status", "priority", "progress", "budget", "deadline", "risk_level", "source"]],
                             hide_index=True, column_config={"progress": CC.ProgressColumn("Progress", min_value=0, max_value=100, format="%d%%"),
                                                            "budget": CC.NumberColumn("Budget", format="$%d")})
                sel = st.selectbox("Study detail", list(v["id"]), format_func=lambda i: v.set_index("id").name[i])
                r = h[h.id == sel].iloc[0]
                vn = _names(V).get(int(r.vendor_id), "— None —") if pd.notna(r.vendor_id) else "— None —"
                c = st.columns(4)
                ui.kpi(c[0], "Budget", ui.money(r.budget), f"Forecast {ui.money(r.forecast)}")
                ui.kpi(c[1], "Utilisation", f"{r.utilization:.0%}", f"Actual {ui.money(r.actual)}", "bad" if r.actual > r.budget else "good")
                ui.kpi(c[2], "Risk", r.risk_level, r.risk_reasons[:60], {"High": "bad", "Medium": "warn"}.get(r.risk_level, "good"))
                ui.kpi(c[3], "Lead vendor", vn, f"Deadline {r.deadline}")
                st.markdown(f"**Objective:** {r.objective or '—'}")
    with t2:
        M = d["milestones"].merge(S[["id", "name"]].rename(columns={"id": "study_id", "name": "study"}), on="study_id", how="left")
        if M.empty:
            ui.empty("No milestones recorded.")
        else:
            st.dataframe(M[["study", "title", "due_date", "done", "source"]], hide_index=True,
                         column_config={"done": CC.CheckboxColumn("Done", disabled=True)})
        if S.empty:
            ui.empty("Create a study before adding milestones.")
        else:
            ui.crud("milestones", "milestone", {"study_id": dict(kind="fk", options=_names(S, none=False), label="Study"),
                                                "title": dict(kind="text", req=1), "due_date": dict(kind="date"),
                                                "done": dict(kind="bool", label="Completed"), **SRC_COL},
                    d["milestones"].assign(label=lambda x: x.title), "label")
    with t3:
        ven = _names(V)
        specs = {"name": dict(kind="text", req=1, label="Study name"), "objective": dict(kind="area"),
                 "methodology": dict(kind="sel", options=db.METHODS), "region": dict(kind="sel", options=db.REGIONS),
                 "owner": dict(kind="text", req=1), "budget": dict(kind="num", step=1000.0),
                 "start_date": dict(kind="date"), "deadline": dict(kind="date"),
                 "status": dict(kind="sel", options=db.STATUSES), "priority": dict(kind="sel", options=db.PRIORITIES, index=1),
                 "progress": dict(kind="slider", min=0, max=100), "vendor_id": dict(kind="fk", options=ven, label="Lead vendor"), **SRC_COL}
        ui.crud("studies", "study", specs, S, "name",
                validate=lambda v: "Deadline cannot be before the start date." if v["deadline"] < v["start_date"] else None)


# ---------------------------------------------------------------- vendors
def vendors():
    ui.header("Vendor Intelligence", "Weighted scorecards, rankings, comparisons and risk indicators.")
    d = load()
    V = d["vendors"]
    t1, t2, t4, t3 = st.tabs(["Scorecard", "Compare", "Performance trends", "Manage vendors"])
    with t1:
        if V.empty:
            ui.empty("No vendors yet.")
        else:
            with st.expander("Scoring weights (re-weights the ranking live)"):
                c = st.columns(4)
                w = {k: c[i].slider(k.replace("_", " ").title(), 0, 100, int(x * 100)) for i, (k, x) in enumerate(an.DEFAULT_WEIGHTS.items())}
            try:
                sc = an.vendor_scorecard(V, w)
            except ValueError as e:
                return st.error(str(e))
            spend = d["transactions"][d["transactions"].kind.isin(an.ACTUAL_KINDS)].groupby("vendor_id").amount.sum()
            sc["invoiced_spend"] = sc["id"].map(spend).fillna(0)
            sc["studies"] = sc["id"].map(d["studies"].groupby("vendor_id").size()).fillna(0).astype(int)
            ts = an.vendor_trend_summary(d["vendor_reviews"], V, w) if not d["vendor_reviews"].empty else None
            sc["trend"] = sc["id"].map(ts.set_index("vendor_id").trend).fillna("No reviews") if ts is not None else "No reviews"
            c = st.columns(3)
            ui.kpi(c[0], "Vendors", len(sc), f"{(sc.risk == 'High').sum()} high risk", "bad" if (sc.risk == "High").any() else "good")
            ui.kpi(c[1], "Top ranked", sc.iloc[0]["name"], f"Score {sc.iloc[0].score:.2f} / 10")
            ui.kpi(c[2], "Average score", f"{sc.score.mean():.2f}", "weighted, 0–10")
            st.dataframe(sc[["rank", "name", "specialty", "region", "quality", "delivery", "expertise", "cost_eff", "score", "trend", "risk", "studies", "invoiced_spend", "source"]],
                         hide_index=True, column_config={"score": CC.ProgressColumn("Score", min_value=0, max_value=10, format="%.2f"),
                                                        "invoiced_spend": CC.NumberColumn("Invoiced", format="$%d")})
            f = go.Figure(go.Bar(x=sc.score, y=sc.name, orientation="h", marker_color=[ui.TONE[r] for r in sc.risk]))
            f.update_yaxes(autorange="reversed")
            f.update_layout(title="Weighted score by vendor (colour = risk level)")
            st.plotly_chart(ui.style(f, 360))
    with t2:
        if len(V) < 2:
            ui.empty("Add at least two vendors to compare them.")
        else:
            pick = st.multiselect("Vendors (2–4)", list(V.name), default=list(V.name)[:3], max_selections=4)
            if len(pick) < 2:
                ui.empty("Select at least two vendors.")
            else:
                dims = ["quality", "delivery", "expertise", "cost_eff"]
                f = go.Figure()
                for n in pick:
                    r = V[V.name == n].iloc[0]
                    f.add_scatterpolar(r=[r[x] for x in dims] + [r[dims[0]]], theta=["Quality", "Delivery", "Expertise", "Cost-effectiveness", "Quality"], name=n, fill="toself", opacity=.55)
                f.update_layout(polar=dict(radialaxis=dict(range=[0, 10], gridcolor="#1c2a47"), bgcolor="rgba(0,0,0,0)", angularaxis=dict(gridcolor="#1c2a47")))
                st.plotly_chart(ui.style(f, 420))
    with t3:
        sp = {k: dict(kind="fslider", min=1.0, max=10.0, default=5.0, label=l) for k, l in
              (("quality", "Quality (1–10)"), ("delivery", "Delivery (1–10)"), ("expertise", "Expertise (1–10)"), ("cost_eff", "Cost-effectiveness (1–10)"))}
        ui.crud("vendors", "vendor", {"name": dict(kind="text", req=1), "specialty": dict(kind="text"), "region": dict(kind="sel", options=db.REGIONS), **sp, **SRC_COL}, V, "name")
    with t4:
        R = d["vendor_reviews"]
        if R.empty or V.empty:
            ui.empty("No performance reviews yet. Add periodic reviews below to build trend lines.")
        else:
            rs = an.vendor_review_scores(R).merge(V[["id", "name"]].rename(columns={"id": "vendor_id"}), on="vendor_id")
            pick = st.multiselect("Vendors", list(V.name), default=list(V.name)[:4], key="trend_pick")
            f = go.Figure()
            for n in pick:
                x = rs[rs.name == n]
                f.add_scatter(x=x.review_date, y=x.score, name=n, mode="lines+markers")
            f.update_layout(title="Weighted review score over time (default weights)", yaxis=dict(range=[1, 10]))
            st.plotly_chart(ui.style(f, 380))
            ts = an.vendor_trend_summary(R, V)
            st.dataframe(ts[["name", "reviews", "earlier", "recent", "delta", "trend"]], hide_index=True,
                         column_config={x: CC.NumberColumn(x.title(), format="%.2f") for x in ("earlier", "recent", "delta")})
        if V.empty:
            ui.empty("Add a vendor before recording reviews.")
        else:
            vn = _names(V, none=False)
            ui.crud("vendor_reviews", "review", {"vendor_id": dict(kind="fk", options=vn, label="Vendor"), "study_id": dict(kind="fk", options=_names(d["studies"])),
                    "review_date": dict(kind="date"), **{k: dict(kind="fslider", min=1.0, max=10.0, default=5.0, label=l) for k, l in
                    (("quality", "Quality"), ("delivery", "Delivery"), ("expertise", "Expertise"), ("cost_eff", "Cost-effectiveness"))},
                    "comment": dict(kind="text"), **SRC_COL}, R.assign(label=lambda x: x.vendor_id.map(vn).fillna("?") + " · " + x.review_date), "label")


# ---------------------------------------------------------------- budget
def budget():
    ui.header("Budget & Procurement", "Study budgets, commitments, invoices, expenses and overspend alerts.")
    d = load()
    S, T = d["studies"], d["transactions"]
    if S.empty:
        return ui.empty("Create a study first; budgets and transactions attach to studies.")
    f = an.study_financials(S, T)
    c = st.columns(4)
    ui.kpi(c[0], "Total budget", ui.money(f.budget.sum()))
    ui.kpi(c[1], "Actual spend", ui.money(f.actual.sum()), "invoices + expenses")
    ui.kpi(c[2], "Open commitments", ui.money(f.committed.sum()), "not yet invoiced", "warn")
    over = f[(f.forecast > f.budget) & (f.status != "Completed")]
    ui.kpi(c[3], "Overspend alerts", len(over), "live studies forecast over budget", "bad" if len(over) else "good")
    t1, t2 = st.tabs(["Analysis", "Transactions"])
    with t1:
        for r in over.itertuples():
            ui.alert("High" if r.actual > r.budget else "Medium", r.name, f"Budget ${r.budget:,.0f} · actual ${r.actual:,.0f} · forecast ${r.forecast:,.0f}")
        st.dataframe(f[["name", "status", "budget", "actual", "committed", "forecast", "remaining", "utilization"]], hide_index=True,
                     column_config={"utilization": CC.ProgressColumn("Utilisation", min_value=0, max_value=1.5, format="percent"),
                                    **{x: CC.NumberColumn(x.title(), format="$%d") for x in ("budget", "actual", "committed", "forecast", "remaining")}})
        a = T[T.kind.isin(an.ACTUAL_KINDS)]
        if a.empty:
            ui.empty("No actual spend recorded yet.")
        else:
            g = a.groupby(["category", "kind"], as_index=False).amount.sum()
            fig = go.Figure()
            for kd, col in zip(an.ACTUAL_KINDS, ui.PAL):
                x = g[g.kind == kd]
                fig.add_bar(x=x.category, y=x.amount, name=kd.title(), marker_color=col)
            fig.update_layout(title="Actual spend by category", barmode="stack")
            st.plotly_chart(ui.style(fig))
    with t2:
        m = T.merge(S[["id", "name"]].rename(columns={"id": "study_id", "name": "study"}), on="study_id", how="left")
        if m.empty:
            ui.empty("No transactions recorded.")
        else:
            kinds = st.multiselect("Kind", db.KINDS, default=list(db.KINDS))
            st.dataframe(m[m.kind.isin(kinds)][["txn_date", "study", "kind", "category", "amount", "description", "source"]], hide_index=True,
                         column_config={"amount": CC.NumberColumn("Amount", format="$%.2f")})
        specs = {"study_id": dict(kind="fk", options=_names(S, none=False), label="Study"),
                 "vendor_id": dict(kind="fk", options=_names(d["vendors"]), label="Vendor"),
                 "kind": dict(kind="sel", options=db.KINDS, index=1), "category": dict(kind="sel", options=db.CATEGORIES),
                 "amount": dict(kind="num", step=100.0, default=1000.0), "txn_date": dict(kind="date"),
                 "description": dict(kind="text"), **SRC_COL}
        ui.crud("transactions", "transaction", specs, T.assign(label=lambda x: x.kind + " $" + x.amount.round(0).astype(int).astype(str) + " " + x.category), "label",
                validate=lambda v: "Amount must be greater than zero." if v["amount"] <= 0 else None)


# ---------------------------------------------------------------- insights
def insights():
    ui.header("Insights Studio", "Rule-based findings and management summary. Deterministic — no AI model is involved.")
    d = load()
    if d["studies"].empty:
        return ui.empty("Insights need study data. Create studies first.")
    h = an.portfolio_view(d)
    ins = _ins(d, h)
    ui.note("Every finding below is produced by a fixed threshold rule applied to database records. Expand <b>How was this generated?</b> to see the rule and thresholds.")
    st.markdown("#### Management summary")
    st.markdown(an.management_summary(h, an.kpis(h, d["actions"]), ins))
    c = st.columns(2)
    sev = c[0].multiselect("Severity", list(an.SEV), default=list(an.SEV))
    cat = c[1].multiselect("Category", sorted({i["category"] for i in ins}), default=sorted({i["category"] for i in ins}))
    shown = [i for i in ins if i["severity"] in sev and i["category"] in cat]
    if not shown:
        ui.empty("No insights match the selected filters.")
    for i in shown:
        ui.alert(i["severity"], f"{i['category']} · {i['title']}", i["finding"])
        with st.expander("How was this generated?"):
            st.write(i["how"])


# ---------------------------------------------------------------- workspace
def workspace():
    ui.header("Research Workspace", "Notes, meeting summaries, decisions, deliverables and action items.")
    d = load()
    S = d["studies"]
    sn = _names(S)
    t1, t2 = st.tabs(["Notes & decisions", "Action items"])
    with t1:
        N = d["notes"]
        if N.empty:
            ui.empty("No notes yet.")
        else:
            kinds = st.multiselect("Type", db.NOTE_KINDS, default=list(db.NOTE_KINDS))
            for r in N[N.kind.isin(kinds)].sort_values("note_date", ascending=False).itertuples():
                with st.expander(f"{r.note_date} · {r.kind} · {r.title}"):
                    st.write(r.body or "—")
                    st.caption(f"Study: {sn.get(int(r.study_id), '—') if pd.notna(r.study_id) else '—'} · Provenance: {r.source}")
        ui.crud("notes", "note", {"study_id": dict(kind="fk", options=sn, label="Study"), "kind": dict(kind="sel", options=db.NOTE_KINDS),
                                  "title": dict(kind="text", req=1), "body": dict(kind="area", label="Content"), "note_date": dict(kind="date"), **SRC_COL}, N, "title")
    with t2:
        A = d["actions"]
        if A.empty:
            ui.empty("No action items yet.")
        else:
            od = an.overdue_actions(A)
            c = st.columns(3)
            ui.kpi(c[0], "Open items", int((A.status != "Done").sum()))
            ui.kpi(c[1], "Overdue", len(od), "past due and not done", "bad" if len(od) else "good")
            ui.kpi(c[2], "Completed", int((A.status == "Done").sum()), tone="good")
            v = A.assign(study=A.study_id.map(sn), overdue=A.index.isin(od.index)).sort_values("due_date")
            st.dataframe(v[["title", "study", "owner", "priority", "due_date", "status", "overdue", "source"]], hide_index=True)
        ui.crud("actions", "action", {"study_id": dict(kind="fk", options=sn, label="Study"), "title": dict(kind="text", req=1),
                                      "owner": dict(kind="text", req=1), "priority": dict(kind="sel", options=db.PRIORITIES, index=1),
                                      "due_date": dict(kind="date"), "status": dict(kind="sel", options=db.ACTION_STATUS), **SRC_COL}, A, "title")


# ---------------------------------------------------------------- governance
def governance():
    ui.header("Methodology & Governance", "How every metric is calculated, what it assumes, and where the data came from.")
    d = load()
    t1, t2, t3 = st.tabs(["Metrics & formulas", "Assumptions & limitations", "Data provenance"])
    with t1:
        w = an.DEFAULT_WEIGHTS
        st.markdown(f"""
**Financials** — `actual = invoices + expenses` · `committed = open commitments (POs not yet invoiced)` · `forecast = actual + committed` · `utilisation = actual ÷ budget`.

**Study risk score (additive)** — past deadline **+40**; actual > budget **+40**, else forecast > budget **+25**, else utilisation > {an.UTIL_WARN:.0%} **+15**;
timeline gap (elapsed % − progress %) > {an.SCHEDULE_GAP} pts **+25**; any unfinished milestone past due **+10**; on hold **+10**.
Level: **High** ≥ {an.HIGH_PTS}, **Medium** ≥ {an.MED_PTS}, else **Low**. *At risk* = High or Medium on a non-completed study.

**Vendor score** — weighted mean of 1–10 ratings: quality {w['quality']:.0%}, delivery {w['delivery']:.0%}, expertise {w['expertise']:.0%}, cost-effectiveness {w['cost_eff']:.0%} (adjustable on the Vendor page; weights are re-normalised).
Risk: **High** if score < {an.V_HIGH_SCORE} or quality/delivery < {an.V_HIGH_DIM:g}; **Medium** if score < {an.V_MED_SCORE} or any dimension < {an.V_MED_DIM:g}; else **Low**.

**Insights** — fixed rules over the metrics above plus: single-vendor spend share > {an.CONCENTRATION:.0%}; budget-weighted spend running > 15 pts ahead of progress; ≥ 2 overdue actions for one owner.

**Opportunity score (0–100)** — `100 × (0.30·size + 0.30·growth + 0.20·(1 − competitive intensity) + 0.20·evidence confidence)`. *Size* = segment SAM ÷ largest SAM; *growth* = growth % capped at 30 ÷ 30;
*competitive intensity* = 0.5 × tracked share total (capped at 100%) + 0.5 × HHI ÷ 2,500 (capped at 1), 0.5 assumed if no competitor data; *evidence* = mean confidence weight of linked findings (Low 0.3, Medium 0.6, High 1.0; 0 if none).
Tier: **Pursue** ≥ {an.OPP_PURSUE}, **Validate** ≥ {an.OPP_VALIDATE}, else **Monitor**. Evidence gap = score ≥ {an.OPP_VALIDATE} with evidence < 0.5.

**Market sizing** — TAM/SAM/SOM are entered in USD millions; projection = SAM × (1 + growth)^years; penetration = SOM ÷ SAM.
**Share validation** — tracked shares above 100% in a segment raise a warning and an insight; below 100% the remainder is shown as unallocated share.
**Evidence traceability** — a finding is *Full* with 2+ links among study, segment and competitor, *Partial* with 1, *Orphan* with 0; every finding must name an evidence source.
**Competitor benchmarking** — price, feature and brand scores are 1–10 judgements; gaps compare the own brand with the mean of peers in the same segment.
**Recommendation priority** — impact weight (1–3) × confidence weight; readiness: Low confidence → *Validate first*; High confidence and not Low impact → *Ready to act*.
**Vendor trend** — mean weighted score of the latest reviews minus the earliest (2 each if ≥ 4 reviews, else 1); ± {an.TREND_DELTA} marks Improving / Declining.
No machine learning or language model is used anywhere.""")
    with t2:
        st.markdown("""
- Vendor ratings and progress percentages are manually entered judgements, not measured outcomes.
- Commitments are assumed *not yet invoiced*; if an invoice is raised against a PO, reduce or delete the commitment to avoid double counting.
- Timeline gap assumes linear progress between start date and deadline.
- Thresholds are heuristics chosen for demonstration and should be calibrated to organisational policy.
- Single-user SQLite store: no authentication, audit trail or concurrent-write protection. Currency is shown as USD without conversion.
- Dates use the server's current date, so risk flags change as time passes.""")
    with t3:
        ui.note("Seeded demo records carry <b>source = synthetic</b>. Records you add default to <b>unverified</b>; mark a record <b>verified</b> only after checking it against a real source.")
        rows = [dict(table=t, source=s, records=int(n)) for t in db.TABLES for s, n in d[t].source.value_counts().items()]
        if rows:
            p = pd.DataFrame(rows).pivot_table(index="table", columns="source", values="records", fill_value=0)
            st.dataframe(p)
        else:
            ui.empty("No records.")
        with st.expander("Reset demo data"):
            st.warning("This deletes ALL records, including ones you created, and reloads the synthetic dataset.")
            if st.checkbox("I understand") and st.button("Reset to synthetic demo data"):
                db.reset_demo()
                ui.flash("Demo data restored.")
                st.rerun()


# ---------------------------------------------------------------- market intelligence
def market():
    ui.header("Market Intelligence", "Opportunity analysis, market sizing and competitor benchmarking (USD millions).")
    d = load()
    seg, comp, fnd = d["market_segments"], d["competitors"], d["findings"]
    t1, t2, t3, t4 = st.tabs(["Opportunity analysis", "Market sizing", "Competitor benchmarking", "Manage market data"])
    with t1:
        if seg.empty:
            ui.empty("Add market segments under Manage market data to rank opportunities.")
        else:
            with st.expander("Opportunity weights"):
                c = st.columns(4)
                w = {k: c[i].slider(k.replace("_", " ").title(), 0, 100, int(x * 100)) for i, (k, x) in enumerate(an.OPP_WEIGHTS.items())}
            try:
                op = an.opportunity_scores(seg, comp, fnd, w)
            except ValueError as e:
                op = None
                st.error(str(e))
            if op is not None:
                c = st.columns(4)
                ui.kpi(c[0], "Segments analysed", len(op), f"{(op.tier == 'Pursue').sum()} rated Pursue")
                ui.kpi(c[1], "Top opportunity", op.iloc[0]["name"], f"Score {op.iloc[0].score:.0f} / 100", "good")
                ui.kpi(c[2], "Combined SAM", f"${op.sam.sum():,.0f}M", "serviceable market")
                ui.kpi(c[3], "Evidence gaps", int(op.evidence_gap.sum()), "attractive but thinly evidenced", "warn" if op.evidence_gap.any() else "good")
                a, b = st.columns(2)
                f = go.Figure()
                for k, nm, col in (("size", "Market size", ui.PAL[0]), ("growth", "Growth", ui.PAL[1]), ("competition", "Low competitive intensity", ui.PAL[2]), ("evidence", "Evidence confidence", ui.PAL[3])):
                    f.add_bar(x=op[k + "_pts"], y=op.name, orientation="h", name=nm, marker_color=col)
                f.update_yaxes(autorange="reversed")
                f.update_layout(barmode="stack", title="Priority score: points contributed by each driver")
                a.plotly_chart(ui.style(f))
                f = go.Figure(go.Scatter(x=op.growth_pct, y=op.intensity * 100, mode="markers+text", text=[_short(n, 16) for n in op.name], textposition="top center",
                                         marker=dict(size=20 + 60 * op.sam / max(op.sam.max(), 1), color=op.score, colorscale="Blues", showscale=False, line=dict(width=1, color="#4f8cff"))))
                f.update_layout(title="Growth vs competitive intensity (bubble = SAM)", xaxis_title="Growth % p.a.", yaxis_title="Competitive intensity %")
                b.plotly_chart(ui.style(f))
                st.dataframe(op[["rank", "name", "region", "sam", "growth_pct", "intensity", "evidence", "n_findings", "score", "tier", "source"]], hide_index=True,
                             column_config={"score": CC.ProgressColumn("Score", min_value=0, max_value=100, format="%.0f"),
                                            "sam": CC.NumberColumn("SAM ($M)", format="$%d"), "evidence": CC.NumberColumn("Evidence", format="percent"),
                                            "growth_pct": CC.NumberColumn("Growth %", format="%.1f"), "intensity": CC.NumberColumn("Competitive intensity", format="percent")})
    with t2:
        if seg.empty:
            ui.empty("No market segments yet.")
        else:
            f = go.Figure()
            for k, col in (("tam", "#3a4a6b"), ("sam", ui.PAL[0]), ("som", ui.PAL[1])):
                f.add_bar(x=[_short(n, 20) for n in seg.name], y=seg[k], name=k.upper(), marker_color=col)
            f.update_layout(title="TAM / SAM / SOM by segment ($M)", barmode="group")
            st.plotly_chart(ui.style(f))
            c = st.columns([3, 1])
            pick = c[0].multiselect("Project SAM for", list(seg.name), default=list(seg.sort_values("sam", ascending=False).name[:3]))
            yrs = c[1].slider("Years", 3, 10, 5)
            if pick:
                pj = an.project_sam(seg[seg.name.isin(pick)], yrs)
                f = go.Figure()
                for n in pick:
                    x = pj[pj.segment == n]
                    f.add_scatter(x=x.year, y=x.sam, name=_short(n, 28), mode="lines+markers")
                f.update_layout(title="Projected serviceable market ($M) = SAM × (1 + growth)^t")
                st.plotly_chart(ui.style(f))
            v = seg.assign(penetration=seg.som / seg.sam.replace(0, float("nan")), sam_share=seg.sam / seg.tam.replace(0, float("nan")))
            st.dataframe(v[["name", "region", "base_year", "tam", "sam", "som", "growth_pct", "sam_share", "penetration", "source"]], hide_index=True,
                         column_config={"penetration": CC.NumberColumn("SOM / SAM", format="percent"), "sam_share": CC.NumberColumn("SAM / TAM", format="percent")})
    with t3:
        cs = comp.dropna(subset=["segment_id"])
        if cs.empty:
            ui.empty("No competitor profiles yet. Add competitors under Manage market data.")
        else:
            sn = _names(seg, none=False)
            sid = st.selectbox("Segment", sorted(cs.segment_id.unique()), format_func=lambda i: sn.get(i, "?"))
            c = cs[cs.segment_id == sid].sort_values("market_share", ascending=False)
            g = an.own_vs_peers(c)
            sc_ = an.segment_competition(c).iloc[0]
            chk = an.share_check(c).iloc[0]
            _share_msg(chk)
            k = st.columns(4)
            ui.kpi(k[0], "Players tracked", int(sc_.n_players))
            ui.kpi(k[1], "Unallocated share", f"{chk.unallocated:+.1f}%", "100 − tracked shares")
            ui.kpi(k[2], "Concentration (HHI)", f"{sc_.hhi:,.0f}", "sum of squared shares")
            if len(g):
                r = g.iloc[0]
                ui.kpi(k[3], "Own vs peers", f"Feature {r.feature_gap:+.1f}", f"Price {r.price_gap:+.1f} · Brand {r.brand_gap:+.1f}", "warn" if r.feature_gap < 0 else "good")
            else:
                ui.kpi(k[3], "Own vs peers", "n/a", "needs own brand and peers")
            a, b = st.columns(2)
            f = go.Figure(go.Bar(x=c.name, y=c.market_share, marker_color=[ui.PAL[1] if o else ui.PAL[0] for o in c.is_own]))
            f.update_layout(title="Market share % (green = own brand)")
            a.plotly_chart(ui.style(f))
            f = go.Figure()
            for r in c.itertuples():
                f.add_scatterpolar(r=[r.price_index, r.feature_score, r.brand_score, r.price_index], theta=["Price index", "Features", "Brand", "Price index"],
                                   name=r.name, fill="toself", opacity=.5)
            f.update_layout(polar=dict(radialaxis=dict(range=[0, 10], gridcolor="#1c2a47"), bgcolor="rgba(0,0,0,0)", angularaxis=dict(gridcolor="#1c2a47")), title="Benchmark profile")
            b.plotly_chart(ui.style(f))
            st.dataframe(c[["name", "is_own", "market_share", "price_index", "feature_score", "brand_score", "growth_pct", "notes", "source"]], hide_index=True,
                         column_config={"is_own": CC.CheckboxColumn("Own brand", disabled=True)})
    with t4:
        which = st.radio("Dataset", ["Market segments", "Competitors"], horizontal=True)
        if which == "Market segments":
            m = lambda k, l, **x: dict(kind="num", step=50.0, label=l, **x)
            ui.crud("market_segments", "segment", {"name": dict(kind="text", req=1), "region": dict(kind="sel", options=db.REGIONS),
                    "base_year": dict(kind="slider", min=2020, max=2035, default=2026), "tam": m("tam", "TAM (USD millions)"),
                    "sam": m("sam", "SAM (USD millions)"), "som": m("som", "SOM (USD millions)"),
                    "growth_pct": dict(kind="num", min=-50.0, max=100.0, step=.5, label="Growth % p.a.", default=5.0), **SRC_COL}, seg, "name",
                    validate=lambda v: "SAM cannot exceed TAM." if v["sam"] > v["tam"] else "SOM cannot exceed SAM." if v["som"] > v["sam"] else None)
        else:
            chk = an.share_check(comp)
            if not chk.empty:
                sg = _names(seg, none=False)
                for r in chk.itertuples():
                    if r.status == "Over-allocated":
                        _share_msg(r, f"{sg.get(r.segment_id, 'Segment')}: ")
                st.dataframe(chk.assign(segment=chk.segment_id.map(sg))[["segment", "total_share", "unallocated", "status"]], hide_index=True)
            sc3 = {k: dict(kind="fslider", min=1.0, max=10.0, default=5.0, label=l) for k, l in (("price_index", "Price index (1=low, 10=premium)"), ("feature_score", "Feature score"), ("brand_score", "Brand strength"))}
            ui.crud("competitors", "competitor", {"name": dict(kind="text", req=1), "segment_id": dict(kind="fk", options=_names(seg), label="Segment"),
                    "region": dict(kind="sel", options=db.REGIONS), "is_own": dict(kind="bool", label="Own brand"),
                    "market_share": dict(kind="num", max=100.0, step=.5, label="Market share %"), **sc3,
                    "growth_pct": dict(kind="num", min=-50.0, max=100.0, step=.5, label="Growth % p.a."), "notes": dict(kind="text"), **SRC_COL}, comp, "name")


# ---------------------------------------------------------------- research findings
def findings():
    ui.header("Research Findings", "Structured findings with evidence source, confidence level and recommendation.")
    d = load()
    F, S, seg = d["findings"], d["studies"], d["market_segments"]
    sn, gn = _names(S), _names(seg)
    C = d["competitors"]
    cn = {0: "— None —", **{r.id: f"{r.name} ({gn.get(int(r.segment_id), 'no segment') if pd.notna(r.segment_id) else 'no segment'})" for r in C.itertuples()}}
    t1, t2, t4, t3 = st.tabs(["Findings log", "Recommendation register", "Traceability", "Record & manage findings"])
    with t1:
        if F.empty:
            ui.empty("No findings recorded yet. Use Record & manage findings.")
        else:
            c = st.columns(4)
            ui.kpi(c[0], "Findings", len(F), f"{(F.status == 'Validated').sum()} validated")
            ui.kpi(c[1], "High confidence", f"{(F.confidence == 'High').mean():.0%}", "of all findings", "good")
            risky = F[(F.impact == "High") & (F.confidence == "Low")]
            ui.kpi(c[2], "High impact, low confidence", len(risky), "needs more evidence", "bad" if len(risky) else "good")
            ui.kpi(c[3], "Median sample size", f"{int(F.sample_size.median()):,}", "across findings")
            c = st.columns(3)
            fc, fs, fe = (c[0].multiselect("Confidence", db.CONFIDENCE), c[1].multiselect("Status", db.FINDING_STATUS), c[2].multiselect("Evidence type", db.EVIDENCE_TYPES))
            v = an.traceability(F, S, seg, C)
            if fc: v = v[v.confidence.isin(fc)]
            if fs: v = v[v.status.isin(fs)]
            if fe: v = v[v.evidence_type.isin(fe)]
            if v.empty:
                ui.empty("No findings match the filters.")
            else:
                st.dataframe(v[["title", "study", "segment", "competitor", "trace", "evidence_type", "evidence_source", "confidence", "sample_size", "impact", "status", "finding_date", "source"]], hide_index=True)
                g = v.groupby(["evidence_type", "confidence"]).size().reset_index(name="n")
                f = go.Figure()
                for cf, col in zip(db.CONFIDENCE, (ui.PAL[4], ui.PAL[2], ui.PAL[1])):
                    x = g[g.confidence == cf]
                    f.add_bar(x=x.evidence_type, y=x.n, name=cf, marker_color=col)
                f.update_layout(title="Evidence type by confidence level", barmode="stack")
                st.plotly_chart(ui.style(f, 300))
                pick = st.selectbox("Finding detail", list(v.id), format_func=lambda i: v.set_index("id").title[i])
                r = v[v.id == pick].iloc[0]
                st.markdown(f"**Finding:** {r.finding}\n\n**Evidence:** {r.evidence_source} · {r.evidence_type} · n = {r.sample_size:,} · confidence **{r.confidence}**\n\n**Recommendation:** {r.recommendation or '—'}\n\n**Trace:** {r.chain}")
    with t2:
        rp = an.recommendation_priority(F) if not F.empty else F
        if rp.empty:
            ui.empty("No recommendations recorded yet.")
        else:
            ui.note("Priority = impact weight (1–3) × confidence weight (0.3 / 0.6 / 1.0). <b>Validate first</b> means confidence is Low.")
            st.dataframe(rp.assign(segment=rp.segment_id.map(gn))[["priority", "readiness", "recommendation", "title", "segment", "impact", "confidence", "status"]], hide_index=True,
                         column_config={"priority": CC.ProgressColumn("Priority", min_value=0, max_value=3, format="%.2f")})
    with t4:
        if F.empty:
            ui.empty("No findings to trace.")
        else:
            tr = an.traceability(F, S, seg, C)
            c = st.columns(3)
            ui.kpi(c[0], "Fully traced", f"{(tr.trace == 'Full').mean():.0%}", "2+ links to study, segment or competitor", "good")
            ui.kpi(c[1], "Partially traced", int((tr.trace == "Partial").sum()), "1 link", "warn" if (tr.trace == "Partial").any() else "good")
            ui.kpi(c[2], "Orphans", int((tr.trace == "Orphan").sum()), "no links", "bad" if (tr.trace == "Orphan").any() else "good")
            ui.note("Every finding must name an evidence source. Links to a study, market segment and competitor show where it came from and what it informs. Deleting a linked record keeps the finding but removes that link.")
            st.dataframe(tr.sort_values("links")[["title", "trace", "chain", "confidence", "status"]], hide_index=True)
    with t3:
        specs = {"study_id": dict(kind="fk", options=sn, label="Study"), "segment_id": dict(kind="fk", options=gn, label="Market segment"),
                 "competitor_id": dict(kind="fk", options=cn, label="Competitor"), "title": dict(kind="text", req=1), "finding": dict(kind="area", req=1, label="Finding"),
                 "evidence_source": dict(kind="text", req=1), "evidence_type": dict(kind="sel", options=db.EVIDENCE_TYPES),
                 "confidence": dict(kind="sel", options=db.CONFIDENCE, index=1), "sample_size": dict(kind="num", step=10.0, label="Sample size (n)"),
                 "recommendation": dict(kind="area"), "impact": dict(kind="sel", options=db.CONFIDENCE, index=1, label="Impact"),
                 "status": dict(kind="sel", options=db.FINDING_STATUS), "finding_date": dict(kind="date"), **SRC_COL}
        ui.crud("findings", "finding", specs, F, "title")
