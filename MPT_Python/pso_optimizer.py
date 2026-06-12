import numpy as np
import pandas as pd
import json
import os
import argparse
from MotionCueingEvaluator import HumanPerceptionModel
from WashoutFilters import ClassicalWashoutFilter

class PSO_Optimizer:
    def __init__(self, data_file: str, opt_scale: bool = True, opt_zeta: bool = False, num_particles=20, num_iterations=30):
        self.data_file = data_file
        self.num_particles = num_particles
        self.num_iterations = num_iterations
        self.opt_scale = opt_scale
        self.opt_zeta = opt_zeta
        
        # Đọc dữ liệu Offline
        df = pd.read_csv(data_file)
        self.dt = df['Time'].iloc[1] - df['Time'].iloc[0]
        self.v_V = df[['v_in_x', 'v_in_y', 'v_in_z']].to_numpy()
        self.w_V = df[['w_in_x', 'w_in_y', 'w_in_z']].to_numpy()
        self.f_V = df[['f_in_x', 'f_in_y', 'f_in_z']].to_numpy()
        self.dw_V = df[['dw_in_x', 'dw_in_y', 'dw_in_z']].to_numpy()
        
        # Chạy qua HPM để lấy Target (Mục tiêu cảm nhận của xe thật)
        hpm_target = HumanPerceptionModel(dt=self.dt)
        _, self.w_perc_target, self.f_perc_target = hpm_target.process(
            self.v_V, self.w_V, self.f_V, self.dw_V
        )
        
        # Nạp giới hạn không gian làm việc
        self.load_workspace_limits()
        
        # Thiết lập không gian tìm kiếm
        self.build_parameter_space()
        
    def load_workspace_limits(self):
        limits_file = "workspace_limits.json"
        if os.path.exists(limits_file) and os.path.getsize(limits_file) > 0:
            with open(limits_file, 'r') as f:
                limits = json.load(f)
            self.max_trans = np.array([
                limits.get("max_trans_x", 0.3),
                limits.get("max_trans_y", 0.3),
                limits.get("max_trans_z", 0.3)
            ])
            self.max_rot = np.deg2rad([
                limits.get("max_rot_roll", 15.0),
                limits.get("max_rot_pitch", 15.0),
                limits.get("max_rot_yaw", 15.0)
            ])
            print(f"Loaded workspace limits from {limits_file}")
        else:
            # Tạo mặc định nếu chưa có
            limits = {
                "max_trans_x": 0.3, "max_trans_y": 0.3, "max_trans_z": 0.3,
                "max_rot_roll": 15.0, "max_rot_pitch": 15.0, "max_rot_yaw": 15.0
            }
            with open(limits_file, 'w') as f:
                json.dump(limits, f, indent=4)
            self.max_trans = np.array([0.3, 0.3, 0.3])
            self.max_rot = np.deg2rad([15.0, 15.0, 15.0])
            print(f"Created default workspace limits in {limits_file}")
            
    def build_parameter_space(self):
        self.param_keys = []
        self.bounds_min = []
        self.bounds_max = []
        self.default_config = {}
        
        # Đọc cấu hình hiện tại để giữ nguyên các giá trị không tối ưu
        cfg_file = "cwa_config.json"
        if os.path.exists(cfg_file):
            with open(cfg_file, 'r') as f:
                self.default_config = json.load(f)
                
        def add_param(key, count, b_min, b_max, opt_flag=True, def_val=None):
            if def_val is None:
                def_val = [1.0] * count
            if key not in self.default_config:
                self.default_config[key] = def_val
                
            if opt_flag:
                for _ in range(count):
                    self.param_keys.append(key)
                    self.bounds_min.append(b_min)
                    self.bounds_max.append(b_max)
                    
        # Luôn luôn tối ưu tần số cắt (Cut-off Frequencies)
        add_param('wn_t', 3, 0.1, 5.0, True, [0.5, 0.5, 0.5])
        add_param('wb_t', 3, 0.1, 5.0, True, [0.5, 0.5, 0.5])
        add_param('wn_l', 2, 0.1, 5.0, True, [1.0, 1.0])
        add_param('wn_r', 3, 0.1, 5.0, True, [0.5, 0.5, 0.5])
        
        # Tùy chọn tối ưu Scale
        add_param('scale_t', 3, 0.1, 1.0, self.opt_scale, [1.0, 1.0, 1.0])
        add_param('scale_l', 2, 0.1, 1.0, self.opt_scale, [1.0, 1.0])
        add_param('scale_r', 3, 0.1, 1.0, self.opt_scale, [1.0, 1.0, 1.0])
        
        # Tùy chọn tối ưu Zeta
        add_param('zeta_t', 3, 0.5, 2.0, self.opt_zeta, [1.0, 1.0, 1.0])
        add_param('zeta_l', 2, 0.5, 2.0, self.opt_zeta, [1.0, 1.0])
        add_param('zeta_r', 3, 0.5, 2.0, self.opt_zeta, [1.0, 1.0, 1.0])
        
        self.bounds_min = np.array(self.bounds_min)
        self.bounds_max = np.array(self.bounds_max)
        self.dim = len(self.bounds_min)
        print(f"Total optimization dimensions: {self.dim}")

    def decode_particle(self, particle):
        config = self.default_config.copy()
        
        # Nhóm các giá trị trong mảng particle trở lại thành list theo từng key
        key_counts = {}
        for k in self.param_keys:
            key_counts[k] = key_counts.get(k, 0) + 1
            
        for k in key_counts:
            config[k] = []
            
        for i, key in enumerate(self.param_keys):
            config[key].append(particle[i])
            
        return config

    def cost_function(self, particle):
        config = self.decode_particle(particle)
        
        # Khởi tạo Washout với tham số của hạt hiện tại
        cwa = ClassicalWashoutFilter(dt=self.dt)
        cwa.scale_t = config['scale_t']
        cwa.wn_t = config['wn_t']
        cwa.wb_t = config['wb_t']
        cwa.zeta_t = config['zeta_t']
        
        cwa.scale_l = config['scale_l']
        cwa.wn_l = config['wn_l']
        cwa.zeta_l = config['zeta_l']
        
        cwa.scale_r = config['scale_r']
        cwa.wn_r = config['wn_r']
        cwa.zeta_r = config['zeta_r']
        
        cwa._init_filters() 
        
        # 1. Chạy CWA lấy tín hiệu Bệ giá
        f_plat, w_plat = cwa.process(self.f_V, self.w_V)
        
        # 2. Chạy Perception Model cho Bệ giá
        dw_plat = np.zeros_like(w_plat)
        dw_plat[1:] = (w_plat[1:] - w_plat[:-1]) / self.dt
        v_plat = np.zeros_like(self.v_V)
        
        hpm_sim = HumanPerceptionModel(dt=self.dt)
        _, w_perc_sim, f_perc_sim = hpm_sim.process(v_plat, w_plat, f_plat, dw_plat)
        
        # 3. Tính Sai số Sensation Error (MSE)
        f_error = np.mean((self.f_perc_target - f_perc_sim)**2)
        w_error_array = np.abs(self.w_perc_target - w_perc_sim)
        w_error = np.mean(w_error_array**2)
        
        # 4. Angular Velocity Constraint (Đảm bảo sai số < 0.1 rad/s)
        w_penalty = 0
        if np.any(w_error_array > 0.1):
            w_penalty += 10000.0 * np.sum(w_error_array[w_error_array > 0.1])
            
        # 5. Workspace Penalty (Tính dịch chuyển Bệ giá)
        angles = np.cumsum(w_plat * self.dt, axis=0)
        a_plat = f_plat.copy()
        a_plat[:, 2] += 9.81
        v_trans = np.cumsum(a_plat * self.dt, axis=0)
        p_trans = np.cumsum(v_trans * self.dt, axis=0)
        
        ws_penalty = 0
        trans_exceed = np.abs(p_trans) > self.max_trans
        if np.any(trans_exceed):
            ws_penalty += 10000.0 * np.sum(np.abs(p_trans)[trans_exceed])
            
        rot_exceed = np.abs(angles) > self.max_rot
        if np.any(rot_exceed):
            ws_penalty += 10000.0 * np.sum(np.abs(angles)[rot_exceed])
            
        return f_error + w_error + w_penalty + ws_penalty

    def optimize(self):
        particles = np.random.uniform(self.bounds_min, self.bounds_max, (self.num_particles, self.dim))
        velocities = np.zeros((self.num_particles, self.dim))
        
        pbest = particles.copy()
        pbest_scores = np.array([float('inf')] * self.num_particles)
        
        gbest = particles[0].copy()
        gbest_score = float('inf')
        
        w = 0.7  
        c1 = 2.0 
        c2 = 2.0 
        
        print(f"Starting PSO Optimization ({self.num_iterations} iterations, {self.num_particles} particles)...")
        for i in range(self.num_iterations):
            for j in range(self.num_particles):
                score = self.cost_function(particles[j])
                
                if score < pbest_scores[j]:
                    pbest_scores[j] = score
                    pbest[j] = particles[j].copy()
                    
                if score < gbest_score:
                    gbest_score = score
                    gbest = particles[j].copy()
            
            r1 = np.random.rand(self.num_particles, self.dim)
            r2 = np.random.rand(self.num_particles, self.dim)
            
            velocities = w * velocities + c1 * r1 * (pbest - particles) + c2 * r2 * (gbest - particles)
            particles = particles + velocities
            particles = np.clip(particles, self.bounds_min, self.bounds_max)
            
            print(f"Iteration {i+1:02d}/{self.num_iterations} - Best Cost: {gbest_score:.4f}")
            
        best_config = self.decode_particle(gbest)
        
        cfg_file = "cwa_config.json"
        if os.path.exists(cfg_file):
            with open(cfg_file, 'r') as f:
                cfg = json.load(f)
        else:
            cfg = {}
            
        cfg.update(best_config)
        with open(cfg_file, 'w') as f:
            json.dump(cfg, f, indent=4)
            
        print(f"\n=> Optimization successful! Best Cost = {gbest_score:.4f}")
        print(f"New parameters saved to {cfg_file}")
        return best_config

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="PSO Optimizer for Washout Filters")
    parser.add_argument("data_file", nargs='?', default="demo_car_scenario.csv", help="CSV trajectory file")
    parser.add_argument("--no-opt-scale", action="store_true", help="Do NOT optimize Scale parameters")
    parser.add_argument("--opt-zeta", action="store_true", help="Optimize Zeta parameters")
    args = parser.parse_args()
    
    if not os.path.exists(args.data_file):
        print(f"Error: Data file {args.data_file} not found. Please create it first.")
        sys.exit(1)
        
    optimizer = PSO_Optimizer(
        data_file=args.data_file, 
        opt_scale=not args.no_opt_scale, 
        opt_zeta=args.opt_zeta,
        num_particles=20, 
        num_iterations=30
    )
    optimizer.optimize()
