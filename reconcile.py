import pandas as pd
from pathlib import Path

MONTH_START = pd.Timestamp('2024-12-01')
MONTH_END = pd.Timestamp('2024-12-31')


def load_data(transactions_path: str = 'transactions.csv', settlements_path: str = 'settlements.csv'):
    txns = pd.read_csv(transactions_path)
    stl = pd.read_csv(settlements_path)

    txns['transaction_date'] = pd.to_datetime(txns['transaction_date'])
    stl['settlement_date'] = pd.to_datetime(stl['settlement_date'])
    txns['amount'] = pd.to_numeric(txns['amount'])
    stl['settled_amount'] = pd.to_numeric(stl['settled_amount'])

    return txns, stl


def _decimal_places(value: float) -> int:
    text = f"{value:.6f}".rstrip('0').rstrip('.')
    return len(text.split('.')[1]) if '.' in text else 0


def detect_settlement_lag(txns: pd.DataFrame, stl: pd.DataFrame) -> pd.DataFrame:
    merged = txns.merge(stl, on='transaction_id', how='inner')
    mask = (merged['transaction_date'].dt.date == MONTH_END.date()) & (merged['settlement_date'] > MONTH_END)
    cols = [
        'transaction_id',
        'transaction_date',
        'settlement_date',
        'amount',
        'settled_amount',
        'batch_id',
    ]
    return merged.loc[mask, cols].copy()


def detect_rounding_gaps(txns: pd.DataFrame, stl: pd.DataFrame) -> pd.DataFrame:
    merged = txns.merge(stl, on='transaction_id', how='inner')
    merged['decimal_places'] = merged['amount'].apply(_decimal_places)
    affected = merged[merged['decimal_places'] > 2].copy()

    if affected.empty:
        return pd.DataFrame(
            columns=[
                'transaction_id',
                'transaction_date',
                'amount',
                'settled_amount',
                'row_diff',
                'aggregate_txn_total',
                'aggregate_settlement_total',
                'aggregate_gap',
            ]
        )

    affected['row_diff'] = affected['amount'] - affected['settled_amount']
    aggregate_txn_total = affected['amount'].sum()
    aggregate_settlement_total = affected['settled_amount'].sum()
    aggregate_gap = aggregate_txn_total - aggregate_settlement_total

    affected['aggregate_txn_total'] = round(aggregate_txn_total, 6)
    affected['aggregate_settlement_total'] = round(aggregate_settlement_total, 6)
    affected['aggregate_gap'] = round(aggregate_gap, 6)

    cols = [
        'transaction_id',
        'transaction_date',
        'amount',
        'settled_amount',
        'row_diff',
        'aggregate_txn_total',
        'aggregate_settlement_total',
        'aggregate_gap',
    ]
    return affected[cols].copy()


def detect_duplicate_settlements(stl: pd.DataFrame) -> pd.DataFrame:
    dupes = stl[stl.duplicated(subset=['transaction_id'], keep=False)].copy()
    return dupes[['settlement_id', 'transaction_id', 'settled_amount', 'settlement_date', 'batch_id']]


def detect_orphan_refunds(txns: pd.DataFrame) -> pd.DataFrame:
    refunds = txns[txns['type'].str.lower() == 'refund'].copy()
    existing = set(txns['transaction_id'])
    orphan_mask = refunds['original_transaction_id'].notna() & (refunds['original_transaction_id'] != '') & (~refunds['original_transaction_id'].isin(existing))
    return refunds.loc[
        orphan_mask,
        [
            'transaction_id',
            'customer_id',
            'amount',
            'transaction_date',
            'original_transaction_id',
            'status',
        ],
    ].copy()


def build_gap_report(txns: pd.DataFrame, stl: pd.DataFrame):
    lag = detect_settlement_lag(txns, stl)
    rounding = detect_rounding_gaps(txns, stl)
    duplicates = detect_duplicate_settlements(stl)
    orphan_refunds = detect_orphan_refunds(txns)

    report_rows = []

    for _, row in lag.iterrows():
        report_rows.append(
            {
                'gap_type': 'dec31_settlement_lag',
                'reference_id': row['transaction_id'],
                'description': 'December 31 transaction settled in January 2025',
                'amount_impact': float(row['amount']) - float(row['settled_amount']),
            }
        )

    if not rounding.empty:
        agg_gap = float(rounding['aggregate_gap'].iloc[0])
        report_rows.append(
            {
                'gap_type': 'rounding_precision_drift',
                'reference_id': '50_three_decimal_transactions',
                'description': 'Transactions have 3-decimal precision while settlements are rounded to 2 decimals',
                'amount_impact': agg_gap,
            }
        )

    for _, row in duplicates.iterrows():
        report_rows.append(
            {
                'gap_type': 'duplicate_settlement_transaction_id',
                'reference_id': row['transaction_id'],
                'description': f"Duplicate settlement row: {row['settlement_id']}",
                'amount_impact': float(row['settled_amount']),
            }
        )

    for _, row in orphan_refunds.iterrows():
        report_rows.append(
            {
                'gap_type': 'orphan_refund',
                'reference_id': row['transaction_id'],
                'description': f"Refund references missing original transaction: {row['original_transaction_id']}",
                'amount_impact': float(row['amount']),
            }
        )

    report = pd.DataFrame(report_rows)

    gaps = {
        'dec31_settlement_lag': lag,
        'rounding_precision_drift': rounding,
        'duplicate_settlement_transaction_id': duplicates,
        'orphan_refund': orphan_refunds,
    }

    return gaps, report


def print_gap_report(gaps: dict, report: pd.DataFrame):
    print('\n=== Payments Reconciliation Gap Report ===')
    print(f"Month in scope: {MONTH_START.strftime('%B %Y')}")
    print(f"Total gap records: {len(report)}")

    for gap_type, frame in gaps.items():
        print(f"\n[{gap_type}] count={len(frame)}")
        if gap_type == 'rounding_precision_drift' and not frame.empty:
            agg_gap = frame['aggregate_gap'].iloc[0]
            print(f"Aggregate rounding gap: {agg_gap:.6f}")
        if not frame.empty:
            preview = frame.head(5)
            print(preview.to_string(index=False))


def run_reconciliation(transactions_path: str = 'transactions.csv', settlements_path: str = 'settlements.csv', output_path: str = 'gap_report.csv'):
    txns, stl = load_data(transactions_path, settlements_path)
    gaps, report = build_gap_report(txns, stl)
    report.to_csv(output_path, index=False)
    print_gap_report(gaps, report)
    print(f"\nSaved gap report to {Path(output_path).resolve()}")
    return gaps, report


if __name__ == '__main__':
    run_reconciliation()