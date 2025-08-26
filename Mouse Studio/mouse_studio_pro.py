# mouse_studio_pro.py
# Professional Black x Yellow Mouse Studio with Dark/Light Mode
import sys, json, time, threading
from pathlib import Path

try:
    import hid
except: hid = None

try:
    import pyautogui
except: pyautogui = None

try:
    from pynput import mouse as pynput_mouse, keyboard as pynput_keyboard
    PYNPUT_AVAILABLE = True
except: PYNPUT_AVAILABLE = False

from PySide6.QtWidgets import (
    QApplication, QWidget, QHBoxLayout, QVBoxLayout, QLabel, QPushButton,
    QStackedWidget, QListWidget, QFrame, QSpinBox, QComboBox, QColorDialog,
    QTextEdit, QLineEdit, QFileDialog, QMessageBox
)
from PySide6.QtGui import QFont, QColor, QPainter, QBrush
from PySide6.QtCore import Qt, QPropertyAnimation, QRect

APP_TITLE = "Mouse Studio — Ahmed"
PROFILES_DIR = Path("profiles")
TEMPLATES_DIR = Path("device_templates")
PROFILES_DIR.mkdir(exist_ok=True)
TEMPLATES_DIR.mkdir(exist_ok=True)

def bytes_to_hex(b: bytes):
    return " ".join(f"{x:02X}" for x in b)

def hex_str_to_bytes(s: str):
    s = s.strip().lower().replace("0x", "").replace(",", " ").replace("-", " ")
    parts = s.split()
    if len(parts) == 1 and len(parts[0]) % 2 == 0:
        try: return bytes.fromhex(parts[0])
        except: pass
    out = []
    for p in parts:
        if p == "": continue
        out.append(int(p, 16))
    return bytes(out)

class ColorPreview(QWidget):
    def __init__(self, rgb=(255,215,0)):
        super().__init__()
        self._color = QColor(*rgb)
        self.setFixedSize(72,36)
    def set_color(self, rgb):
        self._color = QColor(*rgb)
        self.update()
    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = self.rect().adjusted(4,4,-4,-4)
        p.setBrush(QBrush(self._color))
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(r, 8,8)

class MouseStudio(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_TITLE)
        self.resize(1150,720)
        self.dark_mode = True
        self.hdev = None
        self.current_device = None
        self.loaded_template = None
        self.chosen_rgb = (255,215,0)
        self.button_map = {}
        self.macro_actions = []
        self.recording = False

        self.update_styles()  # Dark mode by default

        main = QHBoxLayout(self)
        main.setContentsMargins(12,12,12,12)

        # Sidebar
        sidebar = QFrame()
        sidebar.setFixedWidth(240)
        sidebar.setStyleSheet("background:#070707; border-radius:10px;")
        sb = QVBoxLayout(sidebar)
        logo = QLabel("🛡️  Mouse Studio"); logo.setFont(QFont("Segoe UI",16,QFont.Weight.Bold))
        logo.setStyleSheet("color:#FFD700;")
        sb.addWidget(logo,alignment=Qt.AlignCenter)
        sb.addSpacing(10)

        self.sbuttons = []
        for name in ("Dashboard","Buttons","DPI","RGB","Macros","Profiles"):
            b = QPushButton(name)
            b.setCursor(Qt.PointingHandCursor)
            b.setCheckable(True)
            b.setStyleSheet(self._sidebar_btn_qss())
            b.clicked.connect(lambda checked, n=name: self.switch_page(n))
            sb.addWidget(b)
            self.sbuttons.append((name,b))
        sb.addStretch()
        sb.addWidget(QLabel("v1.0 • Ahmed"))
        main.addWidget(sidebar)

        # Content
        content = QFrame()
        content.setStyleSheet("border-radius:8px;")
        cl = QVBoxLayout(content)
        cl.setContentsMargins(14,14,14,14)

        # Top controls
        top = QHBoxLayout()
        self.device_label = QLabel("Device: — (none)")
        top.addWidget(self.device_label)
        top.addStretch()
        self.scan_btn = QPushButton("🔄 Scan"); self.scan_btn.clicked.connect(self.scan_device)
        self.connect_btn = QPushButton("🔌 Connect"); self.connect_btn.clicked.connect(self.connect_device)
        self.disconnect_btn = QPushButton("❌ Disconnect"); self.disconnect_btn.clicked.connect(self.disconnect_device)
        self.mode_btn = QPushButton("🌗 Toggle Mode"); self.mode_btn.clicked.connect(self.toggle_mode)
        top.addWidget(self.scan_btn); top.addWidget(self.connect_btn); top.addWidget(self.disconnect_btn); top.addWidget(self.mode_btn)
        cl.addLayout(top)

        # Raw send
        raw_row = QHBoxLayout()
        self.raw_input = QLineEdit(); self.raw_input.setPlaceholderText("Raw HEX (e.g. 00 FF 01)")
        raw_send = QPushButton("Send Raw"); raw_send.clicked.connect(self.send_raw)
        raw_row.addWidget(self.raw_input); raw_row.addWidget(raw_send)
        cl.addLayout(raw_row)

        # Stacked pages
        self.stack = QStackedWidget()
        cl.addWidget(self.stack)

        # Dashboard
        dash = QFrame(); dlay = QVBoxLayout(dash)
        self.status_big = QLabel("No device connected"); self.status_big.setFont(QFont("Segoe UI",14,QFont.Weight.Bold))
        dlay.addWidget(self.status_big)
        self.log_box = QTextEdit(); self.log_box.setReadOnly(True); self.log_box.setFixedHeight(180)
        dlay.addWidget(QLabel("Activity Log")); dlay.addWidget(self.log_box)
        self.stack.addWidget(dash)

        # Buttons
        btns = QFrame(); bl = QVBoxLayout(btns)
        self.buttons_list = QListWidget()
        for n in ["Left Click","Right Click","Middle","DPI Up","DPI Down","Side 1","Side 2"]:
            self.buttons_list.addItem(n)
        bl.addWidget(QLabel("Buttons:")); bl.addWidget(self.buttons_list)
        assign_row = QHBoxLayout()
        self.action_combo = QComboBox(); self.action_combo.addItems(["Default","Macro1","Macro2","Keystroke","Disabled"])
        assign_row.addWidget(self.action_combo)
        assign_btn = QPushButton("Assign"); assign_btn.clicked.connect(self.assign_button_action)
        assign_row.addWidget(assign_btn)
        bl.addLayout(assign_row)
        self.stack.addWidget(btns)

        # DPI
        dpi = QFrame(); pl = QVBoxLayout(dpi)
        pl.addWidget(QLabel("DPI Stages"))
        self.dpi_spins = []
        for i in range(4):
            row = QHBoxLayout()
            lbl = QLabel(f"Stage {i+1}:")
            spin = QSpinBox(); spin.setRange(50,40000); spin.setValue(400*(i+1))
            self.dpi_spins.append(spin)
            row.addWidget(lbl); row.addWidget(spin)
            pl.addLayout(row)
        poll_row = QHBoxLayout(); poll_row.addWidget(QLabel("Polling Rate (Hz):"))
        self.poll_spin = QSpinBox(); self.poll_spin.setRange(125,2000); self.poll_spin.setValue(1000)
        poll_row.addWidget(self.poll_spin); pl.addLayout(poll_row)
        apply_dpi = QPushButton("Apply DPI"); apply_dpi.clicked.connect(self.apply_dpi)
        pl.addWidget(apply_dpi)
        self.stack.addWidget(dpi)

        # RGB
        rgb = QFrame(); rlay = QVBoxLayout(rgb)
        rlay.addWidget(QLabel("Lighting"))
        rowc = QHBoxLayout()
        self.color_preview = ColorPreview(self.chosen_rgb)
        rowc.addWidget(self.color_preview)
        self.color_btn = QPushButton("Choose Color"); self.color_btn.clicked.connect(self.pick_color)
        rowc.addWidget(self.color_btn)
        self.rgb_effect = QComboBox(); self.rgb_effect.addItems(["Static","Breath","Wave","Spectrum","Off"])
        rowc.addWidget(self.rgb_effect)
        rlay.addLayout(rowc)
        apply_rgb = QPushButton("Apply Lighting"); apply_rgb.clicked.connect(self.apply_rgb)
        rlay.addWidget(apply_rgb)
        self.stack.addWidget(rgb)

        # Macros
        macro = QFrame(); mlay = QVBoxLayout(macro)
        ctrl = QHBoxLayout()
        self.rec_btn = QPushButton("● Record"); self.rec_btn.clicked.connect(self.toggle_record)
        play_btn = QPushButton("▶ Play"); play_btn.clicked.connect(self.play_macro)
        ctrl.addWidget(self.rec_btn); ctrl.addWidget(play_btn)
        mlay.addLayout(ctrl)
        self.macro_list = QListWidget(); mlay.addWidget(self.macro_list)
        self.stack.addWidget(macro)

        # Profiles
        prof = QFrame(); prof_l = QVBoxLayout(prof)
        prof_l.addWidget(QLabel("Profiles / Templates"))
        pbtns = QHBoxLayout()
        save_p = QPushButton("Save Profile"); save_p.clicked.connect(self.save_profile)
        load_p = QPushButton("Load Profile"); load_p.clicked.connect(self.load_profile)
        load_t = QPushButton("Load Template"); load_t.clicked.connect(self.load_template)
        apply_t = QPushButton("Apply Template"); apply_t.clicked.connect(self.apply_loaded_template)
        pbtns.addWidget(save_p); pbtns.addWidget(load_p); pbtns.addWidget(load_t); pbtns.addWidget(apply_t)
        prof_l.addLayout(pbtns)
        self.stack.addWidget(prof)

        main.addWidget(content)
        self.switch_page("Dashboard")
        self._intro_anim()

    # ----- Dark/Light Mode -----
    def update_styles(self):
        if self.dark_mode:
            bg = "#0b0b0b"
            content_bg = "qlineargradient(x1:0,y1:0, x2:1, y2:0, stop:0 #000000, stop:1 #222200)"
            text = "#FFD700"
            btn_bg = "#FFFFFF"
            input_bg = "#111111"
        else:
            bg = "#FFFFFF"
            content_bg = "qlineargradient(x1:0,y1:0, x2:1, y2:0, stop:0 #FFFFEE, stop:1 #FFF8DC)"
            text = "#FFD700"
            btn_bg = "#FFFFFF"
            input_bg = "#FFF8DC"
        self.setStyleSheet(f"""
            QWidget {{ background:{bg}; color:{text}; font-family: 'Segoe UI', Arial; }}
            QPushButton {{ background:{btn_bg}; color:#000; border-radius:8px; padding:8px; font-weight:600; }}
            QPushButton:hover {{ filter: brightness(1.05); }}
            QLineEdit, QTextEdit, QListWidget {{ background:{input_bg}; color:{text}; border:1px solid #222; padding:6px; border-radius:6px; }}
            QLabel {{ color:{text}; }}
            QFrame#content {{ background:{content_bg}; border-radius:8px; }}
        """)

    def toggle_mode(self):
        self.dark_mode = not self.dark_mode
        self.update_styles()

    # Sidebar buttons
    def _sidebar_btn_qss(self):
        return """
            QPushButton { background: transparent; color: #FFD700; text-align:left; padding:10px 12px; border:none; font-size:14px; }
            QPushButton:checked { background: rgba(255,215,0,0.12); font-weight:700; border-left:4px solid #FFD700; }
            QPushButton:hover { background: rgba(255,215,0,0.06); }
        """

    # Intro animation
    def _intro_anim(self):
        anim = QPropertyAnimation(self, b"geometry")
        anim.setDuration(500)
        anim.setStartValue(QRect(600,300,200,140))
        anim.setEndValue(QRect(100,80,1150,720))
        anim.start()

    def switch_page(self, name):
        for (n,btn) in self.sbuttons: btn.setChecked(n==name)
        mapping = {"Dashboard":0,"Buttons":1,"DPI":2,"RGB":3,"Macros":4,"Profiles":5}
        self.stack.setCurrentIndex(mapping[name])

    def log(self, *parts):
        s = " ".join(str(p) for p in parts)
        self.log_box.append(f"[{time.strftime('%H:%M:%S')}] {s}")
        self.log_box.verticalScrollBar().setValue(self.log_box.verticalScrollBar().maximum())

    # --- Device/HID ---
    def scan_device(self):
        if hid is None: QMessageBox.critical(self,"Missing","hidapi not installed. pip install hidapi"); return
        devs = hid.enumerate()
        if not devs: QMessageBox.information(self,"Scan","No HID devices found."); return
        candidate = None
        for d in devs:
            prod = (d.get("product_string") or "").lower()
            if any(k in prod for k in ("mouse","gaming","logitech","razer")):
                candidate = d; break
        if candidate is None: candidate = devs[0]
        self.current_device = candidate
        vid = hex(candidate.get("vendor_id",0)); pid = hex(candidate.get("product_id",0))
        self.device_label.setText(f"Device: {candidate.get('product_string','?')} (VID:{vid} PID:{pid})")
        self.status_big.setText("Device selected")
        self.log("Scan selected:", candidate.get("product_string"), vid, pid)
        QMessageBox.information(self,"Scan Complete","Device selected. See top bar.")

    def connect_device(self):
        if hid is None: QMessageBox.critical(self,"Missing","hidapi not installed."); return
        if not self.current_device: QMessageBox.warning(self,"Connect","Run Scan first."); return
        try:
            dev = hid.device(); dev.open(self.current_device["vendor_id"], self.current_device["product_id"])
            try: dev.set_nonblocking(True)
            except: pass
            self.hdev = dev
            self.status_big.setText("Connected")
            self.log("Connected to", self.current_device.get("product_string"))
            QMessageBox.information(self,"Connected","Device connected successfully.")
        except Exception as e:
            QMessageBox.critical(self,"Connect Error",str(e)); self.log("Connect error:", e)

    def disconnect_device(self):
        if self.hdev:
            try: self.hdev.close()
            except: pass
            self.hdev = None
        self.status_big.setText("No device connected")
        self.log("Disconnected")

    def send_raw(self):
        if not self.hdev: QMessageBox.warning(self,"Raw Send","Connect device first."); return
        txt = self.raw_input.text().strip()
        if not txt: QMessageBox.warning(self,"Raw Send","Enter HEX packet."); return
        try: packet = hex_str_to_bytes(txt)
        except Exception as e: QMessageBox.critical(self,"Hex Error",f"Bad hex: {e}"); return
        try: self.hdev.write(packet); self.log("Sent raw:", bytes_to_hex(packet))
        except Exception as e: self.log("Raw send error:", e); QMessageBox.critical(self,"Send Error",str(e))

    # DPI & RGB
    def apply_dpi(self):
        if not self.hdev: QMessageBox.warning(self,"DPI","Connect first."); return
        vals = [s.value() for s in self.dpi_spins]
        self.log("Applying DPI:", vals)
        QMessageBox.information(self,"DPI","Sample DPI applied (device-specific).")
    def pick_color(self):
        c = QColorDialog.getColor()
        if not c.isValid(): return
        self.chosen_rgb = (c.red(),c.green(),c.blue()); self.color_preview.set_color(self.chosen_rgb); self.log("Color picked", self.chosen_rgb)
    def apply_rgb(self):
        if not self.hdev: QMessageBox.warning(self,"RGB","Connect first."); return
        self.log("Applying RGB:", self.chosen_rgb, self.rgb_effect.currentText())
        QMessageBox.information(self,"RGB","Sample RGB applied (device-specific).")

    # --- Macros ---
    def toggle_record(self):
        if not PYNPUT_AVAILABLE:
            QMessageBox.critical(self,"Missing","pynput not installed"); return
        if not self.recording: self.start_record()
        else: self.stop_record()
    def start_record(self):
        self.recording = True; self.macro_actions.clear(); self.macro_list.clear(); self.rec_btn.setText("■ Stop"); self.log("Macro recording started.")
        def on_move(x,y): self.macro_actions.append(("move",x,y,time.time())); self.macro_list.addItem(f"MOVE {x},{y}")
        def on_click(x,y,btn,pressed): typ="down" if pressed else "up"; self.macro_actions.append(("click",str(btn),typ,time.time())); self.macro_list.addItem(f"CLICK {btn} {typ}")
        def on_scroll(x,y,dx,dy): self.macro_actions.append(("scroll",dx,dy,time.time())); self.macro_list.addItem(f"SCROLL {dx},{dy}")
        def on_kp(key): self.macro_actions.append(("kdown",str(key),time.time())); self.macro_list.addItem(f"KDOWN {key}")
        def on_kr(key): self.macro_actions.append(("kup",str(key),time.time())); self.macro_list.addItem(f"KUP {key}")
        self.mouse_listener = pynput_mouse.Listener(on_move=on_move,on_click=on_click,on_scroll=on_scroll)
        self.kb_listener = pynput_keyboard.Listener(on_press=on_kp,on_release=on_kr)
        self.mouse_listener.start(); self.kb_listener.start()
    def stop_record(self):
        self.recording = False; self.rec_btn.setText("● Record")
        try: self.mouse_listener.stop(); self.kb_listener.stop()
        except: pass
        self.log("Macro stopped; events:", len(self.macro_actions))
    def play_macro(self):
        if not pyautogui: QMessageBox.warning(self,"Play Macro","pyautogui not installed"); return
        self.log("Playing macro with", len(self.macro_actions), "events")
        for ev in self.macro_actions:
            typ = ev[0]
            if typ=="move": pyautogui.moveTo(ev[1],ev[2],duration=0)
            elif typ=="click": btn = ev[1].replace("Button.","").lower(); pressed=ev[2]=="down"; pyautogui.click(button=btn)
            elif typ=="scroll": pyautogui.scroll(ev[1]*120)
            elif typ=="kdown": pyautogui.keyDown(ev[1].replace("Key.","").lower())
            elif typ=="kup": pyautogui.keyUp(ev[1].replace("Key.","").lower())
            time.sleep(0.01)
        self.log("Macro playback finished.")

    # Button assignment
    def assign_button_action(self):
        btn = self.buttons_list.currentItem()
        act = self.action_combo.currentText()
        if not btn: return
        self.button_map[btn.text()] = act; self.log("Button assigned:", btn.text(), "->", act)

    # Profiles
    def save_profile(self):
        name, ok = QFileDialog.getSaveFileName(self,"Save Profile",str(PROFILES_DIR),"JSON (*.json)")
        if not ok or not name: return
        data = {
            "dpi":[s.value() for s in self.dpi_spins],
            "polling":self.poll_spin.value(),
            "rgb_color":self.chosen_rgb,
            "rgb_effect":self.rgb_effect.currentText(),
            "button_map":self.button_map,
            "macros":self.macro_actions
        }
        with open(name,"w") as f: json.dump(data,f,indent=4)
        self.log("Profile saved:", name)

    def load_profile(self):
        name, ok = QFileDialog.getOpenFileName(self,"Load Profile",str(PROFILES_DIR),"JSON (*.json)")
        if not ok or not name: return
        with open(name,"r") as f: data=json.load(f)
        for s,val in zip(self.dpi_spins,data.get("dpi",[400,800,1200,1600])): s.setValue(val)
        self.poll_spin.setValue(data.get("polling",1000))
        self.chosen_rgb = tuple(data.get("rgb_color",(255,215,0))); self.color_preview.set_color(self.chosen_rgb)
        self.rgb_effect.setCurrentText(data.get("rgb_effect","Static"))
        self.button_map = data.get("button_map",{}); self.macro_actions = data.get("macros",[])
        self.log("Profile loaded:", name)

    def load_template(self):
        name, ok = QFileDialog.getOpenFileName(self,"Load Template",str(TEMPLATES_DIR),"JSON (*.json)")
        if not ok or not name: return
        with open(name,"r") as f: self.loaded_template = json.load(f)
        self.log("Template loaded:", name)

    def apply_loaded_template(self):
        if not self.loaded_template: QMessageBox.warning(self,"Template","No template loaded."); return
        tpl = self.loaded_template
        for s,val in zip(self.dpi_spins,tpl.get("dpi",[400,800,1200,1600])): s.setValue(val)
        self.poll_spin.setValue(tpl.get("polling",1000))
        self.chosen_rgb = tuple(tpl.get("rgb_color",(255,215,0))); self.color_preview.set_color(self.chosen_rgb)
        self.rgb_effect.setCurrentText(tpl.get("rgb_effect","Static"))
        self.button_map = tpl.get("button_map",{}); self.macro_actions = tpl.get("macros",[])
        self.log("Template applied")

if __name__=="__main__":
    app = QApplication(sys.argv)
    w = MouseStudio()
    w.show()
    sys.exit(app.exec())
