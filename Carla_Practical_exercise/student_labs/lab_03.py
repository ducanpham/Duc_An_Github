# =============================================================================
# FILE THUC HANH DANH CHO SINH VIEN - BAI 03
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

    wp  = world.get_map().get_waypoint(ego.get_location())
    # TODO: Lấy waypoint phía trước
    wp_fwd = wp.next(...)[0]   # Khoảng cách look-ahead (mét)

    # TODO: Tính cross product để lấy tín hiệu lái
    ego_fwd = ego.get_transform().get_forward_vector()
    wp_dir  = wp_fwd.transform.get_forward_vector()
    cross   = ego_fwd.x * wp_dir.y - ego_fwd.y * wp_dir.x

    # TODO: Điền gain và clip steer
    GAIN = ...
    steer = float(np.clip(cross * GAIN, -1.0, 1.0))
    ctrl.steer = steer

    # TODO: Ghi sai số ngang
    lateral_err = abs(ego.get_location().distance(
        wp.transform.location))
    lab.tele['max_lateral_error_m'] = max(
        lab.tele['max_lateral_error_m'], lateral_err)
