"""
DiRT Rally — Real-Time Telemetry Dashboard
============================================
A production-ready, object-oriented Python application that captures UDP
telemetry data from DiRT Rally, processes kinematic signals using digital
filters in real-time, and visualizes both raw and filtered data on a
professional dark-themed dashboard.

Architecture:
    Thread A  — High-frequency UDP packet ingestion, decoding, & filtering
    Thread B  — PyQt GUI event loop and PyQtGraph real-time plotting

Dependencies:
    PyQt6, pyqtgraph, numpy

Usage:
    1. Enable UDP telemetry in DiRT Rally
       (hardware_settings_config.xml → <udp enabled="true" ... port="20777" />)
    2. Run:  python dirt_rally_telemetry.py
    3. Start driving — data streams to the dashboard in real-time.
"""

from __future__ import annotations

import sys
import csv
import os
import struct
import socket
import math
import time
import threading
import collections
import numpy as np
from datetime import datetime
from queue import Queue, Empty
from dataclasses import dataclass
from typing import Optional, List, Deque

# ---------------------------------------------------------------------------
#  Cross-version PyQt import (PyQt6 preferred, PyQt5 fallback)
# ---------------------------------------------------------------------------
try:
    from PyQt6.QtWidgets import (
        QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
        QLabel, QComboBox, QDoubleSpinBox, QFrame, QSplitter, QStatusBar,
    )
    from PyQt6.QtCore import QTimer, Qt
    from PyQt6.QtGui import QFont, QPalette, QColor
    _PYQT6 = True
except ImportError:
    from PyQt5.QtWidgets import (  # type: ignore[no-redef]
        QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
        QLabel, QComboBox, QDoubleSpinBox, QFrame, QSplitter, QStatusBar,
    )
    from PyQt5.QtCore import QTimer, Qt  # type: ignore[no-redef]
    from PyQt5.QtGui import QFont, QPalette, QColor  # type: ignore[no-redef]
    _PYQT6 = False

import pyqtgraph as pg


# ═══════════════════════════════════════════════════════════════════════════════
#                           CONFIGURATION
# ═══════════════════════════════════════════════════════════════════════════════

UDP_IP:   str   = "127.0.0.1"
UDP_PORT: int   = 20777
PACKET_SIZE: int = 264              # 66 floats × 4 bytes each
NUM_FLOATS: int  = 66               # DiRT Rally packet = 66 × float32

SAMPLE_RATE_HZ: float = 60.0       # DiRT Rally transmits ~60 packets/sec
ROLLING_WINDOW_SEC: int = 12        # Seconds of history on the time-axis
ROLLING_WINDOW_N: int = int(ROLLING_WINDOW_SEC * SAMPLE_RATE_HZ)

QUEUE_MAX_SIZE: int = 2000          # Thread-safe queue ceiling
GUI_REFRESH_MS: int = 33            # ≈30 FPS for plot redraws

GRAVITY: float = 9.80665            # m/s²


# ═══════════════════════════════════════════════════════════════════════════════
#  DiRT Rally UDP Packet Format — Float-Index Mapping
# ═══════════════════════════════════════════════════════════════════════════════
#
#  The packet is 264 bytes: 66 sequential little-endian IEEE-754 float32 values.
#
#  Index │ Field                       │ Unit / Range
#  ──────┼─────────────────────────────┼──────────────────────
#    0   │ Total elapsed time          │ seconds
#    1   │ Lap time                    │ seconds
#    2   │ Lap distance                │ metres
#    3   │ Total distance              │ metres
#    4   │ World position X            │ metres
#    5   │ World position Y (up)       │ metres
#    6   │ World position Z            │ metres
#    7   │ Speed                       │ m/s
#    8   │ World velocity X            │ m/s
#    9   │ World velocity Y            │ m/s
#   10   │ World velocity Z            │ m/s
#   11   │ Left-direction vector X     │ unit (defines car's local X / roll)
#   12   │ Left-direction vector Y     │ unit
#   13   │ Left-direction vector Z     │ unit
#   14   │ Up-direction vector X       │ unit (defines car's local Y / pitch)
#   15   │ Up-direction vector Y       │ unit
#   16   │ Up-direction vector Z       │ unit
#  17–20 │ Suspension pos: RL,RR,FL,FR │ metres
#  21–24 │ Suspension vel: RL,RR,FL,FR │ m/s
#  25–28 │ Wheel speed:   RL,RR,FL,FR │ m/s
#   29   │ Throttle                    │ 0.0 → 1.0
#   30   │ Steering                    │ –1.0 → +1.0
#   31   │ Brake                       │ 0.0 → 1.0
#   32   │ Clutch                      │ 0.0 → 1.0
#   33   │ Gear                        │ 0 = N, 1–6 forward, 10 = R
#   34   │ G-force lateral             │ g  (≈ local-X accel / GRAVITY)
#   35   │ G-force longitudinal        │ g  (≈ local-Z accel / GRAVITY)
#   36   │ Current lap number          │ integer (as float)
#   37   │ Engine RPM                  │ rev/min
#  38–65 │ (remaining telemetry)       │ —
#
#  Angular velocities (roll / pitch / yaw rates) are NOT transmitted directly.
#  We derive them from frame-to-frame orientation-vector differences.
# ═══════════════════════════════════════════════════════════════════════════════

IDX_TOTAL_TIME  = 0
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
IDX_BRAKE       = 31
IDX_GEAR        = 33
IDX_GFORCE_LAT  = 34       # Lateral  g-force  → Sway  (local X)
IDX_GFORCE_LON  = 35       # Longitudinal g-force → Surge (local Z)
IDX_RPM         = 37


# ═══════════════════════════════════════════════════════════════════════════════
#                         DATA STRUCTURES
# ═══════════════════════════════════════════════════════════════════════════════

@dataclass
class TelemetryFrame:
    """Single decoded & processed telemetry snapshot from one UDP packet."""

    timestamp: float = 0.0          # Game elapsed time (s)
    speed:     float = 0.0          # m/s

    # --- Raw body-frame accelerations (m/s²) ---
    accel_x: float = 0.0            # Lateral   (Sway)
    accel_y: float = 0.0            # Vertical  (Heave)
    accel_z: float = 0.0            # Longitudinal (Surge)

    # --- Raw angular velocities (rad/s), derived ---
    gyro_roll:  float = 0.0
    gyro_pitch: float = 0.0
    gyro_yaw:   float = 0.0

    # --- Filtered copies ---
    filt_accel_x: float = 0.0
    filt_accel_y: float = 0.0
    filt_accel_z: float = 0.0
    filt_gyro_roll:  float = 0.0
    filt_gyro_pitch: float = 0.0
    filt_gyro_yaw:   float = 0.0

    # --- Auxiliary HUD data ---
    gear:     int   = 0
    rpm:      float = 0.0
    throttle: float = 0.0
    brake:    float = 0.0


# ═══════════════════════════════════════════════════════════════════════════════
#               DIGITAL SIGNAL PROCESSING (DSP) MODULE
# ═══════════════════════════════════════════════════════════════════════════════

class ButterworthLPF2:
    """
    Second-Order (Biquad) Butterworth Low-Pass Filter.

    Processes one sample at a time in real-time using the
    **Direct Form II Transposed** structure for optimal numerical stability.

    ── Analog Prototype ──────────────────────────────────────────────────────
        H(s) = ω₀² / (s² + √2·ω₀·s + ω₀²)

    where ω₀ = 2π·Fc is the angular cutoff frequency.

    ── Bilinear Transform ────────────────────────────────────────────────────
    We map s → (2Fs)(z−1)/(z+1) with **pre-warping** to align the digital
    –3 dB point exactly with the desired analog cutoff:

        ω_a = 2·Fs · tan(π·Fc / Fs)

    Resulting difference equation (normalised):

        y[n] = b₀·x[n] + b₁·x[n−1] + b₂·x[n−2]
                         − a₁·y[n−1] − a₂·y[n−2]

    Coefficients (K = 2·Fs, ω = ω_a):

        D  = K² + √2·K·ω + ω²
        b₀ = ω² / D
        b₁ = 2·ω² / D
        b₂ = ω² / D
        a₁ = 2·(ω² − K²) / D
        a₂ = (K² − √2·K·ω + ω²) / D
    """

    def __init__(self, cutoff_hz: float, sample_rate_hz: float) -> None:
        self._cutoff: float = cutoff_hz
        self._fs: float = sample_rate_hz
        # Biquad coefficients
        self._b0: float = 0.0
        self._b1: float = 0.0
        self._b2: float = 0.0
        self._a1: float = 0.0
        self._a2: float = 0.0
        # Direct Form II Transposed state variables
        self._w1: float = 0.0
        self._w2: float = 0.0
        self._compute_coefficients()

    # ---- coefficient computation ----

    def _compute_coefficients(self) -> None:
        """Recompute biquad coefficients from current Fc and Fs."""
        Fs = self._fs
        Fc = min(self._cutoff, Fs / 2.0 - 0.01)   # clamp below Nyquist

        K: float = 2.0 * Fs                         # bilinear constant
        omega: float = 2.0 * Fs * math.tan(math.pi * Fc / Fs)  # pre-warped ω
        sqrt2: float = math.sqrt(2.0)

        K2  = K * K
        w2  = omega * omega
        Kw  = sqrt2 * K * omega
        D   = K2 + Kw + w2                         # normalisation denominator

        self._b0 = w2 / D
        self._b1 = 2.0 * w2 / D
        self._b2 = w2 / D
        self._a1 = 2.0 * (w2 - K2) / D
        self._a2 = (K2 - Kw + w2) / D

    # ---- sample-by-sample processing ----

    def process(self, x: float) -> float:
        """
        Filter one input sample and return the output.

        Direct Form II Transposed implementation:
            y[n]  = b₀·x[n] + w₁
            w₁    = b₁·x[n] − a₁·y[n] + w₂
            w₂    = b₂·x[n] − a₂·y[n]
        """
        y = self._b0 * x + self._w1
        self._w1 = self._b1 * x - self._a1 * y + self._w2
        self._w2 = self._b2 * x - self._a2 * y
        return y

    def reset(self) -> None:
        """Zero-out internal state (e.g., on session restart)."""
        self._w1 = 0.0
        self._w2 = 0.0

    def update_cutoff(self, cutoff_hz: float) -> None:
        """Change the cutoff frequency and recompute coefficients."""
        self._cutoff = cutoff_hz
        self._compute_coefficients()
        self.reset()


class MovingAverageFilter:
    """
    Simple Moving Average (SMA / Box-car) Filter.

    Computes the unweighted mean of the last *N* samples:

        y[n] = (1/N) · Σ_{k=0}^{N-1} x[n−k]

    This is equivalent to a FIR filter whose taps are all 1/N.
    Approximate –3 dB cutoff:  Fc ≈ 0.443 · Fs / N

    A running-sum accumulator gives O(1) per sample.
    """

    def __init__(self, window_size: int) -> None:
        self._N: int = max(1, window_size)
        self._buf: Deque[float] = collections.deque(maxlen=self._N)
        self._sum: float = 0.0

    def process(self, x: float) -> float:
        """Process one sample; returns the current moving average."""
        if len(self._buf) == self._N:
            self._sum -= self._buf[0]           # subtract oldest value
        self._buf.append(x)
        self._sum += x
        return self._sum / len(self._buf)

    def reset(self) -> None:
        self._buf.clear()
        self._sum = 0.0

    def update_window(self, window_size: int) -> None:
        """Resize the window and reset."""
        self._N = max(1, window_size)
        self._buf = collections.deque(maxlen=self._N)
        self._sum = 0.0


class FilterBank:
    """
    Manages a bank of 6 parallel filter instances — one per DOF channel:
        accel_x, accel_y, accel_z, gyro_roll, gyro_pitch, gyro_yaw

    Supports hot-swapping between Butterworth and Moving Average modes.
    """

    CHANNELS = (
        "accel_x", "accel_y", "accel_z",
        "gyro_roll", "gyro_pitch", "gyro_yaw",
    )

    def __init__(
        self,
        filter_type: str = "butterworth",
        cutoff_hz: float = 5.0,
        sample_rate_hz: float = SAMPLE_RATE_HZ,
        window_size: int = 10,
    ) -> None:
        self._type = filter_type
        self._cutoff = cutoff_hz
        self._fs = sample_rate_hz
        self._win = window_size
        self._filters: dict = {}
        self._build()

    def _build(self) -> None:
        for ch in self.CHANNELS:
            if self._type == "butterworth":
                self._filters[ch] = ButterworthLPF2(self._cutoff, self._fs)
            else:
                self._filters[ch] = MovingAverageFilter(self._win)

    # ---- per-sample API ----

    def process(self, channel: str, value: float) -> float:
        return self._filters[channel].process(value)

    def reset_all(self) -> None:
        for f in self._filters.values():
            f.reset()

    # ---- hot-reconfiguration ----

    def set_type(self, filter_type: str, cutoff_hz: float = 5.0,
                 window_size: int = 10) -> None:
        self._type = filter_type
        self._cutoff = cutoff_hz
        self._win = window_size
        self._build()

    def update_cutoff(self, cutoff_hz: float) -> None:
        self._cutoff = cutoff_hz
        if self._type == "butterworth":
            for f in self._filters.values():
                f.update_cutoff(cutoff_hz)  # type: ignore[attr-defined]

    def update_window(self, window_size: int) -> None:
        self._win = window_size
        if self._type == "moving_average":
            for f in self._filters.values():
                f.update_window(window_size)  # type: ignore[attr-defined]


# ═══════════════════════════════════════════════════════════════════════════════
#                     PACKET DECODER
# ═══════════════════════════════════════════════════════════════════════════════

class PacketDecoder:
    """
    Decodes raw 264-byte UDP payloads from DiRT Rally into TelemetryFrame
    objects.  Also **derives** angular velocities by finite-differencing
    Euler angles extracted from the car's orientation vectors each frame.

    Euler angle extraction from the body-frame basis vectors:
        forward = left × up              (cross product)
        roll    = atan2(left_y, up_y)     (rotation about forward axis)
        pitch   = asin(clamp(−fwd_y))     (rotation about left axis)
        yaw     = atan2(fwd_x, fwd_z)    (rotation about up/gravity axis)

    Angular velocity ≈ Δθ · Fs   (first-order finite difference)
    with 2π-unwrapping to avoid discontinuities at ±π.
    """

    def __init__(self, sample_rate: float = SAMPLE_RATE_HZ) -> None:
        self._fs = sample_rate
        self._prev_roll:  float = 0.0
        self._prev_pitch: float = 0.0
        self._prev_yaw:   float = 0.0
        self._prev_vel_y: float = 0.0
        self._has_prev: bool = False

    def decode(self, data: bytes) -> Optional[TelemetryFrame]:
        """
        Decode one UDP packet → TelemetryFrame.

        Returns None on malformed / short packets.
        """
        if len(data) < PACKET_SIZE:
            return None

        try:
            # '<' = little-endian, '66f' = 66 × float32
            f = struct.unpack("<66f", data[:PACKET_SIZE])
        except struct.error:
            return None

        frame = TelemetryFrame()
        frame.timestamp = f[IDX_TOTAL_TIME]
        frame.speed     = f[IDX_SPEED]

        # ── Linear accelerations (body frame, m/s²) ──
        # Lateral & longitudinal come directly from the g-force fields,
        # converted from g-units to m/s².
        frame.accel_x = f[IDX_GFORCE_LAT] * GRAVITY     # Sway   (left +)
        frame.accel_z = f[IDX_GFORCE_LON] * GRAVITY     # Surge  (forward +)

        # Vertical acceleration is derived from world-frame Y-velocity
        # via finite difference:  a_y ≈ (v_y[n] − v_y[n−1]) × Fs
        vel_y = f[IDX_VEL_Y]
        if self._has_prev:
            frame.accel_y = (vel_y - self._prev_vel_y) * self._fs
        else:
            frame.accel_y = 0.0
        self._prev_vel_y = vel_y

        # ── Angular velocities (derived from orientation vectors) ──
        lx, ly, lz = f[IDX_LEFT_X], f[IDX_LEFT_Y], f[IDX_LEFT_Z]
        ux, uy, uz = f[IDX_UP_X],   f[IDX_UP_Y],   f[IDX_UP_Z]

        # Forward = Left × Up  (right-hand cross product)
        fx = ly * uz - lz * uy
        fy = lz * ux - lx * uz
        fz = lx * uy - ly * ux

        roll  = math.atan2(ly, uy)
        pitch = math.asin(max(-1.0, min(1.0, -fy)))
        yaw   = math.atan2(fx, fz)

        if self._has_prev:
            frame.gyro_roll  = self._unwrap(roll,  self._prev_roll)  * self._fs
            frame.gyro_pitch = self._unwrap(pitch, self._prev_pitch) * self._fs
            frame.gyro_yaw   = self._unwrap(yaw,   self._prev_yaw)  * self._fs

        self._prev_roll  = roll
        self._prev_pitch = pitch
        self._prev_yaw   = yaw
        self._has_prev   = True

        # ── Auxiliary ──
        frame.gear     = int(f[IDX_GEAR])
        frame.rpm      = f[IDX_RPM]
        frame.throttle = f[IDX_THROTTLE]
        frame.brake    = f[IDX_BRAKE]

        return frame

    @staticmethod
    def _unwrap(curr: float, prev: float) -> float:
        """Angle difference with 2π unwrapping for ±π discontinuities."""
        d = curr - prev
        if d > math.pi:
            d -= 2.0 * math.pi
        elif d < -math.pi:
            d += 2.0 * math.pi
        return d

    def reset(self) -> None:
        """Reset state for a new driving session."""
        self._has_prev = False
        self._prev_roll = self._prev_pitch = self._prev_yaw = 0.0
        self._prev_vel_y = 0.0


# ═══════════════════════════════════════════════════════════════════════════════
#            THREAD A — UDP TELEMETRY RECEIVER
# ═══════════════════════════════════════════════════════════════════════════════

class TelemetryReceiver(threading.Thread):
    """
    High-frequency UDP ingestion thread.

    Lifecycle:
        1. Bind a UDP socket on (UDP_IP, UDP_PORT).
        2. In a tight loop: receive → decode → filter → enqueue.
        3. On stop(): break the loop and release the socket.

    The thread pushes TelemetryFrame objects into a thread-safe Queue
    consumed by the GUI thread.
    """

    def __init__(
        self,
        data_queue: Queue,
        filter_bank: FilterBank,
        ip: str = UDP_IP,
        port: int = UDP_PORT,
    ) -> None:
        super().__init__(daemon=True, name="TelemetryRxThread")
        self._ip = ip
        self._port = port
        self._queue = data_queue
        self._filters = filter_bank
        self._decoder = PacketDecoder()
        self._running = threading.Event()
        self._running.set()
        self._sock: Optional[socket.socket] = None
        self._lock = threading.Lock()       # protects filter-bank mutation

        # Diagnostics
        self._rx_count: int = 0
        self._drop_count: int = 0

    # ---- thread entry point ----

    def run(self) -> None:
        try:
            self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self._sock.bind((self._ip, self._port))
            self._sock.settimeout(0.1)      # 100 ms → allows clean shutdown checks
        except OSError as exc:
            print(f"[Receiver] Socket bind failed on {self._ip}:{self._port} - {exc}")
            return

        print(f"[Receiver] OK - Listening on {self._ip}:{self._port}")

        while self._running.is_set():
            # ── receive ──
            try:
                data, _ = self._sock.recvfrom(PACKET_SIZE + 64)
            except socket.timeout:
                continue
            except OSError:
                break

            # ── decode ──
            frame = self._decoder.decode(data)
            if frame is None:
                self._drop_count += 1
                continue

            # ── filter (under lock so GUI can hot-swap filter params) ──
            with self._lock:
                frame.filt_accel_x    = self._filters.process("accel_x",    frame.accel_x)
                frame.filt_accel_y    = self._filters.process("accel_y",    frame.accel_y)
                frame.filt_accel_z    = self._filters.process("accel_z",    frame.accel_z)
                frame.filt_gyro_roll  = self._filters.process("gyro_roll",  frame.gyro_roll)
                frame.filt_gyro_pitch = self._filters.process("gyro_pitch", frame.gyro_pitch)
                frame.filt_gyro_yaw   = self._filters.process("gyro_yaw",   frame.gyro_yaw)

            self._rx_count += 1

            # ── enqueue (non-blocking; drop oldest on overflow) ──
            if self._queue.full():
                try:
                    self._queue.get_nowait()
                except Empty:
                    pass
            try:
                self._queue.put_nowait(frame)
            except Exception:
                pass  # last resort — discard

        # cleanup
        if self._sock:
            self._sock.close()
            self._sock = None
        print(f"[Receiver] Stopped.  rx={self._rx_count}  dropped={self._drop_count}")

    # ---- control API (called from GUI thread) ----

    def stop(self) -> None:
        self._running.clear()

    @property
    def filter_lock(self) -> threading.Lock:
        """Expose lock so the GUI can safely mutate filter parameters."""
        return self._lock

    @property
    def rx_count(self) -> int:
        return self._rx_count

    @property
    def drop_count(self) -> int:
        return self._drop_count


# ═══════════════════════════════════════════════════════════════════════════════
#        THREAD B — REAL-TIME DASHBOARD  (PyQt main thread)
# ═══════════════════════════════════════════════════════════════════════════════

class TelemetryDashboard(QMainWindow):
    """
    Professional dark-themed real-time telemetry dashboard.

    Layout:
        ┌──────────────── Header (speed / gear / RPM / packet count) ──────┐
        ├──────────────── Controls (filter type, Fc, MA window)  ──────────┤
        ├──────────────── Plot 1: Linear Accelerations  ───────────────────┤
        │                  Raw (dotted) vs Filtered (solid)                │
        ├──────────────── Plot 2: Angular Velocities    ───────────────────┤
        │                  Raw (dotted) vs Filtered (solid)                │
        └──────────────── Status Bar ──────────────────────────────────────┘
    """

    # Vibrant, perceptually distinct colours on dark backgrounds
    C = {
        "ax": "#FF6B6B",       # Coral — Lateral / Sway
        "ay": "#4ECB71",       # Emerald — Vertical / Heave
        "az": "#4DA6FF",       # Sky Blue — Longitudinal / Surge
        "gr": "#FFD93D",       # Amber — Roll rate
        "gp": "#C084FC",       # Purple — Pitch rate
        "gy": "#22D3EE",       # Cyan — Yaw rate
    }

    def __init__(
        self,
        data_queue: Queue,
        filter_bank: FilterBank,
        receiver: TelemetryReceiver,
    ) -> None:
        super().__init__()
        self._q = data_queue
        self._fb = filter_bank
        self._rx = receiver

        N = ROLLING_WINDOW_N
        self._n = 0                         # total samples ingested

        # ── Rolling circular buffers (numpy) ──
        self._t   = np.zeros(N)             # relative time axis
        self._rax = np.zeros(N);  self._fax = np.zeros(N)
        self._ray = np.zeros(N);  self._fay = np.zeros(N)
        self._raz = np.zeros(N);  self._faz = np.zeros(N)
        self._rgr = np.zeros(N);  self._fgr = np.zeros(N)
        self._rgp = np.zeros(N);  self._fgp = np.zeros(N)
        self._rgy = np.zeros(N);  self._fgy = np.zeros(N)

        self._speed = 0.0
        self._gear  = 0
        self._rpm   = 0.0
        self._t0: Optional[float] = None    # first-packet timestamp

        # ── Full session accumulator for CSV export ──
        self._all_frames: List[TelemetryFrame] = []
        self._session_start = datetime.now()

        self._init_window()
        self._init_ui()
        self._init_plots()
        self._init_timer()

    # ------------------------------------------------------------------ #
    #                          WINDOW SETUP                                #
    # ------------------------------------------------------------------ #

    def _init_window(self) -> None:
        self.setWindowTitle("DiRT Rally — Real-Time Telemetry Dashboard")
        self.setMinimumSize(1280, 720)
        self.resize(1600, 920)

        pal = QPalette()
        bg    = QColor(14, 14, 22)
        base  = QColor(22, 22, 34)
        txt   = QColor(210, 210, 225)
        hl    = QColor(77, 166, 255)
        pal.setColor(QPalette.ColorRole.Window, bg)
        pal.setColor(QPalette.ColorRole.WindowText, txt)
        pal.setColor(QPalette.ColorRole.Base, base)
        pal.setColor(QPalette.ColorRole.AlternateBase, bg)
        pal.setColor(QPalette.ColorRole.Text, txt)
        pal.setColor(QPalette.ColorRole.Button, base)
        pal.setColor(QPalette.ColorRole.ButtonText, txt)
        pal.setColor(QPalette.ColorRole.Highlight, hl)
        pal.setColor(QPalette.ColorRole.HighlightedText, QColor(0, 0, 0))
        pal.setColor(QPalette.ColorRole.ToolTipBase, base)
        pal.setColor(QPalette.ColorRole.ToolTipText, txt)
        self.setPalette(pal)

    # ------------------------------------------------------------------ #
    #                          UI LAYOUT                                   #
    # ------------------------------------------------------------------ #

    def _init_ui(self) -> None:
        root = QWidget()
        self.setCentralWidget(root)
        vbox = QVBoxLayout(root)
        vbox.setContentsMargins(10, 6, 10, 6)
        vbox.setSpacing(6)

        # ── Header ──
        hdr = QFrame()
        hdr.setStyleSheet(
            "QFrame {"
            "  background: qlineargradient(x1:0,y1:0,x2:1,y2:0,"
            "      stop:0 rgba(77,166,255,35), stop:1 rgba(192,132,252,35));"
            "  border-radius: 8px;"
            "}"
        )
        hl = QHBoxLayout(hdr)
        hl.setContentsMargins(14, 4, 14, 4)

        title = QLabel("DiRT RALLY  TELEMETRY")
        title.setFont(QFont("Segoe UI", 15, QFont.Weight.Bold))
        title.setStyleSheet("color:#E0E0F0;")
        hl.addWidget(title)
        hl.addStretch()

        self._stat_speed  = self._make_stat("SPEED",   "— km/h")
        self._stat_gear   = self._make_stat("GEAR",    "N")
        self._stat_rpm    = self._make_stat("RPM",     "—")
        self._stat_pkts   = self._make_stat("PACKETS", "0")
        for w in (self._stat_speed, self._stat_gear,
                  self._stat_rpm, self._stat_pkts):
            hl.addWidget(w)
        vbox.addWidget(hdr)

        # ── Controls ──
        ctrl = QFrame()
        ctrl.setStyleSheet(
            "QFrame{background:rgba(22,22,34,220);border-radius:6px;padding:2px;}"
            "QLabel{color:#9999BB;font-size:11px;}"
            "QComboBox,QDoubleSpinBox{"
            "  background:#16162A;color:#D2D2E0;border:1px solid #33334A;"
            "  border-radius:4px;padding:3px 8px;min-width:110px;}"
            "QComboBox:hover,QDoubleSpinBox:hover{border-color:#4DA6FF;}"
            "QComboBox::drop-down{border:none;}"
            "QComboBox QAbstractItemView{background:#16162A;color:#D2D2E0;"
            "  selection-background-color:#4DA6FF;}"
        )
        cl = QHBoxLayout(ctrl)
        cl.setContentsMargins(14, 4, 14, 4)

        cl.addWidget(QLabel("Filter:"))
        self._cmb_filt = QComboBox()
        self._cmb_filt.addItems(["Butterworth LPF (2nd order)", "Moving Average"])
        self._cmb_filt.currentIndexChanged.connect(self._on_filter_type)
        cl.addWidget(self._cmb_filt)

        cl.addSpacing(18)
        cl.addWidget(QLabel("Cutoff (Hz):"))
        self._spn_fc = QDoubleSpinBox()
        self._spn_fc.setRange(0.5, 25.0)
        self._spn_fc.setValue(5.0)
        self._spn_fc.setSingleStep(0.5)
        self._spn_fc.setDecimals(1)
        self._spn_fc.valueChanged.connect(self._on_cutoff)
        cl.addWidget(self._spn_fc)

        cl.addSpacing(18)
        cl.addWidget(QLabel("MA Window:"))
        self._spn_win = QDoubleSpinBox()
        self._spn_win.setRange(2, 60)
        self._spn_win.setValue(10)
        self._spn_win.setSingleStep(1)
        self._spn_win.setDecimals(0)
        self._spn_win.setEnabled(False)
        self._spn_win.valueChanged.connect(self._on_window)
        cl.addWidget(self._spn_win)

        cl.addStretch()

        # Legend hint
        legend_lbl = QLabel("—— Filtered    ···· Raw")
        legend_lbl.setStyleSheet("color:#7777AA;font-size:11px;font-family:Consolas;")
        cl.addWidget(legend_lbl)

        vbox.addWidget(ctrl)

        # ── Plot area (vertical splitter) ──
        self._splitter = QSplitter(Qt.Orientation.Vertical)
        self._splitter.setStyleSheet(
            "QSplitter::handle{background:#2A2A3E;height:3px;}"
        )
        vbox.addWidget(self._splitter, stretch=1)

        # ── Status bar ──
        self._status = QStatusBar()
        self._status.setStyleSheet(
            "QStatusBar{background:#0E0E16;color:#6666AA;font-size:10px;}"
        )
        self.setStatusBar(self._status)
        self._status.showMessage(
            f"Awaiting telemetry on {UDP_IP}:{UDP_PORT}  |  "
            f"Fs~{SAMPLE_RATE_HZ:.0f} Hz  |  "
            f"Window={ROLLING_WINDOW_SEC}s"
        )

    def _make_stat(self, title: str, default: str) -> QFrame:
        """Create a compact stat-badge for the header bar."""
        f = QFrame()
        f.setStyleSheet(
            "QFrame{background:rgba(255,255,255,6);border-radius:6px;padding:2px 10px;}"
        )
        v = QVBoxLayout(f)
        v.setContentsMargins(6, 1, 6, 1)
        v.setSpacing(0)

        t = QLabel(title)
        t.setFont(QFont("Segoe UI", 7, QFont.Weight.Normal))
        t.setStyleSheet("color:#7777AA;")
        t.setAlignment(Qt.AlignmentFlag.AlignCenter)
        v.addWidget(t)

        val = QLabel(default)
        val.setFont(QFont("Segoe UI", 13, QFont.Weight.Bold))
        val.setStyleSheet("color:#E0E0F0;")
        val.setAlignment(Qt.AlignmentFlag.AlignCenter)
        v.addWidget(val)

        f._val = val  # stash reference for quick updates
        return f

    # ------------------------------------------------------------------ #
    #                        PLOT INITIALISATION                           #
    # ------------------------------------------------------------------ #

    def _init_plots(self) -> None:
        pg.setConfigOptions(antialias=True, useOpenGL=False)

        # Helper lambdas for pen styles
        dot   = lambda c: pg.mkPen(color=c, width=1.2,
                                   style=Qt.PenStyle.DotLine)
        solid = lambda c: pg.mkPen(color=c, width=2.4)

        # ── Plot 1: Linear Accelerations ──
        self._p1 = pg.PlotWidget()
        self._style_plot(self._p1, "Linear Accelerations",
                         "Time (s)", "Acceleration (m/s²)")

        self._p1.addLegend(offset=(10, 5), labelTextColor="#BBBBDD",
                           labelTextSize="9pt",
                           brush=pg.mkBrush(14, 14, 22, 180))

        self._c_raz = self._p1.plot(pen=dot(self.C["az"]),   name="Surge / Z (raw)")
        self._c_rax = self._p1.plot(pen=dot(self.C["ax"]),   name="Sway / X (raw)")
        self._c_ray = self._p1.plot(pen=dot(self.C["ay"]),   name="Heave / Y (raw)")
        self._c_faz = self._p1.plot(pen=solid(self.C["az"]), name="Surge / Z")
        self._c_fax = self._p1.plot(pen=solid(self.C["ax"]), name="Sway / X")
        self._c_fay = self._p1.plot(pen=solid(self.C["ay"]), name="Heave / Y")

        # ── Plot 2: Angular Velocities ──
        self._p2 = pg.PlotWidget()
        self._style_plot(self._p2, "Angular Velocities",
                         "Time (s)", "Angular Velocity (rad/s)")

        self._p2.addLegend(offset=(10, 5), labelTextColor="#BBBBDD",
                           labelTextSize="9pt",
                           brush=pg.mkBrush(14, 14, 22, 180))

        self._c_rgr = self._p2.plot(pen=dot(self.C["gr"]),   name="Roll (raw)")
        self._c_rgp = self._p2.plot(pen=dot(self.C["gp"]),   name="Pitch (raw)")
        self._c_rgy = self._p2.plot(pen=dot(self.C["gy"]),   name="Yaw (raw)")
        self._c_fgr = self._p2.plot(pen=solid(self.C["gr"]), name="Roll")
        self._c_fgp = self._p2.plot(pen=solid(self.C["gp"]), name="Pitch")
        self._c_fgy = self._p2.plot(pen=solid(self.C["gy"]), name="Yaw")

        self._splitter.addWidget(self._p1)
        self._splitter.addWidget(self._p2)

    def _style_plot(self, pw: pg.PlotWidget, title: str,
                    xlabel: str, ylabel: str) -> None:
        """Apply a consistent dark look to a PlotWidget."""
        pw.setBackground(QColor(18, 18, 28))
        pw.showGrid(x=True, y=True, alpha=0.12)
        pw.setTitle(title, color="#CCCCDD", size="11pt")
        ax_b = pw.getAxis("bottom")
        ax_l = pw.getAxis("left")
        ax_b.setLabel(xlabel, color="#8888AA")
        ax_l.setLabel(ylabel, color="#8888AA")
        ax_b.setTextPen("#8888AA")
        ax_l.setTextPen("#8888AA")
        # zero-reference line
        pw.addItem(pg.InfiniteLine(
            pos=0, angle=0,
            pen=pg.mkPen(color="#333350", width=1, style=Qt.PenStyle.DashLine),
        ))

    # ------------------------------------------------------------------ #
    #                         REFRESH TIMER                                #
    # ------------------------------------------------------------------ #

    def _init_timer(self) -> None:
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(GUI_REFRESH_MS)

    # ------------------------------------------------------------------ #
    #                  GUI UPDATE TICK (~30 FPS)                           #
    # ------------------------------------------------------------------ #

    def _tick(self) -> None:
        """Drain the queue, update circular buffers, repaint plots."""
        N = ROLLING_WINDOW_N
        ingested = 0

        # Drain all available frames (usually ≤ 4 per tick)
        while True:
            try:
                fr: TelemetryFrame = self._q.get_nowait()
            except Empty:
                break

            # Relative time-axis (seconds since first packet)
            if self._t0 is None:
                self._t0 = fr.timestamp
            rel_t = fr.timestamp - self._t0

            idx = self._n % N
            self._t[idx] = rel_t

            self._rax[idx] = fr.accel_x;  self._fax[idx] = fr.filt_accel_x
            self._ray[idx] = fr.accel_y;  self._fay[idx] = fr.filt_accel_y
            self._raz[idx] = fr.accel_z;  self._faz[idx] = fr.filt_accel_z
            self._rgr[idx] = fr.gyro_roll;   self._fgr[idx] = fr.filt_gyro_roll
            self._rgp[idx] = fr.gyro_pitch;  self._fgp[idx] = fr.filt_gyro_pitch
            self._rgy[idx] = fr.gyro_yaw;    self._fgy[idx] = fr.filt_gyro_yaw

            self._speed = fr.speed
            self._gear  = fr.gear
            self._rpm   = fr.rpm
            self._n += 1
            ingested += 1
            self._all_frames.append(fr)      # accumulate for CSV export

        if ingested == 0:
            return

        # ── Build contiguous ordered view for pyqtgraph ──
        count = min(self._n, N)
        if self._n <= N:
            sl = slice(0, count)
            t = self._t[sl]
            ordered = lambda arr: arr[sl]
        else:
            head = self._n % N
            idx_order = np.arange(N)
            idx_order = np.roll(idx_order, -head)
            t = self._t[idx_order]
            ordered = lambda arr, _io=idx_order: arr[_io]

        # ── Update plot curves ──
        self._c_rax.setData(t, ordered(self._rax))
        self._c_ray.setData(t, ordered(self._ray))
        self._c_raz.setData(t, ordered(self._raz))
        self._c_fax.setData(t, ordered(self._fax))
        self._c_fay.setData(t, ordered(self._fay))
        self._c_faz.setData(t, ordered(self._faz))

        self._c_rgr.setData(t, ordered(self._rgr))
        self._c_rgp.setData(t, ordered(self._rgp))
        self._c_rgy.setData(t, ordered(self._rgy))
        self._c_fgr.setData(t, ordered(self._fgr))
        self._c_fgp.setData(t, ordered(self._fgp))
        self._c_fgy.setData(t, ordered(self._fgy))

        # ── Update stat badges ──
        kmh = self._speed * 3.6
        self._stat_speed._val.setText(f"{kmh:.0f} km/h")

        g = self._gear
        self._stat_gear._val.setText(
            "R" if g == 10 else ("N" if g == 0 else str(g))
        )
        self._stat_rpm._val.setText(f"{self._rpm:.0f}")
        self._stat_pkts._val.setText(f"{self._rx.rx_count:,}")

        self._status.showMessage(
            f"Live  |  Fs~{SAMPLE_RATE_HZ:.0f} Hz  |  "
            f"Buffer: {count}/{N}  |  "
            f"Dropped: {self._rx.drop_count}"
        )

    # ------------------------------------------------------------------ #
    #                   FILTER CONTROL CALLBACKS                           #
    # ------------------------------------------------------------------ #

    def _on_filter_type(self, idx: int) -> None:
        with self._rx.filter_lock:
            if idx == 0:
                self._fb.set_type("butterworth",
                                  cutoff_hz=self._spn_fc.value())
                self._spn_fc.setEnabled(True)
                self._spn_win.setEnabled(False)
            else:
                self._fb.set_type("moving_average",
                                  window_size=int(self._spn_win.value()))
                self._spn_fc.setEnabled(False)
                self._spn_win.setEnabled(True)

    def _on_cutoff(self, val: float) -> None:
        with self._rx.filter_lock:
            self._fb.update_cutoff(val)

    def _on_window(self, val: float) -> None:
        with self._rx.filter_lock:
            self._fb.update_window(int(val))

    # ------------------------------------------------------------------ #

    def closeEvent(self, event) -> None:
        """Graceful shutdown: save CSV -> stop timer -> stop receiver -> close."""
        self._timer.stop()
        self._save_session_csv()
        self._rx.stop()
        self._rx.join(timeout=2.0)
        event.accept()

    # ------------------------------------------------------------------ #
    #                       CSV SESSION EXPORT                             #
    # ------------------------------------------------------------------ #

    def _save_session_csv(self) -> None:
        """
        Export the entire session to two CSV files:
          - _dirtrally_YYYYMMDD_YYYY_raw.csv    (raw kinematic data)
          - _dirtrally_YYYYMMDD_YYYY_filter.csv  (filtered kinematic data)

        Files are saved in the current working directory.
        """
        if not self._all_frames:
            print("[CSV] No data to save.")
            return

        now = self._session_start
        date_str = now.strftime("%Y%m%d")
        year_str = now.strftime("%Y")
        base_raw  = f"_dirtrally_{date_str}_{year_str}_raw.csv"
        base_filt = f"_dirtrally_{date_str}_{year_str}_filter.csv"

        # If files already exist (multiple sessions same day), append a counter
        raw_path  = self._unique_path(base_raw)
        filt_path = self._unique_path(base_filt)

        header = [
            "timestamp_s", "speed_ms",
            "accel_x_ms2", "accel_y_ms2", "accel_z_ms2",
            "gyro_roll_rads", "gyro_pitch_rads", "gyro_yaw_rads",
            "gear", "rpm", "throttle", "brake",
        ]

        # ── Raw CSV ──
        try:
            with open(raw_path, "w", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                w.writerow(header)
                for fr in self._all_frames:
                    w.writerow([
                        f"{fr.timestamp:.4f}", f"{fr.speed:.4f}",
                        f"{fr.accel_x:.6f}", f"{fr.accel_y:.6f}", f"{fr.accel_z:.6f}",
                        f"{fr.gyro_roll:.6f}", f"{fr.gyro_pitch:.6f}", f"{fr.gyro_yaw:.6f}",
                        fr.gear, f"{fr.rpm:.1f}", f"{fr.throttle:.4f}", f"{fr.brake:.4f}",
                    ])
            print(f"[CSV] Raw data saved  -> {raw_path}  ({len(self._all_frames)} rows)")
        except OSError as e:
            print(f"[CSV] Error saving raw CSV: {e}")

        # ── Filtered CSV ──
        try:
            with open(filt_path, "w", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                w.writerow(header)
                for fr in self._all_frames:
                    w.writerow([
                        f"{fr.timestamp:.4f}", f"{fr.speed:.4f}",
                        f"{fr.filt_accel_x:.6f}", f"{fr.filt_accel_y:.6f}", f"{fr.filt_accel_z:.6f}",
                        f"{fr.filt_gyro_roll:.6f}", f"{fr.filt_gyro_pitch:.6f}", f"{fr.filt_gyro_yaw:.6f}",
                        fr.gear, f"{fr.rpm:.1f}", f"{fr.throttle:.4f}", f"{fr.brake:.4f}",
                    ])
            print(f"[CSV] Filtered saved  -> {filt_path}  ({len(self._all_frames)} rows)")
        except OSError as e:
            print(f"[CSV] Error saving filtered CSV: {e}")

    @staticmethod
    def _unique_path(filename: str) -> str:
        """If *filename* already exists, append _001, _002, ... until unique."""
        if not os.path.exists(filename):
            return filename
        name, ext = os.path.splitext(filename)
        counter = 1
        while True:
            candidate = f"{name}_{counter:03d}{ext}"
            if not os.path.exists(candidate):
                return candidate
            counter += 1


# ═══════════════════════════════════════════════════════════════════════════════
#                          ENTRY POINT
# ═══════════════════════════════════════════════════════════════════════════════

def main() -> None:
    """
    Bootstrap:
      1. Shared Queue + FilterBank
      2. Start UDP receiver thread  (Thread A)
      3. Launch PyQt event loop     (Thread B / main)
    """
    banner = (
        "\n"
        "+==============================================================+\n"
        "|        DiRT Rally -- Real-Time Telemetry Dashboard           |\n"
        "+==============================================================+\n"
        f"|  UDP Endpoint : {UDP_IP}:{UDP_PORT:<36}  |\n"
        f"|  Sample Rate  : {SAMPLE_RATE_HZ:.0f} Hz{'':<40}|\n"
        f"|  Plot Window  : {ROLLING_WINDOW_SEC} seconds{'':<35}|\n"
        "+==============================================================+\n"
    )
    print(banner)

    queue = Queue(maxsize=QUEUE_MAX_SIZE)
    fbank = FilterBank(filter_type="butterworth", cutoff_hz=5.0,
                       sample_rate_hz=SAMPLE_RATE_HZ)

    # ── Thread A: UDP receiver ──
    receiver = TelemetryReceiver(queue, fbank)
    receiver.start()

    # ── Thread B: GUI (Qt requires main thread) ──
    app = QApplication(sys.argv)
    app.setStyle("Fusion")

    dash = TelemetryDashboard(queue, fbank, receiver)
    dash.show()

    code = app.exec() if _PYQT6 else app.exec_()

    receiver.stop()
    receiver.join(timeout=2.0)
    sys.exit(code)


if __name__ == "__main__":
    main()
