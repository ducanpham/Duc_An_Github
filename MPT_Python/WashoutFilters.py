import numpy as np
import scipy.signal as signal
from typing import Tuple
import json
import os

class ClassicalWashoutFilter:
    """
    Thuật toán Washout Cổ điển (Classical Washout Algorithm - CWA) cho Bệ giá mô phỏng 6-DOF.
    Ánh xạ gia tốc dài và vận tốc góc của xe xuống không gian giới hạn của bệ giá.
    Sử dụng 3rd order HPF (Tịnh tiến), 2nd order LPF (Tilt Coordination) và 2nd order HPF (Xoay).
    """
    def __init__(self, dt: float, config_file: str = "cwa_config.json"):
        self.dt = dt
        self.g = 9.81
        self.config_file = config_file
        
        self.load_config()
        
        self.filters = {}
        self.zi = {}
        
        self._init_filters()

    def load_config(self):
        if os.path.exists(self.config_file):
            try:
                with open(self.config_file, 'r') as f:
                    config = json.load(f)
                self.scale_t = config.get('scale_t', [1.0, 1.0, 1.0])
                self.wn_t = config.get('wn_t', [0.5, 0.5, 0.5])
                self.wb_t = config.get('wb_t', [0.5, 0.5, 0.5])
                self.zeta_t = config.get('zeta_t', [1.0, 1.0, 1.0])
                
                self.scale_l = config.get('scale_l', [1.0, 1.0])
                self.wn_l = config.get('wn_l', [1.0, 1.0])
                self.zeta_l = config.get('zeta_l', [1.0, 1.0])
                
                self.scale_r = config.get('scale_r', [1.0, 1.0, 1.0])
                self.wn_r = config.get('wn_r', [0.5, 0.5, 0.5])
                self.zeta_r = config.get('zeta_r', [1.0, 1.0, 1.0])
                return
            except Exception as e:
                print(f"Error loading {self.config_file}: {e}. Using defaults.")
        
        # Defaults
        self.scale_t = [1.0, 1.0, 1.0]
        self.wn_t = [0.5, 0.5, 0.5]
        self.wb_t = [0.5, 0.5, 0.5]
        self.zeta_t = [1.0, 1.0, 1.0]
        
        self.scale_l = [1.0, 1.0]
        self.wn_l = [1.0, 1.0]
        self.zeta_l = [1.0, 1.0]
        
        self.scale_r = [1.0, 1.0, 1.0]
        self.wn_r = [0.5, 0.5, 0.5]
        self.zeta_r = [1.0, 1.0, 1.0]
        self.save_config()

    def save_config(self):
        config = {
            'scale_t': self.scale_t, 'wn_t': self.wn_t, 'wb_t': self.wb_t, 'zeta_t': self.zeta_t,
            'scale_l': self.scale_l, 'wn_l': self.wn_l, 'zeta_l': self.zeta_l,
            'scale_r': self.scale_r, 'wn_r': self.wn_r, 'zeta_r': self.zeta_r
        }
        with open(self.config_file, 'w') as f:
            json.dump(config, f, indent=4)

    def _create_digital_filter(self, name: str, num: list, den: list, channels: int):
        system = signal.TransferFunction(num, den)
        dt_system = system.to_discrete(self.dt, method='bilinear')
        b, a = dt_system.num, dt_system.den
        self.filters[name] = (b, a)
        # Khởi tạo trạng thái zi (State) để chạy realtime liên tục
        self.zi[name] = np.zeros((max(len(b), len(a)) - 1, channels))

    def _apply_filter(self, name: str, u: np.ndarray) -> np.ndarray:
        b, a = self.filters[name]
        y = np.zeros_like(u)
        for i in range(u.shape[1]):
            y[:, i], self.zi[name][:, i] = signal.lfilter(b, a, u[:, i], zi=self.zi[name][:, i])
        return y

    def _init_filters(self):
        # 1. Translational HPF (Bậc 3) cho X, Y, Z
        for i, axis in enumerate(['x', 'y', 'z']):
            wn = self.wn_t[i]
            wb = self.wb_t[i]
            z = self.zeta_t[i]
            
            num_thpf = [1.0, 0.0, 0.0, 0.0]
            den_thpf = [
                1.0, 
                wb + 2 * z * wn, 
                2 * z * wn * wb + wn**2, 
                (wn**2) * wb
            ]
            self._create_digital_filter(f'thpf_{axis}', num_thpf, den_thpf, 1)
        
        # 2. Tilt Coordination LPF (Bậc 2) cho X, Y
        for i, axis in enumerate(['x', 'y']):
            wn = self.wn_l[i]
            z = self.zeta_l[i]
            num_lpf = [wn**2]
            den_lpf = [1.0, 2*z*wn, wn**2]
            self._create_digital_filter(f'tilt_lpf_{axis}', num_lpf, den_lpf, 1)
        
        # 3. Rotational HPF (Bậc 2) cho Roll, Pitch, Yaw
        for i, axis in enumerate(['roll', 'pitch', 'yaw']):
            wn = self.wn_r[i]
            z = self.zeta_r[i]
            num_rhpf = [1.0, 0.0, 0.0]
            den_rhpf = [1.0, 2*z*wn, wn**2]
            self._create_digital_filter(f'rhpf_{axis}', num_rhpf, den_rhpf, 1)

    def process(self, f_V: np.ndarray, w_V: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
        """
        Xử lý Real-time qua Washout Filter độc lập từng trục.
        Đầu vào: f_V (Lực riêng của xe thực), w_V (Vận tốc góc của xe thực)
        Đầu ra: f_plat, w_plat (Lực và Vận tốc góc được sinh ra bởi Bệ giá Simulator)
        """
        # 1. Chuyển Lực riêng thành Gia tốc dài
        a_lin = f_V.copy()
        a_lin[:, 2] += self.g 
        
        # 2. Translational High-Pass Filter (Từng trục riêng lẻ)
        a_hp = np.zeros_like(a_lin)
        a_hp[:, 0] = self.scale_t[0] * self._apply_filter('thpf_x', a_lin[:, 0:1])[:, 0]
        a_hp[:, 1] = self.scale_t[1] * self._apply_filter('thpf_y', a_lin[:, 1:2])[:, 0]
        a_hp[:, 2] = self.scale_t[2] * self._apply_filter('thpf_z', a_lin[:, 2:3])[:, 0]
        
        # 3. Tilt Coordination Low-Pass Filter (Chỉ X và Y)
        a_lp = np.zeros((a_lin.shape[0], 2))
        a_lp[:, 0] = self.scale_l[0] * self._apply_filter('tilt_lpf_x', a_lin[:, 0:1])[:, 0]
        a_lp[:, 1] = self.scale_l[1] * self._apply_filter('tilt_lpf_y', a_lin[:, 1:2])[:, 0]
        
        # 4. Rotational High-Pass Filter (Từng góc xoay riêng lẻ)
        w_hp = np.zeros_like(w_V)
        w_hp[:, 0] = self.scale_r[0] * self._apply_filter('rhpf_roll', w_V[:, 0:1])[:, 0]
        w_hp[:, 1] = self.scale_r[1] * self._apply_filter('rhpf_pitch', w_V[:, 1:2])[:, 0]
        w_hp[:, 2] = self.scale_r[2] * self._apply_filter('rhpf_yaw', w_V[:, 2:3])[:, 0]
        
        # 5. Tái tạo Lực và Vận tốc Góc của Bệ Giá (Simulator Platform Output)
        # Lực riêng bệ giá = Gia tốc tịnh tiến (HPF) + Lực hấp dẫn bị chiếu (Projected Gravity từ Tilt)
        f_plat = np.zeros_like(f_V)
        f_plat[:, 0] = a_hp[:, 0] + a_lp[:, 0] # Surge
        f_plat[:, 1] = a_hp[:, 1] + a_lp[:, 1] # Sway
        f_plat[:, 2] = a_hp[:, 2] - self.g     # Heave (Trọng lực nghỉ)
        
        # Vận tốc góc bệ giá = Vận tốc góc xoay (HPF) + Đạo hàm của góc Tilt (thường rất nhỏ nên có thể bỏ qua)
        w_plat = w_hp.copy()
        
        return f_plat, w_plat
