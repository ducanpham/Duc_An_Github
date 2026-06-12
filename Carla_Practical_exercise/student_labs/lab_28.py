# =============================================================================
# FILE THUC HANH DANH CHO SINH VIEN - BAI 28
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


    # BUOC 1. Spawn sensor.lidar.ray_cast (32 channels, 50m range).
    # BUOC 2. Callback: pts = np.frombuffer(...).reshape(-1, 4).
    # BUOC 3. Lọc mặt đất: xyz = pts[pts[:,2] > -1.5, :3].
    # BUOC 4. Clustering bằng KDTree radius search (r = 1.0 m).
    # BUOC 5. Tính bounding box cho mỗi cluster (min/max xyz).

    # TODO: Dien code trien khai theo huong dan tren
    # Tham khao tieu chi cham diem de biet telemetry can ghi:
    # self.tele['bounding_box_accuracy_pct'] = ...   # Nguong: > 80.0, 100 diem
