import unittest
from types import SimpleNamespace as NS
import market
from adaptive_trade import AdaptiveTrade,GoodSpec
from commodity_market import QuoteBook
class Lots:
 def __init__(self,ls=()):self.l=list(ls)
 def peek(self,q):
    out=[]
    for e,s in sorted(self.l):
        x=min(q,s)
        if x:out.append((e,x))
        q-=x
        if q<=0:break
    return out
 def take(self,q):
    s=self.peek(q);self.l=AdaptiveTrade._take(sorted(self.l),q)[1];return s
 def put(self,ls):self.l.extend(ls)
def basic(stocks=(1100.,10.),**kwargs):
 cs=[NS(id=i,stock=q,cash=1e5,demand=100.,local_offer_forecast=100.) for i,q in enumerate(stocks)]
 for i,c in enumerate(cs):
    c.f_stock=60. if i==0 else 0.;c.f_cash=1000.;c.f_demand=5.;c.f_base=3.;c.f_forecast=5.
    c.perishables={'f':Lots([(1,4.),(5,56.)] if i==0 else [])}
 return cs,AdaptiveTrade(cs,extra_goods={'f':GoodSpec(QuoteBook(3.,2.,1.),3.,2.)},seed=42,**kwargs)
class Npc(unittest.TestCase):
 def test_bulk_plan_partial_sale_freshness(self):
    cs,t=basic(merchants_per_city=1)
    money=t.total_cash+sum(c.cash+c.f_cash for c in cs)
    t.step(0);m=t.merchants[0];self.assertEqual(m.dest,1)
    self.assertTrue(0<t.cargo_kg(m,'f')<=60)
    self.assertLessEqual(t.cargo_kg(m),m.capacity)
    self.assertEqual(t.cargo_kg(m,'f'),sum(q for e,q in m.lots['f']))
    # Temporarily freeze all but two coins of destination's meat budget.
    frozen=cs[1].f_cash-2;cs[1].f_cash-=frozen;t.arrive(1);self.assertAlmostEqual(t.spoiled_by_good['f'],4)
    self.assertEqual(cs[1].f_stock,0);t.arrive(2)
    self.assertTrue(0<cs[1].f_stock<2)
    self.assertGreater(t.cargo_kg(m,'f'),0)
    self.assertEqual({e for e,q in cs[1].perishables['f'].l},{5})
    cs[1].f_cash+=frozen;t.arrive(3)
    self.assertAlmostEqual(t.cargo_kg(m,'f'),0)
    self.assertAlmostEqual(cs[0].f_stock+cs[1].f_stock+t.spoiled_by_good['f'],60)
    self.assertAlmostEqual(money,t.total_cash+sum(c.cash+c.f_cash for c in cs))
    self.assertAlmostEqual(t.tariffs+.0,t.tariff_rate*m.spent)
 def test_dead_fifo_not_profitable(self):
    cs,t=basic((300.,300.),merchants_per_city=1);cs[0].perishables['f']=Lots([(1,60.)]);t.step(0)
    self.assertEqual(t.f_shipped_kg,0)
 def test_route_closure_insolvency_and_no_fleet(self):
    cs,t=basic(merchants_per_city=2);t.closed_routes={(0,1)};t.insolvent_merchant_ids=set(range(4));t.step(0)
    self.assertEqual(t.trips+t.empty_trips,0)
    t.insolvent_merchant_ids.clear();t.step(1);self.assertEqual(t.trips+t.empty_trips,0)
    t.closed_routes.clear();t.step(2);self.assertGreater(t.trips,0)
    cs,t=basic(merchants_per_city=0);t.step(0);t.arrive(1);self.assertEqual(t.trips,0)
 def test_no_sale_without_buyer_no_free_purchase(self):
    cs,t=basic(merchants_per_city=1);cs[1].cash=cs[1].f_cash=0;t=AdaptiveTrade(cs,merchants_per_city=1)
    t.step(0);self.assertEqual(t.trips,0)
    cs,t=basic(merchants_per_city=1);[setattr(m,'cash',0.) for m in t.merchants];t.step(0);self.assertEqual(t.trips+t.empty_trips,0)
 def test_already_dispatched_ignores_new_closure(self):
    cs,t=basic();t.step(0);self.assertGreater(t.shipped_kg,0);t.closed_routes={(0,1),(1,0)}
    t.arrive(2);self.assertGreater(t.delivered_kg,0)
 def test_profit_identity(self):
    cs,t=basic()
    for day in range(9):
        t.arrive(day);t.step(day);t.end_of_week_income(day)
        for m in t.merchants:
            basis=m.basis+sum(x[1] for x in m.extras.values())
            self.assertAlmostEqual(m.opening+m.realized,m.cash+basis+m.distributed,6)
 def test_competitors_do_not_all_claim_same_spread(self):
    cities=[NS(id=i,stock=1250. if i!=1 else 900.,cash=1e5,demand=493.,
        local_offer_forecast=493.) for i in range(3)]
    t=AdaptiveTrade(cities,merchants_per_city=50)
    t.step(0);booked=t.committed_to(1,3)
    self.assertTrue(0<booked<350)
    self.assertEqual(cities[1].stock,900.);t.arrive(1);self.assertEqual(cities[1].stock,900.)
    t.arrive(3);self.assertAlmostEqual(cities[1].stock,900.+booked,6)
if __name__=='__main__':unittest.main()
