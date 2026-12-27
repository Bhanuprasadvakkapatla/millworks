"""Millworks offline commercial review. Run streamlit run app.py after etl.py."""
import hashlib
import json
from pathlib import Path

import pandas as pd
import streamlit as st

from analytics import anomalies, answer, forecast, scenario

st.set_page_config(page_title="Millworks · Sales review", page_icon="◩", layout="wide")
GOLD = Path(__file__).resolve().parent / "gold"
PAGES = ["Sales overview", "Product & customer", "Discounts & variance",
         "Forecast & scenarios", "Pipeline health", "Ask the analyst"]
QUESTIONS = [
    "Which product family had the biggest sales decline?",
    "Which customers contributed the most gross margin?",
    "Did the discount rate rise faster than sales?",
    "Where was the largest territory variance against plan?",
    "Draft a leadership summary of family and territory movements.",
    "Other question",
]
SLICERS = ["region", "territory_name", "product_family", "segment", "channel_name"]
DOLLARS = ["net_sales", "gross_sales", "gross_margin", "discount_amount",
           "budget_revenue", "variance", "cogs", "sales_change", "margin_change"]


def read(name):
    return pd.read_csv(GOLD / f"{name}.csv")


@st.cache_data
def load(run_id):
    sales, plan = read("sales_order_lines"), read("budget_monthly")
    for dim, fields in [
        ("customer", ["customer_name", "segment"]),
        ("channel", ["channel_name"]),
        ("product", ["product_family", "sku"]),
        ("territory", ["territory_name", "region"]),
    ]:
        key = dim + "_id"
        lookup = read("dim_" + dim)
        sales = sales.merge(lookup[[key] + fields], on=key, validate="m:1")
        if dim == "territory":
            plan = plan.merge(lookup[[key] + fields], on=key, validate="m:1")
        if dim == "product":
            families = lookup[["product_family_id", "product_family"]].drop_duplicates()
            plan = plan.merge(families, on="product_family_id", validate="m:1")
    return sales, plan, read("quarantine")


def group(rows, by, budget=None):
    sums = rows.groupby(by)[["net_sales", "gross_margin", "quantity",
                              "discount_amount", "gross_sales"]].sum()
    if budget is not None:
        sums = sums.join(budget.groupby(by).budget_revenue.sum(), how="outer").fillna(0)
        sums["variance"] = sums.net_sales - sums.budget_revenue
        sums["variance_pct"] = 100 * sums.variance / sums.budget_revenue.where(sums.budget_revenue > 0)
    sums["margin_pct"] = 100 * sums.gross_margin / sums.net_sales.where(sums.net_sales > 0)
    sums["discount_pct"] = 100 * sums.discount_amount / sums.gross_sales.where(sums.gross_sales > 0)
    return sums.drop(columns="gross_sales")


def show(df):
    cfg = {}
    for c in df:
        label = c.replace("_", " ").replace("pct", "%").title()
        if c in DOLLARS:
            cfg[c] = st.column_config.NumberColumn(label, format="dollar")
        elif c.endswith("_pct"):
            cfg[c] = st.column_config.NumberColumn(label, format="%.2f%%")
        else:
            cfg[c] = label
    st.dataframe(df, hide_index=True, column_config=cfg)


def health():
    st.caption("Full snapshot · " + run["ingested_at"] + " · " + run["ingest_run_id"])
    keys = ["bronze", "silver", "gold", "excluded", "quarantined"]
    for col, key in zip(st.columns(5), keys):
        col.metric(key.title(), f"{run[key]:,}")
    checks = {
        "Bronze = Silver + quarantine": run["bronze"] == run["silver"] + len(rejected),
        "Silver = Gold + exclusions": run["silver"] == len(sales) + run["excluded"],
        "Complete dimension joins": run["gold"] == len(sales) and not sales[SLICERS].isna().any().any(),
        "Unique posted lines": not sales.duplicated(["order_id", "line_id"]).any(),
        "Valid dates": pd.to_datetime(sales.order_date, errors="coerce").notna().all(),
        "Price bounds": sales.unit_net_price.between(0, sales.unit_list_price).all(),
        "Extended amounts": (sales.net_sales - sales.quantity * sales.unit_net_price).abs().lt(.011).all(),
        "Margin bridge": (sales.net_sales - sales.cogs - sales.gross_margin).abs().lt(.011).all(),
    }
    failed = [k for k, v in checks.items() if not v]
    if failed:
        st.error("Blocking failures · " + " / ".join(failed))
    else:
        st.success("All published snapshot checks passed.")
    st.dataframe(pd.DataFrame({"Check": checks.keys(), "Passed": checks.values()}), hide_index=True)
    if len(rejected):
        st.warning("Quality warnings · These lines were quarantined before reporting.")
        show(rejected[["reason", "source_file", "source_row_number", "order_id", "line_id"]])
        with st.expander("Inspect rejected values"):
            show(rejected)


st.markdown("""<style>
[data-testid="stMetric"] {padding:14px;border:1px solid #8799ac45;
border-radius:12px;border-top:3px solid #168979}
[data-testid="stMetricValue"] {font-size:clamp(17px,1.75vw,30px)}
.block-container {padding-top:3.5rem}
</style>""", unsafe_allow_html=True)
if not (GOLD / "run.json").exists():
    st.info("Run python etl.py from the project folder, then refresh this page.")
    st.stop()
run = json.loads((GOLD / "run.json").read_text())
sales, plan, rejected = load(run["ingest_run_id"])
st.sidebar.title("◩ Millworks")
page = st.sidebar.radio("Workspace", PAGES, label_visibility="collapsed")
st.caption("MILLWORKS   /   COMMERCIAL REVIEW     •     SYNTHETIC DATA     •     USD")
st.title(page)
if page == PAGES[4]:
    health()
    st.stop()

months = sorted(plan.period.unique())
st.sidebar.divider()
start, end = st.sidebar.select_slider("Reporting window", months,
    value=(months[-12], months[-1]), format_func=lambda v: v[:7])
hist = sales[sales.period <= end]
budget = plan[plan.period.between(start, end)]
filters = {}
for key in SLICERS:
    val = st.sidebar.selectbox(key.replace("_name", "").replace("_", " ").title(),
                               ["All"] + sorted(sales[key].unique()))
    filters[key] = val
    if val != "All":
        hist = hist[hist[key] == val]
        if budget is not None:
            budget = budget[budget[key] == val] if key in budget else None
rows = hist[hist.period >= start]
if rows.empty:
    st.warning("No posted sales for this combination. Broaden the filters.")
    st.stop()
offset = months.index(start)
count = months.index(end) - offset + 1
previous = months[offset-count:offset] if offset >= count else []
prior = hist[hist.period.isin(previous)]
window = f"{start[:7]} – {end[:7]}"
comparison = f"{previous[0][:7]} – {previous[-1][:7]}" if previous else "unavailable"
st.caption(f"{window}   •   Prior equal window {comparison}   •   {len(rows):,} posted lines")
st.sidebar.caption("Gross margin excludes overhead, freight and rebates. Dates use order month.")
if budget is None:
    st.info("Plan is held by month, territory and family. Clear segment and channel to compare with plan.")

if page == PAGES[0]:
    net, margin, gross, units = rows[["net_sales", "gross_margin", "gross_sales", "quantity"]].sum()
    cards = [
        ("Net sales", f"${net:,.0f}"), ("Gross margin", f"${margin:,.0f}"),
        ("Margin rate", f"{margin/net:.1%}" if net > 0 else "—"),
        ("Sales vs plan", f"${net-budget.budget_revenue.sum():,.0f}" if budget is not None else "—"),
        ("Units sold", f"{units:,.0f}"), ("Average price", f"${net/units:,.2f}" if units > 0 else "—"),
        ("Discount rate", f"{1-net/gross:.1%}" if gross > 0 else "—"),
        ("Sales vs prior", f"${net-prior.net_sales.sum():,.0f}" if previous else "—"),
    ]
    for i in (0, 4):
        for col, (title, val) in zip(st.columns(4), cards[i:i+4]):
            col.metric(title, val)
    trend = group(rows, "period", budget).reindex(months[offset:offset+count]).fillna(0)
    trend.index = trend.index.str[:7]
    a, b = st.columns([3, 2])
    with a:
        st.subheader("Monthly performance")
        series = ["net_sales", "gross_margin"] + (["budget_revenue"] if budget is not None else [])
        st.bar_chart(trend[series], stack=False, color=["#168979", "#355982", "#cc923b"][:len(series)])
    with b:
        st.subheader("Regional sales")
        st.bar_chart(group(rows, "region").net_sales, horizontal=True, color="#168979")
    show(group(rows, "product_family", budget).sort_values("gross_margin", ascending=False).reset_index())
    st.subheader("Leaders and laggards")
    rank = st.radio("Rank by", ["net_sales", "gross_margin"], horizontal=True)
    for col, dim in zip(st.columns(2), ["customer_name", "sku"]):
        ranked = group(rows, dim).sort_values(rank, ascending=False)
        with col:
            show(ranked.iloc[:5].combine_first(ranked.iloc[-5:]).sort_values(rank, ascending=False).reset_index()[[dim, rank]])

elif page == PAGES[1]:
    st.subheader("Product mix")
    show(group(rows, ["product_family", "sku"]).reset_index())
    st.subheader("Customer concentration")
    customers = group(rows, "customer_name").sort_values("gross_margin", ascending=False)
    total = customers.gross_margin.sum()
    customers["margin_share_pct"] = customers.gross_margin * 100 / total if total > 0 else float("nan")
    show(customers.reset_index())
    buyer = st.selectbox("Inspect customer", customers.index)
    detail = rows[rows.customer_name == buyer]
    st.line_chart(group(detail, "period")[["net_sales", "gross_margin"]])
    show(detail[["order_id", "line_id", "order_date", "sku", "quantity", "discount_amount", "net_sales", "gross_margin"]])

elif page == PAGES[2]:
    dim = st.radio("Break down by", ["product_family", "territory_name", "customer_name"], horizontal=True)
    bridge = group(rows, dim, budget if dim != "customer_name" else None)
    if previous:
        earlier = group(prior, dim)
        bridge = bridge.reindex(bridge.index.union(earlier.index))
        for field, name in [("net_sales", "sales_change"), ("gross_margin", "margin_change")]:
            bridge[name] = bridge[field].fillna(0) - earlier[field].reindex(bridge.index).fillna(0)
    show(bridge.reset_index())
    st.subheader("Monthly discount rate (%)")
    chosen = st.multiselect("Compare", sorted(rows[dim].unique()), sorted(rows[dim].unique())[:4])
    if chosen:
        st.line_chart(group(rows, ["period", dim]).discount_pct.unstack()[chosen])
    st.subheader("Historical alerts through " + end[:7])
    st.caption("Signals may reflect seasonality, launches or changes in mix. Investigate before assigning a cause.")
    alerts = anomalies(hist)
    if alerts.empty:
        st.info("No flags or insufficient history.")
    else:
        show(alerts)

elif page == PAGES[3]:
    st.caption("Estimates use all filtered history through " + end[:7] + ". The start slider does not truncate training.")
    try:
        future, metrics = forecast(hist)
    except ValueError as exc:
        st.info(str(exc))
        st.stop()
    if future.empty:
        st.info("Insufficient history. Select a later end month or broaden the filters.")
        st.stop()
    values = [col.slider(name, -30, 30, 0) for col, name in zip(st.columns(4),
        ["List price (%)", "Discount (points)", "Unit volume (%)", "Account growth (%)"])]
    a, b = st.columns(2)
    with a:
        st.subheader("Baseline estimate")
        show(future)
    with b:
        st.subheader("What if")
        show(scenario(future, *values))
    st.caption("Illustrative assumptions only. Volume and growth compound with unchanged mix and unit costs.")
    st.subheader("Chronological holdout")
    show(metrics)

else:
    q = st.selectbox("Approved Gold queries", QUESTIONS)
    context = f"{window} · prior {comparison} · {filters} · refreshed {run['ingested_at']}"
    text, evidence = answer(QUESTIONS.index(q), rows, prior, budget, context)
    st.text(text)
    if not evidence.empty:
        show(evidence)
    if q == QUESTIONS[4] and not evidence.empty:
        payload = text + "\n\n" + evidence.to_csv(index=False)
        token = hashlib.sha256(payload.encode()).hexdigest()
        checked = st.checkbox("I reviewed this draft and its supporting evidence", key=token)
        st.download_button("Download reviewed draft", payload, "review.txt", disabled=not checked)
