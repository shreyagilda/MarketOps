"""MarketOps — Market Research Operations Intelligence Platform (entry point)."""
import streamlit as st

from marketops import db, pages, ui

st.set_page_config(page_title="MarketOps", page_icon=":material/insights:", layout="wide")
ui.inject_css()
db.init_db()
db.seed_if_empty()

NAV = {
    ":material/dashboard: Executive Dashboard": pages.dashboard,
    ":material/folder_open: Research Portfolio": pages.portfolio,
    ":material/query_stats: Market Intelligence": pages.market,
    ":material/fact_check: Research Findings": pages.findings,
    ":material/groups: Vendor Intelligence": pages.vendors,
    ":material/payments: Budget & Procurement": pages.budget,
    ":material/lightbulb: Insights Studio": pages.insights,
    ":material/edit_note: Research Workspace": pages.workspace,
    ":material/verified_user: Methodology & Governance": pages.governance,
}
with st.sidebar:
    st.markdown("<div class='mo-brand'>Market<span>Ops</span></div><div class='mo-sub'>Research Operations Intelligence</div>", unsafe_allow_html=True)
    choice = st.radio("Navigate", list(NAV), label_visibility="collapsed")
    st.caption("Demo data is synthetic. Analytics are rule-based; no AI model is used.")
if "flash" in st.session_state:
    st.toast(st.session_state.pop("flash"))
NAV[choice]()
