"""
keypad.py - Direct Keypad Matrix Driver for Raspberry Pi Pico (RP2040)
Scans 24 tactile buttons (8 Rows x 3 Columns) matched to the finalized
22x65 Perfboard Layout (models/circuit_default.json, Pico @ B15 rot=90).

Wiring (11 GPIO Pins on Pico Bottom Header, Physical Pins 1 to 20):
  Rows (8 Output Pins, active-LOW):
    - Row 0 (Row 31 Bus @ SW4, SW3, SW2):  GP3  (Pin 5  @ F22 -> F31)
    - Row 1 (Row 35 Bus @ SW5, SW6, SW7):  GP4  (Pin 6  @ G22 -> G32)
    - Row 2 (Row 41 Bus @ SW9, SW8, SW10): GP5  (Pin 7  @ H22 -> H41)
    - Row 3 (Row 45 Bus @ SW1, SW11, SW13):GP7  (Pin 10 @ K22 -> J24 -> J45)
    - Row 4 (Row 49 Bus @ SW14, SW12, SW15):GP9 (Pin 12 @ M22 -> M49)
    - Row 5 (Row 53 Bus @ SW16, SW17, SW18):GP10(Pin 14 @ O22 -> N24 -> N53)
    - Row 6 (Row 57 Bus @ SW20, SW19, SW21):GP11(Pin 15 @ P22 -> O24 -> O57)
    - Row 7 (Row 61 Bus @ SW22, SW23, SW24):GP6 (Pin 9  @ J22 -> I24 -> I61)

  Cols (3 Input Pins with Internal Pull-Ups, idle HIGH):
    - Col 0 (Left Rail D):   GP2  (Pin 4  @ E22 -> D24 -> D25..D59)
    - Col 1 (Center Rail K): GP8  (Pin 11 @ L22 -> K24..K60)
    - Col 2 (Right Rail S):  GP13 (Pin 17 @ R22 -> S24 -> S26..S59)

Dedicated System Keys:
  - Button 2: LEARN (Row 0 GP3 x Col 1 GP8  -> SW3 @ K28)
  - Button 3: MODE  (Row 0 GP3 x Col 2 GP13 -> SW2 @ R26)
"""

try:
    import machine
except ImportError:
    machine = None

import time

# 8x3 Keymap (Rows 0 to 7 x Cols 0 to 2) - 24 Physical Buttons
DEFAULT_KEYMAP = [
    ["1",  "2",  "3" ],  # Row 0 (GP3):  SW4(D26)=1(Power), SW3(K28)=2(LEARN), SW2(R26)=3(MODE)
    ["4",  "5",  "6" ],  # Row 1 (GP4):  SW5(F32)=4, SW6(K32)=5, SW7(P32)=6
    ["7",  "8",  "9" ],  # Row 2 (GP5):  SW9(D38)=7, SW8(K36)=8, SW10(R38)=9
    ["10", "11", "12"],  # Row 3 (GP7):  SW1(D42)=10, SW11(K42)=11, SW13(R42)=12
    ["13", "14", "15"],  # Row 4 (GP9):  SW14(D46)=13, SW12(K46)=14, SW15(R46)=15
    ["16", "17", "18"],  # Row 5 (GP10): SW16(D50)=16, SW17(K50)=17, SW18(R50)=18
    ["19", "20", "21"],  # Row 6 (GP11): SW20(D54)=19, SW19(K54)=20, SW21(R54)=21
    ["22", "23", "24"],  # Row 7 (GP6):  SW22(D58)=22, SW23(K58)=23, SW24(R58)=24
]

DEFAULT_KEYMAP_8X8 = DEFAULT_KEYMAP

DEFAULT_ROW_PINS = (3, 4, 5, 7, 9, 10, 11, 6)
DEFAULT_COL_PINS = (2, 8, 13)


class KeypadMatrix8x8:
    """
    Direct GPIO Keypad Matrix Scanner (24 buttons, 8 Rows x 3 Cols).
    - Rows are driven LOW one at a time.
    - Cols are sampled with RP2040 internal pull-up resistors (Active-LOW).
    - Stateful debouncing: triggers ONCE per physical button press (leading edge).
    - Requires button release before the same key can trigger again, or
      provides hold-to-repeat for long continuous presses (>550ms).
    """

    def __init__(self, row_pins=DEFAULT_ROW_PINS, col_pins=DEFAULT_COL_PINS,
                 keymap=None, debounce_ms=40, hold_repeat_ms=550):
        self.row_pin_nums = list(row_pins)
        self.col_pin_nums = list(col_pins)
        self.keymap = keymap if keymap is not None else DEFAULT_KEYMAP_8X8
        self.debounce_ms = debounce_ms
        self.hold_repeat_ms = hold_repeat_ms

        self.rows = []
        self.cols = []

        if machine is not None:
            # Initialize Rows as Outputs (idle HIGH)
            self.rows = [machine.Pin(p, machine.Pin.OUT, value=1) for p in self.row_pin_nums]
            # Initialize Cols as Inputs with internal Pull-Up resistors (idle HIGH)
            self.cols = [machine.Pin(p, machine.Pin.IN, machine.Pin.PULL_UP) for p in self.col_pin_nums]

        self.last_press_time = 0
        self.current_key = None
        self.key_reported = False

    def get_raw_key(self):
        """Scan matrix immediately and return the raw key currently contacting, or None."""
        if machine is None:
            return None

        for r_idx, row_pin in enumerate(self.rows):
            row_pin.value(0)
            time.sleep_us(5)

            detected = None
            for c_idx, col_pin in enumerate(self.cols):
                if col_pin.value() == 0:
                    detected = self.keymap[r_idx][c_idx]
                    break

            row_pin.value(1)
            if detected is not None:
                return detected

        return None

    def is_pressed(self):
        """Return True if any button is currently physically held down."""
        return self.get_raw_key() is not None

    def scan(self):
        """
        Scan matrix and return the pressed button string (e.g. '1', '2', ..., '64').
        Returns the key ONCE on initial press.
        Ignores button hold until held > hold_repeat_ms (550ms), and filters release bounce.
        Returns None when no new press event occurs.
        """
        if machine is None:
            return None

        now = time.ticks_ms()
        raw_key = self.get_raw_key()

        # Case 1: No key is currently contacting (Button is RELEASED)
        if raw_key is None:
            if self.current_key is not None:
                if time.ticks_diff(now, self.last_press_time) >= self.debounce_ms:
                    self.current_key = None
                    self.key_reported = False
            return None

        # Case 2: New key pressed (different from previous)
        if raw_key != self.current_key:
            self.current_key = raw_key
            self.last_press_time = now
            self.key_reported = True
            return raw_key

        # Case 3: Same key is still physically held down
        if not self.key_reported:
            if time.ticks_diff(now, self.last_press_time) >= self.debounce_ms:
                self.key_reported = True
                return self.current_key
        else:
            # Already reported this press. Only repeat if held continuously > hold_repeat_ms
            if self.hold_repeat_ms and time.ticks_diff(now, self.last_press_time) >= self.hold_repeat_ms:
                self.last_press_time = now - (self.hold_repeat_ms - 200)  # Subsequent repeats every 200ms
                return self.current_key

        return None


# Backward-compatible aliases
KeypadMatrix4x4 = KeypadMatrix8x8
KeypadMatrix = KeypadMatrix8x8

def create_keypad(row_pins=DEFAULT_ROW_PINS, col_pins=DEFAULT_COL_PINS, keymap=None):
    """Factory helper to instantiate the direct 8x3 matrix keypad."""
    return KeypadMatrix8x8(row_pins=row_pins, col_pins=col_pins, keymap=keymap)
