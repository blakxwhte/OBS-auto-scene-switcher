# OBS Scene Switcher

A lightweight Windows desktop utility that changes the **active OBS scene** when your mouse moves between monitors.

Assign an OBS scene to each display, press **Start switching**, and OBS follows your cursor.

## Features

- OBS WebSocket **5.x** support (OBS Studio 28 and newer)
- Detects connected displays and their actual desktop coordinates
- Assigns a different OBS scene to each monitor
- Supports displays positioned left, right, above, or below the primary display
- Dark Windows settings interface
- System-tray controls
- Saves monitor assignments and connection settings
- Attempts to reconnect if OBS temporarily disconnects
- OBS password stays in memory for the current session and is not written to the config file

## Requirements

- Windows 10 or Windows 11
- Python 3.10 or newer
- OBS Studio 28 or newer

## Install

Open PowerShell in the project directory:

\`\`\`powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
python auto.py
\`\`\`

If PowerShell blocks virtual-environment activation, run the app directly:

\`\`\`powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe auto.py
\`\`\`

## Configure OBS

1. Open OBS Studio.
2. Open **Tools → WebSocket Server Settings**.
3. Enable **Enable WebSocket server**.
4. Use port **4455**, unless you intentionally changed it.
5. Set a WebSocket password and keep it private.
6. Apply the settings.

The app connects to \`127.0.0.1:4455\` by default. If OBS runs on another computer, enter that computer's reachable address and port.

**Security:** Keep OBS WebSocket password protection enabled. Do not expose the WebSocket port to the public internet. The app does not save your password; enter it again after restarting.

## Use it

1. Launch the app.
2. Enter your OBS WebSocket password.
3. Click **Connect / Load scenes**.
4. Choose an OBS scene for each detected monitor.
5. Click **Save settings**.
6. Click **Start switching**.
7. Move your mouse to another monitor. OBS changes to that monitor's assigned scene.

Closing the window minimizes the app to the system tray. Use the tray menu to reopen it, start or stop switching, or exit.

## Monitor detection

The app reads each display's actual desktop rectangle, including negative coordinates. It does not assume that displays are arranged in one horizontal row or have equal widths.

If a display has no scene assigned, moving the cursor there does not change the current OBS scene.

## Configuration

Settings are stored in:

\`\`\`text
%APPDATA%\OBS Scene Switcher\config.json
\`\`\`

The file contains the OBS host, port, and monitor-to-scene assignments. It does not contain the WebSocket password.

## Build a Windows executable

With the virtual environment activated:

\`\`\`powershell
pip install pyinstaller
pyinstaller --noconfirm --clean --onefile --windowed --name "OBS Scene Switcher" auto.py
\`\`\`

The executable will be created in \`dist\OBS Scene Switcher.exe\`.

## Troubleshooting

- **Connection refused:** Confirm OBS is open and its WebSocket server is enabled on the configured port.
- **Authentication failed:** Re-enter the OBS WebSocket password.
- **No scenes appear:** Click **Connect / Load scenes** after OBS has fully started.
- **Monitor missing:** Click **Refresh displays** and confirm the display is enabled in Windows Display Settings.
- **Scene does not change:** Assign a scene to that monitor and confirm the app is connected to OBS.

## Project structure

\`\`\`text
OBS-auto-scene-switcher/
├── auto.py
├── requirements.txt
├── README.md
└── .gitignore
\`\`\`

## Scope

This project switches the OBS **program scene** based on the monitor containing the mouse cursor. It does not switch scenes based on focused applications, audio activity, or window titles.
