import random,math,unittest
import market,cloth_market,salt_market as salt
from commodity_market import book,CATALOG
class ProductQuotes(unittest.TestCase):
 def test_catalog(self):
    assert len(CATALOG)==len({q['id'] for q in CATALOG})==23
    assert {r['id'] for r in CATALOG if r['status']=='trade'}=={'wheat','salt','cotton_cloth','fresh_meat','salted_meat'}
    by_id={r['id']:r for r in CATALOG}
    assert by_id['fresh_meat']['inputs']==['livestock']
    assert by_id['salted_meat']['inputs']==['fresh_meat','salt']
    assert by_id['livestock']['status']=='local'
    assert by_id['leather']['status']=='planned'
    for r in CATALOG:
        if r['status']!='trade':
            with self.assertRaises(KeyError): book(r['id'])
 def test_parity(self):
    for key,existing in [('wheat',market),('cloth',cloth_market)]:
        b=book(key)
        for d in (2.3,493.):
            for s in (.02*d,2*d,25*d):
                for q in (.01*d,.02*d):
                    assert b.price(s,d)==existing.price(s,d)
                    assert b.buy_cost(s,d,q)==existing.buy_cost(s,d,q)
                    assert b.sell_revenue(s,d,q)==existing.sell_revenue(s,d,q)
 def test_salt(self):
    r=random.Random(815);close=lambda a,b:math.isclose(a,b,rel_tol=1e-12,abs_tol=1e-10)
    for i in range(1500):
        d=r.uniform(3,30);s=r.uniform(.01,200)*d;q=s*r.random();split=q*r.random();p=r.uniform(1.8,4);t=r.uniform(8,30)
        cost=salt.buy_cost(s,d,q,p,t);rev=salt.sell_revenue(s-q,d,q,p,t)
        assert close(cost,salt.buy_cost(s,d,split,p,t)+salt.buy_cost(s-split,d,q-split,p,t))
        assert close(rev,salt.sell_revenue(s-q,d,split,p,t)+salt.sell_revenue(s-q+split,d,q-split,p,t))
        assert close(rev/cost,.98/1.02)
        cash=r.uniform(0,500)
        a=salt.max_sell_qty(s,d,q*2,q,cash,p,t);b=salt.max_buy_qty(s,d,2*s,cash,p,t)
        assert 0<=a<=q and salt.sell_revenue(s,d,a,p,t)<=cash+1e-10
        assert 0<=b<=s and salt.buy_cost(s,d,b,p,t)<=cash+1e-10
if __name__=='__main__':unittest.main()
