# =============================================================================
# FILE THUC HANH DANH CHO SINH VIEN - BAI 14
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


    # BUOC 1. Giả lập V2V data: đọc speed/accel/headway của xe trước.
    # BUOC 2. Tính e_i và e_{i-1} (sai số khoảng cách hiện tại và xe trước).
    # BUOC 3. Áp dụng bilateral control: u = Kp*(e_i+e_{i-1}) + Kd*(v-v_prev).
    # BUOC 4. Đo variance của khoảng cách theo thời gian.
    # BUOC 5. Kiểm tra string stability: variance < 0.5.

    # TODO: Dien code trien khai theo huong dan tren
    # Tham khao tieu chi cham diem de biet telemetry can ghi:
    # self.tele['string_instability_variance'] = ...   # Nguong: < 0.5, 100 diem
