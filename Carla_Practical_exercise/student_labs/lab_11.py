# =============================================================================
# FILE THUC HANH DANH CHO SINH VIEN - BAI 11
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


    # BUOC 1. Tính vector đẩy từ vật cản (F_repulsive).
    # BUOC 2. Tính vector hút về đích (F_attractive).
    # BUOC 3. Tổng hợp lực, chiếu lên góc lái.
    # BUOC 4. Theo dõi thời gian xe ở ngoài làn (lane_departure_duration_s).
    # BUOC 5. Lái về trung tâm làn sau khi qua vật cản.

    # TODO: Dien code trien khai theo huong dan tren
    # Tham khao tieu chi cham diem de biet telemetry can ghi:
    # self.tele['lane_departure_duration_s'] = ...   # Nguong: < 3.0, 100 diem
