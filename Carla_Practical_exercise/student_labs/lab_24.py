# =============================================================================
# FILE THUC HANH DANH CHO SINH VIEN - BAI 24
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


    # BUOC 1. Spawn sensor.camera.depth ở vị trí giống camera RGB.
    # BUOC 2. Callback: decode depth array bằng công thức CARLA.
    # BUOC 3. Chọn ROI trung tâm (cx-10:cx+10, 240:480).
    # BUOC 4. est_dist = np.min(depth_roi) để tìm điểm gần nhất.
    # BUOC 5. Tính depth_estimation_error_pct và kích hoạt AEB nếu < 5 m.

    # TODO: Dien code trien khai theo huong dan tren
    # Tham khao tieu chi cham diem de biet telemetry can ghi:
    # self.tele['collision'] = ...   # Nguong: == False, 50 diem
    # self.tele['depth_estimation_error_pct'] = ...   # Nguong: < 10.0, 50 diem
