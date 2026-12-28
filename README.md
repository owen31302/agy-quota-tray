# agy-quota-tray

Track Antigravity weekly model quotas in the Pop!_OS COSMIC system tray.

The indicator uses Python 3, GTK 3, AyatanaAppIndicator3, and Cairo.

![Branded Antigravity quota tray on COSMIC showing 34.3% remaining and the reset countdown](docs/agy-branded-menu.png)

## Features

- **Branded quota ring**: The Antigravity badge identifies the tray icon, and the number shows the rounded percentage remaining.
- **Color-coded thresholds**:
  - Green (`#4ade80`): `> 35%` remaining
  - Amber (`#fbbf24`): `16% – 35%` remaining
  - Red (`#ff4d4f`): `≤ 15%` remaining
- **Auto-refresh**: Polls `agy usage --json` in a background thread every 5 minutes. The **Refresh now** menu item also shows the last successful refresh time.
- **Zero extra Python packages** on Pop!_OS / Ubuntu desktops with GTK 3, AyatanaAppIndicator3, and `pycairo` installed.

## Requirements

- `agy` CLI installed, logged in, and accessible in `PATH` (or `/home/<user>/.local/bin/agy`)
- Python 3.10+
- System packages: `python3-gi`, `gir1.2-gtk-3.0`, `gir1.2-ayatanaappindicator3-0.1`, `python3-cairo`

## Usage

```bash
python3 agy_quota_tray.py &
```
