"""Run: python3 -B test_cloth_market.py. All prices are synthetic silver/kg."""
import random
from math import isclose
import cloth_market as c,market as g
def run():
    r=random.Random(20263)
    for _ in range(1500):
        d=r.uniform(4,15);stock=d*r.uniform(.001,130); q=min(stock,r.uniform(0,400));p=r.uniform(10,22);t=r.uniform(8,25);a=q*r.random()
        total=c.buy_cost(stock,d,q,p,t)
        assert isclose(total,c.buy_cost(stock,d,a,p,t)+c.buy_cost(stock-a,d,q-a,p,t),rel_tol=1e-12,abs_tol=1e-10)
        rev=c.sell_revenue(stock-q,d,q,p,t)
        assert isclose(rev,c.sell_revenue(stock-q,d,a,p,t)+c.sell_revenue(stock-q+a,d,q-a,p,t),rel_tol=1e-12,abs_tol=1e-10)
        assert isclose(rev/total,.98/1.02,rel_tol=1e-12)
        cash=r.uniform(0,500);qty=c.max_sell_qty(stock,d,400,q,cash,p,t)
        assert 0<=qty<=q and c.sell_revenue(stock,d,qty,p,t)<=cash+1e-10
        qty=c.max_buy_qty(stock,d,400,cash,p,t)
        assert 0<=qty<=min(stock,400) and c.buy_cost(stock,d,qty,p,t)<=cash+1e-10
    d=3000/365;s=15*d
    for target in [10,15,20]:
        for base in [12,15,18]:
            print('target/base/mid/25kg cost:',target,base,round(c.price(s,d,base,target),2),round(c.buy_cost(s,d,25,base,target),2))
    assert c.max_buy_qty(s,d,50,0)==0 and c.max_sell_qty(s,d,50,50,0)==0
    assert g.self_test()==300 and isclose(g.price(900,493)/g.price(1250,493),1.152562621320353)
    print('1500 fabric + 300 grain cases passed')
if __name__=='__main__':run()
