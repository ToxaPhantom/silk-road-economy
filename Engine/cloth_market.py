"""Cloth-only quote book. Physical stock and lot quantities are usable cloth kg.
3 kg/person/year is a model assumption, not a historical estimate. A 15-day
retail working stock buffers irregular production and cart arrivals. One
stock-response unit spans 5 days, vs 1 day for wheat; the physical demand
itself is NEVER multiplied in production, consumption or reported coverage.
No trade or income is booked by quotation. Grain market is unmodified.
"""
import market
BASE_PRICE=15.
TARGET_DAYS=15.
DAYS_PER_RESPONSE_UNIT=5.
SPREAD=market.SPREAD
def _params(demand,target_days):
    return demand*DAYS_PER_RESPONSE_UNIT,target_days/DAYS_PER_RESPONSE_UNIT
def price(stock,demand,base_price=BASE_PRICE,target_days=TARGET_DAYS):
    d,t=_params(demand,target_days);return market.price(stock,d,base_price,t)
def buy_cost(stock,demand,qty,base_price=BASE_PRICE,target_days=TARGET_DAYS):
    d,t=_params(demand,target_days);return market.buy_cost(stock,d,qty,base_price,t)
def sell_revenue(stock,demand,qty,base_price=BASE_PRICE,target_days=TARGET_DAYS):
    d,t=_params(demand,target_days);return market.sell_revenue(stock,d,qty,base_price,t)
def max_buy_qty(stock,demand,requested,buyer_cash,base_price=BASE_PRICE,target_days=TARGET_DAYS):
    d,t=_params(demand,target_days);return market.max_buy_qty(stock,d,requested,buyer_cash,base_price,t)
def max_sell_qty(stock,demand,requested,seller_stock,buyer_cash,base_price=BASE_PRICE,target_days=TARGET_DAYS):
    d,t=_params(demand,target_days);return market.max_sell_qty(stock,d,requested,seller_stock,buyer_cash,base_price,t)
