"""
OBS Scene Switcher with System Tray and Configurable Scenes

Requirements:
    pip install pystray pillow PySimpleGUI websocket-client pyautogui

Usage:
    - Run for development: python obs_scene_tray.py
    - First run will generate config.json in the same directory.
    - Edit scenes via System Tray > Settings.

Packaging (Windows executable):
    pyinstaller --onefile --windowed --add-data "config.json;." --add-data "app.ico;."
                --icon "app.ico" obs_scene_tray.py

"""
import os
import sys
import json
import threading
import time
import ctypes
import pyautogui
from websocket import create_connection
import pystray
from PIL import Image, ImageDraw
import PySimpleGUI as sg

# Constants\CONFIG_FILE = "config.json"
RUNNING = False
SWITCH_THREAD = None
ICON = None


def load_config():
    if not os.path.exists(CONFIG_FILE):
        default = {
            "host": "127.0.0.1",
            "port": 4444,
            "scenes": ["Left Monitor", "Right Monitor"]
        }
        with open(CONFIG_FILE, "w") as f:
            json.dump(default, f, indent=4)
        return default
    with open(CONFIG_FILE, "r") as f:
        return json.load(f)


def save_config(cfg):
    with open(CONFIG_FILE, "w") as f:
        json.dump(cfg, f, indent=4)


def show_settings():
    cfg = load_config()
    layout = [
        [sg.Text("OBS Host:"), sg.Input(cfg["host"], key="host")],
        [sg.Text("OBS Port:"), sg.Input(str(cfg["port"]), key="port")],
        [sg.Text("Scenes (one per line):")],
        [sg.Multiline('\n'.join(cfg["scenes"]), size=(30, 5), key="scenes")],
        [sg.Button("Save"), sg.Button("Cancel")]
    ]
    window = sg.Window("Settings", layout)
    event, values = window.read()
    if event == "Save":
        try:
            new_cfg = {
                "host": values["host"].strip(),
                "port": int(values["port"]),
                "scenes": [s.strip() for s in values["scenes"].splitlines() if s.strip()]
            }
            save_config(new_cfg)
            sg.popup("Settings saved. Please restart the app to apply changes.")
        except Exception as e:
            sg.popup(f"Error saving settings: {e}")
    window.close()


def create_image():
    # Simple icon: blue circle on transparent
    img = Image.new('RGBA', (64, 64), (0, 0, 0, 0))
    dc = ImageDraw.Draw(img)
    dc.ellipse((8, 8, 56, 56), fill=(0, 120, 215, 255))
    return img


def switch_loop():
    global RUNNING
    cfg = load_config()
    host = cfg["host"]
    port = cfg["port"]
    scenes = cfg["scenes"]

    user32 = ctypes.windll.user32
    user32.SetProcessDPIAware()
    total_width = user32.GetSystemMetrics(78)
    region_width = total_width / max(len(scenes), 1)

    try:
        ws = create_connection(f"ws://{host}:{port}")
    except Exception as e:
        print(f"Failed to connect to OBS: {e}")
        return

    current = None
    while RUNNING:
        x, _ = pyautogui.position()
        index = int(min(len(scenes) - 1, x // region_width))
        wanted = scenes[index]
        if wanted != current:
            msg = {"request-type": "SetCurrentScene", "scene-name": wanted}
            try:
                ws.send(json.dumps(msg))
                current = wanted
                print(f"Switched to: {wanted} (x={x})")
            except Exception as e:
                print(f"Error sending message: {e}")
        time.sleep(0.1)

    ws.close()


def start_switching(icon, item):
    global RUNNING, SWITCH_THREAD
    if not RUNNING:
        RUNNING = True
        SWITCH_THREAD = threading.Thread(target=switch_loop, daemon=True)
        SWITCH_THREAD.start()


def stop_switching(icon=None, item=None):
    global RUNNING
    RUNNING = False


def quit_app(icon, item):
    stop_switching()
    icon.stop()
    sys.exit(0)


def setup_tray():
    global ICON
    image = create_image()
    menu = pystray.Menu(
        pystray.MenuItem("Start", start_switching),
        pystray.MenuItem("Stop", stop_switching),
        pystray.MenuItem("Settings", lambda icon, item: show_settings()),
        pystray.MenuItem("Exit", quit_app)
    )
    ICON = pystray.Icon("obs_switcher", image, "OBS Switcher", menu)
    ICON.run()


if __name__ == "__main__":
    setup_tray()

