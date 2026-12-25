"""Standalone audit for the seasonal store. One process per scenario; no edits to engine.
python stress_grain.py --engine /path/to/v03control --drought-years 1 --out results/crop1
"""
import argparse,csv,json,sys,hashlib
from pathlib import Path
a=argparse.ArgumentParser()
a.add_argument('--engine',default='.');a.add_argument('--drought-years',type=int,choices=(0,1,2),default=1)
a.add_argument('--buffer-days',type=int,default=0)
a.add_argument('--no-support',action='store_true');a.add_argument('--scenario',default=None)
a.add_argument('--out',required=True)
args=a.parse_args();sys.path.insert(0,str(Path(args.engine).resolve()))
import simulation as sim
from agriculture import HARVEST,WEIGHTS
root=Path(args.out);root.mkdir(parents=True,exist_ok=True)
farms=[];stores=[]
RawFarm=sim.Farm;RawStore=sim.Store;RawLocal=sim.LocalEconomy
trace=open(root/'stress-daily.csv','w',newline='');writer=None
class Farm(RawFarm):
    def __init__(self,*a,**k):
        super().__init__(*a,**k);self.audit_id=len(farms);farms.append(self)
    def recommend_area(self,trailing_sales_daily,estimated_daily_demand,**kw):
        ordinary=super().recommend_area(trailing_sales_daily,estimated_daily_demand,**kw)
        if not args.buffer_days or not self.annual_gross_kg: return ordinary
        # One OFF-LEDGER numeric target only; real supply appears only at harvest.
        # Retain available stocks above the usual emergency reserve as free grain.
        target=self.last_area_plan['net_required_kg']+args.buffer_days*self.daily_demand
        frac=min(1.,max(kw.get('min_fraction',.15),target/(.65*self.annual_gross_kg)))
        return frac
    def step(self,day,yield_factor=1.):
        severe=(self.audit_id in (0,1) and 4<=day//365<4+args.drought_years)
        super().step(day,0.50 if severe else yield_factor)
class Store(RawStore):
    def __init__(self,*a,**k):
        super().__init__(*a,**k);stores.append(self)
class Local(RawLocal):
    def step(self,day):
        global writer
        c=self.c;f=farms[c.id];w=stores[c.id]
        prev=(self.unmet_kg,self.unmet_cash_kg,self.unmet_physical_kg)
        super().step(day)
        if abs(w.cost+w.release_receipts-w.intake_spend-w.pnl)>1e-5 or abs(w.intake_kg-w.release_kg-w.total_kg)>1e-5:raise AssertionError('commercial ledger')
        row=dict(day=day,town=c.name,reserve=f.reserve_kg,free=f.free_kg,seed=f.seed_kg,sown=f.last_sown_ha,
                 harvest=f.last_harvest_kg if day%365==HARVEST else 0,
                 farm_sold=f.sold_kg,store=w.total_kg,intake=w.intake_kg,released=w.release_kg,
                 basis=w.cost,profit=w.pnl,retail=c.stock,miss=self.unmet_kg-prev[0],cash_miss=self.unmet_cash_kg-prev[1],physical_miss=self.unmet_physical_kg-prev[2])
        if writer is None:writer=csv.DictWriter(trace,fieldnames=row);writer.writeheader()
        writer.writerow(row)
sim.Farm,sim.LocalEconomy,sim.Store=Farm,Local,Store
scenario=(args.scenario or ('control' if 'control' in sim.SCENARIOS else 'textile_storage_floor'))+('_no_support' if args.no_support else '')
report=sim.run(scenario,3650,str(root));trace.close()
r=list(csv.DictReader((root/'stress-daily.csv').open()))
b={}; date=4*365+HARVEST
for name in sorted(set(s['town'] for s in r)):
 rr=[x for x in r if x['town']==name];window=rr[date:date+365*(max(1,args.drought_years)+1)]
 def fmt(x): return round(x,3) if x is not None else None
 season={}
 for key in [70.,47.5,27.5]:
  days=[i for i in range(365,len(rr)) if WEIGHTS[i%365]==key];season[str(key)]=[fmt(sum(float(rr[i][v])-float(rr[i-1][v]) for i in days)/len(days)) for v in ['intake','released']]
 def recovery():
  # First interval of 30 consecutive days with no more than 1 gram unmet/day,
  # beginning after the LAST disrupted harvest and following a material shortage.
  last=date+(max(1,args.drought_years)-1)*365
  first=next((i for i in range(last,len(rr)) if float(rr[i]['miss'])>.001),None)
  if first is None:return None
  for i in range(first+1,len(rr)-29):
   if all(float(rr[j]['miss'])<=.001 for j in range(i,i+30)):return i
  return None
 b[name]=dict(seasons=season,harvest4_7=[float(rr[(y-1)*365+HARVEST]['harvest']) for y in [4,5,6,7]],
  reserve_start=fmt(float(rr[date-1]['reserve'])),reserve_low=fmt(min(float(t['reserve']) for t in window)),store_low=fmt(min(float(t['store']) for t in window)),
  farm_free_low=fmt(min(float(t['free']) for t in window)),shortage_days=sum(float(t['miss'])>.001 for t in rr),
  stress_window_shortage_days=sum(float(t['miss'])>.001 for t in window),stress_window_unmet=fmt(sum(float(t['miss']) for t in window)),first_recovered30_day=recovery())
out=dict(scenario=scenario,drought_years=args.drought_years,subsidy=report['final']['Subsidy'],unmet=report['final']['Unmet'],
    physical=report['final']['UnmetPhysical'],cash=report['final']['UnmetCash'],cost_basis_checked=True,grainerr=report['max_grain_error'],cities=b)
(root/'crop-stress.json').write_text(json.dumps(out,indent=2))
print(args.out,out['subsidy'],out['unmet'])
