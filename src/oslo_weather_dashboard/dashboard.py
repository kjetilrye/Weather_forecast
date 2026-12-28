"""Touch-friendly 800 × 480 Kivy interface for the Oslo dashboard."""

from __future__ import annotations

import math
from datetime import UTC, datetime

from kivy.graphics import Color, Ellipse, Line, Rectangle, RoundedRectangle, Triangle
from kivy.uix.button import Button
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.label import Label
from kivy.uix.scatter import Scatter
from kivy.uix.widget import Widget
from kivy.utils import get_color_from_hex

from .weather import OSLO, Day, Point, compass, symbol_info

WIDTH = 800
HEIGHT = 480
BG = get_color_from_hex("#0D1928")
PANEL = get_color_from_hex("#182B40")
PANEL_ALT = get_color_from_hex("#20364D")
EDGE = get_color_from_hex("#2A4057")
TEXT = get_color_from_hex("#F4F8FC")
MUTED = get_color_from_hex("#A9BFD3")
ACCENT = get_color_from_hex("#7CE3D5")
ACCENT_DARK = get_color_from_hex("#123B41")
YELLOW = get_color_from_hex("#FFD170")
BLUE = get_color_from_hex("#8CCBFA")
CLOUD = get_color_from_hex("#DBE9F5")
CLOUD_BACK = get_color_from_hex("#A6C3DD")
WARNING = get_color_from_hex("#F5BE7D")
EXIT_FILL = get_color_from_hex("#4A2834")
EXIT_PRESSED = get_color_from_hex("#74384B")
EXIT_TEXT = get_color_from_hex("#FFD4DA")
WEEKDAYS = (
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
)
MONTHS = (
    "Jan",
    "Feb",
    "Mar",
    "Apr",
    "May",
    "Jun",
    "Jul",
    "Aug",
    "Sep",
    "Oct",
    "Nov",
    "Dec",
)


def date_text(day) -> str:
    return f"{day.day} {MONTHS[day.month - 1]}"


def day_name(index: int, day=None) -> str:
    if index == 0:
        return "Today"
    if index == 1:
        return "Tomorrow"
    return WEEKDAYS[day.weekday()] if day else "Day 3"


def one_decimal(value: float | None, unit: str = "") -> str:
    return "—" if value is None else f"{value:.1f}{unit}"


def degrees(value: float | None) -> str:
    if value is None:
        return "—"
    rounded = round(value)
    return f"{rounded}°".replace("-", "−")


def rect(layer, x, y, w, h, widget):
    """Place widgets using top-left coordinates in the logical 800×480 view."""
    widget.size_hint = (None, None)
    widget.pos = (x, HEIGHT - y - h)
    widget.size = (w, h)
    layer.add_widget(widget)
    return widget


def label(layer, text, x, y, w, h, font=18, color=TEXT, bold=False, align="left"):
    item = Label(
        text=text,
        font_size=font,
        bold=bold,
        color=color,
        halign=align,
        valign="middle",
        text_size=(w, h),
        size_hint=(None, None),
    )
    return rect(layer, x, y, w, h, item)


class Panel(Widget):
    def __init__(self, fill=PANEL, radius=14, border=None, **kwargs):
        super().__init__(**kwargs)
        self.fill = fill
        self.radius = radius
        self.border = border
        self.bind(pos=self.draw, size=self.draw)
        self.draw()

    def draw(self, *_):
        self.canvas.clear()
        with self.canvas:
            if self.border:
                Color(*self.border)
                RoundedRectangle(pos=self.pos, size=self.size, radius=[self.radius])
                Color(*self.fill)
                RoundedRectangle(
                    pos=(self.x + 1, self.y + 1),
                    size=(max(0, self.width - 2), max(0, self.height - 2)),
                    radius=[max(0, self.radius - 1)],
                )
            else:
                Color(*self.fill)
                RoundedRectangle(pos=self.pos, size=self.size, radius=[self.radius])


def panel(layer, x, y, w, h, fill=PANEL, radius=14, border=EDGE):
    return rect(layer, x, y, w, h, Panel(fill=fill, radius=radius, border=border))


def rule(layer, x, y, w):
    return panel(layer, x, y, w, 1, fill=EDGE, radius=0, border=None)


class TouchButton(Button):
    """A high-contrast, full-area touch target (no image-based button assets)."""

    def __init__(
        self, text="", selected=False, transparent=False, danger=False, **kwargs
    ):
        self.selected = selected
        self.transparent = transparent
        self.danger = danger
        super().__init__(
            text=text,
            font_size=17.5,
            bold=selected or danger,
            color=BG if selected else (EXIT_TEXT if danger else TEXT),
            background_normal="",
            background_down="",
            background_color=(0, 0, 0, 0),
            **kwargs,
        )
        self.bind(pos=self.draw, size=self.draw, state=self.draw)
        self.draw()

    def draw(self, *_):
        self.canvas.before.clear()
        if self.transparent:
            return
        with self.canvas.before:
            if self.danger:
                fill = EXIT_PRESSED if self.state == "down" else EXIT_FILL
            else:
                fill = (
                    ACCENT
                    if self.selected
                    else (EDGE if self.state == "down" else PANEL_ALT)
                )
            Color(*fill)
            RoundedRectangle(pos=self.pos, size=self.size, radius=[12])


def button(
    layer, text, x, y, w, h, action, selected=False, transparent=False, danger=False
):
    item = TouchButton(text, selected=selected, transparent=transparent, danger=danger)
    item.bind(on_release=lambda *_: action())
    return rect(layer, x, y, w, h, item)


class WeatherIcon(Widget):
    """Original vector-style weather glyphs, drawn natively with Kivy primitives."""

    def __init__(self, symbol: str, background=PANEL, **kwargs):
        super().__init__(**kwargs)
        self.family, _, self.night = symbol_info(symbol)
        self.background = background
        self.bind(pos=self.draw, size=self.draw)
        self.draw()

    def draw(self, *_):
        self.canvas.clear()
        s = min(self.width, self.height) / 100
        if s <= 0:
            return
        ox = self.x + (self.width - 100 * s) / 2
        oy = self.y + (self.height - 100 * s) / 2

        def xy(x, y):
            return ox + x * s, oy + y * s

        def ellipse(x, y, w, h, color):
            Color(*color)
            Ellipse(pos=xy(x, y), size=(w * s, h * s))

        def rounded(x, y, w, h, radius, color):
            Color(*color)
            RoundedRectangle(pos=xy(x, y), size=(w * s, h * s), radius=[radius * s])

        def line(coords, width, color):
            Color(*color)
            Line(
                points=[
                    v
                    for i in range(0, len(coords), 2)
                    for v in xy(coords[i], coords[i + 1])
                ],
                width=width * s,
                cap="round",
                joint="round",
            )

        def sun(cx, cy, r):
            if self.night:
                ellipse(cx - r, cy - r, 2 * r, 2 * r, YELLOW)
                ellipse(cx - r * 0.25, cy - r * 0.65, 2 * r, 2 * r, self.background)
            else:
                ellipse(cx - r, cy - r, 2 * r, 2 * r, YELLOW)
                for angle in range(0, 360, 45):
                    a = math.radians(angle)
                    line(
                        (
                            cx + (r + 6) * math.cos(a),
                            cy + (r + 6) * math.sin(a),
                            cx + (r + 13) * math.cos(a),
                            cy + (r + 13) * math.sin(a),
                        ),
                        3.5,
                        YELLOW,
                    )

        def cloud(y=28, back=False):
            if back:
                ellipse(38, y + 16, 40, 36, CLOUD_BACK)
                ellipse(62, y + 6, 27, 28, CLOUD_BACK)
                rounded(33, y + 5, 57, 24, 12, CLOUD_BACK)
            ellipse(18, y + 7, 34, 34, CLOUD)
            ellipse(36, y + 17, 42, 42, CLOUD)
            ellipse(62, y + 7, 29, 29, CLOUD)
            rounded(18, y, 73, 29, 14, CLOUD)

        with self.canvas:
            if self.family == "clear":
                sun(50, 50, 25)
            elif self.family == "partly":
                sun(35, 69, 18)
                cloud(19)
            elif self.family == "cloud":
                cloud(25, back=True)
            elif self.family in ("rain", "snow", "sleet", "thunder", "fog"):
                cloud(39)
                if self.family in ("rain", "sleet"):
                    for x in (29, 52, 74):
                        line((x, 29, x - 7, 12), 4, BLUE)
                if self.family in ("snow", "sleet"):
                    for x in (36, 69) if self.family == "snow" else (52,):
                        for a in (0, 60, 120):
                            a = math.radians(a)
                            line(
                                (
                                    x - 7 * math.cos(a),
                                    20 - 7 * math.sin(a),
                                    x + 7 * math.cos(a),
                                    20 + 7 * math.sin(a),
                                ),
                                2.3,
                                TEXT,
                            )
                if self.family == "thunder":
                    Color(*YELLOW)
                    Triangle(points=(*xy(49, 38), *xy(35, 17), *xy(58, 19)))
                    Triangle(points=(*xy(52, 24), *xy(66, 26), *xy(46, 3)))
                    line((76, 30, 70, 15), 3, BLUE)
                if self.family == "fog":
                    for y, start, end in ((27, 19, 89), (17, 11, 77), (7, 25, 85)):
                        line((start, y, end, y), 3.2, MUTED)
            else:
                line((35, 50, 65, 50), 5, MUTED)


def icon(layer, symbol, x, y, w, h):
    return rect(layer, x, y, w, h, WeatherIcon(symbol))


class Dashboard(FloatLayout):
    """Responsive canvas: one logical layout, scaled to the actual display."""

    def __init__(self, on_navigate, on_toggle, on_exit, **kwargs):
        super().__init__(**kwargs)
        self.on_navigate = on_navigate
        self.on_toggle = on_toggle
        self.on_exit = on_exit
        self.days: tuple[Day, ...] = ()
        self.page = 0
        self.paused = False
        self.status = "STARTING"
        self.model_time: datetime | None = None
        self.message = "Retrieving forecast…"
        self.demo = False

        with self.canvas.before:
            Color(*BG)
            self.background = Rectangle(pos=self.pos, size=self.size)
        self.surface = Scatter(
            size_hint=(None, None),
            size=(WIDTH, HEIGHT),
            do_rotation=False,
            do_scale=False,
            do_translation=False,
            auto_bring_to_front=False,
        )
        self.board = FloatLayout(size_hint=(None, None), size=(WIDTH, HEIGHT))
        self.surface.add_widget(self.board)
        self.add_widget(self.surface)
        self.bind(size=self.resize, pos=self.resize)
        self.resize()
        self.render()

    def resize(self, *_):
        self.background.pos = self.pos
        self.background.size = self.size
        self.surface.scale = min(self.width / WIDTH, self.height / HEIGHT)
        self.surface.center = self.center

    def update_clock(self):
        now = datetime.now(UTC).astimezone(OSLO)
        self.clock.text = now.strftime("%H:%M")
        self.clock_date.text = f"{WEEKDAYS[now.weekday()]}, {date_text(now.date())}"

    def set_state(
        self,
        *,
        days=None,
        status=None,
        model_time=None,
        message=None,
        demo=None,
        page=None,
        paused=None,
    ):
        if days is not None:
            self.days = tuple(days)
        if status is not None:
            self.status = status
        if model_time is not None:
            self.model_time = model_time
        if message is not None:
            self.message = message
        if demo is not None:
            self.demo = demo
        if page is not None:
            self.page = page
        if paused is not None:
            self.paused = paused
        self.render()

    def render(self):
        board = self.board
        board.clear_widgets()
        # Persistent masthead.
        label(board, "Oslo", 20, 9, 280, 43, font=35, bold=True)
        subtitle = (
            "3-day weather forecast" if self.page == 0 else "Detailed daily forecast"
        )
        label(board, subtitle, 22, 51, 400, 22, font=18, color=MUTED)
        self.clock = label(
            board, "", 548, 10, 232, 38, font=31, bold=True, align="right"
        )
        self.clock_date = label(
            board, "", 530, 51, 250, 22, font=16, color=MUTED, align="right"
        )
        self.update_clock()
        rule(board, 20, 80, 760)

        if not self.days or not any(d.points for d in self.days):
            self.no_data()
        elif self.page == 0:
            self.overview()
        else:
            self.detail(self.days[self.page - 1], self.page - 1)
        self.footer()

    def no_data(self):
        board = self.board
        panel(board, 20, 94, 760, 287)
        label(
            board,
            "Forecast unavailable" if self.status != "STARTING" else "Loading forecast",
            50,
            125,
            700,
            58,
            32,
            bold=True,
            align="center",
        )
        label(
            board,
            self.message or "No future forecast data in the cache.",
            75,
            190,
            650,
            82,
            20,
            MUTED,
            align="center",
        )
        if self.status == "SETUP":
            label(
                board,
                "Use --demo to preview without internet.",
                75,
                288,
                650,
                33,
                18,
                ACCENT,
                align="center",
            )
        elif self.status != "STARTING":
            label(
                board,
                "The dashboard will retry automatically.",
                75,
                288,
                650,
                34,
                18,
                ACCENT,
                align="center",
            )

    def overview(self):
        board = self.board
        for i, day in enumerate(self.days):
            x = 20 + i * 258
            panel(board, x, 94, 244, 287)
            label(board, day_name(i, day.day), x + 15, 103, 214, 30, 25, bold=True)
            suffix = " · remaining" if i == 0 else ""
            label(
                board, f"{date_text(day.day)}{suffix}", x + 16, 136, 214, 21, 16, MUTED
            )
            symbol = day.reference.symbol if day.reference else "unknown"
            _, condition, _ = symbol_info(symbol)
            icon(board, symbol, x + 82, 156, 80, 70)
            ref = day.reference.local.strftime("%H:%M") if day.reference else ""
            label(
                board,
                condition + (f" · {ref}" if ref else ""),
                x + 8,
                226,
                228,
                26,
                18,
                align="center",
            )
            label(
                board,
                degrees(day.high),
                x + 10,
                251,
                112,
                42,
                37,
                YELLOW,
                True,
                "center",
            )
            label(
                board, degrees(day.low), x + 122, 251, 112, 42, 32, BLUE, True, "center"
            )
            label(board, "HIGH °C", x + 10, 294, 112, 17, 13, MUTED, align="center")
            label(board, "LOW °C", x + 122, 294, 112, 17, 13, MUTED, align="center")
            rule(board, x + 13, 317, 218)
            precip_label = (
                "PRECIP. (PARTIAL)"
                if day.covered_hours < day.expected_hours
                else "PRECIP."
            )
            label(board, precip_label, x + 12, 325, 116, 17, 12, MUTED, align="center")
            label(board, "PEAK WIND", x + 128, 325, 105, 17, 12, MUTED, align="center")
            label(
                board,
                one_decimal(day.precipitation, " mm"),
                x + 8,
                344,
                123,
                29,
                22,
                TEXT,
                True,
                "center",
            )
            label(
                board,
                one_decimal(day.peak_wind, " m/s"),
                x + 126,
                344,
                111,
                29,
                20,
                TEXT,
                True,
                "center",
            )
            # Large invisible overlay makes the entire card a navigation target.
            button(
                board,
                "",
                x,
                94,
                244,
                287,
                lambda n=i + 1: self.on_navigate(n),
                transparent=True,
            )

    def detail(self, day: Day, index: int):
        board = self.board
        panel(board, 20, 94, 760, 57, fill=PANEL_ALT)
        title = f"{WEEKDAYS[day.day.weekday()]}, {date_text(day.day)}"
        label(board, title, 33, 100, 257, 26, 22, TEXT, True)
        label(
            board,
            "Remaining hours" if index == 0 else "Local time · Europe/Oslo",
            34,
            126,
            257,
            18,
            14,
            MUTED,
        )
        label(board, "HIGH / LOW °C", 292, 100, 150, 18, 12, MUTED, align="center")
        label(
            board,
            f"{degrees(day.high)} / {degrees(day.low)}",
            292,
            117,
            150,
            28,
            23,
            TEXT,
            True,
            "center",
        )
        pname = (
            "PRECIP. (PARTIAL)"
            if day.covered_hours < day.expected_hours
            else "TOTAL PRECIP."
        )
        label(board, pname, 444, 100, 165, 18, 12, MUTED, align="center")
        label(
            board,
            one_decimal(day.precipitation, " mm"),
            444,
            117,
            165,
            28,
            23,
            TEXT,
            True,
            "center",
        )
        label(board, "PEAK WIND", 609, 100, 164, 18, 12, MUTED, align="center")
        label(
            board,
            one_decimal(day.peak_wind, " m/s"),
            609,
            117,
            164,
            28,
            23,
            TEXT,
            True,
            "center",
        )
        if not day.details:
            panel(board, 20, 161, 760, 220)
            label(
                board,
                "No future forecast hours available for this date.",
                40,
                220,
                720,
                65,
                22,
                MUTED,
                align="center",
            )
            return
        if len(day.details) <= 4:
            # More space per forecast hour when only part of the day remains.
            count = len(day.details)
            w = min(320, (760 - (count - 1) * 8) / count)
            start_x = (WIDTH - (count * w + (count - 1) * 8)) / 2
            for i, point in enumerate(day.details):
                self.large_hour_card(point, start_x + i * (w + 8), 159, w)
        else:
            for i, point in enumerate(day.details):
                self.hour_card(point, 20 + (i % 4) * 192, 157 + (i // 4) * 112)

    def large_hour_card(self, point: Point, x: float, y: int, w: float):
        board = self.board
        panel(board, x, y, w, 222, radius=12)
        _, condition, _ = symbol_info(point.symbol)
        label(
            board,
            point.local.strftime("%H:%M"),
            x + 12,
            y + 9,
            w - 24,
            24,
            20,
            ACCENT,
            True,
            "center",
        )
        icon(board, point.symbol, x + (w - 75) / 2, y + 36, 75, 65)
        label(
            board,
            degrees(point.temperature),
            x + 10,
            y + 99,
            w - 20,
            45,
            38,
            TEXT,
            True,
            "center",
        )
        label(board, condition, x + 8, y + 143, w - 16, 24, 17, TEXT, align="center")
        rule(board, x + 12, y + 172, w - 24)
        amount, duration = point.precipitation
        rain = (
            f"{one_decimal(amount, ' mm')} / {duration}h" if amount is not None else "—"
        )
        label(
            board,
            f"Precip. {rain}",
            x + 8,
            y + 178,
            w - 16,
            19,
            15,
            MUTED,
            align="center",
        )
        wind = f"{compass(point.wind_direction)} {one_decimal(point.wind, ' m/s')}"
        humidity = "—" if point.humidity is None else f"{round(point.humidity)}% RH"
        label(
            board,
            f"{wind}  ·  {humidity}",
            x + 8,
            y + 197,
            w - 16,
            19,
            14,
            MUTED,
            align="center",
        )

    def hour_card(self, point: Point, x: int, y: int):
        board = self.board
        panel(board, x, y, 184, 110, radius=11)
        _, condition, _ = symbol_info(point.symbol)
        label(
            board,
            point.local.strftime("%H:%M"),
            x + 11,
            y + 4,
            112,
            22,
            17,
            ACCENT,
            True,
        )
        label(
            board, degrees(point.temperature), x + 10, y + 24, 112, 34, 29, TEXT, True
        )
        icon(board, point.symbol, x + 128, y + 6, 48, 48)
        label(board, condition, x + 11, y + 55, 163, 18, 15, TEXT)
        amount, duration = point.precipitation
        rainfall = (
            f"Precip. {one_decimal(amount, ' mm')} / {duration}h"
            if amount is not None
            else "Precip. —"
        )
        label(board, rainfall, x + 11, y + 75, 164, 15, 13.5, MUTED)
        wind = f"{compass(point.wind_direction)} {one_decimal(point.wind, ' m/s')}"
        humidity = "—" if point.humidity is None else f"{round(point.humidity)}% RH"
        label(board, f"{wind}  ·  {humidity}", x + 11, y + 90, 165, 16, 13.5, MUTED)

    def footer(self):
        board = self.board
        if self.demo:
            source = "DEMO · Synthetic data, not a real forecast"
            state = "DEMO"
            state_color = WARNING
        else:
            stamp = self.model_time.astimezone(OSLO) if self.model_time else None
            source = "Data: MET Norway" + (
                f" · Updated {date_text(stamp.date())}, {stamp:%H:%M}" if stamp else ""
            )
            state = self.status
            state_color = (
                WARNING if state in ("OFFLINE", "SETUP", "UNAVAILABLE") else ACCENT
            )
        if self.status == "OFFLINE" and self.message:
            source += " · cache"
        label(board, source, 22, 390, 580, 22, 14, MUTED)
        label(board, state, 603, 390, 175, 22, 14, state_color, True, "right")
        if self.days:
            nav = ["Overview", "Today", "Tomorrow", day_name(2, self.days[2].day)]
        else:
            nav = ["Overview", "Today", "Tomorrow", "Day 3"]
        for i, (text, (x, w)) in enumerate(
            zip(nav, ((20, 120), (148, 105), (261, 126), (395, 147)))
        ):
            button(
                board,
                text,
                x,
                420,
                w,
                48,
                lambda n=i: self.on_navigate(n),
                selected=self.page == i,
            )
        button(
            board,
            "Resume" if self.paused else "Pause",
            550,
            420,
            112,
            48,
            self.on_toggle,
        )
        button(board, "Exit", 670, 420, 110, 48, self.on_exit, danger=True)
