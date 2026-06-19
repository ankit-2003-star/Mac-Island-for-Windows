# MacDock — macOS-style Top Dock for Windows

A lightweight, always-on-top menu-bar style dock that mimics the macOS look.

## Features
- **Auto-hides** completely above the screen edge
- **Shows** when your mouse touches the top-centre of the screen
- **Time** displayed in 12-hour format (IST / UTC+5:30)
- **Calendar popup** with month navigation — click 📅 to open
- **No taskbar icon** — runs silently in the background
- Pill-shaped dark glassmorphism design (macOS aesthetic)

## Requirements
```
Python 3.8+
tkinter  (built-in with standard Python on Windows)
pyinstaller  (only needed to build the .exe)
```

## Run directly with Python
```bash
python macdock.py
```

## Build a standalone .exe
```bash
# Option 1 – double-click build.bat
build.bat

# Option 2 – run manually
pip install pyinstaller
pyinstaller --onefile --noconsole --name "MacDock" macdock.py
```
The exe will appear in the `dist/` folder.

## Auto-start with Windows
1. Press **Win + R** → type `shell:startup` → press Enter
2. Copy a shortcut of `MacDock.exe` into that folder

## How it works
| Zone | Behaviour |
|------|-----------|
| Mouse at very top-centre (invisible strip) | Dock slides in |
| Mouse on dock | Dock stays visible |
| Mouse moves away | Dock hides after ~0.8 s |
| 📅 button | Toggles mini-calendar |
| ‹ / › in calendar | Navigate months |

## Customisation (edit macdock.py)
| Variable | Default | Description |
|----------|---------|-------------|
| `DOCK_WIDTH` | 420 | Width of the dock in px |
| `DOCK_HEIGHT` | 48 | Height of the dock in px |
| `HIDE_DELAY_MS` | 800 | Delay before auto-hiding |
| `UTC_OFFSET_H/M` | 5 / 30 | Timezone offset |
| `BG_ALPHA` | 210 | Transparency (0=invisible, 255=opaque) |
| `ACCENT_COLOR` | #30d158 | Apple-green accent |
