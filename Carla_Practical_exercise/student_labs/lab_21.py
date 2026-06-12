# =============================================================================
# FILE THUC HANH DANH CHO SINH VIEN - BAI 21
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


    # BUOC 1. Định nghĩa điểm đỗ xe bằng carla.Location.
    # BUOC 2. Tạo path waypoints từ ego đến điểm đỗ.
    # BUOC 3. Pure Pursuit: tính look-ahead point và góc lái alpha.
    # BUOC 4. Khi đến gần: chuyển sang Auto Parking FSM (Bài 4).
    # BUOC 5. Ghi total_time và số va chạm (collisions).

    # TODO: Dien code trien khai theo huong dan tren
    # Tham khao tieu chi cham diem de biet telemetry can ghi:
    # self.tele['total_time_s'] = ...   # Nguong: < 60.0, 50 diem
    # self.tele['collisions'] = ...   # Nguong: == 0, 50 diem
