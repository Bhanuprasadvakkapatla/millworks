import pandas as pd
import pytest
from analytics import answer, forecast, scenario, anomalies, FIELDS


def sample():
    x = pd.DataFrame({'period':pd.date_range('2023-01',periods=24,freq='MS').strftime('%Y-%m-01')})
    x[FIELDS] = [90.,30.,100.,60.,10.]
    return x.assign(product_family='Pumps',territory_name='East',customer_name='A')


def test_holdout():
    x=sample()
    x.loc[21:,'net_sales']=180
    future, metrics=forecast(x)
    assert metrics.mae_usd.tolist()==[90,90,0,0]
    assert metrics.wape_pct.tolist()==[50,50,0,0]
    assert future.period.iloc[0]=='2025-01-01'
    assert forecast(x.head(14))[0].empty


def test_scenario():
    x=sample()
    assert scenario(x,0,0,0,0).equals(x)
    assert scenario(x,0,10,10,0).gross_margin.iloc[0]==pytest.approx(22)
    assert scenario(x,0,100,0,0).net_sales.sum()==0


def test_signal():
    x=sample()
    x.loc[6,'net_sales']=60
    a=anomalies(x)
    assert a.iloc[0].metric=='discount_pct'
    assert a.iloc[0].baseline==pytest.approx(10)
    assert a.iloc[0].observed==pytest.approx(40)


def test_evidence():
    x=sample()
    b=pd.DataFrame({'territory_name':['East'],'budget_revenue':[2500]})
    def ask(i):
        return answer(i,x,x,b,'Scope')
    assert ask(3)[1].variance.iloc[0]==-340
    assert ask(1)[1].gross_margin.iloc[0]==720
    assert 'No family' in ask(0)[0]
    assert 'No.' in ask(2)[0]
    assert 'Draft' in ask(4)[0]
    assert all('Scope' in ask(i)[0] for i in range(6))
    assert ask(5)[1].empty
    assert answer(3,x,x,None,'Scope')[1].empty
