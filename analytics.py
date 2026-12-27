"""Controlled queries over approved synthetic Gold extracts. No external calls."""
import pandas as pd

FIELDS = ['net_sales','gross_margin','gross_sales','cogs','quantity']


def anomalies(hist):
    """Trailing six calendar months, excluding current period. Rates are points."""
    output = []
    grouped = hist.groupby(['product_family','period'])[FIELDS].sum().reset_index()
    for name, frame in grouped.groupby('product_family'):
        monthly = frame.set_index(pd.to_datetime(frame.period))[FIELDS].asfreq('MS')
        series = {
            'discount_pct': (1-monthly.net_sales/monthly.gross_sales)*100,
            'margin_pct': monthly.gross_margin/monthly.net_sales*100,
            'net_sales': monthly.net_sales
        }
        for metric, values in series.items():
            for i in range(6,len(values)):
                window = values.iloc[i-6:i]
                obs = values.iloc[i]
                if window.isna().any() or pd.isna(obs):
                    continue
                base = window.median()
                floor = abs(base)*.3 if metric=='net_sales' else 4
                threshold = max(floor, 3*1.4826*(window-base).abs().median())
                delta = obs-base
                if abs(delta)>threshold:
                    output.append([values.index[i].strftime('%Y-%m-01'),name,metric,
                                   base,obs,delta,threshold,'up' if delta>0 else 'down',
                                   'high' if abs(delta)>2*threshold else 'review'])
    return pd.DataFrame(output, columns='period product_family metric baseline observed deviation threshold direction severity'.split())


def forecast(hist):
    """Annual seasonal repeat vs last month. Last three months held out."""
    ordered = hist.groupby('period')[FIELDS].sum()
    ordered.index = pd.to_datetime(ordered.index)
    ordered = ordered.sort_index().asfreq('MS', fill_value=0)
    if len(ordered)<15:
        return pd.DataFrame(),pd.DataFrame()
    train, test = ordered.iloc[:-3],ordered.iloc[-3:]
    metrics = []
    for col in FIELDS[:2]:
        actual = test[col].to_numpy()
        for model,pred in [('Seasonal',train[col].iloc[-12:-9].to_numpy()),
                           ('Last month',train[col].iloc[-1])]:
            errors = abs(actual-pred)
            denom = abs(actual).sum()
            metrics.append([col,model,*test.index[[0,-1]].strftime('%Y-%m-01'),
                            errors.mean(),100*errors.sum()/denom if denom else None])
    future = ordered.iloc[-12:-9].reset_index(drop=True)
    future.insert(0,'period',pd.date_range(ordered.index[-1],periods=4,freq='MS')[1:].strftime('%Y-%m-01'))
    return future,pd.DataFrame(metrics,columns='metric model start end mae_usd wape_pct'.split())


def scenario(future,price,discount,volume,growth):
    if future.empty:
        return future.copy()
    if min(price,volume,growth)<-100:
        raise ValueError('Assumptions would imply negative prices or volume')
    factor = (1+volume/100)*(1+growth/100)
    out = future.copy()
    rate = (1-future.net_sales/future.gross_sales.where(future.gross_sales>0)).fillna(0)
    out['gross_sales'] = future.gross_sales*(1+price/100)*factor
    out['net_sales'] = out.gross_sales*(1-(rate+discount/100).clip(0,1))
    out['quantity'] = future.quantity*factor
    out['cogs'] = future.cogs*factor
    out['gross_margin'] = out.net_sales-out.cogs
    return out


def movements(rows,prior,key):
    def totals(df):
        return df.groupby(key).net_sales.sum()
    x = pd.concat([totals(rows),totals(prior)],axis=1,keys=['sales','prior']).fillna(0)
    return x.assign(change=x.sales-x.prior).rename_axis('name').reset_index()


def answer(index,rows,prior,budget,context):
    """Each branch is a fixed aggregate query. No generated SQL or model access."""
    def result(text, evidence=None):
        return f'{text}\n\n{context}', evidence if evidence is not None else pd.DataFrame()
    if index not in range(5) or rows.empty:
        return result('Unsupported request or no eligible sales.')
    if index==1:
        df = rows.groupby('customer_name')[['gross_margin','net_sales']].sum().nlargest(5,'gross_margin').reset_index()
        return result(f'customer_margin • {df.customer_name.iloc[0]} leads at USD {df.gross_margin.iloc[0]:,.2f} in gross margin (net sales less standard cost).',df)
    if index==3:
        if budget is None or budget.empty:
            return result('No matching plan at this grain.')
        df = pd.concat([rows.groupby('territory_name').net_sales.sum(),
                        budget.groupby('territory_name').budget_revenue.sum()],axis=1)
        if df.budget_revenue.isna().any():
            return result('Incomplete plan coverage.')
        df = df.fillna(0)
        df['variance'] = df.net_sales-df.budget_revenue
        df = df.sort_values('variance',key=abs,ascending=False)
        return result(f'territory_variance • {df.index[0]} has the largest absolute gap. Net sales less plan equals USD {df.variance.iloc[0]:+,.2f}.',df.reset_index())
    if prior is None or prior.empty:
        return result('A prior comparison period is required.')
    if index==2:
        ev = []
        for label,d in [('Prior',prior),('Selected',rows)]:
            gross,net = d.gross_sales.sum(),d.net_sales.sum()
            if gross<=0:
                return result('Discount rate unavailable.')
            ev.append([label,100*(gross-net)/gross,net])
        df = pd.DataFrame(ev,columns=['window','discount_pct','net_sales'])
        if min(ev[0][1:])<=0:
            return result('Growth undefined for nonpositive prior values.',df)
        dr,sr = [(ev[1][i]/ev[0][i]-1)*100 for i in (1,2)]
        verdict = 'Yes' if dr>0 and dr>sr else 'No'
        return result(f'rate_growth • {verdict}. Discount rate (list less net divided by list) changed {dr:+.2f}% relative to prior versus {sr:+.2f}% for net sales.',df)
    fam = movements(rows,prior,'product_family')
    if index==0:
        df = fam.nsmallest(5,'change')
        msg = f'{df.name.iloc[0]} had the largest decline, USD {abs(df.change.iloc[0]):,.2f}.' if df.change.iloc[0]<0 else 'No family declined.'
        return result('family_change • Net sales less prior net sales. '+msg,df)
    top = []
    for k,df in [('Family',fam),('Territory',movements(rows,prior,'territory_name'))]:
        top.append(df.sort_values('change',key=abs,ascending=False).head(3).assign(level=k))
    lines = [f'{d.level.iloc[0]} leader by absolute movement was {d.name.iloc[0]} (USD {d.change.iloc[0]:+,.2f}).' for d in top]
    return result('Draft — analyst review required\n\nmovement_summary • Posted net sales change versus prior. '+' '.join(lines),pd.concat(top,ignore_index=True))
