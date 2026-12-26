# ThermoRankine

Rankine cycle calculator for water and steam (desktop program for Windows, macOS and Linux).

Part of the **ThermoCalc** family of thermodynamic calculators by Josip Labetic: process calculator, ideal-gas cycles, Rankine and refrigeration. A browser version of this calculator (Rankine calculator) is in the ThermoCalc web app: https://YOUR-APP-NAME.streamlit.app (replace with your address).

## Download

Windows users do not need Python: download `ThermoRankineCalc_v1.2.exe` from the [latest release](../../releases/latest) and run it. The file is not signed, so Windows may show a warning on the first start.

## Features

- Simple Rankine cycle and Rankine cycle with one reheat stage.
- Turbine inlet as superheated steam (temperature) or saturated vapor.
- Condenser given as pressure or as saturation temperature.
- Isentropic efficiencies of the turbine and the pump.
- Optional mass flow: net power, heat input and heat rejected in kW.
- Results: pump, turbine and net work, heat input and rejection, thermal efficiency, back-work ratio, steam rate (kg/kWh).
- State table with p, T, h, s, x and v for every state point.
- Warning when the turbine exit quality is low.
- Diagrams: **T-s**, **h-s (Mollier)** and **p-V**, with the ideal expansion dashed. Save as PNG, JPEG, PDF or SVG.
- Export of all results to CSV.

## Example

Boiler 30 bar, turbine inlet 350 degrees C, condenser 0.75 bar, efficiencies 100 %. The thermal efficiency is about 26 %.

## Run from source

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python ThermoRankineCalc_v1.2.py
```

On macOS and Linux activate with `source .venv/bin/activate`. Tkinter must be available (it is part of the standard Python installer for Windows and macOS).

## Build the Windows executable

Locally:

```
pip install -r requirements-dev.txt
python build_exe.py
```

The file `dist/ThermoRankineCalc_v1.2.exe` is created.

With GitHub Actions: open the **Actions** tab and run **Build Windows executable**, or push a tag. The executable is attached to the release of that tag:

```
git tag v1.2
git push origin v1.2
```

When the program file is renamed (new version number), change `PROGRAM` and `EXE_NAME` in `build_exe.py`.

## Tests

```
pip install -r requirements-dev.txt
pytest
```

Most tests use a simple stand-in property model, so they check the logic of the solver, the diagrams and the exports. The tests in `tests/test_real_coolprop.py` compare the results with a textbook example using real CoolProp.

## Limits

- Boiler pressure must be below the critical pressure (220.64 bar); supercritical cycles are not supported.
- One reheat stage at most; no feedwater heaters (regeneration).
- No pressure drops in pipes and heat exchangers.

The results are engineering estimates. Check important results against another source.

## Credits and licence

Author: Josip Labetic. Developed with the assistance of Perplexity AI.

Water and steam properties: CoolProp (IAPWS-95 formulation). Diagrams: Matplotlib. Interface: Tkinter.

Licensed under the MIT licence, see `LICENSE`.

## Changelog

## v1.2
- Diagram window 10 % wider; p-V diagram added.

## v1.1
- h-s (Mollier) diagram added; diagram window 30 % wider.

## v1.0
- First version: simple Rankine and Rankine with reheat, CoolProp properties, T-s diagram, CSV export.
