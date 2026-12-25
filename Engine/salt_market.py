"""Quotes on refined, dry kg on the retail shelf; brine is not saleable salt."""
from commodity_market import book
_b=book('salt')
BASE_PRICE,TARGET_DAYS,DAYS_PER_RESPONSE_UNIT,SPREAD=_b.BASE_PRICE,_b.TARGET_DAYS,_b.DAYS_PER_RESPONSE_UNIT,_b.SPREAD
price,buy_cost,sell_revenue=_b.price,_b.buy_cost,_b.sell_revenue
max_buy_qty,max_sell_qty=_b.max_buy_qty,_b.max_sell_qty
