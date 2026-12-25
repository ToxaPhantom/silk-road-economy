"""Pure marginal/whole-lot quotes. Only live catalog books can be opened."""
from dataclasses import dataclass
import json
from pathlib import Path
import market, cloth_market
SPREAD=market.SPREAD
@dataclass(frozen=True)
class QuoteBook:
    BASE_PRICE:float
    TARGET_DAYS:float
    DAYS_PER_RESPONSE_UNIT:float
    SPREAD=market.SPREAD
    def _p(self,demand,base_price,target_days):
        w=self.DAYS_PER_RESPONSE_UNIT
        return demand*w,self.BASE_PRICE if base_price is None else base_price,(self.TARGET_DAYS if target_days is None else target_days)/w
    def price(self,stock,demand,base_price=None,target_days=None):
        d,p,t=self._p(demand,base_price,target_days);return market.price(stock,d,p,t)
    def buy_cost(self,stock,demand,qty,base_price=None,target_days=None):
        d,p,t=self._p(demand,base_price,target_days);return market.buy_cost(stock,d,qty,p,t)
    def sell_revenue(self,stock,demand,qty,base_price=None,target_days=None):
        d,p,t=self._p(demand,base_price,target_days);return market.sell_revenue(stock,d,qty,p,t)
    def max_buy_qty(self,stock,demand,requested,buyer_cash,base_price=None,target_days=None):
        d,p,t=self._p(demand,base_price,target_days);return market.max_buy_qty(stock,d,requested,buyer_cash,p,t)
    def max_sell_qty(self,stock,demand,requested,seller_stock,buyer_cash,base_price=None,target_days=None):
        d,p,t=self._p(demand,base_price,target_days);return market.max_sell_qty(stock,d,requested,seller_stock,buyer_cash,p,t)
CATALOG=json.loads(Path(__file__).with_name('catalog.json').read_text(encoding='utf-8'))
BOOKS={r['id']: QuoteBook(**r['market']) for r in CATALOG if r.get('market')}
# Hay is auxiliary feed, not a 24th catalog item.
BOOKS['hay']=QuoteBook(.055,15.,5.)
def book(good):
    key={'grain':'wheat','cloth':'cotton_cloth'}.get(good,good)
    return BOOKS[key]
