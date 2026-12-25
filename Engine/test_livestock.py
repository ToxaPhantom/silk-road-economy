"""Focused unit contracts, no external dependencies or files. Synthetic stocks."""
from types import SimpleNamespace as NS
import unittest,tempfile
from pathlib import Path
from cities import LocalEconomy
from livestock import Chain,Beast,Lots,combined
from simulation import run
class MeatPhysics(unittest.TestCase):
    def chain(self):
        c=NS(id=0,demand=180000/365,salt_stock=100.,salt_cash=800.,salt_base=2.8,salt_demand=3000/365.)
        l=LocalEconomy(c);x=Chain(c,l,1000,0);return x,c,l
    def test_fefo_split_partial_delivery_and_expiry(self):
        s=Lots();s.put([(8,10.),(3,4.),(6,7.)]);self.assertEqual(s.peek(6),[(3,4.),(6,2.)])
        destination=Lots();cargo=s.take(8.);destination.put(cargo)
        self.assertEqual(s.kg,13.);self.assertEqual(destination.expire(2),0.)
        self.assertEqual(destination.expire(3),4.);self.assertEqual(destination.take(2.),[(6,2.)])
        with self.assertRaises(ValueError):destination.take(3.)
        self.assertEqual(destination.expire(6),2.)
    def finish(self,x,d):
        x.l.last=dict(day=d,unmet_kg=x.c.demand,bread_unit_price=1.)
        x.consume(d)
    def prepare_cure(self):
        x,c,l=self.chain();x.dawn(0)
        x._prod=0 # controlled isolated workshop, no endogenous slaughter/input sales
        c.fresh_meat_stock=40.;c.perishables['fresh_meat'].put([(5,40.)])
        l.last=dict(day=0,unmet_kg=c.demand,bread_unit_price=1.)
        return x,c,l
    def test_cure_requires_both_inputs_and_wallet(self):
        for blocked in ('salt','fresh','cash'):
            x,c,l=self.prepare_cure()
            if blocked=='salt':c.salt_stock=0.
            if blocked=='fresh':c.perishables['fresh_meat'].take(40.);c.fresh_meat_stock=0.
            if blocked=='cash':x.wallets['curer']=0.
            x.consume(0);self.assertFalse(x.wip);self.assertEqual(x.m['CureFreshSpending'],0.)
    def test_curing_delay_yield_and_single_debit(self):
        x,c,l=self.prepare_cure();old=(c.salt_stock,c.salt_cash,c.fresh_meat_stock)
        x.consume(0);a=x.m['FreshToCure'];salt=x.m['SaltToCure'];self.assertGreater(a,0.)
        self.assertAlmostEqual(salt,.045*a);self.assertAlmostEqual(old[0]-c.salt_stock,salt)
        self.assertAlmostEqual(c.salt_cash-old[1],x.m['CureSaltSpending']);self.assertAlmostEqual(old[2]-c.fresh_meat_stock,a)
        for i in range(1,7):
            x.dawn(i);self.assertEqual(x.cured.kg,0.);x._prod=i;x._cons=i # isolated maturation only
        x.dawn(7);self.assertAlmostEqual(x.cured.kg,.78*a+.5*salt)
        self.assertAlmostEqual(salt,x.m['CuredSalt']+x.m['BrineSalt'])
        self.assertAlmostEqual(a+salt,x.cured.kg+x.m['CureWaste']);self.assertFalse(x.wip)
        self.assertEqual(x.cured.peek(x.cured.kg)[0][0],97)
    def test_no_livestock_from_empty_herd(self):
        x,c,l=self.chain();x.herd=[]
        for d in range(15):x.dawn(d);x.produce(d);self.finish(x,d)
        self.assertEqual(x.m['Births'],0.);self.assertEqual(x.m['SlaughterKg'],0.)
    def test_reproduction_requires_bull_and_lag(self):
        x,c,l=self.chain();x.herd=[Beast(-1000,0,300.,True,ready=0)]
        x.dawn(0);x.produce(0);self.assertEqual(x.herd[0].due,-1)
        self.finish(x,0);x.herd.append(Beast(-1100,1,345.,True));x.dawn(1);x.produce(1);self.finish(x,1)
        self.assertEqual(x.herd[0].due,281);self.assertEqual(x.m['Births'],0.)
        for d in range(2,281):x.dawn(d);x.produce(d);self.finish(x,d)
        self.assertEqual(x.m['Births'],0.)
        x.dawn(281);x.produce(281);self.assertEqual(x.m['Births'],1)
        calf=next(z for z in x.herd if z.born==281);self.assertAlmostEqual(calf.kg,24.)
        self.assertEqual(x.m['SlaughterHeads'],0.)
    def test_slaughter_is_atomic_and_does_not_eat_breeders(self):
        x,c,l=self.chain();x.target_cows=1;x.target_bulls=1
        x.herd=[Beast(-730,1,245.),Beast(-1200,0,300.,True),Beast(-1300,1,345.,True)]
        x.wallets['slaughter']=0.;x.dawn(0);x.produce(0);self.assertEqual(len(x.herd),3);self.assertFalse(x.m['FreshMade'])
        self.finish(x,0);x.wallets['slaughter']=1000.;x.dawn(1);x.produce(1);self.assertEqual(len(x.herd),2)
        m=x.m;self.assertAlmostEqual(m['SlaughterKg'],m['FreshMade']+m['HideMade']+m['OffalOut']+m['SlaughterWaste'])
        self.assertEqual(m['SlaughterHeads'],1);self.assertTrue(all(z.breeder for z in x.herd))
    def test_bankrupt_plant_cannot_make_or_sell_new_meat(self):
        x,c,l=self.chain();x.closed_facilities.add('slaughter')
        x.herd.extend([Beast(-800,1,285.),Beast(-1000,1,345.)]);x.dawn(0);x.produce(0)
        self.assertEqual(x.m['SlaughterHeads'],0.);self.assertEqual(x.m['SlaughterWages'],0.)
    def test_no_second_daily_cure_or_production(self):
        x,c,l=self.prepare_cure();x.consume(0)
        with self.assertRaises(ValueError):x.consume(0)
        with self.assertRaises(ValueError):x.produce(0)
    def test_invalid_factor_rejected_before_mutation(self):
        for a,b in [(-1,1),(float('nan'),1),(1,-.1),(1,1.001)]:
            x,c,l=self.chain();x.dawn(0)
            with self.assertRaises(ValueError):x.produce(0,a,b)
            self.assertEqual(x._prod,-1)
            with self.assertRaises(ValueError):x.dawn(1)
    def test_complete_food_or_water_failure_is_fatal_and_accounted(self):
        for mode,deadline in [('no_water',7),('no_feed',28)]:
            x,c,l=self.chain()
            if mode=='no_feed':x.pasture=x.hay=c.hay_stock=0.
            start_heads=len(x.herd);opening=sum(b.kg+b.fetus for b in x.herd)
            x.closed_facilities.add('slaughter')
            for day in range(deadline):
                x.dawn(day);x.produce(day,0. if mode=='no_feed' else 1.,0. if mode=='no_water' else 1.);self.finish(x,day)
            self.assertFalse(x.herd);self.assertEqual(x.m['Deaths'],start_heads)
            self.assertAlmostEqual(x.m['DeathKg']+x.m['LiveLoss'],opening+x.m['BioGain'],places=6)
            if mode=='no_water':self.assertEqual(x.m['WaterIn'],0.)
            else:self.assertEqual(x.m['PastureGrazed']+x.m['HayEaten'],0.)
    def test_entrypoint_meat_off_not_free_cash(self):
        with tempfile.TemporaryDirectory() as root:
            a=run('normal',12,Path(root)/'a');b=run('matched_control',12,Path(root)/'b')
            self.assertEqual(a['initial_cash'],b['initial_cash']);self.assertEqual(a['initial_meat'],b['initial_meat'])
            self.assertEqual(b['final']['FreshMade'],0.);self.assertGreater(a['final']['FreshMade'],0.)
            self.assertLess(max(a['max_chain_errors'].values()),1e-4)
if __name__=='__main__':unittest.main()
