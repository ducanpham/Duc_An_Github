import numpy as np
import scipy.signal as signal
import json
from typing import Dict, Tuple, Optional

class HumanPerceptionModel:
    """
    Mô hình cảm nhận chuyển động của con người (Human Perception Model).
    Bao gồm biến đổi hệ tọa độ, mô hình tiền đình (SCC, Otoliths), hệ thị giác và CNS.
    """
    def __init__(self, dt: float, tau_va_mode: str = 'medium'):
        self.dt = dt
        self.tau_va_map = {'high': 1.0, 'medium': 3.0, 'low': 10.0}
        if tau_va_mode not in self.tau_va_map:
            raise ValueError("tau_va_mode must be 'high', 'medium', or 'low'")
        self.tau_va = self.tau_va_map[tau_va_mode]
        
    def apply_transfer_function(self, num: list, den: list, u: np.ndarray) -> np.ndarray:
        system = signal.TransferFunction(num, den)
        dt_system = system.to_discrete(self.dt, method='bilinear')
        
        b = dt_system.num
        a = dt_system.den
        
        y = np.zeros_like(u)
        for i in range(u.shape[1]):
            # Khởi tạo trạng thái ban đầu (zi) để tránh hiện tượng vợt lố (transient overshoot)
            # do bước nhảy tín hiệu tại t=0 (ví dụ gia tốc trọng trường = -9.81)
            zi = signal.lfilter_zi(b, a) * u[0, i]
            y[:, i], _ = signal.lfilter(b, a, u[:, i], zi=zi)
        return y
        
    def base_to_head_transformation(self, v_V: np.ndarray, w_V: np.ndarray, f_V: np.ndarray, dw_V: np.ndarray, p_V: np.ndarray, R_V_H: Optional[np.ndarray] = None) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        """
        Biến đổi từ hệ tọa độ phương tiện (Vehicle) sang đầu (Head).
        v^H = v^V + w^V x p^V
        f^H = f^V + dw^V x p^V + w^V x (w^V x p^V)
        """
        N = v_V.shape[0]
        p_V_arr = np.tile(p_V, (N, 1))
        
        w_cross_p = np.cross(w_V, p_V_arr)
        dw_cross_p = np.cross(dw_V, p_V_arr)
        w_cross_w_cross_p = np.cross(w_V, w_cross_p)
        
        v_H = v_V + w_cross_p
        f_H = f_V + dw_cross_p + w_cross_w_cross_p
        w_H = w_V
        dw_H = dw_V
        
        if R_V_H is not None:
            v_H = v_H @ R_V_H.T
            f_H = f_H @ R_V_H.T
            w_H = w_H @ R_V_H.T
            dw_H = dw_H @ R_V_H.T
            
        return v_H, w_H, f_H, dw_H

    def acceleration_resolution(self, f_vest: np.ndarray) -> np.ndarray:
        """
        Phân giải lực riêng thành gia tốc dài bằng cách loại bỏ nhiễu trọng lực.
        a_vest,z = f_vest,z + 9.81
        """
        a_vest = f_vest.copy()
        a_vest[:, 2] += 9.81
        return a_vest
        
    def scc_model(self, dw_V: np.ndarray) -> np.ndarray:
        num = [0.649, 5.9]
        den = [5.9, 1.0]
        return self.apply_transfer_function(num, den, dw_V)
        
    def otolith_model(self, f_V: np.ndarray) -> np.ndarray:
        num = [0.3, 1.0]
        den = [0.12, 1.0]
        return self.apply_transfer_function(num, den, f_V)
        
    def visual_system(self, u: np.ndarray, delay_s: float = 0.09) -> np.ndarray:
        delay_steps = int(round(delay_s / self.dt))
        y = np.zeros_like(u)
        if 0 < delay_steps < len(u):
            y[delay_steps:] = u[:-delay_steps]
        elif delay_steps == 0:
            y = u.copy()
        return y
        
    def visual_attractor(self, vest: np.ndarray, vis: np.ndarray) -> np.ndarray:
        num = [1.0]
        den = [self.tau_va, 1.0]
        return vest + self.apply_transfer_function(num, den, vis - vest)

    def leaky_integrator(self, u: np.ndarray, tau: float = 8.0) -> np.ndarray:
        num = [1.0]
        den = [1.0, 1.0/tau]
        return self.apply_transfer_function(num, den, u)

    def process(self, v_V: np.ndarray, w_V: np.ndarray, f_V: np.ndarray, dw_V: np.ndarray, 
                p_V: Optional[np.ndarray] = None, R_V_H: Optional[np.ndarray] = None, 
                apply_transform: bool = True, enable_visual: bool = True) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
        """
        Xử lý toàn bộ tín hiệu qua mô hình.
        """
        if p_V is None:
            p_V = np.array([0.0, 0.0, 0.0])
            
        # 1. Base-to-Head Transformation
        if apply_transform:
            v_H, w_H, f_H, dw_H = self.base_to_head_transformation(v_V, w_V, f_V, dw_V, p_V, R_V_H)
        else:
            v_H, w_H, f_H, dw_H = v_V, w_V, f_V, dw_V

        # 2. Hệ tiền đình
        w_vest = self.scc_model(dw_H)
        f_vest = self.otolith_model(f_H)
        
        # Acceleration Resolution
        a_vest = self.acceleration_resolution(f_vest)
        
        # 3. Hệ thị giác & CNS
        if enable_visual:
            v_vis = self.visual_system(v_H)
            w_vis = self.visual_system(w_H)
            
            w_perc = self.visual_attractor(w_vest, w_vis)
            
            # Tích phân a_vest thành vận tốc
            v_vest_integ = self.leaky_integrator(a_vest, tau=8.0)
            v_perc = self.visual_attractor(v_vest_integ, v_vis)
        else:
            w_perc = w_vest
            v_vest_integ = self.leaky_integrator(a_vest, tau=8.0)
            v_perc = v_vest_integ
            
        f_perc = f_vest
        
        return v_perc, w_perc, f_perc


class ObjectiveEvaluator:
    # ... (giữ nguyên lớp ObjectiveEvaluator đã có)
    def __init__(self, workspace_config_path: str):
        self.workspace_config_path = workspace_config_path
        self.thresholds = {
            'f': 0.15,               
            'w': np.deg2rad(2.0),    
            'v': 0.1                 
        }
        
    def calculate_rmse(self, ideal: np.ndarray, sim: np.ndarray) -> np.ndarray:
        return np.sqrt(np.mean((ideal - sim)**2, axis=0))
        
    def calculate_phase_delay(self, ideal: np.ndarray, sim: np.ndarray, dt: float) -> np.ndarray:
        delays = np.zeros(ideal.shape[1])
        for i in range(ideal.shape[1]):
            if np.all(ideal[:, i] == 0) and np.all(sim[:, i] == 0):
                continue
            correlation = signal.correlate(sim[:, i], ideal[:, i], mode='full')
            lags = signal.correlation_lags(ideal.shape[0], sim.shape[0], mode='full')
            lag = lags[np.argmax(correlation)]
            delays[i] = lag * dt
        return delays
        
    def calculate_false_cue(self, ideal: np.ndarray, sim: np.ndarray, threshold: float) -> np.ndarray:
        false_cues = np.zeros(ideal.shape[1])
        for i in range(ideal.shape[1]):
            opp_signs = (np.sign(ideal[:, i]) * np.sign(sim[:, i])) < 0
            exceeds_thresh = np.abs(sim[:, i]) > threshold
            false_cues[i] = np.sum(opp_signs & exceeds_thresh)
        return false_cues
        
    def evaluate_workspace(self, sim_kinematics: np.ndarray) -> Tuple[Dict[str, float], bool]:
        with open(self.workspace_config_path, 'r') as f:
            limits = json.load(f)
            
        max_vals = np.max(np.abs(sim_kinematics), axis=0)
        limit_keys = ['max_x', 'max_y', 'max_z', 'max_roll', 'max_pitch', 'max_yaw']
        limit_vals = np.array([limits.get(k, 1e9) for k in limit_keys])
        limit_vals[limit_vals == 0] = 1e9
        
        utilization = (max_vals / limit_vals) * 100.0
        utilization_dict = {k: float(v) for k, v in zip(limit_keys, utilization)}
        penalty = bool(np.any(utilization > 95.0))
        
        return utilization_dict, penalty

    def evaluate(self, p_ideal: Dict[str, np.ndarray], p_sim: Dict[str, np.ndarray], sim_kinematics: np.ndarray, dt: float) -> Dict:
        results = {}
        for key in ['v', 'w', 'f']:
            ideal = p_ideal[key]
            sim = p_sim[key]
            
            rmse = self.calculate_rmse(ideal, sim)
            delay = self.calculate_phase_delay(ideal, sim, dt)
            false_cue = self.calculate_false_cue(ideal, sim, self.thresholds[key])
            
            results[f'{key}_rmse'] = rmse.tolist()
            results[f'{key}_phase_delay'] = delay.tolist()
            results[f'{key}_false_cue_count'] = false_cue.tolist()
            
        workspace_util, penalty = self.evaluate_workspace(sim_kinematics)
        results['workspace_utilization'] = workspace_util
        results['workspace_penalty'] = penalty
        
        return results

if __name__ == "__main__":
    pass
