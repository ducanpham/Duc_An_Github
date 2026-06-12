# =============================================================================
# FILE THUC HANH DANH CHO SINH VIEN - BAI 13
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


    # BUOC 1. FOLLOW: bám xe chậm phía trước bằng ACC.
    # BUOC 2. CHECK_CLEAR: kiểm tra 200 m làn ngược chiều.
    # BUOC 3. CHANGE_LEFT: steer = -0.3 để chuyển làn trái (vượt).
    # BUOC 4. PASS: tăng tốc qua mặt xe chậm.
    # BUOC 5. CHANGE_RIGHT: steer = 0.3 để về làn phải, đo time_in_opposite_lane.

    # TODO: Dien code trien khai theo huong dan tren
    # Tham khao tieu chi cham diem de biet telemetry can ghi:
    # self.tele['time_in_opposite_lane_s'] = ...   # Nguong: < 8.0, 100 diem
