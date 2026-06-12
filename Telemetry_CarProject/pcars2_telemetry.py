#!/usr/bin/env python3
"""
Project CARS 2 — Real-Time Telemetry Dashboard
===============================================
A production-ready, object-oriented application that:

  • Connects to Project CARS 2 via UDP (port 5606)
  • Parses Packet Type 0 (sTelemetryData) per SMS_UDP_Definitions.hpp
  • Extracts high-fidelity vehicle kinematics (accelerations, angular
    velocities, speed, RPM, gear)
  • Applies user-selectable real-time digital filters (LPF, HPF, BPF,
    Moving Average, 1-D Kalman)
  • Plots raw vs. filtered signals on a professional dark-mode dashboard
  • Logs everything asynchronously into timestamped CSV files

Dependencies:
    pip install PyQt6 pyqtgraph numpy

Author:  Telemetry_CarProject
Date:    2026-06-03
"""

from __future__ import annotations

import sys
import os
import socket
import struct
import math
import time
import csv
import atexit
import logging
from datetime import datetime
from collections import deque
from threading import Thread, Event
from queue import Queue, Empty
from typing import Dict, List, Optional

import numpy as np
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QComboBox, QLabel, QPushButton, QSpinBox, QDoubleSpinBox,
    QGroupBox, QGridLayout, QFrame, QSizePolicy,
)
from PyQt6.QtCore import QTimer, Qt
from PyQt6.QtGui import QPalette, QColor, QFont
import pyqtgraph as pg

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("PCARS2")


# ═══════════════════════════════════════════════════════════════════════════
# Constants
# ═══════════════════════════════════════════════════════════════════════════
UDP_IP = "0.0.0.0"          # bind all interfaces — PCARS2 broadcasts on LAN
UDP_PORT = 5606

PACKET_TYPE_TELEMETRY = 0        # eCarPhysics
TELEMETRY_MIN_SIZE = 124         # Need at least through sWorldAcceleration

# Byte offsets into sTelemetryData  (struct is pragma pack(1), no padding)
# Source: SMS_UDP_Definitions.hpp — verified against the official header.
#
#   Offset  Field                   C Type           Size
#   ------  ----------------------  ---------------  ----
#   0-11    PacketBase              mixed            12
#   10      mPacketType             unsigned char    1
#   36      sSpeed                  float            4    m/s
#   40      sRpm                    unsigned short   2
#   45      sGearNumGears           unsigned char    1    low nibble = gear
#   88-99   sAngularVelocity[3]     float × 3        12   roll/pitch/yaw rad/s
#   100-111 sLocalAcceleration[3]   float × 3        12   X/Y/Z m/s²
OFF_PACKET_TYPE = 10
OFF_SPEED = 36
OFF_RPM = 40
OFF_GEAR_NUM_GEARS = 45
OFF_ANGULAR_VELOCITY = 88
OFF_LOCAL_ACCELERATION = 100

# Visualisation
SAMPLE_RATE_HZ = 50                                      # expected UDP tick rate
ROLLING_WINDOW_SEC = 10
ROLLING_WINDOW_SAMPLES = SAMPLE_RATE_HZ * ROLLING_WINDOW_SEC   # 500
GUI_REFRESH_MS = 20                                       # 50 Hz repaint

# Filter catalogue
FILTER_NONE = "None (Raw)"
FILTER_LPF = "Low-Pass (Butterworth)"
FILTER_HPF = "High-Pass (Butterworth)"
FILTER_BPF = "Band-Pass"
FILTER_MA = "Moving Average"
FILTER_KALMAN = "Kalman (1D)"
FILTER_NAMES: List[str] = [
    FILTER_NONE, FILTER_LPF, FILTER_HPF, FILTER_BPF, FILTER_MA, FILTER_KALMAN,
]

# Colour palette  (RGBA for pyqtgraph — faint variants at 30 % opacity)
CLR_CYAN = (0, 200, 255)
CLR_MAGENTA = (255, 0, 200)
CLR_YELLOW = (255, 220, 0)
ALPHA_RAW = 80
ALPHA_FILT = 255
DASH_PATTERN = [4, 4]


# ═══════════════════════════════════════════════════════════════════════════
# TelemetryReceiver  —  UDP listener & packet parser  (background thread)
# ═══════════════════════════════════════════════════════════════════════════
class TelemetryReceiver(Thread):
    """
    Daemon thread that listens for Project CARS 2 UDP telemetry packets.

    Packet Type 0 (``eCarPhysics`` / ``sTelemetryData``) is parsed to
    extract the kinematic fields listed in the module-level offset
    constants.  The latest parsed sample is placed into a thread-safe
    ``collections.deque(maxlen=1)`` so the GUI always reads the most
    recent value without blocking.
    """

    def __init__(self) -> None:
        super().__init__(daemon=True, name="TelemetryReceiver")
        self._stop_event = Event()
        self.latest_data: deque = deque(maxlen=1)
        self._sock: Optional[socket.socket] = None

    # ----- main loop --------------------------------------------------------
    def run(self) -> None:
        try:
            self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self._sock.bind((UDP_IP, UDP_PORT))
            self._sock.settimeout(1.0)  # 1 s timeout to check stop flag
            logger.info("UDP receiver bound to %s:%d", UDP_IP, UDP_PORT)
        except OSError as exc:
            logger.error("Failed to bind UDP socket: %s", exc)
            return

        while not self._stop_event.is_set():
            try:
                data, _addr = self._sock.recvfrom(2048)
            except socket.timeout:
                continue
            except OSError:
                if self._stop_event.is_set():
                    break
                continue

            # Minimum header check
            if len(data) < 12:
                continue

            # Filter for Telemetry packets only
            if data[OFF_PACKET_TYPE] != PACKET_TYPE_TELEMETRY:
                continue

            # Ensure the packet is long enough for all fields we read
            if len(data) < TELEMETRY_MIN_SIZE:
                continue

            try:
                parsed = self._parse_telemetry(data)
                self.latest_data.append(parsed)
            except struct.error as exc:
                logger.warning("Packet parse error: %s", exc)

    # ----- parser -----------------------------------------------------------
    @staticmethod
    def _parse_telemetry(data: bytes) -> Dict[str, float]:
        """
        Unpack the kinematic fields from an ``sTelemetryData`` packet.

        All offsets are validated against the official
        ``SMS_UDP_Definitions.hpp`` (``#pragma pack(1)``).

        Returns
        -------
        dict
            Keys: ``acc_x``, ``acc_y``, ``acc_z`` (m/s²),
            ``gyro_x``, ``gyro_y``, ``gyro_z`` (rad/s),
            ``speed`` (m/s), ``rpm``, ``gear``, ``timestamp``.
        """
        speed: float = struct.unpack_from("<f", data, OFF_SPEED)[0]
        rpm: int = struct.unpack_from("<H", data, OFF_RPM)[0]

        gear_byte: int = data[OFF_GEAR_NUM_GEARS]
        gear: int = gear_byte & 0x0F  # lower nibble = current gear

        ang_vel = struct.unpack_from("<3f", data, OFF_ANGULAR_VELOCITY)
        local_acc = struct.unpack_from("<3f", data, OFF_LOCAL_ACCELERATION)

        return {
            "timestamp": time.time(),
            "acc_x": local_acc[0],
            "acc_y": local_acc[1],
            "acc_z": local_acc[2],
            "gyro_x": ang_vel[0],   # roll  rate
            "gyro_y": ang_vel[1],   # pitch rate
            "gyro_z": ang_vel[2],   # yaw   rate
            "speed": speed,
            "rpm": float(rpm),
            "gear": gear,
        }

    # ----- shutdown ---------------------------------------------------------
    def stop(self) -> None:
        """Signal the thread to exit and close the socket."""
        self._stop_event.set()
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
        logger.info("Telemetry receiver stopped.")


# ═══════════════════════════════════════════════════════════════════════════
# FilterEngine  —  modular real-time digital filter suite
# ═══════════════════════════════════════════════════════════════════════════
class FilterEngine:
    """
    Stateful, sample-by-sample digital filter engine.

    Each *channel* (AccX, AccY, … GyroZ) gets its own ``FilterEngine``
    instance so that the internal delay elements are independent.

    Supported algorithms
    --------------------
    1. **Low-Pass  (LPF)** — 2nd-order Butterworth, bilinear transform.
    2. **High-Pass (HPF)** — 2nd-order Butterworth, bilinear transform.
    3. **Band-Pass (BPF)** — Cascaded HPF → LPF (2nd-order each).
    4. **Moving Average**  — Configurable sliding-window mean.
    5. **Kalman (1-D)**    — Predict / Update with tuneable Q and R.
    """

    def __init__(self, sample_rate: float = SAMPLE_RATE_HZ) -> None:
        self.sample_rate = sample_rate
        self.reset()

    def reset(self) -> None:
        """Zero all internal filter states."""
        # IIR states (Direct Form I, 2nd order)
        self._iir_x = [0.0, 0.0]       # x[n-1], x[n-2]
        self._iir_y = [0.0, 0.0]       # y[n-1], y[n-2]

        # BPF uses two independent IIR stages
        self._bpf_hpf_x = [0.0, 0.0]
        self._bpf_hpf_y = [0.0, 0.0]
        self._bpf_lpf_x = [0.0, 0.0]
        self._bpf_lpf_y = [0.0, 0.0]

        # Moving-average ring buffer
        self._ma_buffer: deque = deque(maxlen=10)

        # 1-D Kalman state
        self._kalman_x = 0.0   # state estimate  x̂
        self._kalman_p = 1.0   # error covariance P

    # ── Butterworth coefficient synthesis ──────────────────────────────────
    @staticmethod
    def _butterworth_lpf_coeffs(
        cutoff_hz: float, sample_rate: float,
    ) -> tuple[float, float, float, float, float]:
        """
        2nd-order Butterworth **low-pass** coefficients via bilinear
        transform with frequency pre-warping.

        Analog prototype
        ~~~~~~~~~~~~~~~~
        .. math::
            H(s) = \\frac{1}{s^2 + \\sqrt{2}\\,s + 1}

        Bilinear transform
        ~~~~~~~~~~~~~~~~~~
        Pre-warp:  ``Ω = tan(π · f_c / f_s)``

        Digital coefficients (Direct Form I):

        .. math::
            b_0 &= \\Omega^2 / D \\\\
            b_1 &= 2\\,\\Omega^2 / D \\\\
            b_2 &= \\Omega^2 / D \\\\
            a_1 &= 2\\,(\\Omega^2 - 1) / D \\\\
            a_2 &= (\\Omega^2 - \\sqrt{2}\\,\\Omega + 1) / D

        where  ``D = Ω² + √2·Ω + 1``.

        Returns ``(b0, b1, b2, a1, a2)``
        """
        cutoff_hz = max(0.1, min(cutoff_hz, sample_rate * 0.5 - 0.1))
        omega = math.tan(math.pi * cutoff_hz / sample_rate)
        omega2 = omega * omega
        sqrt2_omega = math.sqrt(2.0) * omega
        d = omega2 + sqrt2_omega + 1.0

        b0 = omega2 / d
        b1 = 2.0 * omega2 / d
        b2 = b0
        a1 = 2.0 * (omega2 - 1.0) / d
        a2 = (omega2 - sqrt2_omega + 1.0) / d
        return (b0, b1, b2, a1, a2)

    @staticmethod
    def _butterworth_hpf_coeffs(
        cutoff_hz: float, sample_rate: float,
    ) -> tuple[float, float, float, float, float]:
        """
        2nd-order Butterworth **high-pass** coefficients.

        Analog prototype:  ``H(s) = s² / (s² + √2·s + 1)``

        Numerator differs from the LPF case:

        .. math::
            b_0 &= 1 / D \\\\
            b_1 &= -2 / D \\\\
            b_2 &= 1 / D

        Denominator coefficients (a₁, a₂) are identical to the LPF.
        Returns ``(b0, b1, b2, a1, a2)``
        """
        cutoff_hz = max(0.1, min(cutoff_hz, sample_rate * 0.5 - 0.1))
        omega = math.tan(math.pi * cutoff_hz / sample_rate)
        omega2 = omega * omega
        sqrt2_omega = math.sqrt(2.0) * omega
        d = omega2 + sqrt2_omega + 1.0

        b0 = 1.0 / d
        b1 = -2.0 / d
        b2 = 1.0 / d
        a1 = 2.0 * (omega2 - 1.0) / d
        a2 = (omega2 - sqrt2_omega + 1.0) / d
        return (b0, b1, b2, a1, a2)

    # ── IIR Direct Form I processor ────────────────────────────────────────
    @staticmethod
    def _iir_tick(
        x: float,
        coeffs: tuple[float, float, float, float, float],
        sx: list[float],
        sy: list[float],
    ) -> float:
        """
        Process **one** sample through a 2nd-order IIR filter
        (Direct Form I).

        Difference equation
        ~~~~~~~~~~~~~~~~~~~
        .. math::
            y[n] = b_0 x[n] + b_1 x[n{-}1] + b_2 x[n{-}2]
                   - a_1 y[n{-}1] - a_2 y[n{-}2]

        Parameters
        ----------
        x : float
            Current input sample.
        coeffs : tuple
            ``(b0, b1, b2, a1, a2)``
        sx : list[float]
            Mutable ``[x[n-1], x[n-2]]``.
        sy : list[float]
            Mutable ``[y[n-1], y[n-2]]``.

        Returns
        -------
        float
            Filtered output ``y[n]``.
        """
        b0, b1, b2, a1, a2 = coeffs
        y = b0 * x + b1 * sx[0] + b2 * sx[1] - a1 * sy[0] - a2 * sy[1]
        sx[1], sx[0] = sx[0], x
        sy[1], sy[0] = sy[0], y
        return y

    # ── Public filter methods ──────────────────────────────────────────────
    def low_pass(self, x: float, cutoff_hz: float) -> float:
        """Apply 2nd-order Butterworth LPF to one sample."""
        c = self._butterworth_lpf_coeffs(cutoff_hz, self.sample_rate)
        return self._iir_tick(x, c, self._iir_x, self._iir_y)

    def high_pass(self, x: float, cutoff_hz: float) -> float:
        """Apply 2nd-order Butterworth HPF to one sample."""
        c = self._butterworth_hpf_coeffs(cutoff_hz, self.sample_rate)
        return self._iir_tick(x, c, self._iir_x, self._iir_y)

    def band_pass(
        self, x: float, low_cutoff_hz: float, high_cutoff_hz: float,
    ) -> float:
        """
        Band-pass via cascaded HPF → LPF.

        The HPF strips frequencies below ``low_cutoff_hz``; the LPF
        strips frequencies above ``high_cutoff_hz``.  Only the band
        ``[low_cutoff_hz, high_cutoff_hz]`` passes.
        """
        if low_cutoff_hz >= high_cutoff_hz:
            low_cutoff_hz = max(0.1, high_cutoff_hz - 0.5)

        hpf_c = self._butterworth_hpf_coeffs(low_cutoff_hz, self.sample_rate)
        hpf_out = self._iir_tick(x, hpf_c, self._bpf_hpf_x, self._bpf_hpf_y)

        lpf_c = self._butterworth_lpf_coeffs(high_cutoff_hz, self.sample_rate)
        return self._iir_tick(hpf_out, lpf_c, self._bpf_lpf_x, self._bpf_lpf_y)

    def moving_average(self, x: float, window_size: int) -> float:
        """
        Sliding-window mean filter.

        Difference equation
        ~~~~~~~~~~~~~~~~~~~
        .. math::
            y[n] = \\frac{1}{N} \\sum_{k=0}^{N-1} x[n-k]

        The internal buffer is resized dynamically if *window_size*
        changes at run-time (user adjusts the spin-box).
        """
        ws = max(1, window_size)
        if self._ma_buffer.maxlen != ws:
            self._ma_buffer = deque(list(self._ma_buffer), maxlen=ws)
        self._ma_buffer.append(x)
        return sum(self._ma_buffer) / len(self._ma_buffer)

    def kalman_1d(self, z: float, q: float, r: float) -> float:
        """
        1-D Kalman filter  —  Predict / Update cycle.

        Process model (random walk):
            ``x[k] = x[k-1] + w``,   ``w ~ N(0, Q)``
        Measurement model:
            ``z[k] = x[k]   + v``,   ``v ~ N(0, R)``

        **Predict step**::

            x̂⁻ = x̂⁺               (state prediction — constant model)
            P⁻  = P⁺ + Q           (covariance prediction)

        **Update step**::

            K   = P⁻ / (P⁻ + R)    (Kalman gain)
            x̂⁺ = x̂⁻ + K·(z - x̂⁻)  (state update)
            P⁺  = (1 - K) · P⁻     (covariance update)

        Parameters
        ----------
        z : float   — noisy measurement
        q : float   — process noise covariance  (↑ ⇒ track faster)
        r : float   — measurement noise cov.    (↑ ⇒ smoother output)

        Returns
        -------
        float   — filtered state estimate x̂⁺
        """
        # Predict
        p_pred = self._kalman_p + q

        # Update
        k = p_pred / (p_pred + r + 1e-15)       # Kalman gain
        self._kalman_x += k * (z - self._kalman_x)
        self._kalman_p = (1.0 - k) * p_pred

        return self._kalman_x

    # ── Dispatcher ─────────────────────────────────────────────────────────
    def apply(self, x: float, filter_name: str, params: dict) -> float:
        """
        Route *x* through the filter selected by *filter_name*.

        Parameters
        ----------
        x : float
            Raw input sample.
        filter_name : str
            One of the ``FILTER_*`` constants.
        params : dict
            ``cutoff_hz``, ``low_cutoff_hz``, ``high_cutoff_hz``,
            ``window_size``, ``kalman_q``, ``kalman_r``.
        """
        if filter_name == FILTER_NONE:
            return x
        if filter_name == FILTER_LPF:
            return self.low_pass(x, params.get("cutoff_hz", 5.0))
        if filter_name == FILTER_HPF:
            return self.high_pass(x, params.get("cutoff_hz", 1.0))
        if filter_name == FILTER_BPF:
            return self.band_pass(
                x,
                params.get("low_cutoff_hz", 1.0),
                params.get("high_cutoff_hz", 10.0),
            )
        if filter_name == FILTER_MA:
            return self.moving_average(x, params.get("window_size", 10))
        if filter_name == FILTER_KALMAN:
            return self.kalman_1d(
                x, params.get("kalman_q", 0.01), params.get("kalman_r", 0.1),
            )
        return x  # unknown → pass-through


# ═══════════════════════════════════════════════════════════════════════════
# CSVLogger  —  asynchronous background CSV writer
# ═══════════════════════════════════════════════════════════════════════════
class CSVLogger:
    """
    Thread-safe CSV logger driven by a :class:`queue.Queue`.

    The GUI thread calls :meth:`log` (non-blocking enqueue).  A
    background writer thread dequeues rows and appends them to a
    timestamped file.  A sentinel ``None`` signals the writer to flush
    and close.

    CSV headers
    -----------
    ``Timestamp, Raw_AccX, Filtered_AccX, Raw_AccY, Filtered_AccY,
    Raw_AccZ, Filtered_AccZ, Raw_GyroX, Filtered_GyroX, Raw_GyroY,
    Filtered_GyroY, Raw_GyroZ, Filtered_GyroZ, Speed, RPM, Gear``
    """

    HEADERS: List[str] = [
        "Timestamp",
        "Raw_AccX", "Filtered_AccX",
        "Raw_AccY", "Filtered_AccY",
        "Raw_AccZ", "Filtered_AccZ",
        "Raw_GyroX", "Filtered_GyroX",
        "Raw_GyroY", "Filtered_GyroY",
        "Raw_GyroZ", "Filtered_GyroZ",
        "Speed", "RPM", "Gear",
    ]

    def __init__(self, output_dir: str = ".") -> None:
        self._queue: Queue = Queue()
        self._thread: Optional[Thread] = None
        self._output_dir = output_dir
        self._is_logging = False

    @property
    def is_logging(self) -> bool:
        return self._is_logging

    # ----- public API -------------------------------------------------------
    def start_logging(self) -> None:
        """Open a new timestamped CSV file and begin the writer thread."""
        if self._is_logging:
            return
        self._is_logging = True
        self._thread = Thread(
            target=self._writer_loop, daemon=True, name="CSVLogger",
        )
        self._thread.start()
        logger.info("CSV logging started.")

    def stop_logging(self) -> None:
        """Send the stop sentinel and wait for the writer to finish."""
        if not self._is_logging:
            return
        self._is_logging = False
        self._queue.put(None)   # sentinel
        if self._thread is not None:
            self._thread.join(timeout=3.0)
        logger.info("CSV logging stopped.")

    def log(self, row: list) -> None:
        """Enqueue a single data row (non-blocking)."""
        if self._is_logging:
            self._queue.put(row)

    def shutdown(self) -> None:
        """Ensure the file is flushed & closed regardless of state."""
        self.stop_logging()
        # drain residual items
        while not self._queue.empty():
            try:
                self._queue.get_nowait()
            except Empty:
                break

    # ----- background writer ------------------------------------------------
    def _writer_loop(self) -> None:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = os.path.join(self._output_dir, f"telemetry_{ts}.csv")

        fh = None
        writer = None
        try:
            fh = open(path, "w", newline="", buffering=1)   # line-buffered
            writer = csv.writer(fh)
            writer.writerow(self.HEADERS)
            logger.info("CSV file opened: %s", path)

            while True:
                try:
                    row = self._queue.get(timeout=1.0)
                except Empty:
                    if not self._is_logging:
                        break
                    continue

                if row is None:
                    break

                try:
                    writer.writerow(row)
                except (IOError, OSError) as exc:
                    logger.error("CSV write error: %s", exc)
                    break

        except (IOError, OSError) as exc:
            logger.error("Failed to create CSV file: %s", exc)
        finally:
            if fh is not None:
                try:
                    fh.flush()
                    fh.close()
                    logger.info("CSV file closed: %s", path)
                except (IOError, OSError):
                    pass


# ═══════════════════════════════════════════════════════════════════════════
# TelemetryDashboard  —  PyQt6 + PyQtGraph real-time GUI
# ═══════════════════════════════════════════════════════════════════════════
class TelemetryDashboard(QMainWindow):
    """
    Professional dark-mode dashboard with:

    * **Controls bar** — filter-type selectors, parameter spin-boxes,
      logging toggle, live vehicle readouts.
    * **Two subplot areas** — Linear Accelerations and Angular Velocities.
    * Each plot overlays the *raw* signal (dashed, faint) with the
      *filtered* signal (solid, bold) using a rolling 10 s window.
    """

    def __init__(
        self,
        receiver: TelemetryReceiver,
        csv_logger: CSVLogger,
    ) -> None:
        super().__init__()
        self._receiver = receiver
        self._csv_logger = csv_logger

        # One filter engine per kinematic channel (independent states)
        self._filters: Dict[str, FilterEngine] = {
            k: FilterEngine()
            for k in ("acc_x", "acc_y", "acc_z", "gyro_x", "gyro_y", "gyro_z")
        }

        # Rolling data buffers
        _N = ROLLING_WINDOW_SAMPLES
        self._time_buf: deque = deque(maxlen=_N)
        self._raw: Dict[str, deque] = {
            k: deque(maxlen=_N)
            for k in ("acc_x", "acc_y", "acc_z", "gyro_x", "gyro_y", "gyro_z")
        }
        self._flt: Dict[str, deque] = {
            k: deque(maxlen=_N)
            for k in ("acc_x", "acc_y", "acc_z", "gyro_x", "gyro_y", "gyro_z")
        }

        self._t0: Optional[float] = None
        self._speed = 0.0
        self._rpm = 0.0
        self._gear = 0

        self._build_ui()
        self._build_plots()
        self._start_timer()

    # ── UI construction ────────────────────────────────────────────────────
    def _build_ui(self) -> None:
        self.setWindowTitle("PCARS2 Telemetry Dashboard")
        self.setMinimumSize(1280, 800)
        self.resize(1440, 900)

        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(8, 8, 8, 8)
        root.setSpacing(6)

        # ── controls bar ───────────────────────────────────────────────
        bar = QFrame()
        bar.setObjectName("controlsBar")
        bar.setStyleSheet("""
            #controlsBar {
                background: qlineargradient(
                    x1:0, y1:0, x2:1, y2:0,
                    stop:0 #0d1117, stop:0.5 #161b22, stop:1 #0d1117);
                border: 1px solid #30363d;
                border-radius: 10px;
                padding: 4px;
            }
        """)
        bar_lay = QHBoxLayout(bar)
        bar_lay.setSpacing(10)

        # ── Acceleration filter ────────────────────────────────────────
        grp_acc = self._make_group("Acceleration Filter", CLR_CYAN)
        g = QGridLayout(grp_acc)
        g.addWidget(self._lbl("Type:"), 0, 0)
        self._cmb_acc = QComboBox()
        self._cmb_acc.addItems(FILTER_NAMES)
        self._cmb_acc.currentTextChanged.connect(self._on_acc_filter)
        g.addWidget(self._cmb_acc, 0, 1)
        bar_lay.addWidget(grp_acc)

        # ── Gyroscope filter ───────────────────────────────────────────
        grp_gyro = self._make_group("Gyroscope Filter", CLR_MAGENTA)
        g = QGridLayout(grp_gyro)
        g.addWidget(self._lbl("Type:"), 0, 0)
        self._cmb_gyro = QComboBox()
        self._cmb_gyro.addItems(FILTER_NAMES)
        self._cmb_gyro.currentTextChanged.connect(self._on_gyro_filter)
        g.addWidget(self._cmb_gyro, 0, 1)
        bar_lay.addWidget(grp_gyro)

        # ── Filter parameters ─────────────────────────────────────────
        grp_par = self._make_group("Filter Parameters", CLR_YELLOW)
        g = QGridLayout(grp_par)

        g.addWidget(self._lbl("Cutoff (Hz):"), 0, 0)
        self._spn_cutoff = QDoubleSpinBox()
        self._spn_cutoff.setRange(0.1, 24.9)
        self._spn_cutoff.setValue(5.0)
        self._spn_cutoff.setSingleStep(0.5)
        self._spn_cutoff.setDecimals(1)
        g.addWidget(self._spn_cutoff, 0, 1)

        g.addWidget(self._lbl("High Cut (Hz):"), 1, 0)
        self._spn_hi_cut = QDoubleSpinBox()
        self._spn_hi_cut.setRange(0.2, 24.9)
        self._spn_hi_cut.setValue(10.0)
        self._spn_hi_cut.setSingleStep(0.5)
        self._spn_hi_cut.setDecimals(1)
        g.addWidget(self._spn_hi_cut, 1, 1)

        g.addWidget(self._lbl("MA Window:"), 0, 2)
        self._spn_ma = QSpinBox()
        self._spn_ma.setRange(2, 100)
        self._spn_ma.setValue(10)
        g.addWidget(self._spn_ma, 0, 3)

        g.addWidget(self._lbl("Kalman Q:"), 1, 2)
        self._spn_kq = QDoubleSpinBox()
        self._spn_kq.setRange(0.0001, 10.0)
        self._spn_kq.setValue(0.01)
        self._spn_kq.setSingleStep(0.01)
        self._spn_kq.setDecimals(4)
        g.addWidget(self._spn_kq, 1, 3)

        g.addWidget(self._lbl("Kalman R:"), 0, 4)
        self._spn_kr = QDoubleSpinBox()
        self._spn_kr.setRange(0.001, 100.0)
        self._spn_kr.setValue(0.1)
        self._spn_kr.setSingleStep(0.01)
        self._spn_kr.setDecimals(3)
        g.addWidget(self._spn_kr, 0, 5)

        bar_lay.addWidget(grp_par)

        # ── Logging / status ───────────────────────────────────────────
        grp_log = self._make_group("Data Logging", (0, 255, 136))
        vl = QVBoxLayout(grp_log)

        self._btn_log = QPushButton("●  Start Logging")
        self._btn_log.setCheckable(True)
        self._btn_log.setObjectName("logBtn")
        self._btn_log.setStyleSheet("""
            #logBtn {
                background-color: #0e4429;
                color: #00ff88;
                border: 1px solid #00ff88;
                border-radius: 6px;
                padding: 6px 18px;
                font-weight: bold;
                font-size: 13px;
            }
            #logBtn:checked {
                background-color: #4a0e0e;
                color: #ff4444;
                border-color: #ff4444;
            }
            #logBtn:hover { border-width: 2px; }
        """)
        self._btn_log.clicked.connect(self._toggle_log)
        vl.addWidget(self._btn_log)

        self._lbl_status = QLabel("⏹  Idle — waiting for data …")
        self._lbl_status.setStyleSheet("color:#666; font-size:11px;")
        vl.addWidget(self._lbl_status)

        self._lbl_vehicle = QLabel("Speed: —  |  RPM: —  |  Gear: —")
        self._lbl_vehicle.setStyleSheet("color:#888; font-size:11px;")
        vl.addWidget(self._lbl_vehicle)

        bar_lay.addWidget(grp_log)

        root.addWidget(bar)

        # ── plot canvas ────────────────────────────────────────────────
        self._canvas = pg.GraphicsLayoutWidget()
        self._canvas.setBackground("#0a0a14")
        root.addWidget(self._canvas, stretch=1)

    # ── Plot construction ──────────────────────────────────────────────────
    def _build_plots(self) -> None:
        pg.setConfigOptions(antialias=True, useOpenGL=False)

        def _raw_pen(clr):
            return pg.mkPen(color=(*clr, ALPHA_RAW), width=1, dash=DASH_PATTERN)

        def _flt_pen(clr):
            return pg.mkPen(color=(*clr, ALPHA_FILT), width=2.5)

        # ── Acceleration subplot ──
        self._p_acc = self._canvas.addPlot(
            row=0, col=0,
            title="<span style='color:#00c8ff;font-size:14px;font-weight:600'>"
                  "Linear Accelerations  (m/s²)</span>",
        )
        self._p_acc.setLabel("left", "Acceleration", units="m/s²", color="#888")
        self._p_acc.setLabel("bottom", "Time", units="s", color="#888")
        self._p_acc.showGrid(x=True, y=True, alpha=0.12)
        self._p_acc.addLegend(offset=(10, 10), labelTextColor="#ccc",
                              brush=pg.mkBrush(20, 20, 35, 180))
        self._p_acc.setDownsampling(auto=True, mode="peak")
        self._p_acc.setClipToView(True)

        self._c_arx = self._p_acc.plot(pen=_raw_pen(CLR_CYAN),    name="AccX raw")
        self._c_ary = self._p_acc.plot(pen=_raw_pen(CLR_MAGENTA), name="AccY raw")
        self._c_arz = self._p_acc.plot(pen=_raw_pen(CLR_YELLOW),  name="AccZ raw")
        self._c_afx = self._p_acc.plot(pen=_flt_pen(CLR_CYAN),    name="AccX filt")
        self._c_afy = self._p_acc.plot(pen=_flt_pen(CLR_MAGENTA), name="AccY filt")
        self._c_afz = self._p_acc.plot(pen=_flt_pen(CLR_YELLOW),  name="AccZ filt")

        # ── Angular-velocity subplot ──
        self._p_gyr = self._canvas.addPlot(
            row=1, col=0,
            title="<span style='color:#ff00c8;font-size:14px;font-weight:600'>"
                  "Angular Velocities  (rad/s)</span>",
        )
        self._p_gyr.setLabel("left", "Angular Velocity", units="rad/s", color="#888")
        self._p_gyr.setLabel("bottom", "Time", units="s", color="#888")
        self._p_gyr.showGrid(x=True, y=True, alpha=0.12)
        self._p_gyr.addLegend(offset=(10, 10), labelTextColor="#ccc",
                              brush=pg.mkBrush(20, 20, 35, 180))
        self._p_gyr.setDownsampling(auto=True, mode="peak")
        self._p_gyr.setClipToView(True)

        self._c_grx = self._p_gyr.plot(pen=_raw_pen(CLR_CYAN),    name="Roll raw")
        self._c_gry = self._p_gyr.plot(pen=_raw_pen(CLR_MAGENTA), name="Pitch raw")
        self._c_grz = self._p_gyr.plot(pen=_raw_pen(CLR_YELLOW),  name="Yaw raw")
        self._c_gfx = self._p_gyr.plot(pen=_flt_pen(CLR_CYAN),    name="Roll filt")
        self._c_gfy = self._p_gyr.plot(pen=_flt_pen(CLR_MAGENTA), name="Pitch filt")
        self._c_gfz = self._p_gyr.plot(pen=_flt_pen(CLR_YELLOW),  name="Yaw filt")

        # Synchronise X-axis panning between subplots
        self._p_gyr.setXLink(self._p_acc)

    # ── Timer ──────────────────────────────────────────────────────────────
    def _start_timer(self) -> None:
        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._timer.timeout.connect(self._tick)
        self._timer.start(GUI_REFRESH_MS)

    # ── Helpers ────────────────────────────────────────────────────────────
    @staticmethod
    def _lbl(text: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setStyleSheet("color:#aaa; font-size:11px;")
        return lbl

    @staticmethod
    def _make_group(title: str, colour: tuple) -> QGroupBox:
        grp = QGroupBox(title)
        r, g, b = colour
        grp.setStyleSheet(
            f"QGroupBox {{ color: rgb({r},{g},{b}); font-weight: bold;"
            f" border: 1px solid #2a2a4a; border-radius:6px;"
            f" margin-top:8px; padding-top:14px; font-size:12px; }}"
            f" QGroupBox::title {{ subcontrol-origin:margin; left:10px;"
            f" padding:0 4px; }}"
        )
        return grp

    def _filter_params(self) -> dict:
        return {
            "cutoff_hz": self._spn_cutoff.value(),
            "low_cutoff_hz": self._spn_cutoff.value(),
            "high_cutoff_hz": self._spn_hi_cut.value(),
            "window_size": self._spn_ma.value(),
            "kalman_q": self._spn_kq.value(),
            "kalman_r": self._spn_kr.value(),
        }

    # ── Slots ──────────────────────────────────────────────────────────────
    def _on_acc_filter(self, _name: str) -> None:
        for k in ("acc_x", "acc_y", "acc_z"):
            self._filters[k].reset()
        logger.info("Acceleration filter → %s", _name)

    def _on_gyro_filter(self, _name: str) -> None:
        for k in ("gyro_x", "gyro_y", "gyro_z"):
            self._filters[k].reset()
        logger.info("Gyroscope filter → %s", _name)

    def _toggle_log(self, checked: bool) -> None:
        if checked:
            self._csv_logger.start_logging()
            self._btn_log.setText("■  Stop Logging")
        else:
            self._csv_logger.stop_logging()
            self._btn_log.setText("●  Start Logging")

    # ── Main update tick  (50 Hz) ──────────────────────────────────────────
    def _tick(self) -> None:
        # Fetch latest datagram — non-blocking
        try:
            data = self._receiver.latest_data.popleft()
        except IndexError:
            return  # nothing new

        # Relative timestamp
        if self._t0 is None:
            self._t0 = data["timestamp"]
        t = data["timestamp"] - self._t0
        self._time_buf.append(t)

        acc_filt_name = self._cmb_acc.currentText()
        gyr_filt_name = self._cmb_gyro.currentText()
        params = self._filter_params()

        raw_v: Dict[str, float] = {}
        flt_v: Dict[str, float] = {}

        for k in ("acc_x", "acc_y", "acc_z"):
            r = data[k]
            raw_v[k] = r
            self._raw[k].append(r)
            f = self._filters[k].apply(r, acc_filt_name, params)
            flt_v[k] = f
            self._flt[k].append(f)

        for k in ("gyro_x", "gyro_y", "gyro_z"):
            r = data[k]
            raw_v[k] = r
            self._raw[k].append(r)
            f = self._filters[k].apply(r, gyr_filt_name, params)
            flt_v[k] = f
            self._flt[k].append(f)

        self._speed = data["speed"]
        self._rpm = data["rpm"]
        self._gear = data["gear"]

        # ── redraw plots ───────────────────────────────────────────────
        ta = np.array(self._time_buf)

        self._c_arx.setData(ta, np.array(self._raw["acc_x"]))
        self._c_ary.setData(ta, np.array(self._raw["acc_y"]))
        self._c_arz.setData(ta, np.array(self._raw["acc_z"]))
        self._c_afx.setData(ta, np.array(self._flt["acc_x"]))
        self._c_afy.setData(ta, np.array(self._flt["acc_y"]))
        self._c_afz.setData(ta, np.array(self._flt["acc_z"]))

        self._c_grx.setData(ta, np.array(self._raw["gyro_x"]))
        self._c_gry.setData(ta, np.array(self._raw["gyro_y"]))
        self._c_grz.setData(ta, np.array(self._raw["gyro_z"]))
        self._c_gfx.setData(ta, np.array(self._flt["gyro_x"]))
        self._c_gfy.setData(ta, np.array(self._flt["gyro_y"]))
        self._c_gfz.setData(ta, np.array(self._flt["gyro_z"]))

        # Rolling 10 s window
        if t > ROLLING_WINDOW_SEC:
            self._p_acc.setXRange(t - ROLLING_WINDOW_SEC, t, padding=0)
            # gyro follows automatically via setXLink

        # ── status labels ──────────────────────────────────────────────
        g = ("N" if self._gear == 0
             else ("R" if self._gear == 15 else str(self._gear)))
        self._lbl_vehicle.setText(
            f"Speed: {self._speed * 3.6:.1f} km/h  |  "
            f"RPM: {self._rpm:.0f}  |  Gear: {g}"
        )

        if self._csv_logger.is_logging:
            self._lbl_status.setText(f"🔴  Recording — {t:.1f} s elapsed")
            self._lbl_status.setStyleSheet("color:#ff4444; font-size:11px;")
        else:
            self._lbl_status.setText(f"⏹  Idle — {t:.1f} s elapsed")
            self._lbl_status.setStyleSheet("color:#666; font-size:11px;")

        # ── CSV logging ────────────────────────────────────────────────
        if self._csv_logger.is_logging:
            self._csv_logger.log([
                f"{data['timestamp']:.6f}",
                f"{raw_v['acc_x']:.6f}",  f"{flt_v['acc_x']:.6f}",
                f"{raw_v['acc_y']:.6f}",  f"{flt_v['acc_y']:.6f}",
                f"{raw_v['acc_z']:.6f}",  f"{flt_v['acc_z']:.6f}",
                f"{raw_v['gyro_x']:.6f}", f"{flt_v['gyro_x']:.6f}",
                f"{raw_v['gyro_y']:.6f}", f"{flt_v['gyro_y']:.6f}",
                f"{raw_v['gyro_z']:.6f}", f"{flt_v['gyro_z']:.6f}",
                f"{self._speed:.4f}",
                f"{self._rpm:.0f}",
                str(self._gear),
            ])

    # ── Shutdown ───────────────────────────────────────────────────────────
    def closeEvent(self, event) -> None:          # type: ignore[override]
        self._timer.stop()
        self._receiver.stop()
        self._csv_logger.shutdown()
        logger.info("Dashboard closed — goodbye!")
        event.accept()


# ═══════════════════════════════════════════════════════════════════════════
# Dark-mode palette
# ═══════════════════════════════════════════════════════════════════════════
def _apply_dark_theme(app: QApplication) -> None:
    """Apply a sleek dark palette + stylesheet to the entire application."""
    pal = QPalette()
    C = QPalette.ColorRole
    _set = pal.setColor
    _set(C.Window,          QColor(15,  15,  26))
    _set(C.WindowText,      QColor(200, 200, 220))
    _set(C.Base,            QColor(20,  20,  35))
    _set(C.AlternateBase,   QColor(30,  30,  50))
    _set(C.ToolTipBase,     QColor(25,  25,  40))
    _set(C.ToolTipText,     QColor(200, 200, 220))
    _set(C.Text,            QColor(200, 200, 220))
    _set(C.Button,          QColor(30,  30,  50))
    _set(C.ButtonText,      QColor(200, 200, 220))
    _set(C.BrightText,      QColor(255, 255, 255))
    _set(C.Highlight,       QColor(0,   120, 215))
    _set(C.HighlightedText, QColor(255, 255, 255))
    app.setPalette(pal)

    app.setStyleSheet("""
        QMainWindow { background-color: #0f0f1a; }

        QGroupBox {
            border: 1px solid #2a2a4a;
            border-radius: 6px;
            margin-top: 8px;
            padding-top: 14px;
            font-size: 12px;
        }
        QGroupBox::title {
            subcontrol-origin: margin;
            left: 10px;
            padding: 0 4px;
        }

        QComboBox, QSpinBox, QDoubleSpinBox {
            background-color: #1a1a2e;
            border: 1px solid #2a2a4a;
            border-radius: 4px;
            padding: 4px 8px;
            color: #c8c8dc;
            min-width: 80px;
            font-size: 12px;
        }
        QComboBox:hover, QSpinBox:hover, QDoubleSpinBox:hover {
            border-color: #0078d7;
        }
        QComboBox::drop-down { border: none; width: 20px; }
        QComboBox QAbstractItemView {
            background-color: #1a1a2e;
            color: #c8c8dc;
            selection-background-color: #0078d7;
            border: 1px solid #2a2a4a;
        }

        QLabel { color: #aaa; font-size: 11px; }

        QScrollBar:vertical {
            background: #0f0f1a; width: 8px;
        }
        QScrollBar::handle:vertical {
            background: #2a2a4a; border-radius: 4px; min-height: 20px;
        }
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
            height: 0;
        }
    """)


# ═══════════════════════════════════════════════════════════════════════════
# Entry point
# ═══════════════════════════════════════════════════════════════════════════
def main() -> None:
    """Launch the PCARS2 Telemetry Dashboard."""
    app = QApplication(sys.argv)
    app.setApplicationName("PCARS2 Telemetry Dashboard")
    _apply_dark_theme(app)

    receiver = TelemetryReceiver()
    csv_logger = CSVLogger(output_dir=os.getcwd())
    dashboard = TelemetryDashboard(receiver, csv_logger)

    receiver.start()

    def _shutdown():
        receiver.stop()
        csv_logger.shutdown()

    atexit.register(_shutdown)

    dashboard.show()
    logger.info(
        "PCARS2 Telemetry Dashboard launched — awaiting UDP on %s:%d …",
        UDP_IP, UDP_PORT,
    )
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
