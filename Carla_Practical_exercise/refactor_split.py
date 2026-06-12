import os

with open('adas_student_lab.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Remove the old _generate_student_code_template entirely
gen_start_idx = content.find("def _generate_student_code_template():")
if gen_start_idx != -1:
    content = content[:gen_start_idx]

# Replace text inside STUDENT_SKELETONS again just to be safe or adjust it
# Wait, it was already replaced in the previous step. We can just leave it or refine it.
content = content.replace('Điền vào student_tick() của file student_code.py khi eid ==', 'Điền vào student_tick()')
content = content.replace('Mở file student_code.py và điền vào phần TODO của bài thực hành:', 'Mở file student_labs/lab_{:02d}.py và hoàn thiện hàm student_tick():')
# Fix the UI text which used 'student_code.py'
content = content.replace('Mở file student_code.py và điền vào phần TODO của bài thực hành:', 'Mở file student_labs/lab_XX.py tương ứng và điền vào TODO:')

# Fix the load function
old_load = '''    def _load_student_module(self):
        import importlib.util
        import sys
        import os
        student_file = "student_code.py"
        if not os.path.exists(student_file):
            self.student_module = None
            return
        try:
            spec = importlib.util.spec_from_file_location("student_code", student_file)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            self.student_module = mod
            print("[Lab] ✓ Tai thanh cong student_code.py (Hot-reload active)")
        except Exception as e:
            print(f"[Lab] Lỗi tải student_code.py: {e}")
            self.student_module = None'''

new_load = '''    def _load_student_module(self):
        import importlib.util
        import sys
        import os
        student_file = f"student_labs/lab_{self.exp_id:02d}.py"
        if not os.path.exists(student_file):
            self.student_module = None
            return
        try:
            spec = importlib.util.spec_from_file_location(f"student_lab_{self.exp_id}", student_file)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            self.student_module = mod
            print(f"[Lab] ✓ Tai thanh cong {student_file} (Hot-reload active)")
        except Exception as e:
            print(f"[Lab] Lỗi tải {student_file}: {e}")
            self.student_module = None'''
content = content.replace(old_load, new_load)

# Fix the tick experiment call
old_tick = '''        student_called = False
        if getattr(self, 'student_module', None) is not None:
            if hasattr(self.student_module, "student_tick"):
                try:
                    self.student_module.student_tick(self, eid, ctrl, speed, dist, elapsed)
                    student_called = True
                except Exception as e:
                    print(f"[Lab] Loi trong student_code.py (eid={eid}): {e}")
                    student_called = True # Ngan khong chay fallback neu code loi'''

new_tick = '''        student_called = False
        if getattr(self, 'student_module', None) is not None:
            if hasattr(self.student_module, "student_tick"):
                try:
                    self.student_module.student_tick(self, ctrl, speed, dist, elapsed)
                    student_called = True
                except Exception as e:
                    print(f"[Lab] Loi trong lab_{eid:02d}.py: {e}")
                    student_called = True # Ngan khong chay fallback neu code loi'''
content = content.replace(old_tick, new_tick)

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
                    else:
                        f.write(f"    {line}\\n")
            else:
                f.write("    pass\\n")

_generate_student_code_templates()

if __name__ == '__main__':'''

content = content.replace("if __name__ == '__main__':", gen_code)

with open('adas_student_lab.py', 'w', encoding='utf-8') as f:
    f.write(content)

print("Done generating individual lab structure")
