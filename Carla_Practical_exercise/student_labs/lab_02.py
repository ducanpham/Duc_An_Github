# =============================================================================
# FILE THUC HANH DANH CHO SINH VIEN - BAI 02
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

    TARGET_DIST = 20.0      # mét

    # TODO: Tính sai số
    error = dist - TARGET_DIST

    # TODO: Cập nhật tích phân và vi phân
    lab.acc_integral  += error * DT
    derivative          = (error - lab.acc_prev_err) / max(DT, 1e-6)
    lab.acc_prev_err   = error

    # TODO: Điền hệ số PID của bạn
    Kp, Ki, Kd = ..., ..., ...
    u = Kp*error + Ki*lab.acc_integral + Kd*derivative

    # TODO: Chuyển lệnh PID sang throttle/brake
    if u > 0:
        ctrl.throttle = min(u, ...)   # clip
        ctrl.brake    = 0.0
    else:
        ctrl.throttle = 0.0
        ctrl.brake    = min(-u, ...)  # clip

    # TODO: Ghi overshoot lớn nhất
    overshoot = max(0, TARGET_DIST - dist)
    lab.tele['max_overshoot_distance_m'] = max(
        lab.tele['max_overshoot_distance_m'], overshoot)
