"""Suzuka lap model for the ERS planner exercise.

PROVIDED WITH THE EXERCISE. NOT PART OF THE REWRITE.

This file wraps the car model in scripts/qss_laptime.py and Verstappen's 2026
Suzuka qualifying lap (data/telemetry/2026_Japan_VER_Q.csv) so that a planner
can ask, one segment at a time, what happens to the car. The physics in step()
is the one-segment step of the original planner (scripts/ers_dp.py), unchanged:
friction-ellipse grip, power- or grip-limited drive, drag, the braking envelope,
and recovery under braking into the MGU-K (rear-axle share 0.42, at most
350 kW, efficiency 0.70).

Units: metres, seconds, m/s, joules.

    N_POINTS      points on the lap (699)
    N_SEGMENTS    segments (698); segment i goes from point i to point i + 1
    DIST[k]       distance of point k from point 0, in m
    V_START_NO_DEPLOYMENT    speed at point 0 with no deployment, in m/s
    V_START_NO_RECHARGE      speed at point 0 without recharge, in m/s
    V_START_WITH_RECHARGE    speed at point 0 with recharge, in m/s
                  Each one is the speed that closes that version's lap: the
                  lap ends at the speed it starts with (the original planner's
                  lap, for the two versions that deploy).
    E_START       battery at point 0, in J (full)
    E_MAX         battery capacity, in J (4 MJ)
    V_MAX         top speed of the model, in m/s
    REAL_LAP      Verstappen's real lap time from the same telemetry, in s

    step(i, v, deploy) -> (v_next, dt, e_spent, e_regen)
        i         segment number, 0 to N_SEGMENTS - 1
        v         speed at point i, in m/s (a float)
        deploy    True to deploy the MGU-K on segment i, False not to
        v_next    speed at point i + 1, in m/s, already limited by braking
                  and by the top speed
        dt        time to cover segment i, in s
        e_spent   energy the MGU-K takes from the battery on segment i, in J
                  (0 when deploy is False)
        e_regen   energy braking offers back to the battery on segment i, in J,
                  before any capacity limit (0 when deploy is True)

step() does not know the battery: it never checks or changes a charge.

Run it from the repository root to see the numbers above:
    python ers_planner/lap_model.py
"""
import math
import os
import sys

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_ROOT, "scripts"))
os.environ.setdefault("MPLBACKEND", "Agg")  # qss_laptime imports matplotlib

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import qss_laptime as q  # noqa: E402

_TIRE = "pacejka"
_TELEMETRY = os.path.join(_ROOT, "data", "telemetry", "2026_Japan_VER_Q.csv")
_ETA_REGEN = 0.70
_REAR_BRAKE_SHARE = 0.42

if not os.path.exists(_TELEMETRY):
    raise FileNotFoundError(
        f"{_TELEMETRY} is missing. The telemetry is not in the repository "
        "(data/telemetry/ is ignored); it is fetched locally with FastF1.")

_m = q.compute_metrics(pd.read_csv(_TELEMETRY), tire=_TIRE)
_dist = _m["dist"]
_ds = np.diff(_dist)
_kappa = _m["kappa"]
_straight = _m["straight"]
_v_back = _m["v_back"]

N_POINTS = len(_dist)
N_SEGMENTS = N_POINTS - 1
DIST = [float(d - _dist[0]) for d in _dist]
V_START_NO_DEPLOYMENT = 70.961
V_START_NO_RECHARGE = 71.505
V_START_WITH_RECHARGE = 73.944
E_MAX = float(q.ENERGY_ERS_PER_LAP)
E_START = E_MAX
V_MAX = float(q.V_CAP)
REAL_LAP = float(_m["t_real"])


def step(i, v, deploy):
    if not 0 <= i < N_SEGMENTS:
        raise IndexError(f"segment {i} is outside 0 to {N_SEGMENTS - 1}")
    kappa_i = _kappa[i]
    straight_i = bool(_straight[i])
    ds_i = _ds[i]

    a_lat = v * v * abs(kappa_i)
    ay_max = q.grip_accel_lat(v, _TIRE)
    ax_max = q.grip_accel_long(v, _TIRE)
    r = min(1.0, a_lat / max(ay_max, 1e-9))
    a_long = ax_max * math.sqrt(max(0.0, 1.0 - r * r))
    taper = q.mguk_taper(v)
    p_wheels = q.P_ICE + (q.P_ERS * q.ETA_ERS * taper if deploy else 0.0)
    a_drive = min(q.F_DRIVE, p_wheels / max(v, 1.0)) / q.M
    a_tire = min(a_long, a_drive)
    a_accel = max(0.0, a_tire - q.drag(v, straight_i) / q.M)
    v_next = math.sqrt(v * v + 2.0 * a_accel * ds_i)
    v_next = float(min(v_next, _v_back[i + 1], q.V_CAP))
    dt = float(ds_i / max(0.5 * (v + v_next), 1.0))

    if deploy:
        return v_next, dt, float(q.P_ERS * taper * dt), 0.0

    v_mid = 0.5 * (v + v_next)
    a_dec = max(0.0, (v * v - v_next * v_next) / (2.0 * ds_i))
    a_brk = max(0.0, a_dec - q.drag(v_mid, straight_i) / q.M)
    p_rear = _REAR_BRAKE_SHARE * q.M * a_brk * v_mid
    return v_next, dt, 0.0, float(min(p_rear, q.P_ERS) * _ETA_REGEN * dt)


if __name__ == "__main__":
    print(f"points {N_POINTS}, segments {N_SEGMENTS}, lap length {DIST[-1]:.2f} m")
    print(f"V_START_NO_DEPLOYMENT {V_START_NO_DEPLOYMENT}, V_START_NO_RECHARGE "
          f"{V_START_NO_RECHARGE}, V_START_WITH_RECHARGE {V_START_WITH_RECHARGE} m/s")
    print(f"E_START {E_START / 1e6:.1f} MJ, E_MAX {E_MAX / 1e6:.1f} MJ, V_MAX {V_MAX} m/s")
    print(f"REAL_LAP {REAL_LAP:.3f} s")
    for deploy in (False, True):
        v_next, dt, e_spent, e_regen = step(0, V_START_WITH_RECHARGE, deploy)
        print(f"step(0, {V_START_WITH_RECHARGE}, {deploy}) -> v_next {v_next:.4f} m/s, "
              f"dt {dt:.6f} s, e_spent {e_spent:.1f} J, e_regen {e_regen:.1f} J")
