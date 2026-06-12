# =============================================================================
# FILE THUC HANH DANH CHO SINH VIEN - BAI 15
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


    # BUOC 1. Thu thập dữ liệu chuyên gia bằng cách lái thủ công và ghi log.
    # BUOC 2. Huấn luyện model ngoài CARLA (Keras/PyTorch).
    # BUOC 3. Export model sang ONNX hoặc lưu trọng số NumPy.
    # BUOC 4. Load model và inference mỗi tick với camera frame.
    # BUOC 5. Đếm manual_takeovers khi sinh viên can thiệp bàn phím.

    # TODO: Dien code trien khai theo huong dan tren
    # Tham khao tieu chi cham diem de biet telemetry can ghi:
    # self.tele['manual_takeovers'] = ...   # Nguong: == 0, 100 diem
