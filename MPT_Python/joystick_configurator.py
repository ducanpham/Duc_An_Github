import pygame
import json
import math
import sys
import os
import numpy as np

class JoystickConfigurator:
    def __init__(self):
        pygame.init()
        pygame.joystick.init()
        
        self.width = 800
        self.height = 600
        self.display = pygame.display.set_mode((self.width, self.height))
        pygame.display.set_caption("Joystick Calibration & Tanh Curve Configurator")
        self.font = pygame.font.SysFont("Arial", 22)
        self.large_font = pygame.font.SysFont("Arial", 30, bold=True)
        self.clock = pygame.time.Clock()
        
        self.joystick = None
        if pygame.joystick.get_count() > 0:
            self.joystick = pygame.joystick.Joystick(0)
            self.joystick.init()
            
        self.state = "INIT"
        self.config = {
            "joystick_name": self.joystick.get_name() if self.joystick else "None",
            "axes": {
                "steer": {"axis": 0, "min": -1.0, "max": 1.0, "tanh_k": 1.5},
                "throttle": {"axis": 1, "idle": 1.0, "full": -1.0},
                "brake": {"axis": 2, "idle": 1.0, "full": -1.0}
            },
            "buttons": {
                "toggle_cwa": 0,
                "toggle_reverse": 4
            }
        }
        
        # State tracking
        self.wait_time = 0
        self.temp_min = 1.0
        self.temp_max = -1.0
        self.detected_axis = None
        self.idle_val = 0
        self.full_val = 0
        self.tanh_k = 1.5
        
    def draw_text(self, text, x, y, color=(255, 255, 255), large=False):
        font = self.large_font if large else self.font
        surface = font.render(text, True, color)
        self.display.blit(surface, (x, y))
        
    def detect_active_axis(self, threshold=0.3):
        if not self.joystick: return None
        for i in range(self.joystick.get_numaxes()):
            if abs(self.joystick.get_axis(i)) > threshold:
                return i
        return None
        
    def draw_tanh_curve(self, rect):
        pygame.draw.rect(self.display, (50, 50, 50), rect)
        pygame.draw.rect(self.display, (200, 200, 200), rect, 2)
        
        cx, cy = rect.center
        w, h = rect.width, rect.height
        
        # Vẽ hệ trục tọa độ
        pygame.draw.line(self.display, (100, 100, 100), (rect.left, cy), (rect.right, cy), 1)
        pygame.draw.line(self.display, (100, 100, 100), (cx, rect.top), (cx, rect.bottom), 1)
        
        # Vẽ đường cong tanh
        points = []
        for i in range(w):
            x_norm = (i / w) * 2 - 1.0 # -1 to 1
            if self.tanh_k <= 0.01:
                y_norm = x_norm
            else:
                y_norm = math.tanh(self.tanh_k * x_norm) / math.tanh(self.tanh_k)
            
            x = rect.left + i
            y = cy - int(y_norm * (h/2))
            points.append((x, y))
            
        if len(points) > 1:
            pygame.draw.lines(self.display, (50, 255, 50), False, points, 2)
            
        # Vẽ chấm đỏ đại diện cho vô lăng thực tế
        if "steer" in self.config["axes"] and self.joystick:
            steer_axis = self.config["axes"]["steer"]["axis"]
            if steer_axis < self.joystick.get_numaxes():
                val = self.joystick.get_axis(steer_axis)
                
                # Normalize
                s_min = self.config["axes"]["steer"]["min"]
                s_max = self.config["axes"]["steer"]["max"]
                
                if s_max - s_min != 0:
                    x_norm = 2.0 * (val - s_min) / (s_max - s_min) - 1.0
                else:
                    x_norm = val
                x_norm = np.clip(x_norm, -1.0, 1.0)
                
                if self.tanh_k <= 0.01:
                    y_norm = x_norm
                else:
                    y_norm = math.tanh(self.tanh_k * x_norm) / math.tanh(self.tanh_k)
                    
                px = cx + int(x_norm * (w/2))
                py = cy - int(y_norm * (h/2))
                pygame.draw.circle(self.display, (255, 50, 50), (px, py), 8)
        
    def run(self):
        running = True
        while running:
            self.display.fill((20, 20, 20))
            self.clock.tick(60)
            
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False
                elif event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_ESCAPE:
                        running = False
                    
                    if self.state == "TANH":
                        if event.key == pygame.K_UP or event.key == pygame.K_RIGHT:
                            self.tanh_k = min(5.0, self.tanh_k + 0.1)
                        if event.key == pygame.K_DOWN or event.key == pygame.K_LEFT:
                            self.tanh_k = max(0.01, self.tanh_k - 0.1)
                        if event.key == pygame.K_RETURN:
                            self.config["axes"]["steer"]["tanh_k"] = round(self.tanh_k, 2)
                            self.save_config()
                            self.state = "DONE"
                            
                elif event.type == pygame.JOYBUTTONDOWN:
                    if self.state == "BTN_CWA":
                        self.config["buttons"]["toggle_cwa"] = event.button
                        self.state = "BTN_REV"
                        pygame.time.wait(200)
                    elif self.state == "BTN_REV":
                        self.config["buttons"]["toggle_reverse"] = event.button
                        self.state = "TANH"
                        pygame.time.wait(200)
            
            if not self.joystick:
                self.draw_text("Không tìm thấy tay cầm / vô lăng nào!", 50, 50, (255, 50, 50), True)
                self.draw_text("Vui lòng kết nối và khởi động lại.", 50, 100)
            else:
                if self.state == "INIT":
                    self.draw_text(f"Đã nhận diện: {self.config['joystick_name']}", 50, 50, (50, 255, 50), True)
                    self.draw_text("Nhấn ENTER trên bàn phím để bắt đầu Calibration", 50, 100)
                    keys = pygame.key.get_pressed()
                    if keys[pygame.K_RETURN]:
                        self.state = "STEER"
                        pygame.time.wait(200)
                        
                elif self.state == "STEER":
                    self.draw_text("BƯỚC 1: Xoay vô lăng hết cỡ sang TRÁI và PHẢI nhiều lần", 50, 50, (255, 200, 50), True)
                    
                    active = self.detect_active_axis(0.5)
                    if active is not None:
                        self.detected_axis = active
                        
                    if self.detected_axis is not None:
                        val = self.joystick.get_axis(self.detected_axis)
                        self.temp_min = min(self.temp_min, val)
                        self.temp_max = max(self.temp_max, val)
                        
                        self.draw_text(f"Đang đọc Trục: {self.detected_axis}", 50, 120)
                        self.draw_text(f"Giá trị hiện tại: {val:.3f}", 50, 160)
                        self.draw_text(f"Min: {self.temp_min:.3f} | Max: {self.temp_max:.3f}", 50, 200)
                        self.draw_text("Nhấn ENTER khi hoàn thành", 50, 260, (50, 255, 50))
                        
                    keys = pygame.key.get_pressed()
                    if keys[pygame.K_RETURN] and self.detected_axis is not None:
                        self.config["axes"]["steer"] = {"axis": self.detected_axis, "min": self.temp_min, "max": self.temp_max}
                        self.detected_axis = None
                        self.temp_min = 1.0; self.temp_max = -1.0
                        self.state = "THROTTLE"
                        pygame.time.wait(300)
                        
                elif self.state == "THROTTLE":
                    self.draw_text("BƯỚC 2: Nhả Ga hoàn toàn rồi Đạp Ga lút cán nhiều lần", 50, 50, (255, 200, 50), True)
                    active = self.detect_active_axis(0.5)
                    if active == self.config["axes"]["steer"]["axis"]:
                        active = None
                        
                    if active is not None:
                        self.detected_axis = active
                        
                    if self.detected_axis is not None:
                        val = self.joystick.get_axis(self.detected_axis)
                        self.temp_min = min(self.temp_min, val)
                        self.temp_max = max(self.temp_max, val)
                        
                        self.draw_text(f"Đang đọc Trục: {self.detected_axis}", 50, 120)
                        self.draw_text(f"Giá trị: {val:.3f} (Idle: {self.temp_max:.3f}, Full: {self.temp_min:.3f})", 50, 160)
                        self.draw_text("Nhấn ENTER khi hoàn thành", 50, 260, (50, 255, 50))
                        
                    keys = pygame.key.get_pressed()
                    if keys[pygame.K_RETURN] and self.detected_axis is not None:
                        self.config["axes"]["throttle"] = {"axis": self.detected_axis, "idle": self.temp_max, "full": self.temp_min}
                        self.detected_axis = None
                        self.temp_min = 1.0; self.temp_max = -1.0
                        self.state = "BRAKE"
                        pygame.time.wait(300)
                        
                elif self.state == "BRAKE":
                    self.draw_text("BƯỚC 3: Nhả Phanh hoàn toàn rồi Đạp Phanh lút cán", 50, 50, (255, 200, 50), True)
                    active = self.detect_active_axis(0.5)
                    if active == self.config["axes"]["steer"]["axis"] or active == self.config["axes"]["throttle"]["axis"]:
                        active = None
                        
                    if active is not None:
                        self.detected_axis = active
                        
                    if self.detected_axis is not None:
                        val = self.joystick.get_axis(self.detected_axis)
                        self.temp_min = min(self.temp_min, val)
                        self.temp_max = max(self.temp_max, val)
                        
                        self.draw_text(f"Đang đọc Trục: {self.detected_axis}", 50, 120)
                        self.draw_text(f"Giá trị: {val:.3f} (Idle: {self.temp_max:.3f}, Full: {self.temp_min:.3f})", 50, 160)
                        self.draw_text("Nhấn ENTER khi hoàn thành", 50, 260, (50, 255, 50))
                        
                    keys = pygame.key.get_pressed()
                    if keys[pygame.K_RETURN] and self.detected_axis is not None:
                        self.config["axes"]["brake"] = {"axis": self.detected_axis, "idle": self.temp_max, "full": self.temp_min}
                        self.state = "BTN_CWA"
                        pygame.time.wait(300)
                        
                elif self.state == "BTN_CWA":
                    self.draw_text("BƯỚC 4: Bấm 1 NÚT TRÊN VÔ LĂNG để gán BẬT/TẮT CWA", 50, 50, (255, 200, 50), True)
                    
                elif self.state == "BTN_REV":
                    self.draw_text("BƯỚC 5: Bấm 1 NÚT TRÊN VÔ LĂNG để gán GÀI SỐ LÙI", 50, 50, (255, 200, 50), True)
                    
                elif self.state == "TANH":
                    self.draw_text("BƯỚC 6: Tùy chỉnh Đường cong đánh lái (Tanh Curve)", 50, 50, (255, 200, 50), True)
                    self.draw_text("Dùng phím MŨI TÊN TRÁI/PHẢI để chỉnh độ cong.", 50, 90)
                    self.draw_text(f"Hệ số K hiện tại: {self.tanh_k:.2f}", 50, 130, (50, 255, 255))
                    
                    # Hiển thị phương trình
                    eq_text = f"Phương trình: y = tanh({self.tanh_k:.2f} * x) / tanh({self.tanh_k:.2f})"
                    self.draw_text(eq_text, 50, 170, (200, 200, 200))
                    
                    self.draw_text("Xoay vô lăng để test cảm giác (chấm đỏ). Nhấn ENTER để lưu.", 50, 210)
                    
                    self.draw_tanh_curve(pygame.Rect(200, 260, 400, 280))
                    
                elif self.state == "DONE":
                    self.draw_text("ĐÃ HOÀN TẤT CALIBRATION!", 50, 50, (50, 255, 50), True)
                    self.draw_text("Đã lưu vào joystick_config.json. Bạn có thể đóng công cụ này.", 50, 100)
                    
            pygame.display.flip()
            
        pygame.quit()

    def save_config(self):
        with open("joystick_config.json", 'w') as f:
            json.dump(self.config, f, indent=4)
        print("Đã lưu joystick_config.json")

if __name__ == "__main__":
    app = JoystickConfigurator()
    app.run()
