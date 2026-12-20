"""Reusable UI: theme, KPI cards, alerts, chart styling and a generic CRUD panel."""
import html
import sqlite3
from datetime import date

import pandas as pd
import streamlit as st

from . import db

PAL = ["#4f8cff", "#2dd4bf", "#f5a524", "#a78bfa", "#ef4a5c", "#60a5fa", "#34d399"]
TONE = {"High": "#ef4a5c", "Medium": "#f5a524", "Info": "#4f8cff", "Low": "#2dd4bf"}
CSS = """<style>
.stApp{background:linear-gradient(180deg,#0a1020 0%,#0b1426 100%)}
header[data-testid=stHeader]{background:transparent}
.block-container{padding-top:2.2rem;max-width:1400px}
section[data-testid=stSidebar]{background:#0d1629;border-right:1px solid #1c2a47}
.mo-brand{font-size:1.25rem;font-weight:700;letter-spacing:-.02em;color:#f1f5fd;margin-bottom:.1rem}
.mo-brand span{color:#4f8cff}.mo-sub{font-size:.72rem;color:#7f93b8;margin-bottom:1rem}
.mo-head h1{font-size:1.75rem;font-weight:650;letter-spacing:-.02em;margin:0;padding:0;color:#f1f5fd}
.mo-head p{color:#8fa3c7;margin:.15rem 0 1.2rem;font-size:.92rem}
.mo-kpi{background:linear-gradient(145deg,#12203a,#0f1a30);border:1px solid #1f3052;border-left:3px solid #4f8cff;border-radius:12px;padding:15px 18px;margin-bottom:12px}
.mo-kpi.good{border-left-color:#2dd4bf}.mo-kpi.warn{border-left-color:#f5a524}.mo-kpi.bad{border-left-color:#ef4a5c}
.mo-kpi .l{font-size:.7rem;text-transform:uppercase;letter-spacing:.09em;color:#8fa3c7}
.mo-kpi .v{font-size:1.7rem;font-weight:650;color:#f1f5fd;line-height:1.25}
.mo-kpi .s{font-size:.76rem;color:#8fa3c7}
.mo-alert{border:1px solid #1f3052;border-left:3px solid;border-radius:8px;padding:10px 14px;margin-bottom:8px;background:#0f1a30}
.mo-alert b{color:#f1f5fd}.mo-alert span{color:#9fb1d1;font-size:.86rem}
.mo-alert i{font-style:normal;font-size:.68rem;text-transform:uppercase;letter-spacing:.08em;margin-right:8px}
.mo-empty{border:1px dashed #28406b;border-radius:10px;padding:26px;text-align:center;color:#8fa3c7;background:#0d1629}
.mo-note{background:#0f1a30;border:1px solid #1f3052;border-radius:10px;padding:12px 16px;color:#b6c4de;font-size:.86rem}
</style>"""


def inject_css():
    st.markdown(CSS, unsafe_allow_html=True)


def money(x):
    return f"${x / 1e6:,.2f}M" if abs(x) >= 1e6 else f"${x:,.0f}"


def header(title, sub):
    st.markdown(f"<div class='mo-head'><h1>{html.escape(title)}</h1><p>{html.escape(sub)}</p></div>", unsafe_allow_html=True)


def kpi(col, label, value, sub="", tone="info"):
    col.markdown(f"<div class='mo-kpi {tone}'><div class='l'>{html.escape(label)}</div><div class='v'>{html.escape(str(value))}</div>"
                 f"<div class='s'>{html.escape(sub)}</div></div>", unsafe_allow_html=True)


def alert(sev, title, text):
    st.markdown(f"<div class='mo-alert' style='border-left-color:{TONE.get(sev, '#4f8cff')}'><i style='color:{TONE.get(sev, '#4f8cff')}'>{html.escape(sev)}</i>"
                f"<b>{html.escape(title)}</b><br><span>{html.escape(text)}</span></div>", unsafe_allow_html=True)


def empty(msg):
    st.markdown(f"<div class='mo-empty'>{html.escape(msg)}</div>", unsafe_allow_html=True)


def note(msg):
    st.markdown(f"<div class='mo-note'>{msg}</div>", unsafe_allow_html=True)


def style(fig, h=330):
    fig.update_layout(height=h, margin=dict(l=10, r=10, t=45, b=10), paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                      font=dict(color="#c5d0e6"), colorway=PAL, legend=dict(orientation="h", y=-.18), title_font_size=14)
    fig.update_xaxes(gridcolor="#1c2a47", zeroline=False)
    fig.update_yaxes(gridcolor="#1c2a47", zeroline=False)
    return fig


def flash(msg):
    st.session_state["flash"] = msg


# ---------- generic CRUD panel ----------
def _w(name, s, key, v=None):
    lab = s.get("label", name.replace("_", " ").title())
    if v is not None and not isinstance(v, str) and pd.isna(v):
        v = None
    k = s["kind"]
    if k == "text":
        return st.text_input(lab, v or "", key=key)
    if k == "area":
        return st.text_area(lab, v or "", key=key)
    if k == "num":
        return st.number_input(lab, min_value=float(s.get("min", 0.0)), max_value=s.get("max"), value=float(v if v is not None else s.get("default", 0.0)), step=s.get("step", 100.0), key=key)
    if k == "date":
        return st.date_input(lab, pd.to_datetime(v).date() if v else date.today(), key=key).isoformat()
    if k == "slider":
        return st.slider(lab, s.get("min", 0), s.get("max", 100), int(v if v is not None else s.get("default", 0)), key=key)
    if k == "fslider":
        return st.slider(lab, float(s.get("min", 1.0)), float(s.get("max", 10.0)), float(v if v is not None else s.get("default", 5.0)), step=.1, key=key)
    if k == "bool":
        return int(st.checkbox(lab, bool(v), key=key))
    if k == "sel":
        o = list(s["options"])
        o = [v] + o if v and v not in o else o
        return st.selectbox(lab, o, o.index(v) if v in o else s.get("index", 0), key=key)
    if k == "fk":
        o = list(s["options"])
        v = int(v) if v is not None else 0
        return st.selectbox(lab, o, o.index(v) if v in o else 0, format_func=lambda x: s["options"][x], key=key)


def _clean(vals, specs):
    out = {}
    for n, v in vals.items():
        if specs[n]["kind"] == "fk" and v in (0, None):
            v = None
        out[n] = v.strip() if isinstance(v, str) else v
    return out


def _problem(v, specs, validate):
    for n, s in specs.items():
        if s.get("req") and (v[n] is None or v[n] == ""):
            return f"{s.get('label', n.replace('_', ' ').title())} is required."
    return validate(v) if validate else None


def crud(table, label, specs, df, name_col, validate=None):
    """Add / edit / delete tabs for one table, with validation and persistent writes."""
    tabs = st.tabs([f"Add {label}", f"Edit {label}", f"Delete {label}"])
    with tabs[0]:
        with st.form(f"{table}_add", clear_on_submit=True):
            vals = {n: _w(n, s, f"{table}_a_{n}") for n, s in specs.items()}
            go = st.form_submit_button(f"Create {label}", type="primary")
        if go:
            v = _clean(vals, specs)
            err = _problem(v, specs, validate)
            if err:
                st.error(err)
            else:
                try:
                    db.insert(table, v)
                    flash(f"{label.title()} created.")
                    st.rerun()
                except sqlite3.Error as e:
                    st.error(f"Could not save: {e}")
    ids = list(df["id"]) if not df.empty else []
    lab = {i: f"#{i} · {n}" for i, n in zip(df["id"], df[name_col])} if ids else {}
    with tabs[1]:
        if not ids:
            empty(f"No {label} records yet.")
        else:
            sel = st.selectbox(f"Select {label}", ids, format_func=lambda i: lab[i], key=f"{table}_esel")
            row = df[df["id"] == sel].iloc[0]
            with st.form(f"{table}_edit_{sel}"):
                vals = {n: _w(n, s, f"{table}_e_{n}_{sel}", row[n]) for n, s in specs.items()}
                go = st.form_submit_button("Save changes", type="primary")
            if go:
                v = _clean(vals, specs)
                err = _problem(v, specs, validate)
                if err:
                    st.error(err)
                else:
                    try:
                        db.update(table, sel, v)
                        flash(f"{label.title()} #{sel} updated.")
                        st.rerun()
                    except sqlite3.Error as e:
                        st.error(f"Could not save: {e}")
    with tabs[2]:
        if not ids:
            empty(f"No {label} records to delete.")
        else:
            sel = st.selectbox(f"Select {label}", ids, format_func=lambda i: lab[i], key=f"{table}_dsel")
            ok = st.checkbox("I understand this permanently deletes the record and any dependent records.", key=f"{table}_dok")
            if st.button(f"Delete {label}", key=f"{table}_dbtn", disabled=not ok):
                db.delete(table, sel)
                flash(f"{label.title()} deleted.")
                st.rerun()
