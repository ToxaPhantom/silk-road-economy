"""Funded local orders: the buyer owns cash in segregated custody until physical receipt
or cancellation. No borrowing against the deposit. Single price for the order; FEFO.
"""
from dataclasses import dataclass,asdict
from math import isfinite

EPS=1e-8
@dataclass
class Order:
    id:int;city:str;buyer:str;placed:int;deadline:int;ordered_kg:float;unit:float;funded:float
    delivered_kg:float=0.;paid:float=0.;refunded:float=0.;cancelled_kg:float=0.
    status:str='open';closed:int=-1;reason:str='';last_event_day:int=-1
    @property
    def held(self):return self.funded-self.paid-self.refunded if self.status=='open' else 0.
    @property
    def remaining(self):return self.ordered_kg-self.delivered_kg-self.cancelled_kg if self.status=='open' else 0.

class OrderBook:
    def __init__(self,city,get_cash,set_cash):
        self.city=city;self.get_cash=get_cash;self.set_cash=set_cash;self.rows=[];self.live={};self.events=[];self.latest={}
        self.funded=self.paid=self.refunded=self.ordered=self.delivered=self.cancelled=self.held=0.
    def place(self,buyer,day,deadline,q,unit):
        if buyer not in ('retailer','curer') or type(day)!=int or day<0 or type(deadline)!=int or deadline<=day or not all(isfinite(v) and v>0 for v in (q,unit)):raise ValueError('invalid order')
        if buyer in self.live or day<self.latest.get(buyer,-1):raise ValueError('overlapping or retroactive order')
        cash=self.get_cash(buyer);paid=q*unit
        if not isfinite(paid) or paid<=0. or not isfinite(cash) or cash<=0. or paid>cash*(1.+3e-16):raise ValueError('insufficient buyer cash')
        paid=min(cash,paid) # division/multiplication round-off, never debit more than available
        self.latest[buyer]=day
        o=Order(len(self.rows)+1,self.city,buyer,day,deadline,q,unit,paid)
        self.set_cash(buyer,cash-paid);self.rows.append(o);self.live[buyer]=o
        self.funded+=paid;self.held+=paid;self.ordered+=q;self.events.append((o.id,day,'fund',q,paid,''))
        return o
    def cancel(self,o,day,reason='cancelled'):
        if self.live.get(o.buyer) is not o or type(day)!=int or day<max(o.placed,o.last_event_day):raise ValueError('not active')
        q=o.remaining;v=o.held
        self.set_cash(o.buyer,self.get_cash(o.buyer)+v);self.held-=v;self.refunded+=v;self.cancelled+=q
        o.refunded+=v;o.cancelled_kg+=q;o.status='partially_filled' if o.delivered_kg else 'cancelled';o.reason=reason;o.closed=day
        self.latest[o.buyer]=o.last_event_day=day;del self.live[o.buyer];self.events.append((o.id,day,'refund',q,v,reason))
    def deliver(self,o,day,q,stock,accept,pay_supplier):
        if type(day)!=int or self.live.get(o.buyer) is not o or day<o.last_event_day or not(o.placed<day<o.deadline) or not isfinite(q) or q<=0 or q>o.remaining+1e-10:raise ValueError('invalid delivery')
        q=min(q,o.remaining)
        if q>stock.kg:raise ValueError('short stock')
        lots=stock.peek(q)
        if any(e<=day for e,z in lots):raise ValueError('expired lot')
        # All validation before mutation. Callbacks are the internal no-fail inventory/cash postings.
        full=(q==o.remaining)
        stock.take(q);accept(lots);v=o.held if full else o.unit*q
        pay_supplier(v);o.delivered_kg+=q;o.paid+=v;self.held-=v;self.paid+=v;self.delivered+=q
        self.latest[o.buyer]=o.last_event_day=day;self.events.append((o.id,day,'delivery',q,v,''))
        if full:
            o.status='filled';o.closed=day;del self.live[o.buyer]
    def check(self):
        open=sum(o.held for o in self.live.values());rem=sum(o.remaining for o in self.live.values())
        if abs(self.funded-self.paid-self.refunded-open)>1e-5 or abs(self.held-open)>1e-6 or abs(self.ordered-self.delivered-self.cancelled-rem)>1e-6:raise AssertionError('order balance')
