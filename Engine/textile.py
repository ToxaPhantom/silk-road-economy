"""Bukhara textile hypothesis. Quantities are kg of dry cleaned fibre/cloth.
Dedicated hectares, cotton seed and fibre are distinct physical ledgers. Seed
used, seed recovered and fibre harvested are crop flows; seed is never cloth.
Model coefficients are game choices, not historical measurements. Daily retail
is a smoothed population need, not a claim every family buys cloth every day.
"""
from math import isfinite
import cloth_market as cm
from cities import Lot, budget

class Textile:
    retention=.85
    seed_rate=15.                 # kg seed sown / dedicated hectare
    yield_per_ha=400.              # kg cleaned fibre at reference yield / ha
    raw_price=3.                   # posted local farm-gate price per kg
    weave_wage=5.                  # combined spinning/weaving labor per kg cloth
    sow_wage=.25                   # per kg of reference crop planted
    reap_wage=.95                  # per kg of cleaned fibre harvested
    target_days=15.
    def __init__(self,city,local,annual_cotton_kg,enabled=True):
        self.c=city; self.local=local; self.enabled=enabled
        if not isfinite(annual_cotton_kg) or annual_cotton_kg<0: raise ValueError('invalid cotton capacity')
        self.annual=annual_cotton_kg
        self.land_ha=self.annual/self.yield_per_ha
        self.seed_kg=self.land_ha*self.seed_rate
        self.seed_initial=self.seed_kg;self.seed_used_kg=self.seed_grown_kg=0.
        self.hectares_sown=0.; self.crop_paid=0.
        # Endowed opening carry from previous crop + working capital, no free
        # daily purchases or operating top-ups. No fake realized opening profit.
        opening=.70*self.annual
        self.raw=Lot(opening,opening*self.raw_price)
        self.finished=Lot()
        self.farm_cash=.37*self.annual
        self.weaver_cash=(self.annual/365.)*14*(self.raw_price+self.weave_wage*self.retention)
        self.opening_farm_cash=self.farm_cash
        self.opening_weaver_cash=self.weaver_cash
        self.harvest_kg=self.converted_raw_kg=self.output_kg=self.loss_kg=0.
        self.consumed_kg=self.unmet_kg=self.unmet_stock=self.unmet_cash=0.
        self.sell_into_exchange_kg=self.receipts=self.spending=0.
        self.farm_profit=self.weaver_profit=self.farm_dividends=self.weaver_dividends=0.
        self.cotton_payroll=self.weaver_payroll=0.
        self._last_prod=self._last_cons=-1
    @property
    def raw_kg(self):return self.raw.kg
    @property
    def finished_kg(self):return self.finished.kg
    @property
    def total_cash(self):return self.farm_cash+self.weaver_cash
    def _pay(self,amount,kind):
        if amount:self.local.receive_income(amount,kind)
    def produce(self,day,yield_factor=1.):
        if day!=self._last_prod+1 or not isfinite(yield_factor) or yield_factor<0:raise ValueError('invalid cotton day/yield')
        self._last_prod=day
        if not self.enabled:return
        c=self.c;loc=self.local;season=day%365
        if season==80:
            self.hectares_sown=min(self.land_ha,budget(self.seed_kg)/self.seed_rate,budget(self.farm_cash)/(self.sow_wage*self.yield_per_ha))
            seed=self.hectares_sown*self.seed_rate;self.seed_kg-=seed;self.seed_used_kg+=seed
            self.crop_paid=min(budget(self.farm_cash),self.hectares_sown*self.yield_per_ha*self.sow_wage)
            self.farm_cash-=self.crop_paid;self.cotton_payroll+=self.crop_paid;self._pay(self.crop_paid,'cotton_wages')
        if 245<=season<275:
            potential=self.hectares_sown*self.yield_per_ha*yield_factor/30.
            q=min(potential,budget(self.farm_cash)/self.reap_wage)
            w=min(budget(self.farm_cash),q*self.reap_wage)
            self.farm_cash-=w;self.cotton_payroll+=w;self._pay(w,'cotton_wages')
            # Only paid, actually harvested crop enters physical stocks.
            self.harvest_kg+=q;self.raw.add(q,w+self.crop_paid/30. if q>0 else 0.)
            if q<=0:self.farm_profit-=self.crop_paid/30.
            seed=min(q/self.yield_per_ha*self.seed_rate*1.35,max(0.,1.5*self.seed_initial-self.seed_kg))
            self.seed_kg+=seed;self.seed_grown_kg+=seed
        # Limited craft capacity; don't weave into a warehouse with unsold stock.
        cap=self.annual*self.retention*1.2/365.
        goal=max(0.,cap*2-self.finished.kg)
        per_raw=self.raw_price+self.retention*self.weave_wage
        q=min(self.raw.kg,cap/self.retention,goal/self.retention,budget(self.weaver_cash)/per_raw)
        rawpay=q*self.raw_price
        basis=self.raw.take(q);self.farm_profit+=rawpay-basis
        out=q*self.retention;w=out*self.weave_wage
        self.weaver_cash-=rawpay+w;self.farm_cash+=rawpay
        self._pay(w,'weaving_wages');self.weaver_payroll+=w
        self.finished.add(out,rawpay+w);self.converted_raw_kg+=q
        self.output_kg+=out;self.loss_kg+=q-out
        # Do not sell an involuntary loss, even at the last marginal kg.
        if self.finished.kg>1e-10 and c.cloth_demand>0:
            stock,d,b=c.cloth_stock,c.cloth_demand,c.cloth_base
            sale=cm.max_sell_qty(stock,d,self.finished.kg,self.finished.kg,max(0.,c.cloth_cash),b,self.target_days)
            threshold=self.finished.unit*1.02
            if sale>0 and cm.price(stock+sale,d,b,self.target_days)*.98 < threshold:
                lo,hi=0.,sale
                for _ in range(22):
                    mid=(lo+hi)/2
                    if cm.price(stock+mid,d,b,self.target_days)*.98>=threshold:lo=mid
                    else:hi=mid
                sale=lo
            revenue=cm.sell_revenue(stock,d,sale,b,self.target_days)
            basis=self.finished.take(sale)
            c.cloth_stock+=sale;c.cloth_cash-=revenue;self.weaver_cash+=revenue
            self.weaver_profit+=revenue-basis;self.sell_into_exchange_kg+=sale;self.receipts+=revenue
        if (day+1)%7==0:
            # Keep seasonal crop payroll and two weeks of manufacturing inputs.
            reserve=(self.sow_wage+self.reap_wage)*self.annual
            fd=min(max(0.,self.farm_profit-self.farm_dividends),max(0.,self.farm_cash-reserve))
            wd=min(max(0.,self.weaver_profit-self.weaver_dividends),max(0.,self.weaver_cash-self.opening_weaver_cash))
            self.farm_cash-=fd;self.weaver_cash-=wd;self.farm_dividends+=fd;self.weaver_dividends+=wd
            self._pay(fd,'cotton_owner');self._pay(wd,'weaving_owner')
    def consume(self,day):
        if day!=self._last_prod or self._last_cons>=day:raise ValueError('cloth retail must follow production once daily')
        self._last_cons=day
        if not self.enabled:return
        c=self.c;loc=self.local
        if c.cloth_demand<=0:return
        if loc.last.get('day')!=day:raise ValueError('allocate household bread before cloth')
        # If bread unmet, no discretionary clothing purchase. Held reserves of
        # one future daily bread budget prevent spending today's cash and then
        # funding a predictable bread shortfall entirely through tomorrow's grant.
        reserve=c.demand*loc.last['bread_unit_price']
        spendable=max(0.,loc.household_cash-reserve) if loc.last['unmet_kg']<1e-7 else 0.
        available=min(c.cloth_demand,c.cloth_stock)
        q=cm.max_buy_qty(c.cloth_stock,c.cloth_demand,available,spendable,c.cloth_base,self.target_days)
        paid=min(spendable,cm.buy_cost(c.cloth_stock,c.cloth_demand,q,c.cloth_base,self.target_days))
        loc.household_cash-=paid;loc.household_cloth_spending+=paid
        c.cloth_cash+=paid;c.cloth_stock-=q;self.consumed_kg+=q;self.spending+=paid
        self.unmet_kg+=c.cloth_demand-q;self.unmet_stock+=c.cloth_demand-available;self.unmet_cash+=available-q
