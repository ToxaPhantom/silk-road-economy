import unittest
from types import SimpleNamespace as NS
from textile import Textile
from cities import LocalEconomy

class TextileTests(unittest.TestCase):
    def setup_world(self,enabled=True):
        c=NS(id=1,name='Bukhara',demand=10.,cash=1000.,stock=30.,cloth_demand=1.,cloth_base=15.,cloth_stock=0.,cloth_cash=150.)
        e=LocalEconomy(c);x=Textile(c,e,500.,enabled);return c,e,x
    def test_disabled(self):
        c,e,x=self.setup_world(False); _,_,other=self.setup_world()
        self.assertEqual((x.total_cash,x.raw_kg,x.seed_kg),(other.total_cash,other.raw_kg,other.seed_kg))
        x.produce(0);x.consume(0);self.assertEqual(x.harvest_kg+x.consumed_kg,0.)
    def test_no_use_of_bread_support(self):
        c,e,x=self.setup_world()
        e.household_cash=0.; e.step(0); self.assertGreater(e.subsidy,0.)
        # Retail stock physically on shelf, but none of today's grant available.
        c.cloth_stock=10.; x.produce(0); # use earnings only after a one-day bread reserve
        before=e.household_cash; x.consume(0)
        self.assertLessEqual(x.spending,max(0.,before-c.demand*e.last['bread_unit_price']))
    def test_mass_and_earned_cash(self):
        c,e,x=self.setup_world()
        initial=x.total_cash+c.cloth_cash+e.household_cash
        initial_raw=x.raw_kg
        for day in range(3650):
            x.produce(day);e.last={'day':day,'bread_unit_price':1.,'unmet_kg':0.};x.consume(day)
            self.assertAlmostEqual(x.total_cash+c.cloth_cash+e.household_cash,initial,places=7)
            self.assertAlmostEqual(x.seed_initial+x.seed_grown_kg-x.seed_used_kg,x.seed_kg,places=7)
        self.assertGreater(x.harvest_kg,0.);self.assertGreater(x.spending,0.)
        self.assertAlmostEqual(x.consumed_kg+c.cloth_stock+x.finished_kg+x.loss_kg+x.raw_kg,initial_raw+x.harvest_kg,places=7)
        self.assertLessEqual(x.weaver_dividends,x.weaver_profit+1e-8)
        self.assertLessEqual(x.farm_dividends,x.farm_profit+1e-8)
        self.assertAlmostEqual(e.household_ledger_error,0.,places=7)
    def test_sowing_epsilon(self):
        _,_,x=self.setup_world(); x.farm_cash=-1e-13;x._last_prod=79
        x.produce(80);self.assertEqual(x.crop_paid,0.);self.assertEqual(x.hectares_sown,0.)
        _,_,y=self.setup_world();y.farm_cash=-.001;y._last_prod=79
        with self.assertRaises(ArithmeticError):y.produce(80)
