"""
keypad.py - Direct GPIO Matrix Keypad Scanner for Raspberry Pi Pico (RP2040)
Derives rows x cols dynamically from row_pins and col_pins and returns 'GP<row>-GP<col>'.
"""

try:
    import machine
except ImportError:
    machine = None
import time


class Keypad:
    """Direct GPIO matrix scanner returning 'GP<row>-GP<col>' key IDs."""

    def __init__(self, row_pins=(), col_pins=(), debounce_ms=40):
        self.row_pins = tuple(row_pins)
        self.col_pins = tuple(col_pins)
        self.debounce_ms = int(debounce_ms)
        self.last_key = None
        self.last_key_time = 0

        if machine is not None:
            self.restore_rows()
            self.col_objs = [machine.Pin(p, machine.Pin.IN, machine.Pin.PULL_UP) for p in self.col_pins]
        else:
            self.row_objs = []
            self.col_objs = []

    def prepare_wake(self, wake_row):
        """Drive only wake_row LOW and float other rows as High-Z inputs before sleep."""
        if machine is None:
            return
        new_rows = []
        for p in self.row_pins:
            if p == wake_row:
                new_rows.append(machine.Pin(p, machine.Pin.OUT, value=0))
            else:
                new_rows.append(machine.Pin(p, machine.Pin.IN))
        self.row_objs = new_rows

    def restore_rows(self):
        """Restore all row pins to OUT HIGH for normal matrix scanning."""
        if machine is None:
            return
        self.row_objs = [machine.Pin(p, machine.Pin.OUT, value=1) for p in self.row_pins]

    def read_raw_key(self):
        """Return 'GP<row>-GP<col>' for currently pressed button, or None."""
        if machine is None:
            return None
        for r_num, row_pin in zip(self.row_pins, self.row_objs):
            row_pin.value(0)
            time.sleep_us(20)
            detected = None
            for c_num, col_pin in zip(self.col_pins, self.col_objs):
                if col_pin.value() == 0:
                    detected = "GP{}-GP{}".format(r_num, c_num)
                    break
            row_pin.value(1)
            if detected is not None:
                return detected
        return None

    def scan_key(self):
        """Return pressed key once per button press (with debounce)."""
        now = time.ticks_ms()
        key = self.read_raw_key()

        if key is None:
            if self.last_key is not None and time.ticks_diff(now, self.last_key_time) >= self.debounce_ms:
                self.last_key = None
            return None

        if key != self.last_key:
            self.last_key = key
            self.last_key_time = now
            return key

        return None

    def wait_for_key(self, timeout_ms=9000):
        """Block until a key is pressed or timeout_ms expires."""
        start = time.ticks_ms()
        while time.ticks_diff(time.ticks_ms(), start) < timeout_ms:
            key = self.scan_key()
            if key:
                return key
            time.sleep_ms(15)
        return None
