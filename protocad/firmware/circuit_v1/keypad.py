"""
keypad.py - Configurable Direct Matrix Keypad Driver for Raspberry Pi Pico (RP2040)
Supports any RxC matrix (8x3, 8x8, 4x4) or disabled mode via config.py.
"""

try:
    import machine
except ImportError:
    machine = None

import time

DEFAULT_KEYMAP = [
    ["1",  "2",  "3" ],
    ["4",  "5",  "6" ],
    ["7",  "8",  "9" ],
    ["10", "11", "12"],
    ["13", "14", "15"],
    ["16", "17", "18"],
    ["19", "20", "21"],
    ["22", "23", "24"],
]
DEFAULT_KEYMAP_8X8 = DEFAULT_KEYMAP
DEFAULT_ROW_PINS = (3, 4, 5, 7, 9, 10, 11, 6)
DEFAULT_COL_PINS = (2, 8, 13)


class KeypadMatrix:
    """Direct GPIO Keypad Matrix Scanner with debouncing & hold-to-repeat."""

    def __init__(self, row_pins=DEFAULT_ROW_PINS, col_pins=DEFAULT_COL_PINS,
                 keymap=None, debounce_ms=40, hold_repeat_ms=550, enabled=True):
        self.row_pin_nums = list(row_pins) if row_pins else []
        self.col_pin_nums = list(col_pins) if col_pins else []
        self.keymap = keymap if keymap is not None else DEFAULT_KEYMAP
        self.debounce_ms = int(debounce_ms)
        self.hold_repeat_ms = int(hold_repeat_ms)
        self.enabled = bool(enabled and self.row_pin_nums and self.col_pin_nums and self.keymap)

        self.rows = []
        self.cols = []

        if machine is not None and self.enabled:
            self.rows = [machine.Pin(p, machine.Pin.OUT, value=1) for p in self.row_pin_nums]
            self.cols = [machine.Pin(p, machine.Pin.IN, machine.Pin.PULL_UP) for p in self.col_pin_nums]

        self.last_press_time = 0
        self.current_key = None
        self.key_reported = False

    @classmethod
    def from_config(cls, cfg):
        kp = cfg.get("keypad", {})
        return cls(
            row_pins=kp.get("rows", []),
            col_pins=kp.get("cols", []),
            keymap=kp.get("keymap", []),
            debounce_ms=kp.get("debounce_ms", 40),
            hold_repeat_ms=kp.get("hold_repeat_ms", 550),
            enabled=kp.get("enabled", False),
        )

    def active_buttons(self):
        ids = []
        for row in self.keymap:
            for cell in row:
                if cell:
                    ids.append(cell)
        return ids

    def get_raw_key(self):
        if machine is None or not self.enabled:
            return None

        for r_idx, row_pin in enumerate(self.rows):
            if r_idx >= len(self.keymap):
                break
            row_map = self.keymap[r_idx]
            row_pin.value(0)
            time.sleep_us(5)

            detected = None
            for c_idx, col_pin in enumerate(self.cols):
                if c_idx < len(row_map) and col_pin.value() == 0:
                    if row_map[c_idx]:
                        detected = row_map[c_idx]
                        break

            row_pin.value(1)
            if detected is not None:
                return detected

        return None

    def is_pressed(self):
        return self.get_raw_key() is not None

    def scan(self):
        if machine is None or not self.enabled:
            return None

        now = time.ticks_ms()
        raw_key = self.get_raw_key()

        if raw_key is None:
            if self.current_key is not None:
                if time.ticks_diff(now, self.last_press_time) >= self.debounce_ms:
                    self.current_key = None
                    self.key_reported = False
            return None

        if raw_key != self.current_key:
            self.current_key = raw_key
            self.last_press_time = now
            self.key_reported = True
            return raw_key

        if not self.key_reported:
            if time.ticks_diff(now, self.last_press_time) >= self.debounce_ms:
                self.key_reported = True
                return self.current_key
        elif self.hold_repeat_ms and time.ticks_diff(now, self.last_press_time) >= self.hold_repeat_ms:
            self.last_press_time = now - (self.hold_repeat_ms - 200)
            return self.current_key

        return None


KeypadMatrix8x8 = KeypadMatrix
KeypadMatrix4x4 = KeypadMatrix


def create_keypad(row_pins=DEFAULT_ROW_PINS, col_pins=DEFAULT_COL_PINS, keymap=None, enabled=True):
    return KeypadMatrix(row_pins=row_pins, col_pins=col_pins, keymap=keymap, enabled=enabled)
