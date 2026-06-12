# =============================================================================
# FILE THUC HANH DANH CHO SINH VIEN - BAI 25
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


    # BUOC 1. Spawn sensor.camera.semantic_segmentation.
    # BUOC 2. Callback: đọc raw_data, reshape (-1, 4), lấy cột index 2 (tag).
    # BUOC 3. Tạo road_mask = (tags == 7).reshape(H, W).
    # BUOC 4. Tính road_ratio = road_mask.mean().
    # BUOC 5. Nếu road_ratio < 0.05: tăng off_road_duration_s.

    # TODO: Dien code trien khai theo huong dan tren
    # Tham khao tieu chi cham diem de biet telemetry can ghi:
    # self.tele['off_road_duration_s'] = ...   # Nguong: <= 0.0, 100 diem
