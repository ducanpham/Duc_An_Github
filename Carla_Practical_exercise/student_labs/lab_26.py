# =============================================================================
# FILE THUC HANH DANH CHO SINH VIEN - BAI 26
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


    # BUOC 1. Spawn sensor.camera.dvs với threshold phù hợp.
    # BUOC 2. Callback: đọc raw_data dạng structured numpy array.
    # BUOC 3. Lọc events trong vùng trung tâm (x ∈ [540, 740]).
    # BUOC 4. Nếu len(centre_events) > 500: kích hoạt FCW alert.
    # BUOC 5. Ghi reaction_time = now - last_clear_time.

    # TODO: Dien code trien khai theo huong dan tren
    # Tham khao tieu chi cham diem de biet telemetry can ghi:
    # self.tele['reaction_time_s'] = ...   # Nguong: < 0.5, 100 diem
