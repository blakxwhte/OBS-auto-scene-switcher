"""OBS Scene Switcher: switch OBS scenes when the cursor moves between monitors."""
from __future__ import annotations

import json
import math
import os
import threading
import time
from pathlib import Path
from typing import Any

import obsws_python as obs
import pyautogui
import pystray
from PIL import Image, ImageDraw
from screeninfo import get_monitors

APP_NAME = "OBS Scene Switcher"
CONFIG_DIR = Path(os.environ.get("APPDATA", str(Path.home()))) / APP_NAME
CONFIG_FILE = CONFIG_DIR / "config.json"
DEFAULT_HOST, DEFAULT_PORT = "127.0.0.1", 4455
POLL_INTERVAL, RECONNECT_INTERVAL = 0.15, 5.0
pyautogui.FAILSAFE = False


def load_config() -> dict[str, Any]:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    defaults = {"host": DEFAULT_HOST, "port": DEFAULT_PORT, "assignments": {}}
    if not CONFIG_FILE.exists():
        save_config(defaults)
        return defaults
    try:
        with CONFIG_FILE.open(encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            raise ValueError("Config must be an object")
        defaults.update(data)
        return defaults
    except (OSError, ValueError, json.JSONDecodeError):
        try:
            CONFIG_FILE.replace(CONFIG_FILE.with_suffix(".invalid.json"))
        except OSError:
            pass
        save_config(defaults)
        return defaults


def save_config(config: dict[str, Any]) -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    temp = CONFIG_FILE.with_suffix(".tmp")
    with temp.open("w", encoding="utf-8") as f:
        json.dump(config, f, indent=2)
    temp.replace(CONFIG_FILE)


def scene_names_from(response: Any) -> list[str]:
    result = []
    for scene in getattr(response, "scenes", []) or []:
        if isinstance(scene, dict):
            name = scene.get("sceneName") or scene.get("scene_name")
        else:
            name = getattr(scene, "scene_name", None) or getattr(scene, "sceneName", None)
        if name and str(name) not in result:
            result.append(str(name))
    return result


def monitor_id(index: int, monitor: Any) -> str:
    return f"{index}:{getattr(monitor, 'name', None) or 'Display ' + str(index + 1)}"


class App:
    def __init__(self, root: Any) -> None:
        import tkinter as tk
        from tkinter import ttk

        self.tk, self.ttk, self.root = tk, ttk, root
        self.config = load_config()
        self.host = tk.StringVar(value=str(self.config.get("host", DEFAULT_HOST)))
        self.port = tk.StringVar(value=str(self.config.get("port", DEFAULT_PORT)))
        self.password = tk.StringVar()
        self.status = tk.StringVar(value="Not connected")
        self.connection = tk.StringVar(value="OBS disconnected")
        self.monitors: list[Any] = []
        self.scenes: list[str] = []
        self.assignments: dict[str, Any] = {}
        self.combos: dict[str, Any] = {}
        self.client: Any = None
        self.client_lock = threading.Lock()
        self.stop_event = threading.Event()
        self.worker: threading.Thread | None = None
        self.saved_password = ""
        self.last_scene: str | None = None
        self.last_reconnect = 0.0
        self.tray: Any = None
        self.closing = False
        self.build_ui()
        self.refresh_monitors()
        self.build_tray()

    def build_ui(self) -> None:
        ttk = self.ttk
        self.root.title(APP_NAME)
        self.root.geometry("790x650")
        self.root.minsize(690, 550)
        self.root.configure(bg="#10151d")
        self.root.protocol("WM_DELETE_WINDOW", self.hide)

        style = ttk.Style()
        style.theme_use("clam")
        style.configure(".", font=("Segoe UI", 10))
        style.configure("TFrame", background="#10151d")
        style.configure("Panel.TFrame", background="#192230")
        style.configure("TLabel", background="#10151d", foreground="#e8eef7")
        style.configure("Muted.TLabel", background="#10151d", foreground="#94a3b8")
        style.configure("Panel.TLabel", background="#192230", foreground="#e8eef7")
        style.configure("Header.TLabel", background="#10151d", foreground="#f8fafc",
                        font=("Segoe UI Semibold", 22))
        style.configure("TEntry", fieldbackground="#0d131c", foreground="#f8fafc",
                        insertcolor="#f8fafc")
        style.configure("TCombobox", fieldbackground="#0d131c", foreground="#f8fafc",
                        background="#263449", arrowcolor="#e8eef7")
        style.map("TCombobox", fieldbackground=[("readonly", "#0d131c")],
                  foreground=[("readonly", "#f8fafc")])
        style.configure("TButton", background="#263449", foreground="#ffffff",
                        borderwidth=0, padding=(12, 8))
        style.map("TButton", background=[("active", "#354861")])
        style.configure("Accent.TButton", background="#2563eb", foreground="#ffffff",
                        padding=(15, 9))
        style.map("Accent.TButton", background=[("active", "#1d4ed8")])
        style.configure("Stop.TButton", background="#7f1d1d", foreground="#ffffff",
                        padding=(15, 9))

        outer = ttk.Frame(self.root, padding=24)
        outer.pack(fill="both", expand=True)
        ttk.Label(outer, text="OBS SCENE SWITCHER", style="Header.TLabel").pack(anchor="w")
        ttk.Label(outer, text="Your cursor moves. OBS follows.",
                  style="Muted.TLabel").pack(anchor="w", pady=(4, 18))

        panel = ttk.Frame(outer, style="Panel.TFrame", padding=16)
        panel.pack(fill="x", pady=(0, 14))
        ttk.Label(panel, textvariable=self.connection, style="Panel.TLabel",
                  font=("Segoe UI Semibold", 11)).pack(anchor="w")
        ttk.Label(panel, textvariable=self.status, style="Panel.TLabel").pack(
            anchor="w", pady=(5, 0))

        conn = ttk.LabelFrame(outer, text=" OBS CONNECTION ", padding=13)
        conn.pack(fill="x", pady=(0, 14))
        for col, label in enumerate(("Host", "WebSocket port", "Password")):
            ttk.Label(conn, text=label).grid(row=0, column=col, sticky="w")
        ttk.Entry(conn, textvariable=self.host).grid(row=1, column=0, sticky="ew",
                                                      padx=(0, 10), pady=(5, 0))
        ttk.Entry(conn, textvariable=self.port, width=10).grid(row=1, column=1,
                                                               sticky="ew", padx=(0, 10), pady=(5, 0))
        ttk.Entry(conn, textvariable=self.password, show="•").grid(row=1, column=2,
                                                                   sticky="ew", pady=(5, 0))
        ttk.Button(conn, text="Connect / Load scenes",
                   command=self.connect_obs).grid(row=1, column=3, padx=(10, 0), pady=(5, 0))
        conn.columnconfigure(2, weight=1)

        heading = ttk.Frame(outer)
        heading.pack(fill="x", pady=(2, 8))
        ttk.Label(heading, text="MONITOR ASSIGNMENTS",
                  font=("Segoe UI Semibold", 11)).pack(side="left")
        ttk.Button(heading, text="Refresh displays",
                   command=self.refresh_monitors).pack(side="right")
        self.monitor_panel = ttk.Frame(outer, style="Panel.TFrame", padding=12)
        self.monitor_panel.pack(fill="both", expand=True)

        actions = ttk.Frame(outer)
        actions.pack(fill="x", pady=(16, 0))
        self.start_button = ttk.Button(actions, text="Start switching",
                                       style="Accent.TButton", command=self.start)
        self.start_button.pack(side="left")
        self.stop_button = ttk.Button(actions, text="Stop", style="Stop.TButton",
                                      command=self.stop, state="disabled")
        self.stop_button.pack(side="left", padx=(8, 0))
        ttk.Button(actions, text="Save settings", command=self.save).pack(side="right")
        ttk.Label(outer, text="In OBS: Tools → WebSocket Server Settings → Enable WebSocket server.",
                  style="Muted.TLabel").pack(anchor="w", pady=(13, 0))

    def refresh_monitors(self) -> None:
        try:
            self.monitors = get_monitors()
        except Exception as exc:
            self.status.set(f"Display detection failed: {exc}")
            return
        for child in self.monitor_panel.winfo_children():
            child.destroy()
        self.assignments.clear()
        self.combos.clear()
        if not self.monitors:
            self.ttk.Label(self.monitor_panel, text="No displays detected.",
                           style="Panel.TLabel").pack(anchor="w")
            return
        for col, label in enumerate(("DISPLAY", "RESOLUTION / POSITION", "OBS SCENE")):
            self.ttk.Label(self.monitor_panel, text=label, style="Panel.TLabel").grid(
                row=0, column=col, sticky="w", padx=8, pady=6)
        for i, monitor in enumerate(self.monitors):
            key = monitor_id(i, monitor)
            name = getattr(monitor, "name", None) or f"Display {i + 1}"
            bounds = f"{monitor.width} × {monitor.height}  ({monitor.x}, {monitor.y})"
            var = self.tk.StringVar(value=self.config.get("assignments", {}).get(key, ""))
            self.assignments[key] = var
            self.ttk.Label(self.monitor_panel, text=f"{i + 1}. {name}",
                           style="Panel.TLabel").grid(row=i + 1, column=0,
                                                       sticky="w", padx=8, pady=9)
            self.ttk.Label(self.monitor_panel, text=bounds,
                           style="Panel.TLabel").grid(row=i + 1, column=1,
                                                       sticky="w", padx=8, pady=9)
            combo = self.ttk.Combobox(self.monitor_panel, textvariable=var,
                                      values=self.scenes, width=25)
            combo.grid(row=i + 1, column=2, sticky="ew", padx=8, pady=6)
            self.combos[key] = combo
        self.monitor_panel.columnconfigure(2, weight=1)
        if not self.scenes:
            self.status.set("Connect to OBS to load your scene list.")

    def connect_obs(self) -> bool:
        try:
            host = self.host.get().strip() or DEFAULT_HOST
            port = int(self.port.get().strip())
            if not 1 <= port <= 65535:
                raise ValueError("Port must be between 1 and 65535.")
            password = self.password.get()
            candidate = obs.ReqClient(host=host, port=port, password=password, timeout=4)
            candidate.get_version()
            scenes = scene_names_from(candidate.get_scene_list())
            if not scenes:
                candidate.disconnect()
                raise RuntimeError("OBS returned no scenes.")
            with self.client_lock:
                old, self.client = self.client, candidate
            if old:
                try:
                    old.disconnect()
                except Exception:
                    pass
            self.saved_password = password
            self.scenes = scenes
            self.last_scene = None
            self.connection.set(f"Connected to OBS at {host}:{port}")
            self.status.set(f"Loaded {len(scenes)} scenes.")
            for combo in self.combos.values():
                combo.configure(values=scenes)
            self.save()
            return True
        except Exception as exc:
            self.connection.set("OBS disconnected")
            self.status.set(f"Connection failed: {exc}")
            return False

    def save(self) -> None:
        try:
            port = int(self.port.get().strip())
            if not 1 <= port <= 65535:
                raise ValueError
        except ValueError:
            self.status.set("Enter a valid WebSocket port (1–65535).")
            return
        self.config["host"] = self.host.get().strip() or DEFAULT_HOST
        self.config["port"] = port
        self.config["assignments"] = {
            key: var.get().strip() for key, var in self.assignments.items()
            if var.get().strip()
        }
        save_config(self.config)
        self.status.set("Settings saved.")

    def monitor_at(self, x: int, y: int) -> tuple[str | None, Any | None]:
        for i, monitor in enumerate(self.monitors):
            if monitor.x <= x < monitor.x + monitor.width and monitor.y <= y < monitor.y + monitor.height:
                return monitor_id(i, monitor), monitor
        if not self.monitors:
            return None, None

        def distance(m: Any) -> float:
            px = min(max(x, m.x), m.x + m.width - 1)
            py = min(max(y, m.y), m.y + m.height - 1)
            return math.hypot(x - px, y - py)

        nearest = min(self.monitors, key=distance)
        return monitor_id(self.monitors.index(nearest), nearest), nearest

    def start(self) -> None:
        if self.worker and self.worker.is_alive():
            return
        self.save()
        if not self.client and not self.connect_obs():
            return
        if not self.scenes:
            self.status.set("Connect to OBS and load scenes first.")
            return
        self.stop_event.clear()
        self.worker = threading.Thread(target=self.switch_loop, daemon=True)
        self.worker.start()
        self.start_button.configure(state="disabled")
        self.stop_button.configure(state="normal")
        self.status.set("Watching cursor position…")

    def stop(self) -> None:
        self.stop_event.set()
        if hasattr(self, "start_button"):
            self.start_button.configure(state="normal")
            self.stop_button.configure(state="disabled")
        if not self.closing:
            self.status.set("Switching stopped.")

    def switch_loop(self) -> None:
        while not self.stop_event.is_set():
            try:
                x, y = pyautogui.position()
                key, monitor = self.monitor_at(x, y)
                scene = self.config.get("assignments", {}).get(key, "") if key else ""
                if scene and scene != self.last_scene:
                    with self.client_lock:
                        client = self.client
                    if client is None:
                        raise ConnectionError("OBS connection unavailable.")
                    client.set_current_program_scene(scene_name=scene)
                    self.last_scene = scene
                    display = getattr(monitor, "name", "Display")
                    self.root.after(0, lambda s=scene, d=display:
                                    self.status.set(f"Active scene: {s}  •  {d}"))
            except Exception as exc:
                with self.client_lock:
                    failed, self.client = self.client, None
                if failed:
                    try:
                        failed.disconnect()
                    except Exception:
                        pass
                now = time.monotonic()
                if now - self.last_reconnect >= RECONNECT_INTERVAL:
                    self.last_reconnect = now
                    try:
                        client = obs.ReqClient(
                            host=self.config.get("host", DEFAULT_HOST),
                            port=int(self.config.get("port", DEFAULT_PORT)),
                            password=self.saved_password, timeout=4)
                        client.get_version()
                        with self.client_lock:
                            self.client = client
                        self.last_scene = None
                        self.root.after(0, lambda: self.connection.set("OBS reconnected"))
                    except Exception as retry_error:
                        self.root.after(0, lambda e=str(retry_error):
                                        self.status.set(f"Reconnecting… {e}"))
                else:
                    self.root.after(0, lambda e=str(exc):
                                    self.status.set(f"OBS connection issue: {e}"))
            self.stop_event.wait(POLL_INTERVAL)

    def build_tray(self) -> None:
        try:
            image = Image.new("RGBA", (64, 64), (16, 21, 29, 255))
            draw = ImageDraw.Draw(image)
            draw.rounded_rectangle((7, 7, 57, 57), radius=12, fill=(37, 99, 235, 255))
            draw.ellipse((19, 19, 45, 45), outline="white", width=4)
            menu = pystray.Menu(
                pystray.MenuItem("Open", lambda icon, item: self.root.after(0, self.show)),
                pystray.MenuItem("Start", lambda icon, item: self.root.after(0, self.start)),
                pystray.MenuItem("Stop", lambda icon, item: self.root.after(0, self.stop)),
                pystray.MenuItem("Exit", lambda icon, item: self.root.after(0, self.quit)),
            )
            self.tray = pystray.Icon("obs_scene_switcher", image, APP_NAME, menu)
            self.tray.run_detached()
        except Exception as exc:
            self.status.set(f"Tray unavailable: {exc}")

    def hide(self) -> None:
        if self.tray:
            self.root.withdraw()
            self.status.set("Running in the system tray.")
        else:
            self.quit()

    def show(self) -> None:
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()

    def quit(self) -> None:
        if self.closing:
            return
        self.closing = True
        self.stop_event.set()
        if self.tray:
            try:
                self.tray.stop()
            except Exception:
                pass
        with self.client_lock:
            client, self.client = self.client, None
        if client:
            try:
                client.disconnect()
            except Exception:
                pass
        self.root.destroy()


def main() -> None:
    import tkinter as tk
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
