# =============================================================================
# FILE THUC HANH DANH CHO SINH VIEN - BAI 05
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

    # TODO: Lấy đèn giao thông hiện tại
    tl = ego.get_traffic_light()

    if tl is not None:
        # TODO: Kiểm tra trạng thái đèn
        if tl.get_state() == carla.TrafficLightState.Red:
            ctrl.throttle = 0.0
            ctrl.brake    = ...
        else:
            ctrl.brake    = 0.0
            # TODO: Điều khiển tốc độ bình thường
            if speed < ...:
                ctrl.throttle = ...

    # TODO: Kiểm tra vi phạm đèn đỏ
    # Gợi ý: Nếu tl.get_state() == Red VÀ speed > 5 km/h
    #        thì red_light_violation = True
