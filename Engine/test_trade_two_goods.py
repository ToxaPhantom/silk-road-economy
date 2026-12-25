"""Physical trade only, no production/subsidy; kg never count across two books."""
import unittest
from types import SimpleNamespace
from trade import Trade

def setup(dual=True,poor=False):
    cs=[SimpleNamespace(id=i,stock=s,cash=10000.,demand=500.,local_offer_forecast=500.,
             cloth_stock=u,cloth_cash=10000.,cloth_demand=10.,cloth_forecast=10.,cloth_base=15.)
        for i,(s,u) in enumerate(((3400.,20.),(250.,700.),(1300.,130.)))]
    return cs,Trade(cs,constrained=poor,textiles=dual)

class TwoGoods(unittest.TestCase):
    def test_conservation_competing_loads(self):
        cs,t=setup(); start=sum(c.cash+c.cloth_cash for c in cs)+t.total_cash
        wheat=sum(c.stock for c in cs); cloth=sum(c.cloth_stock for c in cs)
        self.assertEqual(len(t.merchants),30)
        for d in range(18):
            t.arrive(d);t.step(d)
            self.assertAlmostEqual(sum(c.cash+c.cloth_cash for c in cs)+t.total_cash,start,6)
            self.assertAlmostEqual(sum(c.stock for c in cs)+t.in_transit_kg,wheat,7)
            self.assertAlmostEqual(sum(c.cloth_stock for c in cs)+t.cloth_in_transit_kg,cloth,7)
            self.assertTrue(all(m.cash>=-1e-8 and 0<=m.cargo<=m.capacity for m in t.merchants))
            if d<2:self.assertEqual(t.delivered_kg+t.cloth_delivered_kg,0)
        self.assertGreater(t.delivered_kg,0);self.assertGreater(t.cloth_delivered_kg,0)
        self.assertEqual(t.grain_trips+t.cloth_trips,t.trips)
    def test_default_no_cloth(self):
        cs,t=setup(False)
        for d in range(10):t.arrive(d);t.step(d)
        self.assertEqual(t.cloth_delivered_kg,0); self.assertEqual(t.cloth_trips,0)
    def test_liquidity_and_unsold_cargo(self):
        cs,t=setup(poor=True); t.step(0)
        grain=t.in_transit_kg;cloth=t.cloth_in_transit_kg
        self.assertGreater(grain,0);self.assertGreater(cloth,0)
        for c in cs:c.cash=0.;c.cloth_cash=0.
        for d in range(1,5):t.arrive(d)
        self.assertEqual(t.delivered_kg+t.cloth_delivered_kg,0)
        self.assertAlmostEqual(t.in_transit_kg,grain);self.assertAlmostEqual(t.cloth_in_transit_kg,cloth)
        # A cash injection into ONLY the cloth market cannot settle a wheat sale.
        for c in cs:c.cloth_cash=10000.
        t.arrive(5)
        self.assertEqual(t.delivered_kg,0);self.assertAlmostEqual(t.cloth_delivered_kg,cloth)
    def test_committed_cargo_by_good(self):
        cs,t=setup(); t.step(0)
        for g,qty in [('grain',t.in_transit_kg),('cloth',t.cloth_in_transit_kg)]:
            self.assertAlmostEqual(sum(t.committed_to(i,3,g) for i in range(3)),qty)
            self.assertEqual(sum(t.committed_to(i,1,g) for i in range(3)),0)
if __name__=='__main__':unittest.main()
