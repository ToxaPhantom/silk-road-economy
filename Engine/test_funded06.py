import math,unittest,tempfile,csv
from pathlib import Path
from types import SimpleNamespace as NS
from cities import LocalEconomy
from livestock import Lots,Beast
from contracts06 import OrderBook
from chain06 import DemandChain,Y,LIVE,LAB
from simulation import run
class FundedOrders(unittest.TestCase):
    def setUp(self):
        self.money={'retailer':30.,'curer':10.,'supplier':0.};self.p=OrderBook('A',self.money.get,self.money.__setitem__)
        self.s=Lots();self.t=Lots();self.s.put([(4,2.),(7,2.)])
    def pay(self,a):self.money['supplier']+=a
    def test_custody_partial_then_deadline_and_no_double_close(self):
        a=self.p.place('retailer',0,3,3.,2.);self.assertEqual(24.,self.money['retailer']);self.assertEqual(6.,self.p.held);self.assertEqual(0.,self.money['supplier'])
        self.p.deliver(a,1,1.5,self.s,self.t.put,self.pay)
        self.assertEqual(self.t.peek(1.5),[(4,1.5)]);self.assertEqual(3.,self.p.held)
        with self.assertRaises(ValueError):self.p.deliver(a,3,1.,self.s,self.t.put,self.pay)
        self.p.cancel(a,3,'deadline');self.assertEqual(self.money,{'retailer':27.,'curer':10.,'supplier':3.});self.assertEqual(self.p.held,0.)
        with self.assertRaises(ValueError):self.p.cancel(a,3)
        self.p.check()
    def test_reject_invalid_and_unpaid_and_excess_and_expired(self):
        for v in (-1,0,float('nan'),float('inf'),1e9):
            with self.assertRaises(ValueError):self.p.place('curer',0,8,v,1.)
        a=self.p.place('retailer',0,8,3.,2.)
        with self.assertRaises(ValueError):self.p.place('retailer',1,7,1.,1.)
        for day,q in [(1,3.2),(6,2.),(0,1.),(8,1.)]:
            with self.assertRaises(ValueError):self.p.deliver(a,day,q,self.s,self.t.put,self.pay)
        self.assertEqual(self.s.kg,4.);self.assertEqual(self.p.held,6.)
    def test_micro_qty_not_written_off_with_large_cash_value(self):
        self.money['retailer']=1e14
        a=self.p.place('retailer',0,5,1.,1e14)
        self.p.deliver(a,1,1.-5.e-13,self.s,self.t.put,self.pay)
        self.assertEqual(a.status,'open');self.assertGreater(a.held,40.)
        self.p.cancel(a,2);self.p.check()
    def test_reversed_timestamp_and_two_legal_batches(self):
        a=self.p.place('retailer',0,4,3.,2.);self.p.deliver(a,2,1.,self.s,self.t.put,self.pay)
        with self.assertRaises(ValueError):self.p.cancel(a,1)
        with self.assertRaises(ValueError):self.p.deliver(a,1,1.,self.s,self.t.put,self.pay)
        self.p.deliver(a,2,2.,self.s,self.t.put,self.pay);self.p.check()
        with self.assertRaises(ValueError):self.p.deliver(a,2,1.,self.s,self.t.put,self.pay)
class Production(unittest.TestCase):
    def chain(self):
        c=NS(id=0,name='A',demand=180000/365,salt_stock=100.,salt_cash=800.,salt_base=2.8,salt_demand=3000/365.)
        l=LocalEconomy(c);x=DemandChain(c,l,1000,0);return x,c,l
    def test_absent_buyers_does_not_slaughter_eligible_animal(self):
        x,c,l=self.chain();x.herd=[Beast(-730,1,245.)];w=x.wallets.copy()
        x.process_market(1);self.assertEqual(1,len(x.herd));self.assertEqual(0.,x.m['FreshMade']);self.assertEqual(w,x.wallets)
    def test_deposit_does_not_finance_supplier_live_purchase(self):
        x,c,l=self.chain();x.herd=[Beast(-730,1,245.)];x.wallets['slaughter']=0.;x.order.place('curer',0,3,90.,3.)
        x.process_market(1);self.assertEqual(x.last_plant_reason,'insufficient_capital');self.assertEqual(x.order.held,270.);self.assertFalse(x.m['FreshMade'])
    def test_real_kg_and_buyer_debits_then_only_accepted_delivery_paid(self):
        x,c,l=self.chain();x.herd=[Beast(-730,1,245.)];old=x.wallets.copy();x.order.place('curer',0,4,100.,4.)
        x.process_market(1);self.assertEqual(x.m['SlaughterHeads'],1);self.assertAlmostEqual(x.m['FreshMade'],245*Y)
        self.assertAlmostEqual(x.wallets['slaughter'],old['slaughter']-(LIVE+LAB)*245+400)
        self.assertAlmostEqual(x.raw_lots.kg,100.);self.assertEqual(x.raw_lots.peek(1.),[(6,1.)])
        x.check()
    def test_insolvency_refund_and_no_new_buying(self):
        x,c,l=self.chain();cash=c.fresh_meat_cash;a=x.order.place('retailer',0,5,2.,6.);x.closed_facilities.add('slaughter')
        x.dawn(0);self.assertEqual(x.order.held,0.);self.assertEqual(a.reason,'facility_closed');self.assertEqual(c.fresh_meat_cash,cash)
        x.write_new_orders(1);self.assertFalse(x.order.live)
    def test_do_not_sell_one_lot_twice_or_count_unaffordable_cattle(self):
        x,c,l=self.chain();x.herd=[Beast(-730,1,245.)];x.wallets['slaughter']=0.;x.observed.append((5.,3.))
        x.fresh.put([(1,50.),(3,2.)]);x.write_new_orders(0)
        self.assertAlmostEqual(sum(o.remaining for o in x.order.live.values()),2.)
    def test_salt_and_shift_cap_even_if_raw_already_paid(self):
        x,c,l=self.chain();x.raw_lots.put([(5,50.)]);x._prod=0;l.last={'day':0,'bread_unit_price':2.,'unmet_kg':0.}
        c.salt_stock=0.;x.consume(0);self.assertEqual(x.raw_lots.kg,50.);self.assertFalse(x.wip)
    def test_drought_water_reduced_only_in_target_year_region(self):
        from v06_runner import Policy06
        p=object.__new__(Policy06);p.scenario='drought'
        self.assertEqual(p.water_factor(4*365,0),.68);self.assertEqual(p.water_factor(4*365,2),1.);self.assertEqual(p.water_factor(5*365,1),1.)
    def test_cli_02_matched_opening_and_world_cash(self):
        with tempfile.TemporaryDirectory() as d:
            a=run('normal',30,Path(d)/'a');b=run('v06_normal',30,Path(d)/'b');self.assertEqual(a['initial_cash'],b['initial_cash']);self.assertEqual(a['initial_meat'],b['initial_meat'])
            self.assertLess(b['max_cash_error'],1e-6)
            with (Path(d)/'b/orders.csv').open() as f:rows=list(csv.DictReader(f))
            funded=sum(float(o['funded']) for o in rows);self.assertAlmostEqual(funded,b['final']['OrdersFunded'])
if __name__=='__main__':unittest.main()
