"""Physical source -> brine pumped into ponds -> crystals -> exchange -> use.
The source and ponds are kg recoverable dry salt, NOT wet brine kg. Recharged
source is a geological inflow, capped by local reservoir capacity. Neither
recharge nor harvest puts salt on a trading shelf. No fuel is assumed in
solar evaporation. All modeled processing inputs are retained brine + paid
labor. Synthetic costs, rates, seasons and preservation demand, not evidence
of historical salt consumption. No private household or producer subsidy.
"""
import math
from cities import Lot,budget
import salt_market as sm

class Saltworks:
    retention=.92
    pump_wage=.45          # silver per kg saline solids pumped
    crystallize_wage=.72   # silver per kg usable crystals produced
    def __init__(self,c,local,annual_crude_kg,enabled=True):
        if not math.isfinite(annual_crude_kg) or annual_crude_kg<0: raise ValueError("invalid works capacity")
        self.c=c;self.local=local;self.enabled=enabled;self.annual=annual_crude_kg
        self.daily=annual_crude_kg/365.
        self.source_cap=120*self.daily;self.source_initial=self.source_kg=self.source_cap
        self.recharge_kg=0.;self.raw=Lot();self.finished=Lot()
        self.extracted_kg=self.processed_kg=self.output_kg=self.loss_kg=0.
        self.consumed_kg=self.unmet_kg=self.spending=self.unmet_cash=self.unmet_stock=0.
        self.sold_kg=self.receipts=self.realized=self.distributed=self.wages=0.
        self.daily_cost=self.daily*(self.pump_wage+self.retention*self.crystallize_wage)
        self.opening_cash=self.cash=21.*self.daily_cost
        self._prod=self._cons=self._bakery_day=-1
        self.recipe_fraction=0.;self.direct_fraction=1.
        self.embedded_kg=self.bakery_spending=self.unsalted_bread_kg=0.
        self.recipe_desired_kg=self.recipe_unmet_kg=self.direct_kg=self.direct_desired_kg=0.
    @property
    def total_cash(self):return self.cash
    @property
    def raw_kg(self):return self.raw.kg
    @property
    def finished_kg(self):return self.finished.kg
    def _pay(self,amount):
        if amount<0. or amount>budget(self.cash)+1e-9:raise ArithmeticError('invalid wage')
        amount=min(budget(self.cash),amount);self.cash-=amount
        self.local.receive_income(amount,'salt_wages');self.wages+=amount
        return amount
    def produce(self,day,yield_factor=1.):
        if day!=self._prod+1 or not math.isfinite(yield_factor) or yield_factor<0:raise ValueError("invalid saltworks day/factor")
        self._prod=day
        if not self.enabled:return
        c=self.c; d=self.daily
        incoming=min(self.daily*yield_factor,max(0.,self.source_cap-self.source_kg))
        self.source_kg+=incoming;self.recharge_kg+=incoming
        # Evaporate yesterday's paid pond inventory; winter slow, summer quick.
        warm=1.+.8*math.cos(2.*math.pi*(day%365-200.)/365.)
        q=min(self.raw.kg,1.08*d*warm*yield_factor*getattr(self,"crystal_effort",1.),max(0.,20*d*self.retention-self.finished.kg)/self.retention,
              budget(self.cash)/(self.crystallize_wage*self.retention))
        made=q*self.retention;w=self._pay(made*self.crystallize_wage)
        in_cost=self.raw.take(q);self.finished.add(made,in_cost+w)
        self.processed_kg+=q;self.output_kg+=made;self.loss_kg+=q-made
        # Pumps respond to pond headroom; raw source and actual cash constrain extraction.
        q=min(d*1.1*getattr(self,"pump_effort",1.),self.source_kg,max(0.,24.*d-self.raw.kg),budget(self.cash)/self.pump_wage)
        w=self._pay(q*self.pump_wage);self.raw.add(q,w)
        self.source_kg-=q;self.extracted_kg+=q
        if self.finished.kg>0 and c.salt_demand>0:
            stock,demand,base=c.salt_stock,c.salt_demand,c.salt_base
            sale=sm.max_sell_qty(stock,demand,self.finished.kg,self.finished.kg,budget(c.salt_cash),base)
            floor=self.finished.unit*1.03
            if sale>0 and sm.price(stock+sale,demand,base)*.98<floor:
                lo,hi=0.,sale
                for _ in range(22):
                    mid=(lo+hi)/2.
                    if sm.price(stock+mid,demand,base)*.98>=floor:lo=mid
                    else:hi=mid
                sale=lo
            revenue=sm.sell_revenue(stock,demand,sale,base)
            cost=self.finished.take(sale);self.realized+=revenue-cost
            c.salt_stock+=sale;c.salt_cash-=revenue;self.cash+=revenue
            self.sold_kg+=sale;self.receipts+=revenue
        if (day+1)%7==0:
            amount=min(max(0.,self.realized-self.distributed),max(0.,self.cash-self.opening_cash))
            self.cash-=amount;self.distributed+=amount;self.local.receive_income(amount,'salt_owner')
    def enable_bakery(self,direct_fraction=.1):
        if self._prod!=-1 or not self.enabled or not 0<=direct_fraction<=1:
            raise ValueError("configure salt recipe before first day")
        self.recipe_fraction=.015  # kg salt per kg dry flour input
        self.direct_fraction=direct_fraction
        self.local.salt_works=self

    def buy_for_bakery(self,day,baked_kg):
        if self._prod!=day or self._bakery_day==day or baked_kg<0 or not math.isfinite(baked_kg):
            raise ValueError("illegal industrial salt withdrawal")
        self._bakery_day=day
        c=self.c;l=self.local;need=baked_kg*self.recipe_fraction
        cash=budget(l.bakery_cash)
        available=min(c.salt_stock,need)
        q=sm.max_buy_qty(c.salt_stock,c.salt_demand,available,cash,c.salt_base)
        paid=min(cash,sm.buy_cost(c.salt_stock,c.salt_demand,q,c.salt_base))
        l.bakery_cash-=paid;c.salt_cash+=paid;c.salt_stock-=q
        # Terminal ingredient use when blended. Flour-equivalent output excludes
        # salt mass; we do NOT report that same salt a second time when sold.
        self.bakery_spending+=paid;self.embedded_kg+=q;self.consumed_kg+=q;self.recipe_desired_kg+=need
        self.recipe_unmet_kg+=need-q;self.unmet_kg+=need-q
        self.unmet_stock+=need-available;self.unmet_cash+=available-q
        self.unsalted_bread_kg+=(need-q)/self.recipe_fraction
        return paid

    def consume(self,day):
        if day!=self._prod or day<=self._cons:raise ValueError("invalid salt buying sequence")
        self._cons=day
        if not self.enabled:return
        c=self.c;l=self.local
        if l.last.get('day')!=day:raise ValueError("allocate bread before salt")
        if c.salt_demand<=0:return
        cash=max(0.,budget(l.household_cash)-c.demand*l.last['bread_unit_price']) if l.last['unmet_kg']<1e-7 else 0.
        direct=c.salt_demand*self.direct_fraction; self.direct_desired_kg+=direct
        available=min(direct,c.salt_stock)
        q=sm.max_buy_qty(c.salt_stock,c.salt_demand,available,cash,c.salt_base)
        paid=min(cash,sm.buy_cost(c.salt_stock,c.salt_demand,q,c.salt_base))
        c.salt_stock-=q;c.salt_cash+=paid;l.household_cash-=paid;l.household_salt_spending+=paid
        self.spending+=paid;self.direct_kg+=q;self.consumed_kg+=q;self.unmet_kg+=direct-q
        self.unmet_stock+=direct-available;self.unmet_cash+=available-q
