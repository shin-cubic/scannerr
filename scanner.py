import subprocess
import re
import os
import threading
import shutil
from PySide6.QtCore import QObject, Signal, QThread

class ScannerDevice:
    def __init__(self, name, vendor, model, type):
        self.name = name
        self.vendor = vendor
        self.model = model
        self.type = type

    def __str__(self):
        return f"{self.vendor} {self.model} ({self.name})"

class ScannerManager:
    @staticmethod
    def list_devices():
        try:
            result = subprocess.run(["scanimage", "-L"], capture_output=True, text=True, check=True)
            devices = []
            # Example output: device `fujitsu:ScanSnap S1500:13054' is a FUJITSU ScanSnap S1500 scanner
            pattern = r"device `([^']+)' is a (\w+) ([^ ]+) (.*) scanner"
            for line in result.stdout.splitlines():
                match = re.search(pattern, line)
                if match:
                    devices.append(ScannerDevice(match.group(1), match.group(2), match.group(3), match.group(4)))
            return devices
        except Exception as e:
            print(f"Error listing devices: {e}")
            return []

    @staticmethod
    def get_options(device_name):
        try:
            result = subprocess.run(["scanimage", "-d", device_name, "-A"], capture_output=True, text=True, check=True)
            return result.stdout
        except Exception as e:
            print(f"Error getting options: {e}")
            return ""

class ScanWorker(QThread):
    progress = Signal(int, str)  # page_num, image_path
    finished = Signal(list)      # list of image_paths
    error = Signal(str)
    status_msg = Signal(str)

    def __init__(self, device_name, options, start_page=1):
        super().__init__()
        self.device_name = device_name
        self.options = options # dict of options
        self.start_page = start_page
        self.is_running = True
        self.temp_dir = "temp_scan"
        if not os.path.exists(self.temp_dir):
            os.makedirs(self.temp_dir)

    def run(self):
        # Check if scanadf exists, else use scanimage
        scan_cmd = "scanadf" if shutil.which("scanadf") else "scanimage"
        
        cmd = [scan_cmd, "-d", self.device_name]
        
        # Mapping options
        if "source" in self.options:
            cmd.extend(["--source", self.options["source"]])
        if "mode" in self.options:
            cmd.extend(["--mode", self.options["mode"]])
        if "resolution" in self.options:
            cmd.extend(["--resolution", str(self.options["resolution"])])
        
        if scan_cmd == "scanadf":
            cmd.extend(["--output-file", os.path.join(self.temp_dir, "page%04d.pnm")])
            cmd.extend(["--start-count", str(self.start_page)])
        else:
            cmd.extend(["--batch=" + os.path.join(self.temp_dir, "page%04d.pnm")])
            cmd.extend(["--batch-start", str(self.start_page)])

        # ScanSnap S1500 specific Fujitsu backend options
        if self.options.get("double_feed") and self.options["double_feed"] != "None":
            cmd.extend(["--df-action", "Stop"])
            if self.options["double_feed"] in ["Thickness", "Both"]:
                cmd.append("--df-thickness=yes")
            if self.options["double_feed"] in ["Length", "Both"]:
                cmd.append("--df-length=yes")

        # Hardware/Driver side Crop and Deskew (Reliable for S1500)
        if self.options.get("auto_crop"):
            cmd.append("--swcrop=yes")
        if self.options.get("deskew"):
            cmd.append("--swdeskew=yes")

        self.status_msg.emit(f"Running: {' '.join(cmd)}")
        
        try:
            # We use Popen to monitor output
            process = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            
            # Note: scanadf output files directly. We can watch the directory.
            # However, monitoring stderr for errors like "Double feed" is crucial.
            
            last_count = 0
            while self.is_running:
                # Check for new files
                files = sorted([f for f in os.listdir(self.temp_dir) if f.endswith(".pnm")])
                if len(files) > last_count:
                    for i in range(last_count, len(files)):
                        self.progress.emit(i + 1, os.path.join(self.temp_dir, files[i]))
                    last_count = len(files)
                
                if process.poll() is not None:
                    break
                
                QThread.msleep(500)

            stdout, stderr = process.communicate()
            if process.returncode != 0:
                if "Double feed" in stderr:
                    self.error.emit(f"Double feed detected! {stderr}")
                else:
                    self.error.emit(f"Scan failed: {stderr}")
            else:
                files = sorted([os.path.join(self.temp_dir, f) for f in os.listdir(self.temp_dir) if f.endswith(".pnm")])
                self.finished.emit(files)

        except Exception as e:
            self.error.emit(str(e))

    def stop(self):
        self.is_running = False
