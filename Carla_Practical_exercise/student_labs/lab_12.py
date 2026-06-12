# =============================================================================
# FILE THUC HANH DANH CHO SINH VIEN - BAI 12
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


    # BUOC 1. Xác định danh sách xe ngược chiều (oncoming vehicles).
    # BUOC 2. Tính TTC cho xe ngược chiều gần nhất.
    # BUOC 3. Nếu TTC > 5.0 giây: thực hiện rẽ trái.
    # BUOC 4. Nếu không: phanh và chờ (tăng wait_time_before_turn_s).
    # BUOC 5. Đảm bảo wait_time_before_turn_s > 2.0 trước khi rẽ.

    # TODO: Dien code trien khai theo huong dan tren
    # Tham khao tieu chi cham diem de biet telemetry can ghi:
    # self.tele['wait_time_before_turn_s'] = ...   # Nguong: > 2.0, 100 diem
