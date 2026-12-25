"""Generate a concise report from actual output only, never from supplied constants."""
from pathlib import Path
import csv,json,sys
root=Path(sys.argv[1]) if len(sys.argv)>1 else Path('results')
out=[]
def n(x,p=1):return f'{x:,.{p}f}'.replace(',',' ').replace('.',',')
def pc(a,b):return n(100*a/(a+b),2) if a+b>1e-8 else '—'
L=['# Silk Road v0.4: эксперименты за 10 лет','', 'Обеспеченность рассчитана по реально использованным товарам против потребности. Солёное сырьё и съедобная соль выражены в кг сухого солевого эквивалента. Цифры — для сценариев в лаборатории, не исторические оценки.','','| Сценарий | Хлеб, % | Ткань, % | Соль, % | Доплаты на хлеб, монет | Ввоз зерна / ткани / соли, т |','|---|---:|---:|---:|---:|---:|']
for f in sorted(root.glob('*/summary.json')):
 d=json.loads(f.read_text());s=d['scenario'];v=d['final']
 if d['days']!=3650 or s!=f.parent.name:continue
 out.append((s,d))
 L.append('| '+' | '.join((s,pc(v['Eaten'],v['Unmet']),pc(v['ClothEaten'],v['ClothUnmet']),pc(v['SaltConsumed'],v['SaltUnmet']),n(v['Subsidy'],0),' / '.join(n(v[k]/1000) for k in ('Delivered','ClothDelivered','SaltDelivered'))))+' |')
L+=['',f'Сценариев с завершёнными 3650 сутками: {len(out)}. Начальные деньги по сценариям: '+', '.join(n(k,2) for k in sorted(set(round(d['initial_cash'],6) for _,d in out)))+'. В варианте cash часть исходного оборотного капитала намеренно меньше, в варианте cash_freeze начальная сумма обычная.','', '### Внешние продажи и закупки (касса каждой городской биржи)','', '| Сценарий | Город | Зерно, монет | Ткань, монет | Соль, монет | Использовано соли, т |','|---|---|---:|---:|---:|---:|']
for s,d in out:
 if s not in ('salt','salt_no_support','salt_mixed_no_support','salt_local_only_no_support'):continue
 rows=list(csv.DictReader(open(root/s/'annual.csv')))
 for name in ('Samarkand','Bukhara','Tashkent'):
  a=[r for r in rows if r['City']==name]
  net=lambda g:sum(float(x[g+'ExportReceipts'])-float(x[g+'ImportPayments']) for x in a)
  L.append('| '+' | '.join([s,name]+[n(net(g),0) for g in ('','Cloth','Salt')]+[n(sum(float(x['SaltConsumed']) for x in a)/1000)])+' |')
L+=['','### Профиль засухи','', '| Сценарий | Год | Собрано зерна, т | Не хватило хлеба, т | Доплаты на хлеб, монет |','|---|---:|---:|---:|---:|']
for s,d in out:
 if s not in ('salt','control_drought','salt_drought','salt_drought_no_support','salt_two_droughts_no_support','salt_buffer_drought','salt_buffer_drought_no_support'):continue
 rows=list(csv.DictReader(open(root/s/'annual.csv')))
 for yr in (4,5,6,7):
  a=[r for r in rows if int(r['Year'])==yr]
  L.append('| '+' | '.join([s,str(yr),n(sum(float(x['Harvest']) for x in a)/1000),n(sum(float(x['Unmet']) for x in a)/1000),n(sum(float(x['Subsidy']) for x in a),0)])+' |')
L+=['','### Проверка соли в производстве хлеба','', '| Режим | Куплена пекарней, т | Куплена напрямую, т | Не хватило пекарне, т соли | Несолёный хлеб, т зернового эквивалента |','|---|---:|---:|---:|---:|']
for name,d in out:
 if name.startswith('salt_bakery'):
  a=d['final'];L.append('| '+' | '.join([name]+[n(v/1000) for v in (a['BakerySaltUsed'],a['HouseholdSaltUsed'],a['BakerySaltDesired']-a['BakerySaltUsed'],a['UnsaltedBread'])])+' |')
print('\n'.join(L))
