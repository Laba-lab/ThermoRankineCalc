"""
ThermoRankine - Rankine cycle calculator for water and steam.

Author: Josip Labetic
Copyright (c) 2026 Josip Labetic
Developed with the assistance of Perplexity AI.

Simple Rankine cycle and Rankine cycle with one reheat stage.
Water and steam properties from CoolProp (IAPWS-95 formulation).
Layout follows ThermoCycleCalc v1.6.

Internal calculation units:
    Pressure: kPa, Temperature: K, Enthalpy: kJ/kg, Entropy: kJ/(kg K)

GUI input units:
    Pressure: bar, Temperature: degrees C, Efficiency: %, Flow: kg/s

Install:  pip install CoolProp numpy matplotlib
"""

import csv
import sys
from datetime import datetime

import tkinter as tk
from tkinter import ttk, messagebox, filedialog

import numpy as np
import CoolProp
from CoolProp.CoolProp import PropsSI

from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import (
    FigureCanvasTkAgg,
    NavigationToolbar2Tk,
)


# ---------------------------------------------------------------------------
# Application identity and credits
# ---------------------------------------------------------------------------

APP_NAME = "ThermoRankine"
APP_SUBTITLE = "Rankine cycle calculator for water and steam"
APP_VERSION = "1.2"
APP_AUTHOR = "Josip Labetic"
APP_YEAR = "2026"
APP_CREDITS = "Developed with the assistance of Perplexity AI"
APP_COPYRIGHT = f"\u00a9 {APP_YEAR} {APP_AUTHOR}"

DIAGRAM_SIGNATURE = (
    f"{APP_NAME} v{APP_VERSION}  |  {APP_COPYRIGHT}  |  {APP_CREDITS}"
)

FLUID = "Water"

T_TRIPLE = 273.16      # K
T_CRITICAL = 647.096   # K
P_CRITICAL = 22064.0   # kPa

CYCLE_NAMES = ["Simple Rankine", "Rankine with reheat"]

CYCLE_INFO = {
    "Simple Rankine": "1-2 pump, 2-3 boiler, 3-4 turbine, 4-1 condenser",
    "Rankine with reheat": (
        "1-2 pump, 2-3 boiler, 3-4 HP turbine, 4-5 reheater, "
        "5-6 LP turbine, 6-1 condenser"
    ),
}


def set_macos_app_name(name):
    """Replace "Python" in the macOS menu bar with the program name."""

    if sys.platform != "darwin":
        return

    try:
        from Foundation import NSBundle

        bundle = NSBundle.mainBundle()

        if bundle:
            info = (
                bundle.localizedInfoDictionary()
                or bundle.infoDictionary()
            )

            if info and info["CFBundleName"] == "Python":
                info["CFBundleName"] = name

    except Exception:
        pass


# ---------------------------------------------------------------------------
# Help texts
# ---------------------------------------------------------------------------

HELP_TEXT = """HOW TO USE THE PROGRAM

1. Select the cycle and press "Load cycle".
   Simple Rankine, or Rankine with one reheat stage.

2. Enter the known values (bar, degrees C, %):
   - Boiler pressure.
   - Turbine inlet temperature. Leave it empty for saturated vapor.
   - Condenser: enter EITHER the pressure OR the saturation temperature.
   - Turbine and pump isentropic efficiencies. Empty = 100 % (ideal).
   - Reheat pressure and temperature (reheat cycle only).
   - Mass flow (optional): gives power in kW.

3. Press "Calculate state values".

4. Open the T-s, h-s (Mollier) or p-V diagram. The p-V diagram uses
   logarithmic axes, because the specific volume of water and steam
   differs by a factor of thousands. Save a diagram as an image from
   its window.
   Export the numerical results with File > Export results to CSV.

STATES
   1  saturated liquid leaving the condenser
   2  pump outlet (compressed liquid)
   3  turbine inlet
   4  turbine outlet (reheat cycle: HP turbine outlet)
   5  reheater outlet (reheat cycle only)
   6  LP turbine outlet (reheat cycle only)

NOTES
 - The boiler pressure must be below the critical pressure (220.64 bar).
 - A low exit quality (x < 0.85) produces a warning.
 - Absolute values of h and s depend on the reference state of the
   property library. Only differences matter for the cycle results.
"""

EQUATIONS_TEXT = """EQUATIONS

Pump work         w_p = v1 (p_boiler - p_condenser) / eta_pump
Turbine work      w_t = eta_turbine (h_in - h_out,isentropic)
Net work          w_net = w_t - w_p
Heat input        q_in = (h3 - h2) [+ (h5 - h4) with reheat]
Heat rejected     q_out = h_exit - h1
Efficiency        eta = w_net / q_in
Back-work ratio   bwr = w_p / w_t
Steam rate        3600 / w_net  (kg/kWh)
Power             P = mass flow x w_net
"""


# ---------------------------------------------------------------------------
# Water and steam properties (CoolProp)
# ---------------------------------------------------------------------------

def _f(value):
    return float(np.atleast_1d(value)[0])


class Water:
    """
    Water and steam properties from CoolProp.

    CoolProp works in SI units (Pa, J/kg). This class converts to the
    units of the program: kPa, K, kJ/kg, kJ/(kg K), m3/kg.
    """

    def Tsat(self, p):
        return PropsSI("T", "P", p * 1.0e3, "Q", 0, FLUID)

    def psat(self, T):
        return PropsSI("P", "T", T, "Q", 0, FLUID) / 1.0e3

    def h_pT(self, p, T):
        return PropsSI("H", "T", T, "P", p * 1.0e3, FLUID) / 1.0e3

    def s_pT(self, p, T):
        return PropsSI("S", "T", T, "P", p * 1.0e3, FLUID) / 1.0e3

    def v_pT(self, p, T):
        return 1.0 / PropsSI("D", "T", T, "P", p * 1.0e3, FLUID)

    def sat(self, p):
        """Saturated liquid and vapor data at pressure p (kPa)."""

        pa = p * 1.0e3

        def prop(name, x):
            return PropsSI(name, "P", pa, "Q", x, FLUID)

        return {
            "T": prop("T", 0),
            "hf": prop("H", 0) / 1.0e3,
            "hg": prop("H", 1) / 1.0e3,
            "sf": prop("S", 0) / 1.0e3,
            "sg": prop("S", 1) / 1.0e3,
            "vf": 1.0 / prop("D", 0),
            "vg": 1.0 / prop("D", 1),
        }

    def s_Tx(self, T, x):
        return PropsSI("S", "T", T, "Q", x, FLUID) / 1.0e3

    def h_Tx(self, T, x):
        return PropsSI("H", "T", T, "Q", x, FLUID) / 1.0e3

    def v_Tx(self, T, x):
        return 1.0 / PropsSI("D", "T", T, "Q", x, FLUID)

    def dome(self, n=60):
        """
        Saturation dome for the T-s, h-s and p-V diagrams.

        Returns arrays: T, s_liquid, s_vapor, h_liquid, h_vapor,
        p_saturation (kPa), v_liquid, v_vapor.
        """

        T = np.linspace(T_TRIPLE + 1.0, T_CRITICAL - 1.0, n)
        sf = np.array([self.s_Tx(t, 0) for t in T])
        sg = np.array([self.s_Tx(t, 1) for t in T])
        hf = np.array([self.h_Tx(t, 0) for t in T])
        hg = np.array([self.h_Tx(t, 1) for t in T])
        ps = np.array([self.psat(t) for t in T])
        vf = np.array([self.v_Tx(t, 0) for t in T])
        vg = np.array([self.v_Tx(t, 1) for t in T])
        return T, sf, sg, hf, hg, ps, vf, vg


def parse_optional_float(value):
    """Convert an Entry text value to float, or return None if empty."""

    value = value.strip().replace(",", ".")

    if value == "":
        return None

    try:
        return float(value)
    except ValueError:
        raise ValueError(f"Invalid numeric value: '{value}'")


# ---------------------------------------------------------------------------
# Rankine cycle solver
# ---------------------------------------------------------------------------

LOW_QUALITY_LIMIT = 0.85


def _state(steam, p, T, h, s, x):
    if x is not None:
        sat = steam.sat(p)
        v = sat["vf"] + x * (sat["vg"] - sat["vf"])
    else:
        v = steam.v_pT(p, T)
    return {"p": p, "T": T, "h": h, "s": s, "x": x, "v": v}


def _bisect(function, target, low, high, increasing=True, iterations=70):
    """Find T in [low, high] where function(T) = target (monotonic function)."""

    f_low = function(low) - target
    f_high = function(high) - target

    if f_low * f_high > 0:
        raise ValueError(
            "The state is outside the temperature range of the property model."
        )

    for _ in range(iterations):
        mid = 0.5 * (low + high)
        f_mid = function(mid) - target

        if f_low * f_mid <= 0:
            high, f_high = mid, f_mid
        else:
            low, f_low = mid, f_mid

    return 0.5 * (low + high)


def state_ph(steam, p, h, T_max):
    """State from pressure and enthalpy: wet, or superheated up to T_max."""

    sat = steam.sat(p)

    if h < sat["hf"] - 1e-9:
        raise ValueError("Enthalpy is below saturated liquid at this pressure.")

    if h <= sat["hg"]:
        x = (h - sat["hf"]) / (sat["hg"] - sat["hf"])
        s = sat["sf"] + x * (sat["sg"] - sat["sf"])
        return _state(steam, p, sat["T"], h, s, x)

    T = _bisect(lambda t: steam.h_pT(p, t), h, sat["T"] + 1e-3, T_max)
    return _state(steam, p, T, h, steam.s_pT(p, T), None)


def state_ps(steam, p, s, T_max):
    """State from pressure and entropy: wet, or superheated up to T_max."""

    sat = steam.sat(p)

    if s < sat["sf"] - 1e-9:
        raise ValueError("Entropy is below saturated liquid at this pressure.")

    if s <= sat["sg"]:
        x = (s - sat["sf"]) / (sat["sg"] - sat["sf"])
        h = sat["hf"] + x * (sat["hg"] - sat["hf"])
        return _state(steam, p, sat["T"], h, s, x)

    T = _bisect(lambda t: steam.s_pT(p, t), s, sat["T"] + 1e-3, T_max)
    return _state(steam, p, T, steam.h_pT(p, T), s, None)


def _turbine_inlet(steam, p, T):
    """Turbine inlet: superheated at T, or saturated vapor when T is None."""

    sat = steam.sat(p)

    if T is None:
        return _state(steam, p, sat["T"], sat["hg"], sat["sg"], 1.0)

    if T <= sat["T"] + 1e-6:
        raise ValueError(
            f"Inlet temperature must be above the saturation temperature "
            f"{sat['T'] - 273.15:.2f} C at this pressure "
            f"(or choose saturated vapor)."
        )

    return _state(steam, p, T, steam.h_pT(p, T), steam.s_pT(p, T), None)


def _expand(steam, inlet, p_out, eta):
    """Turbine stage: actual outlet state and ideal (isentropic) outlet state."""

    ideal = state_ps(steam, p_out, inlet["s"], inlet["T"])
    h_out = inlet["h"] - eta * (inlet["h"] - ideal["h"])
    actual = state_ph(steam, p_out, h_out, inlet["T"])
    return actual, ideal


def solve_rankine(steam, p_boiler, p_condenser, T_turbine_in=None,
                  eta_turbine=1.0, eta_pump=1.0, reheat=None, mass_flow=None):
    """
    Solve a Rankine cycle: simple, or with one reheat stage.

    p_boiler, p_condenser : kPa
    T_turbine_in          : K (superheated), or None for saturated vapor
    reheat                : None, or {"p": kPa, "T": K}
    mass_flow             : kg/s, or None
    Returns a dict with states 1..4 (or 1..6 with reheat) and energies in kJ/kg.
    """

    for value, name in [(p_boiler, "Boiler pressure"),
                        (p_condenser, "Condenser pressure")]:
        if value is None or value <= 0:
            raise ValueError(f"{name} must be greater than zero.")

    if p_boiler >= P_CRITICAL:
        raise ValueError(
            "Boiler pressure must be below the critical pressure "
            f"({P_CRITICAL / 100:.1f} bar). Supercritical cycles are not supported."
        )

    if p_condenser >= p_boiler:
        raise ValueError("Condenser pressure must be lower than boiler pressure.")

    for value, name in [(eta_turbine, "Turbine efficiency"),
                        (eta_pump, "Pump efficiency")]:
        if not 0.0 < value <= 1.0:
            raise ValueError(f"{name} must be between 0 and 100 %.")

    if mass_flow is not None and mass_flow <= 0:
        raise ValueError("Mass flow must be greater than zero.")

    if T_turbine_in is not None and T_turbine_in <= T_TRIPLE:
        raise ValueError("Turbine inlet temperature is too low.")

    if reheat is not None:
        if not p_condenser < reheat["p"] < p_boiler:
            raise ValueError(
                "Reheat pressure must lie between condenser and boiler pressure."
            )

    # State 1: saturated liquid leaving the condenser
    sat_c = steam.sat(p_condenser)
    s1 = _state(steam, p_condenser, sat_c["T"], sat_c["hf"], sat_c["sf"], 0.0)

    # State 2: pump outlet
    w_pump_ideal = s1["v"] * (p_boiler - p_condenser)
    w_pump = w_pump_ideal / eta_pump
    h2 = s1["h"] + w_pump
    T_boil = steam.Tsat(p_boiler)

    if h2 >= steam.sat(p_boiler)["hf"]:
        raise ValueError("Pump outlet is not compressed liquid.")

    T2 = _bisect(lambda t: steam.h_pT(p_boiler, t), h2, s1["T"], T_boil - 1e-3)
    s2 = _state(steam, p_boiler, T2, h2, steam.s_pT(p_boiler, T2), None)

    # State 3: turbine inlet
    s3 = _turbine_inlet(steam, p_boiler, T_turbine_in)

    states = {1: s1, 2: s2, 3: s3}
    ideal = {}

    if reheat is None:
        s4, i4 = _expand(steam, s3, p_condenser, eta_turbine)
        states[4] = s4
        ideal[4] = i4
        w_turbine = s3["h"] - s4["h"]
        q_in = s3["h"] - s2["h"]
        last = s4
        processes = [(1, 2, "Pump"), (2, 3, "Boiler"),
                     (3, 4, "Turbine"), (4, 1, "Condenser")]
    else:
        s4, i4 = _expand(steam, s3, reheat["p"], eta_turbine)
        s5 = _turbine_inlet(steam, reheat["p"], reheat["T"])
        s6, i6 = _expand(steam, s5, p_condenser, eta_turbine)
        states.update({4: s4, 5: s5, 6: s6})
        ideal.update({4: i4, 6: i6})
        w_turbine = (s3["h"] - s4["h"]) + (s5["h"] - s6["h"])
        q_in = (s3["h"] - s2["h"]) + (s5["h"] - s4["h"])
        last = s6
        processes = [(1, 2, "Pump"), (2, 3, "Boiler"), (3, 4, "HP turbine"),
                     (4, 5, "Reheater"), (5, 6, "LP turbine"),
                     (6, 1, "Condenser")]

    q_out = last["h"] - s1["h"]
    w_net = w_turbine - w_pump

    if w_net <= 0:
        raise ValueError("Net work is not positive. Check the efficiencies.")

    warnings = []
    if last["x"] is not None and last["x"] < LOW_QUALITY_LIMIT:
        warnings.append(
            f"Turbine exit quality is {last['x']:.3f}. Below about "
            f"{LOW_QUALITY_LIMIT:.2f} the moisture damages the last blades; "
            "consider a higher inlet temperature, a higher condenser pressure "
            "or reheat."
        )

    result = {
        "states": states,
        "ideal": ideal,
        "processes": processes,
        "p_boiler": p_boiler,
        "p_condenser": p_condenser,
        "reheat": reheat,
        "eta_turbine": eta_turbine,
        "eta_pump": eta_pump,
        "w_pump": w_pump,
        "w_turbine": w_turbine,
        "w_net": w_net,
        "q_in": q_in,
        "q_out": q_out,
        "eta": w_net / q_in,
        "back_work_ratio": w_pump / w_turbine,
        "steam_rate": 3600.0 / w_net,          # kg/kWh
        "mass_flow": mass_flow,
        "warnings": warnings,
    }

    if mass_flow is not None:
        result["power"] = {
            "P_net": mass_flow * w_net,
            "P_turbine": mass_flow * w_turbine,
            "P_pump": mass_flow * w_pump,
            "Q_in": mass_flow * q_in,
            "Q_out": mass_flow * q_out,
        }

    return result


# ---------------------------------------------------------------------------
# Report and CSV
# ---------------------------------------------------------------------------

def format_energy(result):
    """Energy results as text lines (kJ/kg, and kW when a flow is given)."""

    lines = [
        f"Cycle: {result['cycle_name']}",
        f"Boiler pressure:    {result['p_boiler'] / 100:.6g} bar",
        f"Condenser pressure: {result['p_condenser'] / 100:.6g} bar "
        f"({result['states'][1]['T'] - 273.15:.5g} C)",
        f"Turbine efficiency: {result['eta_turbine'] * 100:.4g} %",
        f"Pump efficiency:    {result['eta_pump'] * 100:.4g} %",
        "",
        "Energy results:",
        f"  Pump work     = {result['w_pump']:.6g} kJ/kg",
        f"  Turbine work  = {result['w_turbine']:.6g} kJ/kg",
        f"  Net work      = {result['w_net']:.6g} kJ/kg",
        f"  Heat input    = {result['q_in']:.6g} kJ/kg",
        f"  Heat rejected = {result['q_out']:.6g} kJ/kg",
        f"  Efficiency    = {result['eta'] * 100:.4f} %",
        f"  Back-work ratio = {result['back_work_ratio']:.5f}",
        f"  Steam rate    = {result['steam_rate']:.5g} kg/kWh",
    ]

    power = result.get("power")

    if power:
        lines += [
            "",
            f"Power at {result['mass_flow']:.6g} kg/s:",
            f"  Net power     = {power['P_net']:.6g} kW",
            f"  Turbine power = {power['P_turbine']:.6g} kW",
            f"  Pump power    = {power['P_pump']:.6g} kW",
            f"  Heat input    = {power['Q_in']:.6g} kW",
            f"  Heat rejected = {power['Q_out']:.6g} kW",
        ]

    for warning in result["warnings"]:
        lines += ["", "Warning: " + warning]

    return "\n".join(lines)


def format_report(result):
    """Full text report: states followed by the energy results."""

    lines = []

    for point, s in result["states"].items():
        quality = "" if s["x"] is None else f", x = {s['x']:.4f}"
        lines.append(
            f"State {point}: p = {s['p'] / 100:.6g} bar, "
            f"T = {s['T'] - 273.15:.5g} C, h = {s['h']:.6g} kJ/kg, "
            f"s = {s['s']:.6g} kJ/(kg K){quality}"
        )

    return "\n".join(lines) + "\n\n" + format_energy(result)


def build_csv_rows(result):
    """Rows: (section, quantity, unit, value)."""

    rows = [
        ("Program", "Name", "", f"{APP_NAME} - {APP_SUBTITLE}"),
        ("Program", "Version", "", APP_VERSION),
        ("Program", "Author", "", APP_AUTHOR),
        ("Program", "Copyright", "", APP_COPYRIGHT),
        ("Program", "Credits", "", APP_CREDITS),
        ("Program", "Exported", "", f"{datetime.now():%Y-%m-%d %H:%M:%S}"),
        ("General", "Cycle", "", result["cycle_name"]),
        ("General", "Boiler pressure", "bar", result["p_boiler"] / 100.0),
        ("General", "Condenser pressure", "bar", result["p_condenser"] / 100.0),
        ("General", "Turbine efficiency", "-", result["eta_turbine"]),
        ("General", "Pump efficiency", "-", result["eta_pump"]),
    ]

    for point, s in result["states"].items():
        section = f"State {point}"
        rows += [
            (section, "Pressure", "bar", s["p"] / 100.0),
            (section, "Temperature", "C", s["T"] - 273.15),
            (section, "Enthalpy h", "kJ/kg", s["h"]),
            (section, "Entropy s", "kJ/(kg K)", s["s"]),
            (section, "Specific volume v", "m3/kg", s["v"]),
            (section, "Quality x", "-", "" if s["x"] is None else s["x"]),
        ]

    rows += [
        ("Energy", "Pump work", "kJ/kg", result["w_pump"]),
        ("Energy", "Turbine work", "kJ/kg", result["w_turbine"]),
        ("Energy", "Net work", "kJ/kg", result["w_net"]),
        ("Energy", "Heat input", "kJ/kg", result["q_in"]),
        ("Energy", "Heat rejected", "kJ/kg", result["q_out"]),
        ("Energy", "Thermal efficiency", "-", result["eta"]),
        ("Energy", "Back-work ratio", "-", result["back_work_ratio"]),
        ("Energy", "Steam rate", "kg/kWh", result["steam_rate"]),
    ]

    power = result.get("power")

    if power:
        rows += [
            ("Power", "Mass flow", "kg/s", result["mass_flow"]),
            ("Power", "Net power", "kW", power["P_net"]),
            ("Power", "Turbine power", "kW", power["P_turbine"]),
            ("Power", "Pump power", "kW", power["P_pump"]),
            ("Power", "Heat input", "kW", power["Q_in"]),
            ("Power", "Heat rejected", "kW", power["Q_out"]),
        ]

    return rows


# ---------------------------------------------------------------------------
# T-s diagram drawing
# ---------------------------------------------------------------------------

PROCESS_COLORS = {
    "Pump": "tab:green",
    "Boiler": "tab:red",
    "Turbine": "tab:blue",
    "HP turbine": "tab:blue",
    "LP turbine": "tab:blue",
    "Reheater": "tab:orange",
    "Condenser": "tab:purple",
}


def isobar_curve(steam, p, T_max, n=40):
    """Isobar: arrays s, T, h and v for liquid, boiling plateau, vapor."""

    sat = steam.sat(p)
    Ts = sat["T"]

    T_liquid = np.linspace(T_TRIPLE + 1.0, Ts - 0.05, n)
    s = [steam.s_pT(p, t) for t in T_liquid]
    h = [steam.h_pT(p, t) for t in T_liquid]
    v = [steam.v_pT(p, t) for t in T_liquid]
    T = list(T_liquid)

    s += [sat["sf"], sat["sg"]]
    h += [sat["hf"], sat["hg"]]
    v += [sat["vf"], sat["vg"]]
    T += [Ts, Ts]

    if T_max > Ts + 0.1:
        T_vapor = np.linspace(Ts + 0.05, T_max, n)
        s += [steam.s_pT(p, t) for t in T_vapor]
        h += [steam.h_pT(p, t) for t in T_vapor]
        v += [steam.v_pT(p, t) for t in T_vapor]
        T += list(T_vapor)

    return np.array(s), np.array(T), np.array(h), np.array(v)


def isobar_path(steam, p, a, b, T_max):
    """Points (s, T, h, v) along an isobar from state a to state b."""

    curve = isobar_curve(steam, p, T_max)
    s_curve = curve[0]
    low, high = sorted((a["s"], b["s"]))
    mask = (s_curve > low) & (s_curve < high)

    result = []

    for values, key in zip(curve, ("s", "T", "h", "v")):
        middle = values[mask]

        if a["s"] > b["s"]:
            middle = middle[::-1]

        result.append(np.concatenate([[a[key]], middle, [b[key]]]))

    return tuple(result)


def draw_rankine(axes, result, steam, dome, full=True, kind="T-s"):
    """
    Draw the cycle on a T-s, h-s or p-V axes.

    kind = "T-s": temperature in degrees C against entropy.
    kind = "h-s": specific enthalpy in kJ/kg against entropy.
    kind = "p-V": pressure in bar against specific volume in m3/kg.
    full = False: small schematic preview.
    """

    states = result["states"]
    T_max = max(s["T"] for s in states.values()) + 40.0

    def x_state(state):
        return state["v"] if kind == "p-V" else state["s"]

    def y_state(state):
        if kind == "T-s":
            return state["T"] - 273.15
        if kind == "h-s":
            return state["h"]
        return state["p"] / 100.0

    T_dome, s_f, s_g, h_f, h_g, p_dome, v_f, v_g = dome

    if kind == "T-s":
        x_f, x_g, y_f, y_g = s_f, s_g, T_dome - 273.15, T_dome - 273.15
    elif kind == "h-s":
        x_f, x_g, y_f, y_g = s_f, s_g, h_f, h_g
    else:
        x_f, x_g, y_f, y_g = v_f, v_g, p_dome / 100.0, p_dome / 100.0

    axes.plot(x_f, y_f, color="gray", linewidth=1.2)
    axes.plot(
        x_g, y_g, color="gray", linewidth=1.2,
        label="Saturation dome" if full else None,
    )

    shown = set()

    for start, end, name in result["processes"]:
        a, b = states[start], states[end]

        if name in ("Boiler", "Reheater", "Condenser"):
            p = result["p_condenser"] if name == "Condenser" else a["p"]
            s_line, T_line, h_line, v_line = isobar_path(
                steam, p, a, b, T_max
            )

            if kind == "T-s":
                x_line, y_line = s_line, T_line - 273.15
            elif kind == "h-s":
                x_line, y_line = s_line, h_line
            else:
                x_line, y_line = v_line, np.full(len(v_line), p / 100.0)
        else:
            x_line = [x_state(a), x_state(b)]
            y_line = [y_state(a), y_state(b)]

        label = name if (full and name not in shown) else None
        shown.add(name)

        axes.plot(
            x_line, y_line,
            linewidth=2.5 if full else 1.8,
            color=PROCESS_COLORS[name], label=label,
        )

    previous = {4: 3, 6: 5}

    for point, state in result["ideal"].items():
        start = states[previous[point]]
        axes.plot(
            [x_state(start), x_state(state)],
            [y_state(start), y_state(state)],
            "--", color="gray", linewidth=1.0,
        )

    for point, state in states.items():
        axes.scatter(
            x_state(state), y_state(state),
            color="black", s=40 if full else 14, zorder=6,
        )
        axes.annotate(
            str(point), (x_state(state), y_state(state)),
            xytext=(6, 6), textcoords="offset points",
            fontsize=10 if full else 7, fontweight="bold",
        )


# ---------------------------------------------------------------------------
# Diagram window
# ---------------------------------------------------------------------------

class RankinePlotWindow(tk.Toplevel):
    """Full-size T-s or h-s diagram with save-as-image and the report."""

    def __init__(self, parent, result, water, dome, kind="T-s"):
        super().__init__(parent)

        self.kind = kind

        self.title(f"{kind} diagram - {result['cycle_name']}")
        self.geometry("1860x820")
        self.minsize(1500, 650)

        self.result = result
        self.water = water
        self.dome = dome

        self.create_widgets()
        self.draw_plot()

    def create_widgets(self):

        main = ttk.Frame(self, padding=10)
        main.pack(fill=tk.BOTH, expand=True)

        plot_frame = ttk.LabelFrame(
            main, text=f"{self.kind} diagram", padding=10
        )
        plot_frame.pack(
            fill=tk.BOTH, expand=True, side=tk.LEFT, padx=(0, 10)
        )

        self.figure = Figure(figsize=(8, 6), dpi=100)
        self.axes = self.figure.add_subplot(111)

        self.canvas = FigureCanvasTkAgg(self.figure, master=plot_frame)
        self.canvas.draw()
        self.canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)

        toolbar = NavigationToolbar2Tk(self.canvas, plot_frame)
        toolbar.update()
        toolbar.pack(side=tk.BOTTOM, fill=tk.X)

        save_row = ttk.Frame(plot_frame)
        save_row.pack(side=tk.BOTTOM, fill=tk.X, pady=(6, 0))

        ttk.Button(
            save_row, text="Save diagram as image...",
            command=self.save_figure,
        ).pack(side=tk.LEFT)

        ttk.Label(save_row, text="Resolution (DPI):").pack(
            side=tk.LEFT, padx=(15, 5)
        )

        self.dpi_var = tk.StringVar(value="300")

        ttk.Combobox(
            save_row, textvariable=self.dpi_var,
            values=["150", "300", "600"], width=6, state="readonly",
        ).pack(side=tk.LEFT)

        self.bind("<Control-s>", self.save_figure)

        results_frame = ttk.LabelFrame(
            main, text="Calculation results", padding=10
        )
        results_frame.pack(fill=tk.BOTH, expand=True, side=tk.LEFT)

        text = tk.Text(results_frame, width=60, height=40, wrap=tk.NONE)
        text.pack(fill=tk.BOTH, expand=True)
        text.insert("1.0", format_report(self.result))

    def save_figure(self, event=None):
        """Save the diagram as PNG, JPEG, PDF or SVG."""

        default_name = (
            f"{self.kind}_{self.result['cycle_name'].replace(' ', '_')}_"
            f"{datetime.now():%Y%m%d_%H%M%S}.png"
        )

        file_path = filedialog.asksaveasfilename(
            parent=self,
            title="Save diagram as image",
            defaultextension=".png",
            initialfile=default_name,
            filetypes=[
                ("PNG image", "*.png"),
                ("JPEG image", "*.jpg"),
                ("PDF document", "*.pdf"),
                ("SVG vector image", "*.svg"),
            ],
        )

        if not file_path:
            return

        try:
            self.figure.savefig(
                file_path,
                dpi=int(self.dpi_var.get()),
                bbox_inches="tight",
                facecolor="white",
            )

            messagebox.showinfo(
                "Image saved", f"Diagram saved to:\n{file_path}",
                parent=self,
            )

        except Exception as error:
            messagebox.showerror("Save error", str(error), parent=self)

    def draw_plot(self):

        self.axes.clear()
        self.axes.grid(True, which="both", alpha=0.4)

        draw_rankine(
            self.axes, self.result, self.water, self.dome,
            full=True, kind=self.kind,
        )

        if self.kind == "p-V":
            self.axes.set_xscale("log")
            self.axes.set_yscale("log")
            self.axes.set_xlabel("Specific volume, m\u00b3/kg")
            self.axes.set_ylabel("Pressure, bar")
        else:
            self.axes.set_xlabel("Entropy, kJ/(kg K)")

            if self.kind == "T-s":
                self.axes.set_ylabel("Temperature, \u00b0C")
            else:
                self.axes.set_ylabel("Specific enthalpy, kJ/kg")

        self.axes.set_title(
            f"{self.result['cycle_name']}: {self.kind} diagram"
        )
        self.axes.legend(fontsize=10)

        self.figure.tight_layout(rect=[0, 0.03, 1, 1])
        self.figure.text(
            0.99, 0.008, DIAGRAM_SIGNATURE,
            ha="right", va="bottom", fontsize=8, color="gray",
        )

        self.canvas.draw()


# ---------------------------------------------------------------------------
# Main GUI application
# ---------------------------------------------------------------------------

# key, label, hint, needs reheat cycle
INPUT_FIELDS = [
    ("p_boiler", "Boiler pressure, bar:", "required", False),
    ("T_inlet", "Turbine inlet temperature, \u00b0C:",
     "empty = saturated vapor", False),
    ("p_cond", "Condenser pressure, bar:",
     "enter this or the temperature", False),
    ("T_cond", "Condenser temperature, \u00b0C:",
     "saturation temperature", False),
    ("eta_t", "Turbine efficiency, %:", "empty = 100 % (ideal)", False),
    ("eta_p", "Pump efficiency, %:", "empty = 100 % (ideal)", False),
    ("p_reheat", "Reheat pressure, bar:", "reheat cycle only", True),
    ("T_reheat", "Reheat temperature, \u00b0C:", "reheat cycle only", True),
    ("mass_flow", "Mass flow, kg/s:", "optional, for power", False),
]


class RankineApp(tk.Tk):

    def __init__(self):
        super().__init__()

        self.title(f"{APP_NAME} - {APP_SUBTITLE}")
        self.geometry("1100x900")
        self.minsize(1100, 800)

        self.water = None
        self.dome = None
        self.result = None
        self.schematic = None
        self.loaded_cycle = None

        self.vars = {key: tk.StringVar() for key, *_ in INPUT_FIELDS}
        self.entries = {}

        self.create_menu()
        self.create_widgets()

    # -----------------------------------------------------------------
    # Look and feel helpers
    # -----------------------------------------------------------------

    def background_rgb(self):
        """Background colour of the main window as a matplotlib RGB."""

        style = ttk.Style(self)
        color = (
            style.lookup("TLabelframe", "background")
            or style.lookup("TFrame", "background")
            or self.cget("bg")
        )

        return tuple(c / 65535 for c in self.winfo_rgb(color))

    @staticmethod
    def rgb_to_hex(rgb):
        r, g, b = (int(round(c * 255)) for c in rgb)
        return f"#{r:02x}{g:02x}{b:02x}"

    # -----------------------------------------------------------------
    # Menu bar
    # -----------------------------------------------------------------

    def create_menu(self):

        menubar = tk.Menu(self)

        file_menu = tk.Menu(menubar, tearoff=False)
        file_menu.add_command(
            label="Export results to CSV...",
            accelerator="Ctrl+S",
            command=self.export_results_csv,
        )
        file_menu.add_command(label="Clear inputs", command=self.clear_inputs)
        file_menu.add_separator()
        file_menu.add_command(label="Exit", command=self.destroy)
        menubar.add_cascade(label="File", menu=file_menu)

        help_menu = tk.Menu(menubar, tearoff=False)
        help_menu.add_command(
            label="How to use the program",
            command=lambda: self.show_text_window(
                "How to use the program", HELP_TEXT
            ),
        )
        help_menu.add_command(
            label="Equations",
            command=lambda: self.show_text_window(
                "Equations", EQUATIONS_TEXT
            ),
        )
        help_menu.add_separator()
        help_menu.add_command(label="About", command=self.show_about)
        menubar.add_cascade(label="Help", menu=help_menu)

        self.config(menu=menubar)

        self.bind("<Control-s>", lambda event: self.export_results_csv())

    def show_text_window(self, title, text):

        window = tk.Toplevel(self)
        window.title(title)
        window.geometry("640x600")

        frame = ttk.Frame(window, padding=10)
        frame.pack(fill=tk.BOTH, expand=True)

        text_widget = tk.Text(frame, wrap=tk.WORD, font=("Consolas", 10))
        scrollbar = ttk.Scrollbar(
            frame, orient=tk.VERTICAL, command=text_widget.yview
        )
        text_widget.configure(yscrollcommand=scrollbar.set)

        text_widget.insert("1.0", text)
        text_widget.config(state="disabled")

        text_widget.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

    def show_about(self):
        messagebox.showinfo(
            "About",
            f"{APP_NAME}\n"
            f"{APP_SUBTITLE}\n"
            f"Version {APP_VERSION}\n\n"
            "Simple Rankine cycle and Rankine cycle with reheat,\n"
            "with turbine and pump efficiencies.\n\n"
            "Credits\n"
            f"Author: {APP_AUTHOR}\n"
            f"{APP_CREDITS}\n"
            f"{APP_COPYRIGHT}. All rights reserved.\n\n"
            "Built with\n"
            f"CoolProp {getattr(CoolProp, '__version__', 'unknown')} "
            "(water and steam properties)\n"
            "Matplotlib (diagrams)\n"
            "Tkinter (interface)",
        )

    # -----------------------------------------------------------------
    # GUI construction
    # -----------------------------------------------------------------

    def create_widgets(self):

        main = ttk.Frame(self, padding=10)
        main.pack(fill=tk.BOTH, expand=True)

        # Bottom items are packed FIRST so they are never cut off
        ttk.Label(
            main,
            text=f"{APP_COPYRIGHT}  |  {APP_CREDITS}",
            foreground="gray40",
        ).pack(side=tk.BOTTOM, anchor=tk.E, pady=(8, 0))

        frame_plot = ttk.LabelFrame(
            main, text="4. Cycle visualization", padding=10
        )
        frame_plot.pack(side=tk.BOTTOM, fill=tk.X, pady=(10, 0))

        # ---- 1. Fluid and cycle -------------------------------------

        frame_top = ttk.LabelFrame(
            main, text="1. Fluid and cycle", padding=10
        )
        frame_top.pack(side=tk.TOP, fill=tk.X, pady=(0, 10))

        ttk.Label(frame_top, text="Fluid:").grid(
            row=0, column=0, sticky=tk.E
        )
        ttk.Label(frame_top, text="Water (CoolProp, IAPWS-95)").grid(
            row=0, column=1, sticky=tk.W, padx=5
        )

        ttk.Label(frame_top, text="Select cycle:").grid(
            row=1, column=0, sticky=tk.E
        )

        self.cycle_var = tk.StringVar()

        self.cycle_combo = ttk.Combobox(
            frame_top,
            textvariable=self.cycle_var,
            values=CYCLE_NAMES,
            state="readonly",
            width=22,
        )
        self.cycle_combo.grid(row=1, column=1, sticky=tk.W, padx=5)

        ttk.Button(
            frame_top, text="Load cycle", command=self.load_cycle
        ).grid(row=2, column=0, columnspan=2, pady=5, sticky=tk.W)

        self.cycle_info_var = tk.StringVar(value="")

        ttk.Label(
            frame_top,
            textvariable=self.cycle_info_var,
            foreground="gray40",
        ).grid(row=0, column=2, rowspan=3, sticky=tk.W, padx=20)

        # ---- 2 and 3. Input and results -----------------------------

        input_results_frame = ttk.Frame(main)
        input_results_frame.pack(side=tk.TOP, fill=tk.BOTH, expand=True)

        frame_input = ttk.LabelFrame(
            input_results_frame,
            text="2. Enter known values",
            padding=10,
        )
        frame_input.pack(
            fill=tk.BOTH, side=tk.LEFT, anchor=tk.N, padx=(0, 10)
        )

        frame_results = ttk.LabelFrame(
            input_results_frame,
            text="3. Calculated states and energy",
            padding=10,
        )
        frame_results.pack(
            fill=tk.BOTH, expand=True, side=tk.LEFT, anchor=tk.N
        )

        # Buttons are packed FIRST (bottom) so they are never cut off
        button_frame = ttk.Frame(frame_input)
        button_frame.pack(side=tk.BOTTOM, fill=tk.X, pady=(10, 0))

        button_frame.columnconfigure(0, weight=1)
        button_frame.columnconfigure(1, weight=1)

        ttk.Button(
            button_frame,
            text="Calculate state values",
            command=self.calculate,
        ).grid(row=0, column=0, columnspan=2, sticky=tk.EW)

        ttk.Button(
            button_frame, text="Clear inputs", command=self.clear_inputs
        ).grid(row=1, column=0, sticky=tk.EW, pady=(5, 0))

        ttk.Button(
            button_frame,
            text="Export results to CSV",
            command=self.export_results_csv,
        ).grid(row=1, column=1, sticky=tk.EW, padx=(5, 0), pady=(5, 0))

        fields_frame = ttk.Frame(frame_input)
        fields_frame.pack(side=tk.TOP, fill=tk.X)

        for row, (key, label, hint, _) in enumerate(INPUT_FIELDS):
            ttk.Label(fields_frame, text=label).grid(
                row=row, column=0, sticky=tk.E
            )

            entry = ttk.Entry(
                fields_frame,
                textvariable=self.vars[key],
                width=12,
                state="disabled",
            )
            entry.grid(row=row, column=1, padx=5, pady=3)
            self.entries[key] = entry

            ttk.Label(
                fields_frame, text=hint, foreground="gray40"
            ).grid(row=row, column=2, sticky=tk.W)

        # State table
        columns = ("state", "p", "T", "h", "s", "x", "v")

        self.tree = ttk.Treeview(
            frame_results, columns=columns, show="headings", height=6
        )

        headings = {
            "state": ("State", 50),
            "p": ("p, bar", 75),
            "T": ("T, \u00b0C", 75),
            "h": ("h, kJ/kg", 85),
            "s": ("s, kJ/(kg K)", 95),
            "x": ("x", 60),
            "v": ("v, m3/kg", 85),
        }

        for key, (text, width) in headings.items():
            self.tree.heading(key, text=text)
            self.tree.column(key, width=width, anchor=tk.E)

        self.tree.pack(side=tk.TOP, fill=tk.X)

        self.result_text = tk.Text(
            frame_results, width=58, height=14, wrap=tk.NONE
        )
        self.result_text.pack(side=tk.TOP, fill=tk.BOTH, expand=True, pady=(8, 0))

        # ---- 4. Cycle visualization ---------------------------------

        bg = self.background_rgb()

        plot_inner = ttk.Frame(frame_plot)
        plot_inner.pack()

        self.figure = Figure(figsize=(5.2, 2.0), dpi=100, facecolor=bg)
        self.axes = self.figure.add_axes([0.10, 0.12, 0.86, 0.80])
        self.canvas = FigureCanvasTkAgg(self.figure, master=plot_inner)

        widget = self.canvas.get_tk_widget()
        widget.config(bg=self.rgb_to_hex(bg), highlightthickness=0)
        widget.pack(side=tk.LEFT)

        self.draw_blank_diagram()

        button_col = ttk.Frame(plot_inner)
        button_col.pack(side=tk.LEFT, padx=(20, 0))

        ttk.Button(
            button_col,
            text="T-s diagram",
            width=18,
            command=lambda: self.open_plot_window("T-s"),
        ).pack(pady=(0, 8))

        ttk.Button(
            button_col,
            text="h-s diagram",
            width=18,
            command=lambda: self.open_plot_window("h-s"),
        ).pack(pady=(0, 8))

        ttk.Button(
            button_col,
            text="p-V diagram",
            width=18,
            command=lambda: self.open_plot_window("p-V"),
        ).pack()

    # -----------------------------------------------------------------
    # Small preview diagram
    # -----------------------------------------------------------------

    def style_preview_axes(self):

        bg = self.background_rgb()

        self.axes.set_facecolor(bg)
        self.axes.set_xticks([])
        self.axes.set_yticks([])
        self.axes.set_xlabel("s", fontsize=8)
        self.axes.set_ylabel("T", fontsize=8)

    def draw_blank_diagram(self):

        self.axes.clear()
        self.style_preview_axes()
        self.canvas.draw()

    def draw_preview(self, result):
        """Small schematic (no numbers on the axes)."""

        self.axes.clear()
        draw_rankine(self.axes, result, self.water, self.dome, full=False)
        self.style_preview_axes()
        self.canvas.draw()

    # -----------------------------------------------------------------
    # Actions
    # -----------------------------------------------------------------

    def set_entry_states(self):
        """Enable the fields of the loaded cycle, disable the others."""

        reheat = self.loaded_cycle == "Rankine with reheat"

        for key, _, _, needs_reheat in INPUT_FIELDS:
            enabled = self.loaded_cycle is not None and (
                reheat or not needs_reheat
            )

            if not enabled:
                self.vars[key].set("")

            self.entries[key].config(
                state="normal" if enabled else "disabled"
            )

    def load_cycle(self):

        name = self.cycle_var.get()

        if name not in CYCLE_NAMES:
            messagebox.showwarning(
                "No cycle selected", "Select a cycle from the list first."
            )
            return

        try:
            if self.water is None:
                self.water = Water()

            if self.dome is None:
                self.dome = self.water.dome()

            reheat = (
                {"p": 800.0, "T": 673.15}
                if name == "Rankine with reheat" else None
            )

            # Nominal values, used only for the schematic drawing
            schematic = solve_rankine(
                self.water, 4000.0, 10.0, 673.15, reheat=reheat,
            )
            schematic["cycle_name"] = name

        except Exception as error:
            messagebox.showerror("Property error", str(error))
            return

        self.loaded_cycle = name
        self.schematic = schematic
        self.result = None

        self.cycle_info_var.set(CYCLE_INFO[name])
        self.set_entry_states()
        self.clear_results()
        self.draw_preview(schematic)

    def clear_results(self):

        self.tree.delete(*self.tree.get_children())
        self.result_text.delete("1.0", tk.END)

    def clear_inputs(self):

        for variable in self.vars.values():
            variable.set("")

        self.result = None
        self.clear_results()

        if self.schematic is not None:
            self.draw_preview(self.schematic)

    def get_percent(self, key, default=100.0):
        value = parse_optional_float(self.vars[key].get())
        return (default if value is None else value) / 100.0

    def calculate(self):

        try:
            if self.loaded_cycle is None:
                raise ValueError("Select a cycle and press Load cycle first.")

            p_boiler_bar = parse_optional_float(self.vars["p_boiler"].get())

            if p_boiler_bar is None:
                raise ValueError("Enter the boiler pressure.")

            T_inlet_c = parse_optional_float(self.vars["T_inlet"].get())
            p_cond_bar = parse_optional_float(self.vars["p_cond"].get())
            T_cond_c = parse_optional_float(self.vars["T_cond"].get())

            if (p_cond_bar is None) == (T_cond_c is None):
                raise ValueError(
                    "Enter exactly one of condenser pressure or "
                    "condenser temperature."
                )

            if p_cond_bar is not None:
                p_condenser = p_cond_bar * 100.0
            else:
                p_condenser = self.water.psat(T_cond_c + 273.15)

            reheat = None

            if self.loaded_cycle == "Rankine with reheat":
                p_reheat_bar = parse_optional_float(self.vars["p_reheat"].get())
                T_reheat_c = parse_optional_float(self.vars["T_reheat"].get())

                if p_reheat_bar is None or T_reheat_c is None:
                    raise ValueError(
                        "Enter the reheat pressure and the reheat temperature."
                    )

                reheat = {"p": p_reheat_bar * 100.0, "T": T_reheat_c + 273.15}

            result = solve_rankine(
                self.water,
                p_boiler=p_boiler_bar * 100.0,
                p_condenser=p_condenser,
                T_turbine_in=(
                    None if T_inlet_c is None else T_inlet_c + 273.15
                ),
                eta_turbine=self.get_percent("eta_t"),
                eta_pump=self.get_percent("eta_p"),
                reheat=reheat,
                mass_flow=parse_optional_float(self.vars["mass_flow"].get()),
            )

            result["cycle_name"] = self.loaded_cycle

            self.result = result
            self.show_results(result)
            self.draw_preview(result)

        except Exception as error:
            messagebox.showerror("Calculation error", str(error))

    def show_results(self, result):

        self.clear_results()

        for point, s in result["states"].items():
            self.tree.insert(
                "", tk.END,
                values=(
                    point,
                    f"{s['p'] / 100.0:.5g}",
                    f"{s['T'] - 273.15:.5g}",
                    f"{s['h']:.6g}",
                    f"{s['s']:.5g}",
                    "-" if s["x"] is None else f"{s['x']:.4f}",
                    f"{s['v']:.4g}",
                ),
            )

        self.result_text.insert("1.0", format_energy(result))

    def open_plot_window(self, kind="T-s"):

        if self.result is None:
            messagebox.showwarning(
                "No calculation",
                "Calculate state values before opening a diagram.",
            )
            return

        try:
            RankinePlotWindow(
                self, self.result, self.water, self.dome, kind=kind
            )
        except Exception as error:
            messagebox.showerror("Plot error", str(error))

    def export_results_csv(self):
        """Save the latest calculation result to a CSV file."""

        if self.result is None:
            messagebox.showwarning(
                "No calculation", "Calculate state values before exporting."
            )
            return

        default_name = (
            f"Rankine_{self.result['cycle_name'].replace(' ', '_')}_"
            f"{datetime.now():%Y%m%d_%H%M%S}.csv"
        )

        file_path = filedialog.asksaveasfilename(
            title="Export results to CSV",
            defaultextension=".csv",
            initialfile=default_name,
            filetypes=[("CSV files", "*.csv"), ("All files", "*.*")],
        )

        if not file_path:
            return

        try:
            # utf-8-sig lets Excel read the file correctly
            with open(
                file_path, "w", newline="", encoding="utf-8-sig"
            ) as file:
                writer = csv.writer(file)
                writer.writerow(["Section", "Quantity", "Unit", "Value"])
                writer.writerows(build_csv_rows(self.result))

            messagebox.showinfo(
                "Export complete", f"Results saved to:\n{file_path}"
            )

        except Exception as error:
            messagebox.showerror("Export error", str(error))


# ---------------------------------------------------------------------------
# Run application
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    set_macos_app_name(APP_NAME)

    app = RankineApp()
    app.mainloop()
