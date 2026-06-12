# =============================================================================
# FILE THUC HANH DANH CHO SINH VIEN - BAI 16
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


    # BUOC 1. Lọc: cones = [a for a in actors if 'cone' in a.type_id].
    # BUOC 2. Tính vector repulsive từ các cọc trong bán kính 10 m.
    # BUOC 3. Cộng tổng các force và tính góc lái bù.
    # BUOC 4. Đếm cones_hit qua collision sensor.
    # BUOC 5. Điều chỉnh tốc độ: giảm khi nhiều cọc xung quanh.

    # TODO: Dien code trien khai theo huong dan tren
    # Tham khao tieu chi cham diem de biet telemetry can ghi:
    # self.tele['cones_hit'] = ...   # Nguong: == 0, 100 diem
