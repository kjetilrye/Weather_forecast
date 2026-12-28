# ruff: noqa: E402 -- configure Kivy before importing its window provider.
"""Optional real Kivy graphical smoke test (demo only; no MET requests).

Run from the project root: python tests/smoke_ui.py
On a Linux machine with SDL offscreen/OpenGL support:
SDL_VIDEODRIVER=offscreen python tests/smoke_ui.py --screenshots screenshots
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

os.environ["KIVY_NO_ARGS"] = "1"

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--screenshots", type=Path)
parser.add_argument(
    "--native-size", action="store_true", help="Test Exit at 800×480 without resizing"
)
args = parser.parse_args()
if args.screenshots:
    args.screenshots.mkdir(parents=True, exist_ok=True)

from kivy.config import Config

Config.set("graphics", "width", "800")
Config.set("graphics", "height", "480")
Config.set("graphics", "fullscreen", "0")

from kivy.app import App
from kivy.base import EventLoop
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.input.motionevent import MotionEvent

from oslo_weather_dashboard.main import run


class TestTouch(MotionEvent):
    def __init__(self, x, y):
        super().__init__(
            "smoke",
            1234,
            {
                "x": x / (Window.width - 1),
                "y": y / (Window.height - 1),
            },
            is_touch=True,
            type_id="touch",
        )
        self.profile = ["pos"]

    def depack(self, args):
        self.sx, self.sy = args["x"], args["y"]
        super().depack(args)


def tap(x, y):
    touch = TestTouch(x, y)
    EventLoop.post_dispatch_input("begin", touch)
    EventLoop.post_dispatch_input("end", touch)


def capture(page, name):
    app = App.get_running_app()
    assert app.page == page, f"Expected page {page}, got {app.page}"
    if args.screenshots:
        result = Window.screenshot(name=str(args.screenshots / f"{name}.png"))
        print("Captured:", result)


def step0(_):
    app = App.get_running_app()
    assert tuple(Window.size) == (800, 480)
    assert app.board.demo and len(app.board.days) == 3
    assert Window.allow_screensaver, "Desktop display blanking was inhibited"
    capture(0, "overview")
    # Tap the second overview card, not a Python method.
    tap(400, 230)
    assert app.page == 2, "Overview card touch failed"
    Clock.schedule_once(step1, 0.4)


def step1(_):
    capture(2, "tomorrow")
    tap(200, 36)
    Clock.schedule_once(step2, 0.4)


def step2(_):
    capture(1, "today")
    tap(468, 36)
    Clock.schedule_once(step3, 0.4)


def step3(_):
    capture(3, "day-3")
    app = App.get_running_app()
    tap(606, 36)
    assert app.paused, "Pause touch failed"
    # Emulate a duplicate input provider reporting the same physical tap.
    tap(606, 36)
    assert app.paused, "Duplicate Pause tap changed state back to unpaused"
    assert app.board.paused, "Dashboard did not retain paused state"
    app.refresh(0)
    assert app.paused and app.board.paused, "Refresh lost paused state"
    app.next_page_at = time.monotonic() - 1
    app.tick(0)
    assert app.page == 3, "Paused navigation still rotated"
    tap(80, 36)
    assert app.page == 0 and app.paused, "Manual page navigation failed while paused"
    tap(468, 36)
    assert app.page == 3 and app.paused
    # Wait longer than the 0.5 s duplicate-event guard; a genuine new
    # touch should Resume the rotation.
    Clock.schedule_once(step_resume, 0.65)


def step_resume(_):
    app = App.get_running_app()
    tap(606, 36)
    assert not app.paused, "Resume touch failed"
    tap(606, 36)
    assert not app.paused, "Duplicate Resume tap changed state back to paused"
    app.next_page_at = time.monotonic() - 1
    app.tick(0)
    assert app.page == 0, "Automatic page cycle did not wrap to overview"
    app.on_key(Window, 275, 0, "", [])
    assert app.page == 1, "Right-arrow navigation failed"
    app.on_key(Window, 276, 0, "", [])
    assert app.page == 0, "Left-arrow navigation failed"
    # Check a different window size, including the touch coordinate transform.
    if not args.native_size:
        Window.size = (1000, 600)
    Clock.schedule_once(step4, 0.6)


def step4(_):
    app = App.get_running_app()
    if tuple(Window.size) == (1000, 600):
        assert abs(app.board.surface.scale - 1.25) < 0.01
        tap(324 * 1.25, 36 * 1.25)
        assert app.page == 2, "Scaled touch navigation failed"
    elif not args.native_size:
        print("Window manager rejected test resize; 800×480 tests still passed")
    # Exit with a genuine touch on the new button, not App.stop() in the test.
    scale = app.board.surface.scale
    tap(725 * scale, 36 * scale)
    assert app.stopping, "Exit touch did not stop the Kivy application"
    print(
        "PASS: four demo screens, card and navigation touches, pause/resume and duplicate-event guard, refresh while paused, rotation, keyboard, touch Exit"
    )


sys.argv = ["main.py", "--demo", "--windowed"]
Clock.schedule_once(step0, 2.5)
run()
