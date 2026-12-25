"""Isolated producer, warehouse and final consumer test; not three-city results."""
from types import SimpleNamespace
import unittest
import market
from agriculture import Farm,SOW,YEAR,WEIGHTS
from warehouse import Store

def trial(enabled,drought=False,support=True):
    d=180000/365
    c=SimpleNamespace(demand=d,stock=3*d,cash=15*d)
    f=Farm(500000,d,seasonal=True)
    w=Store(c)
    endowment=f.initial_kg+c.stock
    private=5*d; subsidy=used=deficit=base=0.; initialcash=c.cash+w.total_cash+private
    sumprice=peakmass=peakcash=0.; seasonal={k:[0.,0.,0] for k in (27.5,47.5,70.)}
    for day in range(3650):
        if day%365==SOW:
            frac=f.recommend_area((f.sold_kg-base)/365 if day>=365 else d,d,
                                  external_stocks_kg=c.stock+w.total_kg)
            f.plan_area(frac);base=f.sold_kg
        f.step(day,0.55 if drought and day//365==4 else 1.)
        if enabled:
            offer=w.farm_offer(day,f);q,p=w.take_from_farm(day,f,offer)
            release,_=w.feed_market(day);private+=p
            if day%7==6:private+=w.dividend()
        else:
            offer=f.offer(day,c.stock,d);q=market.max_sell_qty(c.stock,d,offer,offer,c.cash)
            q=f.sell(q);p=market.sell_revenue(c.stock,d,q);c.cash-=p;private+=p;c.stock+=q;release=q
        # Isolated lab: retail margin disbursed as income, after holding 15 days liquidity.
        if day%7==6:
            inc=max(0.,c.cash-15*d);c.cash-=inc;private+=inc
        available=min(d,c.stock);price=market.buy_cost(c.stock,d,available)
        if support and price>private:
            subsidy+=price-private;private=price
        take=market.max_buy_qty(c.stock,d,available,private)
        paid=market.buy_cost(c.stock,d,take);private-=paid;c.cash+=paid
        c.stock-=take;used+=take;deficit+=d-take
        peakmass=max(peakmass,abs(endowment+f.harvest_kg-f.loss_kg-f.seed_used_kg-used-f.total_kg-c.stock-w.total_kg))
        peakcash=max(peakcash,abs(initialcash+subsidy-private-w.total_cash-c.cash))
        if w.total_kg>w.capacity+1e-8 or min(w.total_kg,w.total_cash,c.stock,private)<-1e-8: raise AssertionError('stocks')
        if abs(w.pnl-(w.release_receipts-w.intake_spend+w.cost))>1e-5: raise AssertionError('historic cost')
        if day>=365:
            row=seasonal[WEIGHTS[day%365]];row[0]+=q;row[1]+=release;row[2]+=1
            sumprice+=market.price(c.stock,d)
    flows={k:(ing/n,out/n) for k,(ing,out,n) in seasonal.items()}
    return dict(flows=flows,short=deficit,subsidy=subsidy,price=sumprice/(3650-365),warehouse=w.total_kg,
                stock=c.stock+f.total_kg+w.total_kg,peakmass=peakmass,peakcash=peakcash)

class StoreCheck(unittest.TestCase):
    def test_matched_control(self):
        a=trial(False);b=trial(True)
        self.assertLess(max(b['peakcash'],b['peakmass']),1e-4)
        self.assertGreater(b['flows'][70.][0]/b['flows'][27.5][0],1.7)
        self.assertLess(b['flows'][70.][1]/b['flows'][27.5][1],1.10)
        self.assertLess(b['short'],1.);self.assertLess(a['short'],1.)
    def test_drought_does_not_create_goods(self):
        r=trial(True,True)
        self.assertLess(max(r['peakcash'],r['peakmass']),1e-4)
        self.assertGreater(r['short'],0.)
    def test_no_support_and_cash_ceiling(self):
        r=trial(True,support=False)
        self.assertEqual(r['subsidy'],0);self.assertLess(max(r['peakcash'],r['peakmass']),1e-4)
        c=SimpleNamespace(demand=500.,stock=1500.,cash=10.)
        f=Farm(500000.,500.,seasonal=True);f.step(0);w=Store(c);w.total_cash=0.
        offer=w.farm_offer(0,f);self.assertEqual(w.take_from_farm(0,f,offer),(0.,0.))
        self.assertEqual(w.feed_market(0),(0.,0.))
