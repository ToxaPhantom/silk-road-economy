"""Silk Road market lab: stateless, finite-stock marginal quotes.

Unit: kg, coins, days. A buyer removes goods from the market shelf, so
buy_cost includes the ask spread; a seller delivers goods to the shelf and
receives sell_revenue net of bid spread. Quantities can be fractional kg.
No price function posts inventory or cash. The owner of the transaction
must transfer both atomically. The warehouse/seed and unarrived cargo
never count as shelf stock.
"""
from math import exp, expm1, isfinite

K = 0.20
SPREAD = 0.02
LOW_Z = -2.0    # days of stock relative to target
HIGH_Z = 3.0
FLOOR = 0.40    # fraction of multiplier at high-z junction
EXTRA = 0.60    # max extra multiplier relative to low-z junction


def _check(stock, demand, base_price, target_days):
    if not (isfinite(stock) and stock >= 0.0 and
            isfinite(demand) and demand > 0.0 and
            isfinite(base_price) and base_price > 0.0 and
            isfinite(target_days) and target_days >= 0.0):
        raise ValueError("stock, target days must be finite/nonnegative; demand, base price finite/positive")


def _nonneg(*values):
    if not all(isfinite(x) and x >= 0.0 for x in values):
        raise ValueError("quantity, stock and cash must be nonnegative and finite")


def _mult(z):
    """Marginal price multiplier, C1 at both junctions, bounded tails."""
    if z < LOW_Z:
        return exp(-K*LOW_Z) * (1.0 - EXTRA*expm1(K*(z-LOW_Z)/EXTRA))
    if z > HIGH_Z:
        return exp(-K*HIGH_Z) * (FLOOR + (1.0-FLOOR)*exp(-K*(z-HIGH_Z)/(1.0-FLOOR)))
    return exp(-K*z)


def price(stock, demand, base_price=1.0, target_days=3.0):
    """Marginal midprice in coins/kg (not a whole-lot quote)."""
    _check(stock, demand, base_price, target_days)
    return base_price*_mult(stock/demand - target_days)


def _area(stock0, qty, demand, target_days):
    """Exact integral along ascending stock interval, using local widths.
    Splitting a bulk order yields the same sum up to floating-point error.
    """
    if qty == 0:
        return 0.0
    z = stock0/demand - target_days
    remain = qty/demand
    total = 0.0
    if z < LOW_Z:
        h = min(remain, LOW_Z-z)
        # Difference of scarcity exponentials, anchored at higher endpoint
        # to keep both exponential inputs nonpositive.
        scale = EXTRA/K
        total += exp(-K*LOW_Z)*((1.0+EXTRA)*h +
            EXTRA*scale*exp((z+h-LOW_Z)/scale)*expm1(-h/scale))
        remain -= h
        z += h
    if remain > 0.0 and z < HIGH_Z:
        h = min(remain, HIGH_Z-z)
        total += exp(-K*z) * -expm1(-K*h)/K
        remain -= h
        z += h
    if remain > 0.0:
        scale = (1.0-FLOOR)/K
        total += exp(-K*HIGH_Z) * (FLOOR*remain + (1.0-FLOOR)*scale*
            exp(-(z-HIGH_Z)/scale)*-expm1(-remain/scale))
    return demand*total


def buy_cost(stock, demand, qty, base_price=1.0, target_days=3.0):
    _check(stock, demand, base_price, target_days)
    _nonneg(qty)
    if qty > stock:
        raise ValueError("cannot buy more than shelf stock")
    return (1.0+SPREAD)*base_price*_area(stock-qty, qty, demand, target_days)


def sell_revenue(stock, demand, qty, base_price=1.0, target_days=3.0):
    _check(stock, demand, base_price, target_days)
    _nonneg(qty)
    return (1.0-SPREAD)*base_price*_area(stock, qty, demand, target_days)


def _affordable(cap, cash, quote):
    if cash == 0 or cap == 0:
        return 0.0
    if quote(cap) <= cash:
        return cap
    lo, hi = 0.0, cap
    for _ in range(48):
        q = (lo+hi)/2.0
        if quote(q) <= cash:
            lo = q
        else:
            hi = q
    return lo


def max_buy_qty(stock, demand, requested, buyer_cash, base_price=1.0, target_days=3.0):
    """Affordable kg, never exceeding shelf stock or requested kg."""
    _check(stock,demand,base_price,target_days)
    _nonneg(requested,buyer_cash)
    factor = (1.0+SPREAD)*base_price
    return _affordable(min(stock,requested), buyer_cash,
                       lambda q: factor*_area(stock-q,q,demand,target_days))


def max_sell_qty(stock, demand, requested, seller_stock, buyer_cash, base_price=1.0, target_days=3.0):
    """Deliverable kg, never exceeding seller stock or market's cash."""
    _check(stock,demand,base_price,target_days)
    _nonneg(requested,seller_stock,buyer_cash)
    factor = (1.0-SPREAD)*base_price
    return _affordable(min(requested,seller_stock), buyer_cash,
                       lambda q: factor*_area(stock,q,demand,target_days))


def self_test():
    from math import isclose
    from random import Random
    rng=Random(20261223)
    cases=0
    for d, target in [(493.0,3.0),(1.0,8.0),(1000.0,0.75)]:
        for i in range(100):
            stock,qty=d*rng.uniform(0.01,30),d*rng.uniform(0.01,12)
            qty=min(qty,stock)
            split=qty*rng.random()
            one=buy_cost(stock,d,qty,1,target)
            two=buy_cost(stock,d,split,1,target)+buy_cost(stock-split,d,qty-split,1,target)
            # Use stock-qty-based interval for round-trip checks.
            rev=sell_revenue(stock-qty,d,qty,1,target)
            rev2=sell_revenue(stock-qty,d,split,1,target)+sell_revenue(stock-qty+split,d,qty-split,1,target)
            assert isclose(one,two,rel_tol=1e-11,abs_tol=1e-10)
            assert isclose(rev,rev2,rel_tol=1e-11,abs_tol=1e-10)
            assert isclose(one/(1+SPREAD),rev/(1-SPREAD),rel_tol=1e-12)
            assert rev < one
            assert price(stock,d,1,target)<=price(stock-qty,d,1,target)+1e-13
            cases+=1
    for side in ["buy","sell"]:
        cap,cash=350.0,100.0
        if side=="buy":
            q=max_buy_qty(1250.0,493,cap,cash)
            assert 0<q<cap and isclose(buy_cost(1250,493,q),cash,abs_tol=1e-10)
        else:
            q=max_sell_qty(1250.0,493,cap,cap,cash)
            assert 0<q<cap and isclose(sell_revenue(1250,493,q),cash,abs_tol=1e-10)
    assert max_buy_qty(10,493,350,10000)==10
    assert max_sell_qty(10,493,350,30,10000)==30
    assert max_buy_qty(1250,493,350,0)==0
    assert max_sell_qty(1250,493,350,350,0)==0
    for fn in (lambda:buy_cost(10,493,11),lambda:price(-1,493),lambda:buy_cost(10,0,1)):
        try: fn()
        except ValueError: pass
        else: raise AssertionError("invalid input accepted")
    return cases


if __name__=="__main__":
    print("randomized partition/roundtrip cases:",self_test())
    d=493.0
    for stock in (1250.0,5*d,10*d):
        for q in (1,300,350,400):
            pct=100*(price(stock-q,d)/price(stock,d)-1)
            missing=max(0,2*d-(stock-q))
            print(f"stock={stock:g} buy={q} marginal_change={pct:.4f}% short_kg={missing:g} total={buy_cost(stock,d,q):.6f}")

