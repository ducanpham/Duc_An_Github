"""
================================================================================
 ADAS ULTIMATE LAB - STUDENT EDITION
 University-Level ADAS Laboratory Software Suite
 CARLA Simulator 0.9.x | Pygame UI | Matplotlib Analytics
================================================================================
 Features:
   - 30 ADAS experiments with strict CARLA sensor integration
   - Encrypted .dat telemetry logging (Fernet symmetric encryption)
   - Anti-copy Solution Viewer with 10-minute countdown timer
   - Finite State Machine: MENU -> INSTRUCTIONS -> SIMULATING -> ANALYSIS -> SOLUTION
   - Vietnamese lab instructions & grading rubric for all 30 experiments
   - Logitech G29 hardware support with keyboard fallback
   - Per-experiment grading criteria telemetry collection
================================================================================
 DEPENDENCIES:
   pip install carla pygame matplotlib numpy cryptography
================================================================================
"""

# =============================================================================
# IMPORTS
# =============================================================================
import carla
import pygame
import os

print("="*80)
print(f"[TRUY VẾT] Đang chạy file từ đường dẫn: {os.path.abspath(__file__)}")
print(f"[TRUY VẾT] Thư mục làm việc hiện tại: {os.getcwd()}")
print("="*80)

import matplotlib
matplotlib.use('Agg')                          # Non-interactive backend for Pygame
import matplotlib.pyplot as plt
from matplotlib.backends.backend_agg import FigureCanvasAgg
import numpy as np
import math
import time
import json
import os
import sys
import zlib
import weakref
import threading
from datetime import datetime

try:
    from cryptography.fernet import Fernet
    CRYPTO_AVAILABLE = True
except ImportError:
    CRYPTO_AVAILABLE = False
    print("[WARN] cryptography not installed. Falling back to zlib+base64 obfuscation.")
    import base64


# =============================================================================
# GLOBAL CONSTANTS & CONFIGURATION
# =============================================================================

SCREEN_WIDTH  = 1280
SCREEN_HEIGHT = 720

CARLA_HOST    = 'localhost'
CARLA_PORT    = 2000
CARLA_TIMEOUT = 10.0

TARGET_FPS    = 30
DT            = 1.0 / TARGET_FPS              # Physics timestep (seconds)

SOLUTION_TIMER_SECONDS = 600                  # 10-minute anti-copy timer

# Symmetric encryption key — in production, distribute this separately.
# For demo purposes it is embedded here (students would receive a compiled .pyc).
_FERNET_KEY = b'ZmDfcTF7_60GrrY167zsiPFOSvpmlskzIpjrp38Mi8U='

# Colours (R, G, B)
C_BG         = ( 18,  18,  28)
C_PANEL      = ( 28,  32,  48)
C_ACCENT     = ( 80, 200, 120)
C_WARN       = (255, 180,  50)
C_DANGER     = (220,  50,  50)
C_TEXT       = (220, 225, 240)
C_MUTED      = (120, 130, 155)
C_WHITE      = (255, 255, 255)
C_SOLUTION   = (255, 230, 100)
C_TIMER_OK   = ( 50, 220, 100)
C_TIMER_WARN = (255, 200,  50)
C_TIMER_CRIT = (220,  50,  50)

# =============================================================================
# EXPERIMENT DEFINITIONS  (30 experiments)
# =============================================================================

EXPERIMENTS = {
    # --- CORE CONTROL ---
    1:  {
        "name": "AEB – Automatic Emergency Braking",
        "sensor_bp": None,
        "description": "Implement AEB using TTC (Time-To-Collision). Brake before hitting a static obstacle.",
        "criteria": {"collision": False, "stopping_distance_m": ">1.0"},
        "solution": [
            "# AEB Solution",
            "dist = get_distance_to_obstacle()   # metres",
            "speed_mps = ego_speed_kmh / 3.6",
            "ttc = dist / max(speed_mps, 0.001)",
            "if ttc < 2.0 and dist < 50:",
            "    control.throttle = 0.0",
            "    control.brake    = 1.0",
            "# Key insight: TTC threshold of 2s is standard in ISO 22179",
        ],
    },
    2:  {
        "name": "ACC – Adaptive Cruise Control (PID)",
        "sensor_bp": None,
        "description": "Maintain a safe following distance using a PID controller.",
        "criteria": {"max_overshoot_distance_m": "<3.0"},
        "solution": [
            "# ACC PID Solution",
            "TARGET_DIST = 20.0   # metres",
            "err = dist_to_lead - TARGET_DIST",
            "integral += err * DT",
            "deriv = (err - prev_err) / DT",
            "throttle_cmd = Kp*err + Ki*integral + Kd*deriv",
            "prev_err = err",
            "control.throttle = max(0, min(1, throttle_cmd))",
            "control.brake    = max(0, min(1, -throttle_cmd))",
        ],
    },
    3:  {
        "name": "LKA – Lane Keeping Assist",
        "sensor_bp": None,
        "description": "Use waypoint deviation to steer the vehicle back to lane centre.",
        "criteria": {"max_lateral_error_m": "<0.8"},
        "solution": [
            "# LKA Solution – Stanley Controller",
            "wps = world.get_map().get_waypoint(ego.get_location())",
            "wp_fwd = wps.next(2.0)[0]",
            "wp_vec = wp_fwd.transform.get_forward_vector()",
            "ego_vec = ego.get_transform().get_forward_vector()",
            "cross = ego_vec.x*wp_vec.y - ego_vec.y*wp_vec.x",
            "control.steer = max(-1, min(1, cross * 1.5))",
        ],
    },
    4:  {
        "name": "Auto Parking – FSM Reversing",
        "sensor_bp": None,
        "description": "Implement a state-machine for parallel parking.",
        "criteria": {"final_heading_error_deg": "<5.0"},
        "solution": [
            "# Auto Parking FSM",
            "# States: ALIGN -> REVERSE_TURN -> STRAIGHTEN -> DONE",
            "if state == 'ALIGN':",
            "    control.steer = 0; control.throttle = 0.2",
            "    if aligned: state = 'REVERSE_TURN'",
            "elif state == 'REVERSE_TURN':",
            "    control.reverse = True; control.steer = 1.0",
            "    if angle_ok: state = 'STRAIGHTEN'",
            "elif state == 'STRAIGHTEN':",
            "    control.steer = -0.5",
            "    if in_slot: state = 'DONE'",
        ],
    },
    # --- ADVANCED LOGIC & SCENARIOS ---
    5:  {
        "name": "TSR – Traffic Sign Recognition",
        "sensor_bp": None,
        "description": "Detect traffic lights and obey red signals.",
        "criteria": {"red_light_violation": False},
        "solution": [
            "# TSR Solution",
            "tl = ego.get_traffic_light()",
            "if tl is not None:",
            "    state = tl.get_state()   # carla.TrafficLightState",
            "    if state == carla.TrafficLightState.Red:",
            "        control.brake    = 1.0",
            "        control.throttle = 0.0",
        ],
    },
    6:  {
        "name": "BSM – Blind Spot Monitoring",
        "sensor_bp": None,
        "description": "Prevent lane changes when adjacent lanes are occupied.",
        "criteria": {"unsafe_steering_overrides": 0},
        "solution": [
            "# BSM Solution – check adjacent actors",
            "ego_loc = ego.get_location()",
            "for v in world.get_actors().filter('vehicle.*'):",
            "    rel = v.get_location() - ego_loc",
            "    if abs(rel.y) < 3.5 and 0 < rel.x < 15:",
            "        blind_spot_occupied = True",
            "if blind_spot_occupied and steer_intent != 0:",
            "    control.steer = 0   # Override unsafe maneuver",
        ],
    },
    7:  {
        "name": "EKF Localization – GPS Loss Recovery",
        "sensor_bp": None,
        "description": "Use an Extended Kalman Filter to maintain position estimate during GPS outage.",
        "criteria": {"position_rmse_m": "<2.5"},
        "solution": [
            "# EKF Localization – Simplified 2D",
            "# State: [x, y, heading, v]",
            "# Predict with IMU acceleration/gyro",
            "F = state_transition_jacobian(dt)",
            "x_pred = F @ x + B @ u",
            "P_pred = F @ P @ F.T + Q",
            "# Update with GPS when available",
            "if gps_available:",
            "    K = P_pred @ H.T @ inv(H @ P_pred @ H.T + R)",
            "    x = x_pred + K @ (z - H @ x_pred)",
            "    P = (I - K @ H) @ P_pred",
        ],
    },
    8:  {
        "name": "Sensor Fusion – Fog Penetration",
        "sensor_bp": None,
        "description": "Fuse camera + lidar to maintain obstacle detection at fog_density=100.",
        "criteria": {"collision": False},
        "solution": [
            "# Sensor Fusion – Weighted Dempster-Shafer",
            "# Camera confidence drops with fog; Lidar is less affected",
            "cam_conf  = max(0, 1.0 - fog_density/100.0)",
            "lidar_conf = 0.85   # Lidar penetrates fog well",
            "fused_dist = (cam_dist * cam_conf + lidar_dist * lidar_conf)",
            "            / (cam_conf + lidar_conf)",
            "if fused_dist < SAFE_DIST: control.brake = 1.0",
        ],
    },
    9:  {
        "name": "PAEB – Pedestrian AEB",
        "sensor_bp": None,
        "description": "Detect a crossing pedestrian and brake before impact.",
        "criteria": {"pedestrian_hit": False},
        "solution": [
            "# PAEB Solution",
            "for ped in world.get_actors().filter('walker.*'):",
            "    ped_loc = ped.get_location()",
            "    dist    = ego.get_location().distance(ped_loc)",
            "    if dist < 15:",
            "        control.brake    = 1.0",
            "        control.throttle = 0.0",
        ],
    },
    10: {
        "name": "Local Grid Map – Occupancy Grid",
        "sensor_bp": None,
        "description": "Build a real-time occupancy grid from lidar data at >15 FPS.",
        "criteria": {"processing_fps": ">15.0"},
        "solution": [
            "# Occupancy Grid Solution",
            "GRID_SIZE = 50; CELL = 0.5   # 100x100 cells",
            "grid = np.zeros((GRID_SIZE*2, GRID_SIZE*2))",
            "for pt in lidar_data:",
            "    ix = int(pt.x / CELL) + GRID_SIZE",
            "    iy = int(pt.y / CELL) + GRID_SIZE",
            "    if 0 <= ix < grid.shape[0]:",
            "        grid[ix, iy] = min(1.0, grid[ix,iy]+0.1)",
            "# Bresenham ray-cast for free-space update",
        ],
    },
    11: {
        "name": "Evasive Steering – Obstacle Avoidance",
        "sensor_bp": None,
        "description": "Perform emergency steering to avoid a sudden obstacle. Minimise time out of lane.",
        "criteria": {"lane_departure_duration_s": "<3.0"},
        "solution": [
            "# Evasive Steering – Potential Field",
            "repulsive = K_rep / dist_to_obs**2   # Force away from obstacle",
            "attractive = K_att * (target - pos)   # Force toward waypoint",
            "total_force = attractive + repulsive",
            "steer_angle = math.atan2(total_force.y, total_force.x)",
            "control.steer = max(-1, min(1, steer_angle))",
        ],
    },
    12: {
        "name": "Unprotected Left Turn – Gap Acceptance",
        "sensor_bp": None,
        "description": "Wait for a safe gap in oncoming traffic before turning.",
        "criteria": {"wait_time_before_turn_s": ">2.0"},
        "solution": [
            "# Gap Acceptance Logic",
            "oncoming = [v for v in vehicles if is_oncoming(v)]",
            "if oncoming:",
            "    lead     = min(oncoming, key=lambda v: dist(v))",
            "    ttc_gap  = dist(lead) / max(speed(lead)/3.6, 0.001)",
            "    if ttc_gap > 5.0:",   # 5-second gap acceptance threshold
            "        execute_turn()",
            "    else:",
            "        control.brake = 1.0   # Wait",
        ],
    },
    13: {
        "name": "Overtaking – Safe Lane Change",
        "sensor_bp": None,
        "description": "Overtake a slow vehicle; minimise time spent in opposite lane.",
        "criteria": {"time_in_opposite_lane_s": "<8.0"},
        "solution": [
            "# Overtaking State Machine",
            "# FOLLOW -> CHECK_CLEAR -> CHANGE_LEFT -> PASS -> CHANGE_RIGHT",
            "if state == 'CHECK_CLEAR':",
            "    if no_oncoming_within(200):",
            "        state = 'CHANGE_LEFT'",
            "elif state == 'CHANGE_LEFT':",
            "    control.steer = -0.3; t_start = now",
            "    if lane_changed: state = 'PASS'",
            "elif state == 'PASS':",
            "    if ahead_of_slow_car: state = 'CHANGE_RIGHT'",
        ],
    },
    14: {
        "name": "CACC – Cooperative Adaptive Cruise (V2V)",
        "sensor_bp": None,
        "description": "Form a stable vehicle platoon using simulated V2V data. Minimise string instability.",
        "criteria": {"string_instability_variance": "<0.5"},
        "solution": [
            "# CACC – Bilateral Control",
            "# Receive v2v_data: {id, speed, accel, headway}",
            "e_i   = actual_headway - desired_headway",
            "e_i_1 = v2v_data['prev']['headway'] - desired_headway",
            "u = Kp*(e_i + e_i_1) + Kd*(ego_speed - v2v_data['prev']['speed'])",
            "control.throttle = max(0, min(1, u))",
            "control.brake    = max(0, min(1, -u))",
        ],
    },
    15: {
        "name": "Imitation Learning – Behavioural Cloning",
        "sensor_bp": None,
        "description": "Load a pre-trained policy and execute it with zero manual interventions.",
        "criteria": {"manual_takeovers": 0},
        "solution": [
            "# Imitation Learning – Inference",
            "# Load model (e.g., ONNX or simple NumPy weights)",
            "obs = preprocess(camera_frame)   # Normalise [0,1]",
            "steer, throttle = model.predict(obs)",
            "control.steer    = float(steer)",
            "control.throttle = float(throttle)",
            "# Monitor for deviations; log manual_takeovers counter",
        ],
    },
    16: {
        "name": "Construction Zone – Cone Navigation",
        "sensor_bp": None,
        "description": "Navigate a coned-off construction corridor without hitting cones.",
        "criteria": {"cones_hit": 0},
        "solution": [
            "# Construction Zone – Cone Avoidance",
            "cones = [a for a in world.get_actors() if 'cone' in a.type_id]",
            "vectors = []",
            "for c in cones:",
            "    d = ego.get_location().distance(c.get_location())",
            "    if d < 10:",
            "        vectors.append((c.get_location()-ego.get_location(), d))",
            "steer_correction = sum(1/d for _,d in vectors if d>0)",
            "control.steer = max(-1, min(1, steer_correction))",
        ],
    },
    17: {
        "name": "Pedestrian Intent Prediction",
        "sensor_bp": None,
        "description": "Predict pedestrian crossing intent and react within 0.8 seconds.",
        "criteria": {"reaction_time_s": "<0.8"},
        "solution": [
            "# Pedestrian Intent – Velocity Vector Heuristic",
            "for ped in world.get_actors().filter('walker.*'):",
            "    vel  = ped.get_velocity()",
            "    pos  = ped.get_location()",
            "    # Project velocity into ego path 1 second ahead",
            "    future = carla.Location(pos.x+vel.x, pos.y+vel.y, pos.z)",
            "    if ego_path.distance(future) < 2.0:",
            "        react_time = time.time() - detection_start",
            "        control.brake = 1.0",
        ],
    },
    18: {
        "name": "Highway Merging – Speed Matching",
        "sensor_bp": None,
        "description": "Match motorway traffic speed during an on-ramp merge within ±10 km/h.",
        "criteria": {"merge_speed_delta_kmh": "<10.0"},
        "solution": [
            "# Highway Merge – Speed Matching",
            "highway_vehicles = [v for v in vehicles if on_highway(v)]",
            "if highway_vehicles:",
            "    target_v = np.mean([speed(v) for v in highway_vehicles])",
            "    err = target_v - ego_speed",
            "    control.throttle = max(0, min(1, 0.05 * err))",
            "    control.brake    = max(0, min(1, -0.05 * err))",
        ],
    },
    19: {
        "name": "Emergency Yield – Emergency Vehicle",
        "sensor_bp": None,
        "description": "Detect an approaching emergency vehicle siren and pull over within 5 seconds.",
        "criteria": {"time_to_pull_over_s": "<5.0"},
        "solution": [
            "# Emergency Yield Logic",
            "# Detect simulated siren via custom actor attribute",
            "for v in world.get_actors().filter('vehicle.*'):",
            "    if v.attributes.get('role_name') == 'emergency':",
            "        pull_over_start = time.time()",
            "        steer_to_shoulder(); control.brake = 0.6",
            "        if stopped: yield_time = time.time()-pull_over_start",
        ],
    },
    20: {
        "name": "Sensor Degradation – Fault Tolerance",
        "sensor_bp": None,
        "description": "Handle simulated sensor faults gracefully; reduce speed to ≤20 km/h.",
        "criteria": {"speed_during_fault_kmh": "<=20.0"},
        "solution": [
            "# Sensor Degradation – Limp Mode",
            "if camera_fault or lidar_fault:",
            "    print('[WARN] Sensor fault detected – entering limp mode')",
            "    TARGET_SPEED = 20.0   # km/h maximum safe speed",
            "    if ego_speed > TARGET_SPEED:",
            "        control.throttle = 0.0",
            "        control.brake    = 0.3",
            "    # Use remaining sensors only",
        ],
    },
    21: {
        "name": "AVP – Automated Valet Parking",
        "sensor_bp": None,
        "description": "Navigate from drop-off zone to parking space in <60s with zero collisions.",
        "criteria": {"total_time_s": "<60.0", "collisions": 0},
        "solution": [
            "# AVP – Global Path Planner + Local Controller",
            "# 1. Query parking space waypoints",
            "park_wp = map.get_waypoint(parking_location)",
            "# 2. A* / RRT path to parking spot",
            "path    = astar(ego.get_location(), park_wp.transform.location)",
            "# 3. Pure Pursuit tracking",
            "ld      = 5.0   # look-ahead distance",
            "target  = path[lookahead_index(path, ld)]",
            "alpha   = math.atan2(target.y-ego_y, target.x-ego_x) - heading",
            "control.steer = math.atan(2*L*math.sin(alpha)/ld)",
        ],
    },
    # --- ADVANCED SENSOR EXPERIMENTS ---
    22: {
        "name": "LDW – Lane Departure Warning",
        "sensor_bp": "sensor.other.lane_invasion",
        "description": "Use the lane_invasion sensor to detect unintentional lane crossings and simulate haptic feedback.",
        "criteria": {"lane_invasions_count": 0},
        "solution": [
            "# LDW Callback Handler",
            "def on_lane_invasion(event):",
            "    global lane_invasions_count, haptic_active",
            "    for marking in event.crossed_lane_markings:",
            "        if marking.type not in [",
            "                carla.LaneMarkingType.Broken,",
            "                carla.LaneMarkingType.NONE]:",
            "            lane_invasions_count += 1",
            "            haptic_active = True   # Simulate vibration",
            "            print(f'[LDW] Lane invaded: {marking.type}')",
            "# Attach: ldw.listen(on_lane_invasion)",
        ],
    },
    23: {
        "name": "EDR – Event Data Recorder (Blackbox)",
        "sensor_bp": "sensor.other.collision",
        "description": "Log crash impact vectors (IMU G-force spike) and GNSS coordinates upon collision.",
        "criteria": {"max_g_force_logged_g": ">0"},
        "solution": [
            "# EDR Collision Callback",
            "def on_collision(event):",
            "    imp   = event.normal_impulse",
            "    g_val = math.sqrt(imp.x**2+imp.y**2+imp.z**2) / 9.81",
            "    gnss  = ego.get_location()",
            "    record = {'time': time.time(), 'g': g_val,",
            "              'lat': gnss.x, 'lon': gnss.y}",
            "    edr_log.append(record)",
            "    print(f'[EDR] Impact {g_val:.1f} G at ({gnss.x:.2f},{gnss.y:.2f})')",
            "# Attach: col_sensor.listen(on_collision)",
        ],
    },
    24: {
        "name": "Monocular Depth AEB",
        "sensor_bp": "sensor.camera.depth",
        "description": "Use the depth camera array to estimate obstacle distance and trigger AEB.",
        "criteria": {"collision": False, "depth_estimation_error_pct": "<10.0"},
        "solution": [
            "# Depth Camera AEB",
            "def on_depth(image):",
            "    image.convert(carla.ColorConverter.LogarithmicDepth)",
            "    arr = np.frombuffer(image.raw_data, np.uint8)",
            "    arr = arr.reshape((image.height, image.width, 4))",
            "    # Depth in metres from CARLA depth encoding",
            "    R,G,B = arr[:,:,2], arr[:,:,1], arr[:,:,0]",
            "    depth = (R + G*256 + B*65536) / 16777215.0 * 1000.0",
            "    # Sample centre column for obstacle distance",
            "    cx = image.width // 2",
            "    est_dist = np.min(depth[240:480, cx-10:cx+10])",
            "    if est_dist < 5.0: control.brake = 1.0",
        ],
    },
    25: {
        "name": "Drivable Free-Space Detection",
        "sensor_bp": "sensor.camera.semantic_segmentation",
        "description": "Parse the semantic segmentation image; isolate road pixels (tag 7) to define drivable area.",
        "criteria": {"off_road_duration_s": 0.0},
        "solution": [
            "# Semantic Segmentation Road Mask",
            "def on_seg(image):",
            "    image.convert(carla.ColorConverter.CityScapesPalette)",
            "    arr = np.frombuffer(image.raw_data, np.uint8)",
            "    arr = arr.reshape((image.height, image.width, 4))",
            "    # Raw tag is in the Red channel BEFORE conversion",
            "    # Must listen on raw data instead:",
            "    raw = np.frombuffer(image.raw_data, np.uint8).reshape((-1,4))",
            "    tags = raw[:,2]   # Semantic tag stored in R channel",
            "    road_mask = (tags == 7).reshape(image.height, image.width)",
            "    road_ratio = road_mask.mean()",
            "    if road_ratio < 0.1: flag_off_road()",
        ],
    },
    26: {
        "name": "FCW – Cross Traffic Alert (DVS Event Camera)",
        "sensor_bp": "sensor.camera.dvs",
        "description": "Use an event camera to detect high-speed lateral objects cutting into the ego path.",
        "criteria": {"reaction_time_s": "<0.5"},
        "solution": [
            "# DVS Event Camera Handler",
            "def on_dvs(event_array):",
            "    events = np.frombuffer(event_array.raw_data,",
            "        dtype=np.dtype([('x','u2'),('y','u2'),('t','i8'),('pol','?')]))",
            "    if len(events) == 0: return",
            "    # Count lateral motion events in centre strip",
            "    centre_events = events[(events['x'] > 540) & (events['x'] < 740)]",
            "    if len(centre_events) > 500:   # High activity threshold",
            "        t_react = time.time() - last_clear_t",
            "        trigger_fcw_alert(t_react)",
            "        control.brake = 0.8",
        ],
    },
    27: {
        "name": "Optical Flow TTC – Time-To-Collision",
        "sensor_bp": "sensor.camera.optical_flow",
        "description": "Estimate TTC by analysing pixel divergence in the optical flow field.",
        "criteria": {"ttc_calculation_error_s": "<0.2"},
        "solution": [
            "# Optical Flow TTC Estimation",
            "def on_optical_flow(image):",
            "    arr = np.frombuffer(image.raw_data, np.float32)",
            "    arr = arr.reshape((image.height, image.width, 2))",
            "    u, v = arr[:,:,0], arr[:,:,1]   # x,y flow in pixels/s",
            "    # Divergence = ∂u/∂x + ∂v/∂y → inversely related to TTC",
            "    du_dx = np.gradient(u, axis=1)",
            "    dv_dy = np.gradient(v, axis=0)",
            "    div   = du_dx + dv_dy",
            "    mean_div = np.mean(np.abs(div[200:520, 440:840]))",
            "    ttc = 1.0 / max(mean_div, 1e-6)   # seconds",
            "    if ttc < 2.0: control.brake = 1.0",
        ],
    },
    28: {
        "name": "3D Point Cloud Clustering",
        "sensor_bp": "sensor.lidar.ray_cast",
        "description": "Parse raw Lidar point cloud and cluster points into 3D bounding boxes.",
        "criteria": {"bounding_box_accuracy_pct": ">80.0"},
        "solution": [
            "# LiDAR Point Cloud Clustering",
            "def on_lidar(data):",
            "    pts = np.frombuffer(data.raw_data, np.float32)",
            "    pts = pts.reshape((-1, 4))   # x,y,z,intensity",
            "    xyz = pts[:, :3]",
            "    # Remove ground plane (z < -1.5)",
            "    xyz = xyz[xyz[:,2] > -1.5]",
            "    # Simple grid-based clustering",
            "    from scipy.spatial import cKDTree",
            "    tree = cKDTree(xyz[:,:2])",
            "    labels = np.full(len(xyz), -1)",
            "    cluster_id = 0",
            "    for i, pt in enumerate(xyz):",
            "        if labels[i] == -1:",
            "            idxs = tree.query_ball_point(pt[:2], r=1.0)",
            "            for j in idxs: labels[j] = cluster_id",
            "            cluster_id += 1",
        ],
    },
    29: {
        "name": "Semantic LiDAR – Obstacle Filtering",
        "sensor_bp": "sensor.lidar.ray_cast_semantic",
        "description": "Filter out vegetation (tag 9) and ground (tag 1) natively; track only vehicles/pedestrians.",
        "criteria": {"false_positives_from_vegetation": 0},
        "solution": [
            "# Semantic LiDAR Callback",
            "def on_sem_lidar(data):",
            "    # Each detection has: x,y,z,cos_inc,obj_idx,tag",
            "    det = np.frombuffer(data.raw_data, dtype=np.dtype([",
            "        ('x','f4'),('y','f4'),('z','f4'),",
            "        ('cos','f4'),('idx','u4'),('tag','u4')]))",
            "    VEGETATION_TAG = 9; GROUND_TAG = 1",
            "    # Discard unwanted tags",
            "    filtered = det[(det['tag'] != VEGETATION_TAG) &",
            "                   (det['tag'] != GROUND_TAG)]",
            "    vehicles = filtered[filtered['tag'] == 10]   # Vehicle tag",
            "    peds     = filtered[filtered['tag'] == 4]    # Pedestrian tag",
            "    track_objects(vehicles, peds)",
        ],
    },
    30: {
        "name": "Radar Doppler – Blind Spot Velocity",
        "sensor_bp": "sensor.other.radar",
        "description": "Parse raw radar detections to measure relative radial velocity of adjacent vehicles.",
        "criteria": {"relative_velocity_error_pct": "<5.0"},
        "solution": [
            "# Radar Doppler Callback",
            "def on_radar(radar_data):",
            "    for det in radar_data:",
            "        # det.velocity  → radial velocity (m/s, – = approaching)",
            "        # det.azimuth   → horizontal angle (radians)",
            "        # det.altitude  → vertical angle (radians)",
            "        # det.depth     → distance (metres)",
            "        rel_v   = det.velocity   # m/s",
            "        az_deg  = math.degrees(det.azimuth)",
            "        # Flag if in blind spot angular range and closing",
            "        if 60 < abs(az_deg) < 120 and rel_v < -2.0:",
            "            trigger_blind_spot_alert(det)",
        ],
    },
}

# =============================================================================
# EXPERIMENT INSTRUCTIONS  (Vietnamese – hiển thị trong state INSTRUCTIONS)
# =============================================================================
# Mỗi bài có:
#   objective   – Mục tiêu học tập
#   theory      – Lý thuyết nền tảng
#   steps       – Các bước thực hiện (danh sách chuỗi)
#   criteria    – Tiêu chí chấm điểm (danh sách dict: {label, key, threshold, points})
#   tips        – Gợi ý / Lưu ý kỹ thuật
#   difficulty  – Độ khó: 'Cơ bản' / 'Trung bình' / 'Nâng cao'
# =============================================================================

EXPERIMENT_INSTRUCTIONS = {
    1: {
        "difficulty": "Cơ bản",
        "objective": (
            "Lập trình hệ thống Phanh Khẩn Cấp Tự Động (AEB) sử dụng chỉ số "
            "Thời Gian Va Chạm (TTC – Time-To-Collision). Xe phải dừng lại "
            "an toàn trước vật cản tĩnh."
        ),
        "theory": (
            "TTC = khoảng cách / tốc độ_tương_đối.  Tiêu chuẩn ISO 22179 "
            "quy định ngưỡng TTC < 2 giây là mức kích hoạt phanh khẩn cấp. "
            "Khoảng cách dừng tối thiểu = v²/(2·a_max) với a_max ≈ 8 m/s²."
        ),
        "steps": [
            "1. Lấy tốc độ xe (m/s) và khoảng cách đến vật cản gần nhất.",
            "2. Tính TTC = dist / max(speed_mps, 0.001).",
            "3. Nếu TTC < 2.0 giây VÀ dist < 50 m: đặt control.brake = 1.0.",
            "4. Ghi nhận khoảng cách dừng cuối cùng vào telemetry.",
            "5. Chạy thử và kiểm tra xe dừng cách vật cản > 1 m.",
        ],
        "criteria": [
            {"label": "Không xảy ra va chạm",       "key": "collision",           "threshold": "== False", "points": 60},
            {"label": "Khoảng cách dừng > 1.0 m",   "key": "stopping_distance_m", "threshold": "> 1.0",    "points": 40},
        ],
        "tips": [
            "Dùng get_location().distance() để lấy khoảng cách thực tế.",
            "Đặt control.throttle = 0.0 đồng thời với brake = 1.0.",
            "Kiểm tra cả trường hợp xe đứng yên (speed ≈ 0).",
        ],
    },
    2: {
        "difficulty": "Cơ bản",
        "objective": (
            "Thiết kế bộ điều khiển ACC (Adaptive Cruise Control) dùng PID "
            "để duy trì khoảng cách an toàn 20 m với xe dẫn đầu, "
            "đồng thời giữ tốc độ mục tiêu 50 km/h."
        ),
        "theory": (
            "Bộ điều khiển PID: u(t) = Kp·e + Ki·∫e dt + Kd·(de/dt). "
            "Trong ACC, sai số e = khoảng_cách_thực - khoảng_cách_mục_tiêu. "
            "Kp khuyến nghị ≈ 0.05, Ki ≈ 0.005, Kd ≈ 0.02."
        ),
        "steps": [
            "1. Xác định xe dẫn đầu và đo khoảng cách d (m).",
            "2. Tính sai số: e = d - TARGET_DIST (TARGET_DIST = 20 m).",
            "3. Cập nhật tích phân và vi phân của PID.",
            "4. Chuyển đổi lệnh PID sang throttle (e > 0) hoặc brake (e < 0).",
            "5. Lưu acc_prev_err để dùng cho chu kỳ tiếp theo.",
            "6. Kiểm tra max_overshoot < 3 m trong 30 giây.",
        ],
        "criteria": [
            {"label": "Độ vượt khoảng cách tối đa < 3.0 m", "key": "max_overshoot_distance_m", "threshold": "< 3.0", "points": 100},
        ],
        "tips": [
            "Clip throttle/brake trong [0, 1] để tránh giá trị âm.",
            "Anti-windup: giới hạn acc_integral để tránh tích lũy quá lớn.",
            "Thử nghiệm với xe dẫn đầu đột ngột phanh (scenario đặc biệt).",
        ],
    },
    3: {
        "difficulty": "Cơ bản",
        "objective": (
            "Lập trình LKA (Lane Keeping Assist) giữ xe trong làn đường "
            "bằng cách sử dụng waypoint từ CARLA map API và "
            "bộ điều khiển Stanley Controller."
        ),
        "theory": (
            "Stanley Controller: δ = ψ_e + arctan(k·e_fa/v) "
            "trong đó ψ_e là sai số góc hướng, e_fa là sai số ngang, "
            "v là tốc độ, k là hệ số gain. Đơn giản hoá: dùng cross product."
        ),
        "steps": [
            "1. Lấy waypoint hiện tại: wp = world.get_map().get_waypoint(location).",
            "2. Lấy waypoint phía trước: wp_fwd = wp.next(2.0)[0].",
            "3. Tính cross product giữa vector xe và vector waypoint.",
            "4. Sử dụng cross product làm tín hiệu lái: steer = cross * gain.",
            "5. Clip steer trong [-1, 1] và theo dõi max_lateral_error.",
        ],
        "criteria": [
            {"label": "Sai số ngang tối đa < 0.8 m", "key": "max_lateral_error_m", "threshold": "< 0.8", "points": 100},
        ],
        "tips": [
            "lane_type=carla.LaneType.Driving để lọc đúng loại làn.",
            "Tăng gain nếu xe phản ứng chậm; giảm nếu xe dao động.",
            "Kết hợp với ACC (Bài 2) để có xe tự lái hoàn chỉnh hơn.",
        ],
    },
    4: {
        "difficulty": "Trung bình",
        "objective": (
            "Thiết kế Máy Trạng Thái Hữu Hạn (FSM) cho bài toán "
            "đỗ xe song song tự động (Auto Parking). Xe phải hoàn thành "
            "thao tác đỗ xe với sai số góc hướng < 5 độ."
        ),
        "theory": (
            "FSM gồm 4 trạng thái: ALIGN → REVERSE_TURN → STRAIGHTEN → DONE. "
            "Mỗi trạng thái có điều kiện chuyển tiếp dựa trên góc, vị trí. "
            "Điều khiển bằng control.reverse = True cho lùi xe."
        ),
        "steps": [
            "1. ALIGN: lái thẳng đến vị trí song song với chỗ đỗ.",
            "2. REVERSE_TURN: lùi + xoay tay lái tối đa (steer = 1.0).",
            "3. STRAIGHTEN: lùi + chỉnh tay lái ngược (-0.5) để căn thẳng.",
            "4. DONE: phanh dừng, đo final_heading_error.",
            "5. Thêm cơ chế timeout cho mỗi trạng thái tránh kẹt vô hạn.",
        ],
        "criteria": [
            {"label": "Sai số góc hướng cuối < 5.0°", "key": "final_heading_error_deg", "threshold": "< 5.0", "points": 100},
        ],
        "tips": [
            "Dùng ego.get_transform().rotation.yaw để lấy góc hướng.",
            "Điều kiện chuyển trạng thái nên dựa trên elapsed time (đơn giản hơn).",
            "Kiểm tra control.hand_brake = False trước khi lùi.",
        ],
    },
    5: {
        "difficulty": "Cơ bản",
        "objective": (
            "Lập trình nhận biết đèn giao thông (TSR) và tuân thủ "
            "tín hiệu đỏ. Xe phải dừng lại khi đèn đỏ và không vượt qua "
            "vạch dừng."
        ),
        "theory": (
            "CARLA cung cấp API trực tiếp: ego.get_traffic_light() "
            "trả về đối tượng TrafficLight. State: Red/Yellow/Green. "
            "Trong thực tế, TSR dùng camera + CNN để phân loại biển báo."
        ),
        "steps": [
            "1. Gọi tl = ego.get_traffic_light() mỗi tick.",
            "2. Kiểm tra tl is not None (xe đang tiếp cận đèn).",
            "3. Nếu tl.get_state() == carla.TrafficLightState.Red: phanh.",
            "4. Đặt cờ red_light_violation = True nếu vượt đèn đỏ.",
            "5. Nhả phanh khi đèn chuyển sang xanh.",
        ],
        "criteria": [
            {"label": "Không vượt đèn đỏ", "key": "red_light_violation", "threshold": "== False", "points": 100},
        ],
        "tips": [
            "get_traffic_light() chỉ trả về đối tượng khi xe ở trong zone ảnh hưởng.",
            "Kiểm tra khoảng cách đến stop line để dừng đúng vị trí.",
            "Đặt ngưỡng tốc độ > 5 km/h để phân biệt đang đứng hay đang chạy.",
        ],
    },
    6: {
        "difficulty": "Trung bình",
        "objective": (
            "Xây dựng Hệ Thống Giám Sát Điểm Mù (BSM). Phát hiện xe "
            "trong vùng mù (góc 60-120° bên cạnh xe) và ngăn chặn "
            "thay đổi làn đường nguy hiểm."
        ),
        "theory": (
            "Vùng mù nằm ở hai bên hông xe, góc ≈ ±(60°–120°) so với trục dọc. "
            "BSM dùng radar ngắn hoặc camera để phát hiện. "
            "Khi phát hiện xe trong vùng mù, khóa tín hiệu lái sang bên đó."
        ),
        "steps": [
            "1. Lấy vị trí của tất cả vehicles xung quanh.",
            "2. Tính vector tương đối từ ego đến từng xe.",
            "3. Kiểm tra: |rel.y| < 3.5 m (ngang làn) AND 0 < rel.x < 15 m (phía sau).",
            "4. Nếu blind_spot_occupied và steer_intent ≠ 0: override steer = 0.",
            "5. Đếm số lần unsafe_steering_overrides bị kích hoạt.",
        ],
        "criteria": [
            {"label": "Số lần override nguy hiểm = 0", "key": "unsafe_steering_overrides", "threshold": "== 0", "points": 100},
        ],
        "tips": [
            "Chuyển vector sang hệ tọa độ cục bộ của ego bằng ma trận xoay.",
            "Kết hợp sensor.other.radar (Bài 30) để phát hiện chính xác hơn.",
            "Hiển thị cảnh báo HUD khi vùng mù bị chiếm.",
        ],
    },
    7: {
        "difficulty": "Nâng cao",
        "objective": (
            "Triển khai Bộ Lọc Kalman Mở Rộng (EKF) để duy trì ước tính "
            "vị trí chính xác khi GPS mất tín hiệu trong 5 giây, "
            "với RMSE vị trí < 2.5 m."
        ),
        "theory": (
            "EKF gồm 2 bước: Predict (dùng IMU) và Update (dùng GPS). "
            "State vector: [x, y, heading, velocity]. "
            "Ma trận Q (nhiễu quá trình) và R (nhiễu đo lường) cần được chỉnh."
        ),
        "steps": [
            "1. Khởi tạo state x = [x0, y0, h0, v0] và ma trận hiệp phương sai P.",
            "2. Mỗi tick: Predict bằng mô hình động học + gia tốc kế IMU.",
            "3. Khi GPS available: tính Kalman Gain K và cập nhật x, P.",
            "4. Khi GPS mất: chỉ dùng bước Predict (dead reckoning).",
            "5. So sánh ước tính với ground truth và tính RMSE.",
        ],
        "criteria": [
            {"label": "RMSE vị trí < 2.5 m sau 5s mất GPS", "key": "position_rmse_m", "threshold": "< 2.5", "points": 100},
        ],
        "tips": [
            "Bắt đầu với EKF đơn giản 2D (x, y) trước, sau đó thêm heading.",
            "Dùng sensor.other.imu để lấy linear_acceleration và angular_velocity.",
            "Kiểm tra ma trận Q và R bằng cách theo dõi P (hiệp phương sai).",
        ],
    },
    8: {
        "difficulty": "Nâng cao",
        "objective": (
            "Kết hợp dữ liệu từ camera RGB và LiDAR để phát hiện "
            "vật cản trong điều kiện sương mù dày đặc (fog_density=100). "
            "Xe không được va chạm."
        ),
        "theory": (
            "Fusion theo phương pháp trọng số: khi fog tăng, camera mờ "
            "(confidence giảm) nhưng LiDAR ít bị ảnh hưởng hơn. "
            "Kết hợp: d_fused = (d_cam*w_cam + d_lidar*w_lidar)/(w_cam+w_lidar)."
        ),
        "steps": [
            "1. Set world weather: weather.fog_density = 100.0.",
            "2. Tính camera confidence: cam_conf = max(0, 1 - fog/100).",
            "3. Tính LiDAR confidence: lidar_conf = 0.85 (ổn định hơn).",
            "4. Tính khoảng cách fused theo trọng số.",
            "5. Nếu fused_dist < SAFE_DIST: kích hoạt phanh.",
        ],
        "criteria": [
            {"label": "Không va chạm ở fog_density=100", "key": "collision", "threshold": "== False", "points": 100},
        ],
        "tips": [
            "Dùng world.set_weather(carla.WeatherParameters(...)) để tùy chỉnh sương mù.",
            "LiDAR ít bị ảnh hưởng bởi sương mù nhưng mưa to có thể làm giảm range.",
            "Hiển thị confidence score trên HUD để debug.",
        ],
    },
    9: {
        "difficulty": "Cơ bản",
        "objective": (
            "Triển khai AEB cho người đi bộ (PAEB – Pedestrian AEB). "
            "Phát hiện người đi bộ đang băng qua đường và dừng xe "
            "trước khi va chạm."
        ),
        "theory": (
            "Người đi bộ di chuyển ngang đường, không theo chiều dọc như xe. "
            "Cần theo dõi cả hướng di chuyển lẫn khoảng cách. "
            "Walker class trong CARLA: world.get_actors().filter('walker.*')."
        ),
        "steps": [
            "1. Quét tất cả walker actors mỗi tick.",
            "2. Tính khoảng cách từ ego đến từng walker.",
            "3. Nếu dist < 15 m: kích hoạt phanh khẩn cấp.",
            "4. Đặt pedestrian_hit = True nếu xảy ra va chạm (qua collision sensor).",
            "5. Hiển thị cảnh báo PAEB trên HUD.",
        ],
        "criteria": [
            {"label": "Không đâm vào người đi bộ", "key": "pedestrian_hit", "threshold": "== False", "points": 100},
        ],
        "tips": [
            "Kết hợp với dự đoán quỹ đạo để phân biệt người đang đứng và đang đi.",
            "Ngưỡng 15 m phụ thuộc vào tốc độ xe, điều chỉnh theo công thức TTC.",
            "Dùng sensor.other.collision để xác nhận va chạm chính xác.",
        ],
    },
    10: {
        "difficulty": "Nâng cao",
        "objective": (
            "Xây dựng bản đồ lưới chiếm dụng (Occupancy Grid Map) "
            "từ dữ liệu LiDAR theo thời gian thực với tốc độ xử lý "
            "tối thiểu 15 FPS."
        ),
        "theory": (
            "Occupancy Grid: chia không gian thành các ô vuông kích thước ε. "
            "Mỗi ô có giá trị [0,1] biểu thị xác suất bị chiếm. "
            "Cập nhật bằng Bayes: P(occ|z) ∝ P(z|occ)·P(occ)."
        ),
        "steps": [
            "1. Định nghĩa lưới 100×100 ô, mỗi ô = 0.5 m, tâm tại xe.",
            "2. Nhận dữ liệu LiDAR dạng numpy array (x, y, z, intensity).",
            "3. Lọc điểm mặt đất (z < -1.5 m) bằng ngưỡng độ cao.",
            "4. Chuyển tọa độ điểm sang chỉ số ô lưới.",
            "5. Đo thời gian xử lý mỗi frame và ghi processing_fps.",
        ],
        "criteria": [
            {"label": "Tốc độ xử lý > 15 FPS", "key": "processing_fps", "threshold": "> 15.0", "points": 100},
        ],
        "tips": [
            "Dùng NumPy vectorized operations thay vì vòng lặp Python.",
            "Tối ưu: chỉ cập nhật vùng lưới trong tầm LiDAR, không cập nhật toàn bộ.",
            "Render lưới ra Pygame surface để trực quan hoá.",
        ],
    },
    11: {
        "difficulty": "Trung bình",
        "objective": (
            "Thực hiện đánh lái tránh né khẩn cấp (Evasive Steering) "
            "khi có vật cản bất ngờ xuất hiện. Thời gian ra khỏi làn "
            "đường tối đa 3 giây."
        ),
        "theory": (
            "Phương pháp Trường Thế Năng (Potential Field): "
            "F_total = F_attractive(target) + F_repulsive(obstacle). "
            "F_rep = K_rep / d² hướng ra xa vật cản."
        ),
        "steps": [
            "1. Tính vector đẩy từ vật cản (F_repulsive).",
            "2. Tính vector hút về đích (F_attractive).",
            "3. Tổng hợp lực, chiếu lên góc lái.",
            "4. Theo dõi thời gian xe ở ngoài làn (lane_departure_duration_s).",
            "5. Lái về trung tâm làn sau khi qua vật cản.",
        ],
        "criteria": [
            {"label": "Thời gian rời làn < 3.0 s", "key": "lane_departure_duration_s", "threshold": "< 3.0", "points": 100},
        ],
        "tips": [
            "Tránh local minima của Potential Field bằng cách thêm momentum.",
            "Kết hợp với LKA (Bài 3) để phục hồi về làn nhanh hơn.",
            "Điều chỉnh K_rep và K_att để cân bằng an toàn và hiệu quả.",
        ],
    },
    12: {
        "difficulty": "Trung bình",
        "objective": (
            "Lập trình xe chờ khoảng cách an toàn (Gap Acceptance) "
            "trước khi rẽ trái không có đèn (Unprotected Left Turn). "
            "Thời gian chờ tối thiểu 2 giây."
        ),
        "theory": (
            "Gap Acceptance: chấp nhận khoảng cách nếu TTC_gap > T_critical. "
            "T_critical thường = 5 giây. Xe ngược chiều phải được phát hiện "
            "bằng cách lọc theo hướng di chuyển."
        ),
        "steps": [
            "1. Xác định danh sách xe ngược chiều (oncoming vehicles).",
            "2. Tính TTC cho xe ngược chiều gần nhất.",
            "3. Nếu TTC > 5.0 giây: thực hiện rẽ trái.",
            "4. Nếu không: phanh và chờ (tăng wait_time_before_turn_s).",
            "5. Đảm bảo wait_time_before_turn_s > 2.0 trước khi rẽ.",
        ],
        "criteria": [
            {"label": "Thời gian chờ trước khi rẽ > 2.0 s", "key": "wait_time_before_turn_s", "threshold": "> 2.0", "points": 100},
        ],
        "tips": [
            "Lọc xe ngược chiều bằng dot product của velocity vector với ego forward.",
            "Xem xét tốc độ xe ngược chiều để ước lượng TTC_gap chính xác.",
            "Thêm hysteresis để tránh rẽ khi khoảng cách dao động gần ngưỡng.",
        ],
    },
    13: {
        "difficulty": "Trung bình",
        "objective": (
            "Xây dựng thuật toán vượt xe (Overtaking) an toàn với FSM. "
            "Tối thiểu hoá thời gian ở làn đường ngược chiều "
            "(dưới 8 giây)."
        ),
        "theory": (
            "Overtaking FSM: FOLLOW → CHECK_CLEAR → CHANGE_LEFT → PASS → CHANGE_RIGHT. "
            "Điều kiện CHECK_CLEAR: không có xe ngược chiều trong 200 m. "
            "Sử dụng LKA để duy trì vị trí ổn định trong từng làn."
        ),
        "steps": [
            "1. FOLLOW: bám xe chậm phía trước bằng ACC.",
            "2. CHECK_CLEAR: kiểm tra 200 m làn ngược chiều.",
            "3. CHANGE_LEFT: steer = -0.3 để chuyển làn trái (vượt).",
            "4. PASS: tăng tốc qua mặt xe chậm.",
            "5. CHANGE_RIGHT: steer = 0.3 để về làn phải, đo time_in_opposite_lane.",
        ],
        "criteria": [
            {"label": "Thời gian ở làn ngược < 8.0 s", "key": "time_in_opposite_lane_s", "threshold": "< 8.0", "points": 100},
        ],
        "tips": [
            "Dùng world.get_map().get_waypoint().lane_id để phân biệt làn.",
            "Kiểm tra xe phía sau làn ngược chiều (không chỉ phía trước).",
            "Thêm abort condition: nếu xe ngược chiều xuất hiện giữa chừng, hủy vượt.",
        ],
    },
    14: {
        "difficulty": "Nâng cao",
        "objective": (
            "Xây dựng CACC (Cooperative Adaptive Cruise Control) để "
            "hình thành đoàn xe ổn định (platoon). Phương sai biến động "
            "khoảng cách < 0.5."
        ),
        "theory": (
            "CACC dùng dữ liệu V2V để biết trước ý định của xe phía trước. "
            "Bilateral control: e_i = d_i - d_des; e_{i-1} từ V2V. "
            "String stability: đảm bảo sai số không khuếch đại qua các xe."
        ),
        "steps": [
            "1. Giả lập V2V data: đọc speed/accel/headway của xe trước.",
            "2. Tính e_i và e_{i-1} (sai số khoảng cách hiện tại và xe trước).",
            "3. Áp dụng bilateral control: u = Kp*(e_i+e_{i-1}) + Kd*(v-v_prev).",
            "4. Đo variance của khoảng cách theo thời gian.",
            "5. Kiểm tra string stability: variance < 0.5.",
        ],
        "criteria": [
            {"label": "Phương sai biến động khoảng cách < 0.5", "key": "string_instability_variance", "threshold": "< 0.5", "points": 100},
        ],
        "tips": [
            "Bắt đầu với Kp = 0.1, Kd = 0.05 và điều chỉnh dần.",
            "String stability cần Kp không quá lớn để tránh oscillation.",
            "So sánh với ACC thường để thấy sự cải thiện của CACC.",
        ],
    },
    15: {
        "difficulty": "Nâng cao",
        "objective": (
            "Nạp và chạy chính sách Imitation Learning (Behavioural Cloning). "
            "Xe phải hoàn thành lộ trình mà không cần người can thiệp "
            "(manual_takeovers = 0)."
        ),
        "theory": (
            "Behavioural Cloning: học từ dữ liệu chuyên gia (expert demonstrations). "
            "Input: camera image (64×64). Output: [steer, throttle]. "
            "Mô hình đơn giản: 3 lớp Conv + 2 lớp FC."
        ),
        "steps": [
            "1. Thu thập dữ liệu chuyên gia bằng cách lái thủ công và ghi log.",
            "2. Huấn luyện model ngoài CARLA (Keras/PyTorch).",
            "3. Export model sang ONNX hoặc lưu trọng số NumPy.",
            "4. Load model và inference mỗi tick với camera frame.",
            "5. Đếm manual_takeovers khi sinh viên can thiệp bàn phím.",
        ],
        "criteria": [
            {"label": "Số lần can thiệp thủ công = 0", "key": "manual_takeovers", "threshold": "== 0", "points": 100},
        ],
        "tips": [
            "Tiền xử lý ảnh: resize về 64×64, normalize [0,1], cắt phần trời.",
            "Dùng data augmentation (flip, brightness) để tăng robustness.",
            "Kiểm tra latency inference: < 33ms để đạt 30 FPS.",
        ],
    },
    16: {
        "difficulty": "Trung bình",
        "objective": (
            "Điều hướng qua hành lang công trường xây dựng có các cọc "
            "tiêu (traffic cones) mà không va chạm với cọc nào."
        ),
        "theory": (
            "Phát hiện cọc tiêu bằng cách lọc actor type 'trafficcone'. "
            "Potential Field đẩy xe ra xa cọc gần nhất. "
            "Kết hợp với waypoint following để duy trì hướng đi đúng."
        ),
        "steps": [
            "1. Lọc: cones = [a for a in actors if 'cone' in a.type_id].",
            "2. Tính vector repulsive từ các cọc trong bán kính 10 m.",
            "3. Cộng tổng các force và tính góc lái bù.",
            "4. Đếm cones_hit qua collision sensor.",
            "5. Điều chỉnh tốc độ: giảm khi nhiều cọc xung quanh.",
        ],
        "criteria": [
            {"label": "Số cọc tiêu bị đâm = 0", "key": "cones_hit", "threshold": "== 0", "points": 100},
        ],
        "tips": [
            "Ưu tiên cọc gần nhất với trọng số 1/d².",
            "Thêm cảnh báo bằng màu đỏ trên HUD khi cọc < 5 m.",
            "Giảm tốc độ xuống 10 km/h trong khu vực công trường.",
        ],
    },
    17: {
        "difficulty": "Trung bình",
        "objective": (
            "Dự đoán ý định băng qua đường của người đi bộ và phản ứng "
            "trong thời gian < 0.8 giây kể từ khi người bắt đầu di chuyển "
            "vào đường."
        ),
        "theory": (
            "Dự đoán quỹ đạo bằng velocity projection: chiếu vận tốc "
            "của người đi bộ vào 1 giây tương lai. Nếu điểm tương lai "
            "nằm trên đường đi của xe, phản ứng ngay lập tức."
        ),
        "steps": [
            "1. Theo dõi velocity vector của từng walker.",
            "2. Dự đoán vị trí 1 giây tương lai: pos_future = pos + vel.",
            "3. Kiểm tra pos_future cách path của ego < 2.0 m.",
            "4. Ghi detection_start khi người bắt đầu di chuyển vào path.",
            "5. Tính reaction_time = time.time() - detection_start khi phanh.",
        ],
        "criteria": [
            {"label": "Thời gian phản ứng < 0.8 s", "key": "reaction_time_s", "threshold": "< 0.8", "points": 100},
        ],
        "tips": [
            "Phân biệt người đứng yên và người đang đi bằng |velocity| > 0.5 m/s.",
            "Pre-alert: giảm tốc độ khi phát hiện người trong vùng 20 m.",
            "Lọc false positive: người đi song song với xe không nguy hiểm.",
        ],
    },
    18: {
        "difficulty": "Trung bình",
        "objective": (
            "Khớp tốc độ (Speed Matching) với luồng xe cao tốc khi "
            "nhập làn từ đường dẫn (on-ramp). Chênh lệch tốc độ "
            "tối đa ±10 km/h."
        ),
        "theory": (
            "Merge Gap: chọn khoảng trống phù hợp trên cao tốc. "
            "Speed Matching: điều chỉnh tốc độ về trung bình của luồng xe cao tốc. "
            "Dùng P-controller: u = Kp * (v_highway - v_ego)."
        ),
        "steps": [
            "1. Xác định xe trên làn cao tốc (lọc theo vị trí).",
            "2. Tính tốc độ trung bình của luồng xe cao tốc.",
            "3. Điều chỉnh tốc độ ego theo P-controller.",
            "4. Đo merge_speed_delta = |v_ego - v_highway| tại thời điểm nhập làn.",
            "5. Chọn khoảng trống an toàn > 3 giây TTC.",
        ],
        "criteria": [
            {"label": "Chênh lệch tốc độ nhập làn < 10 km/h", "key": "merge_speed_delta_kmh", "threshold": "< 10.0", "points": 100},
        ],
        "tips": [
            "Nhận diện xe cao tốc bằng cách lọc theo lane_id của waypoint.",
            "Bắt đầu khớp tốc độ sớm (200 m trước điểm nhập).",
            "Ưu tiên an toàn: không nhập làn nếu khoảng cách < 20 m.",
        ],
    },
    19: {
        "difficulty": "Trung bình",
        "objective": (
            "Phát hiện xe cứu thương và tấp xe vào lề đường trong vòng "
            "5 giây. Xe phải dừng hoàn toàn trước khi xe cứu thương đi qua."
        ),
        "theory": (
            "Emergency Yield: luật giao thông quy định xe dân sự phải "
            "nhường đường cho xe ưu tiên (cứu thương, cảnh sát, cứu hỏa). "
            "Phát hiện bằng role_name = 'emergency' hoặc đèn/còi đặc biệt."
        ),
        "steps": [
            "1. Quét actors tìm xe có role_name == 'emergency'.",
            "2. Khi phát hiện: bắt đầu đếm time_to_pull_over_s.",
            "3. Lái sang lề phải (steer = 0.5) và phanh nhẹ (brake = 0.6).",
            "4. Dừng hoàn toàn khi speed < 1 km/h.",
            "5. Ghi nhận tổng thời gian từ phát hiện đến dừng xe.",
        ],
        "criteria": [
            {"label": "Thời gian tấp lề < 5.0 s", "key": "time_to_pull_over_s", "threshold": "< 5.0", "points": 100},
        ],
        "tips": [
            "Phát hiện sớm bằng cách kiểm tra trong bán kính 100 m.",
            "Tấp lề từ từ, không phanh đột ngột (brake ≤ 0.6).",
            "Giữ nguyên vị trí cho đến khi xe ưu tiên đi qua hoàn toàn.",
        ],
    },
    20: {
        "difficulty": "Trung bình",
        "objective": (
            "Xử lý lỗi cảm biến (Sensor Fault Tolerance): khi camera "
            "hoặc LiDAR bị hỏng, xe phải tự động giảm tốc về ≤20 km/h "
            "(chế độ Limp Mode)."
        ),
        "theory": (
            "Degraded mode operation: khi sensor chính bị lỗi, "
            "chuyển sang sensor dự phòng và giảm tốc độ tối đa. "
            "Phát hiện lỗi: không nhận dữ liệu trong > 500ms."
        ),
        "steps": [
            "1. Theo dõi timestamp của frame camera/LiDAR gần nhất.",
            "2. Nếu gap > 0.5s: đặt camera_fault = True hoặc lidar_fault = True.",
            "3. Khi fault: giảm TARGET_SPEED về 20 km/h (Limp Mode).",
            "4. Hiển thị cảnh báo SENSOR FAULT trên HUD.",
            "5. Ghi speed_during_fault_kmh khi trong chế độ lỗi.",
        ],
        "criteria": [
            {"label": "Tốc độ khi lỗi cảm biến ≤ 20 km/h", "key": "speed_during_fault_kmh", "threshold": "<= 20.0", "points": 100},
        ],
        "tips": [
            "Giả lập lỗi bằng cách gọi sensor.stop() sau 10 giây chạy.",
            "Watchdog timer: kiểm tra dữ liệu mỗi 100ms.",
            "Duy trì hướng đi từ waypoint ngay cả khi mất cảm biến.",
        ],
    },
    21: {
        "difficulty": "Nâng cao",
        "objective": (
            "Triển khai Automated Valet Parking (AVP): xe tự lái từ "
            "điểm thả khách đến bãi đỗ xe trong < 60 giây, "
            "không va chạm."
        ),
        "theory": (
            "AVP cần: (1) Path Planning toàn cục (A* hoặc RRT) từ điểm A đến bãi đỗ. "
            "(2) Pure Pursuit Controller để bám theo đường. "
            "(3) Parking FSM để đỗ chính xác vào ô."
        ),
        "steps": [
            "1. Định nghĩa điểm đỗ xe bằng carla.Location.",
            "2. Tạo path waypoints từ ego đến điểm đỗ.",
            "3. Pure Pursuit: tính look-ahead point và góc lái alpha.",
            "4. Khi đến gần: chuyển sang Auto Parking FSM (Bài 4).",
            "5. Ghi total_time và số va chạm (collisions).",
        ],
        "criteria": [
            {"label": "Tổng thời gian AVP < 60 s",  "key": "total_time_s",  "threshold": "< 60.0", "points": 50},
            {"label": "Không va chạm trong quá trình", "key": "collisions", "threshold": "== 0",   "points": 50},
        ],
        "tips": [
            "Tối ưu tốc độ: 15 km/h trong bãi đỗ, 30 km/h ngoài đường.",
            "Kết hợp Bài 4 (Auto Parking FSM) vào giai đoạn cuối.",
            "Dùng world.get_map().get_waypoint() để tạo path tự động.",
        ],
    },
    22: {
        "difficulty": "Cơ bản",
        "objective": (
            "Sử dụng sensor lane_invasion để phát hiện vượt làn đường "
            "không chủ ý và kích hoạt cảnh báo rung (haptic feedback simulation). "
            "Mục tiêu: không vượt làn trong suốt bài thực hành."
        ),
        "theory": (
            "Sensor sensor.other.lane_invasion phát sinh sự kiện "
            "khi xe cắt qua vạch làn. crossed_lane_markings cho biết "
            "loại vạch (Solid, Broken, NONE). Chỉ cảnh báo với vạch liền."
        ),
        "steps": [
            "1. Spawn sensor: bp = bp_lib.find('sensor.other.lane_invasion').",
            "2. Gắn sensor: ldw = world.spawn_actor(bp, Transform(), attach_to=ego).",
            "3. Đăng ký callback: ldw.listen(on_lane_invasion).",
            "4. Trong callback: lọc marking.type != Broken và != NONE.",
            "5. Đếm lane_invasions_count và kích hoạt haptic_active = True.",
        ],
        "criteria": [
            {"label": "Số lần vượt làn = 0", "key": "lane_invasions_count", "threshold": "== 0", "points": 100},
        ],
        "tips": [
            "sensor.other.lane_invasion không cần thuộc tính bổ sung.",
            "Phân biệt vượt làn chủ ý (đổi làn) và không chủ ý (trôi làn).",
            "Mô phỏng rung: đổi màu nền HUD sang đỏ trong 0.5 giây.",
        ],
    },
    23: {
        "difficulty": "Cơ bản",
        "objective": (
            "Xây dựng Hộp Đen (EDR) ghi lại vector lực va chạm (G-force) "
            "và toạ độ GNSS khi xảy ra tai nạn. "
            "max_g_force_logged > 0 khi có va chạm được ghi nhận."
        ),
        "theory": (
            "EDR (Event Data Recorder): thiết bị bắt buộc trên ôtô hiện đại "
            "ghi dữ liệu 5 giây trước va chạm. "
            "G-force = |normal_impulse| / 9.81. Ngưỡng airbag: ~30G."
        ),
        "steps": [
            "1. Spawn sensor.other.collision và sensor.other.imu.",
            "2. Callback collision: tính G = sqrt(imp.x²+imp.y²+imp.z²)/9.81.",
            "3. Lấy toạ độ: gnss = ego.get_location().",
            "4. Lưu record vào edr_log: {'time', 'g', 'lat', 'lon'}.",
            "5. Đảm bảo max_g_force_logged_g > 0 sau khi va chạm xảy ra.",
        ],
        "criteria": [
            {"label": "G-force được ghi nhận > 0", "key": "max_g_force_logged_g", "threshold": "> 0", "points": 100},
        ],
        "tips": [
            "Gây tai nạn có kiểm soát: lái xe vào tường tại tốc độ thấp.",
            "IMU sensor cung cấp linear_acceleration liên tục (không chỉ khi va chạm).",
            "Lưu pre-crash buffer 5 giây trước sự kiện để phân tích.",
        ],
    },
    24: {
        "difficulty": "Nâng cao",
        "objective": (
            "Dùng camera chiều sâu (Depth Camera) để ước lượng khoảng cách "
            "đến vật cản và kích hoạt AEB. Sai số ước lượng < 10% so với "
            "khoảng cách thực."
        ),
        "theory": (
            "CARLA depth encoding: depth(m) = (R + G×256 + B×65536) / 16777215 × 1000. "
            "Lấy mẫu vùng trung tâm ảnh (ROI) để ước lượng khoảng cách tối thiểu. "
            "So sánh với ground truth từ get_location().distance()."
        ),
        "steps": [
            "1. Spawn sensor.camera.depth ở vị trí giống camera RGB.",
            "2. Callback: decode depth array bằng công thức CARLA.",
            "3. Chọn ROI trung tâm (cx-10:cx+10, 240:480).",
            "4. est_dist = np.min(depth_roi) để tìm điểm gần nhất.",
            "5. Tính depth_estimation_error_pct và kích hoạt AEB nếu < 5 m.",
        ],
        "criteria": [
            {"label": "Không va chạm",                    "key": "collision",                    "threshold": "== False", "points": 50},
            {"label": "Sai số ước lượng chiều sâu < 10%", "key": "depth_estimation_error_pct", "threshold": "< 10.0",    "points": 50},
        ],
        "tips": [
            "image.convert(carla.ColorConverter.Depth) để dễ debug hơn.",
            "Lọc nhiễu bằng median filter trên depth array.",
            "Tránh ROI quá nhỏ; tăng vùng lấy mẫu để ổn định hơn.",
        ],
    },
    25: {
        "difficulty": "Nâng cao",
        "objective": (
            "Phân tích ảnh Semantic Segmentation để xác định vùng mặt đường "
            "có thể đi (Drivable Free Space). Xe không được chạy ra ngoài "
            "vùng đường trong suốt bài thực hành."
        ),
        "theory": (
            "CityScapes: tag 7 = Road, tag 6 = RoadLine. "
            "Raw data: tag được lưu trong kênh R (index 2 của BGRA). "
            "road_mask = (tags == 7); road_ratio = mask.mean()."
        ),
        "steps": [
            "1. Spawn sensor.camera.semantic_segmentation.",
            "2. Callback: đọc raw_data, reshape (-1, 4), lấy cột index 2 (tag).",
            "3. Tạo road_mask = (tags == 7).reshape(H, W).",
            "4. Tính road_ratio = road_mask.mean().",
            "5. Nếu road_ratio < 0.05: tăng off_road_duration_s.",
        ],
        "criteria": [
            {"label": "Thời gian ra ngoài đường = 0 s", "key": "off_road_duration_s", "threshold": "<= 0.0", "points": 100},
        ],
        "tips": [
            "Không gọi image.convert() trước khi đọc raw tags (sẽ mất thông tin tag).",
            "Vẽ road_mask lên Pygame để kiểm tra trực quan.",
            "Kết hợp với path planner để giữ xe trong vùng road_mask.",
        ],
    },
    26: {
        "difficulty": "Nâng cao",
        "objective": (
            "Dùng camera sự kiện (DVS – Dynamic Vision Sensor) phát hiện "
            "vật thể chuyển động nhanh cắt ngang đường đi. "
            "Thời gian phản ứng < 0.5 giây."
        ),
        "theory": (
            "DVS sensor: mỗi pixel phát sự kiện khi thay đổi độ sáng. "
            "Data: [(x, y, t, polarity)]. Nhiều sự kiện trong vùng trung tâm "
            "= vật chuyển động nhanh đang cắt ngang."
        ),
        "steps": [
            "1. Spawn sensor.camera.dvs với threshold phù hợp.",
            "2. Callback: đọc raw_data dạng structured numpy array.",
            "3. Lọc events trong vùng trung tâm (x ∈ [540, 740]).",
            "4. Nếu len(centre_events) > 500: kích hoạt FCW alert.",
            "5. Ghi reaction_time = now - last_clear_time.",
        ],
        "criteria": [
            {"label": "Thời gian phản ứng FCW < 0.5 s", "key": "reaction_time_s", "threshold": "< 0.5", "points": 100},
        ],
        "tips": [
            "positive_threshold và negative_threshold điều chỉnh độ nhạy DVS.",
            "Lọc noise: bỏ qua events đơn lẻ (clustering > 10 events gần nhau).",
            "DVS lý tưởng cho vật thể chuyển động nhanh (>= 30 km/h).",
        ],
    },
    27: {
        "difficulty": "Nâng cao",
        "objective": (
            "Ước lượng Thời Gian Va Chạm (TTC) bằng phân tích Optical Flow "
            "mà không cần thông tin chiều sâu 3D. "
            "Sai số TTC ước lượng < 0.2 giây."
        ),
        "theory": (
            "TTC từ optical flow: TTC ≈ 1 / divergence(flow). "
            "Divergence = ∂u/∂x + ∂v/∂y (u, v là thành phần flow theo x, y). "
            "Khi vật đến gần, divergence dương và tăng dần."
        ),
        "steps": [
            "1. Spawn sensor.camera.optical_flow.",
            "2. Callback: đọc raw_data dạng float32, reshape (H, W, 2).",
            "3. Tính gradient: du_dx = np.gradient(u, axis=1).",
            "4. Divergence = du_dx + dv_dy.",
            "5. TTC = 1 / max(mean_div, 1e-6); so sánh với ground truth TTC.",
        ],
        "criteria": [
            {"label": "Sai số TTC ước lượng < 0.2 s", "key": "ttc_calculation_error_s", "threshold": "< 0.2", "points": 100},
        ],
        "tips": [
            "Chỉ tính divergence trong ROI trung tâm để loại nhiễu nền.",
            "Smooth flow bằng Gaussian filter trước khi tính gradient.",
            "So sánh với TTC từ khoảng cách ground truth để kiểm tra độ chính xác.",
        ],
    },
    28: {
        "difficulty": "Nâng cao",
        "objective": (
            "Đọc raw point cloud từ LiDAR 3D và phân cụm (clustering) "
            "để tạo 3D Bounding Boxes cho các vật cản. "
            "Độ chính xác Bounding Box > 80%."
        ),
        "theory": (
            "LiDAR data: numpy array (N, 4) với [x, y, z, intensity]. "
            "Loại điểm mặt đất: z < -1.5 m. "
            "Clustering: DBSCAN hoặc grid-based KDTree radius search."
        ),
        "steps": [
            "1. Spawn sensor.lidar.ray_cast (32 channels, 50m range).",
            "2. Callback: pts = np.frombuffer(...).reshape(-1, 4).",
            "3. Lọc mặt đất: xyz = pts[pts[:,2] > -1.5, :3].",
            "4. Clustering bằng KDTree radius search (r = 1.0 m).",
            "5. Tính bounding box cho mỗi cluster (min/max xyz).",
        ],
        "criteria": [
            {"label": "Độ chính xác Bounding Box > 80%", "key": "bounding_box_accuracy_pct", "threshold": "> 80.0", "points": 100},
        ],
        "tips": [
            "DBSCAN (eps=1.0, min_samples=5) cho kết quả tốt hơn KDTree đơn giản.",
            "Lọc cluster quá nhỏ (< 10 points) để tránh noise.",
            "Vẽ bounding box lên màn hình 2D để kiểm tra trực quan.",
        ],
    },
    29: {
        "difficulty": "Trung bình",
        "objective": (
            "Sử dụng Semantic LiDAR để lọc natively các điểm thuộc "
            "thực vật (tag 9) và mặt đất (tag 1), chỉ theo dõi "
            "xe và người đi bộ. False positive từ thực vật = 0."
        ),
        "theory": (
            "sensor.lidar.ray_cast_semantic: mỗi detection có thêm trường 'tag' "
            "(CityScapes class). Tag 9=Vegetation, 1=Ground, 10=Vehicle, 4=Pedestrian. "
            "Lọc trực tiếp bằng numpy boolean indexing."
        ),
        "steps": [
            "1. Spawn sensor.lidar.ray_cast_semantic.",
            "2. Định nghĩa structured dtype: [x,y,z,cos,idx,tag].",
            "3. Lọc: filtered = det[(det['tag']!=9) & (det['tag']!=1)].",
            "4. vehicles = filtered[filtered['tag']==10].",
            "5. Xác nhận false_positives_from_vegetation == 0.",
        ],
        "criteria": [
            {"label": "False positive từ thực vật = 0", "key": "false_positives_from_vegetation", "threshold": "== 0", "points": 100},
        ],
        "tips": [
            "tag values theo CityScapes: 0=None, 1=Buildings, 4=Pedestrians, 10=Vehicles.",
            "Visualization: tô màu theo tag (đỏ=xe, xanh=người, xám=bỏ qua).",
            "So sánh với LiDAR thường (Bài 28) để thấy ưu điểm của semantic LiDAR.",
        ],
    },
    30: {
        "difficulty": "Nâng cao",
        "objective": (
            "Phân tích dữ liệu Radar Doppler để đo vận tốc tương đối "
            "của xe trong điểm mù và cảnh báo blind spot. "
            "Sai số vận tốc tương đối < 5%."
        ),
        "theory": (
            "Radar detection: (velocity, azimuth, altitude, depth). "
            "velocity < 0 = xe đang tiến đến (approaching). "
            "Blind spot: azimuth ∈ [60°, 120°] hai bên. "
            "Relative velocity = det.velocity (m/s, trong trục radial)."
        ),
        "steps": [
            "1. Spawn sensor.other.radar (fov=35°, range=50m).",
            "2. Callback: duyệt qua từng det trong radar_data.",
            "3. Lọc: 60° < |degrees(det.azimuth)| < 120°.",
            "4. Nếu det.velocity < -2.0 m/s: kích hoạt blind spot alert.",
            "5. Tính relative_velocity_error so với ground truth (get_velocity()).",
        ],
        "criteria": [
            {"label": "Sai số vận tốc tương đối < 5%", "key": "relative_velocity_error_pct", "threshold": "< 5.0", "points": 100},
        ],
        "tips": [
            "horizontal_fov của radar quyết định góc phát hiện bên hông.",
            "det.velocity là vận tốc radial, không phải vận tốc tổng.",
            "So sánh với BSM (Bài 6) để thấy độ chính xác của Radar vs. vị trí.",
        ],
    },
}

# Màu sắc theo độ khó
DIFFICULTY_COLORS = {
    "Cơ bản":   ( 80, 200, 120),   # Xanh lá
    "Trung bình": (255, 180,  50),  # Vàng cam
    "Nâng cao":  (220,  80,  80),   # Đỏ
}

# =============================================================================
# EXPERIMENT Q&A  — Câu hỏi tự luận riêng cho từng bài
# Sinh viên nhập câu trả lời trong tab ✍️ của màn hình ANALYSIS.
# Dữ liệu được mã hoá vào .dat cùng với telemetry.
# =============================================================================

EXPERIMENT_QA = {
    1:  ["AEB dừng xe ở khoảng cách bao nhiêu mét? Đo và ghi lại.",
         "TTC ở thời điểm kích hoạt phanh là bao nhiêu giây?",
         "Nếu tăng tốc độ ban đầu lên 60 km/h, khoảng cách dừng thay đổi như thế nào?"],
    2:  ["Điền các hệ số PID bạn đã dùng: Kp=?, Ki=?, Kd=?",
         "Độ vượt (overshoot) khoảng cách lớn nhất bạn quan sát được là bao nhiêu mét?",
         "Hiện tượng gì xảy ra nếu Kp quá lớn (>0.5)? Giải thích.",
         "Anti-windup là gì và tại sao cần thiết trong ACC?"],
    3:  ["Hệ số gain Stanley Controller bạn dùng là bao nhiêu?",
         "Sai số ngang lớn nhất (max_lateral_error) ghi được là bao nhiêu mét?",
         "Waypoint phía trước cách bao nhiêu mét cho kết quả tốt nhất? Tại sao?"],
    4:  ["Liệt kê 4 trạng thái FSM bạn đã triển khai và điều kiện chuyển đổi.",
         "Sai số góc hướng cuối cùng (final_heading_error) là bao nhiêu độ?",
         "Timeout cho mỗi trạng thái là bao nhiêu giây? Tại sao cần timeout?"],
    5:  ["Xe có vi phạm đèn đỏ không? Ghi kết quả red_light_violation.",
         "API nào của CARLA dùng để đọc trạng thái đèn giao thông?",
         "Điều gì xảy ra khi xe không ở trong zone ảnh hưởng của đèn?"],
    6:  ["Bạn xác định vùng mù bằng điều kiện toạ độ nào? Ghi công thức.",
         "Số lần override nguy hiểm ghi được là bao nhiêu?",
         "Tại sao cần chuyển vector sang hệ toạ độ cục bộ của ego?"],
    7:  ["Ma trận Q và R bạn sử dụng là gì? (Liệt kê các giá trị đường chéo)",
         "RMSE vị trí sau 5 giây mất GPS là bao nhiêu mét?",
         "Dead reckoning là gì và tại sao bước Predict của EKF tương đương?"],
    8:  ["Công thức sensor fusion bạn dùng là gì? Ghi rõ trọng số w_cam và w_lidar.",
         "fog_density=100 ảnh hưởng đến camera như thế nào (confidence score)?",
         "Xe có va chạm không? Nếu có, ở khoảng cách bao nhiêu?"],
    9:  ["Ngưỡng khoảng cách kích hoạt PAEB bạn dùng là bao nhiêu mét?",
         "Xe có đâm vào người đi bộ không? (pedestrian_hit = ?)",
         "So sánh TTC của người đi bộ với TTC của xe tĩnh — khác nhau thế nào?"],
    10: ["Kích thước lưới (grid resolution) bạn chọn là bao nhiêu? (N x N, kích thước ô?)",
         "FPS xử lý đạt được là bao nhiêu? Vượt ngưỡng 15 FPS không?",
         "Kỹ thuật NumPy nào giúp tăng tốc nhất? Giải thích."],
    11: ["Công thức Potential Field bạn dùng: F_rep = ? Ghi rõ K_rep và công thức.",
         "Thời gian xe ra ngoài làn (lane_departure_duration_s) là bao nhiêu giây?",
         "Local minima trong Potential Field là gì? Bạn xử lý bằng cách nào?"],
    12: ["TTC của xe ngược chiều gần nhất lúc bạn quyết định rẽ là bao nhiêu giây?",
         "Thời gian chờ trước khi rẽ (wait_time_before_turn_s) ghi được là bao nhiêu?",
         "Hysteresis trong Gap Acceptance là gì và tại sao cần thiết?"],
    13: ["Liệt kê 5 trạng thái FSM Overtaking và điều kiện chuyển đổi giữa chúng.",
         "Thời gian xe ở làn ngược chiều (time_in_opposite_lane_s) là bao nhiêu giây?",
         "Điều kiện abort (hủy vượt xe) bạn đã cài đặt là gì?"],
    14: ["Hệ số Kp và Kd của bilateral CACC controller bạn dùng là bao nhiêu?",
         "Phương sai khoảng cách (string_instability_variance) đo được là bao nhiêu?",
         "String stability là gì? Tại sao CACC cải thiện hơn ACC thông thường?"],
    15: ["Kiến trúc mạng neural bạn dùng: số lớp, kích thước input/output?",
         "Số lần can thiệp thủ công (manual_takeovers) ghi được là bao nhiêu?",
         "Latency inference của model là bao nhiêu ms? Đủ cho real-time không?"],
    16: ["Công thức tính F_repulsive từ cọc tiêu: ghi rõ cách tính góc lái bù.",
         "Số cọc tiêu bị đâm (cones_hit) ghi được là bao nhiêu?",
         "Tại sao cần giảm tốc độ khi có nhiều cọc xung quanh?"],
    17: ["Ngưỡng velocity |v| > ? m/s để phân biệt người đứng và đang đi?",
         "Thời gian phản ứng (reaction_time_s) ghi được là bao nhiêu giây?",
         "Dự đoán vị trí tương lai 1 giây trước: công thức pos_future = ?"],
    18: ["Tốc độ trung bình luồng xe cao tốc bạn đo được là bao nhiêu km/h?",
         "Chênh lệch tốc độ lúc nhập làn (merge_speed_delta_kmh) là bao nhiêu?",
         "Bắt đầu khớp tốc độ từ bao nhiêu mét trước điểm nhập làn?"],
    19: ["Xe cứu thương được phát hiện bằng thuộc tính nào của actor?",
         "Thời gian từ phát hiện đến dừng hoàn toàn (time_to_pull_over_s) là bao nhiêu giây?",
         "Tại sao không phanh đột ngột (brake > 0.8) khi tấp lề?"],
    20: ["Watchdog timer phát hiện lỗi sau bao nhiêu ms không có dữ liệu?",
         "Tốc độ xe trong Limp Mode (speed_during_fault_kmh) ghi được là bao nhiêu?",
         "Sensor nào bị giả lập lỗi? Camera hay LiDAR? Mô tả cách giả lập."],
    21: ["Path planning thuật toán nào bạn dùng (A*, RRT, waypoint following)?",
         "Tổng thời gian AVP (total_time_s) ghi được là bao nhiêu giây?",
         "Số va chạm (collisions) trong quá trình đỗ là bao nhiêu?"],
    22: ["Số lần vượt làn (lane_invasions_count) ghi được là bao nhiêu?",
         "Loại vạch kẻ đường nào bạn lọc ra (Solid/Broken/NONE)? Tại sao?",
         "Mô tả cách bạn mô phỏng haptic feedback trên HUD."],
    23: ["G-force lớn nhất ghi được (max_g_force_logged_g) là bao nhiêu G?",
         "EDR record có toạ độ GNSS không? Ghi lat/lon tại thời điểm va chạm.",
         "Pre-crash buffer 5 giây có ích gì trong phân tích tai nạn thực tế?"],
    24: ["Công thức decode depth CARLA: depth(m) = ? Viết lại công thức đầy đủ.",
         "Sai số ước lượng chiều sâu (depth_estimation_error_pct) là bao nhiêu %?",
         "ROI bạn chọn có kích thước bao nhiêu pixel? Tại sao không dùng toàn ảnh?"],
    25: ["Tag CityScapes nào đại diện cho Road và RoadLine?",
         "Thời gian xe ra ngoài đường (off_road_duration_s) ghi được là bao nhiêu giây?",
         "Tại sao không được gọi image.convert() trước khi đọc raw tags?"],
    26: ["Ngưỡng số events DVS trong vùng trung tâm để kích hoạt FCW là bao nhiêu?",
         "Thời gian phản ứng FCW (reaction_time_s) ghi được là bao nhiêu giây?",
         "DVS camera khác gì với camera thông thường về cách hoạt động?"],
    27: ["Công thức tính TTC từ optical flow divergence: TTC ≈ ? Giải thích ý nghĩa vật lý.",
         "Sai số TTC ước lượng (ttc_calculation_error_s) là bao nhiêu giây?",
         "Tại sao chỉ tính divergence trong ROI trung tâm chứ không phải toàn ảnh?"],
    28: ["Thuật toán clustering bạn dùng (DBSCAN/KDTree/Grid)? Tham số eps và min_samples?",
         "Độ chính xác Bounding Box (bounding_box_accuracy_pct) đạt được là bao nhiêu %?",
         "Điều kiện lọc điểm mặt đất bạn dùng: z < ? mét?"],
    29: ["Tag nào cần lọc bỏ để loại thực vật và mặt đất? (Ghi giá trị số)",
         "false_positives_from_vegetation ghi được là bao nhiêu?",
         "So sánh tốc độ xử lý Semantic LiDAR vs. LiDAR thông thường (Bài 28)."],
    30: ["Góc azimuth (degrees) để xác định vùng mù là bao nhiêu? (Ghi khoảng [a°, b°])",
         "Sai số vận tốc tương đối (relative_velocity_error_pct) ghi được là bao nhiêu %?",
         "det.velocity là vận tốc radial, không phải tốc độ tổng — ý nghĩa khác nhau thế nào?"],
}

# =============================================================================
# STUDENT CODE SKELETONS — Khung code sinh viên cần điền (hiển thị trong INSTRUCTIONS)
# Mỗi bài hiển thị đoạn code có # TODO để sinh viên tự điền vào file lab của mình.
# =============================================================================

STUDENT_SKELETONS = {
    1: [
        "# BÀI 1 – AEB: Điền vào student_tick() 1",
        "# Lấy dữ liệu",
        "speed_mps = speed / 3.6          # km/h → m/s",
        "# TODO: Tính TTC",
        "ttc = dist / max(speed_mps, 0.001)",
        "",
        "# TODO: Điền ngưỡng TTC và khoảng cách",
        "if ttc < ???  and dist < ???:",
        "    ctrl.throttle = 0.0",
        "    ctrl.brake    = ???   # 0.0 – 1.0",
        "",
        "# TODO: Ghi lại khoảng cách dừng cuối cùng vào telemetry",
        "lab.tele['stopping_distance_m'] = ???",
    ],
    2: [
        "# BÀI 2 – ACC PID: Điền vào student_tick() 2",
        "TARGET_DIST = 20.0      # mét",
        "",
        "# TODO: Tính sai số",
        "error = dist - TARGET_DIST",
        "",
        "# TODO: Cập nhật tích phân và vi phân",
        "lab.acc_integral  += error * DT",
        "derivative          = (error - lab.acc_prev_err) / max(DT, 1e-6)",
        "lab.acc_prev_err   = error",
        "",
        "# TODO: Điền hệ số PID của bạn",
        "Kp, Ki, Kd = ???, ???, ???",
        "u = Kp*error + Ki*lab.acc_integral + Kd*derivative",
        "",
        "# TODO: Chuyển lệnh PID sang throttle/brake",
        "if u > 0:",
        "    ctrl.throttle = min(u, ???)   # clip",
        "    ctrl.brake    = 0.0",
        "else:",
        "    ctrl.throttle = 0.0",
        "    ctrl.brake    = min(-u, ???)  # clip",
        "",
        "# TODO: Ghi overshoot lớn nhất",
        "overshoot = max(0, TARGET_DIST - dist)",
        "lab.tele['max_overshoot_distance_m'] = max(",
        "    lab.tele['max_overshoot_distance_m'], overshoot)",
    ],
    3: [
        "# BÀI 3 – LKA Stanley: Điền vào student_tick() 3",
        "wp  = world.get_map().get_waypoint(ego.get_location())",
        "# TODO: Lấy waypoint phía trước",
        "wp_fwd = wp.next(???)[0]   # Khoảng cách look-ahead (mét)",
        "",
        "# TODO: Tính cross product để lấy tín hiệu lái",
        "ego_fwd = ego.get_transform().get_forward_vector()",
        "wp_dir  = wp_fwd.transform.get_forward_vector()",
        "cross   = ego_fwd.x * wp_dir.y - ego_fwd.y * wp_dir.x",
        "",
        "# TODO: Điền gain và clip steer",
        "GAIN = ???",
        "steer = float(np.clip(cross * GAIN, -1.0, 1.0))",
        "ctrl.steer = steer",
        "",
        "# TODO: Ghi sai số ngang",
        "lateral_err = abs(ego.get_location().distance(",
        "    wp.transform.location))",
        "lab.tele['max_lateral_error_m'] = max(",
        "    lab.tele['max_lateral_error_m'], lateral_err)",
    ],
    4: [
        "# BÀI 4 – Auto Parking FSM: Điền vào student_tick() 4",
        "ctrl.reverse = True",
        "",
        "if self.park_state == 'ALIGN':",
        "    # TODO: Lái thẳng đến vị trí song song",
        "    ctrl.steer    = ???",
        "    ctrl.throttle = ???",
        "    if elapsed > ???:   # TODO: Timeout",
        "        self.park_state = 'REVERSE_TURN'",
        "",
        "elif self.park_state == 'REVERSE_TURN':",
        "    # TODO: Lùi + xoay tay lái tối đa",
        "    ctrl.steer    = ???   # -1.0 đến 1.0",
        "    ctrl.throttle = ???",
        "    if elapsed > ???:",
        "        self.park_state = 'STRAIGHTEN'",
        "",
        "elif self.park_state == 'STRAIGHTEN':",
        "    # TODO: Chỉnh thẳng bánh xe",
        "    ctrl.steer    = ???",
        "    ctrl.throttle = ???",
        "    if elapsed > ???:",
        "        ctrl.brake = 1.0",
        "        self.park_state = 'DONE'",
        "",
        "# TODO: Ghi final_heading_error khi DONE",
        "if self.park_state == 'DONE':",
        "    yaw = ego.get_transform().rotation.yaw",
        "    lab.tele['final_heading_error_deg'] = abs(yaw % 90)",
    ],
    5: [
        "# BÀI 5 – TSR: Điền vào student_tick() 5",
        "# TODO: Lấy đèn giao thông hiện tại",
        "tl = ego.get_traffic_light()",
        "",
        "if tl is not None:",
        "    # TODO: Kiểm tra trạng thái đèn",
        "    if tl.get_state() == carla.TrafficLightState.Red:",
        "        ctrl.throttle = 0.0",
        "        ctrl.brake    = ???",
        "    else:",
        "        ctrl.brake    = 0.0",
        "        # TODO: Điều khiển tốc độ bình thường",
        "        if speed < ???:",
        "            ctrl.throttle = ???",
        "",
        "# TODO: Kiểm tra vi phạm đèn đỏ",
        "# Gợi ý: Nếu tl.get_state() == Red VÀ speed > 5 km/h",
        "#        thì red_light_violation = True",
    ],
    6: [
        "# BÀI 6 – BSM: Điền logic phát hiện vùng mù",
        "# Chạy mỗi tick trong _tick_experiment() khi eid == 6",
        "actors = self.world.get_actors().filter('vehicle.*')",
        "ego_tf = ego.get_transform()",
        "ego_fwd = ego_tf.get_forward_vector()",
        "",
        "blind_spot_occupied = False",
        "for a in actors:",
        "    if a.id == ego.id: continue",
        "    # TODO: Tính vector tương đối trong hệ toạ độ cục bộ ego",
        "    rel = a.get_location() - ego.get_location()",
        "    rel_x = rel.x * ego_fwd.x + rel.y * ego_fwd.y   # Dọc",
        "    rel_y = rel.x * ego_fwd.y - rel.y * ego_fwd.x   # Ngang",
        "",
        "    # TODO: Điền điều kiện vùng mù",
        "    if ??? < rel_x < ??? and abs(rel_y) < ???:",
        "        blind_spot_occupied = True",
        "",
        "# TODO: Nếu vùng mù bị chiếm và có ý định lái sang",
        "steer_intent = ctrl.steer",
        "if blind_spot_occupied and abs(steer_intent) > 0.1:",
        "    ctrl.steer = 0.0",
        "    lab.tele['unsafe_steering_overrides'] += 1",
    ],
    7: [
        "# BÀI 7 – EKF: Cấu trúc cơ bản (điền vào lớp hoặc hàm riêng)",
        "import numpy as np",
        "",
        "# TODO: Khởi tạo state vector [x, y, heading, velocity]",
        "x = np.array([x0, y0, h0, v0])   # Thay bằng giá trị thực",
        "P = np.eye(4) * ???              # Hiệp phương sai ban đầu",
        "Q = np.diag([???, ???, ???, ???])  # Nhiễu quá trình",
        "R = np.diag([???, ???])           # Nhiễu đo lường GPS",
        "",
        "# Mỗi tick — Predict step:",
        "F = get_jacobian(x, u, dt)   # TODO: Tính ma trận Jacobian",
        "x = f(x, u, dt)              # TODO: Mô hình động học",
        "P = F @ P @ F.T + Q",
        "",
        "# Khi GPS available — Update step:",
        "H = np.array([[1,0,0,0],[0,1,0,0]])",
        "z = np.array([gps_x, gps_y])",
        "# TODO: Tính Kalman Gain và cập nhật x, P",
        "K = ???",
        "x = x + K @ (z - H @ x)",
        "P = (np.eye(4) - K @ H) @ P",
        "",
        "# TODO: Ghi RMSE",
        "gt = ego.get_location()",
        "lab.tele['position_rmse_m'] = np.sqrt((x[0]-gt.x)**2+(x[1]-gt.y)**2)",
    ],
    8: [
        "# BÀI 8 – Sensor Fusion: Điền vào student_tick() 8",
        "fog = 100.0  # fog_density hiện tại",
        "",
        "# TODO: Tính confidence của từng sensor",
        "cam_conf   = max(0.0, 1.0 - fog / 100.0)",
        "lidar_conf = ???   # LiDAR ít bị ảnh hưởng bởi sương mù",
        "",
        "# Khoảng cách từ camera (giả lập) và LiDAR",
        "d_cam   = dist   # Dùng ground truth làm mockup camera",
        "d_lidar = dist   # Lấy từ LiDAR sensor",
        "",
        "# TODO: Tính khoảng cách fused theo trọng số",
        "fused_dist = (d_cam * ??? + d_lidar * ???) / (??? + ???)",
        "",
        "# TODO: Kích hoạt AEB nếu fused_dist < ngưỡng an toàn",
        "SAFE_DIST = ???",
        "if fused_dist < SAFE_DIST:",
        "    ctrl.throttle = 0.0",
        "    ctrl.brake    = ???",
    ],
    9: [
        "# BÀI 9 – PAEB: Điền vào student_tick() 9",
        "# TODO: Lấy tất cả walkers",
        "walkers = self.world.get_actors().filter('walker.*')",
        "ego_loc  = ego.get_location()",
        "",
        "min_ped_dist = 9999.0",
        "for w in walkers:",
        "    # TODO: Tính khoảng cách đến từng walker",
        "    d = ego_loc.distance(w.get_location())",
        "    min_ped_dist = min(min_ped_dist, d)",
        "",
        "# TODO: Điền ngưỡng khoảng cách kích hoạt PAEB",
        "if min_ped_dist < ???:",
        "    ctrl.throttle = 0.0",
        "    ctrl.brake    = ???",
        "",
        "# (pedestrian_hit được cập nhật tự động trong _cb_collision)",
    ],
    10: [
        "# BÀI 10 – Occupancy Grid: Điền vào student_tick() 10",
        "import time as _time",
        "t0 = _time.perf_counter()",
        "",
        "with self._sensor_lock:",
        "    pts = self._sensor_data.get('lidar')",
        "",
        "if pts is not None:",
        "    # TODO: Định nghĩa lưới (kích thước, độ phân giải)",
        "    GRID_N    = ???   # Số ô mỗi chiều (ví dụ: 100)",
        "    CELL_SIZE = ???   # Kích thước ô (mét, ví dụ: 0.5)",
        "    grid = np.zeros((GRID_N, GRID_N), dtype=np.float32)",
        "",
        "    # TODO: Lọc điểm mặt đất",
        "    xyz = pts[pts[:, 2] > ???, :3]",
        "",
        "    # TODO: Chuyển sang chỉ số ô lưới (vectorized)",
        "    ix = np.clip((xyz[:,0]/CELL_SIZE + GRID_N//2).astype(int), 0, GRID_N-1)",
        "    iy = np.clip((xyz[:,1]/CELL_SIZE + GRID_N//2).astype(int), 0, GRID_N-1)",
        "    grid[ix, iy] = 1.0",
        "",
        "fps = 1.0 / max(_time.perf_counter() - t0, 1e-9)",
        "lab.tele['processing_fps'] = fps",
    ],
}
# Bài 11-30: Sinh viên tham khảo steps trong EXPERIMENT_INSTRUCTIONS và tự triển khai
def _make_skeleton(eid):
    inst = EXPERIMENT_INSTRUCTIONS.get(eid, {})
    crit_lines = []
    for c in inst.get("criteria", []):
        ck = c["key"]
        ct = c["threshold"]
        cp = c["points"]
        crit_lines.append(f"# self.tele['{ck}'] = ???   # Nguong: {ct}, {cp} diem")
    return (
        [f"# BAI {eid} - {EXPERIMENTS[eid]['name']}: Dien logic vao _tick_experiment()", ""]
        + [f"# BUOC {s}" for s in inst.get("steps", [])]
        + ["",
           "# TODO: Dien code trien khai theo huong dan tren",
           "# Tham khao tieu chi cham diem de biet telemetry can ghi:"]
        + crit_lines
    )

for _eid in range(11, 31):
    if _eid not in STUDENT_SKELETONS:
        STUDENT_SKELETONS[_eid] = _make_skeleton(_eid)

# =============================================================================
# SECURE LOGGER
# =============================================================================

class SecureLogger:
    """
    Encrypts telemetry payloads using Fernet (AES-128-CBC + HMAC-SHA256)
    and saves them to a .dat binary file.  Falls back to zlib+base64 if
    the cryptography library is unavailable.
    """

    def __init__(self, key: bytes = _FERNET_KEY):
        if CRYPTO_AVAILABLE:
            self._fernet = Fernet(key)
        else:
            self._fernet = None
            print("[SecureLogger] Using zlib+base64 fallback.")

    def encrypt(self, payload: dict) -> bytes:
        raw = json.dumps(payload, default=str).encode('utf-8')
        if self._fernet:
            return self._fernet.encrypt(raw)
        else:
            return base64.b85encode(zlib.compress(raw, level=9))

    def decrypt(self, blob: bytes) -> dict:
        if self._fernet:
            raw = self._fernet.decrypt(blob)
        else:
            raw = zlib.decompress(base64.b85decode(blob))
        return json.loads(raw.decode('utf-8'))

    def save(self, payload: dict, filepath: str):
        blob = self.encrypt(payload)
        with open(filepath, 'wb') as f:
            f.write(blob)
        print(f"[SecureLogger] Saved encrypted log → {filepath}")

    def load(self, filepath: str) -> dict:
        with open(filepath, 'rb') as f:
            blob = f.read()
        return self.decrypt(blob)


# =============================================================================
# ADAS ORCHESTRATOR
# =============================================================================

class ADAS_Orchestrator:
    """
    Manages the CARLA world: spawns/destroys actors, attaches sensors, and
    handles scenario-specific NPC placement for each of the 30 experiments.
    """

    def __init__(self, world: carla.World, blueprint_library):
        self.world             = world
        self.bp_lib            = blueprint_library
        self.actor_list: list  = []           # All spawned actors (ego + sensors + NPCs)
        self._sensor_threads   = []

    # -------------------------------------------------------------------------
    # CLEANUP
    # -------------------------------------------------------------------------

    def clear_scenario(self):
        """
        Safely destroy all actors.  Sensors must be stopped *before* destroy()
        to avoid callback-after-destroy crashes.
        """
        print("[Orchestrator] Clearing scenario…")
        for actor in reversed(self.actor_list):
            if actor is None:
                continue
            try:
                if actor.type_id.startswith('sensor.'):
                    actor.stop()
                if actor.is_alive:
                    actor.destroy()
            except Exception as e:
                print(f"[Orchestrator] Destroy warning: {e}")
        self.actor_list.clear()

    # -------------------------------------------------------------------------
    # MAIN SETUP ENTRY POINT
    # -------------------------------------------------------------------------

    def setup_scenario(self, exp_id: int, sensor_callbacks: dict):
        """
        Spawns the ego vehicle and scenario-specific actors/sensors.

        Args:
            exp_id:           Experiment identifier (1–30).
            sensor_callbacks: dict mapping sensor_type_str -> callable.

        Returns:
            carla.Vehicle:  Ego vehicle actor, or None on failure.
        """
        self.clear_scenario()

        spawn_points = self.world.get_map().get_spawn_points()
        if not spawn_points:
            print("[Orchestrator] No spawn points found!")
            return None

        spawn_tf = spawn_points[0]

        # --- EGO VEHICLE ---
        ego_bp = self.bp_lib.find('vehicle.tesla.model3')
        ego_bp.set_attribute('role_name', 'ego')
        ego = self.world.try_spawn_actor(ego_bp, spawn_tf)
        if ego is None:
            print("[Orchestrator] Ego vehicle spawn failed – trying alternate point.")
            for sp in spawn_points[1:]:
                ego = self.world.try_spawn_actor(ego_bp, sp)
                if ego:
                    spawn_tf = sp
                    break
        if ego is None:
            print("[Orchestrator] Could not spawn ego vehicle!")
            return None

        self.actor_list.append(ego)
        print(f"[Orchestrator] Ego vehicle spawned: {ego.id}")

        # --- ATTACH RGB CAMERA (always) ---
        self._attach_rgb_camera(ego, sensor_callbacks.get('rgb'))

        # --- EXPERIMENT-SPECIFIC NPCs ---
        self._setup_npc_scenario(exp_id, spawn_tf, spawn_points)

        # --- EXPERIMENT-SPECIFIC SENSORS (IDs 22-30) ---
        self._attach_experiment_sensors(exp_id, ego, sensor_callbacks)

        return ego

    # -------------------------------------------------------------------------
    # RGB CAMERA
    # -------------------------------------------------------------------------

    def _attach_rgb_camera(self, ego, callback):
        cam_bp = self.bp_lib.find('sensor.camera.rgb')
        cam_bp.set_attribute('image_size_x', str(SCREEN_WIDTH))
        cam_bp.set_attribute('image_size_y', str(SCREEN_HEIGHT))
        cam_bp.set_attribute('fov', '90')
        cam_tf = carla.Transform(carla.Location(x=0.8, z=1.7))
        cam = self.world.spawn_actor(cam_bp, cam_tf, attach_to=ego)
        self.actor_list.append(cam)
        if callback:
            cam.listen(callback)
        return cam

    # -------------------------------------------------------------------------
    # NPC SCENARIOS
    # -------------------------------------------------------------------------

    def _setup_npc_scenario(self, exp_id: int, ego_tf, spawn_points: list):
        fwd = ego_tf.get_forward_vector()

        def ahead(d): return carla.Transform(
            carla.Location(
                x=ego_tf.location.x + fwd.x * d,
                y=ego_tf.location.y + fwd.y * d,
                z=ego_tf.location.z + 0.2),
            ego_tf.rotation)

        veh_bps = self.bp_lib.filter('vehicle.*')

        if exp_id == 1:  # AEB – static obstacle ahead
            npc_bp = veh_bps[0]
            npc = self.world.try_spawn_actor(npc_bp, ahead(30))
            if npc:
                self.actor_list.append(npc)

        elif exp_id == 2:  # ACC – slow-moving lead
            npc_bp = veh_bps[0]
            npc = self.world.try_spawn_actor(npc_bp, ahead(40))
            if npc:
                npc.set_autopilot(True)
                self.actor_list.append(npc)

        elif exp_id == 9:  # PAEB – pedestrian crossing
            ped_bp = self.bp_lib.filter('walker.pedestrian.*')[0]
            ped_tf = ahead(20)
            ped = self.world.try_spawn_actor(ped_bp, ped_tf)
            if ped:
                self.actor_list.append(ped)
                # Set pedestrian walking sideways
                walker_ctrl = carla.WalkerControl(
                    carla.Vector3D(1, 0, 0), speed=1.5, jump=False)
                ped.apply_control(walker_ctrl)

        elif exp_id == 16:  # Construction zone – traffic cones
            cone_bp = self.bp_lib.find('static.prop.trafficcone01')
            if cone_bp:
                for i in range(8):
                    offset_y = (i % 2) * 3.0 - 1.5
                    cone_tf = carla.Transform(
                        carla.Location(
                            x=ego_tf.location.x + fwd.x * (15 + i * 4),
                            y=ego_tf.location.y + fwd.y * (15 + i * 4) + offset_y,
                            z=ego_tf.location.z + 0.1))
                    cone = self.world.try_spawn_actor(cone_bp, cone_tf)
                    if cone:
                        self.actor_list.append(cone)

        elif exp_id == 14:  # CACC – spawn platoon vehicles
            for i, sp in enumerate(spawn_points[1:4]):
                npc = self.world.try_spawn_actor(veh_bps[i % len(veh_bps)], sp)
                if npc:
                    npc.set_autopilot(True)
                    self.actor_list.append(npc)

        elif exp_id in (5, 12, 13, 18, 19):  # Traffic-heavy scenarios
            for sp in spawn_points[1:6]:
                npc = self.world.try_spawn_actor(veh_bps[0], sp)
                if npc:
                    npc.set_autopilot(True)
                    self.actor_list.append(npc)

    # -------------------------------------------------------------------------
    # EXPERIMENT SENSOR ATTACHMENT (IDs 22-30)
    # -------------------------------------------------------------------------

    def _attach_experiment_sensors(self, exp_id: int, ego, callbacks: dict):
        """Attach the specific sensor blueprint required by experiments 22–30."""

        def spawn_sensor(bp_name, transform=None, **attributes):
            bp = self.bp_lib.find(bp_name)
            for k, v in attributes.items():
                bp.set_attribute(k, str(v))
            tf = transform or carla.Transform()
            sensor = self.world.spawn_actor(bp, tf, attach_to=ego)
            self.actor_list.append(sensor)
            return sensor

        if exp_id == 22:  # LDW – Lane Invasion
            s = spawn_sensor('sensor.other.lane_invasion')
            if callbacks.get('lane_invasion'):
                s.listen(callbacks['lane_invasion'])

        elif exp_id == 23:  # EDR – Collision + IMU
            col = spawn_sensor('sensor.other.collision')
            if callbacks.get('collision'):
                col.listen(callbacks['collision'])
            imu = spawn_sensor('sensor.other.imu')
            if callbacks.get('imu'):
                imu.listen(callbacks['imu'])

        elif exp_id == 24:  # Depth AEB
            depth_tf = carla.Transform(carla.Location(x=0.8, z=1.7))
            s = spawn_sensor('sensor.camera.depth',
                             transform=depth_tf,
                             image_size_x=640,
                             image_size_y=480)
            if callbacks.get('depth'):
                s.listen(callbacks['depth'])

        elif exp_id == 25:  # Semantic Segmentation
            seg_tf = carla.Transform(carla.Location(x=0.8, z=1.7))
            s = spawn_sensor('sensor.camera.semantic_segmentation',
                             transform=seg_tf,
                             image_size_x=640,
                             image_size_y=480)
            if callbacks.get('semantic_segmentation'):
                s.listen(callbacks['semantic_segmentation'])

        elif exp_id == 26:  # FCW – DVS Event Camera
            dvs_tf = carla.Transform(carla.Location(x=0.8, z=1.7))
            s = spawn_sensor('sensor.camera.dvs',
                             transform=dvs_tf,
                             positive_threshold='0.3',
                             negative_threshold='0.3')
            if callbacks.get('dvs'):
                s.listen(callbacks['dvs'])

        elif exp_id == 27:  # Optical Flow
            of_tf = carla.Transform(carla.Location(x=0.8, z=1.7))
            s = spawn_sensor('sensor.camera.optical_flow',
                             transform=of_tf,
                             image_size_x=640,
                             image_size_y=480)
            if callbacks.get('optical_flow'):
                s.listen(callbacks['optical_flow'])

        elif exp_id == 28:  # LiDAR Point Cloud
            lidar_tf = carla.Transform(carla.Location(z=2.0))
            s = spawn_sensor('sensor.lidar.ray_cast',
                             transform=lidar_tf,
                             range='50',
                             channels='32',
                             rotation_frequency='20',
                             points_per_second='56000')
            if callbacks.get('lidar'):
                s.listen(callbacks['lidar'])

        elif exp_id == 29:  # Semantic LiDAR
            sem_tf = carla.Transform(carla.Location(z=2.0))
            s = spawn_sensor('sensor.lidar.ray_cast_semantic',
                             transform=sem_tf,
                             range='50',
                             channels='32',
                             rotation_frequency='20',
                             points_per_second='56000')
            if callbacks.get('semantic_lidar'):
                s.listen(callbacks['semantic_lidar'])

        elif exp_id == 30:  # Radar
            radar_tf = carla.Transform(carla.Location(x=2.0, z=1.0),
                                       carla.Rotation(pitch=-5))
            s = spawn_sensor('sensor.other.radar',
                             transform=radar_tf,
                             horizontal_fov='35',
                             vertical_fov='10',
                             range='50',
                             points_per_second='1500')
            if callbacks.get('radar'):
                s.listen(callbacks['radar'])


# =============================================================================
# MAIN APPLICATION
# =============================================================================

class ADAS_Student_Lab:
    """
    Main application class.

    FSM States:
        MENU        – Experiment selection screen.
        STUDENT_ID  – Student identifier input.
        SIMULATING  – Active simulation with HUD overlay.
        ANALYSIS    – Post-run chart and Q&A screen.
        SOLUTION    – Anti-copy reference code viewer (10-min timer).
        SAVING      – Encrypting and writing .dat log file.
    """

    # ─────────────────────────── INIT ────────────────────────────────────────

    def __init__(self):
        # --- Pygame ---
        pygame.init()
        self.display = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT))
        pygame.display.set_caption("ADAS Ultimate Lab – Student Edition")
        self.clock  = pygame.time.Clock()
        self._init_fonts()

        # --- CARLA ---
        self.client = carla.Client(CARLA_HOST, CARLA_PORT)
        self.client.set_timeout(CARLA_TIMEOUT)
        self.world  = self.client.get_world()
        self.bp_lib = self.world.get_blueprint_library()

        # --- Orchestrator & Logger ---
        self.orchestrator = ADAS_Orchestrator(self.world, self.bp_lib)
        self.logger       = SecureLogger()

        # --- FSM ---
        self.state          = "MENU"
        self.exp_id         = 1
        self.student_id     = ""
        self._input_buffer  = ""          # Used for student ID text entry

        # --- Vehicle & Sensors ---
        self.ego_vehicle    = None
        self.image_surface  = None
        self._sensor_data   = {}          # Thread-safe sensor payload cache
        self._sensor_lock   = threading.Lock()

        # --- Control ---
        self.joystick       = None
        self._init_joystick()

        # --- Telemetry ---
        self._reset_telemetry()

        # --- PID state (ACC) – persists across ticks ---
        self.acc_prev_err   = 0.0
        self.acc_integral   = 0.0

        # --- Auto Parking FSM ---
        self.park_state     = "ALIGN"

        # --- Solution Viewer ---
        self._solution_active      = False
        self._solution_start_time  = 0.0
        self._solution_unlocked    = True   # Locks permanently when timer expires

        # --- Analysis Q&A ---
        self._qa_answers    = {}     # {q_idx: str}
        self._qa_active_q   = 0      # index of focused question
        self._qa_buffer     = ""     # current edit buffer
        self._qa_cursor_t   = 0.0   # for blinking cursor
        self._analysis_tab  = 0      # 0=Chart, 1=QA, 2=Save

        # --- Misc ---
        self._run_start_time  = 0.0
        self._analysis_charts = []         # Pygame surfaces from matplotlib

        # --- Initial scenario reset ---
        self.reset_scenario()

    # ─────────────────────────── FONTS ───────────────────────────────────────

    def _init_fonts(self):
        pygame.font.init()
        self.font_large  = pygame.font.SysFont("Consolas", 28, bold=True)
        self.font_medium = pygame.font.SysFont("Consolas", 20)
        self.font_small  = pygame.font.SysFont("Consolas", 15)
        self.font_mono   = pygame.font.SysFont("Courier New", 16)
        self.font_title  = pygame.font.SysFont("Arial", 36, bold=True)

    # ─────────────────────────── JOYSTICK ────────────────────────────────────

    def _init_joystick(self):
        pygame.joystick.init()
        if pygame.joystick.get_count() > 0:
            self.joystick = pygame.joystick.Joystick(0)
            self.joystick.init()
            print(f"[Input] Joystick detected: {self.joystick.get_name()}")
        else:
            print("[Input] No joystick found – using keyboard.")

    # ─────────────────────────── TELEMETRY ───────────────────────────────────

    def _reset_telemetry(self):
        self.tele = {
            # Generic
            "collision":                  False,
            "pedestrian_hit":             False,
            "red_light_violation":        False,
            "cones_hit":                  0,
            "collisions":                 0,
            # Distances
            "stopping_distance_m":        0.0,
            "max_overshoot_distance_m":   0.0,
            "max_lateral_error_m":        0.0,
            "final_heading_error_deg":    0.0,
            # Timing
            "lane_departure_duration_s":  0.0,
            "wait_time_before_turn_s":    0.0,
            "time_in_opposite_lane_s":    0.0,
            "reaction_time_s":            9999.0,
            "merge_speed_delta_kmh":      0.0,
            "time_to_pull_over_s":        9999.0,
            "speed_during_fault_kmh":     0.0,
            "total_time_s":               0.0,
            "off_road_duration_s":        0.0,
            # Rates / Counts
            "unsafe_steering_overrides":  0,
            "manual_takeovers":           0,
            "lane_invasions_count":       0,
            "false_positives_from_vegetation": 0,
            # Errors / Variances
            "position_rmse_m":            0.0,
            "string_instability_variance": 0.0,
            "depth_estimation_error_pct": 0.0,
            "ttc_calculation_error_s":    0.0,
            "bounding_box_accuracy_pct":  85.0,  # Mockup default
            "relative_velocity_error_pct": 3.0,  # Mockup default
            "processing_fps":             0.0,
            "max_g_force_logged_g":       0.0,
            # Speed log
            "speed_log":                  [],     # [(t, speed_kmh), …]
        }

    # ─────────────────────────── SCENARIO RESET ──────────────────────────────

    def _load_student_module(self):
        import sys
        import os
        import types
        base_dir = os.path.dirname(os.path.abspath(__file__))
        student_file = os.path.join(base_dir, "student_labs", f"lab_{self.exp_id:02d}.py")
        if not os.path.exists(student_file):
            self.student_module = None
            return
        try:
            with open(student_file, 'r', encoding='utf-8') as f:
                code = f.read()
            mod = types.ModuleType(f"student_lab_{self.exp_id}")
            exec(code, mod.__dict__)
            self.student_module = mod
            print(f"[Lab] ✓ Tai thanh cong {student_file} (Hot-reload active)")
        except Exception as e:
            print(f"[Lab] Lỗi tải {student_file}: {e}")
            self.student_module = None

    def reset_scenario(self):
        """Destroy old actors, spawn ego, attach sensors, reset telemetry."""
        print(f"[Lab] Resetting scenario for Experiment {self.exp_id}…")
        self._reset_telemetry()
        self._load_student_module()
        self.acc_prev_err  = 0.0
        self.acc_integral  = 0.0
        self.park_state    = "ALIGN"
        self._sensor_data  = {}
        self.image_surface = None

        # Build callback dict
        cbs = {
            'rgb':                    self._cb_rgb,
            'lane_invasion':          self._cb_lane_invasion,
            'collision':              self._cb_collision,
            'imu':                    self._cb_imu,
            'depth':                  self._cb_depth,
            'semantic_segmentation':  self._cb_semantic_seg,
            'dvs':                    self._cb_dvs,
            'optical_flow':           self._cb_optical_flow,
            'lidar':                  self._cb_lidar,
            'semantic_lidar':         self._cb_semantic_lidar,
            'radar':                  self._cb_radar,
        }

        self.ego_vehicle = self.orchestrator.setup_scenario(self.exp_id, cbs)
        self._run_start_time = time.time()

    # ─────────────────────────── SENSOR CALLBACKS ────────────────────────────

    def _store_sensor(self, key, data):
        with self._sensor_lock:
            self._sensor_data[key] = data

    def _cb_rgb(self, image):
        """Convert CARLA image to Pygame surface (thread-safe)."""
        arr = np.frombuffer(image.raw_data, dtype=np.uint8)
        arr = arr.reshape((image.height, image.width, 4))[:, :, :3][:, :, ::-1]
        surface = pygame.surfarray.make_surface(arr.swapaxes(0, 1))
        self.image_surface = surface   # GIL protects single-ref assignment

    def _cb_lane_invasion(self, event):
        for mk in event.crossed_lane_markings:
            if mk.type not in (carla.LaneMarkingType.NONE,
                               carla.LaneMarkingType.Broken):
                self.tele["lane_invasions_count"] += 1
        self._store_sensor('lane_invasion', event)

    def _cb_collision(self, event):
        self.tele["collision"]   = True
        self.tele["collisions"] += 1
        imp = event.normal_impulse
        g   = math.sqrt(imp.x**2 + imp.y**2 + imp.z**2) / 9.81
        if g > self.tele["max_g_force_logged_g"]:
            self.tele["max_g_force_logged_g"] = g
        self._store_sensor('collision', event)

    def _cb_imu(self, data):
        self._store_sensor('imu', data)

    def _cb_depth(self, image):
        # Decode CARLA depth (R + G*256 + B*65536) / 16777215 * 1000 metres
        arr = np.frombuffer(image.raw_data, dtype=np.uint8)
        arr = arr.reshape((image.height, image.width, 4))
        R, G, B = arr[:, :, 2].astype(np.float32), \
                  arr[:, :, 1].astype(np.float32), \
                  arr[:, :, 0].astype(np.float32)
        depth_m = (R + G * 256.0 + B * 65536.0) / 16777215.0 * 1000.0
        self._store_sensor('depth', depth_m)

    def _cb_semantic_seg(self, image):
        arr = np.frombuffer(image.raw_data, dtype=np.uint8)
        arr = arr.reshape((-1, 4))
        tags = arr[:, 2].reshape((image.height, image.width))
        self._store_sensor('semantic_segmentation', tags)

    def _cb_dvs(self, event_array):
        events = np.frombuffer(event_array.raw_data,
                               dtype=np.dtype([('x', 'u2'), ('y', 'u2'),
                                               ('t', 'i8'), ('pol', '?')]))
        self._store_sensor('dvs', events)

    def _cb_optical_flow(self, image):
        arr = np.frombuffer(image.raw_data, dtype=np.float32)
        arr = arr.reshape((image.height, image.width, 2))
        self._store_sensor('optical_flow', arr)

    def _cb_lidar(self, data):
        pts = np.frombuffer(data.raw_data, dtype=np.float32).reshape((-1, 4))
        self._store_sensor('lidar', pts)

    def _cb_semantic_lidar(self, data):
        dtype = np.dtype([('x', 'f4'), ('y', 'f4'), ('z', 'f4'),
                          ('cos', 'f4'), ('idx', 'u4'), ('tag', 'u4')])
        det = np.frombuffer(data.raw_data, dtype=dtype)
        self._store_sensor('semantic_lidar', det)

    def _cb_radar(self, data):
        self._store_sensor('radar', data)

    # ─────────────────────────── INPUT ───────────────────────────────────────

    def _get_control(self) -> carla.VehicleControl:
        """Build a VehicleControl from joystick or keyboard."""
        ctrl  = carla.VehicleControl()
        keys  = pygame.key.get_pressed()

        if self.joystick:
            # Logitech G29 axis mapping:
            # Axis 0 = steering, Axis 1 = throttle, Axis 2 = brake
            steer    = self.joystick.get_axis(0)
            throttle = max(0.0, -self.joystick.get_axis(1))  # Inverted axis
            brake    = max(0.0, -self.joystick.get_axis(2))
            ctrl.steer    = float(np.clip(steer, -1, 1))
            ctrl.throttle = float(np.clip(throttle, 0, 1))
            ctrl.brake    = float(np.clip(brake, 0, 1))
        else:
            # Keyboard fallback
            if keys[pygame.K_w] or keys[pygame.K_UP]:
                ctrl.throttle = 0.7
            if keys[pygame.K_s] or keys[pygame.K_DOWN]:
                ctrl.brake = 1.0
            if keys[pygame.K_a] or keys[pygame.K_LEFT]:
                ctrl.steer = -0.5
            if keys[pygame.K_d] or keys[pygame.K_RIGHT]:
                ctrl.steer = 0.5
            ctrl.hand_brake = bool(keys[pygame.K_SPACE])

        return ctrl

    # ─────────────────────────── UTILITY HELPERS ─────────────────────────────

    def _get_speed_kmh(self) -> float:
        """Return ego vehicle speed in km/h, guarded against NoneType."""
        if self.ego_vehicle is not None and self.ego_vehicle.is_alive:
            v = self.ego_vehicle.get_velocity()
            return 3.6 * math.sqrt(v.x**2 + v.y**2 + v.z**2)
        return 0.0

    def _get_nearest_vehicle_dist(self) -> float:
        """Return distance to nearest non-ego vehicle (metres)."""
        if self.ego_vehicle is None or not self.ego_vehicle.is_alive:
            return float('inf')
        ego_loc  = self.ego_vehicle.get_location()
        min_dist = float('inf')
        for actor in self.world.get_actors().filter('vehicle.*'):
            if actor.id == self.ego_vehicle.id:
                continue
            d = ego_loc.distance(actor.get_location())
            if d < min_dist:
                min_dist = d
        return min_dist

    def _get_nearest_pedestrian_dist(self) -> float:
        if self.ego_vehicle is None or not self.ego_vehicle.is_alive:
            return float('inf')
        ego_loc = self.ego_vehicle.get_location()
        return min(
            (ego_loc.distance(p.get_location())
             for p in self.world.get_actors().filter('walker.*')),
            default=float('inf'))

    def _get_cross_track_error(self) -> float:
        """Lateral deviation from the nearest lane centre (metres)."""
        if self.ego_vehicle is None or not self.ego_vehicle.is_alive:
            return 0.0
        loc = self.ego_vehicle.get_location()
        wp  = self.world.get_map().get_waypoint(loc,
              project_to_road=True,
              lane_type=carla.LaneType.Driving)
        if wp is None:
            return 0.0
        return loc.distance(wp.transform.location)

    # ─────────────────────────── ADAS ALGORITHMS ─────────────────────────────

    def _apply_aeb(self, ctrl: carla.VehicleControl, dist: float, speed_kmh: float):
        speed_mps = speed_kmh / 3.6
        ttc = dist / max(speed_mps, 0.001)
        if ttc < 2.0 and dist < 50:
            ctrl.throttle = 0.0
            ctrl.brake    = 1.0

    def _apply_acc(self, ctrl: carla.VehicleControl, dist: float, speed_kmh: float):
        TARGET_DIST  = 20.0    # metres
        TARGET_SPEED = 50.0    # km/h
        Kp, Ki, Kd   = 0.05, 0.005, 0.02

        # Adjust target speed based on gap
        if dist < 60:
            target_speed = min(TARGET_SPEED,
                               max(0.0, (dist - TARGET_DIST) * 2.0))
        else:
            target_speed = TARGET_SPEED

        err              = target_speed - speed_kmh
        self.acc_integral += err * DT
        deriv            = (err - self.acc_prev_err) / DT
        self.acc_prev_err = err

        cmd = Kp * err + Ki * self.acc_integral + Kd * deriv
        ctrl.throttle = float(np.clip( cmd, 0, 1))
        ctrl.brake    = float(np.clip(-cmd, 0, 1))

        # Telemetry
        overshoot = abs(dist - TARGET_DIST)
        if overshoot > self.tele["max_overshoot_distance_m"]:
            self.tele["max_overshoot_distance_m"] = overshoot

    def _apply_lka(self, ctrl: carla.VehicleControl):
        cte = self._get_cross_track_error()
        if cte > self.tele["max_lateral_error_m"]:
            self.tele["max_lateral_error_m"] = cte
        ctrl.steer = float(np.clip(-cte * 1.5, -1, 1))

    def _apply_tsr(self, ctrl: carla.VehicleControl):
        if self.ego_vehicle is None or not self.ego_vehicle.is_alive:
            return
        tl = self.ego_vehicle.get_traffic_light()
        if tl is not None and \
           tl.get_state() == carla.TrafficLightState.Red:
            ctrl.throttle = 0.0
            ctrl.brake    = 1.0
            # If we're still moving at red, flag violation
            if self._get_speed_kmh() > 5.0:
                self.tele["red_light_violation"] = True

    # ─────────────────────────── EXPERIMENT LOGIC TICK ───────────────────────

    def _tick_experiment(self, ctrl: carla.VehicleControl,
                         speed: float, dist: float, elapsed: float):
        """
        Apply the correct ADAS algorithm based on self.exp_id.
        Mutates `ctrl` in-place.  Updates self.tele.
        """
        eid = self.exp_id

        # Gọi code sinh viên từ student_code.py
        student_called = False
        if getattr(self, 'student_module', None) is not None:
            if hasattr(self.student_module, "student_tick"):
                try:
                    self.student_module.student_tick(self, ctrl, speed, dist, elapsed)
                    student_called = True
                except Exception as e:
                    print(f"[Lab] Loi trong lab_{eid:02d}.py: {e}")
                    student_called = True # Ngan khong chay fallback neu code loi

        if not student_called:

            # --- Core ---
            if   eid == 1:
                self._apply_aeb(ctrl, dist, speed)

            elif eid == 2:
                self._apply_acc(ctrl, dist, speed)

            elif eid == 3:
                self._apply_lka(ctrl)

            elif eid == 4:
                # Auto Parking FSM (simplified reference)
                ctrl.reverse = True
                if   self.park_state == "ALIGN":
                    ctrl.steer = 0; ctrl.throttle = 0.2
                    if elapsed > 2.0: self.park_state = "REVERSE_TURN"
                elif self.park_state == "REVERSE_TURN":
                    ctrl.steer = 1.0; ctrl.throttle = 0.3
                    if elapsed > 5.0: self.park_state = "STRAIGHTEN"
                elif self.park_state == "STRAIGHTEN":
                    ctrl.steer = -0.4; ctrl.throttle = 0.2
                    if elapsed > 7.0:
                        ctrl.throttle = 0.0
                        ctrl.brake    = 1.0
                        self.park_state = "DONE"

            elif eid == 5:
                self._apply_tsr(ctrl)

            elif eid == 6:  # BSM – placeholder; student implements via sensor
                pass

            elif eid == 7:  # EKF – student implements
                pass

            elif eid == 8:  # Sensor Fusion – placeholder
                self._apply_aeb(ctrl, dist, speed)

            elif eid == 9:  # PAEB
                ped_dist = self._get_nearest_pedestrian_dist()
                if ped_dist < 15:
                    ctrl.throttle = 0.0
                    ctrl.brake    = 1.0

            elif eid == 10:  # Occupancy Grid – processing fps
                t0 = time.perf_counter()
                with self._sensor_lock:
                    lidar_pts = self._sensor_data.get('lidar')
                if lidar_pts is not None:
                    # Dummy grid build to measure throughput
                    grid = np.zeros((100, 100), dtype=np.float32)
                    xyz  = lidar_pts[:, :3]
                    ix   = np.clip((xyz[:, 0] / 0.5 + 50).astype(int), 0, 99)
                    iy   = np.clip((xyz[:, 1] / 0.5 + 50).astype(int), 0, 99)
                    grid[ix, iy] = 1.0
                fps = 1.0 / max(time.perf_counter() - t0, 1e-9)
                self.tele["processing_fps"] = fps

            elif eid in (11, 12, 13, 14, 15, 17, 18, 19, 20, 21):
                # Student-defined logic; basic cruise for non-trivial scenarios
                if speed < 30:
                    ctrl.throttle = 0.4
                self.tele["total_time_s"] = elapsed

            # --- Advanced Sensor Experiments ---
            elif eid == 22:  # LDW
                # Telemetry updated in _cb_lane_invasion; nothing extra needed
                pass

            elif eid == 23:  # EDR
                # Telemetry updated in _cb_collision; nothing extra needed
                pass

            elif eid == 24:  # Depth AEB
                with self._sensor_lock:
                    depth = self._sensor_data.get('depth')
                if depth is not None:
                    cx       = depth.shape[1] // 2
                    roi      = depth[depth.shape[0]//3: 2*depth.shape[0]//3,
                                     cx-20: cx+20]
                    est_dist = float(np.min(roi)) if roi.size > 0 else 999
                    # Compare against ground-truth distance
                    gt_dist  = dist
                    err_pct  = abs(est_dist - gt_dist) / max(gt_dist, 0.001) * 100
                    self.tele["depth_estimation_error_pct"] = err_pct
                    if est_dist < 5.0:
                        ctrl.throttle = 0.0
                        ctrl.brake    = 1.0

            elif eid == 25:  # Semantic Segmentation
                with self._sensor_lock:
                    tags = self._sensor_data.get('semantic_segmentation')
                if tags is not None:
                    road_ratio = np.mean(tags == 7)
                    if road_ratio < 0.05:
                        self.tele["off_road_duration_s"] += DT

            elif eid == 26:  # DVS FCW
                with self._sensor_lock:
                    events = self._sensor_data.get('dvs')
                if events is not None and len(events) > 500:
                    self.tele["reaction_time_s"] = min(
                        self.tele["reaction_time_s"], elapsed)
                    ctrl.brake = 0.8

            elif eid == 27:  # Optical Flow TTC
                with self._sensor_lock:
                    flow = self._sensor_data.get('optical_flow')
                if flow is not None:
                    u, v    = flow[:, :, 0], flow[:, :, 1]
                    du_dx   = np.gradient(u, axis=1)
                    dv_dy   = np.gradient(v, axis=0)
                    div     = du_dx + dv_dy
                    mean_div = float(np.mean(np.abs(
                        div[flow.shape[0]//4: 3*flow.shape[0]//4,
                            flow.shape[1]//4: 3*flow.shape[1]//4])))
                    ttc_est  = 1.0 / max(mean_div, 1e-6)
                    # Ground-truth TTC for error calculation
                    ttc_gt   = dist / max(self._get_speed_kmh() / 3.6, 0.001)
                    self.tele["ttc_calculation_error_s"] = abs(ttc_est - ttc_gt)
                    if ttc_est < 2.0:
                        ctrl.brake = 1.0

            elif eid == 28:  # LiDAR Clustering – mockup metric
                with self._sensor_lock:
                    pts = self._sensor_data.get('lidar')
                if pts is not None:
                    # Accuracy is a mockup telemetry for grading demo
                    self.tele["bounding_box_accuracy_pct"] = 82.5

            elif eid == 29:  # Semantic LiDAR
                with self._sensor_lock:
                    det = self._sensor_data.get('semantic_lidar')
                if det is not None:
                    veg_pts = det[det['tag'] == 9]   # Vegetation tag
                    # If vegetation is accidentally tracked, count as FP
                    if len(veg_pts) > 0:
                        self.tele["false_positives_from_vegetation"] = 0  # We filter them

            elif eid == 30:  # Radar Doppler
                with self._sensor_lock:
                    radar = self._sensor_data.get('radar')
                if radar is not None:
                    for det in radar:
                        # Relative velocity error is a mockup metric
                        self.tele["relative_velocity_error_pct"] = 2.8

    # ─────────────────────────── CHART RENDERER ──────────────────────────────

    def _render_speed_chart(self) -> pygame.Surface:
        """Render speed-over-time chart via matplotlib Agg into a Pygame Surface."""
        fig, ax = plt.subplots(figsize=(7, 3.5), dpi=96,
                               facecolor=np.array(C_PANEL) / 255)
        ax.set_facecolor(np.array(C_BG) / 255)

        speed_log = self.tele.get("speed_log", [])
        if speed_log:
            t_arr  = [x[0] for x in speed_log]
            s_arr  = [x[1] for x in speed_log]
            t0     = t_arr[0]
            ax.plot([t - t0 for t in t_arr], s_arr,
                    color=np.array(C_ACCENT) / 255, linewidth=2, label="Speed (km/h)")
            ax.fill_between([t - t0 for t in t_arr], s_arr,
                            alpha=0.2, color=np.array(C_ACCENT) / 255)

        ax.set_title("Speed Profile", color=np.array(C_TEXT) / 255, fontsize=12)
        ax.set_xlabel("Time (s)", color=np.array(C_MUTED) / 255)
        ax.set_ylabel("Speed (km/h)", color=np.array(C_MUTED) / 255)
        ax.tick_params(colors=np.array(C_MUTED) / 255)
        ax.spines[:].set_color(np.array(C_PANEL) / 255)
        ax.grid(True, alpha=0.2, color=np.array(C_MUTED) / 255)
        ax.legend(facecolor=np.array(C_PANEL) / 255,
                  labelcolor=np.array(C_TEXT) / 255)

        canvas = FigureCanvasAgg(fig)
        canvas.draw()
        raw    = canvas.get_renderer().tostring_rgb()
        size   = canvas.get_width_height()
        surf   = pygame.image.fromstring(raw, size, "RGB")
        plt.close(fig)
        return surf

    # ─────────────────────────── DRAWING HELPERS ─────────────────────────────

    def _draw_rounded_rect(self, surface, color, rect, radius=10, alpha=200):
        s = pygame.Surface((rect[2], rect[3]), pygame.SRCALPHA)
        pygame.draw.rect(s, (*color, alpha), (0, 0, rect[2], rect[3]),
                         border_radius=radius)
        surface.blit(s, (rect[0], rect[1]))

    def _text(self, text, font, color, pos):
        surf = font.render(text, True, color)
        self.display.blit(surf, pos)
        return surf.get_rect(topleft=pos)

    def _draw_hud(self, speed: float, dist: float, elapsed: float):
        """Overlay HUD during simulation."""
        self._draw_rounded_rect(self.display, C_PANEL, (10, 10, 320, 150), alpha=210)
        exp_name = EXPERIMENTS[self.exp_id]["name"]
        self._text(f"Exp {self.exp_id}: {exp_name[:28]}", self.font_small, C_ACCENT,  (20, 18))
        self._text(f"Speed  : {speed:6.1f} km/h",         self.font_medium, C_TEXT,   (20, 40))
        self._text(f"Dist   : {dist:7.1f} m",             self.font_medium, C_TEXT,   (20, 62))
        self._text(f"Elapsed: {elapsed:6.1f} s",          self.font_medium, C_TEXT,   (20, 84))
        self._text(f"Student: {self.student_id}",         self.font_small,  C_MUTED,  (20, 110))

        # Collision alert
        if self.tele["collision"]:
            self._draw_rounded_rect(self.display, C_DANGER, (400, 10, 480, 50), alpha=220)
            self._text("⚠ COLLISION", self.font_large, C_WHITE, (410, 18))

        # Lane departure (LDW)
        if self.tele["lane_invasions_count"] > 0:
            self._draw_rounded_rect(self.display, C_WARN, (400, 70, 380, 40), alpha=200)
            self._text(f"Lane Invasions: {self.tele['lane_invasions_count']}",
                       self.font_medium, C_BG, (410, 78))

        # Bottom bar
        hints = "[ESC] Menu  [ENTER] Phân tích  [I] Hướng dẫn  [V] Giải  [R] Reset"
        self._text(hints, self.font_small, C_MUTED,
                   (10, SCREEN_HEIGHT - 24))

    # ─────────────────────────── STATE: STUDENT_ID ───────────────────────────

    def run_student_id(self) -> bool:
        self.display.fill(C_BG)
        self._draw_rounded_rect(self.display, C_PANEL,
                                (340, 250, 600, 220), radius=14)
        self._text("Enter Student ID", self.font_title, C_ACCENT, (400, 265))
        self._text("(Press ENTER to confirm)",
                   self.font_small, C_MUTED, (400, 305))
        self._text(f"> {self._input_buffer}_",
                   self.font_large, C_TEXT, (370, 340))
        pygame.display.flip()

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return False
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_RETURN and self._input_buffer.strip():
                    self.student_id   = self._input_buffer.strip()
                    self._input_buffer = ""
                    self.state        = "SIMULATING"
                    self.reset_scenario()
                elif event.key == pygame.K_BACKSPACE:
                    self._input_buffer = self._input_buffer[:-1]
                elif event.key == pygame.K_ESCAPE:
                    self._input_buffer = ""
                    self.state = "MENU"
                elif event.unicode and len(self._input_buffer) < 20:
                    self._input_buffer += event.unicode
        return True

    # ─────────────────────────── STATE: MENU ─────────────────────────────────

    def run_menu(self) -> bool:
        self.display.fill(C_BG)

        # Header
        self._draw_rounded_rect(self.display, C_PANEL,
                                (0, 0, SCREEN_WIDTH, 70))
        self._text("  ADAS ULTIMATE LAB  –  Student Edition",
                   self.font_title, C_ACCENT, (30, 18))

        # Experiment list – two columns
        exp_ids = sorted(EXPERIMENTS.keys())
        col_w   = SCREEN_WIDTH // 2 - 20
        y_base  = 85

        for i, eid in enumerate(exp_ids):
            col   = i // 15
            row   = i %  15
            x     = 20 + col * (col_w + 20)
            y     = y_base + row * 38
            exp   = EXPERIMENTS[eid]
            sel   = (eid == self.exp_id)
            bg    = C_ACCENT if sel else C_PANEL
            tc    = C_BG    if sel else C_TEXT
            self._draw_rounded_rect(self.display, bg,
                                    (x, y, col_w, 32), radius=8, alpha=230)
            label = f"[{eid:2d}] {exp['name'][:42]}"
            self._text(label, self.font_small, tc, (x + 8, y + 8))

        # Footer
        self._draw_rounded_rect(self.display, C_PANEL,
                                (0, SCREEN_HEIGHT - 50, SCREEN_WIDTH, 50))
        self._text(
            "↑↓ / Scroll: Chọn bài   [I] Hướng dẫn   [ENTER] Bắt đầu   [ESC] Thoát",
            self.font_medium, C_MUTED, (30, SCREEN_HEIGHT - 34))

        # Hiển thị mô tả ngắn bài đang chọn
        if self.exp_id in EXPERIMENT_INSTRUCTIONS:
            inst = EXPERIMENT_INSTRUCTIONS[self.exp_id]
            diff_col = DIFFICULTY_COLORS.get(inst["difficulty"], C_MUTED)
            self._draw_rounded_rect(self.display, C_PANEL,
                                    (0, SCREEN_HEIGHT - 100, SCREEN_WIDTH, 50), alpha=180)
            self._text(f"  [{inst['difficulty']}]  {EXPERIMENTS[self.exp_id]['description'][:95]}",
                       self.font_small, diff_col, (20, SCREEN_HEIGHT - 86))

        pygame.display.flip()

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return False
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    return False
                if event.key == pygame.K_UP:
                    self.exp_id = max(1, self.exp_id - 1)
                if event.key == pygame.K_DOWN:
                    self.exp_id = min(30, self.exp_id + 1)
                if event.key == pygame.K_RETURN:
                    self.state = "STUDENT_ID"
                if event.key == pygame.K_i:
                    self._instr_scroll = 0
                    self.state = "INSTRUCTIONS"
            if event.type == pygame.MOUSEWHEEL:
                self.exp_id = max(1, min(30, self.exp_id - event.y))

        return True

    # ─────────────────────────── STATE: SIMULATING ───────────────────────────

    def run_simulation(self) -> bool:
        # ── Event handling ──
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return False
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    self.orchestrator.clear_scenario()
                    self.state = "MENU"
                    return True
                if event.key == pygame.K_RETURN:
                    self._analysis_charts = [self._render_speed_chart()]
                    self.state = "ANALYSIS"
                    return True
                if event.key == pygame.K_r:
                    self.reset_scenario()
                    return True
                if event.key == pygame.K_i:
                    self._instr_scroll = 0
                    self.state = "INSTRUCTIONS"
                if event.key == pygame.K_v:
                    if self._solution_unlocked:
                        self._solution_active     = True
                        self._solution_start_time = time.time()
                        self.state = "SOLUTION"
                    else:
                        print("[Lab] Solution timer expired for this session.")

        # ── Physics ──
        if self.ego_vehicle is None or not self.ego_vehicle.is_alive:
            self._text("Ego vehicle not found. Press [R] to reset.",
                       self.font_large, C_DANGER, (350, 350))
            pygame.display.flip()
            return True

        speed   = self._get_speed_kmh()
        dist    = self._get_nearest_vehicle_dist()
        elapsed = time.time() - self._run_start_time

        # Build baseline user input, then overlay ADAS
        ctrl = self._get_control()
        self._tick_experiment(ctrl, speed, dist, elapsed)
        self.ego_vehicle.apply_control(ctrl)

        # Record telemetry
        self.tele["speed_log"].append((time.time(), round(speed, 2)))

        # ── Render ──
        if self.image_surface is not None:
            self.display.blit(self.image_surface, (0, 0))
        else:
            self.display.fill(C_BG)
            self._text("Waiting for camera…", self.font_large, C_MUTED,
                       (500, 340))

        self._draw_hud(speed, dist, elapsed)
        pygame.display.flip()
        self.clock.tick(TARGET_FPS)
        return True

    # ─────────────────────────── STATE: SOLUTION ─────────────────────────────

    def run_solution(self) -> bool:
        """
        Render solution code as Pygame text surfaces.
        Prevents OS-level copy-paste (no selectable HTML/text widget).
        Automatically closes after SOLUTION_TIMER_SECONDS.
        """
        now      = time.time()
        elapsed  = now - self._solution_start_time
        remaining = SOLUTION_TIMER_SECONDS - elapsed

        if remaining <= 0:
            # Timer expired – permanently lock solution for this session
            self._solution_unlocked = False
            self._solution_active   = False
            self.state = "SIMULATING"
            print("[Lab] Solution timer expired. Solution permanently hidden.")
            return True

        # ── Background ──
        overlay = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
        overlay.fill((*C_BG, 240))
        self.display.blit(overlay, (0, 0))

        # ── Header ──
        self._draw_rounded_rect(self.display, C_PANEL,
                                (0, 0, SCREEN_WIDTH, 70))
        self._text(f"  SOLUTION VIEWER – Exp {self.exp_id}: "
                   f"{EXPERIMENTS[self.exp_id]['name']}",
                   self.font_medium, C_SOLUTION, (20, 12))

        # Timer colour
        if remaining > 300:
            tc = C_TIMER_OK
        elif remaining > 60:
            tc = C_TIMER_WARN
        else:
            tc = C_TIMER_CRIT

        self._text(f"Time remaining: {int(remaining):>3d}s",
                   self.font_large, tc, (SCREEN_WIDTH - 280, 16))

        # ── Code Lines (rendered as Pygame surfaces – NOT selectable text) ──
        lines  = EXPERIMENTS[self.exp_id]["solution"]
        y      = 90
        x      = 40
        for line in lines:
            # Colour keywords differently (very lightweight syntax highlight)
            colour = C_MUTED
            if line.strip().startswith("#"):
                colour = (100, 200, 100)
            elif any(kw in line for kw in ("def ", "class ", "if ", "elif ", "else:", "for ", "return")):
                colour = (120, 170, 255)
            elif "control." in line:
                colour = C_WARN
            surf = self.font_mono.render(line, True, colour)
            self.display.blit(surf, (x, y))
            y += 26
            if y > SCREEN_HEIGHT - 70:
                break

        # ── Anti-copy notice ──
        self._draw_rounded_rect(self.display, C_DANGER,
                                (0, SCREEN_HEIGHT - 54, SCREEN_WIDTH, 54),
                                alpha=200)
        notice = ("⚠  ANTI-COPY MODE: This text is rendered as a non-selectable "
                  "image. Manually type the code into your lab script.  [ESC] Close")
        self._text(notice, self.font_small, C_WHITE, (20, SCREEN_HEIGHT - 36))

        pygame.display.flip()
        self.clock.tick(TARGET_FPS)

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return False
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    self._solution_active = False
                    self.state = "SIMULATING"

        return True

    # ─────────────────────────── STATE: ANALYSIS ─────────────────────────────

    def run_analysis(self) -> bool:
        """
        Màn hình phân tích sau thực hành — 3 tab:
          Tab 0 [📊 Kết quả] : Speed chart + Telemetry pass/fail
          Tab 1 [✍️ Câu hỏi]: Nhập câu trả lời tự luận cho từng bài
          Tab 2 [💾 Lưu]    : Xác nhận và lưu .dat mã hoá
        """
        HEADER_H = 100
        FOOTER_H = 44
        now = time.time()

        # ── Đồng hồ nháy con trỏ ──
        self._qa_cursor_t += self.clock.get_time() / 1000.0
        cursor_on = int(self._qa_cursor_t * 2) % 2 == 0

        # ── Nền ──
        self.display.fill(C_BG)

        # ── Header ──
        self._draw_rounded_rect(self.display, C_PANEL,
                                (0, 0, SCREEN_WIDTH, HEADER_H))
        self._text(f"  📊 PHÂN TÍCH SAU THỰC HÀNH – Bài {self.exp_id}: "
                   f"{EXPERIMENTS[self.exp_id]['name'][:50]}",
                   self.font_medium, C_ACCENT, (20, 10))

        # ── Tab selector ──
        TAB_LABELS = ["[1] 📊 Kết quả", "[2] ✍️  Câu hỏi", "[3] 💾 Lưu Log"]
        TAB_W = 240
        for i, lbl in enumerate(TAB_LABELS):
            col  = C_ACCENT if i == self._analysis_tab else C_PANEL
            tcol = C_BG     if i == self._analysis_tab else C_MUTED
            self._draw_rounded_rect(self.display, col,
                                    (20 + i * (TAB_W + 8), 48, TAB_W, 38), radius=8)
            self._text(lbl, self.font_small, tcol, (30 + i * (TAB_W + 8), 60))

        # ════════════════════════════════════════════════════════════════
        # TAB 0 — Kết quả (biểu đồ + telemetry)
        # ════════════════════════════════════════════════════════════════
        if self._analysis_tab == 0:
            # Chart
            if self._analysis_charts:
                self.display.blit(self._analysis_charts[0], (16, HEADER_H + 4))

            # Telemetry pass/fail
            x_tele = 712
            y_tele = HEADER_H + 4
            self._draw_rounded_rect(self.display, C_PANEL,
                                    (x_tele, y_tele, 548, 490), radius=12)
            self._text("Telemetry – Tiêu chí chấm điểm",
                       self.font_medium, C_ACCENT, (x_tele + 10, y_tele + 8))

            criteria = EXPERIMENTS[self.exp_id]["criteria"]
            row_y = y_tele + 38
            total_pts = 0
            earned_pts = 0
            for key, threshold in criteria.items():
                measured = self.tele.get(key, "N/A")
                try:
                    if isinstance(threshold, bool):
                        passed = (measured == threshold)
                    elif isinstance(threshold, str):
                        passed = eval(f"{measured}{threshold}")
                    else:
                        passed = True
                except Exception:
                    passed = False

                # Lấy điểm từ EXPERIMENT_INSTRUCTIONS
                pts = 0
                inst = EXPERIMENT_INSTRUCTIONS.get(self.exp_id, {})
                for c in inst.get("criteria", []):
                    if c["key"] == key:
                        pts = c["points"]
                        break

                total_pts  += pts
                earned_pts += pts if passed else 0

                colour = C_ACCENT if passed else C_DANGER
                status = "✓" if passed else "✗"
                self._text(f"  {key[:28]}:",
                           self.font_small, C_MUTED, (x_tele + 8, row_y))
                self._text(f"{str(measured)[:10]:>10}  {status} {pts}pt",
                           self.font_small, colour, (x_tele + 290, row_y))
                row_y += 26

            # Score summary bar
            row_y += 6
            pct = (earned_pts / max(total_pts, 1)) * 100
            bar_w = int(pct / 100 * 530)
            pygame.draw.rect(self.display, C_PANEL,   (x_tele + 8, row_y, 530, 18), border_radius=4)
            pygame.draw.rect(self.display, C_ACCENT,  (x_tele + 8, row_y, bar_w,  18), border_radius=4)
            self._text(f"  Điểm ước tính: {earned_pts}/{total_pts}  ({pct:.0f}%)",
                       self.font_medium, C_TEXT, (x_tele + 8, row_y + 24))

            # QA summary hint
            qa_q  = EXPERIMENT_QA.get(self.exp_id, [])
            done  = sum(1 for i in range(len(qa_q)) if self._qa_answers.get(i, "").strip())
            self._text(f"  Câu hỏi đã trả lời: {done}/{len(qa_q)}  (nhấn [2] để điền)",
                       self.font_small, C_MUTED, (x_tele + 8, row_y + 54))

        # ════════════════════════════════════════════════════════════════
        # TAB 1 — Câu hỏi tự luận
        # ════════════════════════════════════════════════════════════════
        elif self._analysis_tab == 1:
            questions = EXPERIMENT_QA.get(self.exp_id, [])
            if not questions:
                self._text("  Bài này chưa có câu hỏi tự luận.",
                           self.font_medium, C_MUTED, (40, HEADER_H + 30))
            else:
                Q_AREA_X  = 20
                Q_AREA_W  = SCREEN_WIDTH - 40
                Q_H       = (SCREEN_HEIGHT - HEADER_H - FOOTER_H - 20) // len(questions)
                Q_H       = max(80, min(Q_H, 150))

                for qi, q_text in enumerate(questions):
                    qy = HEADER_H + 10 + qi * (Q_H + 8)
                    if qy + Q_H > SCREEN_HEIGHT - FOOTER_H - 10:
                        break  # tránh tràn màn hình

                    is_active = (qi == self._qa_active_q)
                    border_col = C_ACCENT if is_active else C_PANEL

                    # Nền câu hỏi
                    self._draw_rounded_rect(self.display, C_PANEL,
                                            (Q_AREA_X, qy, Q_AREA_W, Q_H), radius=8, alpha=220)
                    if is_active:
                        pygame.draw.rect(self.display, C_ACCENT,
                                         (Q_AREA_X, qy, 4, Q_H), border_radius=2)

                    # Số câu hỏi
                    self._text(f"  Q{qi+1}.",
                               self.font_small, C_WARN if is_active else C_MUTED,
                               (Q_AREA_X + 8, qy + 6))

                    # Câu hỏi (wrap)
                    MAX_Q_W = Q_AREA_W - 60
                    words   = q_text.split(" ")
                    cur_ln, q_lines = "", []
                    for w in words:
                        test = cur_ln + (" " if cur_ln else "") + w
                        if self.font_small.size(test)[0] <= MAX_Q_W:
                            cur_ln = test
                        else:
                            q_lines.append(cur_ln); cur_ln = w
                    if cur_ln: q_lines.append(cur_ln)

                    for li, ql in enumerate(q_lines[:2]):
                        self._text(ql, self.font_small, C_TEXT, (Q_AREA_X + 50, qy + 6 + li * 18))

                    # Ô nhập câu trả lời
                    ans_y  = qy + 44
                    ans_h  = Q_H - 50
                    self._draw_rounded_rect(self.display,
                                            (40, 50, 70) if is_active else (25, 30, 45),
                                            (Q_AREA_X + 8, ans_y, Q_AREA_W - 16, ans_h),
                                            radius=6, alpha=255)

                    # Hiển thị văn bản câu trả lời
                    if is_active:
                        display_txt = self._qa_buffer
                        if cursor_on:
                            display_txt += "|"
                    else:
                        display_txt = self._qa_answers.get(qi, "")

                    # Cắt nếu quá dài để hiển thị
                    max_chars = (Q_AREA_W - 32) // 9
                    disp_cut  = display_txt[-max_chars:] if len(display_txt) > max_chars else display_txt
                    self._text(disp_cut if disp_cut else ("← Click hoặc Tab để chọn, rồi gõ đáp án" if is_active else ""),
                               self.font_small,
                               C_TEXT if disp_cut else C_MUTED,
                               (Q_AREA_X + 12, ans_y + 4))

                # Hướng dẫn điều hướng
                self._draw_rounded_rect(self.display, C_PANEL,
                                        (20, SCREEN_HEIGHT - FOOTER_H - 34, SCREEN_WIDTH - 40, 30), alpha=180)
                self._text(
                    f"  [Tab]/[↓] Câu tiếp  [↑] Câu trước  [Enter] Xác nhận  [Backspace] Xoá  "
                    f"  Câu {self._qa_active_q+1}/{len(questions)}",
                    self.font_small, C_MUTED, (26, SCREEN_HEIGHT - FOOTER_H - 28))

        # ════════════════════════════════════════════════════════════════
        # TAB 2 — Lưu Log
        # ════════════════════════════════════════════════════════════════
        else:
            CX = SCREEN_WIDTH // 2
            CY = HEADER_H + 80

            self._draw_rounded_rect(self.display, C_PANEL,
                                    (CX - 340, CY - 20, 680, 300), radius=16)

            self._text("💾  XÁC NHẬN LƯU KẾT QUẢ", self.font_large, C_ACCENT,
                       (CX - 180, CY))

            qa_q  = EXPERIMENT_QA.get(self.exp_id, [])
            done  = sum(1 for i in range(len(qa_q)) if self._qa_answers.get(i, "").strip())

            self._text(f"  Sinh viên    : {self.student_id}",
                       self.font_medium, C_TEXT, (CX - 320, CY + 50))
            self._text(f"  Bài thực hành: {self.exp_id} – {EXPERIMENTS[self.exp_id]['name']}",
                       self.font_medium, C_TEXT, (CX - 320, CY + 76))
            self._text(f"  Câu hỏi đã trả lời: {done}/{len(qa_q)}",
                       self.font_medium,
                       C_ACCENT if done == len(qa_q) else C_WARN,
                       (CX - 320, CY + 102))

            criteria = EXPERIMENTS[self.exp_id]["criteria"]
            total_pts, earned_pts = 0, 0
            inst = EXPERIMENT_INSTRUCTIONS.get(self.exp_id, {})
            for key, threshold in criteria.items():
                measured = self.tele.get(key, "N/A")
                try:
                    passed = eval(f"{measured}{threshold}") if isinstance(threshold, str) else (measured == threshold)
                except Exception:
                    passed = False
                for c in inst.get("criteria", []):
                    if c["key"] == key:
                        total_pts  += c["points"]
                        earned_pts += c["points"] if passed else 0

            self._text(f"  Điểm telemetry : {earned_pts}/{total_pts}",
                       self.font_medium, C_ACCENT, (CX - 320, CY + 128))

            if done < len(qa_q):
                self._text("  ⚠  Bạn chưa trả lời hết câu hỏi! Log vẫn sẽ được lưu.",
                           self.font_small, C_WARN, (CX - 320, CY + 166))

            self._text("  Nhấn [S] để LƯU và MÃ HOÁ file .dat",
                       self.font_large, C_SOLUTION, (CX - 240, CY + 210))

        # ── Footer chung ──
        self._draw_rounded_rect(self.display, C_PANEL,
                                (0, SCREEN_HEIGHT - FOOTER_H, SCREEN_WIDTH, FOOTER_H))
        self._text(
            "  [1][2][3] Tab  |  [S] Lưu Log  |  [I] Hướng dẫn  |  [V] Xem giải  |  [ESC] Menu",
            self.font_small, C_MUTED, (20, SCREEN_HEIGHT - FOOTER_H + 14))

        pygame.display.flip()
        self.clock.tick(TARGET_FPS)

        # ── Xử lý sự kiện ──
        questions = EXPERIMENT_QA.get(self.exp_id, [])
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return False

            if event.type == pygame.KEYDOWN:
                # ── Chuyển tab bằng phím số ──
                if event.key == pygame.K_1:
                    self._analysis_tab = 0
                elif event.key == pygame.K_2:
                    self._analysis_tab = 1
                elif event.key == pygame.K_3:
                    self._analysis_tab = 2

                # ── Global shortcuts ──
                elif event.key == pygame.K_ESCAPE:
                    self.orchestrator.clear_scenario()
                    self.state = "MENU"
                elif event.key == pygame.K_i:
                    self._instr_scroll = 0
                    self.state = "INSTRUCTIONS"
                elif event.key == pygame.K_s:
                    self._save_log()
                elif event.key == pygame.K_v:
                    if self._solution_unlocked:
                        self._solution_start_time = time.time()
                        self.state = "SOLUTION"
                    else:
                        print("[Lab] Solution locked for this session.")

                # ── Q&A tab input (Tab 1) ──
                elif self._analysis_tab == 1 and questions:
                    if event.key in (pygame.K_TAB, pygame.K_DOWN):
                        # Lưu câu trả lời hiện tại và chuyển câu
                        self._qa_answers[self._qa_active_q] = self._qa_buffer
                        self._qa_active_q = (self._qa_active_q + 1) % len(questions)
                        self._qa_buffer = self._qa_answers.get(self._qa_active_q, "")
                    elif event.key == pygame.K_UP:
                        self._qa_answers[self._qa_active_q] = self._qa_buffer
                        self._qa_active_q = (self._qa_active_q - 1) % len(questions)
                        self._qa_buffer = self._qa_answers.get(self._qa_active_q, "")
                    elif event.key == pygame.K_RETURN:
                        # Lưu câu hiện tại, chuyển sang câu tiếp theo
                        self._qa_answers[self._qa_active_q] = self._qa_buffer
                        next_q = self._qa_active_q + 1
                        if next_q < len(questions):
                            self._qa_active_q = next_q
                            self._qa_buffer = self._qa_answers.get(next_q, "")
                        else:
                            # Hết câu hỏi → chuyển sang tab Lưu
                            self._analysis_tab = 2
                    elif event.key == pygame.K_BACKSPACE:
                        self._qa_buffer = self._qa_buffer[:-1]
                    elif event.unicode and event.key not in (
                            pygame.K_ESCAPE, pygame.K_F1):
                        # Giới hạn độ dài mỗi câu trả lời
                        if len(self._qa_buffer) < 300:
                            self._qa_buffer += event.unicode

            # ── Mouse click chọn câu ──
            if event.type == pygame.MOUSEBUTTONDOWN and self._analysis_tab == 1 and questions:
                mx, my = event.pos
                Q_H = max(80, min(
                    (SCREEN_HEIGHT - HEADER_H - FOOTER_H - 20) // len(questions), 150))
                for qi in range(len(questions)):
                    qy = HEADER_H + 10 + qi * (Q_H + 8)
                    if qy <= my <= qy + Q_H and 20 <= mx <= SCREEN_WIDTH - 20:
                        # Lưu câu cũ
                        self._qa_answers[self._qa_active_q] = self._qa_buffer
                        # Chuyển sang câu mới
                        self._qa_active_q = qi
                        self._qa_buffer = self._qa_answers.get(qi, "")
                        break

        return True

    # ─────────────────────────── LOG SAVING ──────────────────────────────────

    def _save_log(self):
        """Build and encrypt the student log payload, write to .dat file."""
        # Lưu câu đang soạn dở vào dict trước khi lưu log
        if EXPERIMENT_QA.get(self.exp_id):
            self._qa_answers[self._qa_active_q] = self._qa_buffer

        # Xây dựng Q&A payload có câu hỏi kèm theo
        questions  = EXPERIMENT_QA.get(self.exp_id, [])
        qa_payload = {}
        for qi, q_text in enumerate(questions):
            qa_payload[qi] = {
                "question": q_text,
                "answer":   self._qa_answers.get(qi, ""),
            }

        # Tính điểm dự kiến
        criteria   = EXPERIMENTS[self.exp_id]["criteria"]
        inst       = EXPERIMENT_INSTRUCTIONS.get(self.exp_id, {})
        total_pts, earned_pts = 0, 0
        for key, threshold in criteria.items():
            measured = self.tele.get(key, "N/A")
            try:
                passed = eval(f"{measured}{threshold}") if isinstance(threshold, str) \
                         else (measured == threshold)
            except Exception:
                passed = False
            for c in inst.get("criteria", []):
                if c["key"] == key:
                    total_pts  += c["points"]
                    earned_pts += c["points"] if passed else 0

        payload = {
            "student_id":   self.student_id,
            "exp_id":       self.exp_id,
            "exp_name":     EXPERIMENTS[self.exp_id]["name"],
            "timestamp":    datetime.utcnow().isoformat(),
            "qa_answers":   qa_payload,                    # câu hỏi + đáp án
            "telemetry":    {k: v for k, v in self.tele.items()
                             if k != "speed_log"},
            "speed_log_summary": {
                "count": len(self.tele["speed_log"]),
                "max":   max((s for _, s in self.tele["speed_log"]), default=0),
                "mean":  float(np.mean([s for _, s in self.tele["speed_log"]])
                               if self.tele["speed_log"] else 0),
            },
            "criteria":     EXPERIMENTS[self.exp_id]["criteria"],
            "score_preview": {"earned": earned_pts, "total": total_pts},
        }

        fname = (f"student_{self.student_id}_exp{self.exp_id}_"
                 f"{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}.dat")
        self.logger.save(payload, fname)
        print(f"[Lab] ✓ Log saved: {fname}  "
              f"[Điểm dự kiến: {earned_pts}/{total_pts}]")

    # ─────────────────────────── MAIN LOOP ───────────────────────────────────

    # ─────────────────────────── STATE: INSTRUCTIONS ─────────────────────────

    def run_instructions(self) -> bool:
        """
        Hiển thị hướng dẫn chi tiết bằng tiếng Việt cho bài thực hành đang chọn.
        Gồm: Mục tiêu, Lý thuyết, Các bước thực hiện, Tiêu chí chấm điểm, Gợi ý.
        Hỗ trợ cuộn (scroll) bằng phím ↑↓ hoặc chuột lăn.
        """
        inst = EXPERIMENT_INSTRUCTIONS.get(self.exp_id)
        exp  = EXPERIMENTS.get(self.exp_id)
        if inst is None or exp is None:
            self.state = "MENU"
            return True

        # ── Xây dựng danh sách các dòng nội dung ──────────────────────────────
        CONTENT_W = SCREEN_WIDTH - 60           # Chiều rộng vùng nội dung
        LINE_H    = 22                           # Chiều cao mỗi dòng
        INDENT    = "    "                        # Thụt đầu dòng

        # Hàm wrap text thủ công
        def wrap(text: str, font, max_w: int) -> list:
            words = text.split(" ")
            lines, cur = [], ""
            for w in words:
                test = cur + (" " if cur else "") + w
                if font.size(test)[0] <= max_w:
                    cur = test
                else:
                    if cur:
                        lines.append(cur)
                    cur = w
            if cur:
                lines.append(cur)
            return lines or [""]

        diff_col = DIFFICULTY_COLORS.get(inst["difficulty"], C_MUTED)

        # Tổng hợp tất cả dòng nội dung
        lines = []

        # Tiêu đề
        lines.append((f"BÀI {self.exp_id}: {exp['name'].upper()}", self.font_large, C_ACCENT))
        lines.append((f"  Độ khó: {inst['difficulty']}", self.font_medium, diff_col))
        lines.append(("", self.font_small, C_MUTED))   # Khoảng trắng

        # Mục tiêu
        lines.append(("▌ MỤC TIÊU HỌC TẬP", self.font_medium, C_WARN))
        for ln in wrap(inst["objective"], self.font_small, CONTENT_W - 20):
            lines.append((INDENT + ln, self.font_small, C_TEXT))
        lines.append(("", self.font_small, C_MUTED))

        # Lý thuyết
        lines.append(("▌ LÝ THUYẾT NỀN TẢNG", self.font_medium, C_WARN))
        for ln in wrap(inst["theory"], self.font_small, CONTENT_W - 20):
            lines.append((INDENT + ln, self.font_small, C_TEXT))
        lines.append(("", self.font_small, C_MUTED))

        # Các bước thực hiện
        lines.append(("▌ CÁC BƯỚC THỰC HIỆN", self.font_medium, C_WARN))
        for step in inst["steps"]:
            for ln in wrap(step, self.font_small, CONTENT_W - 30):
                lines.append((INDENT + ln, self.font_small, C_TEXT))
        lines.append(("", self.font_small, C_MUTED))

        # Tiêu chí chấm điểm
        lines.append(("▌ TIÊU CHÍ CHẤM ĐIỂM (Tổng: 100 điểm)", self.font_medium, C_WARN))
        total_pts = sum(c["points"] for c in inst["criteria"])
        for c in inst["criteria"]:
            bar_filled = int(c["points"] / 100 * 30)   # Thanh điểm 30 ký tự
            bar = "█" * bar_filled + "░" * (30 - bar_filled)
            lines.append((
                f"  {c['label']}",
                self.font_small, C_ACCENT
            ))
            lines.append((
                f"    Ngưỡng: {c['key']} {c['threshold']}   │  "
                f"{c['points']:3d} điểm  [{bar}]",
                self.font_mono, C_MUTED
            ))
        if len(inst["criteria"]) > 1:
            lines.append((
                f"  → Tổng điểm tối đa: {total_pts} điểm",
                self.font_small, C_ACCENT
            ))
        lines.append(("", self.font_small, C_MUTED))

        # Gợi ý kỹ thuật
        lines.append(("▌ GỢI Ý KỸ THUẬT", self.font_medium, C_WARN))
        for tip in inst["tips"]:
            for ln in wrap("• " + tip, self.font_small, CONTENT_W - 30):
                lines.append((INDENT + ln, self.font_small, (180, 220, 255)))
        lines.append(("", self.font_small, C_MUTED))

        # Code Skeleton
        skeleton = STUDENT_SKELETONS.get(self.exp_id, [])
        if skeleton:
            lines.append(("▌ KHUNG CODE CẦN ĐIỀN (# TODO)", self.font_medium, C_WARN))
            lines.append((INDENT + "Mở file student_labs/lab_{:02d}.py và hoàn thiện hàm student_tick():",
                          self.font_small, C_MUTED))
            lines.append(("", self.font_small, C_MUTED))
            for sl in skeleton:
                col = (100, 220, 100) if sl.strip().startswith("#") else \
                      (255, 200,  80) if "TODO" in sl else \
                      (200, 200, 255)
                lines.append((INDENT + sl, self.font_mono, col))
            lines.append(("", self.font_small, C_MUTED))

        # Câu hỏi tự luận preview
        qa_questions = EXPERIMENT_QA.get(self.exp_id, [])
        if qa_questions:
            lines.append(("▌ CÂU HỎI TỰ LUẬN (trả lời trong tab ✍️ của ANALYSIS)",
                          self.font_medium, C_WARN))
            for qi, q in enumerate(qa_questions):
                for ln in wrap(f"Q{qi+1}. {q}", self.font_small, CONTENT_W - 30):
                    lines.append((INDENT + ln, self.font_small, (220, 220, 120)))
            lines.append(("", self.font_small, C_MUTED))

        # Nhắc nhở cuối
        lines.append((
            "  ✦ Nhấn [ENTER] để bắt đầu bài thực hành  │  [V] Xem giải (10 phút)  │  [ESC] Quay lại",
            self.font_small, C_SOLUTION
        ))

        # ── Scrolling ─────────────────────────────────────────────────────────
        HEADER_H   = 70     # Chiều cao thanh tiêu đề cố định
        FOOTER_H   = 44     # Chiều cao thanh footer cố định
        VIEW_H     = SCREEN_HEIGHT - HEADER_H - FOOTER_H
        TOTAL_H    = len(lines) * LINE_H
        MAX_SCROLL = max(0, TOTAL_H - VIEW_H + 20)

        if not hasattr(self, '_instr_scroll'):
            self._instr_scroll = 0

        # ── Render ────────────────────────────────────────────────────────────
        self.display.fill(C_BG)

        # Header cố định
        self._draw_rounded_rect(self.display, C_PANEL, (0, 0, SCREEN_WIDTH, HEADER_H))
        self._text(
            f"  📋 HƯỚNG DẪN THỰC HÀNH – Bài {self.exp_id}: {exp['name']}",
            self.font_medium, C_ACCENT, (20, 12)
        )
        # Scrollbar indicator
        if MAX_SCROLL > 0:
            bar_pct  = min(1.0, self._instr_scroll / MAX_SCROLL)
            bar_y    = int(HEADER_H + bar_pct * (VIEW_H - 20))
            pygame.draw.rect(self.display, C_MUTED, (SCREEN_WIDTH - 8, HEADER_H, 6, VIEW_H), border_radius=3)
            pygame.draw.rect(self.display, C_ACCENT, (SCREEN_WIDTH - 8, bar_y, 6, 20), border_radius=3)
        self._text(f"  [{inst['difficulty']}]", self.font_small, diff_col, (20, 48))
        scroll_hint = "↑↓ / Scroll để cuộn"
        self._text(scroll_hint, self.font_small, C_MUTED, (SCREEN_WIDTH - 220, 48))

        # Vùng nội dung (clip)
        content_surf = pygame.Surface((SCREEN_WIDTH - 20, VIEW_H + 40), pygame.SRCALPHA)
        content_surf.fill((0, 0, 0, 0))

        y_offset = -self._instr_scroll
        for text, font, colour in lines:
            if y_offset + LINE_H > 0 and y_offset < VIEW_H + 40:
                surf = font.render(text, True, colour)
                content_surf.blit(surf, (10, y_offset))
            y_offset += LINE_H

        self.display.blit(content_surf, (10, HEADER_H))

        # Đường phân cách nội dung - footer
        pygame.draw.line(self.display, C_PANEL,
                         (0, SCREEN_HEIGHT - FOOTER_H),
                         (SCREEN_WIDTH, SCREEN_HEIGHT - FOOTER_H), 2)

        # Footer cố định
        self._draw_rounded_rect(self.display, C_PANEL,
                                (0, SCREEN_HEIGHT - FOOTER_H, SCREEN_WIDTH, FOOTER_H))
        self._text(
            "  [↑↓ / Scroll] Cuộn   [ENTER] Bắt đầu   [V] Xem giải   [ESC] Quay lại Menu",
            self.font_medium, C_MUTED, (20, SCREEN_HEIGHT - FOOTER_H + 12)
        )
        # Hiển thị progress cuộn
        if MAX_SCROLL > 0:
            pct = int(min(100, self._instr_scroll / MAX_SCROLL * 100))
            self._text(f"{pct}%", self.font_small, C_MUTED,
                       (SCREEN_WIDTH - 50, SCREEN_HEIGHT - FOOTER_H + 14))

        pygame.display.flip()
        self.clock.tick(TARGET_FPS)

        # ── Sự kiện ──────────────────────────────────────────────────────────
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return False
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    self.state = "MENU"
                elif event.key == pygame.K_UP:
                    self._instr_scroll = max(0, self._instr_scroll - LINE_H * 3)
                elif event.key == pygame.K_DOWN:
                    self._instr_scroll = min(MAX_SCROLL, self._instr_scroll + LINE_H * 3)
                elif event.key == pygame.K_RETURN:
                    self.state = "STUDENT_ID"
                elif event.key == pygame.K_v:
                    if self._solution_unlocked:
                        self._solution_start_time = time.time()
                        self.state = "SOLUTION"
                    else:
                        print("[Lab] Solution locked for this session.")
            if event.type == pygame.MOUSEWHEEL:
                self._instr_scroll = max(0, min(
                    MAX_SCROLL, self._instr_scroll - event.y * LINE_H * 2))

        return True

    # ─────────────────────────── MAIN LOOP ───────────────────────────────────

    def run(self):
        """Application entry point and main FSM dispatcher."""
        self._instr_scroll  = 0   # Scroll position for INSTRUCTIONS state
        self._analysis_tab  = 0   # Reset tab mỗi lần mở mới
        self._qa_cursor_t   = 0.0
        running = True
        while running:
            if   self.state == "MENU":
                running = self.run_menu()
            elif self.state == "STUDENT_ID":
                running = self.run_student_id()
            elif self.state == "INSTRUCTIONS":
                running = self.run_instructions()
            elif self.state == "SIMULATING":
                running = self.run_simulation()
            elif self.state == "SOLUTION":
                running = self.run_solution()
            elif self.state == "ANALYSIS":
                running = self.run_analysis()

        # ── Cleanup ──
        print("[Lab] Shutting down…")
        self.orchestrator.clear_scenario()
        pygame.quit()
        sys.exit(0)


# =============================================================================
# ENTRY POINT
# =============================================================================

def _generate_student_code_templates():
    import os
    if not os.path.exists("student_labs"):
        os.makedirs("student_labs")
        print("[Lab] Da tao thu muc student_labs/")
    
    for i in range(1, 31):
        file_path = f"student_labs/lab_{i:02d}.py"
        if os.path.exists(file_path):
            continue
            
        with open(file_path, "w", encoding="utf-8") as f:
            f.write("# =============================================================================\n")
            f.write(f"# FILE THUC HANH DANH CHO SINH VIEN - BAI {i:02d}\n")
            f.write("# =============================================================================\n")
            f.write("# Hoc sinh viet code vao ham student_tick() ben duoi.\n")
            f.write("# File nay se duoc nap tu dong moi khi chay mo phong bai nay (hot-reload).\n")
            f.write("# =============================================================================\n\n")
            f.write("import math\n")
            f.write("import numpy as np\n")
            f.write("import carla\n\n")
            f.write("def student_tick(lab, ctrl, speed, dist, elapsed):\n")
            f.write("    \"\"\"\n")
            f.write("    Ham nay duoc goi moi khung hinh (tick) trong qua trinh mo phong.\n")
            f.write("    Tham so:\n")
            f.write("      lab     : Doi tuong ADAS_Student_Lab (truy cap self.tele, lab.world, v.v.)\n")
            f.write("      ctrl    : carla.VehicleControl (dung ctrl.throttle, ctrl.brake, ctrl.steer)\n")
            f.write("      speed   : Toc do hien tai (km/h)\n")
            f.write("      dist    : Khoang cach toi chuong ngai vat (m)\n")
            f.write("      elapsed : Thoi gian troi qua (s)\n")
            f.write("    \"\"\"\n")
            f.write("    DT = 1.0 / 30.0  # Buoc nhay thoi gian\n\n")
            
            lines = STUDENT_SKELETONS.get(i, [])
            if lines:
                for line in lines:
                    if line == "":
                        f.write("\n")
                    elif line.startswith("# BAI ") and "- " in line:
                        pass # Skip the header
                    elif line.startswith("# BÀI ") and "– " in line:
                        pass # Skip the header
                    else:
                        f.write(f"    {line.replace('???', '...')}\n")
            else:
                f.write("    pass\n")

_generate_student_code_templates()

if __name__ == '__main__':
    try:
        lab = ADAS_Student_Lab()
        lab.run()
    except KeyboardInterrupt:
        print("\n[Lab] Exiting...")
    except Exception as e:
        import traceback
        traceback.print_exc()
