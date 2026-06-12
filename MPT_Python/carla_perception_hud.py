import carla
import pygame
import numpy as np
import queue
import math
import sys

# Import thư viện Perception Model đã viết
from MotionCueingEvaluator import HumanPerceptionModel
from WashoutFilters import ClassicalWashoutFilter

class CarlaPerceptionHUD:
    """
    Tích hợp giả lập CARLA và HumanPerceptionModel hiển thị qua giao diện PyGame (HUD).
    Cung cấp vòng lặp đồng bộ, trích xuất dữ liệu IMU, phân tích nhận thức và trực quan hóa.
    """
    def __init__(self):
        # 1. Khởi tạo PyGame
        pygame.init()
        self.width = 1280
        self.height = 720
        self.display = pygame.display.set_mode((self.width, self.height), pygame.HWSURFACE | pygame.DOUBLEBUF)
        pygame.display.set_caption("CARLA Perception HUD")
        self.font = pygame.font.SysFont("Arial", 20, bold=True)
        self.clock = pygame.time.Clock()
        # Khởi tạo Joystick cho G29
        pygame.joystick.init()
        self.joystick = None
        if pygame.joystick.get_count() > 0:
            self.joystick = pygame.joystick.Joystick(0)
            self.joystick.init()
            print(f"Đã kết nối Vô lăng: {self.joystick.get_name()}")
            
        # Load Joystick Config
        self.joy_config = None
        try:
            import json
            import os
            if os.path.exists("joystick_config.json"):
                with open("joystick_config.json", "r") as f:
                    self.joy_config = json.load(f)
                print("Đã nạp cấu hình Vô lăng từ joystick_config.json")
            else:
                print("Không tìm thấy joystick_config.json. Sử dụng cấu hình mặc định.")
        except Exception as e:
            print(f"Lỗi đọc joystick_config.json: {e}")

        # 2. Kết nối CARLA
        self.client = carla.Client('localhost', 2000)
        self.client.set_timeout(5.0)
        self.world = self.client.get_world()
        
        self.vehicle = None
        self.camera = None
        self.imu = None
        
        # Hàng đợi đồng bộ dữ liệu
        self.image_queue = queue.Queue()
        self.latest_imu = None
        
        # 3. Khởi tạo Human Perception Model & Washout Filter
        self.dt = 1.0 / 30.0  # Chạy cố định ở 30 FPS
        self.hpm = HumanPerceptionModel(dt=self.dt, tau_va_mode='medium')
        self.cwa = ClassicalWashoutFilter(dt=self.dt)
        self.use_washout = False
        
        # Buffer dữ liệu để giữ lại tính liên tục (State) của các bộ lọc lfilter 
        self.buffer_size = 15
        self.v_buffer = np.zeros((self.buffer_size, 3))
        self.w_buffer = np.zeros((self.buffer_size, 3))
        self.f_buffer = np.zeros((self.buffer_size, 3))
        self.f_buffer[:, 2] = -9.81  # Trọng lực quy ước âm (a_z = f_z + 9.81)
        self.dw_buffer = np.zeros((self.buffer_size, 3))
        
        # Điều khiển xe
        self.control = carla.VehicleControl()

    def setup_world(self):
        """Khởi tạo xe và các Sensor trong môi trường CARLA."""
        # Chuyển map sang Town04 nếu chưa phải
        if not self.world.get_map().name.endswith('Town04'):
            self.client.load_world('Town04')
            self.world = self.client.get_world()
            
        blueprint_library = self.world.get_blueprint_library()
        
        # Lựa chọn xe (Ưu tiên Tesla Model 3)
        vehicle_bp = blueprint_library.filter('vehicle.tesla.model3')[0]
        spawn_points = self.world.get_map().get_spawn_points()
        
        # Chọn điểm spawn số 9 và hạ thấp độ cao rơi (Z)
        spawn_point = spawn_points[9]
        spawn_point.location.z = 0.5  # Hạ thấp để không bị nảy lệch xe
        
        self.vehicle = self.world.spawn_actor(vehicle_bp, spawn_point)
        
        # Vị trí mắt người lái (CARLA dùng Left-handed: X: Tiến, Y: Phải, Z: Lên)
        driver_transform = carla.Transform(carla.Location(x=0.4, y=0.0, z=1.2))
        
        # Gắn Camera RGB
        camera_bp = blueprint_library.find('sensor.camera.rgb')
        camera_bp.set_attribute('image_size_x', str(self.width))
        camera_bp.set_attribute('image_size_y', str(self.height))
        camera_bp.set_attribute('fov', '90')
        self.camera = self.world.spawn_actor(camera_bp, driver_transform, attach_to=self.vehicle)
        self.camera.listen(self.image_queue.put)
        
        # Gắn IMU tại cùng vị trí để lấy Gia tốc dài & Vận tốc góc
        imu_bp = blueprint_library.find('sensor.other.imu')
        self.imu = self.world.spawn_actor(imu_bp, driver_transform, attach_to=self.vehicle)
        self.imu.listen(self.imu_callback)

    def imu_callback(self, imu_msg):
        """Callback lưu trữ IMU data mới nhất."""
        # CARLA Accelerometer đo gia tốc tổng hợp (bao gồm cả Vector trọng lực hướng lên: Z = 9.81)
        # Để khớp với quy ước f_V = -9.81 ở trạng thái nghỉ, ta đảo ngược trục Z.
        f_V = np.array([imu_msg.accelerometer.x, imu_msg.accelerometer.y, -imu_msg.accelerometer.z])
        # Gyroscope rad/s
        w_V = np.array([imu_msg.gyroscope.x, imu_msg.gyroscope.y, imu_msg.gyroscope.z])
        
        self.latest_imu = (f_V, w_V)

    def process_input(self):
        """Đọc bàn phím, Vô lăng G29 và điều khiển xe."""
        # Xử lý Event thay vì pump để bắt nút bấm chính xác hơn
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return False
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    return False
                if event.key == pygame.K_c:
                    self.use_washout = not self.use_washout
                if event.key == pygame.K_r:
                    self.control.reverse = not self.control.reverse
            elif event.type == pygame.JOYBUTTONDOWN:
                if self.joystick is not None:
                    btn_cwa = self.joy_config["buttons"]["toggle_cwa"] if self.joy_config else 0
                    btn_rev = self.joy_config["buttons"]["toggle_reverse"] if self.joy_config else 4
                    
                    if event.button == btn_cwa:
                        self.use_washout = not self.use_washout
                    if event.button == btn_rev:
                        self.control.reverse = not self.control.reverse
        
        # Nếu có Vô lăng G29 thì ưu tiên đọc trục
        if self.joystick is not None:
            if self.joy_config:
                c_steer = self.joy_config["axes"]["steer"]
                c_thr = self.joy_config["axes"]["throttle"]
                c_brk = self.joy_config["axes"]["brake"]
                
                raw_steer = self.joystick.get_axis(c_steer["axis"])
                raw_thr = self.joystick.get_axis(c_thr["axis"])
                raw_brk = self.joystick.get_axis(c_brk["axis"])
                
                # Normalize Steer: [-1, 1]
                s_min, s_max = c_steer["min"], c_steer["max"]
                steer = 2.0 * (raw_steer - s_min) / (s_max - s_min) - 1.0 if s_max != s_min else raw_steer
                steer = max(-1.0, min(1.0, steer))
                
                # Apply Tanh Curve
                tanh_k = c_steer.get("tanh_k", 1.5)
                if tanh_k > 0.01:
                    steer = math.tanh(tanh_k * steer) / math.tanh(tanh_k)
                    
                # Normalize Pedals: [0, 1]
                t_idle, t_full = c_thr["idle"], c_thr["full"]
                throttle_val = (raw_thr - t_idle) / (t_full - t_idle) if t_full != t_idle else 0.0
                throttle_val = max(0.0, min(1.0, throttle_val))
                
                b_idle, b_full = c_brk["idle"], c_brk["full"]
                brake_val = (raw_brk - b_idle) / (b_full - b_idle) if b_full != b_idle else 0.0
                brake_val = max(0.0, min(1.0, brake_val))
                
            else:
                # Default hardcode (Fallback)
                raw_steer = self.joystick.get_axis(0)
                steer = math.tanh(1.5 * raw_steer) / math.tanh(1.5)
                throttle_val = (1.0 - self.joystick.get_axis(1)) / 2.0
                brake_val = (1.0 - self.joystick.get_axis(2)) / 2.0
            
            # Khử nhiễu (Deadzone nhẹ)
            if throttle_val < 0.05: throttle_val = 0.0
            if brake_val < 0.05: brake_val = 0.0
            if abs(steer) < 0.02: steer = 0.0
            
            self.control.steer = steer
            self.control.throttle = throttle_val
            self.control.brake = brake_val
        else:
            # Fallback dùng Bàn phím
            keys = pygame.key.get_pressed()
            self.control.throttle = 1.0 if keys[pygame.K_w] else 0.0
            self.control.steer = -0.7 if keys[pygame.K_a] else (0.7 if keys[pygame.K_d] else 0.0)
            self.control.brake = 1.0 if keys[pygame.K_s] or keys[pygame.K_SPACE] else 0.0
        
        self.vehicle.apply_control(self.control)
        return True

    def draw_hud(self, surface, f_ideal, f_perc, v_V, v_perc):
        """Trực quan hóa Dữ liệu (Bảng điều khiển HUD)."""
        # --- 1. La Bàn Véc-tơ Lực (Góc dưới trái) ---
        center_x, center_y = 150, self.height - 150
        radius = 100
        
        # Vẽ nền la bàn
        pygame.draw.circle(surface, (30, 30, 30, 180), (center_x, center_y), radius)
        pygame.draw.circle(surface, (200, 200, 200), (center_x, center_y), radius, 2)
        pygame.draw.line(surface, (100, 100, 100), (center_x - radius, center_y), (center_x + radius, center_y), 1)
        pygame.draw.line(surface, (100, 100, 100), (center_x, center_y - radius), (center_x, center_y + radius), 1)
        
        scale = 10.0 # 1 m/s2 = 10 pixels
        
        def draw_arrow(color, f_x, f_y):
            # Tọa độ: X xe (Tiến) -> Y Pygame (Lên, tức là trừ Y), Y xe (Phải) -> X Pygame (Phải)
            end_x = center_x + int(f_y * scale)
            end_y = center_y - int(f_x * scale)
            
            # Cắt gọn trong phạm vi vòng tròn nếu lực quá lớn
            dx, dy = end_x - center_x, end_y - center_y
            dist = math.hypot(dx, dy)
            if dist > radius:
                dx, dy = (dx / dist) * radius, (dy / dist) * radius
                end_x, end_y = center_x + int(dx), center_y + int(dy)
                
            pygame.draw.line(surface, color, (center_x, center_y), (end_x, end_y), 4)
            pygame.draw.circle(surface, color, (end_x, end_y), 6)

        # Mũi tên XANH LÁ: Lực thực tế từ IMU
        draw_arrow((50, 255, 50), f_ideal[0], f_ideal[1])
        # Mũi tên ĐỎ: Lực cảm nhận (Perceived)
        draw_arrow((255, 50, 50), f_perc[0], f_perc[1])
        
        # Nhãn
        txt_ideal = self.font.render("GREEN: Actual Force", True, (50, 255, 50))
        txt_perc = self.font.render("RED: Perceived Force", True, (255, 50, 50))
        surface.blit(txt_ideal, (center_x - radius, center_y + radius + 10))
        surface.blit(txt_perc, (center_x - radius, center_y + radius + 35))
        
        # --- 2. Bảng Thông Số Telemetry (Góc trên phải) ---
        panel_rect = pygame.Rect(self.width - 320, 20, 300, 180)
        pygame.draw.rect(surface, (30, 30, 30, 180), panel_rect)
        pygame.draw.rect(surface, (200, 200, 200), panel_rect, 2)
        
        v_ideal_mag = math.hypot(v_V[0], v_V[1])
        v_perc_mag = math.hypot(v_perc[0], v_perc[1])
        
        tanh_k = 1.5
        if hasattr(self, 'joy_config') and self.joy_config:
            tanh_k = self.joy_config["axes"]["steer"].get("tanh_k", 1.5)
        
        texts = [
            f"TELEMETRY DATA",
            f"Veh Speed: {v_ideal_mag * 3.6:5.1f} km/h",
            f"Perc Speed: {v_perc_mag * 3.6:5.1f} km/h",
            f"Washout CWA Mode: {'ON' if self.use_washout else 'OFF'}",
            f"Steer Eq: y=tanh({tanh_k:.1f}*x)/tanh({tanh_k:.1f})",
            f"Real F_x (Surge): {f_ideal[0]:5.2f} m/s²",
            f"Perc F_x (Surge): {f_perc[0]:5.2f} m/s²",
            f"Real F_y (Sway) : {f_ideal[1]:5.2f} m/s²"
        ]
        
        for i, text in enumerate(texts):
            color = (255, 255, 255) if i > 0 else (255, 200, 0)
            txt_surf = self.font.render(text, True, color)
            surface.blit(txt_surf, (self.width - 300, 30 + i * 22))

    def run(self):
        """Vòng lặp chính."""
        try:
            self.setup_world()
            print("Đã thiết lập CARLA thành công. Dùng W,A,S,D để lái. Bấm C để bật/tắt Washout Filter.")
            
            while True:
                self.clock.tick_busy_loop(30) # Fix 30 FPS
                
                # Input
                if not self.process_input():
                    break
                    
                # Xả hàng đợi (Drain Queue) để lấy hình ảnh mới nhất, tránh lag dồn tích
                image_msg = None
                while True:
                    try:
                        image_msg = self.image_queue.get_nowait()
                    except queue.Empty:
                        break
                        
                if image_msg is not None:
                    # Convert CARLA raw data sang PyGame Surface
                    array = np.frombuffer(image_msg.raw_data, dtype=np.dtype("uint8"))
                    array = np.reshape(array, (image_msg.height, image_msg.width, 4))
                    array = array[:, :, :3]
                    array = array[:, :, ::-1] # BGR to RGB
                    surface = pygame.surfarray.make_surface(array.swapaxes(0, 1))
                    self.display.blit(surface, (0, 0))
                
                # Nhận dữ liệu động học (Kinematics)
                v_V = np.array([0.0, 0.0, 0.0])
                if self.vehicle is not None:
                    v_msg = self.vehicle.get_velocity()
                    v_V = np.array([v_msg.x, v_msg.y, v_msg.z])
                
                f_V = np.array([0.0, 0.0, -9.81])
                w_V = np.array([0.0, 0.0, 0.0])
                
                if self.latest_imu is not None:
                    f_V, w_V = self.latest_imu
                
                # Chạy qua CWA (nếu bật) để tạo tín hiệu Bệ giá
                if self.use_washout:
                    f_plat_1, w_plat_1 = self.cwa.process(np.expand_dims(f_V, axis=0), np.expand_dims(w_V, axis=0))
                    f_plat = f_plat_1[0]
                    w_plat = w_plat_1[0]
                else:
                    f_plat = f_V.copy()
                    w_plat = w_V.copy()
                
                # Đẩy vào Buffer tín hiệu Bệ giá (hoặc tín hiệu xe gốc nếu tắt CWA)
                self.v_buffer = np.roll(self.v_buffer, -1, axis=0)
                self.v_buffer[-1] = v_V
                
                self.w_buffer = np.roll(self.w_buffer, -1, axis=0)
                self.w_buffer[-1] = w_plat
                
                self.f_buffer = np.roll(self.f_buffer, -1, axis=0)
                self.f_buffer[-1] = f_plat
                
                # Tính đạo hàm gia tốc góc (dw_V) bằng vi phân
                dw_V = (self.w_buffer[-1] - self.w_buffer[-2]) / self.dt
                self.dw_buffer = np.roll(self.dw_buffer, -1, axis=0)
                self.dw_buffer[-1] = dw_V
                
                # Cập nhật Human Perception Model
                # Vì các cảm biến đã được gắn thẳng vào mắt người lái, ta có thể Bypass Transform
                v_perc_buf, w_perc_buf, f_perc_buf = self.hpm.process(
                    self.v_buffer, self.w_buffer, self.f_buffer, self.dw_buffer,
                    p_V=np.array([0.0, 0.0, 0.0]), 
                    apply_transform=False, 
                    enable_visual=True
                )
                
                v_perc = v_perc_buf[-1]
                f_perc = f_perc_buf[-1]
                
                # Vẽ HUD đè lên hình ảnh Camera
                self.draw_hud(self.display, f_V, f_perc, v_V, v_perc)
                pygame.display.flip()

        finally:
            print("Đang dọn dẹp môi trường CARLA (Hủy Sensor & Vehicle)...")
            if self.camera is not None:
                self.camera.destroy()
            if self.imu is not None:
                self.imu.destroy()
            if self.vehicle is not None:
                self.vehicle.destroy()
            pygame.quit()

if __name__ == '__main__':
    try:
        hud = CarlaPerceptionHUD()
        hud.run()
    except Exception as e:
        print(f"Lỗi kết nối CARLA: {e}")
        print("Vui lòng đảm bảo CARLA server (CarlaUE4.exe/sh) đang chạy ở cổng 2000.")
