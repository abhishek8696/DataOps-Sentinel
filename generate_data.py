"""Synthetic retail inputs; no real customer data. Python 3.11+ standard library."""
import argparse, csv, random
from datetime import date, timedelta
from pathlib import Path


def write_csv(path, rows, fields):
    with path.open('w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def generate(root: Path, n: int = 10000, scenario: str = 'clean'):
    if n < 100:
        raise ValueError('Choose at least 100 orders')
    root = root / scenario
    root.mkdir(parents=True, exist_ok=True)
    rng = random.Random(42)
    orders, payments, shipments = [], [], []
    for i in range(1, n + 1):
        day = date(2026, 12, 1) + timedelta(days=(i-1) % 7)
        oid = f'O{i:07d}'
        amount = rng.randint(1000, 500000)
        orders.append(dict(order_id=oid, order_date=str(day), region=rng.choice(['EAST','WEST','NORTH','SOUTH']), amount_paise=amount))
        payments.append(dict(payment_id=f'P{i:07d}', order_id=oid, paid_date=str(day), amount_paise=amount))
        shipments.append(dict(shipment_id=f'S{i:07d}', order_id=oid, promised_date=str(day+timedelta(days=3)), delivered_date=str(day+timedelta(days=rng.randint(1,5)))))
    if scenario == 'duplicate':
        payments += [dict(p) for p in payments[:50]]
    elif scenario == 'missing':
        payments = payments[50:]
    elif scenario == 'late':
        for p in payments[:50]:
            p['paid_date'] = '2026-12-08'
    elif scenario == 'schema':
        payments = [{('payment_amount' if k=='amount_paise' else k):v for k,v in p.items()} for p in payments]
    elif scenario == 'negative':
        payments[0]['amount_paise'] = -100
    elif scenario != 'clean':
        raise ValueError('Unknown scenario')
    for name, rows in [('orders',orders),('payments',payments),('shipments',shipments)]:
        write_csv(root / f'{name}.csv', rows, list(rows[0]))
    return root

if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--rows', type=int, default=10000)
    p.add_argument('--scenario', choices=['clean','duplicate','missing','late','schema','negative'], default='clean')
    p.add_argument('--out', type=Path, default=Path('data/raw'))
    a = p.parse_args()
    print(generate(a.out, a.rows, a.scenario))
