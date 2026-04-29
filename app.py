import pandas as pd
import streamlit as st

from reconcile import build_gap_report, load_data

st.set_page_config(page_title='Payments Reconciliation Dashboard', layout='wide')
st.title('Payments Reconciliation Dashboard')
st.caption('Scope: December 2024 | Currency: USD')

txns, stl = load_data('transactions.csv', 'settlements.csv')
gaps, report = build_gap_report(txns, stl)

metric_cols = st.columns(4)
metric_cols[0].metric('Dec31 -> Jan Settlement Lag', len(gaps['dec31_settlement_lag']))
metric_cols[1].metric('Rounding Precision Drift Rows', len(gaps['rounding_precision_drift']))
metric_cols[2].metric('Duplicate Settlement Rows', len(gaps['duplicate_settlement_transaction_id']))
metric_cols[3].metric('Orphan Refunds', len(gaps['orphan_refund']))

st.subheader('Gap Counts by Type')
bar_data = pd.DataFrame(
    {
        'gap_type': list(gaps.keys()),
        'count': [len(gaps[k]) for k in gaps.keys()],
    }
)
st.bar_chart(bar_data.set_index('gap_type'))

st.subheader('Daily Transaction vs Settlement Volume')
daily_txn = txns.groupby(txns['transaction_date'].dt.date).size().rename('transaction_volume')
daily_stl = stl.groupby(stl['settlement_date'].dt.date).size().rename('settlement_volume')
daily = pd.concat([daily_txn, daily_stl], axis=1).fillna(0).sort_index()
st.line_chart(daily)

st.subheader('Gap Detail Tables')
with st.expander('Dec 31 transactions settled in January 2025', expanded=True):
    st.dataframe(gaps['dec31_settlement_lag'], use_container_width=True)

with st.expander('3-decimal rounding precision drift rows', expanded=False):
    st.dataframe(gaps['rounding_precision_drift'], use_container_width=True)
    if not gaps['rounding_precision_drift'].empty:
        st.write(
            'Aggregate precision gap:',
            float(gaps['rounding_precision_drift']['aggregate_gap'].iloc[0]),
        )

with st.expander('Duplicate settlement transaction IDs', expanded=False):
    st.dataframe(gaps['duplicate_settlement_transaction_id'], use_container_width=True)

with st.expander('Orphan refunds (missing original transaction)', expanded=False):
    st.dataframe(gaps['orphan_refund'], use_container_width=True)

st.subheader('Flat Gap Report Output')
st.dataframe(report, use_container_width=True)