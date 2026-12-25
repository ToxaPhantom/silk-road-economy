"""Synthetic cattle/hay/curing economy. Forage is dry mass, live and meat kg are
wet mass. Water crosses the boundary explicitly. Initial stock is not production.
Nothing here is a historically calibrated ration, rendering recipe or yield.
"""
from collections import Counter,defaultdict
from dataclasses import dataclass
from math import cos,pi,isfinite,fsum
from commodity_market import book
import salt_market

GOODS=('fresh_meat','salted_meat','hay')
SPECS={'fresh_meat':(6.,3.,4.),'salted_meat':(10.,12.,2.),'hay':(.055,15.,0.)}
M=Counter  # cumulative, never netted against unrelated commodity
class Lots:
    """FEFO: calendar deadlines, exclusive. Cargo preserves original expiry."""
    def __init__(self):self._bins={}
    @property
    def kg(self):return sum(self._bins.values())
    def put(self,lots):
        for expiry,q in lots:
            if not isinstance(expiry,int) or not isfinite(q) or q<0:raise ValueError('invalid dated lot')
            if q:self._bins[expiry]=self._bins.get(expiry,0.)+q
    def peek(self,q):
        if not isfinite(q) or q<0 or q>self.kg+1e-7:raise ValueError(('short dated stock',q,self.kg))
        out=[]
        for e,v in sorted(self._bins.items()):
            z=min(v,q)
            if z>0:out.append((e,z));q-=z
            if q<=0:break
        return out
    def take(self,q):
        out=self.peek(q)
        for e,v in out:
            self._bins[e]-=v
            if self._bins[e]<=0:del self._bins[e]
        return out
    def expire(self,day):
        return sum(self._bins.pop(e) for e in list(self._bins) if e<=day)

@dataclass
class Beast:
    born:int
    sex:int    # 0 cow, 1 bull
    kg:float
    breeder:bool=False
    due:int=-1
    fetus:float=0.
    ready:int=0

FLOW=('PastureGrowth PastureGrazed PastureCut PastureWilt HayMade HayCutLoss HayEaten WaterIn RetainedFeed RetainedWater ReturnedFeed ReturnedWater BioGain BioOut LiveLoss DeathKg Deaths Births Conceptions SlaughterHeads SlaughterKg FreshMade HideMade OffalOut SlaughterWaste HideExpired FreshToCure SaltToCure CuredSalt RetainedMeat BrineSalt CureMeatLoss CureWaste CuredMade FreshEaten CuredEaten FreshExpired CuredExpired FreshNeed CuredNeed FreshMissStock FreshMissCash CuredMissStock CuredMissCash FreshSpending CuredSpending CureSaltSpending CureFreshSpending HaySpending HerdSales SlaughterWages CuringWages ForageWages RanchWages OwnerIncome').split()
STOCK=('Pasture HayShelf HayFarm LiveKg FetalKg HerdHeads BreedingCows BreedingBulls Pregnant NonBreedingHeads FreshShelf FreshShop CuredShelf CuredShop CureWIP RawHides CureWIPMeat CureWIPSalt').split()
class Chain:
    def __init__(self,c,local,pop,region,enabled=True,expanded=False):
        self.c=c;self.l=local;self.pop=pop;self.region=region;self.enabled=enabled;self.closed_facilities=set();self.zero_feed_days=self.zero_water_days=0;self._prod=self._cons=-1;self.m=Counter({k:0. for k in FLOW});self.day=-1
        self.target_cows=((46,21,60) if expanded else (28,13,36))[region];self.target_bulls=max(1,self.target_cows//18)
        # Initial young animals and breeders have explicit ages and masses.
        n=self.target_cows
        self.herd=[Beast(-365*(3+i%5)-i%200,0,300.,True,ready=(i*365)//n) for i in range(n)]
        self.herd.extend(Beast(-365*4-i,1,345.,True) for i in range(self.target_bulls))
        for i in range(n*2):
            age=25+(i*515)//(n*2)
            self.herd.append(Beast(-age,i%2,min(260.,24.+.44*age)))
        self.born_seq=0
        self.nom_feed=(n+self.target_bulls)*5.8+n*1.8*3.0
        self.pasture_cap=65*self.nom_feed;self.pasture=.32*self.pasture_cap
        self.hay=38.*self.nom_feed
        self.max_grow=self.nom_feed*(1.22,.90,1.42)[region]
        self.fresh=Lots();self.cured=Lots();self.hides=Lots();self.wip=[]
        self.wallets={'ranch':n*145.,'slaughter':n*100.+350.,'curer':pop*.8+200.,'haymaker':pop*.6+150.}
        c.perishables={g:Lots() for g in GOODS[:2]}
        for g,(base,days,per) in SPECS.items():
            dem=pop*per/365 if per else self.nom_feed*.45
            for suffix,v in dict(demand=dem,base=base,target_days=days,stock=0.,cash=dem*base*(40 if g=='hay' else 35),forecast=0.).items():setattr(c,g+'_'+suffix,v)
        for k in ('slaughter_wages','curing_wages','forage_wages','ranch_wages','meat_owner'):
            local.income_by_kind.setdefault(k,0.)
        local.household_meat_spending=0.
        self.opening_wallets=self.wallets.copy()
        self.opening_exchange={g:getattr(c,g+'_cash') for g in GOODS}
        self.initial=self.stocks()
    def stocks(self):
        c=self.c
        return dict(zip(STOCK,(self.pasture,c.hay_stock,self.hay,sum(b.kg for b in self.herd),sum(b.fetus for b in self.herd),len(self.herd),sum(b.breeder and b.sex==0 for b in self.herd),sum(b.breeder and b.sex==1 for b in self.herd),sum(b.due>=0 for b in self.herd),sum(not b.breeder for b in self.herd),c.fresh_meat_stock,self.fresh.kg,c.salted_meat_stock,self.cured.kg,sum(a+s for _,a,s in self.wip),self.hides.kg,sum(a for _,a,s in self.wip),sum(s for _,a,s in self.wip))))
    def cash(self):
        return sum(self.wallets.values())+sum(getattr(self.c,g+'_cash') for g in GOODS)
    def wage(self,wallet,p,kind,stat):
        if p<0 or p>self.wallets[wallet]+1e-7:raise ArithmeticError('payroll overdraft')
        self.wallets[wallet]-=p;self.l.receive_income(p,kind);self.m[stat]+=p
    def quote(self,g):
        c=self.c
        return book(g),getattr(c,g+'_stock'),getattr(c,g+'_demand'),getattr(c,g+'_base')
    def sell(self,g,request,wallet,lots=None):
        c=self.c;b,s,d,base=self.quote(g);cash=getattr(c,g+'_cash')
        q=b.max_sell_qty(s,d,request,request,max(0.,cash),base)
        p=b.sell_revenue(s,d,q,base)
        if lots is not None:c.perishables[g].put(lots.take(q))
        setattr(c,g+'_stock',s+q);setattr(c,g+'_cash',cash-p);self.wallets[wallet]+=p
        return q
    def buy(self,g,q,wallet,budget):
        c=self.c;b,s,d,base=self.quote(g)
        q=b.max_buy_qty(s,d,max(0.,q),max(0.,budget),base);p=b.buy_cost(s,d,q,base)
        if wallet:self.wallets[wallet]-=p
        else:self.l.household_cash-=p;self.l.household_meat_spending+=p
        setattr(c,g+'_stock',s-q);setattr(c,g+'_cash',getattr(c,g+'_cash')+p)
        if g in c.perishables:c.perishables[g].take(q)
        return q,p
    def dawn(self,day):
        if type(day) is not int or day!=self.day+1 or (day>0 and self._cons!=day-1):raise ValueError('animal day out of sequence or previous day incomplete')
        self.day=day
        if not self.enabled:return
        c=self.c
        for g,private,stat in [('fresh_meat',self.fresh,'FreshExpired'),('salted_meat',self.cured,'CuredExpired')]:
            q=c.perishables[g].expire(day)
            setattr(c,g+'_stock',max(0.,getattr(c,g+'_stock')-q));self.m[stat]+=q+private.expire(day)
        self.m['HideExpired']+=self.hides.expire(day)
        later=[]
        for finish,meat,salt in self.wip:
            if finish<=day:
                made=meat*.78+salt*.5
                self.m['CuredSalt']+=salt*.5;self.m['RetainedMeat']+=meat*.78;self.m['BrineSalt']+=salt*.5;self.m['CureMeatLoss']+=meat*(1.-.78)
                self.cured.put([(day+90,made)]);self.m['CuredMade']+=made;self.m['CureWaste']+=meat+salt-made
            else:later.append((finish,meat,salt))
        self.wip=later
    def produce(self,day,pasture_factor=1.,water_factor=1.):
        if day!=self.day or day==self._prod:raise ValueError('advance dawn; produce at most once daily')
        if not isfinite(pasture_factor) or pasture_factor<0 or not isfinite(water_factor) or not 0.<=water_factor<=1.:raise ValueError('invalid pasture/water factor')
        self._prod=day
        if not self.enabled:return
        c=self.c;m=self.m;w=self.wallets;before={g:getattr(c,g+'_stock') for g in GOODS}
        # Pasture is one landscape. Grazing is a physical usufruct; haymaker cuts
        # only after grazing, pays cutters, and sells hay; ranch buys stored feed.
        season=1.+.93*cos(2*pi*(day%365-175)/365.)
        grow=min(max(0.,self.pasture_cap-self.pasture),self.max_grow*season*pasture_factor)
        self.pasture+=grow;m['PastureGrowth']+=grow
        wilt=self.pasture*.0008;self.pasture-=wilt;m['PastureWilt']+=wilt
        need=sum(max(1.,b.kg*.018)+(.45 if b.due>=0 else 0.) for b in self.herd)
        graze=min(need,self.pasture,max(0.,self.pasture-.8*self.nom_feed)*.22+grow*.65)
        self.pasture-=graze;m['PastureGrazed']+=graze
        # Cut hay for winter, keep 4 daily rations standing. Capital and market
        # demand cap real harvest; no storage appears automatically.
        raw=min(max(0.,self.pasture-4*self.nom_feed),season*self.nom_feed*.85,w['haymaker']/.012)
        raw=min(raw,max(0.,120*self.nom_feed-c.hay_stock)/.84)
        b,s,d,base=self.quote('hay');cash=c.hay_cash
        raw=min(raw,b.max_sell_qty(s,d,raw*.84,raw*.84,max(0.,cash),base)/.84)
        self.wage('haymaker',raw*.012,'forage_wages','ForageWages')
        self.pasture-=raw;m['PastureCut']+=raw;m['HayMade']+=raw*.84;m['HayCutLoss']+=raw*.16
        sold=self.sell('hay',raw*.84,'haymaker')
        if abs(sold-raw*.84)>1e-6:raise AssertionError('hay sold differs from harvest')
        remaining=need-graze
        target=(22 if season>1 else 9)*self.nom_feed
        buy=max(0.,remaining+target-self.hay)
        q,p=self.buy('hay',min(buy,self.nom_feed*1.25),'ranch',w['ranch']);self.hay+=q;m['HaySpending']+=p
        eaten=min(remaining,self.hay);self.hay-=eaten;m['HayEaten']+=eaten
        feed=eaten+graze;ratio=min(1.,feed/need) if need else 0.
        # Drinking supply is separate from forage and explicitly crosses the model
        # boundary. A zero-ration herd can still drink if its water source is open.
        water=need*3.*water_factor;m['WaterIn']+=water
        self.zero_water_days=self.zero_water_days+1 if need>0. and water<1e-9 else 0
        self.zero_feed_days=self.zero_feed_days+1 if need>0. and feed<1e-9 else 0
        ratio=min(ratio,water_factor)
        gain=0.;dead=[];new=[];bull=any(b.breeder and b.sex==1 and b.kg>=220 for b in self.herd)
        for b in self.herd:
            age=day-b.born
            if b.breeder and b.sex==0 and b.due<0 and day>=b.ready and age<365*10 and b.kg>=245 and ratio>.90 and bull:
                b.due=day+280;m['Conceptions']+=1
            # Gain must be paid for by ingested dry mass AND water. One brownfield
            # calving cycle starts from 0 fetal mass; birth merely reclassifies it.
            if ratio>.72:
                avail=max(0.,(ratio-.72)/.28)
                grow_body=min(max(0.,(300. if b.sex==0 else 345.)-b.kg),(.45 if age<730 else .24)*avail)
                grow_fetus=min(max(0.,24.-b.fetus),.10*avail) if b.due>=0 else 0.
                b.kg+=grow_body;b.fetus+=grow_fetus;gain+=grow_body+grow_fetus
            if ratio<.75:
                lost=min(b.kg,b.kg*.0028*(.75-ratio)/.75);b.kg-=lost;m['LiveLoss']+=lost
            if self.zero_water_days>=7 or self.zero_feed_days>=28 or age>=365*15 or b.kg<min(100.,.62*(24.+.42*age)):
                dead.append(b);m['Deaths']+=1;m['DeathKg']+=b.kg+b.fetus;continue
            if b.due>=0 and day>=b.due:
                if b.fetus>=19.:
                    new.append(Beast(day,self.born_seq%2,b.fetus));self.born_seq+=1;m['Births']+=1
                else:m['DeathKg']+=b.fetus # failed gestation: no live head was born
                b.fetus=0.;b.due=-1;b.ready=day+85
        dead_ids={id(b) for b in dead};self.herd=[b for b in self.herd if id(b) not in dead_ids]+new
        m['BioGain']+=gain;m['BioOut']+=feed+water-gain
        m['RetainedFeed']+=.30*gain;m['RetainedWater']+=.70*gain;m['ReturnedFeed']+=feed-.30*gain;m['ReturnedWater']+=water-.70*gain
        if .30*gain>feed+1e-7 or .70*gain>water+1e-7:raise AssertionError('live gain exceeds inputs')
        self.wage('ranch',min(w['ranch'],feed*.007),'ranch_wages','RanchWages')
        # Keep reproductively mature replacement stock; no annual immortal adults.
        for b in self.herd:
            if b.breeder and day-b.born>=365*10 and b.due<0:b.breeder=False
        for sex,target in [(0,self.target_cows),(1,self.target_bulls)]:
            missing=target-sum(b.breeder and b.sex==sex for b in self.herd)
            if missing>0:
                for b in sorted((z for z in self.herd if not z.breeder and z.sex==sex and 540<=day-z.born<365*8 and z.kg>=215),key=lambda z:z.born)[:missing]:
                    b.breeder=True;b.ready=day+25
        self.process_market(day)
        self.sell('fresh_meat',self.fresh.kg,'slaughter',self.fresh)
        self.sell('salted_meat',self.cured.kg,'curer',self.cured)
        for g in GOODS:
            setattr(c,g+'_forecast',.9*getattr(c,g+'_forecast')+.1*max(0.,getattr(c,g+'_stock')-before[g]))
    def process_market(self,day):
        c=self.c;m=self.m;w=self.wallets
        # Buy one LIVE animal only against finite slaughter capital and low shelves.
        unsold=self.fresh.kg+c.fresh_meat_stock
        candidates=[b for b in self.herd if not b.breeder and day-b.born>=540 and b.kg>=210 and b.due<0]
        if 'slaughter' not in self.closed_facilities and candidates and unsold<2.2*c.fresh_meat_demand:
            b=min(candidates,key=lambda z:z.born);price=.82*b.kg;labor=.12*b.kg
            if w['slaughter']>=price+labor:
                self.herd.remove(b);w['slaughter']-=price;w['ranch']+=price;m['HerdSales']+=price
                self.wage('slaughter',labor,'slaughter_wages','SlaughterWages')
                fresh=b.kg*.49;hide=b.kg*.065;offal=b.kg*.18
                m['SlaughterHeads']+=1;m['SlaughterKg']+=b.kg;m['FreshMade']+=fresh;m['HideMade']+=hide;m['OffalOut']+=offal;m['SlaughterWaste']+=b.kg-fresh-hide-offal
                self.fresh.put([(day+5,fresh)]);self.hides.put([(day+7,hide)])
    def consume(self,day):
        if self._prod!=day or self._cons==day:raise ValueError('consume once after production')
        if self.enabled and self.l.last.get('day')!=day:raise ValueError('household budget requires today’s bread allocation')
        self._cons=day
        if not self.enabled:return
        c=self.c;l=self.l
        # Bread, direct salt and cloth have already run. Meat is discretionary,
        # not another target funded by the external bread supplement.
        reserve=c.demand*l.last['bread_unit_price']
        for g,tag in [('fresh_meat','Fresh'),('salted_meat','Cured')]:
            need=getattr(c,g+'_demand');avail=min(need,getattr(c,g+'_stock'))
            budget=max(0.,l.household_cash-reserve) if l.last['unmet_kg']<1e-7 else 0.
            q,p=self.buy(g,need,None,budget)
            self.m[tag+'Need']+=need;self.m[tag+'Eaten']+=q;self.m[tag+'Spending']+=p
            self.m[tag+'MissStock']+=max(0.,need-avail);self.m[tag+'MissCash']+=max(0.,avail-q)
        # Joint affordability and same-tick atomic withdrawal of meat and salt.
        w=self.wallets;frac=.045;wage=.26
        b,s,d,base=self.quote('fresh_meat')
        cap=min(s,max(0.,c.salt_stock)/frac,c.salted_meat_demand*(1.6,.65,2.3)[self.region],
                max(0.,15*c.salted_meat_demand-self.cured.kg-c.salted_meat_stock-sum(a*.78+z*.5 for _,a,z in self.wip))/.78)
        def costs(q):
            return b.buy_cost(s,d,q,base),salt_market.buy_cost(c.salt_stock,c.salt_demand,min(c.salt_stock,q*frac),c.salt_base),q*wage
        if sum(costs(cap))>w['curer']:
            lo,hi=0.,cap
            for _ in range(32):
                mid=(lo+hi)/2
                if sum(costs(mid))<=w['curer']:lo=mid
                else:hi=mid
            cap=lo
        if cap>1e-9:
            pm,ps,pw=costs(cap);salt=min(c.salt_stock,cap*frac)
            c.perishables['fresh_meat'].take(cap);c.fresh_meat_stock-=cap;c.fresh_meat_cash+=pm
            c.salt_stock-=salt;c.salt_cash+=ps;w['curer']-=pm+ps
            self.wage('curer',pw,'curing_wages','CuringWages')
            self.wip.append((day+7,cap,salt));self.m['FreshToCure']+=cap;self.m['SaltToCure']+=salt
            self.m['CureFreshSpending']+=pm;self.m['CureSaltSpending']+=ps
        # Only withdraw freely earned cash over opening capital, never for household subsidy.
        if day%7==6:
            for k,v in self.opening_wallets.items():
                if k in self.closed_facilities:continue
                q=.65*max(0.,w[k]-v);w[k]-=q;l.receive_income(q,'meat_owner');self.m['OwnerIncome']+=q
            for g,v in self.opening_exchange.items():
                cash=getattr(c,g+'_cash');q=.65*max(0.,cash-v)
                setattr(c,g+'_cash',cash-q);l.receive_income(q,'meat_owner');self.m['OwnerIncome']+=q
    def check(self):
        for g,store in self.c.perishables.items():
            if abs(store.kg-getattr(self.c,g+'_stock'))>1e-6:raise AssertionError(('FIFO shelf drift',g,store.kg,getattr(self.c,g+'_stock')))
        if min(self.wallets.values())< -1e-7 or min(getattr(self.c,g+'_cash') for g in GOODS)<-1e-7:raise AssertionError('sector overdrawn')
        if abs(self.l.household_ledger_error)>1e-5:raise AssertionError(('household ledger',self.l.household_ledger_error))
def combined(chains,t):
    r={k:fsum(x.m[k] for x in chains) for k in FLOW};st=[x.stocks() for x in chains]
    r.update({k:fsum(i[k] for i in st) for k in STOCK})
    init={k:fsum(x.initial[k] for x in chains) for k in STOCK}
    for g,tag in zip(GOODS,['Fresh','Cured','Hay']):
        r[tag+'Transit']=t._held(g) if g in getattr(t,'tradebooks',{}) else 0.
        r[tag+'TransitExpired']=getattr(t,'spoiled_by_good',{}).get(g,0.)
    def v(*keys):return sum(r[k] for k in keys)
    r.update(PastureError=v('Pasture','PastureWilt','PastureGrazed','PastureCut')-init['Pasture']-r['PastureGrowth'],
            HayError=v('HayShelf','HayFarm','HayEaten','HayTransit','HayTransitExpired')-init['HayShelf']-init['HayFarm']-r['HayMade'],
            CutError=v('HayMade','HayCutLoss')-r['PastureCut'],
            BioInputError=v('PastureGrazed','HayEaten','WaterIn')-v('BioGain','BioOut'),
            LiveError=v('LiveKg','FetalKg','LiveLoss','DeathKg','SlaughterKg')-init['LiveKg']-init['FetalKg']-r['BioGain'],
            HeadError=v('HerdHeads','Deaths','SlaughterHeads')-init['HerdHeads']-r['Births'],
            SlaughterError=v('FreshMade','HideMade','OffalOut','SlaughterWaste')-r['SlaughterKg'],
            HideError=v('RawHides','HideExpired')-r['HideMade'],
            FreshError=v('FreshEaten','FreshToCure','FreshShelf','FreshShop','FreshTransit','FreshTransitExpired','FreshExpired')-r['FreshMade'],
            SaltPartitionError=v('CureWIPSalt','CuredSalt','BrineSalt')-r['SaltToCure'],
            MeatPartitionError=v('CureWIPMeat','RetainedMeat','CureMeatLoss')-r['FreshToCure'],
            CureError=v('CureWIP','CuredMade','CureWaste')-v('FreshToCure','SaltToCure'),
            CuredError=v('CuredEaten','CuredShelf','CuredShop','CuredTransit','CuredTransitExpired','CuredExpired')-r['CuredMade'])
    for k,val in r.items():
        if not isfinite(val) or (k.endswith('Error') and abs(val)>.0001):raise AssertionError((k,val))
    return r
