# =============================================================================
# FILE THUC HANH DANH CHO SINH VIEN - BAI 17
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


    # BUOC 1. Theo dõi velocity vector của từng walker.
    # BUOC 2. Dự đoán vị trí 1 giây tương lai: pos_future = pos + vel.
    # BUOC 3. Kiểm tra pos_future cách path của ego < 2.0 m.
    # BUOC 4. Ghi detection_start khi người bắt đầu di chuyển vào path.
    # BUOC 5. Tính reaction_time = time.time() - detection_start khi phanh.

    # TODO: Dien code trien khai theo huong dan tren
    # Tham khao tieu chi cham diem de biet telemetry can ghi:
    # self.tele['reaction_time_s'] = ...   # Nguong: < 0.8, 100 diem
