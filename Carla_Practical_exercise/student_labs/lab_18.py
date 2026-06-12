# =============================================================================
# FILE THUC HANH DANH CHO SINH VIEN - BAI 18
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


    # BUOC 1. Xác định xe trên làn cao tốc (lọc theo vị trí).
    # BUOC 2. Tính tốc độ trung bình của luồng xe cao tốc.
    # BUOC 3. Điều chỉnh tốc độ ego theo P-controller.
    # BUOC 4. Đo merge_speed_delta = |v_ego - v_highway| tại thời điểm nhập làn.
    # BUOC 5. Chọn khoảng trống an toàn > 3 giây TTC.

    # TODO: Dien code trien khai theo huong dan tren
    # Tham khao tieu chi cham diem de biet telemetry can ghi:
    # self.tele['merge_speed_delta_kmh'] = ...   # Nguong: < 10.0, 100 diem
