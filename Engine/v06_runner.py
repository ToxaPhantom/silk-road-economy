"""Experimental v0.6 orchestration; v0.5 and v0.4 CLI names retain their original rules."""
import csv
from dataclasses import asdict
from math import fsum
from v05_runner import Policy
from chain06 import DemandChain
NAMES=tuple('v06_'+x for x in ('normal','normal_no_support','drought','winter_shortage','shock_350','shock_1','oversupply','route_closure','bankruptcy'))
class Policy06(Policy):
    chain_type=DemandChain
    def water_factor(self,day,i):
        # Physically reduced drinking water alongside crop/forage loss in the declared drought.
        return .68 if self.scenario=='drought' and day//365==4 and i%3!=2 else 1.
    def set_salt_effort(self,day,x,c):
        # Keep the v0.5 installed physical nameplate/seasonal evaporation.
        # Paid extraction/production naturally resumes when buyers clear finite
        # inventory, provided the pond, source, machine and own wage cash permit.
        # Short-term demand throttling failed winter salt coverage in pilot tests.
        x.crystal_effort=1.;x.pump_effort=1.
    def daily(self,day):
        r=super().daily(day)
        per=[]
        for x in self.chain:
            o=x.order;pre=x.c.name;st=x.stocks()
            v=dict(OrdersFunded=o.funded,OrdersPaid=o.paid,OrdersRefunded=o.refunded,OrderedKg=o.ordered,DeliveredKg=o.delivered,CancelledKg=o.cancelled,OrderEscrow=sum(i.held for i in o.live.values()),OpenOrderKg=sum(i.remaining for i in o.live.values()),OrdersPlaced=len(o.rows),DirectFreshKg=x.metrics['DirectFreshKg'],CureContractKg=x.metrics['CureContractKg'])
            per.append(v)
            r.update({pre+k:n for k,n in v.items()})
            r.update({pre+k:x.m[k] for k in ('FreshMissStock','FreshMissCash','CuredMissStock','CuredMissCash','FreshExpired','CuredExpired','FreshToCure','SaltToCure','CureWaste')})
            r.update({pre+k:st[k] for k in ('FreshShop','CureWIP','CureWIPMeat','CureWIPSalt','CuredShop')})
            r[pre+'SlaughterCash']=x.wallets['slaughter'];r[pre+'CurerCash']=x.wallets['curer'];r[pre+'CurerFreshInventory']=x.raw_lots.kg
            r[pre+'SlaughterReason']=x.last_plant_reason
        r.update({k:fsum(v[k] for v in per) for k in per[0]})
        return r
    def summary(self):
        s=super().summary();s['policy']='v0.6 funded forward orders, physical delivery, no producer subsidy'
        s['cities06']=[dict(city=x.c.name,orders=len(x.order.rows),order_escrow_opening=0.,order_escrow_closing=sum(o.held for o in x.order.live.values()),curer_owned_fresh=x.raw_lots.kg,weights_and_cash=dict(x.metrics),daily_decisions=dict(x.reasons),last_slaughter_day=x.last_slaughter,closing_plan=x.last_plan) for x in self.chain];return s
    def write_orders(self,out):
        from contracts06 import Order
        with (out/'orders.csv').open('w',newline='') as f:
            w=csv.DictWriter(f,list(Order.__dataclass_fields__));w.writeheader()
            for x in self.chain:
                for o in x.order.rows:w.writerow(asdict(o))
        with (out/'order_events.csv').open('w',newline='') as f:
            w=csv.writer(f);w.writerow(['city','id','day','event','kg','cash','reason'])
            for x in self.chain:
                for row in x.order.events:w.writerow([x.c.name,*row])
