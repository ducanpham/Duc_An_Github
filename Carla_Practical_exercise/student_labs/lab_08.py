# =============================================================================
# FILE THUC HANH DANH CHO SINH VIEN - BAI 08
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

    fog = 100.0  # fog_density hiện tại

    # TODO: Tính confidence của từng sensor
    cam_conf   = max(0.0, 1.0 - fog / 100.0)
    lidar_conf = ...   # LiDAR ít bị ảnh hưởng bởi sương mù

    # Khoảng cách từ camera (giả lập) và LiDAR
    d_cam   = dist   # Dùng ground truth làm mockup camera
    d_lidar = dist   # Lấy từ LiDAR sensor

    # TODO: Tính khoảng cách fused theo trọng số
    fused_dist = (d_cam * ... + d_lidar * ...) / (... + ...)

    # TODO: Kích hoạt AEB nếu fused_dist < ngưỡng an toàn
    SAFE_DIST = ...
    if fused_dist < SAFE_DIST:
        ctrl.throttle = 0.0
        ctrl.brake    = ...
