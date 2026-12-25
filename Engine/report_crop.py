"""Create a compact English machine-readable summary from stress_grain.py outputs."""
import csv,json,sys
from pathlib import Path
base=Path(sys.argv[1] if len(sys.argv)>1 else 'results_crop')
rows=[]
for folder in sorted(x for x in base.iterdir() if (x/'crop-stress.json').exists()):
    s=json.loads((folder/'crop-stress.json').read_text());full=json.loads((folder/'summary.json').read_text())
    ann=list(csv.DictReader((folder/'annual.csv').open())); d=full['final']; total=lambda k:sum(float(r[k]) for r in ann)
    prev=ann[:]
    cities=s['cities']
    rows.append(dict(case=folder.name,days=full['days'],preplanted_buffer_days=75 if folder.name.startswith('p75') else 0,
                     years_with_half_yield=s['drought_years'],initial_physical=full['initial_physical_kg'],initial_cash=full['initial_cash'],
                     unmet_kg=d['Unmet'],physical_unmet_kg=d['UnmetPhysical'],cash_unmet_kg=d['UnmetCash'],
                     support_coins=d['Subsidy'],closing_total_wheat=d['Physical'],harvest_kg=d['Harvest'],seed_used_kg=d['SeedUsed'],
                     cumulative_sown_hectare_years=d['SeedUsed']/150, harvested_loss=d['Loss'], closing_seed=sum(float(r['Seed']) for r in ann[-3:]),
                     closing_store=d['StoreStock'],closing_farm=sum(float(r['FarmStock']) for r in ann[-3:]),
                     crops_y4_to_y7=[sum(c['harvest4_7'][i] for c in cities.values()) for i in range(4)],
                     store_intake_summer_winter_kg_day=[sum(c['seasons'][k][0] for c in cities.values()) for k in ('70.0','27.5')],
                     store_release_summer_winter_kg_day=[sum(c['seasons'][k][1] for c in cities.values()) for k in ('70.0','27.5')],
                     shortage_city_days=sum(c['shortage_days'] for c in cities.values()),cost_basis_checked=s['cost_basis_checked'],
                     max_cash_error=full['max_cash_error'],max_grain_error=s['grainerr']))
(base/'summary-crop-comparison.json').write_text(json.dumps(rows,indent=2))
for r in rows:print(r['case'],round(r['unmet_kg']/1000,2),round(r['support_coins']),round(r['harvest_kg']/1000,1),
                       round(r['seed_used_kg']/1000,1),round(r['closing_total_wheat']/1000,1),r['shortage_city_days'])
