# =============================================================================
# FILE THUC HANH DANH CHO SINH VIEN - BAI 06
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

    # Chạy mỗi tick trong _tick_experiment() khi eid == 6
    actors = self.world.get_actors().filter('vehicle.*')
    ego_tf = ego.get_transform()
    ego_fwd = ego_tf.get_forward_vector()

    blind_spot_occupied = False
    for a in actors:
        if a.id == ego.id: continue
        # TODO: Tính vector tương đối trong hệ toạ độ cục bộ ego
        rel = a.get_location() - ego.get_location()
        rel_x = rel.x * ego_fwd.x + rel.y * ego_fwd.y   # Dọc
        rel_y = rel.x * ego_fwd.y - rel.y * ego_fwd.x   # Ngang

        # TODO: Điền điều kiện vùng mù
        if ... < rel_x < ... and abs(rel_y) < ...:
            blind_spot_occupied = True

    # TODO: Nếu vùng mù bị chiếm và có ý định lái sang
    steer_intent = ctrl.steer
    if blind_spot_occupied and abs(steer_intent) > 0.1:
        ctrl.steer = 0.0
        lab.tele['unsafe_steering_overrides'] += 1
