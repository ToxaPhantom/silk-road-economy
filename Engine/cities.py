"""Local wheat -> wholemeal flour -> wholegrain bread -> households.

All physical measures are kg of wheat dry-matter equivalent (kg-GE). No added
water counted; wholegrain milling retains bran. Neither a loaf count nor fresh
bread weight. Processing is daily with finite capacities; direct mill-to-bakery
trades. This grain-only pilot does not create emergency flour on a second market.
Price is weighted historical input cost + actual wages + small operating margin.
"""
from dataclasses import dataclass
import math
import market

EPS=1e-9

@dataclass
class Lot:
    kg: float=0.0
    cost: float=0.0  # money already paid to acquire/process all remaining kg
    @property
    def unit(self): return self.cost/self.kg if self.kg>0 else 0.
    def add(self,q,cost):
        if q<0 or cost<0: raise ValueError('negative lot')
        self.kg+=q; self.cost+=cost
    def take(self,q):
        if q<0 or q>self.kg+EPS: raise ValueError('insufficient lot')
        q=min(q,self.kg); out=self.unit*q
        self.kg-=q; self.cost-=out
        if self.kg==0: self.cost=0.
        return out

def budget(x):
    if x < -EPS or not math.isfinite(x):
        raise ArithmeticError("invalid available money")
    return max(0.,x)

class LocalEconomy:
    mill_wage=.10
    bake_wage=.13
    mill_margin=.035
    bake_margin=.045
    def __init__(self,c,constrained=False,allow_supplement=True):
        self.c=c; self.allow_supplement=allow_supplement
        d=c.demand
        if not math.isfinite(d) or d<=0: raise ValueError('invalid city demand')
        self.mill_cash=(.48 if constrained else 8.)*d
        self.bakery_cash=(.50 if constrained else 8.)*d
        self.household_cash=(.35 if constrained else 4.)*d
        self.initial_household_cash=self.household_cash; self.household_spending=0.; self.household_cloth_spending=0.; self.household_salt_spending=0.
        self.income_by_kind=dict.fromkeys(("farm_wages","farm_owner","market_owner","trader_owner","treasury_services","mill_wages","bakery_wages","mill_owner","bakery_owner","legacy_farm","cotton_wages","cotton_owner","weaving_wages","weaving_owner","cloth_market_owner","salt_wages","salt_owner","salt_market_owner"),0.)
        self.flour=Lot(); self.bread=Lot()
        self.waste_kg=0.; self.eaten_kg=0.; self.desired_kg=0.
        self.unmet_kg=0.; self.unmet_physical_kg=0.; self.unmet_cash_kg=0.
        self.unmet_working_capital_kg=0.; self.unmet_retail_cash_kg=0.
        self.subsidy=0.; self.wages=0.; self.business_dividends=0.
        self.farm_household_transfers=0.; self.milled_kg=0.; self.baked_kg=0.
        self.mill_profit_due=0.; self.bakery_profit_due=0.
        self.last={}

    @property
    def total_cash(self): return self.mill_cash+self.bakery_cash+self.household_cash
    @property
    def physical_kg(self): return self.flour.kg+self.bread.kg

    def receive_income(self,amount,kind):
        """Credit only a transfer whose source the caller has debited. Never mints."""
        if kind not in self.income_by_kind or not math.isfinite(amount) or amount<0:
            raise ValueError("invalid earned income")
        self.income_by_kind[kind]+=amount
        self.household_cash+=amount
        if kind in ("farm_wages","farm_owner","legacy_farm"):
            self.farm_household_transfers+=amount

    @property
    def household_ledger_error(self):
        return self.household_cash-(self.initial_household_cash+math.fsum(self.income_by_kind.values())+self.subsidy-self.household_spending-self.household_cloth_spending-self.household_salt_spending-getattr(self,'household_meat_spending',0.))

    def credit_households(self,amount):
        """Caller MUST debit the same amount from a real external wallet."""
        if not math.isfinite(amount) or amount<0: raise ValueError('invalid transfer')
        self.receive_income(amount,"legacy_farm")

    def _can_mill(self,requested):
        c=self.c; cash=budget(self.mill_cash)
        q=market.max_buy_qty(c.stock,c.demand,requested,cash)
        if q<=0: return 0.
        if market.buy_cost(c.stock,c.demand,q)+self.mill_wage*q<=cash: return q
        # With wages payable now, solve integrated raw acquisition cost + wages.
        lo=0.; hi=q
        for _ in range(45):
            m=(lo+hi)*.5
            if market.buy_cost(c.stock,c.demand,m)+self.mill_wage*m<=cash: lo=m
            else: hi=m
        return lo

    def step(self,day):
        c=self.c; d=c.demand
        start_cash=self.total_cash+c.cash; start_physical=self.physical_kg+c.stock
        # Maintain modest pipeline buffers, not unlimited speculative buying.
        desired_mill=max(0.,1.45*d-self.flour.kg-self.bread.kg)
        mill_req=min(1.4*d,desired_mill)
        bake_req=min(1.30*d,max(0.,1.18*d-self.bread.kg))
        # Counterfactual deliverable today if all three sectors had liquidity.
        unconstrained_available=self.bread.kg+min(bake_req,self.flour.kg+min(mill_req,c.stock))
        q=self._can_mill(mill_req)
        paid=market.buy_cost(c.stock,d,q) if q>0 else 0.
        wage=self.mill_wage*q
        c.stock-=q; c.cash+=paid
        self.mill_cash-=paid+wage; self.receive_income(wage,"mill_wages"); self.wages+=wage
        self.flour.add(q,paid+wage); self.milled_kg+=q
        flour_price=self.flour.unit+self.mill_margin
        # Bakery buys directly from the mill and pays its own workers.
        baked=min(bake_req,self.flour.kg,budget(self.bakery_cash)/(flour_price+self.bake_wage))
        flour_payment=baked*flour_price; wage_b=baked*self.bake_wage
        self.flour.take(baked); self.bakery_cash-=flour_payment+wage_b
        self.mill_cash+=flour_payment; self.receive_income(wage_b,"bakery_wages"); self.wages+=wage_b
        self.mill_profit_due+=baked*self.mill_margin
        salt_paid=self.salt_works.buy_for_bakery(day,baked) if hasattr(self,"salt_works") else 0.
        self.bread.add(baked,flour_payment+wage_b+salt_paid); self.baked_kg+=baked
        bread_price=self.bread.unit+self.bake_margin
        sold_phys=min(d,self.bread.kg)
        needed=sold_phys*bread_price
        # External test support pays only household shortfall for food actually
        # on the shelf. Does not credit mills, bakeries, farms or financiers.
        subsidy=max(0.,needed-self.household_cash) if self.allow_supplement else 0.
        self.household_cash+=subsidy; self.subsidy+=subsidy
        eaten=min(sold_phys,budget(self.household_cash)/bread_price) if bread_price>0 else 0.
        spent=min(budget(self.household_cash),eaten*bread_price)
        self.bread.take(eaten); self.household_cash-=spent; self.bakery_cash+=spent; self.household_spending+=spent
        self.bakery_profit_due+=eaten*self.bake_margin
        # Weekly owner distribution of already realized margin only. Never raid
        # purchase/payroll capital to make a subsidy. Producer dividends go
        # through credit_households and require a simultaneous matching debit.
        div=0.
        if (day+1)%7==0:
            # Keep about two days of operating cash. Revaluation cannot create it.
            mill_reserve=2.*d*(market.price(c.stock,d)*1.02+self.mill_wage)
            bak_reserve=2.*d*(flour_price+self.bake_wage)
            m=min(self.mill_profit_due,max(0.,self.mill_cash-mill_reserve))
            b=min(self.bakery_profit_due,max(0.,self.bakery_cash-bak_reserve))
            self.mill_cash-=m; self.bakery_cash-=b; self.receive_income(m,"mill_owner"); self.receive_income(b,"bakery_owner")
            self.mill_profit_due-=m; self.bakery_profit_due-=b; div=m+b
            self.business_dividends+=div
        physical=max(0.,d-min(d,unconstrained_available))
        up_cash=max(0.,min(d,unconstrained_available)-sold_phys)
        retail_cash=max(0.,sold_phys-eaten)
        missing=max(0.,d-eaten)
        self.eaten_kg+=eaten; self.desired_kg+=d
        self.unmet_kg+=missing; self.unmet_physical_kg+=physical
        self.unmet_working_capital_kg+=up_cash; self.unmet_retail_cash_kg+=retail_cash
        self.unmet_cash_kg+=up_cash+retail_cash
        self.last=dict(day=day,wheat_bought_kg=q,flour_bought_kg=baked,bread_eaten_kg=eaten,
                       bread_unit_price=bread_price,unmet_kg=missing,physical_short_kg=physical,
                       upstream_cash_short_kg=up_cash,retail_cash_short_kg=retail_cash,
                       wages=wage+wage_b,dividends=div,subsidy=subsidy)
        if min(c.stock,c.cash,self.household_cash,self.bakery_cash,self.mill_cash)<-1e-6: raise ArithmeticError('overdraft')
        if abs(self.physical_kg+c.stock+eaten-start_physical)>2e-6: raise ArithmeticError('local mass drift')
        if abs(self.total_cash+c.cash-start_cash-subsidy+salt_paid)>2e-6: raise ArithmeticError('local cash drift')
        if abs(physical+up_cash+retail_cash-missing)>2e-6: raise ArithmeticError('shortage classification')
        return self.last
