# =============================================================================
# FILE THUC HANH DANH CHO SINH VIEN - BAI 20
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


    # BUOC 1. Theo dõi timestamp của frame camera/LiDAR gần nhất.
    # BUOC 2. Nếu gap > 0.5s: đặt camera_fault = True hoặc lidar_fault = True.
    # BUOC 3. Khi fault: giảm TARGET_SPEED về 20 km/h (Limp Mode).
    # BUOC 4. Hiển thị cảnh báo SENSOR FAULT trên HUD.
    # BUOC 5. Ghi speed_during_fault_kmh khi trong chế độ lỗi.

    # TODO: Dien code trien khai theo huong dan tren
    # Tham khao tieu chi cham diem de biet telemetry can ghi:
    # self.tele['speed_during_fault_kmh'] = ...   # Nguong: <= 20.0, 100 diem
