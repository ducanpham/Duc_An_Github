# =============================================================================
# FILE THUC HANH DANH CHO SINH VIEN - BAI 04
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

    ctrl.reverse = True

    if self.park_state == 'ALIGN':
        # TODO: Lái thẳng đến vị trí song song
        ctrl.steer    = ...
        ctrl.throttle = ...
        if elapsed > ...:   # TODO: Timeout
            self.park_state = 'REVERSE_TURN'

    elif self.park_state == 'REVERSE_TURN':
        # TODO: Lùi + xoay tay lái tối đa
        ctrl.steer    = ...   # -1.0 đến 1.0
        ctrl.throttle = ...
        if elapsed > ...:
            self.park_state = 'STRAIGHTEN'

    elif self.park_state == 'STRAIGHTEN':
        # TODO: Chỉnh thẳng bánh xe
        ctrl.steer    = ...
        ctrl.throttle = ...
        if elapsed > ...:
            ctrl.brake = 1.0
            self.park_state = 'DONE'

    # TODO: Ghi final_heading_error khi DONE
    if self.park_state == 'DONE':
        yaw = ego.get_transform().rotation.yaw
        lab.tele['final_heading_error_deg'] = abs(yaw % 90)
