from pathlib import Path

import pandas as pd

from reconcile import build_gap_report, load_data

ROOT = Path(__file__).resolve().parent


def test_detects_dec31_settlement_lag():
    txns, stl = load_data(ROOT / 'transactions.csv', ROOT / 'settlements.csv')
    gaps, _ = build_gap_report(txns, stl)
    lag = gaps['dec31_settlement_lag']
    assert len(lag) == 1
    assert lag.iloc[0]['transaction_id'] == 'txn_0248'


def test_detects_rounding_precision_drift_rows():
    txns, stl = load_data(ROOT / 'transactions.csv', ROOT / 'settlements.csv')
    gaps, _ = build_gap_report(txns, stl)
    rounding = gaps['rounding_precision_drift']
    assert len(rounding) == 50
    assert rounding['aggregate_gap'].iloc[0] != 0


def test_detects_duplicate_settlement_transaction_id():
    txns, stl = load_data(ROOT / 'transactions.csv', ROOT / 'settlements.csv')
    gaps, _ = build_gap_report(txns, stl)
    duplicates = gaps['duplicate_settlement_transaction_id']
    assert len(duplicates) == 2
    assert set(duplicates['transaction_id']) == {'txn_0007'}


def test_detects_orphan_refund():
    txns, stl = load_data(ROOT / 'transactions.csv', ROOT / 'settlements.csv')
    gaps, _ = build_gap_report(txns, stl)
    orphan = gaps['orphan_refund']
    assert len(orphan) == 1
    assert orphan.iloc[0]['original_transaction_id'] == 'txn_9999'


def test_clean_data_has_zero_gaps(tmp_path):
    txns, stl = load_data(ROOT / 'transactions.csv', ROOT / 'settlements.csv')

    txns_clean = txns.copy()
    stl_clean = stl.copy()

    # Remove dec31 lag by moving settlement into Dec 31.
    stl_clean.loc[stl_clean['transaction_id'] == 'txn_0248', 'settlement_date'] = pd.Timestamp('2024-12-31')

    # Remove precision drift by rounding txns to 2 decimals.
    txns_clean['amount'] = txns_clean['amount'].round(2)

    # Remove duplicate settlement row.
    stl_clean = stl_clean[~(stl_clean['settlement_id'] == 'set_9998')]

    # Remove orphan refund by linking to an existing transaction.
    txns_clean.loc[txns_clean['transaction_id'] == 'txn_0249', 'original_transaction_id'] = 'txn_0001'

    tx_path = tmp_path / 'transactions_clean.csv'
    st_path = tmp_path / 'settlements_clean.csv'
    txns_clean.to_csv(tx_path, index=False)
    stl_clean.to_csv(st_path, index=False)

    tx_loaded, st_loaded = load_data(tx_path, st_path)
    gaps, report = build_gap_report(tx_loaded, st_loaded)

    assert all(len(df) == 0 for df in gaps.values())
    assert report.empty