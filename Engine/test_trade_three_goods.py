"""Checks all constituent commodities of a shared cart and finite buyer purses."""
import unittest
from types import SimpleNamespace
from trade import Trade

def fixture(mixed=False,allow_salt=True):
    cities=[SimpleNamespace(id=i,stock=s,demand=100.,cash=10000.,local_offer_forecast=100.,
        cloth_stock=u,cloth_cash=10000.,cloth_demand=1.,cloth_forecast=1.,cloth_base=15.,
        salt_stock=v,salt_cash=10000.,salt_demand=2.,salt_forecast=2.,salt_base=2.8)
        for i,(s,u,v) in enumerate(((410.,70.,130.),(150.,1.,1.),(300.,15.,40.)))]
    t=Trade(cities,textiles=True,salt=True,salt_routes=allow_salt,mixed_loads=mixed)
    # Only one can fund a trip in this fixture; all 30 people, vehicles retained.
    for m in t.merchants:m.cash=0.
    t.merchants[7].cash=20000.
    return cities,t

class ThreeGoods(unittest.TestCase):
    def test_manifest_eta_costs_and_lots(self):
        cs,t=fixture(True)
        fs=['stock','cloth_stock','salt_stock'];ws=['cash','cloth_cash','salt_cash'];goods=['grain','cloth','salt']
        opening=[sum(getattr(c,n) for c in cs) for n in fs]
        money=t.total_cash+sum(getattr(c,n) for c in cs for n in ws)
        for day in range(8):
            t.arrive(day);t.step(day)
            self.assertAlmostEqual(money,t.total_cash+sum(getattr(c,n) for c in cs for n in ws),6)
            for g,field,start in zip(goods,fs,opening):
                self.assertAlmostEqual(start,sum(getattr(c,field) for c in cs)+sum(t.cargo_kg(m,g) for m in t.merchants),7)
            for m in t.merchants:self.assertLessEqual(t.cargo_kg(m),m.capacity+1e-9)
            if day==0:
                self.assertEqual(len(t.merchants),30)
                self.assertEqual((t.trips,t.mixed_trips,t.secondary_lots),(1,1,2))
                m=t.merchants[7]; self.assertGreater(t.committed_to(m.dest,m.eta,'salt'),0)
            if day<2:self.assertEqual(t.delivered_kg+t.salt_delivered_kg+t.cloth_delivered_kg,0)
        self.assertAlmostEqual(sum(m.spent for m in t.merchants),sum(sum(t.tradebooks[g][3]) for g in goods),7)
        self.assertAlmostEqual(sum(m.proceeds for m in t.merchants),sum(sum(t.tradebooks[g][4]) for g in goods),7)
        self.assertEqual(t.grain_trips+t.salt_trips+t.cloth_trips,t.trips)
    def test_partial_arrival_different_purses(self):
        cs,t=fixture(True);t.step(0);m=t.merchants[7];dest=cs[m.dest]
        self.assertGreater(t.salt_in_transit_kg,0)
        dest.salt_cash=0.;t.arrive(2)
        self.assertEqual(t.salt_delivered_kg,0);self.assertGreater(t.cloth_delivered_kg,0);self.assertGreater(t.delivered_kg,0)
        self.assertGreater(t.cargo_kg(m,'salt'),0);t.step(2);self.assertEqual(m.dest,-1)
        dest.salt_cash=10000.;t.arrive(3)
        self.assertEqual(t.cargo_kg(m),0);self.assertGreater(t.salt_delivered_kg,0)
    def test_local_only(self):
        cs,t=fixture(True,False)
        for day in range(6):t.arrive(day);t.step(day)
        self.assertEqual(t.salt_delivered_kg,0);self.assertEqual(t.salt_trips,0)
    def test_homogeneous_default(self):
        cs,t=fixture()
        for day in range(6):t.arrive(day);t.step(day)
        self.assertEqual(t.mixed_trips,0);self.assertEqual(t.secondary_lots,0)
if __name__=='__main__':unittest.main()
