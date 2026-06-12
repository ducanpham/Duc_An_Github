# =============================================================================
# FILE THUC HANH DANH CHO SINH VIEN - BAI 09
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

    # TODO: Lấy tất cả walkers
    walkers = self.world.get_actors().filter('walker.*')
    ego_loc  = ego.get_location()

    min_ped_dist = 9999.0
    for w in walkers:
        # TODO: Tính khoảng cách đến từng walker
        d = ego_loc.distance(w.get_location())
        min_ped_dist = min(min_ped_dist, d)

    # TODO: Điền ngưỡng khoảng cách kích hoạt PAEB
    if min_ped_dist < ...:
        ctrl.throttle = 0.0
        ctrl.brake    = ...

    # (pedestrian_hit được cập nhật tự động trong _cb_collision)
