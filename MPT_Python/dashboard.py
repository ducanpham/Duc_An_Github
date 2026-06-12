import sys
import json
import socket
import numpy as np
import pandas as pd
from typing import Dict, List, Optional, Tuple

from PyQt5.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, 
                             QHBoxLayout, QGroupBox, QRadioButton, QPushButton, 
                             QLabel, QLineEdit, QFileDialog, QSplitter, 
                             QGraphicsScene, QGraphicsView, QGraphicsRectItem,
                             QGraphicsTextItem, QDialog, QFormLayout, QDialogButtonBox, QMessageBox,
                             QTabWidget, QCheckBox)
from PyQt5.QtCore import Qt, QThread, pyqtSignal, pyqtSlot, QTimer, QRectF
from PyQt5.QtGui import QPen, QBrush, QColor, QFont, QPainter
import pyqtgraph as pg

from MotionCueingEvaluator import HumanPerceptionModel

class UDPListenerThread(QThread):
    data_received = pyqtSignal(dict)
    error_occurred = pyqtSignal(str)

    def __init__(self, ip: str, port: int, parent=None):
        super().__init__(parent)
        self.ip = ip
        self.port = port
        self.is_running = False
        self.sock = None

    def run(self):
        self.is_running = True
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.settimeout(1.0)
        try:
            self.sock.bind((self.ip, self.port))
            while self.is_running:
                try:
                    data, addr = self.sock.recvfrom(4096)
                    decoded_data = json.loads(data.decode('utf-8'))
                    self.data_received.emit(decoded_data)
                except socket.timeout:
                    continue
                except json.JSONDecodeError:
                    continue
        except Exception as e:
            self.error_occurred.emit(str(e))
        finally:
            if self.sock:
                self.sock.close()

    def stop(self):
        self.is_running = False
        self.wait()

class BlockNode(QGraphicsRectItem):
    def __init__(self, name: str, html_text: str, x: float, y: float, w: float, h: float, params: dict = None):
        super().__init__(x, y, w, h)
        self.setBrush(QBrush(QColor("#E3F2FD")))
        self.setPen(QPen(QColor("#1565C0"), 2))
        self.name = name
        self.params = params or {}
        
        self.text_item = QGraphicsTextItem(self)
        self.text_item.setHtml(html_text)
        self.text_item.setPos(x + 5, y + 5)
        
    def mouseDoubleClickEvent(self, event):
        if not self.params:
            return
            
        dialog = QDialog()
        dialog.setWindowTitle(f"Edit {self.name} Parameters")
        layout = QFormLayout()
        
        line_edits = {}
        for key, val in self.params.items():
            le = QLineEdit(str(val))
            layout.addRow(key, le)
            line_edits[key] = le
            
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        dialog.setLayout(layout)
        
        if dialog.exec_() == QDialog.Accepted:
            for key, le in line_edits.items():
                try:
                    self.params[key] = float(le.text())
                except ValueError:
                    pass
            print(f"Updated {self.name} params: {self.params}")

class Dashboard(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Motion Perception Toolbox Dashboard")
        self.resize(1400, 900)
        
        self.dt = 0.05
        self.hpm = HumanPerceptionModel(dt=self.dt, tau_va_mode='medium')
        self.p_V = np.array([0.5, 0.0, 0.2]) # Default head offset
        
        self.buffer_size = 200
        self.time_data = np.zeros(self.buffer_size)
        self.current_t = 0.0
        
        self.v_buffer = np.zeros((self.buffer_size, 3))
        self.w_buffer = np.zeros((self.buffer_size, 3))
        self.f_buffer = np.zeros((self.buffer_size, 3))
        self.f_buffer[:, 2] = -9.81
        self.dw_buffer = np.zeros((self.buffer_size, 3))
        
        self.v_perc_buffer = np.zeros((self.buffer_size, 3))
        self.w_perc_buffer = np.zeros((self.buffer_size, 3))
        self.f_perc_buffer = np.zeros((self.buffer_size, 3))
        
        self.udp_thread = None
        self.setup_ui()
        
    def setup_ui(self):
        main_widget = QWidget()
        self.setCentralWidget(main_widget)
        layout = QVBoxLayout(main_widget)
        
        splitter_v = QSplitter(Qt.Vertical)
        splitter_h = QSplitter(Qt.Horizontal)
        
        self.control_panel = self.create_control_panel()
        self.block_panel = self.create_block_diagram_panel()
        self.plot_panel = self.create_plotting_panel()
        
        splitter_h.addWidget(self.control_panel)
        splitter_h.addWidget(self.block_panel)
        splitter_h.setSizes([350, 1050])
        
        splitter_v.addWidget(splitter_h)
        splitter_v.addWidget(self.plot_panel)
        splitter_v.setSizes([350, 550])
        
        layout.addWidget(splitter_v)
        
    def create_control_panel(self) -> QGroupBox:
        group_box = QGroupBox("Control Panel")
        layout = QVBoxLayout()
        
        self.tabs = QTabWidget()
        
        # Tab File (Offline CSV)
        tab_file = QWidget()
        file_layout = QVBoxLayout()
        self.btn_load_csv = QPushButton("Browse CSV")
        self.btn_load_csv.clicked.connect(self.load_csv)
        file_layout.addWidget(self.btn_load_csv)
        file_layout.addStretch()
        tab_file.setLayout(file_layout)
        
        # Tab UDP Realtime
        tab_udp = QWidget()
        udp_layout = QFormLayout()
        self.ip_input = QLineEdit("127.0.0.1")
        self.port_input = QLineEdit("5005")
        self.btn_start_udp = QPushButton("Start Listening")
        self.btn_start_udp.clicked.connect(self.toggle_udp)
        udp_layout.addRow("IP:", self.ip_input)
        udp_layout.addRow("Port:", self.port_input)
        udp_layout.addRow(self.btn_start_udp)
        tab_udp.setLayout(udp_layout)
        
        self.tabs.addTab(tab_udp, "UDP Realtime")
        self.tabs.addTab(tab_file, "File")
        layout.addWidget(self.tabs)
        
        # Nhóm Tùy chọn Routing (Bypass)
        options_group = QGroupBox("Model Routing")
        opt_layout = QVBoxLayout()
        self.cb_apply_transform = QCheckBox("Apply Base-to-Head Transform")
        self.cb_apply_transform.setChecked(True)
        self.cb_enable_visual = QCheckBox("Enable Visual System (Vection)")
        self.cb_enable_visual.setChecked(True)
        opt_layout.addWidget(self.cb_apply_transform)
        opt_layout.addWidget(self.cb_enable_visual)
        options_group.setLayout(opt_layout)
        
        layout.addWidget(options_group)
        layout.addStretch()
        
        # Nút Export
        self.btn_export = QPushButton("Export Results")
        self.btn_export.setMinimumHeight(40)
        self.btn_export.setStyleSheet("font-weight: bold; background-color: #2196F3; color: white;")
        self.btn_export.clicked.connect(self.export_results)
        layout.addWidget(self.btn_export)
        
        group_box.setLayout(layout)
        return group_box
        
    def create_block_diagram_panel(self) -> QGroupBox:
        group_box = QGroupBox("Signal Processing Flow")
        layout = QVBoxLayout()
        
        scene = QGraphicsScene()
        view = QGraphicsView(scene)
        view.setRenderHint(QPainter.Antialiasing)
        
        font_style = "font-family: Arial; font-size: 13px;"
        
        # Khối 1: Vehicle Kinematics
        veh_html = f"<div align='center' style='{font_style}'><b>Vehicle Kinematics</b></div>"
        veh_node = BlockNode("Vehicle", veh_html, 0, 100, 160, 60)
        scene.addItem(veh_node)
        
        # Khối 2: Base-to-Head Transform
        trans_html = f"<div align='center' style='{font_style}'><b>Base-to-Head Transform</b></div>"
        trans_node = BlockNode("Transform", trans_html, 250, 100, 200, 60, {'p_x': 0.5, 'p_y': 0.0, 'p_z': 0.2})
        scene.addItem(trans_node)
        
        # Khối 3: Vestibular (SCC/Otoliths)
        vest_html = f"<div align='center' style='{font_style}'><b>Vestibular</b><br>(SCC & Otoliths)<br><i>Acceleration Resolution</i></div>"
        vest_node = BlockNode("Vestibular", vest_html, 600, 20, 200, 70, {'K': 5.9, 'tau_L': 0.11})
        scene.addItem(vest_node)
        
        # Khối 4: Visual System
        vis_html = f"<div align='center' style='{font_style}'><b>Visual System</b><br>Delay = 0.09s</div>"
        vis_node = BlockNode("Visual", vis_html, 600, 180, 200, 60, {'delay': 0.09})
        scene.addItem(vis_node)
        
        # Khối 5: CNS Attractor
        cns_html = f"<div align='center' style='{font_style}'><b>CNS (Attractor)</b><br>H(s) = 1/(&tau;<sub>VA</sub>s+1)</div>"
        cns_node = BlockNode("CNS", cns_html, 950, 100, 180, 60, {'tau_VA': 3.0})
        scene.addItem(cns_node)
        
        # Khối 6: Output
        out_html = f"<div align='center' style='{font_style}'><b>Output Perceived</b></div>"
        out_node = BlockNode("Output", out_html, 1250, 100, 160, 60)
        scene.addItem(out_node)
        
        # Hàm vẽ mũi tên và chèn Text
        def add_arrow(x1, y1, x2, y2, label_html):
            pen = QPen(Qt.black, 2, Qt.SolidLine)
            scene.addLine(x1, y1, x2, y2, pen)
            # Đầu mũi tên
            scene.addLine(x2, y2, x2-10, y2-5, pen)
            scene.addLine(x2, y2, x2-10, y2+5, pen)
            # Chú thích
            text = QGraphicsTextItem()
            text.setHtml(f"<div style='font-family: Arial; font-size: 14px;'>{label_html}</div>")
            text.setPos((x1+x2)/2 - 30, (y1+y2)/2 - 30)
            scene.addItem(text)
            
        # Nối các mũi tên với ký hiệu
        add_arrow(160, 130, 250, 130, "v<sup>V</sup>, &omega;<sup>V</sup>, f<sup>V</sup>")
        
        scene.addLine(450, 130, 520, 130, QPen(Qt.black, 2)) # Line trung gian
        
        # Nhánh lên Vestibular
        scene.addLine(520, 130, 520, 55, QPen(Qt.black, 2))
        add_arrow(520, 55, 600, 55, "v<sup>H</sup>, &omega;<sup>H</sup>, f<sup>H</sup>")
        
        # Nhánh xuống Visual
        scene.addLine(520, 130, 520, 210, QPen(Qt.black, 2))
        add_arrow(520, 210, 600, 210, "v<sup>H</sup>, &omega;<sup>H</sup>, f<sup>H</sup>")
        
        # Nhánh Vestibular vào CNS
        add_arrow(800, 55, 950, 115, "&omega;<sub>vest</sub>, a<sub>vest</sub>")
        
        # Nhánh Visual vào CNS
        add_arrow(800, 210, 950, 145, "v<sub>vis</sub>, &omega;<sub>vis</sub>")
        
        # Nhánh Output
        add_arrow(1130, 130, 1250, 130, "v<sub>perc</sub>, &omega;<sub>perc</sub>, f<sub>perc</sub>")

        layout.addWidget(view)
        group_box.setLayout(layout)
        return group_box

    def create_plotting_panel(self) -> QGroupBox:
        group_box = QGroupBox("Realtime Signals Monitor")
        layout_main = QVBoxLayout()
        
        tabs_plot = QTabWidget()
        
        pg.setConfigOptions(antialias=True)
        pg.setConfigOption('background', 'w')
        pg.setConfigOption('foreground', 'k')
        
        # Tạo hàm Helper sinh đồ thị
        def setup_plot(title: str, unit: str):
            plot = pg.PlotWidget(title=title)
            plot.setLabel('bottom', "Time", units='s')
            plot.setLabel('left', "Value", units=unit)
            plot.addLegend(offset=(10, 10))
            return plot
            
        # --- TAB 1: So sánh ---
        tab_comp = QWidget()
        layout_comp = QHBoxLayout(tab_comp)
        
        self.plot_w = setup_plot("Angular Velocity (ω)", "rad/s")
        self.plot_v = setup_plot("Linear Velocity (v)", "m/s")
        self.plot_f = setup_plot("Specific Force (f)", "m/s²")
        
        layout_comp.addWidget(self.plot_w)
        layout_comp.addWidget(self.plot_v)
        layout_comp.addWidget(self.plot_f)
        
        # --- TAB 2: Input Only ---
        tab_in = QWidget()
        layout_in = QHBoxLayout(tab_in)
        
        self.plot_in_w = setup_plot("Raw Input: Angular Velocity (ω)", "rad/s")
        self.plot_in_v = setup_plot("Raw Input: Linear Velocity (v)", "m/s")
        self.plot_in_f = setup_plot("Raw Input: Specific Force (f)", "m/s²")
        
        layout_in.addWidget(self.plot_in_w)
        layout_in.addWidget(self.plot_in_v)
        layout_in.addWidget(self.plot_in_f)
        
        tabs_plot.addTab(tab_comp, "Comparison (Input vs Perceived)")
        tabs_plot.addTab(tab_in, "Raw Input Signals (Monitor)")
        
        layout_main.addWidget(tabs_plot)
        
        # Cấu hình màu XYZ (Đậm hơn để nhìn rõ trên nền trắng)
        colors_in = [(100, 100, 100), (80, 80, 80), (60, 60, 60)]
        colors_perc = [(220, 20, 20), (20, 180, 20), (20, 100, 240)] # R, G, B
        
        self.curves_w_in, self.curves_w_perc, self.curves_in_only_w = [], [], []
        self.curves_v_in, self.curves_v_perc, self.curves_in_only_v = [], [], []
        self.curves_f_in, self.curves_f_perc, self.curves_in_only_f = [], [], []
        
        axes = ['X', 'Y', 'Z']
        for i in range(3):
            # Angular Velocity
            self.curves_w_in.append(self.plot_w.plot(pen=pg.mkPen(color=colors_in[i], style=Qt.DashLine, width=1.5), name=f'ω_in_{axes[i]}'))
            self.curves_w_perc.append(self.plot_w.plot(pen=pg.mkPen(color=colors_perc[i], width=2), name=f'ω_perc_{axes[i]}'))
            self.curves_in_only_w.append(self.plot_in_w.plot(pen=pg.mkPen(color=colors_perc[i], width=2), name=f'ω_in_{axes[i]}'))
            
            # Linear Velocity
            self.curves_v_in.append(self.plot_v.plot(pen=pg.mkPen(color=colors_in[i], style=Qt.DashLine, width=1.5), name=f'v_in_{axes[i]}'))
            self.curves_v_perc.append(self.plot_v.plot(pen=pg.mkPen(color=colors_perc[i], width=2), name=f'v_perc_{axes[i]}'))
            self.curves_in_only_v.append(self.plot_in_v.plot(pen=pg.mkPen(color=colors_perc[i], width=2), name=f'v_in_{axes[i]}'))
            
            # Specific Force
            self.curves_f_in.append(self.plot_f.plot(pen=pg.mkPen(color=colors_in[i], style=Qt.DashLine, width=1.5), name=f'f_in_{axes[i]}'))
            self.curves_f_perc.append(self.plot_f.plot(pen=pg.mkPen(color=colors_perc[i], width=2), name=f'f_perc_{axes[i]}'))
            self.curves_in_only_f.append(self.plot_in_f.plot(pen=pg.mkPen(color=colors_perc[i], width=2), name=f'f_in_{axes[i]}'))
            
        group_box.setLayout(layout_main)
        return group_box

    @pyqtSlot()
    def toggle_udp(self):
        if self.udp_thread is None or not self.udp_thread.is_running:
            ip = self.ip_input.text()
            try:
                port = int(self.port_input.text())
            except ValueError:
                QMessageBox.warning(self, "Error", "Port phải là một số nguyên.")
                return
                
            self.udp_thread = UDPListenerThread(ip, port)
            self.udp_thread.data_received.connect(self.process_realtime_data)
            self.udp_thread.error_occurred.connect(self.handle_error)
            self.udp_thread.start()
            self.btn_start_udp.setText("Stop Listening")
        else:
            self.udp_thread.stop()
            self.btn_start_udp.setText("Start Listening")
            
    @pyqtSlot(str)
    def handle_error(self, err_msg: str):
        QMessageBox.warning(self, "Error", f"Lỗi: {err_msg}")
        self.btn_start_udp.setText("Start Listening")

    @pyqtSlot(dict)
    def process_realtime_data(self, data: dict):
        v_V = data.get("v_V", [0, 0, 0])
        w_V = data.get("w_V", [0, 0, 0])
        f_V = data.get("f_V", [0, 0, -9.81])
        dw_V = data.get("dw_V", [0, 0, 0])
        
        self.current_t += self.dt
        self.time_data = np.roll(self.time_data, -1)
        self.time_data[-1] = self.current_t
        
        self.v_buffer = np.roll(self.v_buffer, -1, axis=0)
        self.v_buffer[-1] = v_V
        
        self.w_buffer = np.roll(self.w_buffer, -1, axis=0)
        self.w_buffer[-1] = w_V
        
        self.f_buffer = np.roll(self.f_buffer, -1, axis=0)
        self.f_buffer[-1] = f_V
        
        self.dw_buffer = np.roll(self.dw_buffer, -1, axis=0)
        self.dw_buffer[-1] = dw_V
        
        apply_transform = self.cb_apply_transform.isChecked()
        enable_visual = self.cb_enable_visual.isChecked()
        
        v_perc, w_perc, f_perc = self.hpm.process(
            self.v_buffer, self.w_buffer, self.f_buffer, self.dw_buffer, 
            p_V=self.p_V, apply_transform=apply_transform, enable_visual=enable_visual
        )
        
        self.v_perc_buffer = v_perc
        self.w_perc_buffer = w_perc
        self.f_perc_buffer = f_perc
        
        # Cập nhật đồ thị cho cả 3 trục X, Y, Z
        for i in range(3):
            self.curves_w_in[i].setData(self.time_data, self.w_buffer[:, i])
            self.curves_w_perc[i].setData(self.time_data, w_perc[:, i])
            self.curves_in_only_w[i].setData(self.time_data, self.w_buffer[:, i])
            
            self.curves_v_in[i].setData(self.time_data, self.v_buffer[:, i])
            self.curves_v_perc[i].setData(self.time_data, v_perc[:, i])
            self.curves_in_only_v[i].setData(self.time_data, self.v_buffer[:, i])
            
            self.curves_f_in[i].setData(self.time_data, self.f_buffer[:, i])
            self.curves_f_perc[i].setData(self.time_data, f_perc[:, i])
            self.curves_in_only_f[i].setData(self.time_data, self.f_buffer[:, i])

    @pyqtSlot()
    def load_csv(self):
        file_path, _ = QFileDialog.getOpenFileName(self, "Open CSV", "", "CSV Files (*.csv)")
        if file_path:
            try:
                df = pd.read_csv(file_path)
                
                # Cập nhật buffer từ file CSV
                self.time_data = df['Time'].to_numpy()
                self.v_buffer = df[['v_in_x', 'v_in_y', 'v_in_z']].to_numpy()
                self.w_buffer = df[['w_in_x', 'w_in_y', 'w_in_z']].to_numpy()
                self.f_buffer = df[['f_in_x', 'f_in_y', 'f_in_z']].to_numpy()
                self.dw_buffer = df[['dw_in_x', 'dw_in_y', 'dw_in_z']].to_numpy()
                
                # Gọi Evaluator Model
                apply_transform = self.cb_apply_transform.isChecked()
                enable_visual = self.cb_enable_visual.isChecked()
                
                v_perc, w_perc, f_perc = self.hpm.process(
                    self.v_buffer, self.w_buffer, self.f_buffer, self.dw_buffer, 
                    p_V=self.p_V, apply_transform=apply_transform, enable_visual=enable_visual
                )
                
                self.v_perc_buffer = v_perc
                self.w_perc_buffer = w_perc
                self.f_perc_buffer = f_perc
                
                # Plot lên biểu đồ
                for i in range(3):
                    self.curves_w_in[i].setData(self.time_data, self.w_buffer[:, i])
                    self.curves_w_perc[i].setData(self.time_data, w_perc[:, i])
                    self.curves_in_only_w[i].setData(self.time_data, self.w_buffer[:, i])
                    
                    self.curves_v_in[i].setData(self.time_data, self.v_buffer[:, i])
                    self.curves_v_perc[i].setData(self.time_data, v_perc[:, i])
                    self.curves_in_only_v[i].setData(self.time_data, self.v_buffer[:, i])
                    
                    self.curves_f_in[i].setData(self.time_data, self.f_buffer[:, i])
                    self.curves_f_perc[i].setData(self.time_data, f_perc[:, i])
                    self.curves_in_only_f[i].setData(self.time_data, self.f_buffer[:, i])
                
                # Ép đồ thị tự động scale lại khung hình để hiển thị hết dữ liệu CSV
                self.plot_w.autoRange()
                self.plot_v.autoRange()
                self.plot_f.autoRange()
                self.plot_in_w.autoRange()
                self.plot_in_v.autoRange()
                self.plot_in_f.autoRange()
                
                QMessageBox.information(self, "Success", f"Đã hiển thị {len(df)} dòng dữ liệu từ {file_path}.")
            except Exception as e:
                QMessageBox.warning(self, "Error", f"Lỗi đọc file: {str(e)}")

    @pyqtSlot()
    def export_results(self):
        file_path, _ = QFileDialog.getSaveFileName(self, "Export CSV", "results.csv", "CSV Files (*.csv)")
        if file_path:
            try:
                df = pd.DataFrame({
                    "Time": self.time_data,
                    "v_in_x": self.v_buffer[:, 0], "v_in_y": self.v_buffer[:, 1], "v_in_z": self.v_buffer[:, 2],
                    "w_in_x": self.w_buffer[:, 0], "w_in_y": self.w_buffer[:, 1], "w_in_z": self.w_buffer[:, 2],
                    "f_in_x": self.f_buffer[:, 0], "f_in_y": self.f_buffer[:, 1], "f_in_z": self.f_buffer[:, 2],
                    "v_perc_x": self.v_perc_buffer[:, 0], "v_perc_y": self.v_perc_buffer[:, 1], "v_perc_z": self.v_perc_buffer[:, 2],
                    "w_perc_x": self.w_perc_buffer[:, 0], "w_perc_y": self.w_perc_buffer[:, 1], "w_perc_z": self.w_perc_buffer[:, 2],
                    "f_perc_x": self.f_perc_buffer[:, 0], "f_perc_y": self.f_perc_buffer[:, 1], "f_perc_z": self.f_perc_buffer[:, 2],
                })
                df.to_csv(file_path, index=False)
                QMessageBox.information(self, "Success", f"Xuất file thành công: {file_path}")
            except Exception as e:
                QMessageBox.warning(self, "Error", f"Không thể xuất file: {str(e)}")

    def closeEvent(self, event):
        if self.udp_thread and self.udp_thread.is_running:
            self.udp_thread.stop()
        event.accept()

if __name__ == '__main__':
    app = QApplication(sys.argv)
    window = Dashboard()
    window.show()
    sys.exit(app.exec_())
