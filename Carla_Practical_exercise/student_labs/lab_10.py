# =============================================================================
# FILE THUC HANH DANH CHO SINH VIEN - BAI 10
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

    import time as _time
    t0 = _time.perf_counter()

    with self._sensor_lock:
        pts = self._sensor_data.get('lidar')

    if pts is not None:
        # TODO: Định nghĩa lưới (kích thước, độ phân giải)
        GRID_N    = ...   # Số ô mỗi chiều (ví dụ: 100)
        CELL_SIZE = ...   # Kích thước ô (mét, ví dụ: 0.5)
        grid = np.zeros((GRID_N, GRID_N), dtype=np.float32)

        # TODO: Lọc điểm mặt đất
        xyz = pts[pts[:, 2] > ..., :3]

        # TODO: Chuyển sang chỉ số ô lưới (vectorized)
        ix = np.clip((xyz[:,0]/CELL_SIZE + GRID_N//2).astype(int), 0, GRID_N-1)
        iy = np.clip((xyz[:,1]/CELL_SIZE + GRID_N//2).astype(int), 0, GRID_N-1)
        grid[ix, iy] = 1.0

    fps = 1.0 / max(_time.perf_counter() - t0, 1e-9)
    lab.tele['processing_fps'] = fps
