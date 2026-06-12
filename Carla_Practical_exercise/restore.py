import os

with open('adas_student_lab.py', 'r', encoding='utf-8') as f:
    content = f.read()

gen_code = '''def _generate_student_code_templates():
    import os
    if not os.path.exists("student_labs"):
        os.makedirs("student_labs")
        print("[Lab] Da tao thu muc student_labs/")
    
    for i in range(1, 31):
        file_path = f"student_labs/lab_{i:02d}.py"
        if os.path.exists(file_path):
            continue
            
        with open(file_path, "w", encoding="utf-8") as f:
            f.write("# =============================================================================\\n")
            f.write(f"# FILE THUC HANH DANH CHO SINH VIEN - BAI {i:02d}\\n")
            f.write("# =============================================================================\\n")
            f.write("# Hoc sinh viet code vao ham student_tick() ben duoi.\\n")
            f.write("# File nay se duoc nap tu dong moi khi chay mo phong bai nay (hot-reload).\\n")
            f.write("# =============================================================================\\n\\n")
            f.write("import math\\n")
            f.write("import numpy as np\\n")
            f.write("import carla\\n\\n")
            f.write("def student_tick(lab, ctrl, speed, dist, elapsed):\\n")
            f.write("    \\\"\\\"\\\"\\n")
            f.write("    Ham nay duoc goi moi khung hinh (tick) trong qua trinh mo phong.\\n")
            f.write("    Tham so:\\n")
            f.write("      lab     : Doi tuong ADAS_Student_Lab (truy cap lab.tele, lab.world, v.v.)\\n")
            f.write("      ctrl    : carla.VehicleControl (dung ctrl.throttle, ctrl.brake, ctrl.steer)\\n")
            f.write("      speed   : Toc do hien tai (km/h)\\n")
            f.write("      dist    : Khoang cach toi chuong ngai vat (m)\\n")
            f.write("      elapsed : Thoi gian troi qua (s)\\n")
            f.write("    \\\"\\\"\\\"\\n")
            f.write("    DT = 1.0 / 30.0  # Buoc nhay thoi gian\\n\\n")
            
            lines = STUDENT_SKELETONS.get(i, [])
            if lines:
                for line in lines:
                    if line == "":
                        f.write("\\n")
                    elif line.startswith("# BAI ") and "- " in line:
                        pass # Skip the header
                    elif line.startswith("# BÀI ") and "– " in line:
                        pass # Skip the header
                    else:
                        f.write(f"    {line}\\n")
            else:
                f.write("    pass\\n")

_generate_student_code_templates()

if __name__ == '__main__':
    try:
        lab = ADAS_Student_Lab()
        lab.run()
    except KeyboardInterrupt:
        print("\\n[Lab] Exiting...")
    except Exception as e:
        import traceback
        traceback.print_exc()
'''

content += gen_code

with open('adas_student_lab.py', 'w', encoding='utf-8') as f:
    f.write(content)
print("Restored bottom and generated templates logic")
