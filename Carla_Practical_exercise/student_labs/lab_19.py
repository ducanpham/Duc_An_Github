# =============================================================================
# FILE THUC HANH DANH CHO SINH VIEN - BAI 19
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


    # BUOC 1. Quét actors tìm xe có role_name == 'emergency'.
    # BUOC 2. Khi phát hiện: bắt đầu đếm time_to_pull_over_s.
    # BUOC 3. Lái sang lề phải (steer = 0.5) và phanh nhẹ (brake = 0.6).
    # BUOC 4. Dừng hoàn toàn khi speed < 1 km/h.
    # BUOC 5. Ghi nhận tổng thời gian từ phát hiện đến dừng xe.

    # TODO: Dien code trien khai theo huong dan tren
    # Tham khao tieu chi cham diem de biet telemetry can ghi:
    # self.tele['time_to_pull_over_s'] = ...   # Nguong: < 5.0, 100 diem
