"""Checks against a textbook example with the REAL CoolProp library.

Skipped when CoolProp is not installed. Reference values are from a
Cengel and Boles textbook example (simple ideal Rankine cycle, 3 MPa and
350 C, condenser 75 kPa); tolerance about 1 %.
"""

import pytest

from conftest import REAL_COOLPROP, load_program

pytestmark = pytest.mark.skipif(
    not REAL_COOLPROP, reason="real CoolProp is not installed"
)


def test_textbook_example():
    P = load_program()
    r = P.solve_rankine(P.Water(), p_boiler=3000.0, p_condenser=75.0,
                        T_turbine_in=350.0 + 273.15)
    assert r["states"][3]["h"] == pytest.approx(3116.0, rel=0.005)
    assert r["states"][4]["h"] == pytest.approx(2403.0, rel=0.005)
    assert r["states"][4]["x"] == pytest.approx(0.886, abs=0.005)
    assert r["eta"] == pytest.approx(0.260, abs=0.003)
