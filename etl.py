"""Generate and validate the Millworks snapshot from the current directory."""
import json
import math
import random
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

DIMS = dict(customer='customer_id', territory='territory_id', product='product_id',
            channel='channel_id', date='date')
GRAIN = ['period', 'product_family_id', 'territory_id']
FACT = 'sales_order_lines'
PLAN = 'budget_monthly'
FAMILIES = 'Pumps Valves Motors Bearings Sensors Seals Couplings Filters Gearboxes Drives Fans Belts'.split()


def generate():
    rng = random.Random(71)
    Path('source').mkdir(exist_ok=True)

    def write(name, columns, records):
        pd.DataFrame(records, columns=columns.split()).to_csv(f'source/{name}.csv', index=False)

    write('dim_customer', 'customer_id customer_name segment industry active_flag',
          [(f'C{i}', 'Atlas Works' if not i else f'Foundry Client {i:02}',
            ['Enterprise', 'Midmarket', 'Small'][i % 3], ['Energy', 'Automotive', 'Industrial', 'Mining', 'Water'][i % 5], 1)
           for i in range(32)])
    write('dim_product', 'product_id sku product_name product_family_id product_family launch_date active_flag',
          [(f'P{i}', f'MW-{1000+i}', FAMILIES[i//4]+f' Series {1+i%4}', f'F{i//4}', FAMILIES[i//4],
            '2025-04-01' if i == 47 else '2022-01-01', 1) for i in range(48)])
    write('dim_territory', 'territory_id territory_name region effective_start effective_end current_flag',
          [(f'T{i}', name, ['North', 'South', 'East', 'West'][i//2], '2022-01-01', '2099-12-31', 1)
           for i, name in enumerate('Lakes Prairie Gulf Delta Atlantic Hudson Sierra Pacific'.split())])
    write('dim_channel', 'channel_id channel_name', [(f'H{i}', name) for i, name in enumerate(['Direct', 'Distributor', 'Online'])])
    write('dim_date', 'date month_start month_label quarter year fiscal_year fiscal_quarter',
          [(d.date(), d.replace(day=1).date(), d.strftime('%Y-%m'), d.quarter, d.year, d.year, d.quarter)
           for d in pd.date_range('2023-01-01', '2025-12-31')])
    lines, plans = [], []
    for t, month in enumerate(pd.date_range('2023-01-01', '2025-12-01', freq='MS')):
        scale = (1 + .006*t) * (1 + .15*math.sin(t*math.pi/6))
        for family in range(12):
            for area in range(8):
                units = round((135 if area == 0 else 66)*scale)
                plans.append([month.date(), f'F{family}', f'T{area}', round(units*(58+12*family)*.92, 2), units])
                for j in range(4):
                    customer = area + 8*j
                    if t >= 24:
                        customer = {4: 8, 8: 4}.get(customer, customer)
                    p = family*4 + rng.randrange(3 if family == 11 and t < 27 else 4)
                    q = round(scale*rng.randint(8, 24)*(5 if customer == 0 and t < 33 else 1))
                    price = 55 + family*12 + 2*(p % 4)
                    discount = rng.uniform(.04, .12) + (.18 if family == 0 and 30 <= t <= 32 else 0)
                    net = round(price*(1-discount), 2)
                    cost = round(price*(.60 + .02*(p % 4)), 2)
                    d = month + pd.Timedelta(days=rng.randrange(23))
                    lines.append([f'O{len(lines)+1}', 1, d.date(), (d+pd.Timedelta(days=4)).date(),
                                  f'C{customer}', f'P{p}', f'T{area}', f'H{rng.randrange(3)}', q, price, net,
                                  round((price-net)*q, 2), round(net*q, 2), cost, round(cost*q, 2),
                                  'usd', 'Cancelled' if rng.random() < .01 else 'Posted'])
    lines.append(lines[0].copy())
    for col, bad in [(2, '2023-02-31'), (4, 'C999'), (8, -1), (9, 99999), (12, 1), (13, ''), (15, 'EUR')]:
        row = lines[0].copy()
        row[0], row[col] = f'QA{col}', bad
        lines.append(row)
    write(FACT, 'order_id line_id order_date ship_date customer_id product_id territory_id channel_id quantity unit_list_price unit_net_price discount_amount extended_net_sales unit_standard_cost extended_cost currency_code status', lines)
    write(PLAN, 'period product_family_id territory_id budget_revenue budget_units', plans)


def transform():
    run = dict(ingest_run_id=uuid.uuid4().hex, ingested_at=datetime.now(timezone.utc).isoformat())
    bronze = Path('bronze') / run['ingest_run_id']
    bronze.mkdir(parents=True)
    tables = {}
    for name in [FACT, PLAN] + ['dim_'+k for k in DIMS]:
        file = name+'.csv'
        raw = pd.read_csv(Path('source')/file, dtype=str, keep_default_na=False)
        raw = raw.assign(**run, source_file=file, source_row_number=range(2, len(raw)+2))
        raw.to_csv(bronze/file, index=False)
        tables[name] = raw
    for dim, key in DIMS.items():
        d = tables['dim_'+dim]
        for c in d.columns[:-4]:
            d[c] = d[c].str.strip()
        if d.empty or d[key].duplicated().any() or d.eq('').any().any():
            raise ValueError('Invalid dimension '+dim)
    products = tables['dim_product']
    families = products.set_index('product_id').product_family_id
    plan = tables[PLAN]
    for c in ['budget_revenue', 'budget_units']:
        plan[c] = pd.to_numeric(plan[c])
        if not plan[c].between(0, 1e12).all():
            raise ValueError('Invalid budget '+c)
    expected = pd.MultiIndex.from_product([tables['dim_date'].month_start.unique(), families.unique(),
                                            tables['dim_territory'].territory_id], names=GRAIN)
    if plan.duplicated(GRAIN).any() or not expected.difference(plan.set_index(GRAIN).index).empty or len(plan)!=len(expected):
        raise ValueError('Invalid plan grain or incomplete budget')

    raw = tables[FACT]
    x = raw.copy()
    reason = pd.Series('', index=x.index)

    def reject(mask, code):
        reason.loc[mask & reason.eq('')] = code

    reject(x.order_id.str.strip().eq('') | ~x.line_id.str.fullmatch('[1-9][0-9]*'), 'bad_id')
    reject(x.duplicated(['order_id','line_id']), 'duplicate')
    for col in ['order_date','ship_date']:
        x[col] = pd.to_datetime(x[col], format='%Y-%m-%d', errors='coerce')
        reject(~x[col].isin(pd.to_datetime(tables['dim_date'].date)), 'invalid_date')
    reject(x.ship_date < x.order_date, 'invalid_date')
    for dim, key in DIMS.items():
        if dim != 'date':
            reject(~x[key].isin(tables['dim_'+dim][key]), 'unknown_'+dim)
    reject(x.order_date < pd.to_datetime(x.product_id.map(products.set_index('product_id').launch_date)), 'pre_launch')
    x['currency_code'] = x.currency_code.str.strip().str.upper()
    reject(x.currency_code.ne('USD'), 'unsupported_currency')
    reject(~x.status.isin(['Posted','Cancelled']), 'unsupported_status')
    for col in ['quantity','unit_list_price','unit_net_price','unit_standard_cost','extended_cost','extended_net_sales','discount_amount']:
        x[col] = pd.to_numeric(x[col], errors='coerce')
        reject(~x[col].between(0, 1e12), 'invalid_'+col)
    reject(x.quantity.mod(1).ne(0) | x.quantity.eq(0), 'invalid_quantity')
    reject(~x.unit_list_price.between(.01, 10000) | ~x.unit_net_price.between(.01, x.unit_list_price), 'invalid_price')
    gross = x.quantity*x.unit_list_price
    for actual, expected_value in [(x.extended_net_sales, x.quantity*x.unit_net_price),
                                    (x.extended_cost, x.quantity*x.unit_standard_cost),
                                    (x.discount_amount, gross-x.extended_net_sales)]:
        reject((actual-expected_value).abs() >= .005, 'reconciliation')
    quarantine = raw[reason.ne('')].assign(reason=reason)
    clean = x[reason.eq('')].copy()
    clean['quantity'] = clean.quantity.astype(int)
    tables[FACT] = clean
    posted = clean[clean.status.eq('Posted')].copy()
    if posted.empty or len(quarantine) > .01*len(raw):
        raise ValueError('No posted lines or excessive rejects. Inspect '+str(bronze))
    posted['period'] = posted.order_date.dt.strftime('%Y-%m-01')
    posted['product_family_id'] = posted.product_id.map(families)
    posted['gross_sales'] = posted.quantity*posted.unit_list_price
    posted['net_sales'] = posted.extended_net_sales
    posted['discount_amount'] = (posted.gross_sales-posted.net_sales).round(2)
    posted['cogs'] = posted.extended_cost
    posted['gross_margin'] = (posted.net_sales-posted.cogs).round(2)
    metrics = ['gross_sales','net_sales','discount_amount','cogs','gross_margin','quantity']
    summary = posted.groupby(GRAIN)[metrics].sum().round(2).rename(columns={'quantity':'units_sold'})
    monthly = plan.merge(summary, how='left', on=GRAIN, validate='one_to_one').fillna(0)
    if abs(monthly.net_sales.sum()-posted.net_sales.sum()) > .005:
        raise ValueError('Monthly sales fail reconciliation')
    run.update(bronze=len(raw), silver=len(clean), gold=len(posted), quarantined=len(quarantine), excluded=len(clean)-len(posted))
    gold = dict(tables, sales_order_lines=posted, monthly_sales=monthly, quarantine=quarantine)
    for layer, frames in [('silver',tables), ('gold',gold)]:
        Path(layer).mkdir(exist_ok=True)
        for name, frame in frames.items():
            frame.to_csv(f'{layer}/{name}.csv', index=False)
    Path('gold/run.json').write_text(json.dumps(run, indent=2))
    return run


if __name__ == '__main__':
    if '--existing' not in sys.argv:
        generate()
    print(transform())
