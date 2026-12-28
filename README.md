# Oslo Weather Dashboard

A Python and Kivy dashboard for the original Raspberry Pi Touch Display v1.1
(800×480 landscape). Run commands from the repository root so the app can
find `settings.toml`. Use `--config` to select another file.

## Ubuntu desktop

```bash
uv sync --locked
uv run oslo-weather-dashboard --demo --windowed
```

The demo uses synthetic data. VS Code F5 launches the same window with
the project interpreter in `.venv`. Omit `--windowed` for fullscreen.
The project pins Python 3.13 for Kivy wheel availability on Ubuntu.

![Three-day overview using synthetic demo data](screenshots/overview.png)

## What it displays

There are four consecutive pages. The dashboard advances every 15 seconds,
then starts again at the overview.

| Page | Content |
| --- | --- |
| 1 — Overview | Today, tomorrow and the following date: representative weather condition and its time, forecast high/low, precipitation and peak sustained wind. |
| 2 — Today | Remaining forecast hours, beginning at the current hour, and today's available forecast summary. |
| 3 — Tomorrow | Three-hourly samples of the forecast for the next calendar day. |
| 4 — Third day | Three-hourly samples for the following calendar day. |

Every detailed time card shows temperature (°C), weather symbol and condition,
precipitation (mm and its forecast interval), wind speed (m/s), wind-from
direction (N, NE, etc.), and relative humidity (RH). The displayed time and
calendar dates are in **Europe/Oslo**, including daylight-saving time.
The location is central Oslo (59.9139° N, 10.7522° E).

The three full-size daily-page screenshots are included under
`screenshots/`. All screenshots depict **synthetic demo data**, not real weather.

### Controls

- Tap a day card on the overview, or a navigation button at the bottom, to
  switch to that page directly. A manual page change resets the rotation timer.
- Tap **Pause** to stop automatic page changes; tap **Resume** to restart.
  Manual navigation still works when paused.
- Tap the red **Exit** button at the bottom right to close the application
  and return to the desktop. No keyboard is required.
- On a keyboard: left/right arrows change page, Space pauses/resumes, Esc
  exits the application.
- Default is fullscreen. `--windowed` opens an 800 × 480 resizable window.
  The layout scales to fit other window sizes without stretching.

## Raspberry Pi

Copy this repository without `.venv` to the Pi. Select landscape 800×480
in the desktop display settings and confirm that touch works. On Raspberry
Pi OS Trixie with Desktop, use the distribution packages from the project root.

```bash
sudo apt update
sudo apt install python3-kivy tzdata ca-certificates
PYTHONPATH=src /usr/bin/python3 -m oslo_weather_dashboard --demo
```

For live data on the Pi replace `--demo` with `--config settings.local.toml`.
Use `--raw-touch` only if the desktop does not deliver touch events.

## Live forecasts

The application uses the Norwegian Meteorological Institute's free
**Locationforecast 2.0 compact** service. No API key is needed. MET requires a
properly identifying User-Agent and appropriate cached request behaviour.
You must read and accept its [Terms of Service](https://docs.api.met.no/doc/TermsOfService)
before using the service.

Keep personal configuration separate from the tracked source:

```bash
cp settings.toml settings.local.toml
nano settings.local.toml
```

In the `[weather]` section replace the blank `contact` with your genuine
contact email address or website URL. This is sent to MET in the HTTP
User-Agent. Set `accept_met_terms = true` only once you have read and accepted
the terms. Do not use a made-up identifier or publish your personal
configuration to a Git repository.


```bash
uv run oslo-weather-dashboard --config settings.local.toml --windowed
```

### Additional settings

```toml
[weather]
contact = ""                 # Your genuine contact; blank blocks live requests
accept_met_terms = false     # Set true after reviewing the terms
refresh_minutes = 30         # Minimum interval (API cache expiry may make it longer)

[display]
rotation_seconds = 15        # Time per page; minimum 5 seconds
auto_rotate = true           # false starts the dashboard paused
```

The weather endpoint is defined in `weather.py`. If you later change the
location, update the coordinates, timezone and display name together.

## Forecast behaviour and units

- The forecast uses **three Oslo calendar dates**, not a rolling 72-hour
  window. Today includes the forecast from the current local hour onwards;
  it is not an observation or a complete historical weather summary.
- High and low values are the extremes among available forecast time steps.
  The overview's condition is the available forecast closest to local noon,
  or the earliest remaining step if noon has already passed. Its time is
  shown next to the condition.
- Daily precipitation is the sum of available, non-overlapping forecast
  intervals wholly inside the corresponding day. The dashboard labels a
  sum **PARTIAL** when not every relevant hour is covered. For detailed
  time cards, /1h and /6h refer to the API's next-hour or next-six-hour
  precipitation interval, starting at the displayed time; they are not
  extrapolated values. Snow/sleet precipitation is water-equivalent mm.
- Wind direction is the direction the wind comes **from**. Peak wind means
  the maximum available forecast wind speed, not a gust maximum. RH is
  relative humidity.
- Missing values are displayed as an em dash (—), not invented zeroes.
- The model update time is displayed in local time. **LIVE** means a
  successful API check, **CACHED** means locally retained data are being
  displayed without another request, **OFFLINE** means a recent update
  failed and retained data are used, and **UNAVAILABLE** means no usable
  forecast was obtained. Data beyond its forecast horizon is not reused as
  future weather.
- HTTP requests run in a background thread so that navigation and the
  display clock remain responsive. The app honours `Expires`, uses the
  original `Last-Modified` as `If-Modified-Since`, accepts gzip/deflate,
  persists the response in `~/.cache/oslo-weather-dashboard/forecast.json`
  (or `XDG_CACHE_HOME`), and backs off after failures, including 429
  responses with Retry-After. The cache holds data, not your contact address.
- A network connection is necessary for new live forecasts; cached forecasts
  remain available for their future time steps. No synthetic values are
  substituted for missing live data.

## Development

The package in `src/oslo_weather_dashboard` contains the application
(`main.py`), UI (`dashboard.py`) and forecast client and model (`weather.py`).

```bash
uv run pytest
uv run ruff check
uv run python tests/smoke_ui.py --native-size
uv run python tests/smoke_ui.py
```

The graphical tests simulate taps and exit automatically. The second also
requests a resize. For headless testing set `SDL_VIDEODRIVER=offscreen`
on systems with SDL offscreen and OpenGL support.

### Documentation and attribution

Forecast data: **Norwegian Meteorological Institute (MET Norway)**.
The dashboard is an independent project; its weather glyphs are original
Kivy drawings, not MET or Yr assets.

- [MET Locationforecast 2.0](https://api.met.no/weatherapi/locationforecast/2.0/documentation)
- [MET Locationforecast client guide](https://docs.api.met.no/doc/locationforecast/HowTO)
- [MET Terms of Service](https://docs.api.met.no/doc/TermsOfService)
- [Official original Raspberry Pi Touch Display](https://www.raspberrypi.com/documentation/accessories/display.html)
- [Raspberry Pi OS configuration](https://www.raspberrypi.com/documentation/computers/configuration.html)
- [Kivy installation](https://kivy.org/doc/stable/gettingstarted/installation.html)
- [Debian Trixie Kivy package](https://packages.debian.org/trixie/arm64/python3-kivy)
