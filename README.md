# agy-quota-tray

A lightweight Linux system tray indicator for **Antigravity (`agy`)** weekly model quotas, designed for **COSMIC / Wayland** desktops using **Python 3 + GTK 3 + AyatanaAppIndicator3 + Cairo**.

## Features

- **Crisp dynamic ring gauge**: Renders a transparent-background 64×64 PNG ring icon via `pycairo` (avoids COSMIC symbolic-mask issues that turn solid SVGs white).
- **Color-coded thresholds**:
  - Green (`#4ade80`): `> 35%` remaining
  - Amber (`#fbbf24`): `16% – 35%` remaining
  - Red (`#ff4d4f`): `≤ 15%` remaining
- **Multi-account support**: Polls multiple Google accounts configured in `accounts.json` via isolated `HOME` directories. The tray icon displays the lowest remaining percentage across accounts, and clicking it reveals each account's exact remaining % and reset countdown.
- **Zero extra Python packages** on Pop!_OS / Ubuntu desktops with GTK 3, AyatanaAppIndicator3, and `pycairo` installed.

## Requirements

- `agy` CLI installed and accessible in `PATH` (or `/home/<user>/.local/bin/agy`)
- Python 3.10+
- System packages: `python3-gi`, `gir1.2-gtk-3.0`, `gir1.2-ayatanaappindicator3-0.1`, `python3-cairo`

## Setup

1. Copy the example config and edit your account labels:

   ```bash
   cp accounts.example.json accounts.json
   ```

2. For each additional account with a custom `home`, log in once using an isolated `HOME`:

   ```bash
   mkdir -p ~/.agy-accounts/secondary ~/.agy-accounts/third
   HOME=~/.agy-accounts/secondary agy login
   HOME=~/.agy-accounts/third agy login
   ```

3. Run the tray indicator:

   ```bash
   python3 agy_quota_tray.py &
   ```

## Notes

- Non-interactive `agy usage --json` does not include the signed-in email address, so each entry's `email` / `label` is defined in `accounts.json`.
- `accounts.json` is ignored by git so personal emails are never committed.
