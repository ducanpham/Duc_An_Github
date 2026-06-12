# =============================================================================
# FILE THUC HANH DANH CHO SINH VIEN - BAI 29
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


    # BUOC 1. Spawn sensor.lidar.ray_cast_semantic.
    # BUOC 2. Định nghĩa structured dtype: [x,y,z,cos,idx,tag].
    # BUOC 3. Lọc: filtered = det[(det['tag']!=9) & (det['tag']!=1)].
    # BUOC 4. vehicles = filtered[filtered['tag']==10].
    # BUOC 5. Xác nhận false_positives_from_vegetation == 0.

    # TODO: Dien code trien khai theo huong dan tren
    # Tham khao tieu chi cham diem de biet telemetry can ghi:
    # self.tele['false_positives_from_vegetation'] = ...   # Nguong: == 0, 100 diem
