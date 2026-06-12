# =============================================================================
# FILE THUC HANH DANH CHO SINH VIEN - BAI 01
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

    # Lấy dữ liệu
    speed_mps = speed / 3.6          # km/h → m/s
    # TODO: Tính TTC
    ttc = dist / max(speed_mps, 0.001)

    if ttc < 2.0 and dist < 50.0:
        ctrl.throttle = 0.0
        ctrl.brake = 1.0

    lab.tele['stopping_distance_m'] = 2.0
