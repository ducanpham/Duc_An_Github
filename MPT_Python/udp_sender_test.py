import socket
import json
import time
import math

def send_udp_data(ip='127.0.0.1', port=5005):
    """
    Gửi dữ liệu UDP giả lập để test ứng dụng Motion Perception Toolbox Dashboard.
    """
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    print(f"Bắt đầu gửi dữ liệu UDP tới {ip}:{port}...")
    print("Nhấn Ctrl+C để dừng.")
    
    t = 0.0
    dt = 0.05
    
    try:
        while True:
            # Sinh dữ liệu ngẫu nhiên hoặc hàm sin/cos
            # Mô phỏng một dao động hình sin
            v_V = [math.sin(t), 0, 0]
            w_V = [0, math.cos(t) * 0.5, 0]
            f_V = [math.cos(t), 0, -9.81]
            dw_V = [0, -math.sin(t) * 0.5, 0]
            
            data = {
                "v_V": v_V,
                "w_V": w_V,
                "f_V": f_V,
                "dw_V": dw_V
            }
            
            message = json.dumps(data).encode('utf-8')
            sock.sendto(message, (ip, port))
            
            t += dt
            time.sleep(dt)
            
    except KeyboardInterrupt:
        print("\nĐã dừng gửi UDP.")
    finally:
        sock.close()

if __name__ == "__main__":
    send_udp_data()
