import numpy as np
import pandas as pd

def generate_scenario():
    dt = 0.05
    time = np.arange(0, 20, dt)
    N = len(time)
    
    v_V = np.zeros((N, 3))
    w_V = np.zeros((N, 3))
    f_V = np.zeros((N, 3))
    dw_V = np.zeros((N, 3))
    
    # Trọng lực cơ bản (Z)
    f_V[:, 2] = -9.81
    
    for i, t in enumerate(time):
        # 1. Xe tăng tốc (1s - 5s) và giảm tốc (12s - 17.3s)
        if 1.0 <= t < 5.0:
            a_x = 2.0  # Tăng tốc 2 m/s^2
        elif 5.0 <= t < 12.0:
            a_x = 0.0  # Chạy đều (cruise)
        elif 12.0 <= t < 17.333:
            a_x = -1.5 # Phanh/Giảm tốc -1.5 m/s^2
        else:
            a_x = 0.0
            
        f_V[i, 0] = a_x
        
        # Tích phân v_x
        if i > 0:
            v_V[i, 0] = v_V[i-1, 0] + a_x * dt
            
        # 2. Chuyển làn đường (từ 6s - 9s)
        # Sử dụng sóng sin cho gia tốc ngang (Y) để mô phỏng đánh lái qua lại
        if 6.0 <= t <= 9.0:
            freq = 1.0 / 3.0 # Chu kỳ 3 giây cho toàn bộ cú chuyển làn
            phase = 2 * np.pi * freq * (t - 6.0)
            a_y = 1.5 * np.sin(phase) # Max gia tốc ngang = 1.5 m/s^2
            
            # Tính vận tốc góc Yaw (w_z) dựa trên gia tốc hướng tâm xấp xỉ
            # w_z = a_y / v_x
            if v_V[i, 0] > 1.0:
                w_z = a_y / v_V[i, 0]
            else:
                w_z = 0.0
                
            f_V[i, 1] = a_y
            w_V[i, 2] = w_z
            
        # Tích phân v_y
        if i > 0:
            v_V[i, 1] = v_V[i-1, 1] + f_V[i, 1] * dt

    # Đạo hàm rời rạc cho gia tốc góc (dw)
    for i in range(1, N):
        dw_V[i, :] = (w_V[i, :] - w_V[i-1, :]) / dt

    # Tạo DataFrame với tên cột chuẩn khớp logic của Dashboard
    df = pd.DataFrame({
        'Time': time,
        'v_in_x': v_V[:, 0], 'v_in_y': v_V[:, 1], 'v_in_z': v_V[:, 2],
        'w_in_x': w_V[:, 0], 'w_in_y': w_V[:, 1], 'w_in_z': w_V[:, 2],
        'f_in_x': f_V[:, 0], 'f_in_y': f_V[:, 1], 'f_in_z': f_V[:, 2],
        'dw_in_x': dw_V[:, 0], 'dw_in_y': dw_V[:, 1], 'dw_in_z': dw_V[:, 2]
    })
    
    file_path = 'demo_car_scenario.csv'
    df.to_csv(file_path, index=False)
    print(f"Đã tạo file kịch bản thành công: {file_path}")

if __name__ == "__main__":
    generate_scenario()
