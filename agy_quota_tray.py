#!/usr/bin/env python3
"""Antigravity Weekly Quota System Tray Indicator (GTK 3 + AyatanaAppIndicator3).

Polls `agy usage --json` in a background thread and displays the remaining
weekly limit percentage and reset countdown in the top bar / system tray.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import shutil
import subprocess
import tempfile
import threading
import gi

from tray_icon import draw_quota_icon

gi.require_version("Gtk", "3.0")
gi.require_version("AyatanaAppIndicator3", "0.1")

from gi.repository import AyatanaAppIndicator3 as AppIndicator  # noqa: E402
from gi.repository import GLib, Gtk  # noqa: E402

from autostart import login_item

APP_ID = "antigravity-quota-tray"
REFRESH_INTERVAL_SEC = 300  # 5 minutes
AGY_TIMEOUT_SEC = 30
ICON_DIR = os.path.join(tempfile.gettempdir(), "agy-quota-tray-icons")


def find_agy() -> str:
    return shutil.which("agy") or "/home/owen/.local/bin/agy"


def format_countdown(reset_iso: str) -> str:
    try:
        reset_time = dt.datetime.fromisoformat(reset_iso.replace("Z", "+00:00"))
        now = dt.datetime.now(dt.timezone.utc)
        delta = reset_time - now
        total_sec = int(delta.total_seconds())
        if total_sec <= 0:
            return "Resetting soon"
        days, rem = divmod(total_sec, 86400)
        hours, rem = divmod(rem, 3600)
        minutes, _ = divmod(rem, 60)
        if days > 0:
            return f"{days}d {hours}h"
        if hours > 0:
            return f"{hours}h {minutes}m"
        return f"{minutes}m"
    except Exception:
        return reset_iso


def fetch_usage() -> tuple[list[dict], str | None]:
    agy_bin = find_agy()
    try:
        proc = subprocess.run(
            [agy_bin, "usage", "--json"],
            capture_output=True,
            text=True,
            timeout=AGY_TIMEOUT_SEC,
            check=False,
        )
    except Exception as exc:
        return [], f"Exec failed: {exc}"

    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "").strip().splitlines()
        msg = err[-1] if err else f"exit code {proc.returncode}"
        return [], f"Query failed: {msg}"

    try:
        payload = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        return [], f"JSON parse error: {exc}"

    if payload.get("status") != "SUCCESS":
        return [], f"Unexpected status: {payload.get('status')}"

    groups = (
        payload.get("command", {})
        .get("data", {})
        .get("groups", [])
    )
    items: list[dict] = []
    for group in groups:
        g_name = group.get("name", "Unknown")
        for bucket in group.get("buckets", []):
            frac = bucket.get("remaining_fraction")
            pct = float(frac) * 100.0 if frac is not None else None
            items.append(
                {
                    "group": g_name,
                    "name": bucket.get("name", "Quota"),
                    "percent": pct,
                    "reset_time": bucket.get("reset_time", ""),
                }
            )
    return items, None


class QuotaTrayApp:
    def __init__(self) -> None:
        self._busy = False
        self._icon_slot = 0
        self.indicator = AppIndicator.Indicator.new(
            APP_ID,
            "dialog-information",
            AppIndicator.IndicatorCategory.APPLICATION_STATUS,
        )
        self.indicator.set_status(AppIndicator.IndicatorStatus.ACTIVE)
        self._set_ring_icon(None, "...", "Loading")
        self.indicator.set_label("", "")

        self.menu = Gtk.Menu()
        self.detail_items: list[Gtk.MenuItem] = []

        self.status_item = Gtk.MenuItem(label="Loading quota...")
        self.status_item.set_sensitive(False)
        self.status_item.set_no_show_all(True)
        self.status_item.show()
        self.menu.append(self.status_item)

        self.sep_top = Gtk.SeparatorMenuItem()
        self.menu.append(self.sep_top)

        self.refresh_item = Gtk.MenuItem(label="Refresh now")
        self.refresh_item.connect("activate", self.on_refresh_clicked)
        self.menu.append(self.refresh_item)

        self.menu.append(Gtk.SeparatorMenuItem())

        self.menu.append(login_item(APP_ID, "Antigravity Quota Tray", __file__, ("PATH",)))

        quit_item = Gtk.MenuItem(label="Quit")
        quit_item.connect("activate", self.on_quit_clicked)
        self.menu.append(quit_item)

        self.menu.show_all()
        self.indicator.set_menu(self.menu)

        self.trigger_refresh()
        GLib.timeout_add_seconds(REFRESH_INTERVAL_SEC, self.on_timer)

    def _set_ring_icon(
        self,
        percent: float | None,
        text: str,
        desc: str,
    ) -> None:
        self._icon_slot = 1 - self._icon_slot
        os.makedirs(ICON_DIR, exist_ok=True)
        icon_path = os.path.join(ICON_DIR, f"quota-{self._icon_slot}.png")
        draw_quota_icon(icon_path, percent, text)
        self.indicator.set_icon_full(icon_path, desc)

    def _clear_details(self) -> None:
        for item in self.detail_items:
            self.menu.remove(item)
        self.detail_items.clear()

    def _apply_result(self, items: list[dict], error: str | None) -> bool:
        self._busy = False
        self.refresh_item.set_sensitive(True)

        self._clear_details()

        if error or not items:
            self.indicator.set_label("", "")
            self._set_ring_icon(None, "!", "Quota Error")
            self.status_item.set_label(error or "No quota data available")
            self.status_item.show()
            return False

        self.status_item.hide()
        now_str = dt.datetime.now().strftime("%H:%M:%S")
        self.refresh_item.set_label(f"Refresh now · Last successful {now_str}")

        valid_pcts = [it["percent"] for it in items if it["percent"] is not None]
        primary_pct = min(valid_pcts) if valid_pcts else None

        if primary_pct is not None:
            pct_text = f"{primary_pct:.0f}"
            if primary_pct <= 15:
                desc = "Low Quota"
            elif primary_pct <= 35:
                desc = "Medium Quota"
            else:
                desc = "Quota OK"
            self.indicator.set_label("", "")
            self._set_ring_icon(primary_pct, pct_text, desc)
        else:
            self.indicator.set_label("", "")
            self._set_ring_icon(None, "?", "Quota Unknown")

        insert_pos = 0
        for it in items:
            pct = it["percent"]
            quota_label = f"{pct:.1f}% left" if pct is not None else "Remaining unknown"
            if len(items) > 1:
                quota_label = f"{it['group']} · {quota_label}"
            line1 = Gtk.MenuItem(label=quota_label)
            line1.set_sensitive(False)
            self.menu.insert(line1, insert_pos)
            self.detail_items.append(line1)
            insert_pos += 1

            if it["reset_time"]:
                countdown = format_countdown(it["reset_time"])
                reset_label = countdown if countdown == "Resetting soon" else f"Resets in {countdown}"
                line2 = Gtk.MenuItem(label=reset_label)
                line2.set_sensitive(False)
                self.menu.insert(line2, insert_pos)
                self.detail_items.append(line2)
                insert_pos += 1

        self.menu.show_all()
        return False

    def trigger_refresh(self) -> None:
        if self._busy:
            return
        self._busy = True
        self.refresh_item.set_sensitive(False)

        def worker() -> None:
            items, err = fetch_usage()
            GLib.idle_add(self._apply_result, items, err)

        threading.Thread(target=worker, daemon=True).start()

    def on_timer(self) -> bool:
        self.trigger_refresh()
        return True

    def on_refresh_clicked(self, _widget: Gtk.MenuItem) -> None:
        self.trigger_refresh()

    def on_quit_clicked(self, _widget: Gtk.MenuItem) -> None:
        Gtk.main_quit()


def main() -> None:
    QuotaTrayApp()
    Gtk.main()


if __name__ == "__main__":
    main()
