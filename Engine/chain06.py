"""v0.6 experimental funded purchases and local five-day meat planning.
Animal production/forage is the unchanged v0.5 physical core; no new opening endowment.
"""
from collections import Counter,deque
from math import isfinite
import salt_market
from livestock import Chain,Lots
from contracts06 import OrderBook
from commodity_market import book

Y=.49; LIVE=.82; LAB=.12; FLOOR=(LIVE+LAB)/Y; FR=.045; CY=.78+.5*FR; W=.26
class DemandChain(Chain):
    def __init__(self,*a,**kw):
        super().__init__(*a,**kw)
        self.order=OrderBook(self.c.name,self._get,self._set);self.raw_lots=Lots();self.observed=deque(maxlen=14)
        self.metrics=Counter();self.reasons=Counter();self.last_plant_reason='opening';self.last_slaughter=-1
        self.last_plan={};self.needsalt=0.;self.history=[];self.bread_guard_days=7
    def _get(self,b):return self.c.fresh_meat_cash if b=='retailer' else self.wallets['curer']
    def _set(self,b,v):
        if b=='retailer':self.c.fresh_meat_cash=v
        else:self.wallets['curer']=v
    def cash(self):return super().cash()+self.order.held
    def stocks(self):
        s=super().stocks();s['FreshShop']+=getattr(self,'raw_lots',None).kg if hasattr(self,'raw_lots') else 0.
        return s
    def dawn(self,day):
        super().dawn(day)
        self.m['FreshExpired']+=self.raw_lots.expire(day)
        for o in tuple(self.order.live.values()):
            if 'slaughter' in self.closed_facilities or (o.buyer=='curer' and 'curer' in self.closed_facilities) or day>=o.deadline:
                self.order.cancel(o,day,'facility_closed' if day<o.deadline else 'deadline')
    def budget(self):
        l=self.l
        return max(0.,l.household_cash-self.bread_guard_days*self.c.demand*l.last['bread_unit_price']) if l.last and l.last['unmet_kg']<1e-7 else 0.
    def forecast(self):
        # Paid sales AND stock-constrained customers that had money today; no cash-poor unmet demand.
        if not self.observed:return 0.,0.
        n=len(self.observed)
        return tuple(sum(z[i] for z in self.observed)/n for i in (0,1))
    def direct_price(self):
        c=self.c;return max(FLOOR*1.03,min(c.fresh_meat_base,book('fresh_meat').price(c.fresh_meat_stock,c.fresh_meat_demand,c.fresh_meat_base)))
    def salt_available(self):
        # Reserve one physical bakery run plus household direct salt, not a phantom allocation.
        c=self.c;return max(0.,c.salt_stock-c.demand*.015-.1*c.salt_demand)
    def wage_capacity(self):return self.c.salted_meat_demand*(1.6,.65,2.3)[self.region]
    def curing_headroom(self):
        c=self.c;committed=self.cured.kg+sum(CY*a for _,a,s in self.wip)
        return max(0.,(15*c.salted_meat_demand-c.salted_meat_stock-committed)/CY)
    def cure_quote(self,q):
        c=self.c
        return salt_market.buy_cost(c.salt_stock,c.salt_demand,min(q*FR,c.salt_stock),c.salt_base)
    def curer_wants(self,cap,unit):
        """Unpaid raw meat/actual public salt/payroll cost, vs finite conservative exit bid.
        Uses real declared exchange cash/stock, not guaranteed future sale proceeds.
        """
        if cap<=1e-8 or 'curer' in self.closed_facilities:return 0.
        c=self.c;rema=self.raw_lots.kg
        cap=min(cap,max(0.,self.salt_available()/FR-rema),max(0.,self.curing_headroom()-rema))
        if cap<=1e-8:return 0.
        left=self.wallets['curer'];cb=book('salted_meat');commit=self.cured.kg+sum(CY*a for _,a,s in self.wip)+CY*rema
        def ok(q):
            cost=unit*q+self.cure_quote(q)+q*W
            rev=cb.sell_revenue(c.salted_meat_stock+commit,c.salted_meat_demand,CY*q,c.salted_meat_base)
            return cost+self.cure_quote(rema)+rema*W<=left and rev>=cost*1.025 and rev<=max(0.,c.salted_meat_cash-commit*c.salted_meat_base)
        if ok(cap):return cap
        lo,hi=0.,cap
        for _ in range(22):
            mid=(lo+hi)/2
            if ok(mid):lo=mid
            else:hi=mid
        return lo
    def write_new_orders(self,day):
        # Written after today's bread/salt/cloth/meat allocations; earliest physical delivery tomorrow.
        if 'slaughter' in self.closed_facilities:return
        # Distinct physical supply for next-day delivery: still-valid private lots
        # plus at most ONE real eligible animal affordable from current supplier capital.
        # This is an upper bound, not a lien: new production may still fail and refund.
        source=sum(z for e,z in self.fresh._bins.items() if e>day+1)+max(
            (Y*b.kg for b in self.herd if not b.breeder and day+1-b.born>=540 and b.kg>=210.
             and b.due<0 and self.wallets['slaughter']>=(LIVE+LAB)*b.kg),default=0.)
        room=max(0.,source-sum(o.remaining for o in self.order.live.values()))
        if room<1e-5:return
        c=self.c;f,_=self.forecast();d=c.fresh_meat_demand;b=book('fresh_meat');s=c.fresh_meat_stock
        proposals={}
        if 'retailer' not in self.order.live:
            q=min(room,max(0.,4*f-s))
            if q>1e-6:
                # Retailer only orders when a normal-price resale after delivery can cover its invoice.
                bid=b.sell_revenue(s,d,q,c.fresh_meat_base)/q
                unit=min(self.direct_price(),.87*bid);q=min(q,max(0.,c.fresh_meat_cash)/max(.01,unit))
                if unit>=FLOOR*1.03 and q>1e-5:
                    proposals['retailer']=(q,unit);room-=q
        if 'curer' not in self.order.live:
            unit=self.direct_price()*.82;unit=max(FLOOR*1.05,unit)
            q=self.curer_wants(min(room,max(0.,5*self.wage_capacity()-self.raw_lots.kg)),unit)
            if q>1e-5:proposals['curer']=(q,unit)
        if not proposals:return
        # Indications of interest are free. Block monetary deposits only after the
        # seller has a physically and commercially plausible joint batch or surviving stock.
        quotes={**{k:(o.remaining,o.unit) for k,o in self.order.live.items()},**proposals}
        rq,rp=quotes.get('retailer',(0.,0.));cq,cp=quotes.get('curer',(0.,0.))
        direct=max(0.,5*f-c.fresh_meat_stock-self.fresh.kg-rq)
        stock_next=sum(z for e,z in self.fresh._bins.items() if e>day+1)
        feasible=stock_next>1e-6
        for b in self.herd:
            if feasible:break
            cost=b.kg*(LIVE+LAB);mass=Y*b.kg
            if b.breeder or b.due>=0 or day+1-b.born<540 or b.kg<210 or cost>self.wallets['slaughter']:continue
            ret=min(rq,mass);cure=min(cq,mass-ret);spot=min(direct,mass-ret-cure)
            if ret+cure+spot>=.65*mass and ret*rp+cure*cp+spot*self.direct_price()>=1.025*cost:feasible=True
        if feasible:
            for buyer,(q,unit) in proposals.items():self.order.place(buyer,day,day+3,q,unit)
    def deliver_orders(self,day):
        c=self.c
        for buyer,o in tuple(self.order.live.items()):
            if day==o.placed:continue
            q=min(self.fresh.kg,o.remaining)
            if q<=1e-10:continue
            def receive(lots):
                if buyer=='retailer':
                    c.perishables['fresh_meat'].put(lots);c.fresh_meat_stock+=sum(z for _,z in lots)
                else:self.raw_lots.put(lots)
            def pay(v):
                self.wallets['slaughter']+=v
                if buyer=='curer':self.m['CureFreshSpending']+=v
            self.order.deliver(o,day,q,self.fresh,receive,pay)
    def process_market(self,day):
        c=self.c;w=self.wallets;m=self.m
        self.deliver_orders(day) # old unsold dated meat is first in line for yesterday's orders
        candidates=[b for b in self.herd if not b.breeder and day-b.born>=540 and b.kg>=210. and b.due<0]
        ro=self.order.live.get('retailer');co=self.order.live.get('curer')
        rq=ro.remaining if ro else 0.;cq=co.remaining if co else 0.
        families,_=self.forecast()
        # The signed retailer order and the same households must not be counted twice.
        # Only five selling days, net of public stock and the seller's unallocated stock.
        direct=max(0.,5*families-c.fresh_meat_stock-self.fresh.kg-rq)
        firm=rq+cq;qty=firm+direct
        reason='';pick=None
        if 'slaughter' in self.closed_facilities:reason='closed'
        elif not candidates:reason='no_eligible_animal'
        elif not any(w['slaughter']>=(LIVE+LAB)*b.kg for b in candidates):reason='insufficient_capital'
        else:
            choices=[]
            for b in candidates:
                cost=b.kg*(LIVE+LAB);fresh=Y*b.kg
                if cost>w['slaughter']:continue
                retail=min(rq,fresh);cure=min(cq,fresh-retail);counter=min(direct,fresh-retail-cure)
                revenue=retail*(ro.unit if ro else 0)+cure*(co.unit if co else 0)+counter*self.direct_price()
                if min(qty,fresh)<.65*fresh or revenue<cost*1.025:continue
                choices.append((max(0.,fresh-qty),-min(qty,fresh),b.born,b))
            if choices:pick=min(choices,key=lambda z:z[:3])[-1];reason='slaughter'
            else:reason='insufficient_funded_sales'
        self.reasons[reason]+=1;self.last_plant_reason=reason
        self.last_plan=dict(day=day,firm_kg=firm,forecast_direct_kg=direct,cash=w['slaughter'],eligible_animals=len(candidates),cheapest_live_and_payroll=min(((LIVE+LAB)*b.kg for b in candidates),default=None),reason=reason)
        if pick is not None:
            b=pick;price=LIVE*b.kg;labor=LAB*b.kg;self.herd.remove(b);w['slaughter']-=price;w['ranch']+=price;m['HerdSales']+=price
            self.wage('slaughter',labor,'slaughter_wages','SlaughterWages')
            fresh=Y*b.kg;hide=.065*b.kg;offal=.18*b.kg
            m['SlaughterHeads']+=1;m['SlaughterKg']+=b.kg;m['FreshMade']+=fresh;m['HideMade']+=hide;m['OffalOut']+=offal;m['SlaughterWaste']+=b.kg-fresh-hide-offal
            self.fresh.put([(day+5,fresh)]);self.hides.put([(day+7,hide)]);self.last_slaughter=day
            self.deliver_orders(day)
    def sell(self,g,request,wallet,lots=None):
        # No unconditional unloading to exchange: wholesaler voluntarily prepays for its own FEFO shelf.
        if g=='fresh_meat':return 0.
        return super().sell(g,request,wallet,lots)
    def consume(self,day):
        if self._prod!=day or self._cons==day or self.l.last.get('day')!=day:raise ValueError('invalid demand chain day')
        self._cons=day;c=self.c;l=self.l;w=self.wallets;m=self.m
        signals=[]
        for g,tag in [('fresh_meat','Fresh'),('salted_meat','Cured')]:
            need=getattr(c,g+'_demand');budget=self.budget();priv=self.fresh.kg if g=='fresh_meat' else 0.
            avail=min(need,getattr(c,g+'_stock')+priv);q,p=self.buy(g,need,None,budget)
            if g=='fresh_meat':
                unit=self.direct_price();z=min(max(0.,need-q),priv,self.budget()/unit)
                if z:
                    self.fresh.take(z);l.household_cash-=z*unit;l.household_meat_spending+=z*unit;w['slaughter']+=z*unit
                    q+=z;p+=z*unit;self.metrics['DirectFreshKg']+=z;self.metrics['DirectFreshCash']+=z*unit
            else:unit=c.salted_meat_base
            signals.append(q+min(max(0.,need-avail),self.budget()/unit))
            m[tag+'Need']+=need;m[tag+'Eaten']+=q;m[tag+'Spending']+=p
            m[tag+'MissStock']+=max(0.,need-avail);m[tag+'MissCash']+=max(0.,avail-q)
        self.observed.append(tuple(signals))
        shift=self.wage_capacity() if 'curer' not in self.closed_facilities else 0.
        for origin in ('contract','slaughter','retail'):
            source={'contract':self.raw_lots,'slaughter':self.fresh,'retail':c.perishables['fresh_meat']}[origin]
            avail=source.kg
            if origin=='retail':avail=max(0.,avail-self.forecast()[0]) # preserve tomorrow's local fresh market
            cap=min(shift,avail,self.salt_available()/FR,self.curing_headroom())
            if cap<1e-7:continue
            if origin=='retail':
                b,s,d,base=self.quote('fresh_meat');unit=b.buy_cost(s,d,min(cap,s),base)/cap
            else:unit=self.direct_price() if origin=='slaughter' else 0.
            if origin!='contract':cap=self.curer_wants(cap,unit)
            elif self.cure_quote(cap)+W*cap>w['curer']:
                lo,hi=0.,cap
                for _ in range(24):
                    mid=(lo+hi)/2
                    if self.cure_quote(mid)+W*mid<=w['curer']:lo=mid
                    else:hi=mid
                cap=lo
            if cap<1e-7:continue
            rawcash=unit*cap if origin!='retail' else b.buy_cost(s,d,min(s,cap),base)
            salt=cap*FR;sp=self.cure_quote(cap)
            if rawcash+sp+W*cap>w['curer']+1e-8:raise AssertionError('unfunded batch')
            source.take(cap);w['curer']-=rawcash+sp;c.salt_stock-=salt;c.salt_cash+=sp
            if origin=='slaughter':w['slaughter']+=rawcash
            if origin=='retail':c.fresh_meat_stock=max(0.,c.fresh_meat_stock-cap);c.fresh_meat_cash+=rawcash
            self.wage('curer',cap*W,'curing_wages','CuringWages')
            self.wip.append((day+7,cap,salt));m['FreshToCure']+=cap;m['SaltToCure']+=salt
            m['CureFreshSpending']+=rawcash;m['CureSaltSpending']+=sp
            self.metrics['Cure'+origin.title()+'Kg']+=cap;shift-=cap
        self.write_new_orders(day)
        if day%7==6:
            for k,v in self.opening_wallets.items():
                if k in self.closed_facilities:continue
                q=.65*max(0.,w[k]-v);w[k]-=q;l.receive_income(q,'meat_owner');m['OwnerIncome']+=q
            for g,v in self.opening_exchange.items():
                cash=getattr(c,g+'_cash');q=.65*max(0.,cash-v)
                setattr(c,g+'_cash',cash-q);l.receive_income(q,'meat_owner');m['OwnerIncome']+=q
    def check(self):
        super().check();self.order.check()
        for t in ('Fresh','Cured'):
            if abs(self.m[t+'Need']-self.m[t+'Eaten']-self.m[t+'MissCash']-self.m[t+'MissStock'])>1e-5:raise AssertionError('misses classified twice')
