import os

with open('adas_student_lab.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Modify the template generation loop
old_str = 'f.write(f"    {line}\\n")'
new_str = 'f.write(f"    {line.replace(\'???\', \'...\')}\\n")'
content = content.replace(old_str, new_str)

with open('adas_student_lab.py', 'w', encoding='utf-8') as f:
    f.write(content)

import shutil
shutil.rmtree('student_labs', ignore_errors=True)

import sys
from unittest.mock import MagicMock
sys.modules['carla'] = MagicMock()
sys.modules['pygame'] = MagicMock()
sys.modules['matplotlib'] = MagicMock()
sys.modules['matplotlib.pyplot'] = MagicMock()
sys.modules['matplotlib.backends'] = MagicMock()
sys.modules['matplotlib.backends.backend_agg'] = MagicMock()

import adas_student_lab
adas_student_lab._generate_student_code_templates()
print("Fixed ??? to ... and regenerated student_labs")
