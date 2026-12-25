# Silk Road Economy

An experimental, deterministic economic simulation engine for a future history-inspired trading RPG set along the Silk Road.

The goal is to model an economy in which goods are actually produced, transported, consumed, stored, and paid for. Prices respond to inventories and demand, and a merchant's decisions depend on the cost and expected revenue of real cargo. The simulation runs without a player or graphics.

## Current prototype (v0.6)

- Three connected city economies (Samarkand, Bukhara and Tashkent), with independently funded households, producers and traders.
- Seasonal agriculture, grain milling and bread production; textile, salt and livestock chains.
- Market quotes dependent on inventory and demand; transport with costs, travel times, capacity and spoilage.
- Voluntary orders with escrow, confirmed delivery, partial fulfilment and refunds.
- Explicit external household support, physical and cash balances, seed-controlled runs and CSV/JSON audit output.
- Experimental scenarios for drought, shortages, bankruptcies and route disruption.

This Python prototype is an economic laboratory, not a finished game. Historical assumptions are synthetic and subject to revision. The model does not yet guarantee a self-sustaining economy: shortages, uneven city production and household funding remain open research problems.

## Quick start

Requirements: Python 3.10 or later; no third-party dependencies for the simulation core.

```sh
cd Engine
python simulation.py --scenario v06_normal --days 30 --seed 17 --merchants-per-city 10 --city-count 3 --out results/demo
python -m unittest discover -p "test*.py"
python -m unittest discover -s tests
```

For a ten-year scenario, use `--days 3650`. Run `python simulation.py --help` for available scenario options. Output includes day-by-day and annual market data, a summary, and order and settlement logs for v0.6 scenarios. `run_linux.sh` and `run_windows.cmd` are convenience launchers.

## Future direction

The long-term vision is a historical economic role-playing game in which the player is one participant in a living trade network, rather than the centre of a scripted economy. Planned research includes deeper production chains, storage and seasonal reserves, autonomous merchants, taxes and tolls, trade crises and changing regional conditions. Economic behaviour should be explainable, measurable and reproducible before integration into the game.

The scope of this repository is the simulation core and its tests. The game itself, artwork, interface, narrative and other private project material are not part of this publication.

## Development status

Version 0.6 is a prototype. Contributions and reproducible bug reports are welcome after publication. Include the scenario, seed, Python version, command and a minimal reproduction; please do not include personal data.

Russian overview: [README_RU.md](README_RU.md).

## License

The simulation core is released under the [MIT License](LICENSE).
