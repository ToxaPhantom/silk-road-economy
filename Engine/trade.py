"""Physical, speculative wheat trading; no scripted relief or guaranteed buyer.
Remote bulletin one day old; booked freight is public but NOT available on shelf.
Tolls accumulate in city road treasuries; an optional weekly payroll transfers
actual collections to local workers. Dividends are realized, retained-profit-only.
"""
from dataclasses import dataclass
from market import price, buy_cost, sell_revenue, max_sell_qty

@dataclass
class Merchant:
    id:int; home:int; capacity:float; city:int; cash:float
    eta:int=-1; dest:int=-1; cargo:float=0.; origin:int=-1
    spent:float=0.; proceeds:float=0.; tolls:float=0.
    basis:float=0.; realized:float=0.; distributed:float=0.; opening:float=0.

class _GrainTrade:
    def __init__(self,cities,constrained=False,capacity_policy='mixed',enabled=True):
        self.cities=cities; self.enabled=enabled; self.fees=0.; self.delivered_kg=0.
        self.shipped_kg=0.; self.trips=0; self.empty_trips=0; self.merchants=[]
        if capacity_policy not in ('mixed','small'): raise ValueError('invalid capacity policy')
        n=len(cities)
        self.delivered_by_route=[[0.]*n for _ in cities]
        self.realized_profit_by_route=[[0.]*n for _ in cities]
        self.empty_tolls_by_route=[[0.]*n for _ in cities]
        self.purchase_payments_by_origin=[0.]*n; self.sale_payments_by_destination=[0.]*n
        self.route_treasury=[0.]*n; self.road_wages=0.; self.merchant_dividends=0.
        self._income_day=-1
        self.quantity_purchased_by_origin=[0.]*n; self.qty_received_by_destination=[0.]*n
        self.delivered_by_city=self.qty_received_by_destination; self.sent_by_city=self.quantity_purchased_by_origin
        self._snap=self._snapshot()
        for c in cities:
            for k,cap in enumerate(([50]*10 if capacity_policy=='small' else [50]*3+[250]*4+[400]*3)):
                self.merchants.append(Merchant(10*c.id+k,c.id,cap,c.id,(.30 if constrained else 1.8)*cap+10.))
        for m in self.merchants: m.opening=m.cash
    @property
    def treasury(self): return sum(self.route_treasury)
    def end_of_week_income(self,day):
        if day%7!=6 or day<=self._income_day:return []
        self._income_day=day; transfers=[]
        for i,bal in enumerate(self.route_treasury):
            # Service of each toll road is paid in arrears. Retain 10% of
            # cash on hand as a temporary maintenance reserve.
            pay=.9*bal
            if pay>0:
                self.route_treasury[i]-=pay; self.road_wages+=pay
                transfers.append((i,"road_wage",pay))
        for m in self.merchants:
            # Trader dividends can neither liquidate cargo nor draw down the
            # opening capital; for constrained traders, accumulate capital first.
            room=max(0.,m.cash-max(m.opening,1.25*m.capacity+5))
            pay=.75*min(room,max(0.,m.realized-m.distributed))
            if pay>0:
                m.cash-=pay; m.distributed+=pay; self.merchant_dividends+=pay
                transfers.append((m.home,"merchant_dividend",pay))
        return transfers
    def _snapshot(self):
        return [(c.stock,c.cash,getattr(c,'local_offer_forecast',c.demand),self.qty_received_by_destination[i],self.quantity_purchased_by_origin[i]) for i,c in enumerate(self.cities)]
    @property
    def total_cash(self): return self.treasury+sum(m.cash for m in self.merchants)
    @property
    def in_transit_kg(self): return sum(m.cargo for m in self.merchants)
    @staticmethod
    def travel_days(a,b): return 0 if a==b else 2+int(abs(a-b)>1)
    def committed_to(self,city_id,through_day):
        return sum(m.cargo for m in self.merchants if (m.dest==city_id and m.eta<=through_day) or (m.dest<0 and m.city==city_id))
    def arrive(self,day):
        for m in self.merchants:
            if m.dest>=0:
                if day<m.eta: continue
                m.city=m.dest; m.dest=-1; m.eta=-1
            if m.cargo<=0: continue
            c=self.cities[m.city]
            q=max_sell_qty(c.stock,c.demand,m.cargo,m.cargo,max(0.,c.cash))
            pay=sell_revenue(c.stock,c.demand,q)
            matched=m.basis*(q/m.cargo) if m.cargo else 0.
            m.basis-=matched; m.realized+=pay-matched
            self.realized_profit_by_route[m.origin][c.id]+=pay-matched
            m.cash+=pay; m.proceeds+=pay; c.cash-=pay; c.stock+=q; m.cargo-=q
            self.sale_payments_by_destination[c.id]+=pay
            self.delivered_kg+=q; self.qty_received_by_destination[c.id]+=q
            self.delivered_by_route[m.origin][c.id]+=q
    def _fee(self,t,q): return .5+.65*t+.012*t*q
    def step(self,day):
        observation=self._snapshot()
        if not self.enabled: self._snap=observation; return
        n=len(self.cities)
        def forecast(b,t):
            st,cash,off,received,sent=self._snap[b]; d=self.cities[b].demand
            flow=max(-.5*d,min(.5*d,off-d))
            scheduled=self.committed_to(b,day+t)
            raw=max(0.,st+(1+t)*flow+self.qty_received_by_destination[b]-received-self.quantity_purchased_by_origin[b]+sent)
            # Dated public cargo booked ahead is additional supply; do not
            # let more speculators spend the same destination purchasing power.
            return raw+scheduled,max(0.,cash-sell_revenue(raw,d,scheduled))
        def quote(m,a,b,stock,dest_stock,dest_cash,t,empty=0.):
            da=self.cities[a].demand; db=self.cities[b].demand
            if stock<=0 or dest_cash<=0: return None
            if .98*price(dest_stock,db)<=1.02*price(stock,da)+.012*t: return None
            cap=min(m.capacity,stock)
            # Budget estimate at conservative end-of-lot ask; exact amounts checked below.
            cap=min(cap,max(0.,m.cash-empty-2*self._fee(t,0))/(1.02*price(max(0.,stock-cap),da)+.012*t),
                    dest_cash/(.98*price(dest_stock,db)))
            best=None
            for f in (1.,.75,.5,.25,.125):
                q=cap*f
                if q<5: continue
                cost=buy_cost(stock,da,q); revenue=sell_revenue(dest_stock,db,q)
                fee=self._fee(t,q)
                # Reserve for empty return and 1% imperfect-information risk.
                net=revenue-cost-fee-(empty if empty>0. else self._fee(t,0))-.01*cost
                if net<=0 or cost+fee+empty>m.cash or revenue>dest_cash: continue
                if best is None or net>best[0]: best=(net,q,cost,fee)
            return best
        order=self.merchants[day%len(self.merchants):]+self.merchants[:day%len(self.merchants)]
        for m in order:
            if m.dest>=0 or m.cargo>1e-10: continue
            a=m.city; orig=self.cities[a]; best=None; reposition=None
            for b in range(n):
                if a==b: continue
                t=self.travel_days(a,b); dst,cash=forecast(b,t)
                out=quote(m,a,b,orig.stock,dst,cash,t)
                if out and (not best or out[0]/t>best[0]): best=(out[0]/t,b,t,out)
                # Model a paid empty journey to buy in b and return to current town.
                # Competitors already travelling empty to b also expect to load there.
                inbound_empty=sum(x.capacity for x in self.merchants if x.dest==b and x.cargo==0)
                source=max(0.,dst-inbound_empty)
                local_future,_=forecast(a,2*t)
                back=quote(m,b,a,source,local_future,orig.cash,t,self._fee(t,0))
                if back and (not reposition or back[0]/(2*t)>reposition[0]):
                    reposition=(back[0]/(2*t),b,t)
            if best and (not reposition or best[0]>=reposition[0]):
                _,b,t,(_,q,cost,fee)=best
                orig.stock-=q; orig.cash+=cost; m.cash-=cost+fee; m.spent+=cost
                m.basis=fee+cost; m.cargo=q; m.origin=a; self.trips+=1; self.shipped_kg+=q
                self.quantity_purchased_by_origin[a]+=q; self.purchase_payments_by_origin[a]+=cost
            elif reposition:
                _,b,t=reposition; fee=self._fee(t,0)
                if fee>m.cash: continue
                m.cash-=fee; self.empty_trips+=1; m.realized-=fee
                self.empty_tolls_by_route[a][b]+=fee
            else: continue
            m.dest=b; m.eta=day+t; self.fees+=fee; self.route_treasury[a]+=fee; m.tolls+=fee
        self._snap=observation

class Trade(_GrainTrade):
    """Wheat-only baseline is frozen. Optional cloth and salt compete for the SAME
    merchant, departing funds, payload, road, time and incoming buyer budget.
    Grain, cloth and salt are different physical kilograms, never summed
    in physical ledgers. Default: one good per trip. Optional mixed loads
    choose secondary lots only after the route and primary lot are chosen.
    """
    def __init__(self,cities,constrained=False,capacity_policy='mixed',enabled=True,textiles=False,cloth_routes=True,salt=False,salt_routes=True,mixed_loads=False):
        super().__init__(cities,constrained,capacity_policy,enabled)
        self.textiles=textiles;self.salt=salt;self.multi=textiles or salt; self.mixed_loads=mixed_loads
        self.mixed_trips=0; self.secondary_lots=0; self.extra_shipped_by_good={}
        n=len(cities); self.cloth_trips=0; self.cloth_delivered_kg=0.; self.cloth_shipped_kg=0.
        self.cloth_delivered_by_route=[[0.]*n for _ in cities]
        self.cloth_purchase_payments_by_origin=[0.]*n;self.cloth_sale_payments_by_destination=[0.]*n
        self.cloth_quantity_purchased_by_origin=[0.]*n;self.cloth_qty_received_by_destination=[0.]*n
        self.salt_trips=0; self.salt_delivered_kg=0.; self.salt_shipped_kg=0.
        self.salt_delivered_by_route=[[0.]*n for _ in cities]
        self.salt_purchase_payments_by_origin=[0.]*n;self.salt_sale_payments_by_destination=[0.]*n
        self.salt_quantity_purchased_by_origin=[0.]*n;self.salt_qty_received_by_destination=[0.]*n
        # No emergence of a second fleet: each person owns a single cash and carrying-capacity budget.
        goods=['grain']+(['cloth'] if textiles else [])+(['salt'] if salt else [])
        labels=goods if salt else ['grain','cloth']  # v0.3 control reporting convention
        self.backhaul_by_pair={a+'>'+b:0 for a in labels for b in labels}
        for m in self.merchants:
            m.good='grain';m.planned_quantity=0.;m.planned_good=None;m.extras={}
        if not self.multi:return
        import market
        self.markets={'grain':market}
        if textiles:
            import cloth_market
            self.markets['cloth']=cloth_market
        if salt:
            import commodity_market
            self.markets['salt']=commodity_market.book('salt')
        self.route_goods=tuple(g for g in goods if (g!='cloth' or cloth_routes) and (g!='salt' or salt_routes))
        self.tradebooks={}; self._market_fields={};self._config={}
        for g in goods:
            prefix='' if g=='grain' else g+'_'
            self.tradebooks[g]=tuple(getattr(self,prefix+key) for key in ('quantity_purchased_by_origin',
                'qty_received_by_destination','delivered_by_route','purchase_payments_by_origin','sale_payments_by_destination'))
            self._market_fields[g]=(prefix+'stock',prefix+'cash',prefix+'demand','local_offer_forecast' if g=='grain' else prefix+'forecast')
            target={'grain':3.,'cloth':15.,'salt':20.}[g]
            self._config[g]=[(1.,3.) if g=='grain' else (getattr(c,prefix+'base'),getattr(c,prefix+'target_days',target)) for c in cities]
        self._previous=self._boards()
    @property
    def in_transit_kg(self): return self._held('grain')
    @property
    def cloth_in_transit_kg(self): return self._held('cloth')
    @property
    def salt_in_transit_kg(self): return self._held('salt')
    @property
    def grain_trips(self):return self.trips-self.cloth_trips-self.salt_trips
    @staticmethod
    def cargo_kg(m,good=None):
        if good is None:return m.cargo+sum(lot[0] for lot in m.extras.values())
        return (m.cargo if m.good==good else 0.)+(m.extras[good][0] if good in m.extras else 0.)
    def _held(self,g):
        if not self.mixed_loads:return sum(m.cargo for m in self.merchants if m.good==g)
        return sum(self.cargo_kg(m,g) for m in self.merchants)
    def committed_to(self,city_id,through_day,good='grain'):
        if not self.mixed_loads:
            return sum(m.cargo for m in self.merchants if m.good==good and ((m.dest==city_id and m.eta<=through_day) or (m.dest<0 and m.city==city_id)))
        return sum(self.cargo_kg(m,good) for m in self.merchants if ((m.dest==city_id and m.eta<=through_day) or (m.dest<0 and m.city==city_id)))
    def _boards(self):
        data={}
        for g,(s,w,d,o) in self._market_fields.items():
            sent,received,*_=self.tradebooks[g]
            data[g]=[(getattr(c,s),getattr(c,w),getattr(c,o,getattr(c,d)),received[c.id],sent[c.id]) for c in self.cities]
        return data
    def arrive(self,day):
        if not self.multi:return super().arrive(day)
        for m in self.merchants:
            if m.dest>=0:
                if day<m.eta:continue
                m.city=m.dest;m.dest=-1;m.eta=-1;m.planned_quantity=0.;m.planned_good=None
            if m.cargo:
                m.cargo,m.basis=self._settle(m,m.good,m.cargo,m.basis)
            if m.extras:
                for g,(q,basis) in tuple(m.extras.items()):
                    rem,cost=self._settle(m,g,q,basis)
                    if rem:m.extras[g]=(rem,cost)
                    else:del m.extras[g]
    def _settle(self,m,g,qty,basis):
        c=self.cities[m.city];market=self.markets[g]
        sf,cf,df,_=self._market_fields[g];stock=getattr(c,sf);cash=getattr(c,cf);d=getattr(c,df)
        cfg=self._config[g][c.id];q=market.max_sell_qty(stock,d,qty,qty,max(0.,cash),*cfg)
        if q<=0:return qty,basis
        pay=market.sell_revenue(stock,d,q,*cfg);matched=basis*(q/qty)
        m.realized+=pay-matched;m.cash+=pay;m.proceeds+=pay
        self.realized_profit_by_route[m.origin][c.id]+=pay-matched
        setattr(c,cf,cash-pay);setattr(c,sf,stock+q)
        _,received,delivered,_,payout=self.tradebooks[g]
        received[c.id]+=q;delivered[m.origin][c.id]+=q;payout[c.id]+=pay
        if g=='grain':self.delivered_kg+=q
        else:
            key=g+'_delivered_kg'; setattr(self,key,getattr(self,key)+q)
        return qty-q,basis-matched
    def step(self,day):
        if not self.multi:return super().step(day)
        board=self._boards()
        if not self.enabled:self._previous=board;return
        n=len(self.cities)
        def forecast(g,b,t):
            market=self.markets[g];s,cash,offer,received0,sent0=self._previous[g][b]
            sent,received,*_=self.tradebooks[g];d=getattr(self.cities[b],self._market_fields[g][2])
            # Receipts and departures of registered freight are public; city-wide
            # local transactions are reported with a one-day lag.
            flow=max(-.5*d,min(.5*d,offer-d))
            raw=max(0.,s+(1+t)*flow+received[b]-received0-sent[b]+sent0)
            booked=self.committed_to(b,day+t,g)
            return raw+booked,max(0.,cash-market.sell_revenue(raw,d,booked,*self._config[g][b]))
        def lot(m,g,a,b,stock,dest_stock,dest_cash,t,empty=0.,free_space=None):
            if stock<=0 or dest_cash<=0:return None
            market=self.markets[g];df=self._market_fields[g][2];da=getattr(self.cities[a],df);db=getattr(self.cities[b],df)
            ca=self._config[g][a];cb=self._config[g][b];spread=.02
            if (1-spread)*market.price(dest_stock,db,*cb)<=(1+spread)*market.price(stock,da,*ca)+.012*t:return None
            addon=free_space is not None
            cap=min(free_space if addon else m.capacity,stock)
            cap=min(cap,max(0.,m.cash-empty-(0. if addon else 2*self._fee(t,0)))/((1+spread)*market.price(max(0.,stock-cap),da,*ca)+.012*t),
                    dest_cash/((1-spread)*market.price(dest_stock,db,*cb)))
            best=None
            for f in (1.,.75,.5,.25,.125):
                q=cap*f
                if q<(5 if g=='grain' else .25):continue
                cost=market.buy_cost(stock,da,q,*ca);revenue=market.sell_revenue(dest_stock,db,q,*cb)
                fee=.012*t*q if addon else self._fee(t,q)
                net=revenue-cost-fee-(0. if addon else (empty if empty else self._fee(t,0)))-.01*cost
                if net<=0 or cost+fee+empty>m.cash or revenue>dest_cash:continue
                if best is None or net>best[0]:best=(net,q,cost,fee)
            return best
        order=self.merchants[day%len(self.merchants):]+self.merchants[:day%len(self.merchants)]
        for m in order:
            if m.dest>=0 or m.cargo>0. or m.extras:continue
            a=m.city; c=self.cities[a]; loaded=None;empty=None
            for b in range(n):
                if a==b:continue
                t=self.travel_days(a,b)
                for g in self.route_goods:
                    sf,cf,*_=self._market_fields[g]
                    dst,cash=forecast(g,b,t)
                    out=lot(m,g,a,b,getattr(c,sf),dst,cash,t)
                    if out and (not loaded or out[0]/t>loaded[0]):loaded=(out[0]/t,g,b,t,out)
                    competing=sum(x.planned_quantity for x in self.merchants if x.dest==b and x.planned_good==g and x.eta<=day+t)
                    local_future,local_cash=forecast(g,a,2*t)
                    back=lot(m,g,b,a,max(0.,dst-competing),local_future,min(local_cash,getattr(c,cf)),t,self._fee(t,0))
                    if back and (not empty or back[0]/(2*t)>empty[0]):empty=(back[0]/(2*t),g,b,t,back[1])
            if loaded and (not empty or loaded[0]>=empty[0]):
                _,g,b,t,(_,q,cost,fee)=loaded;sf,cf,*_=self._market_fields[g]
                if m.origin==b:self.backhaul_by_pair[m.good+'>'+g]+=1
                setattr(c,sf,getattr(c,sf)-q);setattr(c,cf,getattr(c,cf)+cost)
                m.cash-=cost+fee;m.spent+=cost;m.basis=fee+cost;m.cargo=q;m.good=g;m.origin=a
                self.trips+=1;sent,_,_,payment,_=self.tradebooks[g]
                sent[a]+=q;payment[a]+=cost
                if g=='grain':self.shipped_kg+=q
                else:
                    key=g+'_shipped_kg';setattr(self,key,getattr(self,key)+q)
                    key=g+'_trips';setattr(self,key,getattr(self,key)+1)
                if self.mixed_loads:
                    # Top up the chosen route only; already-incurred fixed tolls
                    # are not charged twice. All additions use physical residual
                    # capacity, current wallet and the destination good's purse.
                    goods_left=[h for h in self.route_goods if h!=g]
                    while goods_left:
                        room=m.capacity-self.cargo_kg(m)
                        if room<.25:break
                        extra=None
                        for h in goods_left:
                            sf2,cf2,*_=self._market_fields[h];target,liquid=forecast(h,b,t)
                            x=lot(m,h,a,b,getattr(c,sf2),target,liquid,t,free_space=room)
                            if x and (extra is None or x[0]>extra[0]):extra=(x[0],h,x[1],x[2],x[3])
                        if not extra:break
                        _,h,q2,p2,f2=extra; sf2,cf2,*_=self._market_fields[h]
                        setattr(c,sf2,getattr(c,sf2)-q2);setattr(c,cf2,getattr(c,cf2)+p2)
                        m.cash-=p2+f2;m.spent+=p2;fee+=f2;m.extras[h]=(q2,p2+f2)
                        sent2,_,_,pay2,_=self.tradebooks[h];sent2[a]+=q2;pay2[a]+=p2
                        self.secondary_lots+=1;self.extra_shipped_by_good[h]=self.extra_shipped_by_good.get(h,0.)+q2
                        if h=='grain':self.shipped_kg+=q2
                        else:
                            key=h+'_shipped_kg';setattr(self,key,getattr(self,key)+q2)
                        goods_left.remove(h)
                    if m.extras:self.mixed_trips+=1
            elif empty:
                _,g,b,t,planned=empty;fee=self._fee(t,0)
                if fee>m.cash:continue
                self.empty_tolls_by_route[a][b]+=fee;self.empty_trips+=1
                m.realized-=fee;m.cash-=fee;m.origin=-1;m.planned_good=g;m.planned_quantity=planned
            else:continue
            self.route_treasury[a]+=fee;self.fees+=fee;m.tolls+=fee;m.dest=b;m.eta=day+t
        self._previous=board
