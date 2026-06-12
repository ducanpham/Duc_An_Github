# DiRT Rally -- Telemetry Suite

A production-ready Python toolchain for **capturing**, **filtering**, **recording**, and **post-analysing** UDP telemetry from DiRT Rally.

![Architecture](https://img.shields.io/badge/Architecture-Multi--threaded-blue)
![Python](https://img.shields.io/badge/Python-3.8+-green)
![License](https://img.shields.io/badge/License-MIT-yellow)

---

## Features

| Feature | Description |
|---|---|
| **UDP Receiver** | Non-blocking socket on `127.0.0.1:20777` with timeout-based polling |
| **Packet Decoder** | Decodes 66-float DiRT Rally packets; derives angular velocities from orientation vectors |
| **Real-time Filters** | 2nd-order Butterworth LPF + Moving Average, hot-swappable at runtime |
| **Real-time Plots** | PyQtGraph dual-panel: Accelerations + Angular Velocities, Raw vs Filtered |
| **CSV Auto-Save** | On session close: `_dirtrally_YYYYMMDD_YYYY_raw.csv` + `_dirtrally_YYYYMMDD_YYYY_filter.csv` |
| **Post-Filter GUI** | Offline analysis with 6 filter types, FFT spectrum view, and CSV re-export |
| **Thread-safe** | `Queue`-based producer/consumer with `threading.Lock` for filter hot-swap |

## Architecture

```
  REAL-TIME                                POST-PROCESSING
  =========                                ===============

Thread A (Receiver)         Thread B (GUI)         post_filter_gui.py
+-------------------+      +---------------------+ +---------------------+
| UDP Socket Recv   |      | PyQt6 Event Loop    | | Load CSV            |
|       v           |      |       v             | |       v             |
| Packet Decoder    | Queue| QTimer tick (30 FPS) | | FilterEngine        |
|       v           |----->|       v             | |  - FFT spectral     |
| FilterBank.process|      | Circular buffers    | |  - Butterworth LPF  |
|       v           |      |       v             | |  - Butterworth HPF  |
| Queue.put()       |      | PyQtGraph setData() | |  - Butterworth BPF  |
+-------------------+      |       v             | |  - Kalman smoother  |
                            | CSV auto-save       | |  - Moving average   |
                            +---------------------+ |       v             |
                               |          |         | Time + FFT plots    |
                    _raw.csv --+          +-- _filter.csv --> Export CSV  |
                                                    +---------------------+
```

## Quick Start

### 1. Install dependencies
```bash
pip install -r requirements.txt
```

### 2. Enable UDP telemetry in DiRT Rally
Edit `hardware_settings_config.xml`:
```xml
<udp enabled="true" extradata="3" ip="127.0.0.1" port="20777" delay="1" />
```

### 3. Run the real-time dashboard
```bash
python dirt_rally_telemetry.py
```

### 4. (Optional) Test without the game
```bash
python telemetry_simulator.py          # 60 Hz synthetic data
python telemetry_simulator.py --hz 30  # custom rate
```

### 5. Close the dashboard to save CSV
When you close the window, two files are auto-saved:
```
_dirtrally_20260603_2026_raw.csv       # raw kinematic signals
_dirtrally_20260603_2026_filter.csv    # real-time filtered signals
```

### 6. Post-process with the filter tool
```bash
python post_filter_gui.py
python post_filter_gui.py --file _dirtrally_20260603_2026_raw.csv
```

## File Structure

```
TelemetryGame/
+-- dirt_rally_telemetry.py   # Real-time dashboard (receiver + DSP + plots + CSV export)
+-- post_filter_gui.py        # Post-processing filter & FFT analysis tool
+-- telemetry_simulator.py    # Synthetic UDP data generator for testing
+-- requirements.txt          # Python dependencies
+-- README.md                 # This file
```

## CSV Format

Both raw and filtered CSV files share the same column layout:

| Column | Unit | Description |
|---|---|---|
| `timestamp_s` | s | Game elapsed time |
| `speed_ms` | m/s | Vehicle speed |
| `accel_x_ms2` | m/s^2 | Lateral acceleration (Sway) |
| `accel_y_ms2` | m/s^2 | Vertical acceleration (Heave) |
| `accel_z_ms2` | m/s^2 | Longitudinal acceleration (Surge) |
| `gyro_roll_rads` | rad/s | Roll angular velocity |
| `gyro_pitch_rads` | rad/s | Pitch angular velocity |
| `gyro_yaw_rads` | rad/s | Yaw angular velocity |
| `gear` | - | Current gear (0=N, 1-6, 10=R) |
| `rpm` | rev/min | Engine RPM |
| `throttle` | 0-1 | Throttle position |
| `brake` | 0-1 | Brake position |

## Post-Filter Tool -- Available Filters

| Filter | Parameters | Description |
|---|---|---|
| **FFT Spectral** | Fc Low, Fc High | Brick-wall frequency-domain mask with Tukey taper |
| **Low-Pass Butterworth** | Fc, Order | Zero-phase (filtfilt) cascaded biquad sections |
| **High-Pass Butterworth** | Fc, Order | Zero-phase (filtfilt) cascaded biquad sections |
| **Band-Pass Butterworth** | Fc Low, Fc High, Order | Cascaded HPF + LPF |
| **Kalman Smoother** | Q (process), R (measurement) | Rauch-Tung-Striebel forward-backward smoother |
| **Moving Average** | Window size | Symmetric box-car convolution |

## Filter Mathematics

### Butterworth (2nd Order Biquad)

```
Analog:    H(s) = w0^2 / (s^2 + sqrt(2)*w0*s + w0^2)
Digital:   Bilinear transform with pre-warping
           K = 2*Fs,  w = 2*Fs*tan(pi*Fc/Fs)
           D = K^2 + sqrt(2)*K*w + w^2
           b0 = w^2/D,  b1 = 2*w^2/D,  b2 = w^2/D
           a1 = 2*(w^2-K^2)/D,  a2 = (K^2-sqrt(2)*K*w+w^2)/D
```

### Kalman (1-D Constant Model)

```
Predict:   x_pred = x_est,  P_pred = P_est + Q
Update:    K = P_pred / (P_pred + R)
           x_est = x_pred + K * (z - x_pred)
Smooth:    RTS backward pass for zero-lag estimate
```

## Real-Time Dashboard Controls

| Control | Range | Description |
|---|---|---|
| Filter Type | Butterworth / MA | Hot-swaps filter algorithm in real-time |
| Cutoff (Hz) | 0.5 - 25.0 | Butterworth -3 dB frequency |
| MA Window | 2 - 60 | Moving average sample count |

## License

MIT
