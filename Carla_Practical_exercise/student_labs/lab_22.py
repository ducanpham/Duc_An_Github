# =============================================================================
# FILE THUC HANH DANH CHO SINH VIEN - BAI 22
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


    # BUOC 1. Spawn sensor: bp = bp_lib.find('sensor.other.lane_invasion').
    # BUOC 2. Gắn sensor: ldw = world.spawn_actor(bp, Transform(), attach_to=ego).
    # BUOC 3. Đăng ký callback: ldw.listen(on_lane_invasion).
    # BUOC 4. Trong callback: lọc marking.type != Broken và != NONE.
    # BUOC 5. Đếm lane_invasions_count và kích hoạt haptic_active = True.

    # TODO: Dien code trien khai theo huong dan tren
    # Tham khao tieu chi cham diem de biet telemetry can ghi:
    # self.tele['lane_invasions_count'] = ...   # Nguong: == 0, 100 diem
