"""Independent, solvent local wholesaler. Cash in coins, dry wheat in kg.
No decay in this dry-warehouse pilot; seed and crops stay on the farm.
A retailer pays market bid only for actual release; backroom stock is NEVER
passed to retail pricing. Cost accounting records the historical lot mean.
"""
from collections import deque
from math import isfinite
import market
from agriculture import YEAR, WEIGHTS, YEAR_WEIGHT

# Expected accumulated difference between seasonal inward shipments and
# constant outward demand. At the spring minimum retain 4 daily sales.
_PATH=[0.]
for _w in WEIGHTS: _PATH.append(_PATH[-1] + _w*YEAR/YEAR_WEIGHT - 1.)
_TARGET=tuple(4+x-min(_PATH) for x in _PATH[:-1])

class Store:
    def __init__(self,city, *, demand_floor=False):
        self.demand_floor=demand_floor
        self.c=city
        self.initial_cash=self.total_cash=62.*city.demand
        self.capacity=64.*city.demand
        self.total_kg=self.cost=self.intake_kg=self.release_kg=0.
        self.intake_spend=self.release_receipts=self.pnl=self.distributed=0.
        self.rate=self.spot_rate=city.demand
        self._days=deque(maxlen=YEAR)
        self._askday=self._buyday=self._sellday=-1
        self.quoted=self.bid=0.

    def farm_offer(self,day,farm):
        if day!=farm._day or day<0: raise ValueError('farm not advanced')
        if self._askday==day: return self.quoted if self._buyday!=day else 0.
        self._askday=day
        d=self.c.demand
        caprate=max(0.,farm.annual_gross_kg*.65/YEAR)
        if self._days:
            observed=sum(self._days)/len(self._days)
            trust=min(1.,len(self._days)/180)
        else: observed=d; trust=0.
        # Do not extrapolate from one winter day. Long-window sales reflect
        # actual regional demand; unobserved exports are never assumed certain.
        expected=(1.-trust)*min(1.12*d,caprate)+trust*observed
        self.rate=min(caprate,max((1. if self.demand_floor else .15)*d,expected))
        day_idx=day%YEAR
        desired=min(.92*self.capacity,self.rate*_TARGET[day_idx])
        gap=desired-self.total_kg
        seasonal=self.rate*WEIGHTS[day_idx]*YEAR/YEAR_WEIGHT
        # Gradually approach seasonal inventory target, not a one-day dump.
        order=max(0.,seasonal+gap/20.)
        if self.total_kg<d and self.c.stock<2*d:
            order=max(order,min(1.30*d,self.rate+0.30*d))
        order=min(order,max(0.,self.capacity-self.total_kg))
        # Contract only against a conservative current retail bid envelope:
        # farmer accepts a wholesale discount, store bears subsequent risk.
        comparison=market.sell_revenue(self.c.stock,d,min(d,order))/min(d,order) if order else 0.
        self.bid=max(.05,min(1.04,.91*comparison))
        self.quoted=farm.warehouse_quote(day,order,self.c.stock<1.6*d and self.total_kg<1.5*d)
        return self.quoted

    def take_from_farm(self,day,farm,offer):
        if day!=self._askday: raise ValueError('request farm_offer first')
        if not isfinite(offer) or offer<0: raise ValueError('invalid offer')
        if self._buyday==day: return 0.,0.
        self._buyday=day
        q=min(offer,self.quoted,max(0.,self.total_cash)/self.bid,self.capacity-self.total_kg)
        q=farm.sell(max(0.,q)); p=q*self.bid
        self.total_cash-=p;self.intake_spend+=p;self.total_kg+=q
        self.cost+=p;self.intake_kg+=q
        return q,p

    def feed_market(self,day):
        if day==self._sellday: return 0.,0.
        if day!=self._askday: raise ValueError('quote current day before releasing')
        self._sellday=day
        c=self.c; d=c.demand
        # Keep a shallower retail shelf in chronically importing regions.
        anchor=2.45+0.65*min(1.3,self.rate/d)
        adjustment=.30*(anchor*d-c.stock)
        desired=max(0.,self.rate+adjustment)
        # Avoid depleting winter stocks for a single low retail tick.
        cap=min(self.total_kg,1.65*d,desired)
        q=market.max_sell_qty(c.stock,d,cap,cap,c.cash)
        p=market.sell_revenue(c.stock,d,q)
        basis=q*self.cost/self.total_kg if self.total_kg else 0.
        self.total_kg-=q;self.cost-=basis;self.total_cash+=p;self.pnl+=p-basis
        if self.total_kg<=0.:self.total_kg=self.cost=0.
        self.release_kg+=q;self.release_receipts+=p
        c.stock+=q;c.cash-=p;self._days.append(q)
        return q,p

    def dividend(self):
        amount=min(max(0.,self.pnl-self.distributed),max(0.,self.total_cash-self.initial_cash))
        self.total_cash-=amount;self.distributed+=amount
        return amount
