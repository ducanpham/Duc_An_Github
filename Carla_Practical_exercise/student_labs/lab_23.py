# =============================================================================
# FILE THUC HANH DANH CHO SINH VIEN - BAI 23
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


    # BUOC 1. Spawn sensor.other.collision và sensor.other.imu.
    # BUOC 2. Callback collision: tính G = sqrt(imp.x²+imp.y²+imp.z²)/9.81.
    # BUOC 3. Lấy toạ độ: gnss = ego.get_location().
    # BUOC 4. Lưu record vào edr_log: {'time', 'g', 'lat', 'lon'}.
    # BUOC 5. Đảm bảo max_g_force_logged_g > 0 sau khi va chạm xảy ra.

    # TODO: Dien code trien khai theo huong dan tren
    # Tham khao tieu chi cham diem de biet telemetry can ghi:
    # self.tele['max_g_force_logged_g'] = ...   # Nguong: > 0, 100 diem
