"""Input-policy unit tests (no touchscreen or Kivy dependency)."""

import configparser
import unittest

from oslo_weather_dashboard.main import configure_input


class InputPolicyTests(unittest.TestCase):
    def config(self):
        c = configparser.RawConfigParser()
        c.add_section("input")
        c.set("input", "%(name)s", "probesysfs,provider=mtdev")
        c.set("input", "custom", "mtdev,/dev/input/event4")
        c.set("input", "mouse", "mouse")
        c.set("input", "tuio", "tuio,127.0.0.1:3333")
        return c

    def test_desktop_uses_compositor_events(self):
        for env in ({"WAYLAND_DISPLAY": "wayland-0"}, {"DISPLAY": ":0"}):
            with self.subTest(env=env):
                config = self.config()
                configure_input(config, environ=env)
                self.assertFalse(config.has_option("input", "%(name)s"))
                self.assertFalse(config.has_option("input", "custom"))
                self.assertTrue(config.has_option("input", "tuio"))
                self.assertIn("disable_on_activity", config.get("input", "mouse"))
                self.assertIn("disable_multitouch", config.get("input", "mouse"))

    def test_direct_console_retains_raw_provider(self):
        config = self.config()
        configure_input(config, environ={})
        self.assertTrue(config.has_option("input", "%(name)s"))
        self.assertTrue(config.has_option("input", "custom"))

    def test_explicit_raw_touch_override_keeps_provider(self):
        config = self.config()
        configure_input(
            config, raw_touch=True, environ={"WAYLAND_DISPLAY": "wayland-0"}
        )
        self.assertTrue(config.has_option("input", "%(name)s"))
        self.assertTrue(config.has_option("input", "custom"))

    def test_missing_input_section_is_created(self):
        config = configparser.RawConfigParser()
        configure_input(config, environ={})
        self.assertTrue(config.has_option("input", "mouse"))


if __name__ == "__main__":
    unittest.main()
