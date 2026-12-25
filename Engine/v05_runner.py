"""Live v0.5 scenario policy and reporting, all parameters synthetic.
Legacy names in simulation.py still use the frozen trade.Trade implementation.
"""
from livestock import Chain, GOODS, combined
from commodity_market import book
from adaptive_trade import AdaptiveTrade
import market
NAMES=tuple('normal normal_no_support matched_control drought winter_shortage shock_350 shock_1 oversupply route_closure bankruptcy merchant_bankruptcy herd_expansion'.split())
BASE=[('Samarkand',1000,500000),('Bukhara',1200,250000),('Tashkent',800,350000)]
def regions(n):
    if n not in (3,6,10):raise ValueError('city_count must be 3, 6 or 10')
    return [(name if i<3 else f'{name}Test{i+1}',pop,gross) for i in range(n) for name,pop,gross in [BASE[i%3]]]
class Policy:
    chain_type=Chain
    trade_type=AdaptiveTrade
    def __init__(self,scenario,cities,local,seed,count,merchants):
        self.scenario=scenario;self.seed=seed;self.count=count;self.merchants=merchants
        self.chain=[self.chain_type(c,l,round(c.demand*365/180),i%3,scenario!='matched_control',expanded=scenario=='herd_expansion') for i,(c,l) in enumerate(zip(cities,local))]
        self.t=self.trade_type(cities,textiles=True,salt=True,mixed_loads=True,extra_goods=GOODS,merchants_per_city=merchants,seed=seed)
        self.escrow=0.;self.events=[];self.maxerrs={};self.chain_initial={k:sum(x.initial[k] for x in self.chain) for k in self.chain[0].initial}
        self.extra_opening=sum(x.cash() for x in self.chain)
        self.previous_imports=[0.]*len(cities)
        self.wallet_start=[dict(**x.wallets,**{g+'_exchange':v for g,v in x.opening_exchange.items()}) for x in self.chain]
    def before(self,day):
        sc=self.scenario;t=self.t
        if sc=='route_closure':
            if day==1210:t.closed_routes.update([(0,1),(1,0)]);self.events.append(dict(day=day,event='new departures on 0-1 and 1-0 suspended'))
            if day==1270:t.closed_routes.clear();self.events.append(dict(day=day,event='route reopened'))
        if sc=='bankruptcy' and day>=1210:
            x=self.chain[2]  # Tashkent's slaughterhouse is still active in the matched baseline.
            if day==1210:
                x.closed_facilities.add('slaughter')
                self.events.append(dict(day=day,event='forced liquidation of Tashkent slaughterhouse: capital to creditor escrow, no new cattle purchases or operating payroll; dated inventory sold or expires',cash_seized=x.wallets['slaughter']))
            self.escrow+=x.wallets['slaughter'];x.wallets['slaughter']=0.
        if sc=='merchant_bankruptcy' and day==1210:
            # Exogenous debt enforcement, not an emergent default: retained in
            # creditor cash escrow, goods already bought may settle, no new trips.
            for m in t.merchants:
                if m.home==1:
                    self.escrow+=m.cash;m.cash=0.;t.insolvent_merchant_ids.add(m.id)
            self.events.append(dict(day=day,event='forced merchant insolvency in city 1',seized_cash=self.escrow,merchants=len(t.insolvent_merchant_ids)))
        for x in self.chain:x.dawn(day)
    def pasture_factor(self,day,i):
        if self.scenario=='winter_shortage' and ((day//365==3 and day%365>=334) or (day//365==4 and day%365<59)) and i%3!=2:return .08
        if self.scenario=='drought' and day//365==4 and i%3!=2:return .45
        if self.scenario=='oversupply' and day//365==4 and i%3==0:return 1.8
        return 1.
    def crop_factor(self,day,i):
        if self.scenario=='drought' and day//365==4 and i%3!=2:return .5
        if self.scenario=='oversupply' and day//365==4 and i%3==0:return 1.6
        return 1.
    def daily(self,day):
        r=combined(self.chain,self.t)
        for x in self.chain:x.check()
        for k,v in r.items():
            if k.endswith('Error'):self.maxerrs[k]=max(self.maxerrs.get(k,0.),abs(v))
        t=self.t
        r.update(Tariffs=t.tariffs,RoadTransportFees=t.transport_fees,MerchantRealized=sum(m.realized for m in t.merchants),RoadTreasury=t.treasury,CreditorEscrow=self.escrow,BankruptProducers=sum(len(x.closed_facilities) for x in self.chain),InsolventMerchants=len(t.insolvent_merchant_ids),ClosedDirectedRoutes=len(t.closed_routes),EmptyTrips=t.empty_trips,MixedTrips=t.mixed_trips,LoadedTrips=t.trips)
        for i,x in enumerate(self.chain):
            prefix=x.c.name;cum=t.qty_received_by_destination[i];r[prefix+'GrainInToday']=cum-self.previous_imports[i];self.previous_imports[i]=cum
            for g,tag in [('fresh_meat','Fresh'),('salted_meat','Cured'),('hay','Hay')]:
                c=x.c;st=getattr(c,g+'_stock');d=getattr(c,g+'_demand');r[prefix+tag+'Stock']=st
                r[prefix+tag+'Price']=book(g).price(st,d)
            for k in ('Births','SlaughterHeads','FreshMade','FreshEaten','CuredMade','CuredEaten','SaltToCure'):
                r[prefix+k]=x.m[k]
            r[prefix+'HerdHeads']=len(x.herd)
        return r
    def summary(self):
        t=self.t
        return dict(seed=self.seed,city_count=self.count,merchants_per_city=self.merchants,
            initial_meat=self.chain_initial,initial_extra_cash=self.extra_opening,max_chain_errors=self.maxerrs,
            chain_flags=dict(enabled=self.scenario!='matched_control',adaptive_trade=True,legacy_bakery_recipe=True),
            events=self.events,opening_wallets05=self.wallet_start,
            cities05=[dict(city=x.c.name,stocks=x.stocks(),flows=dict(x.m),wallets=dict(**x.wallets,**{g+'_exchange':getattr(x.c,g+'_cash') for g in GOODS})) for x in self.chain],
            market_stats05={g:dict(shipped=sum(a),received=sum(b),by_route=matrix,origin_receipts=sum(c),destination_payout=sum(d),in_transit=t._held(g),transit_spoiled=t.spoiled_by_good[g]) for g,(a,b,matrix,c,d) in t.tradebooks.items()},
            npc05=dict(sales_revenue=sum(m.proceeds for m in t.merchants),purchase_cost=sum(m.spent for m in t.merchants),realized_result=sum(m.realized for m in t.merchants),expected_trade_profit=t.expected_trade_profit,tariffs=t.tariffs,transport_fees=t.transport_fees,forced_default_escrow=self.escrow,opening_capital=sum(m.opening for m in t.merchants),longest_wait_days=t.longest_wait_days))
