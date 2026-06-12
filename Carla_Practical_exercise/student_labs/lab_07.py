# =============================================================================
# FILE THUC HANH DANH CHO SINH VIEN - BAI 07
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

    import numpy as np

    # TODO: Khởi tạo state vector [x, y, heading, velocity]
    x = np.array([x0, y0, h0, v0])   # Thay bằng giá trị thực
    P = np.eye(4) * ...              # Hiệp phương sai ban đầu
    Q = np.diag([..., ..., ..., ...])  # Nhiễu quá trình
    R = np.diag([..., ...])           # Nhiễu đo lường GPS

    # Mỗi tick — Predict step:
    F = get_jacobian(x, u, dt)   # TODO: Tính ma trận Jacobian
    x = f(x, u, dt)              # TODO: Mô hình động học
    P = F @ P @ F.T + Q

    # Khi GPS available — Update step:
    H = np.array([[1,0,0,0],[0,1,0,0]])
    z = np.array([gps_x, gps_y])
    # TODO: Tính Kalman Gain và cập nhật x, P
    K = ...
    x = x + K @ (z - H @ x)
    P = (np.eye(4) - K @ H) @ P

    # TODO: Ghi RMSE
    gt = ego.get_location()
    lab.tele['position_rmse_m'] = np.sqrt((x[0]-gt.x)**2+(x[1]-gt.y)**2)
