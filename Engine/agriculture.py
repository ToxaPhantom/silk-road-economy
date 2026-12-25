"""Mature wheat producer, with physical stores and a 365-day crop cycle.

One unit is one kg of unmilled wheat; only the simulation moves money.
The crop is sown on day 59 (1 March), harvested on day 181 (1 July).
Production, seed use and postharvest loss are explicit mass ledger flows.
"""
from math import isfinite

YEAR = 365
SOW = 59
HARVEST = 181
YIELD_KG_HA = 600.0
SEED_KG_HA = 150.0
POSTHARVEST_LOSS = 0.10
RESERVE_DAYS = 365.0 / 4.0
EPS = 1e-7


def season_weight(day):
    """Modulates *release*, never creates inventory; Gregorian non-leap seasons."""
    n = day % YEAR
    if n < 59 or n >= 334:
        return 27.5
    if 151 <= n < 243:
        return 70.0
    return 47.5


WEIGHTS = tuple(season_weight(i) for i in range(YEAR))
YEAR_WEIGHT = sum(WEIGHTS)
TO_HARVEST_WEIGHT = tuple(sum(WEIGHTS[(i + j) % YEAR] for j in range((HARVEST - i) % YEAR or YEAR)) for i in range(YEAR))


def _qty(x, label):
    if not isfinite(x) or x < 0:
        raise ValueError(label)
    return float(x)


class Farm:
    """Warehouse, protected seed, sowing and one adjustable commercial reserve.

    Opening endowment assumes an established district on 1 January, NOT a
    new harvest and NOT a grant received each year. Sales are capped separately
    by actual available stocks and an adaptive per-day supply flow. Reserve
    is a target WITHIN the warehouse, not an annual physical sink.
    """
    def __init__(self, annual_gross_kg, daily_demand, *, seasonal=False):
        self.seasonal = seasonal
        self.annual_gross_kg = _qty(annual_gross_kg, 'annual gross kg')
        self.daily_demand = _qty(daily_demand, 'daily demand')
        self.land_ha = self.annual_gross_kg / YIELD_KG_HA
        self.seed_target_kg = SEED_KG_HA * self.land_ha
        self.seed_kg = self.seed_target_kg
        self.reserve_target_kg = self.daily_demand * RESERVE_DAYS
        self._annual_saleable = max(0., self.annual_gross_kg * (1 - POSTHARVEST_LOSS) - self.seed_target_kg)
        # Operating carry-in covers 1 Jan until the day before the July crop.
        self.warehouse_kg = self.reserve_target_kg + self._annual_saleable * TO_HARVEST_WEIGHT[0] / YEAR_WEIGHT
        self.harvest_kg = self.seed_used_kg = self.loss_kg = self.sold_kg = 0.0
        self.last_harvest_kg = 0.0
        self.expected_sales_daily = self._annual_saleable / YEAR
        self.last_area_plan = None
        self.cumulative_sown_ha = self.last_sown_ha = 0.0
        self._area_fraction = 1.0
        self.sown_ha = 0.0
        self.initial_kg = self.total_kg
        self._day = -1
        self._sales_today = self._offer_left = 0.0

    @property
    def total_kg(self):
        return self.warehouse_kg + self.seed_kg

    @property
    def reserve_kg(self):
        return min(self.reserve_target_kg, self.warehouse_kg)

    @property
    def free_kg(self):
        return max(0., self.warehouse_kg - self.reserve_target_kg)

    def recommend_area(self, trailing_sales_daily, estimated_daily_demand, *,
                       external_stocks_kg=0., min_fraction=.15):
        """Sowing-day decision; kg east/west exports are already in realised sales.
        Estimated demand excludes transitory imports. Do not count another
        merchant's stock unless it is committed for this town. No weather oracle.
        """
        sales = _qty(trailing_sales_daily, 'trailing sales/day')
        domestic = _qty(estimated_daily_demand, 'estimated local demand/day')
        commitment = _qty(external_stocks_kg, 'committed stock')
        low = _qty(min_fraction, 'minimum fraction')
        if low > 1.: raise ValueError('minimum fraction > 1')
        # Do not infer absence of hunger from low throughput. Retain observed
        # export outlets in a surplus region, but not imaginary future demand.
        self.expected_sales_daily = max(sales, domestic)
        full_output = self.annual_gross_kg*(1.-POSTHARVEST_LOSS)-self.seed_target_kg
        demand_horizon = self.expected_sales_daily * (HARVEST-SOW+YEAR)
        seed_deficit = max(0.,self.seed_target_kg-self.seed_kg)
        need = demand_horizon + self.reserve_target_kg + seed_deficit - self.warehouse_kg - commitment
        fraction = min(1., max(low, need/full_output)) if full_output else 0.
        self.last_area_plan = dict(daily_sales_forecast=self.expected_sales_daily,
                                   net_required_kg=need, fraction=fraction)
        return fraction

    def plan_area(self, fraction):
        """Plan the next spring sowing as a fraction of available land; one crop only."""
        value = _qty(fraction, 'area fraction')
        if value > 1:
            raise ValueError('Area fraction must not exceed 1')
        if self._day >= 0 and SOW <= self._day % YEAR < HARVEST:
            raise ValueError('Cannot change a standing crop')
        self._area_fraction = value

    def step(self, day, yield_factor=1.0):
        """Must be called once per consecutive civil day, starting at day 0."""
        if day == self._day and day >= 0:
            return
        if day != self._day + 1 or day < 0 or int(day) != day:
            raise ValueError('Farm.step: nonconsecutive day')
        f = _qty(yield_factor, 'yield factor')
        self._day = day
        self._sales_today = self._offer_left = 0.
        n = day % YEAR
        if n == SOW:
            s = min(self.seed_target_kg * self._area_fraction, self.seed_kg)
            self._area_fraction = 1.0
            self.seed_kg -= s
            self.seed_used_kg += s
            self.sown_ha = self.last_sown_ha = s / SEED_KG_HA
            self.cumulative_sown_ha += self.sown_ha
        elif n == HARVEST:
            gross = self.sown_ha * YIELD_KG_HA * f
            waste = gross * POSTHARVEST_LOSS
            net = gross - waste
            self.last_harvest_kg = gross
            self.harvest_kg += gross
            self.loss_kg += waste
            self.warehouse_kg += net
            # Top up next spring's seed from physically stored grain, once.
            fill = min(self.warehouse_kg, max(0., self.seed_target_kg - self.seed_kg))
            self.warehouse_kg -= fill
            self.seed_kg += fill
            self.sown_ha = 0.
            self._annual_saleable = max(0., net - fill)

    def offer(self, day, market_kg, demand_kg):
        """Sale quotation (kg) from producer; no movement until sell().
        Warehouse scarcity versus remaining season, sales stock coverage and
        transport capacity determine producer's willingness to sell today.
        """
        if day != self._day or day < 0:
            raise ValueError('Step farm before requesting its offer')
        market = _qty(market_kg, 'market kg')
        demand = _qty(demand_kg, 'demand kg/day')
        if demand == 0.0:
            self._offer_left = 0.
            return 0.
        coverage = market / demand
        if self.seasonal:
            weight = WEIGHTS[day%YEAR]*YEAR/YEAR_WEIGHT
            # Relative seasonal release, NOT guaranteed marketed quantity.
            # Target public shelves in days of local consumption while keeping
            # producer warehouse separate from price formation. Merchants still
            # obtain their own stock and pay for it.
            target_days = 2.75 + 0.85*(weight-1.)
            # Seasonal plan is soft; scarcity draws carry-over forward even in
            # winter; if no buyer, the quote expires and no grain is destroyed.
            net_at_capacity = self.annual_gross_kg*(1.-POSTHARVEST_LOSS)-self.seed_target_kg
            rate = min(self.expected_sales_daily, net_at_capacity/YEAR)
            expected = min(self.free_kg * WEIGHTS[day%YEAR] / TO_HARVEST_WEIGHT[day%YEAR],
                           rate*weight)
            correction = .48*demand*(target_days-coverage)
            distress = max(0., min(1.,(2.-coverage)/1.5))
            flow = max(0.,expected+correction)
            emergency = min(demand*.9, self.reserve_kg)*distress
            capacity = max(rate*1.85,1.2*demand)
            available = self.free_kg + min(self.reserve_kg,emergency)
            self._offer_left = min(available,max(0.,min(capacity,flow+emergency)-self._sales_today))
            return self._offer_left
        # Release safety stocks only at genuine local scarcity (<1.5 days).
        distress = max(0., min(1., (1.5 - coverage) / 1.5))
        free = max(0., self.warehouse_kg - self.reserve_target_kg)
        reserve = min(self.reserve_target_kg, self.warehouse_kg)
        available = free + reserve * distress
        n = day % YEAR
        fair = free * WEIGHTS[n] / TO_HARVEST_WEIGHT[n]
        planned = self._annual_saleable * WEIGHTS[n] / YEAR_WEIGHT
        # A full market damps sales; it doesn't consume inventory. A tight one
        # raises sale willingness, but not enough to dump the year's harvest.
        multiplier = min(1.75, max(0., (4.0 - coverage) / 2.0))
        if coverage > 2.:
            # Preserve the usual release rate at ordinary 2-3 day stock;
            # smoothly withdraw from the market as it nears 5 days of stock.
            multiplier = max(0., (5. - coverage) / 3.)
        capacity_floor = 0.70 * demand
        cap = max(capacity_floor, 1.60 * self._annual_saleable / YEAR)
        # Even after a failed harvest, free carry-over from previous years
        # remains saleable, but only if it actually exists.
        ordinary = min(fair, 1.5 * max(planned, capacity_floor * WEIGHTS[n] * YEAR / YEAR_WEIGHT)) * multiplier
        emergency = min(reserve, 0.5 * demand) * distress
        self._offer_left = min(available, max(0., min(cap, ordinary + emergency) - self._sales_today))
        return self._offer_left

    def warehouse_quote(self, day, requested, consumer_short=False):
        """Separate physical dispatch quote for a funded wholesale buyer.
        Not a sale: ownership/cash change only when the funded order is matched.
        commercial and retail quotes must be used as alternative channels.
        """
        if day != self._day or day < 0:
            raise ValueError('Step farm before warehouse purchase')
        requested = _qty(requested, 'warehouse requested kg')
        # About three normal dispatch days may be moved in one aggregation day.
        freight = 3.*max(self.daily_demand,self.expected_sales_daily)
        unlocked = min(self.reserve_kg, self.daily_demand*.8) if consumer_short else 0.
        self._offer_left = min(requested, self.free_kg+unlocked,
                               max(0.,freight-self._sales_today))
        return self._offer_left

    def sell(self, kg):
        """Confirm all or part of most recent quote; sum is never a mass sink."""
        q = _qty(kg, 'farm sale kg')
        if q > self._offer_left + EPS or q > self.warehouse_kg + EPS:
            raise ValueError('Farm sale exceeds offered/available stock')
        q = min(q, self._offer_left, self.warehouse_kg)
        self.warehouse_kg -= q
        self._offer_left -= q
        self._sales_today += q
        self.sold_kg += q
        return q
