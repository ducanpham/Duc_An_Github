"""
DiRT Rally - Post-Processing Filter & Analysis Tool
=====================================================
Standalone GUI application for offline analysis of telemetry CSV files
exported by the real-time dashboard.

Supported Filters:
    - FFT Spectral Filter   (brick-wall frequency-domain mask)
    - Low-Pass Butterworth  (forward-backward, zero-phase)
    - High-Pass Butterworth (forward-backward, zero-phase)
    - Band-Pass Butterworth (forward-backward, zero-phase)
    - Kalman Smoother       (1-D constant-dynamics model)
    - Moving Average        (symmetric box-car convolution)

Usage:
    python post_filter_gui.py
    python post_filter_gui.py  --file _dirtrally_20260603_2026_raw.csv
"""

from __future__ import annotations

import sys
import csv
import os
import math
import argparse
import numpy as np
from typing import Optional, Dict, List

# ---------------------------------------------------------------------------
#  PyQt cross-version import
# ---------------------------------------------------------------------------
try:
    from PyQt6.QtWidgets import (
        QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
        QLabel, QComboBox, QDoubleSpinBox, QSpinBox, QPushButton,
        QFrame, QSplitter, QFileDialog, QStatusBar, QGroupBox,
        QCheckBox, QGridLayout, QMessageBox, QSizePolicy,
    )
    from PyQt6.QtCore import Qt, QSize
    from PyQt6.QtGui import QFont, QPalette, QColor, QIcon
    _PYQT6 = True
except ImportError:
    from PyQt6.QtWidgets import (  # type: ignore[no-redef]
        QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
        QLabel, QComboBox, QDoubleSpinBox, QSpinBox, QPushButton,
        QFrame, QSplitter, QFileDialog, QStatusBar, QGroupBox,
        QCheckBox, QGridLayout, QMessageBox, QSizePolicy,
    )
    from PyQt5.QtCore import Qt, QSize  # type: ignore[no-redef]
    from PyQt5.QtGui import QFont, QPalette, QColor, QIcon  # type: ignore[no-redef]
    _PYQT6 = False

import pyqtgraph as pg


# ═══════════════════════════════════════════════════════════════════════════════
#                         CONFIGURATION
# ═══════════════════════════════════════════════════════════════════════════════

DEFAULT_FS = 60.0       # Default sampling frequency (Hz)

# Column mapping from CSV header → internal channel name
CHANNEL_MAP = {
    "accel_x_ms2":      "Accel X  (Sway)",
    "accel_y_ms2":      "Accel Y  (Heave)",
    "accel_z_ms2":      "Accel Z  (Surge)",
    "gyro_roll_rads":   "Gyro Roll",
    "gyro_pitch_rads":  "Gyro Pitch",
    "gyro_yaw_rads":    "Gyro Yaw",
    "speed_ms":         "Speed (m/s)",
}

CHANNEL_COLORS = {
    "Accel X  (Sway)":  "#FF6B6B",
    "Accel Y  (Heave)": "#4ECB71",
    "Accel Z  (Surge)": "#4DA6FF",
    "Gyro Roll":        "#FFD93D",
    "Gyro Pitch":       "#C084FC",
    "Gyro Yaw":         "#22D3EE",
    "Speed (m/s)":      "#FF9F43",
}


# ═══════════════════════════════════════════════════════════════════════════════
#                    FILTER IMPLEMENTATIONS (offline / batch)
# ═══════════════════════════════════════════════════════════════════════════════

class FilterEngine:
    """
    Collection of offline digital filters operating on complete numpy arrays.

    All Butterworth variants use a manual implementation of the bilinear
    transform + forward-backward filtering (filtfilt) for zero-phase response,
    avoiding scipy dependency.
    """

    # ------------------------------------------------------------------
    #  Butterworth coefficient computation (Nth-order cascade of biquads)
    # ------------------------------------------------------------------

    @staticmethod
    def _butter_biquad_coeffs(fc: float, fs: float,
                               btype: str = "low") -> tuple:
        """
        Compute 2nd-order Butterworth biquad coefficients.

        Uses bilinear transform with pre-warping.

        Parameters:
            fc:    cutoff frequency (Hz)
            fs:    sampling frequency (Hz)
            btype: 'low' or 'high'

        Returns:
            (b, a) arrays of length 3 each
        """
        fc = min(fc, fs / 2.0 - 0.01)
        K = 2.0 * fs
        omega = 2.0 * fs * math.tan(math.pi * fc / fs)
        sqrt2 = math.sqrt(2.0)

        K2 = K * K
        w2 = omega * omega
        Kw = sqrt2 * K * omega
        D = K2 + Kw + w2

        if btype == "low":
            b0 = w2 / D
            b1 = 2.0 * w2 / D
            b2 = w2 / D
        else:  # high-pass
            b0 = K2 / D
            b1 = -2.0 * K2 / D
            b2 = K2 / D

        a0 = 1.0
        a1 = 2.0 * (w2 - K2) / D
        a2 = (K2 - Kw + w2) / D

        return (np.array([b0, b1, b2]),
                np.array([a0, a1, a2]))

    @staticmethod
    def _apply_biquad_forward(b: np.ndarray, a: np.ndarray,
                               x: np.ndarray) -> np.ndarray:
        """
        Apply biquad filter forward using Direct Form II Transposed.

        Difference equation:
            y[n] = b0*x[n] + w1
            w1   = b1*x[n] - a1*y[n] + w2
            w2   = b2*x[n] - a2*y[n]
        """
        N = len(x)
        y = np.zeros(N)
        w1 = 0.0
        w2 = 0.0
        b0, b1, b2 = b
        _, a1, a2 = a

        for i in range(N):
            yi = b0 * x[i] + w1
            w1 = b1 * x[i] - a1 * yi + w2
            w2 = b2 * x[i] - a2 * yi
            y[i] = yi
        return y

    @classmethod
    def _filtfilt_biquad(cls, b: np.ndarray, a: np.ndarray,
                          x: np.ndarray) -> np.ndarray:
        """
        Zero-phase filtering via forward-backward application (filtfilt).

        The signal is padded with reflected values to reduce edge transients,
        filtered forward, then filtered backward, and the padded region is
        removed.

        This ensures zero phase distortion and doubles the effective order.
        """
        # Pad with 3*max(len(a),len(b)) reflected samples
        pad_len = 3 * max(len(a), len(b))
        pad_len = min(pad_len, len(x) - 1)

        if pad_len > 0:
            x_padded = np.concatenate([
                2.0 * x[0] - x[pad_len:0:-1],     # reflected pre-pad
                x,
                2.0 * x[-1] - x[-2:-pad_len-2:-1], # reflected post-pad
            ])
        else:
            x_padded = x.copy()

        # Forward pass
        y_fwd = cls._apply_biquad_forward(b, a, x_padded)
        # Backward pass (reverse, filter, reverse)
        y_bwd = cls._apply_biquad_forward(b, a, y_fwd[::-1])[::-1]

        # Remove padding
        if pad_len > 0:
            return y_bwd[pad_len:-pad_len]
        return y_bwd

    # ------------------------------------------------------------------
    #  Public filter methods
    # ------------------------------------------------------------------

    @classmethod
    def lowpass(cls, signal: np.ndarray, fc: float, fs: float,
                order: int = 2) -> np.ndarray:
        """
        Butterworth low-pass filter (zero-phase).

        Higher orders are achieved by cascading 2nd-order sections.
        Each cascade doubles via filtfilt, so effective order = 2 * n_stages * 2.
        """
        b, a = cls._butter_biquad_coeffs(fc, fs, "low")
        y = signal.copy()
        n_stages = max(1, order // 2)
        for _ in range(n_stages):
            y = cls._filtfilt_biquad(b, a, y)
        return y

    @classmethod
    def highpass(cls, signal: np.ndarray, fc: float, fs: float,
                 order: int = 2) -> np.ndarray:
        """Butterworth high-pass filter (zero-phase)."""
        b, a = cls._butter_biquad_coeffs(fc, fs, "high")
        y = signal.copy()
        n_stages = max(1, order // 2)
        for _ in range(n_stages):
            y = cls._filtfilt_biquad(b, a, y)
        return y

    @classmethod
    def bandpass(cls, signal: np.ndarray, fc_low: float, fc_high: float,
                 fs: float, order: int = 2) -> np.ndarray:
        """
        Band-pass = high-pass(fc_low) then low-pass(fc_high).

        Ensures fc_low < fc_high.
        """
        if fc_low >= fc_high:
            fc_low, fc_high = fc_high, fc_low
        y = cls.highpass(signal, fc_low, fs, order)
        y = cls.lowpass(y, fc_high, fs, order)
        return y

    @classmethod
    def fft_spectral(cls, signal: np.ndarray, fc_low: float,
                      fc_high: float, fs: float) -> np.ndarray:
        """
        FFT spectral (brick-wall) filter.

        1. Compute FFT
        2. Zero out frequency bins outside [fc_low, fc_high]
        3. Inverse FFT

        This is a sharp (ideal) filter in the frequency domain.
        """
        N = len(signal)
        freqs = np.fft.rfftfreq(N, d=1.0 / fs)
        spectrum = np.fft.rfft(signal)

        # Brick-wall mask
        mask = np.ones(len(freqs), dtype=float)
        mask[freqs < fc_low] = 0.0
        mask[freqs > fc_high] = 0.0

        # Smooth edges (Tukey-style taper over 5% of bandwidth)
        bw = fc_high - fc_low
        taper_width = max(0.5, bw * 0.05)
        for i, f in enumerate(freqs):
            if fc_low <= f < fc_low + taper_width:
                mask[i] = 0.5 * (1.0 - math.cos(math.pi * (f - fc_low) / taper_width))
            elif fc_high - taper_width < f <= fc_high:
                mask[i] = 0.5 * (1.0 + math.cos(math.pi * (f - (fc_high - taper_width)) / taper_width))

        filtered_spectrum = spectrum * mask
        return np.fft.irfft(filtered_spectrum, n=N)

    @staticmethod
    def moving_average(signal: np.ndarray, window: int) -> np.ndarray:
        """
        Symmetric moving average via convolution.

        y[n] = (1/N) * sum(x[n-k] for k in range(N))

        Uses 'same' convolution mode to preserve signal length.
        Edge effects are handled by numpy's default zero-padding.
        """
        window = max(1, min(window, len(signal)))
        kernel = np.ones(window) / window
        return np.convolve(signal, kernel, mode="same")

    @staticmethod
    def kalman_smooth(signal: np.ndarray, process_noise: float = 0.01,
                       measurement_noise: float = 1.0) -> np.ndarray:
        """
        1-D Kalman smoother (constant-dynamics model).

        State model:
            x[k] = x[k-1] + w,     w ~ N(0, Q)    (process noise)
            z[k] = x[k]   + v,     v ~ N(0, R)    (measurement noise)

        Forward pass (standard Kalman filter):
            Predict:  x_pred = x_est,  P_pred = P_est + Q
            Update:   K = P_pred / (P_pred + R)
                      x_est = x_pred + K * (z - x_pred)
                      P_est = (1 - K) * P_pred

        Backward pass (Rauch-Tung-Striebel smoother):
            x_smooth[k] = x_filt[k] + C * (x_smooth[k+1] - x_pred[k+1])
            where C = P_filt[k] / P_pred[k+1]

        Parameters:
            signal:            input signal array
            process_noise:     Q - larger = trusts measurements more (less smooth)
            measurement_noise: R - larger = trusts model more (smoother)
        """
        N = len(signal)
        Q = process_noise
        R = measurement_noise

        # Forward pass arrays
        x_filt = np.zeros(N)
        P_filt = np.zeros(N)
        x_pred_arr = np.zeros(N)
        P_pred_arr = np.zeros(N)

        # Initialise from first measurement
        x_filt[0] = signal[0]
        P_filt[0] = R

        for k in range(1, N):
            # Predict
            x_pred = x_filt[k - 1]
            P_pred = P_filt[k - 1] + Q
            x_pred_arr[k] = x_pred
            P_pred_arr[k] = P_pred

            # Update
            K = P_pred / (P_pred + R)
            x_filt[k] = x_pred + K * (signal[k] - x_pred)
            P_filt[k] = (1.0 - K) * P_pred

        # Backward pass (RTS smoother)
        x_smooth = np.zeros(N)
        x_smooth[-1] = x_filt[-1]

        for k in range(N - 2, -1, -1):
            if P_pred_arr[k + 1] == 0:
                C = 0.0
            else:
                C = P_filt[k] / P_pred_arr[k + 1]
            x_smooth[k] = x_filt[k] + C * (x_smooth[k + 1] - x_pred_arr[k + 1])

        return x_smooth


# ═══════════════════════════════════════════════════════════════════════════════
#              CSV DATA CONTAINER
# ═══════════════════════════════════════════════════════════════════════════════

class TelemetryData:
    """Loads and stores CSV telemetry data with per-channel numpy arrays."""

    def __init__(self) -> None:
        self.time: Optional[np.ndarray] = None
        self.channels: Dict[str, np.ndarray] = {}
        self.fs: float = DEFAULT_FS
        self.filepath: str = ""
        self.n_samples: int = 0

    def load_csv(self, filepath: str) -> None:
        """
        Load a CSV file exported by the real-time dashboard.

        Expected header includes: timestamp_s, speed_ms, accel_x_ms2, ...
        """
        self.filepath = filepath
        self.channels.clear()

        with open(filepath, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            rows: List[dict] = list(reader)

        if not rows:
            raise ValueError("CSV file is empty.")

        self.n_samples = len(rows)

        # Parse timestamp
        self.time = np.array([float(r["timestamp_s"]) for r in rows])

        # Estimate Fs from timestamps
        if self.n_samples > 1:
            dt_mean = np.mean(np.diff(self.time))
            if dt_mean > 0:
                self.fs = 1.0 / dt_mean

        # Parse all known channels
        for csv_col, display_name in CHANNEL_MAP.items():
            if csv_col in rows[0]:
                self.channels[display_name] = np.array(
                    [float(r[csv_col]) for r in rows]
                )

    @property
    def duration_sec(self) -> float:
        if self.time is not None and len(self.time) > 1:
            return float(self.time[-1] - self.time[0])
        return 0.0


# ═══════════════════════════════════════════════════════════════════════════════
#            POST-FILTER GUI APPLICATION
# ═══════════════════════════════════════════════════════════════════════════════

class PostFilterApp(QMainWindow):
    """
    Offline post-processing filter & analysis dashboard.

    Layout:
    +-----------+----------------------------------------------------+
    | SIDEBAR   |  Plot 1: Time Domain (original + filtered overlay) |
    |           |                                                    |
    | File      +----------------------------------------------------+
    | Channels  |  Plot 2: Frequency Domain (FFT magnitude)          |
    | Filter    |           (original spectrum + filtered spectrum)   |
    | Params    |                                                    |
    | [Apply]   |                                                    |
    | [Export]  |                                                    |
    +-----------+----------------------------------------------------+
    """

    FILTER_TYPES = [
        "FFT Spectral Filter",
        "Low-Pass  (Butterworth)",
        "High-Pass (Butterworth)",
        "Band-Pass (Butterworth)",
        "Kalman Smoother",
        "Moving Average",
    ]

    def __init__(self, initial_file: Optional[str] = None) -> None:
        super().__init__()
        self._data = TelemetryData()
        self._filtered: Dict[str, np.ndarray] = {}
        self._active_channels: List[str] = []

        self._init_window()
        self._init_ui()
        self._init_plots()

        if initial_file and os.path.isfile(initial_file):
            self._load_file(initial_file)

    # ------------------------------------------------------------------ #
    #                       WINDOW & PALETTE                               #
    # ------------------------------------------------------------------ #

    def _init_window(self) -> None:
        self.setWindowTitle("DiRT Rally - Post-Processing Filter Tool")
        self.setMinimumSize(1360, 780)
        self.resize(1700, 950)

        pal = QPalette()
        bg   = QColor(12, 12, 20)
        base = QColor(20, 20, 32)
        txt  = QColor(210, 210, 225)
        hl   = QColor(77, 166, 255)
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
    #                            UI LAYOUT                                 #
    # ------------------------------------------------------------------ #

    _SS_FRAME = (
        "QFrame{background:rgba(20,20,32,240);border-radius:6px;}"
    )
    _SS_GROUP = (
        "QGroupBox{color:#9999CC;font-size:11px;font-weight:bold;"
        "  border:1px solid #2A2A44;border-radius:6px;margin-top:8px;padding-top:14px;}"
        "QGroupBox::title{subcontrol-origin:margin;left:10px;padding:0 4px;}"
    )
    _SS_BTN = (
        "QPushButton{background:#2A2A44;color:#D2D2E8;border:1px solid #3A3A56;"
        "  border-radius:5px;padding:7px 16px;font-weight:bold;font-size:11px;}"
        "QPushButton:hover{background:#3A3A56;border-color:#4DA6FF;}"
        "QPushButton:pressed{background:#4DA6FF;color:#000;}"
    )
    _SS_INPUT = (
        "QComboBox,QDoubleSpinBox,QSpinBox{"
        "  background:#14142A;color:#D2D2E0;border:1px solid #33334A;"
        "  border-radius:4px;padding:3px 6px;min-width:80px;}"
        "QComboBox:hover,QDoubleSpinBox:hover,QSpinBox:hover{border-color:#4DA6FF;}"
        "QComboBox::drop-down{border:none;}"
        "QComboBox QAbstractItemView{background:#14142A;color:#D2D2E0;"
        "  selection-background-color:#4DA6FF;}"
    )
    _SS_CHECK = (
        "QCheckBox{color:#BBBBDD;spacing:5px;font-size:11px;}"
        "QCheckBox::indicator{width:14px;height:14px;border-radius:3px;"
        "  border:1px solid #44446A;background:#14142A;}"
        "QCheckBox::indicator:checked{background:#4DA6FF;border-color:#4DA6FF;}"
    )
    _SS_LABEL = "QLabel{color:#9999BB;font-size:11px;}"

    def _init_ui(self) -> None:
        root = QWidget()
        self.setCentralWidget(root)
        main_h = QHBoxLayout(root)
        main_h.setContentsMargins(8, 6, 8, 6)
        main_h.setSpacing(8)

        # ══════════════  LEFT SIDEBAR  ══════════════
        sidebar = QFrame()
        sidebar.setFixedWidth(290)
        sidebar.setStyleSheet(self._SS_FRAME)
        sb_layout = QVBoxLayout(sidebar)
        sb_layout.setContentsMargins(10, 10, 10, 10)
        sb_layout.setSpacing(6)

        # ── File section ──
        grp_file = QGroupBox("FILE")
        grp_file.setStyleSheet(self._SS_GROUP)
        fl = QVBoxLayout(grp_file)

        btn_load = QPushButton("Load CSV...")
        btn_load.setStyleSheet(self._SS_BTN)
        btn_load.clicked.connect(self._on_load)
        fl.addWidget(btn_load)

        self._lbl_file = QLabel("No file loaded")
        self._lbl_file.setStyleSheet("color:#7777AA;font-size:10px;")
        self._lbl_file.setWordWrap(True)
        fl.addWidget(self._lbl_file)

        self._lbl_info = QLabel("")
        self._lbl_info.setStyleSheet("color:#6666AA;font-size:10px;")
        fl.addWidget(self._lbl_info)

        sb_layout.addWidget(grp_file)

        # ── Channel selection ──
        grp_ch = QGroupBox("CHANNELS")
        grp_ch.setStyleSheet(self._SS_GROUP + self._SS_CHECK)
        ch_layout = QVBoxLayout(grp_ch)
        self._ch_checks: Dict[str, QCheckBox] = {}
        for display_name in CHANNEL_MAP.values():
            cb = QCheckBox(display_name)
            cb.setChecked(True)
            cb.stateChanged.connect(self._on_channel_toggle)
            ch_layout.addWidget(cb)
            self._ch_checks[display_name] = cb
        sb_layout.addWidget(grp_ch)

        # ── Filter section ──
        grp_filt = QGroupBox("FILTER")
        grp_filt.setStyleSheet(self._SS_GROUP + self._SS_INPUT + self._SS_LABEL)
        fg = QGridLayout(grp_filt)
        fg.setSpacing(5)

        fg.addWidget(QLabel("Type:"), 0, 0)
        self._cmb_filter = QComboBox()
        self._cmb_filter.addItems(self.FILTER_TYPES)
        self._cmb_filter.currentIndexChanged.connect(self._on_filter_select)
        fg.addWidget(self._cmb_filter, 0, 1)

        fg.addWidget(QLabel("Order:"), 1, 0)
        self._spn_order = QSpinBox()
        self._spn_order.setRange(2, 10)
        self._spn_order.setValue(2)
        self._spn_order.setSingleStep(2)
        fg.addWidget(self._spn_order, 1, 1)

        # Cutoff freq (used by LPF / HPF / FFT)
        fg.addWidget(QLabel("Fc (Hz):"), 2, 0)
        self._spn_fc = QDoubleSpinBox()
        self._spn_fc.setRange(0.1, 30.0)
        self._spn_fc.setValue(5.0)
        self._spn_fc.setSingleStep(0.5)
        self._spn_fc.setDecimals(1)
        fg.addWidget(self._spn_fc, 2, 1)

        # Second cutoff (band-pass / FFT high)
        self._lbl_fc2 = QLabel("Fc High (Hz):")
        fg.addWidget(self._lbl_fc2, 3, 0)
        self._spn_fc2 = QDoubleSpinBox()
        self._spn_fc2.setRange(0.1, 30.0)
        self._spn_fc2.setValue(15.0)
        self._spn_fc2.setSingleStep(0.5)
        self._spn_fc2.setDecimals(1)
        fg.addWidget(self._spn_fc2, 3, 1)

        # MA window
        self._lbl_win = QLabel("Window:")
        fg.addWidget(self._lbl_win, 4, 0)
        self._spn_win = QSpinBox()
        self._spn_win.setRange(2, 200)
        self._spn_win.setValue(15)
        fg.addWidget(self._spn_win, 4, 1)

        # Kalman Q
        self._lbl_q = QLabel("Process Q:")
        fg.addWidget(self._lbl_q, 5, 0)
        self._spn_q = QDoubleSpinBox()
        self._spn_q.setRange(0.0001, 100.0)
        self._spn_q.setValue(0.01)
        self._spn_q.setSingleStep(0.01)
        self._spn_q.setDecimals(4)
        fg.addWidget(self._spn_q, 5, 1)

        # Kalman R
        self._lbl_r = QLabel("Meas. R:")
        fg.addWidget(self._lbl_r, 6, 0)
        self._spn_r = QDoubleSpinBox()
        self._spn_r.setRange(0.001, 1000.0)
        self._spn_r.setValue(1.0)
        self._spn_r.setSingleStep(0.1)
        self._spn_r.setDecimals(3)
        fg.addWidget(self._spn_r, 6, 1)

        sb_layout.addWidget(grp_filt)

        # ── Action buttons ──
        grp_act = QFrame()
        grp_act.setStyleSheet(self._SS_BTN)
        al = QVBoxLayout(grp_act)
        al.setSpacing(6)

        self._btn_apply = QPushButton("Apply Filter")
        self._btn_apply.clicked.connect(self._on_apply)
        self._btn_apply.setStyleSheet(
            "QPushButton{background:#1A5C26;color:#D2FFD8;border:1px solid #2A8C3A;"
            "  border-radius:5px;padding:8px 16px;font-weight:bold;font-size:12px;}"
            "QPushButton:hover{background:#2A8C3A;}"
            "QPushButton:pressed{background:#4ECB71;color:#000;}"
        )
        al.addWidget(self._btn_apply)

        self._btn_export = QPushButton("Export Filtered CSV...")
        self._btn_export.clicked.connect(self._on_export)
        al.addWidget(self._btn_export)

        self._btn_reset = QPushButton("Reset (Clear Filter)")
        self._btn_reset.clicked.connect(self._on_reset)
        al.addWidget(self._btn_reset)

        sb_layout.addWidget(grp_act)
        sb_layout.addStretch()

        main_h.addWidget(sidebar)

        # ══════════════  RIGHT PLOT AREA  ══════════════
        self._splitter = QSplitter(Qt.Orientation.Vertical)
        self._splitter.setStyleSheet(
            "QSplitter::handle{background:#2A2A3E;height:3px;}"
        )
        main_h.addWidget(self._splitter, stretch=1)

        # ── Status bar ──
        self._status = QStatusBar()
        self._status.setStyleSheet(
            "QStatusBar{background:#0C0C14;color:#6666AA;font-size:10px;}"
        )
        self.setStatusBar(self._status)
        self._status.showMessage("Ready. Load a CSV file to begin analysis.")

        # Initial visibility
        self._on_filter_select(0)

    # ------------------------------------------------------------------ #
    #                           PLOTS                                      #
    # ------------------------------------------------------------------ #

    def _init_plots(self) -> None:
        pg.setConfigOptions(antialias=True, useOpenGL=False)

        # ── Plot 1: Time domain ──
        self._p_time = pg.PlotWidget()
        self._style_plot(self._p_time, "Time Domain",
                         "Time (s)", "Amplitude")
        self._p_time.addLegend(
            offset=(10, 5), labelTextColor="#BBBBDD",
            labelTextSize="9pt", brush=pg.mkBrush(12, 12, 20, 180),
        )
        self._splitter.addWidget(self._p_time)

        # ── Plot 2: Frequency domain (FFT) ──
        self._p_fft = pg.PlotWidget()
        self._style_plot(self._p_fft, "Frequency Domain (FFT Magnitude)",
                         "Frequency (Hz)", "Magnitude")
        self._p_fft.addLegend(
            offset=(10, 5), labelTextColor="#BBBBDD",
            labelTextSize="9pt", brush=pg.mkBrush(12, 12, 20, 180),
        )
        self._splitter.addWidget(self._p_fft)

        # Store curve references for clearing
        self._time_curves: list = []
        self._fft_curves: list = []

    def _style_plot(self, pw: pg.PlotWidget, title: str,
                    xlabel: str, ylabel: str) -> None:
        pw.setBackground(QColor(16, 16, 26))
        pw.showGrid(x=True, y=True, alpha=0.12)
        pw.setTitle(title, color="#CCCCDD", size="11pt")
        pw.getAxis("bottom").setLabel(xlabel, color="#8888AA")
        pw.getAxis("left").setLabel(ylabel, color="#8888AA")
        pw.getAxis("bottom").setTextPen("#8888AA")
        pw.getAxis("left").setTextPen("#8888AA")
        pw.addItem(pg.InfiniteLine(
            pos=0, angle=0,
            pen=pg.mkPen(color="#2A2A44", width=1, style=Qt.PenStyle.DashLine),
        ))

    # ------------------------------------------------------------------ #
    #                   FILTER PARAMETER VISIBILITY                        #
    # ------------------------------------------------------------------ #

    def _on_filter_select(self, idx: int) -> None:
        """Show/hide parameter widgets based on selected filter type."""
        ftype = self.FILTER_TYPES[idx]

        # Defaults: hide everything
        for w in (self._spn_order, self._spn_fc, self._spn_fc2,
                  self._spn_win, self._spn_q, self._spn_r,
                  self._lbl_fc2, self._lbl_win, self._lbl_q, self._lbl_r):
            w.setVisible(False)

        # Always show Fc for most filters
        self._spn_fc.setVisible(True)

        if ftype == "FFT Spectral Filter":
            self._spn_order.setVisible(False)
            self._lbl_fc2.setVisible(True)
            self._spn_fc2.setVisible(True)

        elif ftype in ("Low-Pass  (Butterworth)", "High-Pass (Butterworth)"):
            self._spn_order.setVisible(True)

        elif ftype == "Band-Pass (Butterworth)":
            self._spn_order.setVisible(True)
            self._lbl_fc2.setVisible(True)
            self._spn_fc2.setVisible(True)

        elif ftype == "Kalman Smoother":
            self._spn_fc.setVisible(False)
            self._lbl_q.setVisible(True)
            self._spn_q.setVisible(True)
            self._lbl_r.setVisible(True)
            self._spn_r.setVisible(True)

        elif ftype == "Moving Average":
            self._spn_fc.setVisible(False)
            self._lbl_win.setVisible(True)
            self._spn_win.setVisible(True)

    # ------------------------------------------------------------------ #
    #                        FILE LOADING                                  #
    # ------------------------------------------------------------------ #

    def _on_load(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Open Telemetry CSV", "",
            "CSV Files (*.csv);;All Files (*)",
        )
        if path:
            self._load_file(path)

    def _load_file(self, path: str) -> None:
        try:
            self._data.load_csv(path)
        except Exception as e:
            QMessageBox.critical(self, "Load Error", f"Failed to load CSV:\n{e}")
            return

        self._filtered.clear()
        fname = os.path.basename(path)
        self._lbl_file.setText(fname)
        self._lbl_info.setText(
            f"{self._data.n_samples:,} samples  |  "
            f"Fs ~ {self._data.fs:.1f} Hz  |  "
            f"{self._data.duration_sec:.1f}s"
        )

        # Update checkboxes to reflect available channels
        for name, cb in self._ch_checks.items():
            available = name in self._data.channels
            cb.setEnabled(available)
            if not available:
                cb.setChecked(False)

        self._update_active_channels()
        self._redraw_plots()
        self._status.showMessage(f"Loaded: {fname}")

    def _on_channel_toggle(self, _state: int) -> None:
        self._update_active_channels()
        self._redraw_plots()

    def _update_active_channels(self) -> None:
        self._active_channels = [
            name for name, cb in self._ch_checks.items()
            if cb.isChecked() and cb.isEnabled()
        ]

    # ------------------------------------------------------------------ #
    #                     APPLY FILTER                                     #
    # ------------------------------------------------------------------ #

    def _on_apply(self) -> None:
        if not self._data.channels:
            self._status.showMessage("No data loaded.")
            return

        ftype = self._cmb_filter.currentText()
        fs = self._data.fs
        fc = self._spn_fc.value()
        fc2 = self._spn_fc2.value()
        order = self._spn_order.value()
        win = self._spn_win.value()
        Q = self._spn_q.value()
        R = self._spn_r.value()

        self._filtered.clear()

        for ch_name in self._active_channels:
            if ch_name not in self._data.channels:
                continue
            sig = self._data.channels[ch_name]

            if ftype == "FFT Spectral Filter":
                self._filtered[ch_name] = FilterEngine.fft_spectral(sig, fc, fc2, fs)
            elif ftype == "Low-Pass  (Butterworth)":
                self._filtered[ch_name] = FilterEngine.lowpass(sig, fc, fs, order)
            elif ftype == "High-Pass (Butterworth)":
                self._filtered[ch_name] = FilterEngine.highpass(sig, fc, fs, order)
            elif ftype == "Band-Pass (Butterworth)":
                self._filtered[ch_name] = FilterEngine.bandpass(sig, fc, fc2, fs, order)
            elif ftype == "Kalman Smoother":
                self._filtered[ch_name] = FilterEngine.kalman_smooth(sig, Q, R)
            elif ftype == "Moving Average":
                self._filtered[ch_name] = FilterEngine.moving_average(sig, win)

        self._redraw_plots()
        self._status.showMessage(f"Applied: {ftype} to {len(self._filtered)} channel(s)")

    def _on_reset(self) -> None:
        self._filtered.clear()
        self._redraw_plots()
        self._status.showMessage("Filter cleared.")

    # ------------------------------------------------------------------ #
    #                      PLOT RENDERING                                  #
    # ------------------------------------------------------------------ #

    def _redraw_plots(self) -> None:
        """Clear and redraw both time-domain and FFT plots."""
        # Clear old curves
        for c in self._time_curves:
            self._p_time.removeItem(c)
        for c in self._fft_curves:
            self._p_fft.removeItem(c)
        self._time_curves.clear()
        self._fft_curves.clear()

        # Remove old legends and re-add
        if self._p_time.plotItem.legend is not None:
            self._p_time.plotItem.legend.clear()
        if self._p_fft.plotItem.legend is not None:
            self._p_fft.plotItem.legend.clear()

        if self._data.time is None:
            return

        t = self._data.time
        # Relative time
        t_rel = t - t[0] if len(t) > 0 else t
        fs = self._data.fs

        for ch_name in self._active_channels:
            if ch_name not in self._data.channels:
                continue

            color = CHANNEL_COLORS.get(ch_name, "#AAAAAA")
            sig = self._data.channels[ch_name]

            # ── Time-domain: original (dotted) ──
            pen_raw = pg.mkPen(color=color, width=1.0,
                               style=Qt.PenStyle.DotLine)
            c_raw = self._p_time.plot(t_rel, sig, pen=pen_raw,
                                       name=f"{ch_name} (raw)")
            self._time_curves.append(c_raw)

            # ── FFT: original spectrum (dotted) ──
            freqs, mag = self._compute_fft(sig, fs)
            c_fft_raw = self._p_fft.plot(freqs, mag, pen=pen_raw,
                                          name=f"{ch_name} (raw)")
            self._fft_curves.append(c_fft_raw)

            # ── Filtered overlay (if available) ──
            if ch_name in self._filtered:
                filt = self._filtered[ch_name]
                pen_filt = pg.mkPen(color=color, width=2.4)

                c_filt = self._p_time.plot(t_rel, filt, pen=pen_filt,
                                            name=f"{ch_name} (filt)")
                self._time_curves.append(c_filt)

                freqs_f, mag_f = self._compute_fft(filt, fs)
                c_fft_f = self._p_fft.plot(freqs_f, mag_f, pen=pen_filt,
                                            name=f"{ch_name} (filt)")
                self._fft_curves.append(c_fft_f)

    @staticmethod
    def _compute_fft(signal: np.ndarray, fs: float) -> tuple:
        """Compute single-sided FFT magnitude spectrum."""
        N = len(signal)
        if N < 2:
            return np.array([0.0]), np.array([0.0])

        # Remove DC offset for cleaner spectrum
        sig_ac = signal - np.mean(signal)

        # Apply Hann window to reduce spectral leakage
        window = np.hanning(N)
        sig_windowed = sig_ac * window

        spectrum = np.fft.rfft(sig_windowed)
        freqs = np.fft.rfftfreq(N, d=1.0 / fs)

        # Magnitude (normalised)
        mag = 2.0 * np.abs(spectrum) / N
        mag[0] /= 2.0  # DC component

        return freqs, mag

    # ------------------------------------------------------------------ #
    #                       EXPORT FILTERED CSV                            #
    # ------------------------------------------------------------------ #

    def _on_export(self) -> None:
        if not self._filtered:
            QMessageBox.information(
                self, "Nothing to Export",
                "Apply a filter first, then export.",
            )
            return

        path, _ = QFileDialog.getSaveFileName(
            self, "Export Filtered CSV", "", "CSV Files (*.csv)",
        )
        if not path:
            return

        try:
            self._export_filtered(path)
            self._status.showMessage(f"Exported: {os.path.basename(path)}")
        except Exception as e:
            QMessageBox.critical(self, "Export Error", f"Failed:\n{e}")

    def _export_filtered(self, path: str) -> None:
        """Write filtered channel data to a new CSV file."""
        if self._data.time is None:
            return

        header = ["timestamp_s"] + list(self._filtered.keys())
        N = len(self._data.time)

        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(header)
            for i in range(N):
                row = [f"{self._data.time[i]:.4f}"]
                for ch in self._filtered:
                    row.append(f"{self._filtered[ch][i]:.6f}")
                w.writerow(row)


# ═══════════════════════════════════════════════════════════════════════════════
#                          ENTRY POINT
# ═══════════════════════════════════════════════════════════════════════════════

def main() -> None:
    parser = argparse.ArgumentParser(
        description="DiRT Rally telemetry post-processing filter tool."
    )
    parser.add_argument("--file", "-f", default=None,
                        help="CSV file to load on startup")
    args = parser.parse_args()

    app = QApplication(sys.argv)
    app.setStyle("Fusion")

    win = PostFilterApp(initial_file=args.file)
    win.show()

    code = app.exec() if _PYQT6 else app.exec_()
    sys.exit(code)


if __name__ == "__main__":
    main()
