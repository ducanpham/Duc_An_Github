"""
DiRT Rally Telemetry Simulator
================================
Sends synthetic UDP packets mimicking DiRT Rally telemetry at ~60 Hz.

Use this to test the dashboard without having the game running.
It simulates a car cornering, accelerating, braking, and encountering
road surface bumps with realistic noise levels.

Usage:
    python telemetry_simulator.py          # default 60 Hz
    python telemetry_simulator.py --hz 30  # custom rate
"""

from __future__ import annotations

import argparse
import math
import random
import socket
import struct
import sys
import time


# ── DiRT Rally packet constants ──
NUM_FLOATS  = 66
PACKET_SIZE = NUM_FLOATS * 4       # 264 bytes

# Field indices (matching dirt_rally_telemetry.py)
IDX_TOTAL_TIME  = 0
IDX_LAP_TIME    = 1
IDX_LAP_DIST    = 2
IDX_TOTAL_DIST  = 3
IDX_POS_X       = 4
IDX_POS_Y       = 5
IDX_POS_Z       = 6
IDX_SPEED       = 7
IDX_VEL_X       = 8
IDX_VEL_Y       = 9
IDX_VEL_Z       = 10
IDX_LEFT_X      = 11
IDX_LEFT_Y      = 12
IDX_LEFT_Z      = 13
IDX_UP_X        = 14
IDX_UP_Y        = 15
IDX_UP_Z        = 16
IDX_THROTTLE    = 29
IDX_STEER       = 30
IDX_BRAKE       = 31
IDX_CLUTCH      = 32
IDX_GEAR        = 33
IDX_GFORCE_LAT  = 34
IDX_GFORCE_LON  = 35
IDX_CUR_LAP     = 36
IDX_RPM         = 37


def build_packet(t: float) -> bytes:
    """
    Generate one synthetic 264-byte DiRT Rally UDP packet.

    The simulated car follows a gentle slalom pattern with periodic
    braking zones, producing realistic acceleration and rotation signals
    with high-frequency noise overlaid (simulating road-surface vibration).
    """
    floats = [0.0] * NUM_FLOATS

    # ── Time ──
    floats[IDX_TOTAL_TIME] = t
    floats[IDX_LAP_TIME]   = t % 120.0   # 2-minute laps

    # ── Speed: 20–50 m/s with periodic braking ──
    base_speed = 35.0 + 15.0 * math.sin(0.05 * t)
    brake_factor = max(0.0, math.sin(0.3 * t))   # periodic braking
    speed = base_speed * (1.0 - 0.3 * brake_factor)
    floats[IDX_SPEED] = speed

    # ── Position (rough integration) ──
    floats[IDX_POS_X] = 20.0 * math.sin(0.04 * t)
    floats[IDX_POS_Y] = 2.0 * math.sin(0.15 * t)    # mild elevation
    floats[IDX_POS_Z] = speed * t * 0.01

    # ── Velocity (world frame) ──
    floats[IDX_VEL_X] = speed * math.sin(0.1 * t)
    floats[IDX_VEL_Y] = 1.5 * math.cos(0.15 * t) + 0.5 * math.sin(3.7 * t)
    floats[IDX_VEL_Z] = speed * math.cos(0.1 * t)

    # ── Orientation: left & up direction vectors ──
    # Simulate roll and yaw changing with time
    yaw   = 0.1 * math.sin(0.08 * t)
    roll  = 0.15 * math.sin(0.2 * t)
    pitch = 0.05 * math.sin(0.12 * t)

    # Simplified rotation matrices for left/up vectors
    cy, sy = math.cos(yaw),   math.sin(yaw)
    cr, sr = math.cos(roll),  math.sin(roll)
    cp, sp = math.cos(pitch), math.sin(pitch)

    # Left vector (car's local X-axis)
    floats[IDX_LEFT_X] =  cy * cr
    floats[IDX_LEFT_Y] =  sr
    floats[IDX_LEFT_Z] = -sy * cr

    # Up vector (car's local Y-axis)
    floats[IDX_UP_X] = -cy * sr * cp + sy * sp
    floats[IDX_UP_Y] =  cr * cp
    floats[IDX_UP_Z] =  sy * sr * cp + cy * sp

    # ── G-forces (in g-units) ──
    # Lateral: cornering force ≈ v²/R effect, plus road-surface noise
    floats[IDX_GFORCE_LAT] = (
        0.8 * math.sin(0.2 * t)          # cornering
        + 0.15 * math.sin(5.3 * t)       # bumps
        + 0.08 * random.gauss(0, 1)       # noise
    )

    # Longitudinal: braking / acceleration force
    floats[IDX_GFORCE_LON] = (
        -0.4 * brake_factor               # braking (negative = decel)
        + 0.3 * math.cos(0.05 * t)       # throttle waves
        + 0.12 * math.sin(4.1 * t)       # road
        + 0.06 * random.gauss(0, 1)       # noise
    )

    # ── Controls ──
    floats[IDX_THROTTLE] = max(0.0, min(1.0, 0.7 + 0.3 * math.cos(0.1 * t)))
    floats[IDX_BRAKE]    = max(0.0, min(1.0, brake_factor * 0.6))
    floats[IDX_STEER]    = math.sin(0.2 * t) * 0.4
    floats[IDX_CLUTCH]   = 0.0

    # ── Gear & RPM ──
    gear = min(6, max(1, int(speed / 12.0) + 1))
    floats[IDX_GEAR] = float(gear)
    floats[IDX_RPM]  = 2500.0 + 4500.0 * ((speed % 12.0) / 12.0)
    floats[IDX_CUR_LAP] = float(int(t / 120.0) + 1)

    # ── Suspension (decorative) ──
    for i in range(17, 21):
        floats[i] = 0.02 * math.sin(6.0 * t + i) + 0.005 * random.gauss(0, 1)
    for i in range(21, 25):
        floats[i] = 0.3 * math.sin(6.0 * t + i) + 0.1 * random.gauss(0, 1)

    # ── Wheel speeds ──
    for i in range(25, 29):
        floats[i] = speed + 0.5 * random.gauss(0, 1)

    return struct.pack(f"<{NUM_FLOATS}f", *floats)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="DiRT Rally telemetry simulator — sends fake UDP packets."
    )
    parser.add_argument("--ip",   default="127.0.0.1", help="Target IP")
    parser.add_argument("--port", type=int, default=20777, help="Target port")
    parser.add_argument("--hz",   type=int, default=60,    help="Packet rate")
    args = parser.parse_args()

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    dt   = 1.0 / args.hz
    t    = 0.0
    sent = 0

    print(f"[Simulator] Sending to {args.ip}:{args.port} @ {args.hz} Hz")
    print("[Simulator] Press Ctrl+C to stop.\n")

    try:
        while True:
            pkt = build_packet(t)
            sock.sendto(pkt, (args.ip, args.port))
            t += dt
            sent += 1
            if sent % args.hz == 0:
                sys.stdout.write(
                    f"\r  t={t:8.1f}s   packets={sent:>8,}   "
                    f"speed~{35 + 15 * math.sin(0.05 * t):5.1f} m/s"
                )
                sys.stdout.flush()
            time.sleep(dt)
    except KeyboardInterrupt:
        print(f"\n\n[Simulator] Stopped after {sent:,} packets.")
    finally:
        sock.close()


if __name__ == "__main__":
    main()
