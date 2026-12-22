"""
rgb_strip.py - Configurable WS2812B / NeoPixel RGB Indicator Driver
Optional visual status indicator parameterized from config.py.
Safe no-op when disabled or when pin is None.
"""

import time

try:
    import machine
    import neopixel
except ImportError:
    machine = None
    neopixel = None

DEVICE_COLORS = {
    "tv": (0, 140, 255),
    "ac": (160, 255, 255),
    "soundbar": (255, 120, 0),
    "projector": (180, 0, 255),
}

COLOR_TX = (0, 255, 70)
COLOR_LEARN_STEP1 = (255, 160, 0)
COLOR_LEARN_STEP2 = (255, 0, 120)
COLOR_SUCCESS = (0, 255, 30)
COLOR_ERROR = (255, 0, 0)
COLOR_WARNING = (255, 200, 0)
COLOR_OFF = (0, 0, 0)


class RGBIndicator:
    """High-level controller for WS2812B / NeoPixel addressable RGB LED strip."""

    def __init__(self, pin=16, num_leds=8, brightness=0.25, enabled=True, device_colors=None):
        self.pin_num = pin
        self.num_leds = int(num_leds or 0)
        self.brightness = max(0.02, min(1.0, float(brightness)))
        self.device_colors = {
            k.lower(): tuple(v) for k, v in (device_colors or DEVICE_COLORS).items()
        }
        self.current_device = "tv"
        self.enabled = False
        self.np = None
        self.backlight_on = True

        if enabled and pin is not None and self.num_leds > 0 and machine is not None and neopixel is not None:
            try:
                pin_obj = machine.Pin(int(self.pin_num), machine.Pin.OUT)
                self.np = neopixel.NeoPixel(pin_obj, self.num_leds)
                self.enabled = True
                self.clear()
            except Exception as exc:
                print("[RGB] NeoPixel init notice: {} (disabled)".format(exc))
                self.enabled = False

    @classmethod
    def from_config(cls, cfg):
        rgb = cfg.get("rgb", {})
        return cls(
            pin=rgb.get("pin", None),
            num_leds=rgb.get("num_leds", 0),
            brightness=rgb.get("brightness", 0.25),
            enabled=rgb.get("enabled", False),
            device_colors=rgb.get("device_colors", DEVICE_COLORS),
        )

    def _scale(self, color, factor=1.0):
        b = self.brightness * factor
        return (
            min(255, max(0, int(color[0] * b))),
            min(255, max(0, int(color[1] * b))),
            min(255, max(0, int(color[2] * b))),
        )

    def show_color(self, color, factor=1.0):
        if not self.enabled or self.np is None:
            return
        scaled = self._scale(color, factor)
        try:
            for i in range(self.num_leds):
                self.np[i] = scaled
            self.np.write()
        except Exception:
            pass

    def clear(self):
        self.show_color(COLOR_OFF)

    def set_mode(self, device_name):
        self.current_device = str(device_name).lower()
        if not self.backlight_on:
            return
        self.show_color(self.device_colors.get(self.current_device, (0, 140, 255)))

    def restore_mode(self):
        self.set_mode(self.current_device)

    def set_brightness(self, level):
        self.brightness = max(0.02, min(1.0, float(level)))
        self.restore_mode()

    def toggle_backlight(self):
        self.backlight_on = not self.backlight_on
        if self.backlight_on:
            self.restore_mode()
        else:
            self.clear()
        return self.backlight_on

    def flash_tx(self, delay_ms=45):
        if not self.enabled or self.np is None:
            return
        self.show_color(COLOR_TX, factor=1.8)
        time.sleep_ms(delay_ms)
        self.restore_mode()

    def show_learn_step1(self):
        self.show_color(COLOR_LEARN_STEP1, factor=1.2)

    def show_learn_step2(self):
        self.show_color(COLOR_LEARN_STEP2, factor=1.5)

    def flash_success(self):
        if not self.enabled or self.np is None:
            return
        try:
            for i in range(self.num_leds):
                self.np[i] = self._scale(COLOR_SUCCESS, factor=1.5)
                self.np.write()
                time.sleep_ms(25)
            time.sleep_ms(150)
        except Exception:
            pass
        self.restore_mode()

    def flash_error(self):
        if not self.enabled or self.np is None:
            return
        for _ in range(3):
            self.show_color(COLOR_ERROR, factor=1.6)
            time.sleep_ms(80)
            self.clear()
            time.sleep_ms(60)
        self.restore_mode()

    def flash_warning(self):
        if not self.enabled or self.np is None:
            return
        for _ in range(2):
            self.show_color(COLOR_WARNING, factor=1.4)
            time.sleep_ms(90)
            self.clear()
            time.sleep_ms(70)
        self.restore_mode()

    def rainbow_cycle(self, loops=1, speed_ms=10):
        if not self.enabled or self.np is None:
            return

        def wheel(pos):
            if pos < 85:
                return (pos * 3, 255 - pos * 3, 0)
            if pos < 170:
                pos -= 85
                return (255 - pos * 3, 0, pos * 3)
            pos -= 170
            return (0, pos * 3, 255 - pos * 3)

        for _ in range(loops):
            for j in range(256):
                for i in range(self.num_leds):
                    self.np[i] = self._scale(wheel(((i * 256 // self.num_leds) + j) & 255), factor=1.0)
                self.np.write()
                time.sleep_ms(speed_ms)
        self.restore_mode()
