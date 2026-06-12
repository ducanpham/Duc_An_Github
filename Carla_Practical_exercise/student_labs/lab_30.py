# =============================================================================
# FILE THUC HANH DANH CHO SINH VIEN - BAI 30
# =============================================================================
# Hoc sinh viet code vao ham student_tick() ben duoi.
# File nay se duoc nap tu dong moi khi chay mo phong bai nay (hot-reload).
# =============================================================================

import math
import numpy as np
import carla

def student_tick(lab, ctrl, speed, dist, elapsed):
    """
    Ham nay duoc goi moi khung hinh (tick) trong qua trinh mo phong.
    Tham so:
      lab     : Doi tuong ADAS_Student_Lab (truy cap self.tele, lab.world, v.v.)
      ctrl    : carla.VehicleControl (dung ctrl.throttle, ctrl.brake, ctrl.steer)
      speed   : Toc do hien tai (km/h)
      dist    : Khoang cach toi chuong ngai vat (m)
      elapsed : Thoi gian troi qua (s)
    """
    DT = 1.0 / 30.0  # Buoc nhay thoi gian


    # BUOC 1. Spawn sensor.other.radar (fov=35°, range=50m).
    # BUOC 2. Callback: duyệt qua từng det trong radar_data.
    # BUOC 3. Lọc: 60° < |degrees(det.azimuth)| < 120°.
    # BUOC 4. Nếu det.velocity < -2.0 m/s: kích hoạt blind spot alert.
    # BUOC 5. Tính relative_velocity_error so với ground truth (get_velocity()).

    # TODO: Dien code trien khai theo huong dan tren
    # Tham khao tieu chi cham diem de biet telemetry can ghi:
    # self.tele['relative_velocity_error_pct'] = ...   # Nguong: < 5.0, 100 diem
