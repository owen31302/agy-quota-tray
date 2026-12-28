# Antigravity Quota Tray

Track weekly Antigravity model quotas in the Pop!_OS COSMIC system tray.

![Antigravity quota tray showing 34.3% remaining and the reset countdown](docs/agy-branded-menu.png)

## Features

- The Antigravity badge identifies the tray icon. The ring shows the lowest available remaining percentage, rounded to a whole number.
- Green means above 35% remaining, amber means above 15% through 35%, and red means 15% or less.
- The menu shows the exact remaining percentage and a reset countdown when available. Model group names appear when multiple quota entries are reported.

## Requirements

- Python 3.10 or later.
- GTK 3, AyatanaAppIndicator3, and pycairo.
- The Antigravity CLI (`agy`) on your `PATH`, signed in to your Antigravity account.

## Installation

Install the system packages on Pop!_OS or Ubuntu:

```sh
sudo apt install python3-gi python3-cairo gir1.2-gtk-3.0 gir1.2-ayatanaappindicator3-0.1
```

Download and extract **Source code (tar.gz)** from the [latest release](https://github.com/owen31302/agy-quota-tray/releases/latest). Open a terminal in the extracted directory.

## Usage

From the project directory, start the tray:

```sh
/usr/bin/python3 agy_quota_tray.py
```

### Start at login

Open the tray icon menu and check **Start at login** to launch the tray
automatically when you sign in to Pop!_OS COSMIC. Uncheck it to turn off
automatic startup. The tray stays open for your current session.

## Development version

Clone the repository if you want to test unreleased changes or contribute:

```sh
git clone https://github.com/owen31302/agy-quota-tray.git
cd agy-quota-tray
```

## Refresh behavior

The tray reads quota via `agy usage --json` at launch and every five minutes. Select **Refresh now** for an immediate update. The same row shows the last successful refresh time.

If the CLI query fails or returns no quota data, the tray shows an error indicator and the menu explains what happened.
