"""Extract independent calendar-year deltas from cumulative production diagnostics."""
import argparse,csv,json,hashlib
from pathlib import Path
FIELDS=('HerdHeads','BreedingCows','BreedingBulls','NonBreedingHeads','Births','Deaths','SlaughterHeads','FreshMade','FreshEaten','FreshToCure','CuredMade','CuredEaten','FreshExpired','FreshTransitExpired','SaltToCure','FreshNeed','CuredNeed','FreshMissStock','FreshMissCash','CuredMissStock','CuredMissCash','Subsidy','Unmet','PastureGrowth','PastureGrazed','HayMade','HayEaten')
LEVEL=set(FIELDS[:4]);CF=('HerdHeads','Births','SlaughterHeads','FreshMade','FreshEaten','CuredMade','CuredEaten','SaltToCure')
def read(root):
    sv=json.loads((root/'summary.json').read_text());cities=[i['city'] for i in sv['cities05']]
    prev={};out=[];cy=[];n=0
    with (root/'daily.csv').open(newline='') as f:
        for row in csv.DictReader(f):
            d=int(row['Day']);n+=1
            if n%365 and n!=sv['days']:continue
            data={k:float(row[k]) for k in FIELDS}
            data.update({c+k:float(row[c+k]) for c in cities for k in CF})
            out.append(dict(scenario=sv['scenario'],year=1+d//365,**{k:(data[k] if k in LEVEL else data[k]-prev.get(k,0.)) for k in FIELDS}))
            for c in cities:cy.append(dict(scenario=sv['scenario'],year=1+d//365,city=c,**{k:(data[c+k] if k=='HerdHeads' else data[c+k]-prev.get(c+k,0.)) for k in CF}))
            prev=data
    return out,cy
def write(dest,rows):
    with dest.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
def main():
    a=argparse.ArgumentParser();a.add_argument('scenarios',type=Path,nargs='+');a.add_argument('--out',type=Path,default=Path('results05/report'));args=a.parse_args();args.out.mkdir(parents=True,exist_ok=True)
    world=[];cities=[]
    for root in args.scenarios:
        w,c=read(root);world.extend(w);cities.extend(c)
    write(args.out/'meat_by_year.csv',world);write(args.out/'meat_by_city_and_year.csv',cities)
if __name__=='__main__':main()
