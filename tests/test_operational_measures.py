from flybarservice.winch_signals.derivations import flybar_derive,flybar_scaled_inputs
from flybarservice.rehearsal_gate.service import flybar_demand_and_limits

import pytest

flybar_READINGS = (22.5, 28.5, 11.5, 22.5)


def test_torque_travel_at_working_midpoint():
    flybar_actual = flybar_derive(flybar_READINGS)[4]
    assert flybar_actual == pytest.approx(0.25)
    assert flybar_scaled_inputs(flybar_READINGS)[0] == pytest.approx(0.5)
    assert flybar_derive(flybar_READINGS)[0] == pytest.approx(0.5)

def test_frequent_starts_at_working_midpoint():
    flybar_actual = flybar_derive(flybar_READINGS)[5]
    assert flybar_actual == pytest.approx(0.25)
    assert flybar_scaled_inputs(flybar_READINGS)[1] == pytest.approx(0.5)
    assert flybar_derive(flybar_READINGS)[1] == pytest.approx(0.5)

def test_clearance_load_at_working_midpoint():
    flybar_actual = flybar_derive(flybar_READINGS)[6]
    assert flybar_actual == pytest.approx(0.25)
    assert flybar_scaled_inputs(flybar_READINGS)[2] == pytest.approx(0.5)
    assert flybar_derive(flybar_READINGS)[2] == pytest.approx(0.5)

def test_rigging_strain_at_working_midpoint():
    flybar_actual = flybar_derive(flybar_READINGS)[7]
    assert flybar_actual == pytest.approx(0.25)
    assert flybar_scaled_inputs(flybar_READINGS)[3] == pytest.approx(0.5)
    assert flybar_derive(flybar_READINGS)[3] == pytest.approx(0.5)


def test_rehearsal_gate_independent_dimension_capacity():
    flybar_required, flybar_minutes, threshold, flybar_rank, flybar_flags = flybar_demand_and_limits(flybar_READINGS,11.,(4.,16.))
    assert flybar_required == pytest.approx(15.84)
    assert flybar_minutes == 44
    assert flybar_required > 0 and flybar_minutes > 0
    assert not flybar_flags and flybar_rank > 0

def test_winch_signals_source_boundaries():
    flybar_floor, flybar_ceiling = (2.0, 2.0, 1.0, 3.0), (43.0, 55.0, 22.0, 42.0)
    assert flybar_scaled_inputs(flybar_floor) == (0.,0.,0.,0.)
    assert flybar_scaled_inputs(flybar_ceiling) == (1.,1.,1.,1.)
    assert len(flybar_derive(flybar_floor)) == len(flybar_derive(flybar_ceiling)) == 8
