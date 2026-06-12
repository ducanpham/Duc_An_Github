import os

with open('adas_student_lab.py', 'r', encoding='utf-8') as f:
    content = f.read()

content = content.replace('Điền vào _tick_experiment() khi eid ==', 'Điền vào student_tick() của file student_code.py khi eid ==')
content = content.replace('Sao chép đoạn này vào _tick_experiment() trong file lab:', 'Mở file student_code.py và điền vào phần TODO của bài thực hành:')
content = content.replace('Điền logic vào _tick_experiment()', 'Điền logic vào student_tick() trong student_code.py')

load_mod_code = '''    def _load_student_module(self):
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

content = content.replace('    def reset_scenario(self):', load_mod_code + '\n\n    def reset_scenario(self):')

content = content.replace('        self.acc_prev_err  = 0.0', '        self._load_student_module()\n        self.acc_prev_err  = 0.0')

tick_start = '''    def _tick_experiment(self, ctrl: carla.VehicleControl,
                         speed: float, dist: float, elapsed: float):
        """
        Apply the correct ADAS algorithm based on self.exp_id.
        Mutates `ctrl` in-place.  Updates self.tele.
        """
        eid = self.exp_id'''

tick_new = '''    def _tick_experiment(self, ctrl: carla.VehicleControl,
                         speed: float, dist: float, elapsed: float):
        """
        Apply the correct ADAS algorithm based on self.exp_id.
        Mutates `ctrl` in-place.  Updates self.tele.
        """
        eid = self.exp_id

        # Gọi code sinh viên từ student_code.py
        student_called = False
        if getattr(self, 'student_module', None) is not None:
            if hasattr(self.student_module, "student_tick"):
                try:
                    self.student_module.student_tick(self, eid, ctrl, speed, dist, elapsed)
                    student_called = True
                except Exception as e:
                    print(f"[Lab] Loi trong student_code.py (eid={eid}): {e}")
                    student_called = True # Ngan khong chay fallback neu code loi

        if not student_called:'''

# Replace tick start
content = content.replace(tick_start, tick_new)

# Indent the old content of tick_experiment
lines = content.split('\n')
in_tick = False
new_lines = []
for i, line in enumerate(lines):
    if line.startswith('    def _tick_experiment'):
        in_tick = True
    elif in_tick and line.startswith('    def '):
        in_tick = False

    if in_tick:
        if line.startswith('        #') or line.startswith('        if') or line.startswith('        elif') or line.startswith('            '):
            if not line.startswith('        student_called') and not line.startswith('        if getattr'):
                line = '    ' + line
    new_lines.append(line)

content = '\n'.join(new_lines)

gen_code = '''def _generate_student_code_template():
    import os
    if os.path.exists("student_code.py"):
        return
    print("[Lab] Dang tao file student_code.py mau...")
    with open("student_code.py", "w", encoding="utf-8") as f:
        f.write("# =============================================================================\\n")
        f.write("# FILE THUC HANH DANH CHO SINH VIEN (ADAS STUDENT LAB)\\n")
        f.write("# =============================================================================\\n")
        f.write("# Hoc sinh viet code vao ham student_tick() ben duoi.\\n")
        f.write("# File nay se duoc nap tu dong moi khi chay mo phong (ho tro hot-reload).\\n")
        f.write("# =============================================================================\\n\\n")
        f.write("import math\\n")
        f.write("import numpy as np\\n")
        f.write("import carla\\n\\n")
        f.write("def student_tick(lab, eid, ctrl, speed, dist, elapsed):\\n")
        f.write("    \\\"\\\"\\\"\\n")
        f.write("    Ham nay duoc goi moi khung hinh (tick) trong qua trinh mo phong.\\n")
        f.write("    Tham so:\\n")
        f.write("      lab     : Doi tuong ADAS_Student_Lab (truy cap lab.tele, lab.world, v.v.)\\n")
        f.write("      eid     : ID bai thuc hanh (1 -> 30)\\n")
        f.write("      ctrl    : carla.VehicleControl (dung ctrl.throttle, ctrl.brake, ctrl.steer)\\n")
        f.write("      speed   : Toc do hien tai (km/h)\\n")
        f.write("      dist    : Khoang cach toi chuong ngai vat (m)\\n")
        f.write("      elapsed : Thoi gian troi qua (s)\\n")
        f.write("    \\\"\\\"\\\"\\n")
        f.write("    DT = 1.0 / 30.0  # Buoc nhay thoi gian\\n\\n")

        for i in range(1, 31):
            f.write(f"    if eid == {i}:\\n")
            lines = STUDENT_SKELETONS.get(i, [])
            if lines:
                for line in lines:
                    if line == "":
                        f.write("\\n")
                    else:
                        f.write(f"        {line}\\n")
            else:
                f.write("        pass\\n")
            f.write("\\n")

_generate_student_code_template()
'''

content = content.replace("if __name__ == '__main__':", gen_code + "\nif __name__ == '__main__':")

with open('adas_student_lab.py', 'w', encoding='utf-8') as f:
    f.write(content)
print('Refactored adas_student_lab.py successfully')
