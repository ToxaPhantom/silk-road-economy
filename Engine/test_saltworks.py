import unittest
from types import SimpleNamespace as S
from saltworks import Saltworks
from cities import LocalEconomy

def town(enabled=True):
    c=S(id=1,name='town',demand=50.,stock=150.,cash=300.,salt_base=2.8,salt_demand=1.4,salt_stock=0.,salt_cash=190.)
    e=LocalEconomy(c);return c,e,Saltworks(c,e,700.,enabled)
class SaltTests(unittest.TestCase):
    def test_parked(self):
        c,l,s=town(False);_,_,a=town()
        self.assertEqual(s.source_kg,a.source_kg);self.assertEqual(s.total_cash,a.total_cash)
        s.produce(0);s.consume(0);self.assertEqual(s.sold_kg+s.wages,0.)
    def test_no_funds_no_extraction(self):
        c,l,s=town();s.cash=0.;s.produce(0)
        self.assertEqual(s.extracted_kg,0.);self.assertEqual(c.salt_stock,0.)
    def test_no_grant(self):
        c,l,s=town(); s.produce(0);l.household_cash=0.;l.step(0)
        c.salt_stock=3.;s.consume(0)
        self.assertGreater(l.subsidy,0.);self.assertEqual(s.spending,0.);self.assertEqual(c.salt_stock,3.)
    def test_ten_years(self):
        c,l,s=town();money=s.total_cash+c.salt_cash+l.household_cash
        for n in range(3650):
            s.produce(n);l.last={'day':n,'bread_unit_price':1.,'unmet_kg':0.}
            s.consume(n)
            self.assertAlmostEqual(s.source_initial+s.recharge_kg-s.extracted_kg,s.source_kg,places=7)
            self.assertAlmostEqual(s.extracted_kg,s.raw_kg+s.processed_kg,places=7)
            self.assertAlmostEqual(s.processed_kg,s.output_kg+s.loss_kg,places=7)
            self.assertAlmostEqual(s.output_kg,s.finished_kg+c.salt_stock+s.consumed_kg,places=7)
            self.assertAlmostEqual(s.total_cash+c.salt_cash+l.household_cash,money,places=7)
            self.assertAlmostEqual(l.household_ledger_error,0.,places=7)
        self.assertGreater(s.consumed_kg,0.);self.assertGreater(s.distributed,0.)
    def test_bakery_integration(self):
        for stock in (100.,0.,.05):
            c,l,s=town();c.salt_stock=stock;s.enable_bakery();s.produce(0)
            c0=s.total_cash+c.salt_cash+c.cash+l.total_cash
            l.step(0);s.consume(0)
            self.assertAlmostEqual(s.recipe_desired_kg,l.baked_kg*.015)
            self.assertAlmostEqual(l.baked_kg,s.embedded_kg/.015+s.unsalted_bread_kg)
            self.assertAlmostEqual(stock-c.salt_stock,s.consumed_kg)
            self.assertAlmostEqual(s.consumed_kg,s.direct_kg+s.embedded_kg)
            self.assertAlmostEqual(s.unmet_kg,s.recipe_desired_kg+s.direct_desired_kg-s.consumed_kg)
            self.assertAlmostEqual(s.total_cash+c.salt_cash+c.cash+l.total_cash-c0,l.subsidy)
            self.assertAlmostEqual(s.direct_desired_kg,c.salt_demand*.1)
            if stock==0:self.assertEqual((s.embedded_kg,s.bakery_spending),(0.,0.))
            else:self.assertGreater(s.bakery_spending,0.)
