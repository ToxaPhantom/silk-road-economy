@echo off
cd /d "%~dp0"
where py >nul 2>&1
if %ERRORLEVEL% EQU 0 (
  py -3 simulation.py --scenario v06_normal --days 3650 --seed 17 --merchants-per-city 10 --city-count 3 --out results06\normal
) else (
  python simulation.py --scenario v06_normal --days 3650 --seed 17 --merchants-per-city 10 --city-count 3 --out results06\normal
)
if errorlevel 1 (
  echo Failed; Python 3.10+ required. See error above.
) else (
  echo Finished. See results06\normal\summary.json and CSVs.
)
pause
