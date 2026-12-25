"""Independent Silk Road grain economy laboratory. Python 3 stdlib. Day 0 = Jan 1."""
import argparse,csv,json,math,os
from dataclasses import dataclass
from pathlib import Path
import market
from agriculture import Farm
from cities import LocalEconomy
from trade import Trade
from warehouse import Store
from textile import Textile
import cloth_market
from saltworks import Saltworks
@dataclass
class City:
    id:int; name:str; demand:float; stock:float; cash:float; local_offer_forecast:float
SCENARIOS=tuple('control control_no_support control_drought control_drought_no_support salt salt_no_support salt_drought salt_drought_no_support salt_two_droughts_no_support salt_cash salt_cash_no_support salt_shock salt_small_shock salt_local_only salt_local_only_no_support salt_low_yield_no_support salt_cheap_no_support salt_cash_freeze salt_cash_freeze_no_support salt_mixed_no_support salt_bakery salt_bakery_no_support'.split())
class ExchangeBook:
    """Local grain exchange: FIFO not assumed; valuation at weighted-average historic cost."""
    def __init__(self,c):
        self.qty=c.stock;self.cost=c.stock*market.price(c.stock,c.demand);self.pnl=0.;self.distributed=0.
    def buy(self,q,p):
        if q < -1e-8 or p < -1e-8:raise AssertionError('negative purchase')
        self.qty+=q;self.cost+=p
    def sell(self,q,p):
        if q>self.qty+1e-6 or q < -1e-8:raise AssertionError(('invalid exchange sale',q,self.qty))
        cost=(self.cost/self.qty)*q if self.qty>0 else 0.;self.cost-=cost;self.qty-=q;self.pnl+=p-cost
    def dividend(self,c):
        due=min(max(0.,self.pnl-self.distributed),max(0.,c.cash-4*c.demand*market.price(c.stock,c.demand)))
        self.distributed+=due;c.cash-=due;return due

from v05_runner import NAMES as LIVE05,regions,Policy
from v06_runner import NAMES as LIVE06, Policy06
LEGACY_SCENARIOS=SCENARIOS
SCENARIOS=SCENARIOS+LIVE05+LIVE06

def run(scenario='normal',days=3650,out='results05/normal',seed=17,merchants_per_city=10,city_count=3):
    if scenario not in SCENARIOS or days<1: raise ValueError('invalid scenario/days')
    v06=scenario in LIVE06
    label=scenario;scenario=scenario[4:] if v06 else scenario
    live=scenario in LIVE05
    if not live and (merchants_per_city!=10 or city_count!=3):raise ValueError('v0.4 regression requires 3 cities and 10 merchants per city')
    if not isinstance(merchants_per_city,int) or merchants_per_city<0:raise ValueError('invalid merchant count')
    n=city_count
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    v2=True;constrained=scenario in ('salt_cash','salt_cash_no_support');weave=store=True;salt=live or scenario.startswith('salt')
    cities=[];farms=[];local=[];shops=[];stores=[];clothbooks=[];saltworks=[];saltbooks=[]
    for i,(name,pop,gross) in enumerate(regions(n)):
        d=pop*180/365;c=City(i,name,d,3*d,(.8 if constrained else 15)*d,d)
        c.cloth_demand=pop*3./365;c.cloth_base=15.
        c.cloth_stock=0.;c.cloth_cash=45*c.cloth_demand*15.;c.cloth_forecast=0.
        c.salt_demand=pop*3./365;c.salt_base=1.8 if 'cheap' in scenario else 2.8;c.salt_stock=0.;c.salt_cash=45*c.salt_demand*2.8;c.salt_forecast=0.
        cities.append(c);farms.append(Farm(gross,d,seasonal=True) if v2 else Farm(gross,d));local.append(LocalEconomy(c,constrained,not scenario.endswith('no_support')))
        stores.append(Store(c,demand_floor=True));shops.append(Textile(c,local[-1],[500.,10200.,400.][i%3],enabled=weave))
        cb=ExchangeBook(c);cb.qty=c.cloth_stock;cb.cost=c.cloth_stock*c.cloth_base;clothbooks.append(cb)
        saltworks.append(Saltworks(c,local[-1],(700.,4200.,5000.)[i%3],enabled=salt));sb=ExchangeBook(c);sb.qty=c.salt_stock;sb.cost=c.salt_stock*c.salt_base;saltbooks.append(sb)
    if live or 'bakery' in scenario:
        for x in saltworks:x.enable_bakery(direct_fraction=.1)
    policy=(Policy06 if v06 else Policy)(scenario,cities,local,seed,n,merchants_per_city) if live else None
    t=policy.t if live else Trade(cities,constrained,textiles=weave,cloth_routes=True,salt=salt,mixed_loads='mixed' in scenario,salt_routes='local_only' not in scenario,capacity_policy='small' if scenario=='small_carts' else 'mixed',enabled=not scenario.endswith('no_trade'))
    books=[ExchangeBook(c) for c in cities];farm_div=[0.]*n;imports=[0.]*n;exports=[0.]*n;importpay=[0.]*n;exportrev=[0.]*n;transfers=[[0.]*n for _ in cities];adaptive=v2 or scenario.startswith('adaptive'); annual_sales=[0.]*n; cultivated=[1.]*n; farm_wages=[0.]*n;f_cash=[0.]*n;buyer_cash=2000.;frozen_cash=0.;withdrawn=0.;shock_info=None
    def balances():
        return (sum(c.stock+f.total_kg+e.physical_kg+stores[c.id].total_kg for c,f,e in zip(cities,farms,local))+t.in_transit_kg,
        buyer_cash+frozen_cash+(policy.escrow+sum(x.cash() for x in policy.chain) if live else 0.)+t.total_cash+sum(f_cash)+sum(c.cash+e.total_cash+stores[c.id].total_cash+c.cloth_cash+shops[c.id].total_cash+c.salt_cash+saltworks[c.id].total_cash for c,e in zip(cities,local)))
    initial_physical,initial_cash=balances()
    initial_raw=sum(x.raw_kg for x in shops);initial_cloth=sum(c.cloth_stock+x.finished_kg for c,x in zip(cities,shops))
    initial_salt_source=sum(x.source_kg for x in saltworks);initial_salt_raw=sum(x.raw_kg for x in saltworks);initial_salt_finished=sum(x.finished_kg+c.salt_stock for x,c in zip(saltworks,cities))
    def salt_snap():return [(c.salt_stock,c.salt_cash) for c in cities]
    def salt_book(before,kind):
        for c,(q,p),book in zip(cities,before,saltbooks):
            if kind=='buy':book.buy(c.salt_stock-q,p-c.salt_cash)
            else:book.sell(q-c.salt_stock,c.salt_cash-p)
    def salt_totals():
        r=dict(SaltRaw=sum(x.raw_kg for x in saltworks),SaltExtracted=sum(x.extracted_kg for x in saltworks),SaltProcessed=sum(x.processed_kg for x in saltworks),SaltOnHand=sum(x.finished_kg+c.salt_stock for x,c in zip(saltworks,cities))+t.salt_in_transit_kg,SaltMade=sum(x.output_kg for x in saltworks),SaltLoss=sum(x.loss_kg for x in saltworks),SaltConsumed=sum(x.consumed_kg for x in saltworks),SaltUnmet=sum(x.unmet_kg for x in saltworks),SaltTransit=t.salt_in_transit_kg,SaltDelivered=t.salt_delivered_kg,SaltSource=sum(x.source_kg for x in saltworks),SaltRecharge=sum(x.recharge_kg for x in saltworks))
        r['SaltRawError']=r['SaltRaw']-initial_salt_raw-r['SaltExtracted']+r['SaltProcessed']
        r['SaltFinishedError']=r['SaltOnHand']-initial_salt_finished-r['SaltMade']+r['SaltConsumed']+(sum(x.m['SaltToCure'] for x in policy.chain) if live else 0.)
        r['SaltSourceError']=r['SaltSource']-initial_salt_source-r['SaltRecharge']+r['SaltExtracted']
        if max(abs(r[k]) for k in ('SaltRawError','SaltFinishedError','SaltSourceError'))>1e-4 or abs(r['SaltProcessed']-r['SaltMade']-r['SaltLoss'])>1e-4:raise AssertionError(r)
        return r
    def cloth_snap():return [(c.cloth_stock,c.cloth_cash) for c in cities]
    def cloth_book(before,kind):
        for c,(q,p),book in zip(cities,before,clothbooks):
            if kind=='buy':book.buy(c.cloth_stock-q,p-c.cloth_cash)
            else:book.sell(q-c.cloth_stock,c.cloth_cash-p)
    def cloth_totals():
        return dict(RawCotton=sum(x.raw_kg for x in shops),CottonHarvest=sum(x.harvest_kg for x in shops),CottonConverted=sum(x.converted_raw_kg for x in shops),ClothOnHand=sum(c.cloth_stock+x.finished_kg for c,x in zip(cities,shops))+t.cloth_in_transit_kg,ClothMade=sum(x.output_kg for x in shops),TextileLoss=sum(x.loss_kg for x in shops),ClothEaten=sum(x.consumed_kg for x in shops),CottonSeeds=sum(x.seed_kg for x in shops),CottonSeedUsed=sum(x.seed_used_kg for x in shops),CottonSeedGrown=sum(x.seed_grown_kg for x in shops),ClothUnmet=sum(x.unmet_kg for x in shops),ClothTransit=t.cloth_in_transit_kg,ClothDelivered=t.cloth_delivered_kg,StoreStock=sum(w.total_kg for w in stores),StoreIntake=sum(w.intake_kg for w in stores),StoreRelease=sum(w.release_kg for w in stores))

    def disburse(origin,kind,amount,ownership=False):
        # Hypothesis: regional households hold population-weighted equity in the three chartered
        # exchanges and farms. No arbitrary transfer: each owner receives profit pro rata only.
        # Default is 100% local equity; diversified sensitivity alone tests cross-town ownership.
        shares=[c.demand/sum(x.demand for x in cities) for c in cities] if ownership and 'diversified' in scenario else [float(c.id==origin) for c in cities]
        for idx,share in enumerate(shares):
            if share:local[idx].receive_income(amount*share,kind);transfers[origin][idx]+=amount*share
    def stats(c,f,e):
        return dict(SaltImports=t.salt_qty_received_by_destination[c.id],SaltExports=t.salt_quantity_purchased_by_origin[c.id],SaltImportPayments=t.salt_sale_payments_by_destination[c.id],SaltExportReceipts=t.salt_purchase_payments_by_origin[c.id],SaltConsumed=saltworks[c.id].consumed_kg,SaltUnmet=saltworks[c.id].unmet_kg,SaltHouseholdSpending=saltworks[c.id].spending,SaltMissStock=saltworks[c.id].unmet_stock,SaltMissCash=saltworks[c.id].unmet_cash,ClothImports=t.cloth_qty_received_by_destination[c.id],ClothExports=t.cloth_quantity_purchased_by_origin[c.id],ClothImportPayments=t.cloth_sale_payments_by_destination[c.id],ClothExportReceipts=t.cloth_purchase_payments_by_origin[c.id],ClothConsumed=shops[c.id].consumed_kg,ClothHouseholdSpending=shops[c.id].spending,ClothMissCash=shops[c.id].unmet_cash,ClothMissStock=shops[c.id].unmet_stock,ClothUnmet=shops[c.id].unmet_kg,StoreIntake=stores[c.id].intake_kg,StoreRelease=stores[c.id].release_kg,Imports=imports[c.id],Exports=exports[c.id],ImportPayments=importpay[c.id],ExportReceipts=exportrev[c.id],FarmDividends=farm_div[c.id],ExchangeDividends=books[c.id].distributed,Harvest=f.harvest_kg,SeedUsed=f.seed_used_kg,Loss=f.loss_kg,Released=f.sold_kg,Eaten=e.eaten_kg,Unmet=e.unmet_kg,UnmetPhysical=e.unmet_physical_kg,UnmetCash=e.unmet_cash_kg,Subsidy=e.subsidy)
    prev=[stats(*x) for x in zip(cities,farms,local)]
    maxge=maxce=0.;mincov=float('inf');annual=[];worst=0.;shock_day=365*3+(15 if scenario.endswith('winter') else 115)
    with (out/'daily.csv').open('w',newline='') as fp:
        writer=None
        for day in range(days):
            if live:policy.before(day)
            if 'cash_freeze' in scenario and day==1210:
                frozen_cash=.90*cities[1].cash;cities[1].cash-=frozen_cash
            if 'cash_freeze' in scenario and day==1231:
                cities[1].cash+=frozen_cash;frozen_cash=0.
            previous=[(c.stock,c.cash) for c in cities]
            cbefore=cloth_snap();sbefore=salt_snap();t.arrive(day);cloth_book(cbefore,"buy");salt_book(sbefore,"buy")
            for c,(stock,cash) in zip(cities,previous):
                q=c.stock-stock;p=cash-c.cash;imports[c.id]+=q;importpay[c.id]+=p
                if v2:books[c.id].buy(q,p)
            for c,f,e in zip(cities,farms,local):
                if adaptive and day%365==59 and day>=365:
                    # Decide hectares BEFORE sowing from trailing grain sales and existing inventory.
                    # Inventory sized for the 122 days to harvest plus the next season and reserve.
                    runrate=(f.sold_kg-annual_sales[c.id])/365
                    target_net=max(0.,runrate*(122+365)+f.reserve_target_kg-f.warehouse_kg)
                    cultivated[c.id]=min(1.,max(.30,target_net/(.65*f.annual_gross_kg)))
                    if v2:cultivated[c.id]=f.recommend_area(runrate,c.demand,external_stocks_kg=c.stock+stores[c.id].total_kg)
                    f.plan_area(cultivated[c.id])
                if day%365==59:annual_sales[c.id]=f.sold_kg
                f.step(day,policy.crop_factor(day,c.id) if live else .5 if 'drought' in scenario and day//365 in ((4,5) if 'two_droughts' in scenario else (4,)) and c.id!=2 else 1.)
                if store:
                    w=stores[c.id];q,paid=w.take_from_farm(day,f,w.farm_offer(day,f));ret,retpay=w.feed_market(day);books[c.id].buy(ret,retpay)
                else:
                    offer=f.offer(day,c.stock,c.demand);q=market.max_sell_qty(c.stock,c.demand,offer,offer,c.cash)
                    q=f.sell(q);paid=market.sell_revenue(c.stock,c.demand,q);c.stock+=q;c.cash-=paid;books[c.id].buy(q,paid);ret=q
                f_cash[c.id]+=paid
                # Adaptive sensitivity: 0.55 coin/kg commission on actual grain dispatched
                # for growing/handling (capped by receipts); no subsidy taken from farms.
                if adaptive:
                    wages=min(paid,.55*q);f_cash[c.id]-=wages;farm_wages[c.id]+=wages
                    if v2:disburse(c.id,'farm_wages',wages)
                    else:e.credit_households(wages)
                    if v2 and (day+1)%7==0:
                        dividend=max(0.,f_cash[c.id]-2*c.demand);f_cash[c.id]-=dividend;farm_div[c.id]+=dividend;disburse(c.id,'farm_owner',dividend,True)
                c.local_offer_forecast=.9*c.local_offer_forecast+.1*ret
            if day==shock_day and (scenario.endswith('shock') or scenario.endswith('winter') or scenario in ('shock_350','shock_1')):
                c=cities[1];request=1 if scenario.endswith('small_shock') or scenario=='shock_1' else 350
                before=c.stock;q=market.max_buy_qty(c.stock,c.demand,request,buyer_cash);paid=market.buy_cost(c.stock,c.demand,q)
                c.stock-=q;c.cash+=paid;buyer_cash-=paid;withdrawn+=q
                if v2:books[c.id].sell(q,paid)
                shock_info=dict(day=day,requested_kg=request,executed_kg=q,cost=paid,before=before,after=c.stock,price_before=market.price(before,c.demand),price_after=market.price(c.stock,c.demand))
            cbefore=cloth_snap()
            for c,x in zip(cities,shops):
                before=c.cloth_stock
                x.produce(day,1.)
                c.cloth_forecast=.9*c.cloth_forecast+.1*(c.cloth_stock-before)
            sbefore=salt_snap()
            for c,x in zip(cities,saltworks):
                before=c.salt_stock
                if v06:policy.set_salt_effort(day,x,c)
                x.produce(day,.55 if 'low_yield' in scenario else 1.);c.salt_forecast=.9*c.salt_forecast+.1*(c.salt_stock-before)
            salt_book(sbefore,'buy');sbefore=salt_snap()
            cloth_book(cbefore,'buy')
            cbefore=cloth_snap()
            if live:
                for x in policy.chain:x.produce(day,policy.pasture_factor(day,x.c.id),policy.water_factor(day,x.c.id) if v06 else 1.)
            for c,e in zip(cities,local):
                stock,cash=c.stock,c.cash;e.step(day);saltworks[c.id].consume(day);shops[c.id].consume(day)
                if live:policy.chain[c.id].consume(day)
                if v2:books[c.id].sell(stock-c.stock,c.cash-cash)
            previous=[(c.stock,c.cash) for c in cities]
            cloth_book(cbefore,'sell');salt_book(sbefore,'sell');cbefore=cloth_snap();sbefore=salt_snap();t.step(day);cloth_book(cbefore,'sell');salt_book(sbefore,'sell')
            for c,(stock,cash) in zip(cities,previous):
                q=stock-c.stock;p=c.cash-cash;exports[c.id]+=q;exportrev[c.id]+=p
                if v2:
                    b=books[c.id];b.sell(q,p)
                    if abs(b.qty-c.stock)>1e-5:raise AssertionError('book inventory drift')
                    if (day+1)%7==0:disburse(c.id,'market_owner',b.dividend(c),True)
            if (day+1)%7==0:
                for c,b in zip(cities,clothbooks):
                    div=min(max(0.,b.pnl-b.distributed),max(0.,c.cloth_cash-15*c.cloth_demand*c.cloth_base));b.distributed+=div;c.cloth_cash-=div
                    if div:disburse(c.id,'market_owner',div)
                    sb=saltbooks[c.id];sd=min(max(0.,sb.pnl-sb.distributed),max(0.,c.salt_cash-20*c.salt_demand*c.salt_base));sb.distributed+=sd;c.salt_cash-=sd
                    if sd:disburse(c.id,'market_owner',sd)
                    if store:
                        wp=stores[c.id].dividend()
                        if wp:disburse(c.id,'market_owner',wp)
            if v2:
                for idx,kind,amount in t.end_of_week_income(day):
                    disburse(idx,{'merchant_dividend':'trader_owner','road_wage':'treasury_services'}[kind],amount)

            ph,ca=balances();rows=[stats(*x) for x in zip(cities,farms,local)];s={k:sum(r[k] for r in rows) for k in rows[0]}
            waste=sum(e.waste_kg for e in local)
            ge=ph-(initial_physical+s['Harvest']-s['SeedUsed']-s['Loss']-s['Eaten']-waste-withdrawn)
            ce=ca-initial_cash-s['Subsidy'];maxge=max(maxge,abs(ge));maxce=max(maxce,abs(ce))
            if not (math.isfinite(ge+ce) and abs(ge)<.001 and abs(ce)<.001):raise AssertionError((scenario,day,ge,ce))
            if min(min(c.stock,c.cash,f.total_kg,e.mill_cash,e.bakery_cash,e.household_cash) for c,f,e in zip(cities,farms,local))< -1e-6:raise AssertionError('negative balance')
            for c,e,x,w in zip(cities,local,shops,stores):
                if min(c.cloth_cash,c.cloth_stock,x.farm_cash,x.weaver_cash,x.raw_kg,x.finished_kg,x.seed_kg,w.total_cash,w.total_kg)<-1e-7:raise AssertionError(('negative textile/store',c.id,day))
                if abs(clothbooks[c.id].qty-c.cloth_stock)>1e-6:raise AssertionError(('cloth book drift',day,c.id))
            if any(m.cash< -1e-7 or m.cargo< -1e-8 or t.cargo_kg(m)>m.capacity+1e-7 for m in t.merchants):raise AssertionError(('invalid merchant load/wallet',day))
            cov=min(c.stock/c.demand for c in cities);mincov=min(mincov,cov)
            daily=dict(Day=day,FrozenCash=frozen_cash,Physical=ph,Harvest=s['Harvest'],SeedUsed=s['SeedUsed'],Loss=s['Loss'],Eaten=s['Eaten'],FactoryWaste=waste,ShockKg=withdrawn,Cash=ca,Subsidy=s['Subsidy'],GrainError=ge,CashError=ce,Delivered=t.delivered_kg,Trips=t.trips,Transit=t.in_transit_kg,Unmet=s['Unmet'],UnmetCash=s['UnmetCash'],UnmetPhysical=s['UnmetPhysical'],MinCoverage=cov)
            textile_flow=cloth_totals();tf=textile_flow
            tf['SeedCottonError']=tf['CottonSeeds']-sum(x.seed_initial for x in shops)-tf['CottonSeedGrown']+tf['CottonSeedUsed']
            tf['RawError']=tf['RawCotton']-initial_raw-tf['CottonHarvest']+tf['CottonConverted']
            tf['ClothError']=tf['ClothOnHand']-initial_cloth-tf['ClothMade']+tf['ClothEaten']
            if max(abs(tf['SeedCottonError']),abs(tf['RawError']),abs(tf['ClothError']),abs(tf['CottonConverted']-tf['ClothMade']-tf['TextileLoss']))>1.e-4:raise AssertionError((scenario,day,tf))
            daily.update(tf);daily.update(salt_totals())
            if live:daily.update(policy.daily(day))
            if live or 'bakery' in scenario:
                daily.update(BakerySaltUsed=sum(x.embedded_kg for x in saltworks),HouseholdSaltUsed=sum(x.direct_kg for x in saltworks),BakerySaltDesired=sum(x.recipe_desired_kg for x in saltworks),HouseholdSaltDesired=sum(x.direct_desired_kg for x in saltworks),UnsaltedBread=sum(x.unsalted_bread_kg for x in saltworks),BakerySaltSpending=sum(x.bakery_spending for x in saltworks))
                if abs(daily['BakerySaltUsed']+daily['HouseholdSaltUsed']-daily['SaltConsumed'])>1e-5:raise AssertionError(('double counted salt',day))

            for c,x,b in zip(cities,saltworks,saltbooks):
                if min(x.raw_kg,x.finished_kg,x.total_cash,x.source_kg,c.salt_stock,c.salt_cash)<-1e-7 or abs(b.qty-c.salt_stock)>1e-6:raise AssertionError(('salt negative/book drift',day,c.id))
                daily[c.name+'SaltStock']=c.salt_stock
            for c in cities:
                daily[c.name+'ClothStock']=c.cloth_stock;daily[c.name+'Stored']=stores[c.id].total_kg
                daily[c.name+'FarmReleased']=farms[c.id].sold_kg;daily[c.name+'Stock']=c.stock;daily[c.name+'Price']=market.price(c.stock,c.demand)
            if writer is None:writer=csv.DictWriter(fp,fieldnames=list(daily));writer.writeheader()
            writer.writerow(daily)
            if (day+1)%365==0 or day==days-1:
                for i,(c,f,e) in enumerate(zip(cities,farms,local)):
                    annual.append(dict(Year=day//365+1,City=c.name,**{k:rows[i][k]-prev[i][k] for k in rows[i]},SaltShelf=c.salt_stock,SaltExchangeCash=c.salt_cash,SaltBusinessCash=saltworks[i].total_cash,StoreStock=stores[i].total_kg,StoreCash=stores[i].total_cash,ClothStock=c.cloth_stock,ClothCash=c.cloth_cash,RawStock=shops[i].raw_kg,WorkshopCash=shops[i].total_cash,FarmStock=f.total_kg,Reserve=f.reserve_kg,Seed=f.seed_kg,MarketStock=c.stock,MarketCash=c.cash,FarmCash=f_cash[i],CumulativeFarmWages=farm_wages[i],LandFraction=cultivated[i],MillCash=e.mill_cash,BakeryCash=e.bakery_cash,HouseholdCash=e.household_cash))
                prev=rows
    with (out/'annual.csv').open('w',newline='') as fp:
        w=csv.DictWriter(fp,fieldnames=list(annual[0]));w.writeheader();w.writerows(annual)
    summary=dict(mixed_trips=t.mixed_trips,extra_shipped_by_good=t.extra_shipped_by_good,initial_salt_raw=initial_salt_raw,initial_salt_finished=initial_salt_finished,initial_salt_source=initial_salt_source,salt_delivered_by_route=t.salt_delivered_by_route,salt_trips=t.salt_trips,household_salt_spending=[x.spending for x in saltworks],empty_trips=t.empty_trips,household_cloth_spending=[x.spending for x in shops],initial_cotton_seed=sum(x.seed_initial for x in shops),initial_raw=initial_raw,initial_cloth=initial_cloth,backhaul_by_pair=getattr(t,'backhaul_by_pair',{}),cloth_delivered_by_route=t.cloth_delivered_by_route,cloth_trips=t.cloth_trips,grain_trips=t.grain_trips,merchant_balances=[m.cash for m in t.merchants],merchant_dividends=t.merchant_dividends,road_wages=t.road_wages,treasury=t.treasury,realized_profit_by_route=t.realized_profit_by_route,empty_tolls_by_route=t.empty_tolls_by_route,household_spending=[e.household_spending for e in local],initial_household_cash=[e.initial_household_cash for e in local],income_by_kind=[getattr(e,'income_by_kind',{}) for e in local],household_transfer_matrix=transfers,exchange_realized_profit=[b.pnl for b in books],scenario=scenario,days=days,initial_physical_kg=initial_physical,initial_cash=initial_cash,final=daily,max_grain_error=maxge,max_cash_error=maxce,min_coverage=mincov,shock=shock_info,buyer_cash=buyer_cash,fees=t.fees,trade_cash=t.total_cash,delivered_by_route=t.delivered_by_route,final_cities=annual[-n:])
    summary["scenario"]=label
    if live:summary.update(policy.summary())
    if v06:policy.write_orders(out)
    (out/'summary.json').write_text(json.dumps(summary,indent=2,default=lambda x:dict(x)))
    return summary
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--scenario',choices=SCENARIOS,default='normal');a.add_argument('--seed',type=int,default=17);a.add_argument('--merchants-per-city',type=int,default=10);a.add_argument('--city-count',type=int,default=3);a.add_argument('--days',type=int,default=3650);a.add_argument('--out');args=a.parse_args();args.out=args.out or str(Path('results05')/args.scenario)
    s=run(**vars(args));print(args.scenario,s['days'],s['final']['Unmet'],s['final']['Delivered'],s['max_cash_error'])
