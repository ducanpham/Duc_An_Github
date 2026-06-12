# =============================================================================
# FILE THUC HANH DANH CHO SINH VIEN - BAI 27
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


    # BUOC 1. Spawn sensor.camera.optical_flow.
    # BUOC 2. Callback: đọc raw_data dạng float32, reshape (H, W, 2).
    # BUOC 3. Tính gradient: du_dx = np.gradient(u, axis=1).
    # BUOC 4. Divergence = du_dx + dv_dy.
    # BUOC 5. TTC = 1 / max(mean_div, 1e-6); so sánh với ground truth TTC.

    # TODO: Dien code trien khai theo huong dan tren
    # Tham khao tieu chi cham diem de biet telemetry can ghi:
    # self.tele['ttc_calculation_error_s'] = ...   # Nguong: < 0.2, 100 diem
