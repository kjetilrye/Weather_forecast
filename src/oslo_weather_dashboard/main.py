#!/usr/bin/env python3
"""Run the four-page Oslo weather dashboard."""

from __future__ import annotations

import argparse
import logging
import os
import threading
import time
import tomllib
from pathlib import Path

# Do not allow Kivy to consume this program's CLI flags.
os.environ.setdefault("KIVY_NO_ARGS", "1")

from .weather import ForecastClient, demo_payload, model_updated, summarize

TOGGLE_DEBOUNCE_SECONDS = 0.5


def configure_input(config, *, raw_touch=False, environ=None) -> None:
    """Avoid receiving each physical tap via both SDL2 and direct evdev.

    On a desktop, SDL2 receives touch/pointer events from the compositor.
    Keep direct input providers in console/KMS mode or with --raw-touch.
    Do not persist these settings in the user's global Kivy configuration.
    """
    environ = os.environ if environ is None else environ
    if not config.has_section("input"):
        config.add_section("input")
    config.set("input", "mouse", "mouse,disable_multitouch,disable_on_activity")
    desktop = bool(environ.get("WAYLAND_DISPLAY") or environ.get("DISPLAY"))
    if desktop and not raw_touch:
        direct_providers = {"probesysfs", "mtdev", "hidinput", "linuxwacom"}
        for name, value in list(config.items("input")):
            provider = value.split(",", 1)[0].strip().lower()
            if provider in direct_providers:
                config.remove_option("input", name)


def read_settings(path: Path) -> dict:
    with path.open("rb") as f:
        settings = tomllib.load(f)
    weather = settings.get("weather", {})
    display = settings.get("display", {})
    return {
        "contact": str(weather.get("contact", "")).strip(),
        "accept_met_terms": weather.get("accept_met_terms", False) is True,
        "refresh_minutes": max(30, int(weather.get("refresh_minutes", 30))),
        "rotation_seconds": max(5, int(display.get("rotation_seconds", 15))),
        "auto_rotate": display.get("auto_rotate", True) is True,
    }


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--windowed", action="store_true", help="Use an 800×480 desktop window"
    )
    parser.add_argument(
        "--demo", action="store_true", help="Use clearly labeled synthetic data"
    )
    parser.add_argument("--config", type=Path, default=Path("settings.toml"))
    parser.add_argument(
        "--raw-touch",
        action="store_true",
        help="Keep direct touchscreen providers even on a desktop",
    )
    args = parser.parse_args()
    try:
        settings = read_settings(args.config)
    except (OSError, ValueError, TypeError) as exc:
        parser.error(f"Cannot read {args.config}: {exc}")

    from kivy.config import Config

    Config.set("graphics", "width", "800")
    Config.set("graphics", "height", "480")
    Config.set("graphics", "resizable", "1")
    Config.set("graphics", "fullscreen", "0" if args.windowed else "auto")
    Config.set("graphics", "maxfps", "30")
    # Let the desktop compositor perform real monitor blanking and touch wake.
    Config.set("graphics", "allow_screensaver", "1")
    Config.set("kivy", "exit_on_escape", "1")
    configure_input(Config, raw_touch=args.raw_touch)

    from kivy.app import App
    from kivy.clock import Clock
    from kivy.core.window import Window

    from .dashboard import Dashboard

    class OsloWeatherApp(App):
        title = "Oslo Weather"

        def build(self):
            self.page = 0
            self.paused = not settings["auto_rotate"]
            self.last_toggle_at = float("-inf")
            self.next_page_at = time.monotonic() + settings["rotation_seconds"]
            self.client = None
            self.fetching = False
            self.stopping = False
            self.payload = None
            self.forecast_status = "STARTING"
            self.forecast_message = "Retrieving forecast…"
            self.board = Dashboard(self.navigate, self.toggle, self.stop)
            self.board.set_state(paused=self.paused, demo=args.demo)
            Window.allow_screensaver = True
            Window.bind(on_key_down=self.on_key)
            if args.demo:
                self.payload = demo_payload()
                self.forecast_status = "DEMO"
                self.present_forecast()
            elif not settings["contact"] or not settings["accept_met_terms"]:
                self.forecast_status = "SETUP"
                self.forecast_message = (
                    "Edit settings.toml: enter a real contact email or website "
                    "and accept the MET API terms. Then restart the application."
                )
                self.present_forecast()
            else:
                try:
                    self.client = ForecastClient(
                        settings["contact"], settings["refresh_minutes"]
                    )
                except ValueError as exc:
                    self.forecast_status = "SETUP"
                    self.forecast_message = str(exc)
                    self.present_forecast()
                if self.client:
                    if self.client.record:
                        self.payload = self.client.record.payload
                        self.forecast_status = "CACHED"
                        self.present_forecast()
                    Clock.schedule_once(self.refresh, 0)
            Clock.schedule_interval(self.tick, 1)
            Clock.schedule_interval(self.refresh, 60)
            return self.board

        def navigate(self, page: int):
            self.page = page % 4
            self.next_page_at = time.monotonic() + settings["rotation_seconds"]
            self.board.set_state(page=self.page)

        def toggle(self):
            now = time.monotonic()
            # A physical touchscreen tap can also arrive as a synthetic mouse
            # event. Ignore an immediate duplicate so Resume cannot instantly
            # toggle back to Pause while the UI is being rebuilt.
            if now - self.last_toggle_at < TOGGLE_DEBOUNCE_SECONDS:
                return
            self.last_toggle_at = now
            self.paused = not self.paused
            self.next_page_at = now + settings["rotation_seconds"]
            self.board.set_state(paused=self.paused)

        def on_key(self, _window, key, _scancode, _text, _mods):
            if key == 275:  # right
                self.navigate(self.page + 1)
            elif key == 276:  # left
                self.navigate(self.page - 1)
            elif key == 32:  # space
                self.toggle()
            else:
                return False
            return True

        def tick(self, _dt):
            self.board.update_clock()
            if not self.paused and time.monotonic() >= self.next_page_at:
                self.navigate(self.page + 1)

        def present_forecast(self):
            days = ()
            if self.payload:
                try:
                    days = summarize(self.payload)
                except (ValueError, KeyError, TypeError):
                    logging.exception("Could not summarise forecast")
            message = self.forecast_message
            if self.payload and not any(day.points for day in days):
                message = "The cached forecast has expired. Waiting for updated data."
            self.board.set_state(
                days=days,
                status=self.forecast_status,
                message=message,
                model_time=model_updated(self.payload) if self.payload else None,
                demo=args.demo,
                page=self.page,
                paused=self.paused,
            )

        def refresh(self, _dt):
            # Rebuild day summaries even when a request is not needed (midnight rollover).
            if args.demo:
                self.payload = demo_payload()
                self.present_forecast()
                return
            if self.client is None or self.fetching or self.stopping:
                return
            self.fetching = True

            def worker():
                try:
                    result = self.client.refresh()
                    # Network and disk I/O occur off the Kivy UI thread.
                    Clock.schedule_once(lambda _d: self.finish_refresh(result), 0)
                except Exception:
                    logging.exception("Unexpected weather refresh error")
                    Clock.schedule_once(lambda _d: self.refresh_failed(), 0)

            threading.Thread(target=worker, daemon=True, name="weather-refresh").start()

        def refresh_failed(self):
            self.fetching = False
            if not self.stopping:
                self.forecast_status = "OFFLINE" if self.payload else "UNAVAILABLE"
                self.forecast_message = "Unexpected refresh error; see terminal log."
                self.present_forecast()

        def finish_refresh(self, result):
            self.fetching = False
            if self.stopping:
                return
            self.payload = result.record.payload if result.record else None
            self.forecast_status = result.status.upper()
            self.forecast_message = result.message
            self.present_forecast()

        def on_stop(self):
            self.stopping = True

    OsloWeatherApp().run()


if __name__ == "__main__":
    run()
