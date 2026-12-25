"""Independent v0.5 route planner. trade.Trade is the unmodified v0.4 control.

A route is an opportunity, not an instruction. Compare complete outgoing
baskets with a paid empty trip to a potential supplier; a quote is never a
reservation, never credits a shelf and never guarantees sale on arrival.
"""
from dataclasses import dataclass
from math import isfinite
from random import Random
import market
from commodity_market import book
from trade import Trade, Merchant

@dataclass(frozen=True)
class GoodSpec:
    book: object
    base_price: float
    target_days: float
    daily_spoilage: float=0.    # anticipated risk only; real loss uses dated lots
    min_lot: float=.25

class AdaptiveTrade(Trade):
    def __init__(self,cities,constrained=False,capacity_policy='mixed',enabled=True,
                 textiles=False,cloth_routes=True,salt=False,salt_routes=True,
                 mixed_loads=True,*,extra_goods=(),merchants_per_city=10,seed=0,
                 tariff_rate=.01,uncertainty_per_day=.003):
        if not cities or [c.id for c in cities]!=list(range(len(cities))):
            raise ValueError('ordered consecutive city IDs required')
        if type(merchants_per_city)!=int or merchants_per_city<0:
            raise ValueError('nonnegative whole merchants per city')
        if any(not isfinite(x) or x<0 or x>=1 for x in (tariff_rate,uncertainty_per_day)):
            raise ValueError('invalid trade policy')
        super().__init__(cities,constrained,capacity_policy,enabled,textiles,cloth_routes,salt,salt_routes,mixed_loads)
        self.multi=True; self.tariff_rate=tariff_rate; self.uncertainty=uncertainty_per_day
        self._min={'grain':5.,'cloth':.25,'salt':.25}; self._risk={}
        if not hasattr(self,'markets'):
            self.markets={'grain':market};self.route_goods=('grain',)
            self._market_fields={'grain':('stock','cash','demand','local_offer_forecast')}
            self._config={'grain':[(1.,3.) for c in cities]}
            self.tradebooks={'grain':(self.quantity_purchased_by_origin,self.qty_received_by_destination,
                self.delivered_by_route,self.purchase_payments_by_origin,self.sale_payments_by_destination)}
        n=len(cities)
        for g in extra_goods:
            if g in self.markets or not g.isidentifier():raise ValueError('duplicate/invalid traded good: '+g)
            if isinstance(extra_goods,dict):spec=extra_goods[g]
            else:
                bk=book(g);spec=GoodSpec(bk,bk.BASE_PRICE,bk.TARGET_DAYS)
            if not isfinite(spec.daily_spoilage) or not 0<=spec.daily_spoilage<1 or spec.min_lot<=0:
                raise ValueError('invalid good settings')
            self._risk[g]=spec.daily_spoilage;self._min[g]=spec.min_lot
            self.markets[g]=spec.book;self.route_goods+=g,
            self._market_fields[g]=tuple(g+'_'+f for f in ('stock','cash','demand','forecast'))
            self._config[g]=[(getattr(c,g+'_base',spec.base_price),getattr(c,g+'_target_days',spec.target_days)) for c in cities]
            for k,val in [('trips',0),('delivered_kg',0.),('shipped_kg',0.),('delivered_by_route',[[0.]*n for _ in cities])]+[(k,[0.]*n) for k in ('quantity_purchased_by_origin','qty_received_by_destination','purchase_payments_by_origin','sale_payments_by_destination')]:
                setattr(self,g+'_'+k,val)
            self.tradebooks[g]=tuple(getattr(self,g+'_'+k) for k in ('quantity_purchased_by_origin','qty_received_by_destination','delivered_by_route','purchase_payments_by_origin','sale_payments_by_destination'))
        self.backhaul_by_pair={a+'>'+b:0 for a in self.markets for b in self.markets}
        self.spoiled_by_good={g:0. for g in self.markets};self.tariffs=0.;self.transport_fees=0.
        capacities=[50]*10 if capacity_policy=='small' else [50]*3+[250]*4+[400]*3
        self.merchants=[]
        for c in cities:
            for k in range(merchants_per_city):
                # Stratified sample of same vehicle distribution at all fleet sizes.
                ix=min(9,int((k+.5)*10/merchants_per_city));cap=capacities[ix]
                m=Merchant(len(self.merchants),c.id,cap,c.id,(.30 if constrained else 1.8)*cap+10.)
                m.opening=m.cash;m.good='grain';m.extras={};m.lots={};m.planned_quantity=0.;m.planned_good=None
                self.merchants.append(m)
        self._initiative=self.merchants.copy();Random(seed).shuffle(self._initiative)
        self._previous=self._boards();self._pays={g:(p.copy(),s.copy()) for g,(_,_,_,p,s) in self.tradebooks.items()}
        self._ages=[getattr(c,'perishables',{}) for c in cities]
        self._travel=[[self.travel_days(a,b) for b in range(n)] for a in range(n)]
        self._days=sorted({t for row in self._travel for t in row if t}|{2*t for row in self._travel for t in row if t})
        self.closed_routes=set();self.insolvent_merchant_ids=set()
        self.expected_trade_profit=0.; self.longest_wait_days=0;self._last_age=-1
    def transit_kg(self,g):return self._held(g)
    @property
    def grain_trips(self):return self.trips-sum(getattr(self,g+'_trips') for g in self.markets if g!='grain')
    @staticmethod
    def _take(lots,q):
        take=[];remain=[]
        for expiry,available in lots:
            x=min(q,available);q-=x
            if x:take.append((expiry,x))
            if available>x:remain.append((expiry,available-x))
        if q>1e-6:raise AssertionError(('missing dated cargo',q))
        return take,remain
    def arrive(self,day):
        if day<self._last_age:raise ValueError('time moved backwards')
        self._last_age=day
        for m in self.merchants:
            for g,lots in list(m.lots.items()):
                dead=sum(q for exp,q in lots if exp<=day)
                if dead:
                    q,cost=(m.cargo,m.basis) if m.good==g else m.extras[g]
                    if abs(dead-q)<1e-10:dead=q
                    if dead>q+1e-8:raise AssertionError('more expired than loaded')
                    loss=cost*dead/q;m.realized-=loss;self.spoiled_by_good[g]+=dead
                    dst=m.dest if m.dest>=0 else m.city
                    self.realized_profit_by_route[m.origin][dst]-=loss
                    if g==m.good:m.cargo=q-dead;m.basis=cost-loss
                    elif q>dead:m.extras[g]=(q-dead,cost-loss)
                    else:del m.extras[g]
                left=[(exp,q) for exp,q in lots if exp>day]
                if left:m.lots[g]=left
                else:del m.lots[g]
            if m.dest>=0:
                if day<m.eta:continue
                m.city=m.dest;m.dest=-1;m.eta=-1;m.planned_quantity=0.;m.planned_good=None;m.docked=day
            if m.cargo:m.cargo,m.basis=self._settle(m,m.good,m.cargo,m.basis)
            for g,(q,cost) in tuple(m.extras.items()):
                rem,unmatched=self._settle(m,g,q,cost)
                if rem:m.extras[g]=(rem,unmatched)
                else:del m.extras[g]
            if m.cargo or m.extras:self.longest_wait_days=max(self.longest_wait_days,day-getattr(m,'docked',day))
    def _settle(self,m,g,q,basis):
        rem,cost=super()._settle(m,g,q,basis)
        if q>rem and g in m.lots:
            give,hold=self._take(m.lots[g],q-rem)
            self._ages[m.city][g].put(give)
            if hold:m.lots[g]=hold
            else:del m.lots[g]
        return rem,cost
    def _prepare(self,day):
        # Public bookings are dated; a load that expires en route does not meet
        # demand. Stock never includes freight until somebody actually pays.
        self._fore={};self._want={};self._bookings={};self._day=day
        self._rev=[0]*len(self.cities);self._pair_cache={}
        for m in self.merchants:
            b=m.dest if m.dest>=0 else m.city;due=max(0,m.eta-day)
            if m.dest>=0 and m.planned_good is not None:
                k=(m.planned_good,b);self._want[k]=self._want.get(k,0.)+m.planned_quantity
            if not m.cargo and not m.extras:continue
            for g,q in [(m.good,m.cargo)]+[(h,lot[0]) for h,lot in m.extras.items()]:
                if g in m.lots:q=sum(v for exp,v in m.lots[g] if exp>max(day,m.eta))
                if q:self._reserve(g,b,due,q)
    def _reserve(self,g,b,due,q):
        for horizon in self._days:
            if due<=horizon:
                k=(g,b,horizon);self._bookings[k]=self._bookings.get(k,0.)+q
                self._fore.pop(k,None)
    def _invalidate(self,g,a):
        for t in self._days:self._fore.pop((g,a,t),None)
    def _forecast(self,g,b,t):
        k=(g,b,t);cached=self._fore.get(k)
        if cached is not None:return cached
        s,cash,offer,in0,out0=self._previous[g][b];out,inc,_,earned,paid=self.tradebooks[g]
        oldearn,oldpaid=self._pays[g];cfg=self._config[g][b]
        d=getattr(self.cities[b],self._market_fields[g][2])
        flow=max(-.5*d,min(.5*d,offer-d))
        raw=max(0.,s+(1+t)*flow+inc[b]-in0-out[b]+out0)
        booked=self._bookings.get(k,0.)
        purse=cash+earned[b]-oldearn[b]-paid[b]+oldpaid[b]
        cost=self.markets[g].sell_revenue(raw,d,booked,*cfg) if booked else 0.
        self._fore[k]=(raw+booked,max(0.,purse-cost))
        return self._fore[k]
    def _lot(self,g,a,b,t,src,dest,liquid,room,cash,remote=False,hint=None):
        if min(src,liquid,room,cash)<=0:return None
        bk=self.markets[g];ca=self._config[g][a];cb=self._config[g][b]
        field=self._market_fields[g][2];da=getattr(self.cities[a],field);db=getattr(self.cities[b],field)
        risk=min(.95,t*self.uncertainty);decay=(1-self._risk.get(g,0.))**t
        unit_fee=.012*t
        if hint is None:ask,bid=bk.price(src,da,*ca)*(1+bk.SPREAD),bk.price(dest,db,*cb)*(1-bk.SPREAD)
        else:ask,bid=hint
        if bid*decay*(1-risk)<=ask*(1+self.tariff_rate)+unit_fee:return None
        qmax=min(src,room,liquid/bid,cash/(ask*(1+self.tariff_rate)+unit_fee))
        if qmax<self._min[g]:return None
        age=self._ages[a].get(g)
        if age is not None and not remote:
            ages=age.peek(qmax)
            if not any(exp>self._day+t for exp,q in ages):return None
        else:ages=None
        best=None
        # Descending partial lots; preference is risk-adjusted whole-lot profit.
        # No marginal price is ever used for a settlement.
        for f in (1.,.70,.40,.18):
            q=qmax*f
            if q<self._min[g]:break
            buy=bk.buy_cost(src,da,q,*ca);extra=buy*self.tariff_rate+unit_fee*q
            if buy+extra>cash:
                # Convex purchase cost: scaling toward the origin gives an
                # affordable quantity, without a 48-iteration inner search.
                q*=cash/(buy+extra)*(1-1e-12)
                if q<self._min[g]:continue
                buy=bk.buy_cost(src,da,q,*ca);extra=buy*self.tariff_rate+unit_fee*q
            if ages:
                to_fill=q;arrives=0.
                for exp,x in ages:
                    x=min(x,to_fill);to_fill-=x
                    if exp>self._day+t:arrives+=x
                    if to_fill<=0:break
            else:arrives=q
            if arrives<=0:continue
            revenue=bk.sell_revenue(dest,db,arrives,*cb)
            if revenue>liquid+1e-8 or buy+extra>cash+1e-8:continue
            profit=revenue*decay*(1-risk)-buy-extra
            if profit>0 and (best is None or profit>best[0]):best=(profit,g,q,buy,extra,arrives)
        return best
    def _plan(self,m,a,b,t,remote=False):
        # If remote, consider buying there AFTER an empty trip and returning.
        fixed=self._fee(t,0); wallet=m.cash-fixed*(2 if remote else 1)
        if wallet<=0:return None
        remaining=m.capacity;options=[]
        key=(a,b,remote);cached=self._pair_cache.get(key);rev=(self._rev[a],self._rev[b])
        if cached is None or cached[0]!=rev:
            params={}
            for g in self.route_goods:
                sf,cf,df,_=self._market_fields[g]
                if remote:
                    src,_=self._forecast(g,a,t);src=max(0.,src-self._want.get((g,a),0.))
                    target,liquid=self._forecast(g,b,2*t);liquid=min(liquid,getattr(self.cities[b],cf))
                else:
                    src=getattr(self.cities[a],sf);target,liquid=self._forecast(g,b,t)
                if src<self._min[g] or liquid<=0:continue
                bk=self.markets[g];da=getattr(self.cities[a],df);db=getattr(self.cities[b],df)
                hint=(bk.price(src,da,*self._config[g][a])*(1+bk.SPREAD),
                      bk.price(target,db,*self._config[g][b])*(1-bk.SPREAD))
                if hint[1]*(1-self._risk.get(g,0.))**t*(1-min(.95,t*self.uncertainty))<=hint[0]*(1+self.tariff_rate)+.012*t:continue
                params[g]=(src,target,liquid,hint)
            self._pair_cache[key]=rev,params
        else:params=cached[1]
        for g,(src,target,liquid,hint) in params.items():
            x=self._lot(g,a,b,t,src,target,liquid,remaining,wallet,remote,hint)
            if x:
                score=(x[0]/max(x[2]/remaining,(x[3]+x[4])/wallet) if self.mixed_loads else x[0])
                options.append((score,x))
        if not options:return None
        options.sort(key=lambda z:-z[0])
        basket=[];profit=0.
        for score,x in options:
            g=x[1]
            if x[2]>remaining or x[3]+x[4]>wallet:
                src,target,liquid,hint=params[g]
                x=self._lot(g,a,b,t,src,target,liquid,remaining,wallet,remote,hint)
            if x is None:continue
            basket.append(x);remaining-=x[2];wallet-=x[3]+x[4];profit+=x[0]
            if not self.mixed_loads or wallet<=0 or remaining<=0:break
        gain=profit-fixed*(2 if remote else 1)
        return (gain/((2 if remote else 1)*t),basket) if gain>0 else None
    def step(self,day):
        board=self._boards();pays={g:(p.copy(),s.copy()) for g,(_,_,_,p,s) in self.tradebooks.items()}
        if self.enabled and self.merchants:
            self._prepare(day)
            k=day%len(self._initiative)
            for m in self._initiative[k:]+self._initiative[:k]:
                if m.dest>=0 or m.cargo or m.extras or m.id in self.insolvent_merchant_ids:continue
                a=m.city;best=None
                for b,t in enumerate(self._travel[a]):
                    if not t or (a,b) in self.closed_routes:continue
                    for empty in (False,True):
                        if empty and (b,a) in self.closed_routes:continue
                        plan=self._plan(m,b,a,t,True) if empty else self._plan(m,a,b,t)
                        if plan and (best is None or plan[0]>best[0]):
                            best=(plan[0],b,t,empty,plan[1])
                if best is None:continue
                rate,b,t,empty,basket=best;fee=self._fee(t,0)
                if empty:
                    m.realized-=fee;m.cash-=fee;m.origin=-1
                    m.planned_good=basket[0][1];m.planned_quantity=basket[0][2]
                    key=(m.planned_good,b)
                    self._want[key]=self._want.get(key,0.)+m.planned_quantity
                    self.empty_tolls_by_route[a][b]+=fee;self.empty_trips+=1
                else:
                    last=m.good;g=basket[0][1]
                    if m.origin==b:self.backhaul_by_pair[last+'>'+g]+=1
                    m.good=g;m.origin=a;m.cash-=fee;self.trips+=1;self.expected_trade_profit+=rate*t
                    if len(basket)>1:self.mixed_trips+=1
                    for i,(_,g,q,buy,var,arrives) in enumerate(basket):
                        sf,cf,_,_=self._market_fields[g];c=self.cities[a]
                        if g in self._ages[a]:m.lots[g]=self._ages[a][g].take(q)
                        setattr(c,sf,getattr(c,sf)-q);setattr(c,cf,getattr(c,cf)+buy)
                        m.cash-=buy+var;m.spent+=buy
                        if i==0:
                            m.cargo=q;m.basis=buy+var+fee
                            if g!='grain':setattr(self,g+'_trips',getattr(self,g+'_trips')+1)
                        else:
                            m.extras[g]=(q,buy+var);self.secondary_lots+=1
                            self.extra_shipped_by_good[g]=self.extra_shipped_by_good.get(g,0.)+q
                        fee+=var;self.tariffs+=self.tariff_rate*buy
                        attr='shipped_kg' if g=='grain' else g+'_shipped_kg'
                        setattr(self,attr,getattr(self,attr)+q)
                        sent,_,_,inflow,_=self.tradebooks[g];sent[a]+=q;inflow[a]+=buy
                        self._reserve(g,b,t,arrives);self._invalidate(g,a)
                self._rev[a]+=1;self._rev[b]+=1
                m.dest=b;m.eta=day+t;m.tolls+=fee;self.fees+=fee;self.route_treasury[a]+=fee
        self._previous=board;self._pays=pays;self.transport_fees=self.fees-self.tariffs
