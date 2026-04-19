import sys
import re
import json
import csv
import subprocess
import threading
import time
import webbrowser
import os
from datetime import datetime
from typing import Optional
from PyQt5.QtWidgets import ( QMainWindow, QApplication, QVBoxLayout, QHBoxLayout, QPushButton, QHeaderView,QWidget,
                             QLabel, QTextEdit, QLineEdit, QDialog, QMessageBox,QTableWidget,QTableWidgetItem, QScrollArea, QFrame, QGridLayout, QFormLayout, QFileDialog, QShortcut, QAbstractItemView, QSizePolicy)
from PyQt5.QtGui import QKeySequence, QIcon, QPixmap, QPainter, QPen, QColor, QFont
from PyQt5.QtCore import QFile, QTextStream, Qt, pyqtSignal, QObject, QThread, QTimer, QRectF

class CircularGauge(QWidget):
    def __init__(self, title="Gauge", max_value=1.0, parent=None):
        super().__init__(parent)
        self.title = title
        self.max_value = float(max_value)
        self.value = 0.0
        self.setMinimumSize(120, 120)

    def set_value(self, val):
        self.value = float(val)
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        rect = self.rect()
        width = rect.width()
        height = rect.height()
        size = min(width, height) - 20
        
        # Center the gauge
        gauge_rect = QRectF((width - size) / 2, (height - size) / 2, size, size)

        # Draw Background Arc
        pen_bg = QPen(QColor("#3a3a55"))
        pen_bg.setWidth(10)
        pen_bg.setCapStyle(Qt.RoundCap)
        painter.setPen(pen_bg)
        painter.drawArc(gauge_rect, 225 * 16, -270 * 16) # Start at bottom-left, span 270 degrees

        # Calculate foreground arc and color
        ratio = 0 if self.max_value <= 0 else self.value / self.max_value
        capped_ratio = min(ratio, 1.0) # Cap the visual ratio at 100%
        span_angle = -int(capped_ratio * 270 * 16)
        
        # Color gradient logic: green->yellow->red based on true ratio
        if ratio < 0.3:
            color = QColor("#00e676") # Green
        elif ratio < 0.7:
            color = QColor("#ffb74d") # Orange
        else:
            color = QColor("#ff5252") # Red
        
        pen_fg = QPen(color)
        pen_fg.setWidth(10)
        pen_fg.setCapStyle(Qt.RoundCap)
        painter.setPen(pen_fg)
        if span_angle != 0:
            painter.drawArc(gauge_rect, 225 * 16, span_angle)

        # Draw Value Text
        painter.setPen(QColor("#ffffff"))
        font = QFont("Arial", 16, QFont.Bold)
        painter.setFont(font)
        painter.drawText(gauge_rect, Qt.AlignCenter, f"{int(self.value)}")
        
        # Draw Title
        font_title = QFont("Arial", 10)
        painter.setFont(font_title)
        painter.drawText(QRectF(gauge_rect.x(), gauge_rect.bottom() - 10, gauge_rect.width(), 20), Qt.AlignCenter, self.title)

        painter.end()
from connect_database import MasterDeviceDB, StatusDeviceDB
from sidebar_ui import Ui_MainWindow
import mysql.connector
# ======================== Ping Result Dialog ========================
class SaveDeviceDialog(QDialog):
    def __init__(self, parent=None):
        super(SaveDeviceDialog, self).__init__(parent)
        self.setWindowTitle("Tambah Data Master Device")
        self.setFixedSize(400, 300)
        self.setStyleSheet("background-color: #252537; color: white;")
        layout = QFormLayout(self)
        
        self.input_device = QLineEdit()
        self.input_distrik = QLineEdit()
        self.input_ip = QLineEdit()
        self.input_unit = QLineEdit()
        self.input_power = QLineEdit()
        
        for widget in (self.input_device, self.input_distrik, self.input_ip, self.input_unit, self.input_power):
            widget.setStyleSheet("background-color: #1e1e2f; border: 1px solid #3f3f5c; padding: 5px; border-radius: 4px;")
            
        layout.addRow("Device Number:", self.input_device)
        layout.addRow("Distrik:", self.input_distrik)
        layout.addRow("IP Address:", self.input_ip)
        layout.addRow("Unit Number:", self.input_unit)
        layout.addRow("Source Power:", self.input_power)
        
        btn_layout = QHBoxLayout()
        self.save_btn = QPushButton("Submit")
        self.save_btn.setStyleSheet("background-color: #4CAF50; color: white; padding: 8px; border-radius: 5px; font-weight: bold;")
        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.setStyleSheet("background-color: #f44336; color: white; padding: 8px; border-radius: 5px; font-weight: bold;")
        
        btn_layout.addWidget(self.save_btn)
        btn_layout.addWidget(self.cancel_btn)
        layout.addRow(btn_layout)

        self.save_btn.clicked.connect(self.accept)
        self.cancel_btn.clicked.connect(self.reject)

    def get_data(self):
        return (
            self.input_device.text().strip(),
            self.input_distrik.text().strip(),
            self.input_ip.text().strip(),
            self.input_unit.text().strip(),
            self.input_power.text().strip()
        )

class PingCard(QFrame):
    def __init__(self, ip_address, unit, parent=None):
        super().__init__(parent)
        self.ip_address = ip_address
        self.unit = unit
        self.setObjectName("ping_card")
        self.layout = QHBoxLayout(self)
        self.layout.setContentsMargins(10, 2, 10, 2) # Margins kiri, atas, kanan, bawah
        self.layout.setSpacing(5)

        # Label for unit and IP
        self.unit_label = QLabel(f"{unit} ({ip_address})", self)
        self.unit_label.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.TextSelectableByKeyboard)
        # Font is made bolder/larger for the ping result
        self.ping_time_label = QLabel("Pinging...", self)
        self.ping_time_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.ping_time_label.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.TextSelectableByKeyboard)
        self.ping_time_label.setFixedWidth(75)

        self.copy_btn = QPushButton("Copy")
        self.copy_btn.setFixedSize(65, 24)
        self.copy_btn.setStyleSheet("""
            QPushButton {
                background-color: #5c5c6d; 
                color: white; 
                border-radius: 4px;
                font-family: 'Segoe UI', Arial, sans-serif;
                font-size: 10px;
                font-weight: bold;
                padding: 0 4px;
            }
            QPushButton:hover {
                background-color: #4a4a58;
            }
        """)
        self.copy_btn.clicked.connect(self.copy_ip)

        self.check_btn = QPushButton("Ping -t")
        self.check_btn.setFixedSize(70, 24)
        self.check_btn.setStyleSheet("""
            QPushButton {
                background-color: #5c5c6d; 
                color: white; 
                border-radius: 4px;
                font-family: 'Segoe UI', Arial, sans-serif;
                font-size: 10px;
                font-weight: bold;
                padding: 0 4px;
            }
            QPushButton:hover {
                background-color: #4a4a58;
            }
        """)
        self.check_btn.clicked.connect(self.check_ip_cmd)

        self.layout.addWidget(self.unit_label)
        self.layout.addStretch()
        self.layout.addWidget(self.copy_btn)
        self.layout.addWidget(self.check_btn)
        self.layout.addWidget(self.ping_time_label)

        # Set initial style
        self.setFrameShape(QFrame.StyledPanel)
        self.setProperty("pingState", "idle")
        self.setFixedHeight(34)

    def update_result(self, ping_time):
        """Update the ping result"""
        if ping_time == "Failed":
            self.ping_time_label.setText("Failed")
            self.setProperty("pingState", "failed")
        else:
            self.ping_time_label.setText(f"{ping_time} ms")
            if ping_time < 100:
                self.setProperty("pingState", "success")
            elif 100 <= ping_time <= 200:
                self.setProperty("pingState", "warning")
            else:
                self.setProperty("pingState", "failed")
                
        self.style().unpolish(self)
        self.style().polish(self)

    def copy_ip(self):
        """Copy IP to clipboard"""
        clipboard = QApplication.clipboard()
        clipboard.setText(self.ip_address)

    def check_ip_cmd(self):
        """Open command prompt to run continuous ping -t"""
        import os
        os.system(f"start cmd /k ping {self.ip_address} -t")

class PingThread(QThread):
    result_signal = pyqtSignal(str, float)  # Signal untuk mengirim hasil ke main thread
    finished_signal = pyqtSignal()  # Sinyal untuk menandakan bahwa thread sudah selesai

    def __init__(self, ip_address, parent=None):
        super().__init__(parent)
        self.ip_address = ip_address
        self.process: Optional[subprocess.Popen] = None
        self._is_stopped = False

    def run(self):
        """Lakukan ping di thread terpisah"""
        # Pada Windows, gunakan 'ping -n 4'. Pada Unix, '-c 4'
        cmd = ["ping", "-n", "4", self.ip_address]
        
        try:
            # Gunakan creationflags=subprocess.CREATE_NO_WINDOW agar prompt tidak muncul pop-up
            creation_flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0x08000000) if sys.platform == 'win32' else 0
            self.process = subprocess.Popen(
                cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                creationflags=creation_flags
            )
            stdout, stderr = self.process.communicate()
            
            if self._is_stopped:
                # Thread was stopped manually
                self.result_signal.emit("failed", 0)
            elif stderr:
                self.result_signal.emit("failed", 0)
            else:
                ping_time = self.extract_ping_time(stdout.decode('utf-8', errors='ignore'))
                if ping_time is not None:
                    self.result_signal.emit("success", ping_time)
                else:
                    self.result_signal.emit("failed", 0)
        except Exception as e:
            if not self._is_stopped:
                self.result_signal.emit("failed", 0)

        # Mengirim sinyal finished_signal ketika thread selesai
        self.finished_signal.emit()

    def stop(self):
        """Hentikan manual subprocess jika sedang berjalan"""
        self._is_stopped = True
        if self.process:
            try:
                self.process.terminate()
            except:
                pass

    def extract_ping_time(self, ping_output):
        """Ekstrak waktu ping (dalam ms) dari output"""
        match = re.search(r'(?:time|waktu)[=<](\d+)(?:\.\d+)? ?ms', ping_output, re.IGNORECASE)
        if match:
            return float(match.group(1))
        return None

class ConvertThread(QThread):
    finished_signal = pyqtSignal(list, list)

    def __init__(self, raw_text, converter_func, db, parent=None):
        super().__init__(parent)
        self.raw_text = raw_text
        self.converter_func = converter_func
        self.db = db

    def run(self):
        extracted_data = self.converter_func(self.raw_text)
        if not extracted_data:
            self.finished_signal.emit([], [])
            return
            
        candidate_targets = []
        all_devices = self.db.get_all()
        db_map = {str(d.get('unitno', '')).strip().upper(): d.get('deviceip') for d in all_devices}

        for item in extracted_data:
            unit = item['unit']
            ip = item['ip']
            
            if ip:
                candidate_targets.append({'unit': unit, 'ip': ip, 'source': 'Teks'})
            else:
                ip_address = db_map.get(str(unit).strip().upper())
                if ip_address:
                    candidate_targets.append({'unit': unit, 'ip': ip_address, 'source': 'DB'})
                else:
                    candidate_targets.append({'unit': unit, 'ip': None, 'source': 'Not Found'})

        active_targets = []
        found_logs = []
        seen_ips = set()
        seen_units = set()

        candidate_targets.sort(key=lambda x: (x['unit'] == "Unknown Unit", x['ip'] is None))

        for ct in candidate_targets:
            unit = ct['unit']
            ip = ct['ip']
            source = ct['source']

            if ip is None:
                if unit not in seen_units:
                    found_logs.append(f"{unit}: IP Tidak Ditemukan!")
                    seen_units.add(unit)
                continue

            if ip not in seen_ips and unit not in seen_units:
                active_targets.append({'unit': unit, 'ip': ip})
                found_logs.append(f"{unit}: {ip} (Dari {source})")
                seen_ips.add(ip)
                if unit != "Unknown Unit":
                    seen_units.add(unit)
                    
        self.finished_signal.emit(active_targets, found_logs)

class WebOpenerThread(QThread):
    progress_signal = pyqtSignal(int, str, str) # index, ip, status
    finished_signal = pyqtSignal()

    def __init__(self, targets, url_format, parent=None):
        super().__init__(parent)
        self.targets = targets
        self.url_format = url_format
        self._is_stopped = False

    def run(self):
        for i, target in enumerate(self.targets):
            if self._is_stopped:
                break
            ip = target['ip']
            url = self.url_format.replace("{IP}", ip)
            self.progress_signal.emit(i, ip, f"Opening: {url}")
            webbrowser.open(url)
            time.sleep(1) 
            
        self.finished_signal.emit()

    def stop(self):
        self._is_stopped = True

class DashboardWorker(QThread):
    finished_signal = pyqtSignal(dict)
    
    def __init__(self, status_db, parent=None):
        super().__init__(parent)
        self.status_db = status_db
        
    def run(self):
        try:
            data = self.status_db.get_dashboard_data()
            self.finished_signal.emit(data)
        except Exception:
            self.finished_signal.emit({})

#+++++++++++INIT PROGRAM++++++++++++++++
class MainWindow(QMainWindow):
    ping_result_signal = pyqtSignal(str, float)
    def __init__(self):
        super(MainWindow, self).__init__()

        self.ui = Ui_MainWindow()
        self.ui.setupUi(self)
        self.setWindowTitle("MH02 tools")

        #database   
        self.db = MasterDeviceDB()
        self.status_db = StatusDeviceDB()

        # Default UI state
        self.ui.full_menu_widget.hide()
        self.ui.icon_only_widget.show()
        self.ui.stackedWidget.setCurrentIndex(0)
        self.ui.dashboard_monitoring_btn_1.setChecked(True)
        
        self.init_dashboard_page()
        # Setup dashboard page
        self.setup_dashboard_ui()
        self.setup_master_device_page()
        self.setup_ping_tools_page()
        self.setup_manyweb_ui()
        self.json_convert_page()
        self.ping_result_signal.connect(self.update_ping_result)
        self.ui.stackedWidget.currentChanged.connect(self.update_main_title)
        
    def update_main_title(self, index):
        title_map = {
            0: "DASHBOARD MONITORING",
            1: "DATA STATUS DEVICE",
            2: "UNIT FILTER",
            3: "PING TOOLS",
            4: "MANYWEB",
            5: "JSON FORMAT"
        }
        # Default to empty if out of bounds, or specific label
        title = title_map.get(index, "COMING SOON")
        self.ui.main_title_label.setText(title)
        
    # ================= MASTER DEVICE =================    
    def setup_master_device_page(self):
        master_page = self.ui.page
        layout = master_page.layout()

        if hasattr(self, "device_table"):
            return

        # Adjust layout margin to be flush with the top, but keep left/right spacing
        layout.setContentsMargins(15, 0, 15, 0)
        layout.setHorizontalSpacing(10)
        layout.setVerticalSpacing(5)
        
        # Hide the empty label taking up top space
        if hasattr(self.ui, 'label_4'):
            self.ui.label_4.hide()

        # ================= TITLE (Moved to Header) =================

        # ================= SEARCH =================
        search_layout = QHBoxLayout()
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Global Search in all columns...")
        self.search_input.setObjectName("search_input")
        self.search_btn = QPushButton("Search")
        self.search_btn.setObjectName("save_btn") # reusing style
        self.search_btn.setFixedWidth(120)
        
        self.row_count_label = QLabel("Total: 0 rows")
        self.row_count_label.setObjectName("row_count_label")
        
        self.loading_label = QLabel("Tunggu bentar, lagi loading data...")
        self.loading_label.setStyleSheet("color: #ff9800; font-weight: bold; font-style: italic;")
        self.loading_label.hide() # Disembunyikan secara default
        
        search_layout.addWidget(self.search_input)
        search_layout.addWidget(self.search_btn)
        search_layout.addWidget(self.loading_label)
        search_layout.addWidget(self.row_count_label)
        layout.addLayout(search_layout, 1, 0)

        # ================= FORM INPUT =================
        form_layout = QHBoxLayout()
        self.input_unitno = QLineEdit()
        self.input_unitno.setPlaceholderText("Filter: Unit No")

        self.input_deviceid = QLineEdit()
        self.input_deviceid.setPlaceholderText("Filter: Device ID")

        self.input_deviceip = QLineEdit()
        self.input_deviceip.setPlaceholderText("Filter: Device IP")

        self.input_lastconnection = QLineEdit()
        self.input_lastconnection.setPlaceholderText("Filter: Last Connection")

        self.input_online_status = QLineEdit()
        self.input_online_status.setPlaceholderText("Filter: Online Status")
        
        self.input_lastlat = QLineEdit()
        self.input_lastlat.setPlaceholderText("Filter: Last Lat")
        
        self.input_lastlon = QLineEdit()
        self.input_lastlon.setPlaceholderText("Filter: Last Lon")
        
        self.input_lastspeed = QLineEdit()
        self.input_lastspeed.setPlaceholderText("Filter: Last Speed")
        
        self.input_rpm = QLineEdit()
        self.input_rpm.setPlaceholderText("Filter: RPM")
        
        self.input_frontcamstatus = QLineEdit()
        self.input_frontcamstatus.setPlaceholderText("Filter: Front Cam")
        
        self.input_cabincamstatus = QLineEdit()
        self.input_cabincamstatus.setPlaceholderText("Filter: Cabin Cam")
        
        self.input_lasthm = QLineEdit()
        self.input_lasthm.setPlaceholderText("Filter: Last HM")
        
        self.input_freespacestatus = QLineEdit()
        self.input_freespacestatus.setPlaceholderText("Filter: Free Space")

        # Grouping inputs into exactly 2 rows (7 and 6 fields)
        form_layout_1 = QHBoxLayout()
        form_layout_1.addWidget(self.input_unitno)
        form_layout_1.addWidget(self.input_deviceid)
        form_layout_1.addWidget(self.input_deviceip)
        form_layout_1.addWidget(self.input_lastconnection)
        form_layout_1.addWidget(self.input_online_status)
        form_layout_1.addWidget(self.input_lastlat)
        form_layout_1.addWidget(self.input_lastlon)

        form_layout_2 = QHBoxLayout()
        form_layout_2.addWidget(self.input_lastspeed)
        form_layout_2.addWidget(self.input_rpm)
        form_layout_2.addWidget(self.input_frontcamstatus)
        form_layout_2.addWidget(self.input_cabincamstatus)
        form_layout_2.addWidget(self.input_lasthm)
        form_layout_2.addWidget(self.input_freespacestatus)

        layout.addLayout(form_layout_1, 2, 0)
        layout.addLayout(form_layout_2, 3, 0)

        # ================= BUTTONS =================
        button_layout = QHBoxLayout()

        self.reload_btn = QPushButton("Reload")
        self.reload_btn.setObjectName("reload_btn")

        button_layout.addWidget(self.reload_btn)

        layout.addLayout(button_layout, 5, 0)

        # ================= TABLE =================
        self.device_table = QTableWidget()
        self.device_table.setObjectName("master_table")
        self.device_table.setColumnCount(13)
        self.device_table.setHorizontalHeaderLabels([
            "Unit No",
            "Device ID",
            "Device IP",
            "Last Connection",
            "Online Status",
            "Last Lat",
            "Last Lon",
            "Last Speed",
            "RPM",
            "Front Cam Status",
            "Cabin Cam Status",
            "Last HM",
            "Free Space Status"
        ])

        self.device_table.setAlternatingRowColors(False)
        #self.device_table.setSortingEnabled()
        self.device_table.horizontalHeader().setStretchLastSection(True)
        self.device_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)

        layout.addWidget(self.device_table, 6, 0)
        layout.setRowStretch(6, 1)

        # ================= LOAD DATA =================
        self.load_master_data()

        # ================= CONNECT =================
        self.search_btn.clicked.connect(self.perform_advanced_search)
        self.search_input.returnPressed.connect(self.perform_advanced_search)
        self.reload_btn.clicked.connect(self.load_master_data)

        # Copy Shortcut
        self.copy_shortcut = QShortcut(QKeySequence.Copy, self.device_table)
        self.copy_shortcut.activated.connect(self.copy_table_selection)

    def copy_table_selection(self):
        selection = self.device_table.selectedIndexes()
        if not selection:
            return
            
        # Group by row to ensure robust formatting
        rows = {}
        for idx in selection:
            if self.device_table.isRowHidden(idx.row()) or self.device_table.isColumnHidden(idx.column()):
                continue
            if idx.row() not in rows:
                rows[idx.row()] = {}
            rows[idx.row()][idx.column()] = self.device_table.item(idx.row(), idx.column())

        copy_text = ""
        for row in sorted(rows.keys()):
            row_text = []
            for col in sorted(rows[row].keys()):
                item = rows[row][col]
                row_text.append(item.text() if item else "")
            copy_text += "\t".join(row_text) + "\r\n"
        
        QApplication.clipboard().setText(copy_text.strip('\r\n'))
    def populate_device_table(self, dict_rows):
        self.device_table.setSortingEnabled(False)
        self.device_table.setRowCount(0)
        total_rows = len(dict_rows)
        self.device_table.setRowCount(total_rows)
        
        # Update text label jumlah baris
        if hasattr(self, 'row_count_label'):
            self.row_count_label.setText(f"Total: {total_rows} rows")

        for row_index, row_data in enumerate(dict_rows):
            self.device_table.setItem(row_index, 0, QTableWidgetItem(str(row_data.get('unitno', ''))))
            self.device_table.setItem(row_index, 1, QTableWidgetItem(str(row_data.get('deviceid', ''))))
            self.device_table.setItem(row_index, 2, QTableWidgetItem(str(row_data.get('deviceip', ''))))
            self.device_table.setItem(row_index, 3, QTableWidgetItem(str(row_data.get('lastconnection', ''))))
            self.device_table.setItem(row_index, 4, QTableWidgetItem(str(row_data.get('online_status', ''))))
            self.device_table.setItem(row_index, 5, QTableWidgetItem(str(row_data.get('lastlat', ''))))
            self.device_table.setItem(row_index, 6, QTableWidgetItem(str(row_data.get('lastlon', ''))))
            self.device_table.setItem(row_index, 7, QTableWidgetItem(str(row_data.get('lastspeed', ''))))
            self.device_table.setItem(row_index, 8, QTableWidgetItem(str(row_data.get('rpm', ''))))
            self.device_table.setItem(row_index, 9, QTableWidgetItem(str(row_data.get('frontcamstatus', ''))))
            self.device_table.setItem(row_index, 10, QTableWidgetItem(str(row_data.get('cabincamstatus', ''))))
            self.device_table.setItem(row_index, 11, QTableWidgetItem(str(row_data.get('lasthm', ''))))
            self.device_table.setItem(row_index, 12, QTableWidgetItem(str(row_data.get('freespacestatus', ''))))

        for row in range(self.device_table.rowCount()):
            self.device_table.setRowHidden(row, False)
            
        self.device_table.setSortingEnabled(True)

    def load_master_data(self):
        try:
            inputs_to_clear = [
                self.search_input, self.input_unitno, self.input_deviceid, 
                self.input_deviceip, self.input_lastconnection, self.input_online_status, 
                self.input_lastlat, self.input_lastlon, self.input_lastspeed, 
                self.input_rpm, self.input_frontcamstatus, self.input_cabincamstatus, 
                self.input_lasthm, self.input_freespacestatus
            ]
            for inp in inputs_to_clear:
                inp.blockSignals(True)
                inp.clear()
                inp.blockSignals(False)
            
            rows = self.status_db.get_all()
            self.populate_device_table(rows)
        except Exception as e:
            QMessageBox.critical(self, "Database Error", str(e))

    def perform_advanced_search(self):
        # 1. Tampilkan label loading dan paksa UI untuk memproses gambar
        self.loading_label.show()
        self.search_btn.setEnabled(False)
        QApplication.processEvents() # Paksa PyQt me-render tulisan loading sebelum freeeze query database

        global_kw = self.search_input.text().strip()
        unitno = self.input_unitno.text().strip()
        deviceid = self.input_deviceid.text().strip()
        deviceip = self.input_deviceip.text().strip()
        lastconnection = self.input_lastconnection.text().strip()
        online_status = self.input_online_status.text().strip()
        lastlat = self.input_lastlat.text().strip()
        lastlon = self.input_lastlon.text().strip()
        lastspeed = self.input_lastspeed.text().strip()
        rpm = self.input_rpm.text().strip()
        frontcamstatus = self.input_frontcamstatus.text().strip()
        cabincamstatus = self.input_cabincamstatus.text().strip()
        lasthm = self.input_lasthm.text().strip()
        freespacestatus = self.input_freespacestatus.text().strip()

        try:
            # 2. Jalankan Query berat
            rows = self.status_db.advanced_search(
                global_kw, unitno, deviceid, deviceip, lastconnection,
                online_status, lastlat, lastlon, lastspeed, rpm,
                frontcamstatus, cabincamstatus, lasthm, freespacestatus
            )
            # 3. Masukkan ke tabel
            self.populate_device_table(rows)
        except Exception as e:
            QMessageBox.critical(self, "Search Error", str(e))
        finally:
            # 4. Sembunyikan label loading paska sukses/gagal
            self.loading_label.hide()
            self.search_btn.setEnabled(True)


    # ================= UNIT FILTER =================

    def setup_dashboard_ui(self):
        dashboard_page = self.ui.page_2
        
        # Clear existing layout (gridLayout_3) to prevent conflicts
        if dashboard_page.layout() is not None:
            old_layout = dashboard_page.layout()
            while old_layout.count():
                child = old_layout.takeAt(0)
                if child.widget():
                    child.widget().deleteLater()
            QWidget().setLayout(old_layout) # Destroys the old layout
            
        main_layout = QVBoxLayout(dashboard_page)

        # Tambahkan margin atas agar tidak terlalu mepet dengan judul header
        main_layout.setContentsMargins(20, 20, 20, 15)
        
        wrapper_widget = QWidget()
        wrapper_widget.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        
        layout = QVBoxLayout(wrapper_widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(5) 
        main_layout.addWidget(wrapper_widget)

        if hasattr(self, "input_text"):
            # just clear it out if it already had widgets and recreate
            pass

        # ===== Title (Moved to Header) =====

        self.input_text = QTextEdit()
        self.input_text.setObjectName("dashboard_input")
        self.input_text.setPlaceholderText("Paste laporan unit di sini...")
        self.input_text.setFixedHeight(150)
        layout.addWidget(self.input_text)

        # ===== Button Layout =====
        button_layout = QHBoxLayout()

        self.convert_btn = QPushButton("Convert")
        self.convert_btn.setObjectName("convert_btn")
        self.convert_btn.setMinimumHeight(35)
        button_layout.addWidget(self.convert_btn)

        self.clear_btn = QPushButton("Clear All")
        self.clear_btn.setObjectName("clear_btn")
        self.clear_btn.setMinimumHeight(35)
        button_layout.addWidget(self.clear_btn)

        layout.addLayout(button_layout)

        self.output_box = QTextEdit()
        self.output_box.setObjectName("dashboard_output")
        self.output_box.setReadOnly(True)
        self.output_box.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        layout.addWidget(self.output_box)

        layout.addLayout(button_layout)
        layout.addStretch(1)

        # ===== Connect =====
        self.ui.dashboard_monitoring_btn_1.clicked.connect(self.on_dashboard_monitoring_btn_toggled)
        self.ui.dashboard_monitoring_btn_2.clicked.connect(self.on_dashboard_monitoring_btn_toggled)
        
        self.ui.home_btn_1.clicked.connect(self.on_home_btn_toggled)
        self.ui.home_btn_2.clicked.connect(self.on_home_btn_toggled)
        self.convert_btn.clicked.connect(self.convert_value)
        self.clear_btn.clicked.connect(self.clear_all)


    def convert_value(self):
        text = self.input_text.toPlainText().strip()

        if not text:
            self.output_box.setText("Masukkan text terlebih dahulu")
            return

        # Ambil semua kode huruf kapital + angka
        units = re.findall(r'\b[A-Z]+\d+\b', text)

        # Prefix yang diperbolehkan
        allowed_prefix = ("FT", "DT", "CT", "PT", "PM", "ST", "LD", "LO", "HM")

        # Filter hanya yang prefix-nya sesuai dan hilangkan duplikat dengan mempertahankan urutan
        filtered_units = []
        for u in units:
            if u.startswith(allowed_prefix) and u not in filtered_units:
                filtered_units.append(u)

        if filtered_units:
            result = "\n".join(filtered_units)
            self.output_box.setText(result)
        else:
            self.output_box.setText("Tidak ditemukan unit yang sesuai")
            
    def clear_all(self):
        self.input_text.clear()
        self.output_box.clear()

# ================= DEV PING TOOLS ====================
    def setup_ping_tools_page(self):
        """Set up Ping Tools page with raw text input and ping test button"""
        ping_page = self.ui.page_3  # Using page_3 for Ping Tools
        layout = ping_page.layout()

        # Label for Ping Tools page
        label = QLabel("Ping Tools - Raw Text Input", ping_page)
        label.setAlignment(Qt.AlignCenter)  # Aligning the label in the center
        layout.addWidget(label)

        # Input for raw sentence (Unit)
        self.raw_input = QLineEdit(self)
        self.raw_input.setPlaceholderText("Enter unit to ping (e.g., FT123)")
        layout.addWidget(self.raw_input)

        # Button to process the raw input and get IP
        self.convert_button = QPushButton("Convert and Find Unit", self)
        layout.addWidget(self.convert_button)

        # Output text area for the unit result
        self.unit_output_label = QLabel("Detected Unit: None", self)
        layout.addWidget(self.unit_output_label)

        # Ping Test Button
        self.ping_button = QPushButton("Ping Test", self)
        layout.addWidget(self.ping_button)

        # Output text area for ping results
        self.ping_result = QTextEdit(self)
        self.ping_result.setReadOnly(True)
        layout.addWidget(self.ping_result)

        # Add color card to show ping status
        self.ping_cards_layout = QVBoxLayout()
        self.ping_cards_widget = QWidget(self)
        self.ping_cards_widget.setLayout(self.ping_cards_layout)
        layout.addWidget(self.ping_cards_widget)

        # Connect the buttons
        self.convert_button.clicked.connect(self.convert_and_find_unit)
        self.ping_button.clicked.connect(self.ping_test)

    def convert_and_find_unit(self):
        """Converts raw text to unit and fetches IP from the database"""
        raw_text = self.raw_input.text().strip()

        if not raw_text:
            QMessageBox.warning(self, "Input Error", "Please enter a raw sentence.")
            return

        unit = self.convert(raw_text)
        if not unit:
            self.unit_output_label.setText("Detected Unit: None")
            QMessageBox.warning(self, "Conversion Error", "No valid unit found in the input.")
            return

        # Update output label with the detected unit
        self.unit_output_label.setText(f"Detected Unit: {unit}")

        # Fetch IP address for the unit from the database
        device_data = self.status_db.advanced_search("", unit, "", "", "", "", "", "", "", "", "", "", "", "")
        if not device_data:
            QMessageBox.warning(self, "IP Not Found", f"No IP found for unit: {unit}")
            return

        ip_address = device_data[0]['deviceip']
        self.ping_result.setText(f"IP found: {ip_address}\nReady to Ping...")

    def convert(self, raw_text):
        """Convert raw text to unit using regex"""
        units = re.findall(r'\b[A-Z]+\d+\b', raw_text)
        allowed_prefix = ("FT", "DT", "CT", "PT", "PM", "ST", "LD", "LO", "HM")

        # Filter valid units by prefix and remove duplicates while preserving order
        filtered_units = []
        for u in units:
            if u.startswith(allowed_prefix) and u not in filtered_units:
                filtered_units.append(u)
                
        if filtered_units:
            return filtered_units[0]  # Return the first valid unit found
        return None

    def ping_test(self):
        # Check if unit is detected before pinging
        if "Detected Unit: None" in self.unit_output_label.text():
            QMessageBox.warning(self, "Error", "Please convert raw text to detect a unit first.")
            return

        # Get the IP from the label (this should be updated after convert)
        unit = self.unit_output_label.text().split(": ")[1]

        # Perform the ping operation
        device_data = self.status_db.advanced_search("", unit, "", "", "", "", "", "", "", "", "", "", "", "")
        if not device_data:
            QMessageBox.warning(self, "IP Not Found", f"No IP found for unit: {unit}")
            return

        ip_address = device_data[0]['deviceip']
        self.ping_result.setText(f"IP found: {ip_address}\nReady to Ping...")

        # Create the ping thread and start it
        self.ping_thread = PingThread(ip_address, parent=self)
        self.ping_thread.result_signal.connect(self.update_ping_result)
        self.ping_thread.finished.connect(self.on_ping_thread_finished)  # Handle thread finished
        self.ping_thread.start()

    def on_ping_thread_finished(self):
        """Called when the ping thread is finished"""
        print("Ping thread has finished.")
        # Optionally do any final cleanup or UI updates after the thread completes.
        pass

    def update_ping_result(self, result, ping_time):
        """Handle the result and update the UI with the ping result"""
        ip_address = self.ping_result.toPlainText().split('\n')[0].replace("IP found: ", "")
        unit = self.unit_output_label.text().replace("Detected Unit: ", "")
        ping_card = PingCard(ip_address, unit, self)
        self.ping_cards_layout.addWidget(ping_card)

        if result == "success":
            # Update the result with ping time
            ping_card.update_result(ping_time)
        else:
            ping_card.update_result("Failed")

    def setup_ping_tools_page(self):
        """Menyiapkan halaman Ping Tools dengan input raw text dan tombol ping test untuk multiple unit"""
        ping_page = self.ui.page_3
        # Use existing layout from the UI file
        main_layout = ping_page.layout()
        if main_layout is None:
            main_layout = QVBoxLayout(ping_page)
        else:
            # Clear old widgets setup to prevent duplicates
            while main_layout.count():
                child = main_layout.takeAt(0)
                if child.widget():
                    child.widget().deleteLater()

        # Atur margin halaman utama agar mepet atas
        main_layout.setContentsMargins(20, 0, 20, 15)
        
        # Create a wrapping layout (VBox) instead of directly using the UI designer's grid layout
        wrapper_widget = QWidget()
        layout = QVBoxLayout(wrapper_widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(5) # Set spacing default untuk seluruh layout page 3 jadi mepet
        main_layout.addWidget(wrapper_widget)

    # Label moved to header

        # Membuat layout sejajar (kiri-kanan) untuk input dan output text area
        text_areas_layout = QHBoxLayout()
        text_areas_layout.setContentsMargins(0,0,0,0)
        text_areas_layout.setSpacing(10)

        # Input untuk raw text (Kiri)
        raw_input_layout = QVBoxLayout()
        raw_input_layout.setContentsMargins(0,0,0,0)
        raw_input_layout.setSpacing(0)
        raw_label = QLabel("Paste Raw Text:")
        raw_label.setObjectName("ping_tools_label")
        self.raw_input = QTextEdit(self)
        self.raw_input.setObjectName("ping_tools_input")
        self.raw_input.setPlaceholderText("Paste raw text...")
        self.raw_input.setFixedHeight(130) # Kotak diperbesar lagi
        raw_input_layout.addWidget(raw_label)
        raw_input_layout.addWidget(self.raw_input)
        text_areas_layout.addLayout(raw_input_layout)

        # Output area untuk hasil convert (Kanan)
        result_output_layout = QVBoxLayout()
        result_output_layout.setContentsMargins(0,0,0,0)
        result_output_layout.setSpacing(2)
        self.unit_output_label = QLabel("Unit Terdeteksi: 0 unit")
        self.unit_output_label.setObjectName("ping_tools_label")
        self.ping_result = QTextEdit(self)
        self.ping_result.setObjectName("ping_tools_output")
        self.ping_result.setReadOnly(True)
        self.ping_result.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.TextSelectableByKeyboard)
        self.ping_result.setFixedHeight(130) # Kotak diperbesar lagi
        result_output_layout.addWidget(self.unit_output_label)
        result_output_layout.addWidget(self.ping_result)
        text_areas_layout.addLayout(result_output_layout)

        # Tambahkan layout text area ke layout utama
        layout.addLayout(text_areas_layout)

        # Tombol Convert
        self.convert_button = QPushButton("Convert dan Temukan Unit", self)
        self.convert_button.setObjectName("convert_button")
        layout.addWidget(self.convert_button)

        # Tombol Ping & Stop Ping
        btn_layout = QHBoxLayout()
        self.ping_button = QPushButton("Ping Test", self)
        self.ping_button.setStyleSheet("""
            QPushButton { background-color: #22a06b; color: white; font-weight: bold; font-size: 13px; font-family: 'Segoe UI', Arial, sans-serif; border-radius: 8px; padding: 8px 16px; margin: 0; }
            QPushButton:hover { background-color: #177a4e; }
        """)
        self.loop_ping_btn = QPushButton("Loop Ping (3s)", self)
        self.loop_ping_btn.setObjectName("loop_ping_btn")
        self.loop_ping_btn.setStyleSheet("""
            QPushButton { background-color: #d9822b; color: white; font-weight: bold; font-size: 13px; font-family: 'Segoe UI', Arial, sans-serif; border-radius: 8px; padding: 8px 16px; margin: 0; }
            QPushButton:hover { background-color: #b56a20; }
        """)
        self.stop_ping_btn = QPushButton("Stop Ping", self)
        self.stop_ping_btn.setObjectName("stop_ping_btn")
        self.stop_ping_btn.setStyleSheet("""
            QPushButton { background-color: #d9534f; color: white; font-weight: bold; font-size: 13px; font-family: 'Segoe UI', Arial, sans-serif; border-radius: 8px; padding: 8px 16px; margin: 0; }
            QPushButton:hover { background-color: #a83c39; }
            QPushButton:disabled { background-color: #8c8c8c; color: #d0d0d0; }
        """)
        self.stop_ping_btn.setEnabled(False)
        btn_layout.addWidget(self.ping_button)
        btn_layout.addWidget(self.loop_ping_btn)
        btn_layout.addWidget(self.stop_ping_btn)
        layout.addLayout(btn_layout)

        # Menambahkan QScrollArea untuk widget hasil ping agar bisa discroll jika banyak
        self.scroll_area = QScrollArea(self)
        self.scroll_area.setObjectName("ping_scroll_area")
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setFrameShape(QFrame.NoFrame)
        self.ping_cards_widget = QWidget()
        self.ping_cards_widget.setStyleSheet("background-color: transparent;")
        self.ping_cards_layout = QGridLayout(self.ping_cards_widget)
        self.ping_cards_layout.setAlignment(Qt.AlignTop)
        self.ping_cards_layout.setSpacing(8) # Jarak sedikit dilebarkan
        self.ping_cards_layout.setContentsMargins(5, 5, 5, 5)
        self.scroll_area.setWidget(self.ping_cards_widget)
        layout.addWidget(self.scroll_area)
        # Paksa scroll_area agar mengambil sisa ruang paling besar
        layout.setStretchFactor(self.scroll_area, 1)
        # Paksa scroll_area agar mengambil sisa ruang paling besar
        layout.setStretchFactor(self.scroll_area, 1)

        # Tracking state
        self.active_targets = []  # List of dicts: {'unit': unit_name, 'ip': ip_address}
        self.ping_threads = []
        self.ping_cards_map = {} # Map IP/Unit -> PingCard
        self.is_looping = False

        # Menghubungkan tombol dengan fungsi
        self.convert_button.clicked.connect(self.convert_and_find_unit)
        self.ping_button.clicked.connect(self.ping_test)
        self.loop_ping_btn.clicked.connect(self.loop_ping_test)
        self.stop_ping_btn.clicked.connect(self.stop_ping)

    def convert_and_find_unit(self):
        """Mengonversi raw text ke banyak unit dan mencari IP dari database secara asinkron"""
        # Guard: tidak bisa convert saat loop ping aktif
        if getattr(self, 'is_looping', False):
            QMessageBox.warning(self, "Loop Ping Aktif",
                                "Stop Ping terlebih dahulu sebelum melakukan Convert.")
            return

        raw_text = self.raw_input.toPlainText().strip()

        if not raw_text:
            QMessageBox.warning(self, "Error Input", "Masukkan kalimat raw.")
            return

        # UI Loading State
        self.convert_button.setEnabled(False)
        self.unit_output_label.setText("Loading...")
        self.ping_result.setText("Sedang mencocokkan IP dari server database, mohon tunggu...")
        self.active_targets = []
        
        self.convert_thread_ping = ConvertThread(raw_text, self.convert_all, self.status_db, self)
        self.convert_thread_ping.finished_signal.connect(self.on_convert_ping_finished)
        self.convert_thread_ping.start()

    def on_convert_ping_finished(self, active_targets, found_logs):
        self.convert_button.setEnabled(True)
        if not active_targets and not found_logs:
            self.unit_output_label.setText("Unit Terdeteksi: 0 unit")
            self.ping_result.clear()
            self.active_targets = []
            QMessageBox.warning(self, "Error Konversi", "Tidak ada unit atau IP valid ditemukan dalam input.")
            return

        self.active_targets = active_targets
        self.unit_output_label.setText(f"Unit Terdeteksi: {len(self.active_targets)} unit valid")
        self.ping_result.setText("\n".join(found_logs))

    def convert_all(self, raw_text):
        """Mengekstrak unit dan IP dari teks mentah"""
        lines = raw_text.splitlines()
        extracted_results = []
        seen_identifiers = set() # Mencegah duplikat unit atau IP
        allowed_prefix = ("FT", "DT", "CT", "PT", "PM", "ST", "LD", "LO", "HM")

        for line in lines:
            line = line.strip()
            if not line:
                continue
                
            # Regex untuk IP Address
            ip_match = re.search(r'\b(?:\d{1,3}\.){3}\d{1,3}\b', line)
            extracted_ip = ip_match.group(0) if ip_match else None
            
            # Regex untuk semua Unit (Huruf besar + angka)
            units = re.findall(r'\b[A-Z]+\d+\b', line)
            
            # Saring awalan yang valid dan tolak 'SLS', lalu hilangkan duplikat pertahankan urutan
            valid_units = list(dict.fromkeys([u for u in units if u.startswith(allowed_prefix) and not u.startswith('SLS')]))
            
            # Jika ada lebih dari 1 unit valid di baris yang sama, kita iterasi semua
            if valid_units:
                for extracted_unit in valid_units:
                    identifier = extracted_unit if extracted_unit else extracted_ip
                    if identifier and identifier not in seen_identifiers:
                        unit_name = extracted_unit if extracted_unit else "Unknown Unit"
                        extracted_results.append({'unit': unit_name, 'ip': extracted_ip})
                        seen_identifiers.add(identifier)
                        if extracted_ip and identifier != extracted_ip: 
                            seen_identifiers.add(extracted_ip) # Tandai IP supaya tak dobel juga
            elif extracted_ip and extracted_ip not in seen_identifiers:
                # Jika tidak ada unit tapi ada IP
                extracted_results.append({'unit': "Unknown Unit", 'ip': extracted_ip})
                seen_identifiers.add(extracted_ip)

        return extracted_results

    def clear_ping_cards(self):
        """Hapus semua card lama sebelum memulai test baru"""
        while self.ping_cards_layout.count():
            item = self.ping_cards_layout.takeAt(0)
            widget = item.widget()
            if widget:
                widget.deleteLater()
        self.ping_cards_map.clear()

    def loop_ping_test(self):
        """Memulai ping secara kontinu dengan delay 3 detik setiap semua selesai"""
        self.is_looping = True
        self.ping_test()

    def ping_test(self):
        """Melakukan multiple ping sekaligus"""
        if not self.active_targets:
            self.is_looping = False
            QMessageBox.warning(self, "Error", "Tidak ada target yang valid untuk diping. Convert raw text dulu.")
            return

        self.ping_button.setEnabled(False)
        if hasattr(self, 'loop_ping_btn'):
            self.loop_ping_btn.setEnabled(False)
        self.stop_ping_btn.setEnabled(True)
        self.clear_ping_cards()
        self.ping_threads = []

        # Membuat card dan thread untuk setiap target
        for i, target in enumerate(self.active_targets):
            unit = target['unit']
            ip_address = target['ip']

            # Buat card UI
            ping_card = PingCard(ip_address, unit, self)
            
            # Posisi baris (row) dan kolom (col)
            # Menampilkan 2 kolom (kiri-kanan)
            row = i // 2
            col = i % 2
            
            self.ping_cards_layout.addWidget(ping_card, row, col)
            
            # Simpan referensi card berdasarkan IP
            self.ping_cards_map[ip_address] = ping_card

            # Buat dan jalankan thread
            thread = PingThread(ip_address, parent=self)
            # Menggunakan lambda untuk mengirim ip saat sinyal diterima sehingga kita tau card mana yang diupdate
            thread.result_signal.connect(lambda status, time, ip=ip_address: self.update_specific_ping_result(status, time, ip))
            thread.finished.connect(self.on_ping_thread_finished)
            self.ping_threads.append(thread)
            thread.start()

    def update_specific_ping_result(self, result, ping_time, ip_address):
        """Mengupdate UI spesifik card dengan hasil ping"""
        if ip_address in self.ping_cards_map:
            ping_card = self.ping_cards_map[ip_address]
            if result == "success":
                ping_card.update_result(ping_time)
            else:
                ping_card.update_result("Failed")

    def on_ping_thread_finished(self):
        """Cek jika semua thread sudah selesai"""
        all_finished = True
        for thread in self.ping_threads:
            if thread.isRunning():
                all_finished = False
                break
        
        if all_finished:
            if self.is_looping:
                for thread in self.ping_threads:
                    thread.deleteLater()
                self.ping_threads.clear()
                # Hindari memblokir UI dengan QTimer
                QTimer.singleShot(3000, self.ping_test)
            else:
                self.ping_button.setEnabled(True)
                if hasattr(self, 'loop_ping_btn'):
                    self.loop_ping_btn.setEnabled(True)
                self.stop_ping_btn.setEnabled(False)
                for thread in self.ping_threads:
                    thread.deleteLater()
                self.ping_threads.clear()

    def stop_ping(self, silent=False):
        """Stop semua ping yang sedang berjalan"""
        self.is_looping = False
        for thread in self.ping_threads:
            thread.stop()
            thread.wait() # Tunggu selesai termintate
            thread.deleteLater()
            
        self.ping_threads.clear()
        self.ping_button.setEnabled(True)
        if hasattr(self, 'loop_ping_btn'):
            self.loop_ping_btn.setEnabled(True)
        self.stop_ping_btn.setEnabled(False)
        if not silent:
            QMessageBox.information(self, "Info", "Ping dibatalkan secara manual.")

    def closeEvent(self, event):
        """Override closeEvent untuk menghentikan semua ping secara aman"""
        msg = QMessageBox(self)
        msg.setWindowTitle("Konfirmasi Keluar")
        msg.setText("Yakin ingin keluar?")
        msg.setIcon(QMessageBox.Question)
        yes_btn = msg.addButton("Ya", QMessageBox.YesRole)
        no_btn  = msg.addButton("Tidak", QMessageBox.NoRole)
        yes_btn.setStyleSheet(
            "QPushButton { background-color: #d9534f; color: white; font-weight: bold; "
            "border-radius: 6px; padding: 6px 18px; font-size: 13px; }"
            "QPushButton:hover { background-color: #b5403c; }"
        )
        no_btn.setStyleSheet(
            "QPushButton { background-color: #3b71ca; color: white; font-weight: bold; "
            "border-radius: 6px; padding: 6px 18px; font-size: 13px; }"
            "QPushButton:hover { background-color: #2e5da6; }"
        )
        msg.setDefaultButton(no_btn)
        msg.exec_()
        if msg.clickedButton() == yes_btn:
            try:
                self.stop_ping(silent=True)
            except:
                pass
            event.accept()
        else:
            event.ignore()
# ================= MANYWEB PAGE =================
    def setup_manyweb_ui(self):
        manyweb_page = self.ui.page_4
        # Use existing layout from the UI file
        main_layout = manyweb_page.layout()
        if main_layout is None:
            main_layout = QVBoxLayout(manyweb_page)
        else:
            # Clear old widgets setup to prevent duplicates
            while main_layout.count():
                child = main_layout.takeAt(0)
                if child.widget():
                    child.widget().deleteLater()

        # Atur margin halaman utama agar mepet atas
        main_layout.setContentsMargins(20, 0, 20, 15)
        
        wrapper_widget = QWidget()
        layout = QVBoxLayout(wrapper_widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(5) 
        main_layout.addWidget(wrapper_widget)

        # Label moved to header

        # Layout sejajar untuk input & output
        text_areas_layout = QHBoxLayout()
        text_areas_layout.setContentsMargins(0,0,0,0)
        text_areas_layout.setSpacing(10)

        # Input raw text
        raw_input_layout = QVBoxLayout()
        raw_input_layout.setContentsMargins(0,0,0,0)
        raw_input_layout.setSpacing(0)
        raw_label = QLabel("Paste Raw Text:")
        raw_label.setObjectName("manyweb_label")
        self.manyweb_input = QTextEdit(self)
        self.manyweb_input.setObjectName("manyweb_input_area")
        self.manyweb_input.setPlaceholderText("Paste raw text list IP...")
        self.manyweb_input.setFixedHeight(130) # Kotak diperbesar lagi
        raw_input_layout.addWidget(raw_label)
        raw_input_layout.addWidget(self.manyweb_input)
        text_areas_layout.addLayout(raw_input_layout)

        # Output convert
        result_output_layout = QVBoxLayout()
        result_output_layout.setContentsMargins(0,0,0,0)
        result_output_layout.setSpacing(0)
        self.manyweb_unit_output_label = QLabel("Unit Terdeteksi: 0 unit")
        self.manyweb_unit_output_label.setObjectName("manyweb_label")
        self.manyweb_result = QTextEdit(self)
        self.manyweb_result.setObjectName("manyweb_output_area")
        self.manyweb_result.setReadOnly(True)
        self.manyweb_result.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.TextSelectableByKeyboard)
        self.manyweb_result.setFixedHeight(130) # Kotak diperbesar lagi
        result_output_layout.addWidget(self.manyweb_unit_output_label)
        result_output_layout.addWidget(self.manyweb_result)
        text_areas_layout.addLayout(result_output_layout)

        layout.addLayout(text_areas_layout)
        
        # URL Format Input
        url_format_layout = QHBoxLayout()
        url_label = QLabel("Format URL Browser (Gunakan {IP}):")
        url_label.setObjectName("manyweb_label")
        self.manyweb_url_input = QLineEdit("http://{IP}/recording")
        self.manyweb_url_input.setObjectName("manyweb_url_input")
        url_format_layout.addWidget(url_label)
        url_format_layout.addWidget(self.manyweb_url_input)
        layout.addLayout(url_format_layout)

        # Button Convert
        self.manyweb_convert_button = QPushButton("Convert dan Ekstrak IP", self)
        self.manyweb_convert_button.setObjectName("manyweb_convert_button")
        layout.addWidget(self.manyweb_convert_button)

        # Button Open Browser & Stop
        btn_layout = QHBoxLayout()
        self.manyweb_open_button = QPushButton("Open in Browser", self)
        self.manyweb_open_button.setObjectName("manyweb_open_button")
        self.manyweb_stop_button = QPushButton("Stop Opening", self)
        self.manyweb_stop_button.setObjectName("manyweb_stop_button")
        self.manyweb_stop_button.setEnabled(False)
        btn_layout.addWidget(self.manyweb_open_button)
        btn_layout.addWidget(self.manyweb_stop_button)
        layout.addLayout(btn_layout)

        # QScrollArea untuk log
        self.manyweb_scroll_area = QScrollArea(self)
        self.manyweb_scroll_area.setObjectName("manyweb_scroll_area")
        self.manyweb_scroll_area.setWidgetResizable(True)
        self.manyweb_scroll_area.setFrameShape(QFrame.NoFrame)
        self.manyweb_cards_widget = QWidget()
        self.manyweb_cards_widget.setStyleSheet("background-color: transparent;")
        self.manyweb_cards_layout = QVBoxLayout(self.manyweb_cards_widget)
        self.manyweb_cards_layout.setAlignment(Qt.AlignTop)
        self.manyweb_cards_layout.setSpacing(5)
        self.manyweb_cards_layout.setContentsMargins(5, 5, 5, 5)
        self.manyweb_scroll_area.setWidget(self.manyweb_cards_widget)
        layout.addWidget(self.manyweb_scroll_area)
        # Paksa scroll_area agar mengambil sisa ruang paling besar
        layout.setStretchFactor(self.manyweb_scroll_area, 1)

        # Connect signals
        self.manyweb_convert_button.clicked.connect(self.convert_manyweb_text)
        self.manyweb_open_button.clicked.connect(self.start_manyweb)
        self.manyweb_stop_button.clicked.connect(self.stop_manyweb)
        
        self.manyweb_active_targets = []
        self.manyweb_opener_thread = None
        
    def convert_manyweb_text(self):
        raw_text = self.manyweb_input.toPlainText().strip()
        if not raw_text:
            QMessageBox.warning(self, "Peringatan", "Text input kosong!")
            return

        self.manyweb_convert_button.setEnabled(False)
        self.manyweb_unit_output_label.setText("Loading...")
        self.manyweb_result.setText("Sedang mencocokkan IP dari server database, mohon tunggu...")
        self.manyweb_active_targets = []
        
        self.convert_thread_manyweb = ConvertThread(raw_text, self.convert_all, self.status_db, self)
        self.convert_thread_manyweb.finished_signal.connect(self.on_convert_manyweb_finished)
        self.convert_thread_manyweb.start()

    def on_convert_manyweb_finished(self, active_targets, found_logs):
        self.manyweb_convert_button.setEnabled(True)
        if not active_targets and not found_logs:
            self.manyweb_unit_output_label.setText("Unit Terdeteksi: 0 unit")
            self.manyweb_result.clear()
            self.manyweb_active_targets = []
            QMessageBox.warning(self, "Error Konversi", "Tidak ada unit atau IP valid ditemukan dalam input.")
            return

        self.manyweb_active_targets = active_targets
        self.manyweb_unit_output_label.setText(f"Unit Terdeteksi: {len(self.manyweb_active_targets)} unit valid")
        self.manyweb_result.setText("\n".join(found_logs))

    def start_manyweb(self):
        if not self.manyweb_active_targets:
            QMessageBox.warning(self, "Peringatan", "Tidak ada target unit yang valid. Silakan convert raw text terlebih dahulu.")
            return

        url_format = self.manyweb_url_input.text().strip()
        if "{IP}" not in url_format:
            QMessageBox.warning(self, "Peringatan", "Format URL harus mengandung kata {IP} (huruf besar) agar bisa direplace otomatis!")
            return

        while self.manyweb_cards_layout.count():
            child = self.manyweb_cards_layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()

        self.manyweb_open_button.setEnabled(False)
        self.manyweb_stop_button.setEnabled(True)
        self.manyweb_convert_button.setEnabled(False)

        self.manyweb_opener_thread = WebOpenerThread(self.manyweb_active_targets, url_format)
        self.manyweb_opener_thread.progress_signal.connect(self.update_manyweb_progress)
        self.manyweb_opener_thread.finished_signal.connect(self.manyweb_finished)
        self.manyweb_opener_thread.start()

    def update_manyweb_progress(self, index, ip, status_text):
        label = QLabel(f"➔ {status_text}")
        label.setStyleSheet("color: #00e676; font-size: 14px; font-weight: bold; font-family: Consolas;")
        self.manyweb_cards_layout.addWidget(label)
        scrollbar = self.manyweb_scroll_area.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())

    def manyweb_finished(self):
        self.manyweb_open_button.setEnabled(True)
        self.manyweb_stop_button.setEnabled(False)
        self.manyweb_convert_button.setEnabled(True)
        label = QLabel("✔ Selesai membuka semua URL.")
        label.setStyleSheet("color: #ffffff; font-size: 14px; font-weight: bold;")
        self.manyweb_cards_layout.addWidget(label)

    def stop_manyweb(self):
        if self.manyweb_opener_thread and self.manyweb_opener_thread.isRunning():
            self.manyweb_opener_thread.stop()
            self.manyweb_opener_thread.wait()
        
        self.manyweb_open_button.setEnabled(True)
        self.manyweb_stop_button.setEnabled(False)
        self.manyweb_convert_button.setEnabled(True)
        label = QLabel("⏹ Dihentikan secara manual.")
        label.setStyleSheet("color: #f44336; font-size: 14px; font-weight: bold;")
        self.manyweb_cards_layout.addWidget(label)
    #=================JSON CONVERT PAGE=================
    def json_convert_page(self):
        json_page = self.ui.page_5
        json_page.setStyleSheet("background-color: #252537; color: white;")
        main_layout = json_page.layout()
        if main_layout is None:
            main_layout = QVBoxLayout(json_page)
        else:
            while main_layout.count():
                child = main_layout.takeAt(0)
                if child.widget():
                    child.widget().deleteLater()
                    
        main_layout.setContentsMargins(20, 0, 20, 15)

        wrapper_widget = QWidget()
        layout = QVBoxLayout(wrapper_widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(5)
        main_layout.addWidget(wrapper_widget)

        # Title moved to header

        # Text Areas Layout (Side by Side)
        text_areas_layout = QHBoxLayout()
        text_areas_layout.setSpacing(10)

        # Left: Input
        input_layout = QVBoxLayout()
        input_label = QLabel("Paste Raw JSON:")
        input_label.setObjectName("manyweb_label")
        self.json_input = QTextEdit()
        self.json_input.setObjectName("manyweb_input_area")
        self.json_input.setPlaceholderText('{"contoh": "data JSON"}...')
        input_layout.addWidget(input_label)
        input_layout.addWidget(self.json_input)
        text_areas_layout.addLayout(input_layout)

        # Right: Output
        output_layout = QVBoxLayout()
        output_label = QLabel("Formatted JSON:")
        output_label.setObjectName("manyweb_label")
        self.json_output = QTextEdit()
        self.json_output.setObjectName("manyweb_output_area")
        self.json_output.setReadOnly(True)
        output_layout.addWidget(output_label)
        output_layout.addWidget(self.json_output)
        text_areas_layout.addLayout(output_layout)

        layout.addLayout(text_areas_layout)
        # Give main text areas maximum space
        layout.setStretchFactor(text_areas_layout, 1)

        # Buttons
        btn_layout = QHBoxLayout()
        
        self.btn_format_json = QPushButton("Format JSON")
        self.btn_format_json.setStyleSheet("""
            QPushButton { background-color: #3b71ca; color: white; padding: 10px; border-radius: 5px; font-weight: bold; }
            QPushButton:hover { background-color: #2e5da6; }
        """)
        
        self.btn_minify_json = QPushButton("Minify JSON")
        self.btn_minify_json.setStyleSheet("""
            QPushButton { background-color: #22a06b; color: white; padding: 10px; border-radius: 5px; font-weight: bold; }
            QPushButton:hover { background-color: #177a4e; }
        """)
        
        self.btn_clear_json = QPushButton("Clear")
        self.btn_clear_json.setStyleSheet("""
            QPushButton { background-color: #d9534f; color: white; padding: 10px; border-radius: 5px; font-weight: bold; }
            QPushButton:hover { background-color: #a83c39; }
        """)

        btn_layout.addWidget(self.btn_format_json)
        btn_layout.addWidget(self.btn_minify_json)
        btn_layout.addWidget(self.btn_clear_json)
        
        layout.addLayout(btn_layout)

        # ================== JSON to CSV Converter ==================
        line = QFrame()
        line.setFrameShape(QFrame.HLine)
        line.setFrameShadow(QFrame.Sunken)
        line.setStyleSheet("background-color: #3f3f5c; margin-top: 10px; margin-bottom: 10px;")
        layout.addWidget(line)

        converter_label = QLabel("JSON to CSV Converter", json_page)
        converter_label.setObjectName("manyweb_label")
        converter_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(converter_label)

        # File Inputs
        file_input_layout = QGridLayout()
        file_input_layout.setHorizontalSpacing(10)
        file_input_layout.setVerticalSpacing(5)

        # Input File
        lbl_input = QLabel("Input JSON/TXT:")
        self.input_file_path = QLineEdit()
        self.input_file_path.setPlaceholderText("Select input file path...")
        self.btn_browse_input = QPushButton("Browse")
        
        # Output File
        lbl_output = QLabel("Output CSV:")
        self.output_file_path = QLineEdit()
        self.output_file_path.setPlaceholderText("Select output file path for CSV...")
        # self.output_file_path.setText("output.csv") # Default value given by user
        self.btn_browse_output = QPushButton("Browse/Save As")

        # Fields
        lbl_fields = QLabel("Fields (comma separated):")
        self.fields_input = QLineEdit()
        self.fields_input.setPlaceholderText("heartbeat, deviceid, unitno, gpsnumsat, speedsource, gpschosen, gpsspeed, gpslat, gpslong, gpsaltitude, HM, VehicleSpeed, RPM,gpshdop, gpsvdop, georoad, geosta, geosegment, runningtimems, camfrontstatus, camcabinstatus, frontstatus, cabinstatus, gpssegmenthaulingsimpang, gpssegmenthighriskrestricted")
        self.fields_input.setText("heartbeat, deviceid, unitno, gpsnumsat, speedsource, gpschosen, gpsspeed, gpslat, gpslong, gpsaltitude, HM, VehicleSpeed, RPM, gpshdop, gpsvdop, georoad, geosta, geosegment, runningtimems, camfrontstatus, camcabinstatus, frontstatus, cabinstatus, gpssegmenthaulingsimpang, gpssegmenthighriskrestricted") # Default value given by user

        file_input_layout.addWidget(lbl_input, 0, 0)
        file_input_layout.addWidget(self.input_file_path, 0, 1)
        file_input_layout.addWidget(self.btn_browse_input, 0, 2)
        file_input_layout.addWidget(lbl_output, 1, 0)
        file_input_layout.addWidget(self.output_file_path, 1, 1)
        file_input_layout.addWidget(self.btn_browse_output, 1, 2)

        file_input_layout.addWidget(lbl_fields, 2, 0)
        file_input_layout.addWidget(self.fields_input, 2, 1, 1, 2) # Span across 2 columns

        layout.addLayout(file_input_layout)

        # Convert Button
        self.btn_convert_csv = QPushButton("Convert JSON to CSV")
        self.btn_convert_csv.setStyleSheet("""
            QPushButton { background-color: #3b71ca; color: white; padding: 10px; border-radius: 5px; font-weight: bold; margin-top: 10px; }
            QPushButton:hover { background-color: #2e5da6; }
        """)
        layout.addWidget(self.btn_convert_csv)

        # Status Label for CSV conversion
        self.csv_status_label = QLabel("")
        self.csv_status_label.setStyleSheet("color: #00e676; font-weight: bold;")
        self.csv_status_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.csv_status_label)

        # Styling inputs inside the form
        for widget in (self.input_file_path, self.output_file_path, self.fields_input):
            widget.setStyleSheet("background-color: #1e1e2f; border: 1px solid #3f3f5c; padding: 5px; border-radius: 4px; color: white;")
        for btn in (self.btn_browse_input, self.btn_browse_output):
            btn.setStyleSheet("background-color: #3f3f5c; color: white; padding: 5px; border-radius: 4px;")

        # Connect buttons
        self.btn_format_json.clicked.connect(self.format_json_action)
        self.btn_minify_json.clicked.connect(self.minify_json_action)
        self.btn_clear_json.clicked.connect(self.clear_json_action)
        
        self.btn_browse_input.clicked.connect(self.browse_input_json)
        self.btn_browse_output.clicked.connect(self.browse_output_csv)
        self.btn_convert_csv.clicked.connect(self.convert_json_to_csv_action)

    def browse_input_json(self):
        file_name, _ = QFileDialog.getOpenFileName(self, "Select Input JSON/TXT", "", "Text Files (*.txt);;JSON Files (*.json);;All Files (*)")
        if file_name:
            self.input_file_path.setText(file_name)

    def browse_output_csv(self):
        file_name, _ = QFileDialog.getSaveFileName(self, "Save Output CSV", "", "CSV Files (*.csv);;All Files (*)")
        if file_name:
            self.output_file_path.setText(file_name)

    def convert_json_to_csv_action(self):
        input_file = self.input_file_path.text().strip()
        output_file = self.output_file_path.text().strip()
        fields_text = self.fields_input.text().strip()

        if not input_file or not output_file:
            QMessageBox.warning(self, "Warning", "Please select both input and output files.")
            return

        if not fields_text:
            QMessageBox.warning(self, "Warning", "Please specify at least one field column to extract.")
            return

        fields = [f.strip() for f in fields_text.split(',')]

        try:
            with open(output_file, 'w', newline='', encoding='utf-8') as f_out:
                writer = csv.DictWriter(f_out, fieldnames=fields)
                writer.writeheader()
                parsed_count = 0
                error_count = 0
                
                with open(input_file, 'r', encoding='utf-8') as f_in:
                    for line in f_in:
                        line = line.strip()
                        if not line:
                            continue
                        try:
                            data_ditch = json.loads(line)
                            filtered_row = {field: data_ditch.get(field, "") for field in fields}
                            writer.writerow(filtered_row)
                            parsed_count += 1
                        except json.JSONDecodeError:
                            error_count += 1
                            continue
            QMessageBox.information(self, "Info", "Convert to CSV success.")
            self.csv_status_label.setText(f"✔ Berhasil mengekstrak {parsed_count} baris ke CSV. (Gagal parsing: {error_count} baris)")
        except Exception as e:
            QMessageBox.critical(self, "Error Conversion", f"An error occurred:\\n{str(e)}")
            self.csv_status_label.setText("⚠ Gagal mengonversi CSV.")

    def format_json_action(self):
        raw_text = self.json_input.toPlainText().strip()
        if not raw_text:
            return
        try:
            parsed = json.loads(raw_text)
            formatted = json.dumps(parsed, indent=4, ensure_ascii=False)
            self.json_output.setText(formatted)
            self.json_output.setStyleSheet("color: white;")
        except Exception as e:
            self.json_output.setText(f"Invalid JSON\\n\\nError Details:\\n{str(e)}")
            self.json_output.setStyleSheet("color: #ff4d4d;") # Red text for error

    def minify_json_action(self):
        raw_text = self.json_input.toPlainText().strip()
        if not raw_text:
            return
        try:
            parsed = json.loads(raw_text)
            minified = json.dumps(parsed, separators=(',', ':'), ensure_ascii=False)
            self.json_output.setText(minified)
            self.json_output.setStyleSheet("color: white;")
        except Exception as e:
            self.json_output.setText(f"Invalid JSON\\n\\nError Details:\\n{str(e)}")
            self.json_output.setStyleSheet("color: #ff4d4d;")

    def clear_json_action(self):
        self.json_input.clear()
        self.json_output.clear()
        self.json_output.setStyleSheet("color: white;")
    # ================= DASHBOARD PAGE =================
    def init_dashboard_page(self):
        # Apply dark theme to the dashboard page explicitly to match #page
        self.ui.page_dashboard.setStyleSheet("background-color: #1e1e2f; color: white;")
        layout = QVBoxLayout(self.ui.page_dashboard)
        layout.setContentsMargins(20, 10, 20, 10) # Reduce top margins
        
        # Header moved to global bar
        
        # Timer for auto-refresh (10 seconds)
        self.dash_refresh_timer = QTimer(self)
        self.dash_refresh_timer.timeout.connect(self.load_dashboard_data)
        self.dash_refresh_timer.start(10000) # 10000 ms = 10 detik

        # Split Layout (BRCB vs Center vs BRCG)
        split_layout = QHBoxLayout()
        
        # BRCB Section
        self.brcb_group = QFrame()
        brcb_layout = QVBoxLayout(self.brcb_group)
        brcb_label = QLabel("Server BRCB")
        brcb_label.setObjectName("server_label")

        # Gauges Layout BRCB
        self.brcb_cam_gauge = CircularGauge(title="Cam Issues", max_value=10.0)
        self.brcb_gps_gauge = CircularGauge(title="GPS Issues", max_value=10.0)
        
        gauge_layout_brcb = QHBoxLayout()
        gauge_layout_brcb.addWidget(self.brcb_cam_gauge)
        gauge_layout_brcb.addWidget(self.brcb_gps_gauge)
        gauge_layout_brcb.setAlignment(Qt.AlignCenter)

        # BRCB Tables
        self.brcb_cam_table = QTableWidget()
        self.brcb_cam_table.setObjectName("master_table")
        self.brcb_cam_table.setColumnCount(4)
        self.brcb_cam_table.setHorizontalHeaderLabels(["Unit No", "IP Address", "Cabin Cam", "Front Cam"])
        self.brcb_cam_table.setSelectionBehavior(QAbstractItemView.SelectItems)
        self.brcb_cam_table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.brcb_cam_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch) # Stretch all columns evenly
        
        self.brcb_gps_table = QTableWidget()
        self.brcb_gps_table.setObjectName("master_table")
        self.brcb_gps_table.setColumnCount(4)
        self.brcb_gps_table.setHorizontalHeaderLabels(["Unit No", "IP Address", "Last Lat", "Last Lon"])
        self.brcb_gps_table.setSelectionBehavior(QAbstractItemView.SelectItems)
        self.brcb_gps_table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.brcb_gps_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch) # Stretch all columns evenly
        
        brcb_layout.addWidget(brcb_label)
        brcb_layout.addLayout(gauge_layout_brcb)
        brcb_layout.addWidget(QLabel("Camera Issues:"))
        brcb_layout.addWidget(self.brcb_cam_table)
        brcb_layout.addWidget(QLabel("GPS Issues (-8888 / -8887):"))
        brcb_layout.addWidget(self.brcb_gps_table)
        
        # BRCG Section
        self.brcg_group = QFrame()
        brcg_layout = QVBoxLayout(self.brcg_group)
        brcg_label = QLabel("Server BRCG")
        brcg_label.setObjectName("server_label")
        
        # Gauges Layout BRCG
        self.brcg_cam_gauge = CircularGauge(title="Cam Issues", max_value=10.0)
        self.brcg_gps_gauge = CircularGauge(title="GPS Issues", max_value=10.0)
        
        gauge_layout_brcg = QHBoxLayout()
        gauge_layout_brcg.addWidget(self.brcg_cam_gauge)
        gauge_layout_brcg.addWidget(self.brcg_gps_gauge)
        gauge_layout_brcg.setAlignment(Qt.AlignCenter)

        # BRCG Tables
        self.brcg_cam_table = QTableWidget()
        self.brcg_cam_table.setObjectName("master_table")
        self.brcg_cam_table.setColumnCount(4)
        self.brcg_cam_table.setHorizontalHeaderLabels(["Unit No", "IP Address", "Cabin Cam", "Front Cam"])
        self.brcg_cam_table.setSelectionBehavior(QAbstractItemView.SelectItems)
        self.brcg_cam_table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.brcg_cam_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch) # Stretch all columns evenly
        
        self.brcg_gps_table = QTableWidget()
        self.brcg_gps_table.setObjectName("master_table")
        self.brcg_gps_table.setColumnCount(4)
        self.brcg_gps_table.setHorizontalHeaderLabels(["Unit No", "IP Address", "Last Lat", "Last Lon"])
        self.brcg_gps_table.setSelectionBehavior(QAbstractItemView.SelectItems)
        self.brcg_gps_table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.brcg_gps_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch) # Stretch all columns evenly
        
        brcg_layout.addWidget(brcg_label)
        brcg_layout.addLayout(gauge_layout_brcg)
        brcg_layout.addWidget(QLabel("Camera Issues:"))
        brcg_layout.addWidget(self.brcg_cam_table)
        brcg_layout.addWidget(QLabel("GPS Issues (-8888 / -8887):"))
        brcg_layout.addWidget(self.brcg_gps_table)

        split_layout.addWidget(self.brcb_group)
        split_layout.addWidget(self.brcg_group)
        
        # Create a container widget for the split layout
        container_widget = QWidget()
        container_widget.setLayout(split_layout)
        
        # Wrap the container widget in a QScrollArea
        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setWidget(container_widget)
        # Style the scroll area minimally so it doesn't stand out
        scroll_area.setStyleSheet("QScrollArea { border: none; background-color: transparent; }")
        
        layout.addWidget(scroll_area)
        
        # Start Data Load
        self.load_dashboard_data()

    def load_dashboard_data(self):
        if hasattr(self, 'dash_thread') and self.dash_thread.isRunning():
            return
        
        self.dash_thread = DashboardWorker(self.status_db)
        self.dash_thread.finished_signal.connect(self._on_dash_data_fetched)
        self.dash_thread.start()
        
    def _on_dash_data_fetched(self, data):
        if not data:
            return
            
        # Pengecekan aman, karena saat app close bisa rilis error
        try:
            self._populate_dash_table(self.brcb_cam_table, data.get("BRCB", {}).get("cam", []), "cam")
            self._populate_dash_table(self.brcb_gps_table, data.get("BRCB", {}).get("gps", []), "gps")
            self._populate_dash_table(self.brcg_cam_table, data.get("BRCG", {}).get("cam", []), "cam")
            self._populate_dash_table(self.brcg_gps_table, data.get("BRCG", {}).get("gps", []), "gps")
            
            # Set gauge logic
            self.brcb_cam_gauge.set_value(len(data.get("BRCB", {}).get("cam", [])))
            self.brcb_gps_gauge.set_value(len(data.get("BRCB", {}).get("gps", [])))
            
            self.brcg_cam_gauge.set_value(len(data.get("BRCG", {}).get("cam", [])))
            self.brcg_gps_gauge.set_value(len(data.get("BRCG", {}).get("gps", [])))
        except Exception:
            pass
        
    def _populate_dash_table(self, table, data_list, mode):
        table.setRowCount(0)
        table.setRowCount(len(data_list))
        for row, item in enumerate(data_list):
            table.setItem(row, 0, QTableWidgetItem(str(item.get("unitno", ""))))
            table.setItem(row, 1, QTableWidgetItem(str(item.get("deviceip", ""))))
            if mode == "cam":
                table.setItem(row, 2, QTableWidgetItem(str(item.get("cabincamstatus", ""))))
                table.setItem(row, 3, QTableWidgetItem(str(item.get("frontcamstatus", ""))))
            else:
                table.setItem(row, 2, QTableWidgetItem(str(item.get("lastlat", ""))))
                table.setItem(row, 3, QTableWidgetItem(str(item.get("lastlon", ""))))

    # ================= USER PAGE =================
    def on_user_btn_clicked(self):
        self.ui.stackedWidget.setCurrentIndex(7) # Adjusted index for page_6 (user page)

    # ================= STACK CHANGE =================
    def on_stackedWidget_currentChanged(self, index):
        btn_list = (
            self.ui.icon_only_widget.findChildren(QPushButton)
            + self.ui.full_menu_widget.findChildren(QPushButton)
        )

        for btn in btn_list:
            if index in [6, 7]: # Adjusted indices for page_5 (JSON) and page_6 (User)
                btn.setAutoExclusive(False)
                btn.setChecked(False)
            else:
                btn.setAutoExclusive(True)

    # ================= MENU BUTTONS =================
    def on_home_btn_1_toggled(self):
        self.ui.stackedWidget.setCurrentIndex(1)

    def on_home_btn_2_toggled(self):
        self.ui.stackedWidget.setCurrentIndex(1)

    def on_dashborad_btn_1_toggled(self):
        self.ui.stackedWidget.setCurrentIndex(2)

    def on_dashborad_btn_2_toggled(self):
        self.ui.stackedWidget.setCurrentIndex(2)

    def on_dashboard_monitoring_btn_toggled(self):
        self.ui.stackedWidget.setCurrentIndex(0)

    def on_home_btn_toggled(self):
        self.ui.stackedWidget.setCurrentIndex(1)

    def on_dashborad_btn_toggled(self):
        self.ui.stackedWidget.setCurrentIndex(2)

    def on_orders_btn_1_toggled(self):
        self.ui.stackedWidget.setCurrentIndex(3)

    def on_orders_btn_2_toggled(self):
        self.ui.stackedWidget.setCurrentIndex(3)

    def on_orders_btn_toggled(self):
        self.ui.stackedWidget.setCurrentIndex(3)

    def on_products_btn_1_toggled(self):
        self.ui.stackedWidget.setCurrentIndex(4)

    def on_products_btn_2_toggled(self):
        self.ui.stackedWidget.setCurrentIndex(4)

    def on_products_btn_toggled(self):
        self.ui.stackedWidget.setCurrentIndex(4)

    def on_customers_btn_1_toggled(self):
        self.ui.stackedWidget.setCurrentIndex(5)

    def on_customers_btn_2_toggled(self):
        self.ui.stackedWidget.setCurrentIndex(5)

    def on_customers_btn_toggled(self):
        self.ui.stackedWidget.setCurrentIndex(5)

    def keyPressEvent(self, event):
        if event.matches(QKeySequence.Copy):
            focused_widget = QApplication.focusWidget()
            if isinstance(focused_widget, QTableWidget):
                self.global_copy_table_selection(focused_widget)
                return
        super().keyPressEvent(event)

    def global_copy_table_selection(self, table):
        selection = table.selectedIndexes()
        if not selection:
            return
            
        rows = {}
        for index in selection:
            row = index.row()
            col = index.column()
            if row not in rows:
                rows[row] = {}
            item = table.item(row, col)
            rows[row][col] = item.text() if item else ""
            
        clipboard_string = ""
        for row in sorted(rows.keys()):
            row_data = []
            for col in sorted(rows[row].keys()):
                row_data.append(rows[row][col])
            clipboard_string += "\t".join(row_data) + "\n"
            
        if clipboard_string.endswith("\n"):
            clipboard_string = clipboard_string[:-1]
            
        QApplication.clipboard().setText(clipboard_string)


def resource_path(relative_path):
    """ Get absolute path to resource, works for dev and for PyInstaller """
    import sys, os
    try:
        # PyInstaller creates a temp folder and stores path in _MEIPASS
        base_path = sys._MEIPASS
    except Exception:
        base_path = os.path.dirname(os.path.abspath(__file__))

    return os.path.join(base_path, relative_path)

# ================= MAIN =================
if __name__ == "__main__":
    # === CUSTOM STDOUT/STDERR LOGGER FOR .EXE ===
    log_file_path = os.path.join(os.path.dirname(sys.executable if getattr(sys, 'frozen', False) else __file__), "app_debug_log.txt")
    class StreamLogger:
        def __init__(self, filename):
            self.terminal = sys.stdout
            self.log = open(filename, "w", encoding="utf-8")
        def write(self, message):
            if self.terminal is not None:
                self.terminal.write(message)
            self.log.write(message)
            self.log.flush()
        def flush(self):
            if self.terminal is not None:
                self.terminal.flush()
            self.log.flush()
            
    sys.stdout = StreamLogger(log_file_path)
    sys.stderr = sys.stdout
    print(f"\n[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Application Started")
    # ============================================

    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    style_file = QFile(resource_path("style.qss"))
    if style_file.open(QFile.ReadOnly | QFile.Text):
        style_stream = QTextStream(style_file)
        app.setStyleSheet(style_stream.readAll())

    window = MainWindow()
    window.show()

    sys.exit(app.exec())
