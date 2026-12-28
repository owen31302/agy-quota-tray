#!/usr/bin/env python3
"""Antigravity Weekly Quota System Tray Indicator (GTK 3 + AyatanaAppIndicator3).

Polls `agy usage --json` in a background thread and displays the remaining
weekly limit percentage and reset countdown in the top bar / system tray.
"""

from __future__ import annotations

import datetime as dt
import json
import math
import os
import shutil
import subprocess
import tempfile
import threading
import cairo
import gi

gi.require_version("Gtk", "3.0")
gi.require_version("AyatanaAppIndicator3", "0.1")

from gi.repository import AyatanaAppIndicator3 as AppIndicator  # noqa: E402
from gi.repository import GLib, Gtk  # noqa: E402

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


def _hex_to_rgb(hex_color: str) -> tuple[float, float, float]:
    h = hex_color.lstrip("#")
    return (
        int(h[0:2], 16) / 255.0,
        int(h[2:4], 16) / 255.0,
        int(h[4:6], 16) / 255.0,
    )


def render_ring_png(
    percent: float | None,
    text: str,
    color: str,
    slot: int,
) -> str:
    """Render a crisp 64x64 transparent-background PNG ring gauge via Cairo."""
    os.makedirs(ICON_DIR, exist_ok=True)
    size = 64
    cx = cy = size / 2.0
    radius = 25.0
    stroke = 7.0

    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, size, size)
    ctx = cairo.Context(surface)
    ctx.set_antialias(cairo.ANTIALIAS_BEST)

    # Background track ring (subtle translucent gray)
    ctx.set_line_width(stroke)
    ctx.set_source_rgba(0.65, 0.70, 0.78, 0.40)
    ctx.arc(cx, cy, radius, 0, 2 * math.pi)
    ctx.stroke()

    # Progress arc
    clamped = 0.0 if percent is None else max(0.0, min(100.0, percent))
    if clamped > 0:
        r, g, b = _hex_to_rgb(color)
        start_angle = -math.pi / 2.0
        end_angle = start_angle + (2 * math.pi * clamped / 100.0)
        ctx.set_line_cap(cairo.LINE_CAP_ROUND)
        ctx.set_source_rgba(r, g, b, 1.0)
        ctx.arc(cx, cy, radius, start_angle, end_angle)
        ctx.stroke()

    # Centered bold number (uses Cairo text extents for exact centering)
    if len(text) <= 2:
        font_size = 30.0
    elif len(text) == 3:
        font_size = 22.0
    else:
        font_size = 17.0

    ctx.select_font_face(
        "sans-serif",
        cairo.FONT_SLANT_NORMAL,
        cairo.FONT_WEIGHT_BOLD,
    )
    ctx.set_font_size(font_size)
    ext = ctx.text_extents(text)
    tx = cx - (ext.width / 2.0 + ext.x_bearing)
    ty = cy - (ext.height / 2.0 + ext.y_bearing)

    ctx.set_source_rgba(1.0, 1.0, 1.0, 1.0)
    ctx.move_to(tx, ty)
    ctx.show_text(text)

    path = os.path.join(ICON_DIR, f"quota-{slot}.png")
    surface.write_to_png(path)
    return path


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
        self._set_ring_icon(None, "...", "#94a3b8", "Loading")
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
        color: str,
        desc: str,
    ) -> None:
        self._icon_slot = 1 - self._icon_slot
        icon_path = render_ring_png(percent, text, color, self._icon_slot)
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
            self._set_ring_icon(None, "!", "#f59e0b", "Quota Error")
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
                color, desc = "#ff4d4f", "Low Quota"
            elif primary_pct <= 35:
                color, desc = "#fbbf24", "Medium Quota"
            else:
                color, desc = "#4ade80", "Quota OK"
            self.indicator.set_label("", "")
            self._set_ring_icon(primary_pct, pct_text, color, desc)
        else:
            self.indicator.set_label("", "")
            self._set_ring_icon(None, "?", "#94a3b8", "Quota Unknown")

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
