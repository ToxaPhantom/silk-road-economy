#!/bin/sh
set -eu
cd "$(dirname "$0")"
python3 simulation.py --scenario v06_normal --days 3650 --seed 17 --merchants-per-city 10 --city-count 3 --out results06/normal
