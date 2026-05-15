import sys
import os
import shutil
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, 
                             QLabel, QPushButton, QComboBox, QCheckBox, QProgressBar, 
                             QTextEdit, QFileDialog, QFrame, QGraphicsView, QGraphicsScene,
                             QGraphicsPixmapItem, QMessageBox)
from PySide6.QtCore import Qt, QSize, Slot
from PySide6.QtGui import QPixmap, QImage, QColor, QPalette, QFont

from scanner import ScannerManager, ScanWorker
from processor import PostProcessor
from pdf_utils import create_pdf

class ScanSnapApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("ScanSnap Linux GUI - S1500")
        self.resize(1100, 800)
        self.setup_ui()
        self.setup_styles()
        self.scan_worker = None
        self.processed_images = []
        self.raw_images = []
        self.last_good_image = None
        
        # Load devices
        self.refresh_devices()

    def setup_ui(self):
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QHBoxLayout(central_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # Sidebar (Settings)
        sidebar = QFrame()
        sidebar.setFixedWidth(300)
        sidebar.setObjectName("sidebar")
        sidebar_layout = QVBoxLayout(sidebar)
        
        title = QLabel("ScanSnap S1500")
        title.setObjectName("sidebarTitle")
        sidebar_layout.addWidget(title)

        # Device Selection
        sidebar_layout.addWidget(QLabel("Scanner Device:"))
        self.device_combo = QComboBox()
        sidebar_layout.addWidget(self.device_combo)
        
        refresh_btn = QPushButton("Refresh Devices")
        refresh_btn.clicked.connect(self.refresh_devices)
        sidebar_layout.addWidget(refresh_btn)

        sidebar_layout.addSpacing(20)

        # Settings
        sidebar_layout.addWidget(QLabel("Source:"))
        self.source_combo = QComboBox()
        self.source_combo.addItems(["ADF Front", "ADF Duplex"])
        self.source_combo.setCurrentText("ADF Duplex")
        sidebar_layout.addWidget(self.source_combo)

        sidebar_layout.addWidget(QLabel("Mode:"))
        self.mode_combo = QComboBox()
        self.mode_combo.addItems(["Gray", "Color"])
        self.mode_combo.setCurrentText("Color")
        sidebar_layout.addWidget(self.mode_combo)

        sidebar_layout.addWidget(QLabel("Resolution (dpi):"))
        self.res_combo = QComboBox()
        self.res_combo.addItems(["300", "400", "600"])
        sidebar_layout.addWidget(self.res_combo)

        sidebar_layout.addWidget(QLabel("Double Feed Detection:"))
        self.df_combo = QComboBox()
        self.df_combo.addItems(["None", "Thickness", "Length", "Both"])
        self.df_combo.setCurrentText("Both")
        sidebar_layout.addWidget(self.df_combo)

        sidebar_layout.addSpacing(10)
        self.auto_crop_cb = QCheckBox("Auto Crop")
        self.auto_crop_cb.setChecked(True)
        sidebar_layout.addWidget(self.auto_crop_cb)

        self.deskew_cb = QCheckBox("Deskew")
        self.deskew_cb.setChecked(True)
        sidebar_layout.addWidget(self.deskew_cb)

        self.rotate_cb = QCheckBox("Rotate 180°")
        self.rotate_cb.setChecked(True)
        sidebar_layout.addWidget(self.rotate_cb)

        self.realtime_cb = QCheckBox("Real-time Processing")
        self.realtime_cb.setChecked(True)
        sidebar_layout.addWidget(self.realtime_cb)

        sidebar_layout.addStretch()

        # Action Buttons
        self.start_btn = QPushButton("START SCAN")
        self.start_btn.setObjectName("startBtn")
        self.start_btn.clicked.connect(self.start_scan)
        sidebar_layout.addWidget(self.start_btn)

        self.stop_btn = QPushButton("STOP")
        self.stop_btn.setEnabled(False)
        self.stop_btn.clicked.connect(self.stop_scan)
        sidebar_layout.addWidget(self.stop_btn)

        self.save_btn = QPushButton("SAVE AS PDF")
        self.save_btn.setObjectName("saveBtn")
        self.save_btn.clicked.connect(self.save_pdf)
        self.save_btn.setEnabled(False)
        sidebar_layout.addWidget(self.save_btn)

        self.clear_btn = QPushButton("CLEAR ALL")
        self.clear_btn.setObjectName("clearBtn")
        self.clear_btn.clicked.connect(self.clear_session)
        sidebar_layout.addWidget(self.clear_btn)

        self.process_btn = QPushButton("PROCESS IMAGES")
        self.process_btn.setObjectName("processBtn")
        self.process_btn.clicked.connect(self.batch_process)
        self.process_btn.setEnabled(False)
        sidebar_layout.addWidget(self.process_btn)

        sidebar_layout.addStretch()

        main_layout.addWidget(sidebar)

        # Main Area
        content_area = QWidget()
        content_layout = QVBoxLayout(content_area)
        
        # Header
        header = QFrame()
        header.setFixedHeight(60)
        header_layout = QHBoxLayout(header)
        self.status_label = QLabel("Ready")
        self.status_label.setObjectName("statusLabel")
        header_layout.addWidget(self.status_label)
        
        self.page_count_label = QLabel("Pages: 0")
        header_layout.addStretch()
        header_layout.addWidget(self.page_count_label)
        content_layout.addWidget(header)

        # Preview Area
        preview_container = QFrame()
        preview_container.setObjectName("previewContainer")
        preview_layout = QVBoxLayout(preview_container)
        
        preview_title = QLabel("Last Good Page Preview")
        preview_title.setAlignment(Qt.AlignCenter)
        preview_layout.addWidget(preview_title)

        self.preview_scene = QGraphicsScene()
        self.preview_view = QGraphicsView(self.preview_scene)
        self.preview_view.setBackgroundBrush(QColor("#1e1e1e"))
        preview_layout.addWidget(self.preview_view)
        
        content_layout.addWidget(preview_container, stretch=3)

        # Logs
        self.log_output = QTextEdit()
        self.log_output.setReadOnly(True)
        self.log_output.setFixedHeight(150)
        self.log_output.setObjectName("logOutput")
        content_layout.addWidget(self.log_output, stretch=1)

        main_layout.addWidget(content_area)

    def setup_styles(self):
        self.setStyleSheet("""
            QMainWindow {
                background-color: #121212;
            }
            #sidebar {
                background-color: #1e1e1e;
                border-right: 1px solid #333;
                padding: 15px;
            }
            #sidebarTitle {
                font-size: 20px;
                font-weight: bold;
                color: #00adb5;
                margin-bottom: 20px;
            }
            QLabel {
                color: #e0e0e0;
                font-size: 13px;
                margin-top: 5px;
            }
            QComboBox, QCheckBox {
                background-color: #2d2d2d;
                color: #e0e0e0;
                border: 1px solid #444;
                border-radius: 4px;
                padding: 5px;
            }
            QPushButton {
                background-color: #3d3d3d;
                color: white;
                border: none;
                border-radius: 4px;
                padding: 10px;
                font-weight: bold;
                margin-top: 10px;
            }
            QPushButton:hover {
                background-color: #4d4d4d;
            }
            #startBtn {
                background-color: #00adb5;
            }
            #startBtn:hover {
                background-color: #00cfd8;
            }
            #startBtn:disabled {
                background-color: #225a5c;
            }
            #saveBtn {
                background-color: #28a745;
            }
            #saveBtn:hover {
                background-color: #218838;
            }
            #saveBtn:disabled {
                background-color: #1e4d2b;
            }
            #clearBtn {
                background-color: #dc3545;
            }
            #clearBtn:hover {
                background-color: #c82333;
            }
            #processBtn {
                background-color: #6f42c1;
            }
            #processBtn:hover {
                background-color: #5a32a3;
            }
            #processBtn:disabled {
                background-color: #2c1a4d;
            }
            #statusLabel {
                font-size: 18px;
                font-weight: bold;
                color: #00adb5;
            }
            #logOutput {
                background-color: #0a0a0a;
                color: #00ff00;
                font-family: 'Courier New';
                border: 1px solid #333;
            }
            #previewContainer {
                background-color: #181818;
                border-radius: 8px;
                padding: 10px;
            }
        """)

    def refresh_devices(self):
        self.device_combo.clear()
        devices = ScannerManager.list_devices()
        if not devices:
            self.device_combo.addItem("No scanner found (Check connection)")
            self.start_btn.setEnabled(False)
        else:
            for dev in devices:
                self.device_combo.addItem(str(dev), dev.name)
            self.start_btn.setEnabled(True)
        
        # For development/demo: if no scanner, allow mock scan if a special flag is set
        # self.start_btn.setEnabled(True) # UNCOMMENT FOR TESTING WITHOUT SCANNER

    def log(self, message):
        self.log_output.append(message)
        print(message)

    def clear_session(self):
        reply = QMessageBox.question(self, "Clear All", "Are you sure you want to clear all scanned pages?", 
                                   QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if reply == QMessageBox.Yes:
            if os.path.exists("temp_scan"):
                shutil.rmtree("temp_scan")
            os.makedirs("temp_scan")
            self.processed_images = []
            self.raw_images = []
            self.page_count_label.setText("Pages: 0")
            self.preview_scene.clear()
            self.save_btn.setEnabled(False)
            self.process_btn.setEnabled(False)
            self.log_output.clear()
            self.log("Session cleared.")

    def start_scan(self):
        device_name = self.device_combo.currentData()
        if not device_name:
            QMessageBox.warning(self, "No Device", "Please select a valid scanner device.")
            return

        options = {
            "source": self.source_combo.currentText(),
            "mode": self.mode_combo.currentText(),
            "resolution": int(self.res_combo.currentText()),
            "double_feed": self.df_combo.currentText()
        }

        # Keep existing images if any
        if not os.path.exists("temp_scan"):
            os.makedirs("temp_scan")
        
        # Determine starting page number
        start_page = len(self.processed_images) + 1
        if start_page == 1:
            self.log_output.clear()
        
        self.scan_worker = ScanWorker(device_name, options, start_page=start_page)
        self.scan_worker.progress.connect(self.on_scan_progress)
        self.scan_worker.finished.connect(self.on_scan_finished)
        self.scan_worker.error.connect(self.on_scan_error)
        self.scan_worker.status_msg.connect(self.log)
        
        self.scan_worker.start()
        
        self.start_btn.setEnabled(False)
        self.stop_btn.setEnabled(True)
        self.status_label.setText("Scanning...")
        self.log("Scan started.")

    def stop_scan(self):
        if self.scan_worker:
            self.scan_worker.stop()
            self.log("Stopping scan...")

    @Slot(int, str)
    def on_scan_progress(self, page_num, image_path):
        self.log(f"Page {page_num} received: {image_path}")
        self.raw_images.append(image_path)
        
        if self.realtime_cb.isChecked():
            # Post-processing
            auto_crop = self.auto_crop_cb.isChecked()
            deskew = self.deskew_cb.isChecked()
            rotate180 = self.rotate_cb.isChecked()
            
            processed_path = PostProcessor.process_image(image_path, auto_crop, deskew, rotate180)
            self.processed_images.append(processed_path)
            self.page_count_label.setText(f"Pages: {len(self.processed_images)}")
            self.save_btn.setEnabled(True)
            self.update_preview(processed_path)
        else:
            # Just convert PNM to PNG for preview if needed, or show raw
            # Let's just use raw PNM for preview if possible, or simple conversion
            png_path = image_path.replace(".pnm", ".png")
            # For speed, we just copy or do a simple save
            import cv2
            img = cv2.imread(image_path)
            cv2.imwrite(png_path, img)
            self.page_count_label.setText(f"Pages: {len(self.raw_images)}")
            self.update_preview(png_path)
            self.process_btn.setEnabled(True)

    def update_preview(self, image_path):
        pixmap = QPixmap(image_path)
        if not pixmap.isNull():
            self.preview_scene.clear()
            item = QGraphicsPixmapItem(pixmap)
            self.preview_scene.addItem(item)
            self.preview_view.fitInView(item, Qt.KeepAspectRatio)
            self.last_good_image = image_path

    @Slot(list)
    def on_scan_finished(self, raw_images):
        self.status_label.setText("Finished")
        self.start_btn.setEnabled(True)
        self.stop_btn.setEnabled(False)
        self.log(f"Scan finished. Total pages: {len(self.raw_images)}")
        
        if self.processed_images and not self.realtime_cb.isChecked():
             self.process_btn.setEnabled(True)
        
        if self.processed_images and self.realtime_cb.isChecked():
            self.save_pdf()

    def batch_process(self):
        self.process_btn.setEnabled(False)
        self.status_label.setText("Processing...")
        self.log("Batch processing started...")
        self.processed_images = []
        
        auto_crop = self.auto_crop_cb.isChecked()
        deskew = self.deskew_cb.isChecked()
        rotate180 = self.rotate_cb.isChecked()
        
        for i, img_path in enumerate(self.raw_images):
            self.log(f"Processing page {i+1}/{len(self.raw_images)}...")
            processed_path = PostProcessor.process_image(img_path, auto_crop, deskew, rotate180)
            self.processed_images.append(processed_path)
            QApplication.processEvents() # Keep UI responsive
        
        self.status_label.setText("Processed")
        self.save_btn.setEnabled(True)
        self.log("Batch processing finished.")
        self.update_preview(self.processed_images[-1])
        self.save_pdf()

    @Slot(str)
    def on_scan_error(self, message):
        self.status_label.setText("Error")
        self.start_btn.setEnabled(True)
        self.stop_btn.setEnabled(False)
        self.log(f"ERROR: {message}")
        
        if "Double feed" in message:
            QMessageBox.critical(self, "Double Feed Detected", 
                               f"A double feed occurred.\nLast good page is shown in preview.\n{message}")
        else:
            QMessageBox.critical(self, "Scan Error", message)

    def save_pdf(self):
        file_path, _ = QFileDialog.getSaveFileName(self, "Save PDF", os.path.expanduser("~/scanned_doc.pdf"), "PDF Files (*.pdf)")
        if file_path:
            success = create_pdf(self.processed_images, file_path)
            if success:
                self.log(f"PDF saved to {file_path}")
                QMessageBox.information(self, "Success", f"PDF saved successfully to:\n{file_path}")
                
                # Cleanup intermediate files and reset session
                if os.path.exists("temp_scan"):
                    shutil.rmtree("temp_scan")
                os.makedirs("temp_scan")
                self.processed_images = []
                self.page_count_label.setText("Pages: 0")
                self.preview_scene.clear()
                self.save_btn.setEnabled(False)
                self.log("Intermediate files deleted and session reset.")
            else:
                self.log("Failed to save PDF.")
                QMessageBox.warning(self, "Error", "Failed to save PDF.")

if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = ScanSnapApp()
    window.show()
    sys.exit(app.exec())
