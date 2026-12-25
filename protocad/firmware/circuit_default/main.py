"""
main.py - Custom Firmware for circuit_default (Battery on VSYS + GND)
Modular architecture: power.py | keypad.py | db.py | ir.py
"""

import time

from power import (
    init_rgb,
    set_rgb,
    rgb_blink,
    led_off,
    wifi_off,
    is_usb_connected,
    set_cpu_freq,
    poll_sleep_ms,
    idle_or_dormant,
    read_battery,
)
from keypad import Keypad
from db import CodeDB
from ir import UniversalIR

# =============================================================================
# HARDWARE PINOUT (circuit_default.json, Pico @ B7 rot=90)
# =============================================================================
WAKE_ROW = 12
WAKE_COL = 1
WAKE_PINS = [WAKE_COL]  # GP12-GP1 wakes from DORMANT sleep
IR_TX_PIN = 22          # GP22 (Pin 29 @ M7) -> R1 (220) -> Q1 -> LED1/LED2
IR_RX_PIN = 18          # GP18 (Pin 24 @ R7) <- RX1.OUT
IR_RX_PWR_PIN = 17      # GP17 (Pin 22 @ T7) -> RX1.Vs (switched ON only during capture)

# External 4-pin RGB LED on free consecutive pins: H7(GP28), I7(GND), J7(GP27), K7(GP26)
# Put 220Ω-1kΩ series resistors on R, G, and B legs.
RGB_PINS = (28, 27, 26)  # (R, G, B)
RGB_COMMON_ANODE = False

COLOR_BOOT = (0, 0, 1)   # Blue
COLOR_WAKE = (0, 1, 0)   # Green
COLOR_TX = (0, 0, 1)     # Blue
COLOR_LEARN = (1, 0, 1)  # Magenta

ROW_PINS = (12, 4, 0, 15, 8, 7, 3, 11)
COL_PINS = (1, 2, 5, 6, 9, 10, 13, 14)

LEARN_KEY = "GP12-GP5"
BATT_KEY = "GP12-GP14"
SYSTEM_KEYS = (LEARN_KEY, BATT_KEY)
DB_FILE = "ir_codes.json"

ACTIVE_TIMEOUT_MS = 15000  # 15s awake window before DORMANT sleep on battery
# Keep 125 MHz while awake so Pico W CYW43 PIO/LED stays in sync (DORMANT saves power)
TURBO_FREQ = 125_000_000
DEBOUNCE_MS = 40

# =============================================================================
# INITIALIZE MODULES (Always boot awake at 125MHz so USB/Thonny never locks)
# =============================================================================
def report_battery():
    """Log VSYS battery voltage/percentage (LED blinks only on BATT_KEY press)."""
    voltage, pct, status = read_battery()
    if voltage is None:
        print("[Batt] {}".format(status))
        return
    print("[Batt] {:.2f}V | {}% ({})".format(voltage, pct, status))


def blink_battery_percentage():
    """Blink RGB LED 1-10 times to show battery percentage (10%/blink, color-coded)."""
    led_off()
    time.sleep_ms(400)
    voltage, pct, status = read_battery()
    if voltage is None:
        print("[-] Battery ADC unavailable ({})".format(status))
        return
    blinks = max(1, min(10, (pct + 5) // 10))
    color = (0, 1, 0) if pct >= 50 else ((1, 1, 0) if pct >= 25 else (1, 0, 0))
    print("[Batt] {:.2f}V | {}% ({}) -> {} blinks (10%/blink)".format(voltage, pct, status, blinks))
    rgb_blink(color, blinks, 400)


set_cpu_freq(125_000_000)
init_rgb(*RGB_PINS, common_anode=RGB_COMMON_ANODE)
wifi_off(hard_power_down=True)  # Fully power down CYW43 Wi-Fi chip (~1-3 mA in DORMANT)
rgb_blink(COLOR_BOOT, 2, 100)
report_battery()

db = CodeDB(path=DB_FILE)
keypad = Keypad(row_pins=ROW_PINS, col_pins=COL_PINS, debounce_ms=DEBOUNCE_MS)
ir = UniversalIR(
    rx_pin=IR_RX_PIN,
    tx_pin=IR_TX_PIN,
    rx_pwr_pin=IR_RX_PWR_PIN,
    carrier_freq=38000,
    duty_percent=33,
)


def run_session():
    """Handle one awake session until ACTIVE_TIMEOUT_MS of inactivity."""
    set_cpu_freq(TURBO_FREQ)
    last_activity = time.ticks_ms()
    print("[Wake] Active {}x{} (sleep in {}s)".format(len(ROW_PINS), len(COL_PINS), ACTIVE_TIMEOUT_MS // 1000))

    while time.ticks_diff(time.ticks_ms(), last_activity) < ACTIVE_TIMEOUT_MS:
        key = keypad.scan_key()
        if not key:
            poll_sleep_ms(50)
            continue

        last_activity = time.ticks_ms()
        print("[KEY] {}".format(key))
        if key == BATT_KEY:
            blink_battery_percentage()
            last_activity = time.ticks_ms()
            continue

        set_rgb(*(COLOR_LEARN if key == LEARN_KEY else COLOR_TX))
        try:
            if key == LEARN_KEY:
                print("[LEARN] Press target key...")
                target_key = keypad.wait_for_key()
                if not target_key or target_key in SYSTEM_KEYS:
                    print("[-] Learn canceled or system key rejected.")
                    time.sleep_ms(100)
                    continue
                print("[LEARN] Key '{}' selected. Point remote at IR RX (GP{}) and press button...".format(target_key, IR_RX_PIN))
                pulses = ir.capture()
                if pulses and db.save_code(target_key, pulses):
                    print("[+] Saved '{}' ({} pulses)".format(target_key, len(pulses)))
                else:
                    print("[-] Capture failed or timed out.")
                time.sleep_ms(100)
            else:
                pulses = db.get(key)
                if pulses:
                    ir.send(pulses, repeat=1)
                else:
                    print("[-] No IR code in DB for '{}'".format(key))
                time.sleep_ms(100)
        finally:
            led_off()

        last_activity = time.ticks_ms()


if __name__ == "__main__":
    while True:
        run_session()
        if not is_usb_connected():
            led_off()
            wifi_off(hard_power_down=True)
            keypad.prepare_wake(WAKE_ROW)
            slept = idle_or_dormant(WAKE_PINS)
            keypad.restore_rows()
            set_cpu_freq(TURBO_FREQ)
            if slept:
                rgb_blink(COLOR_WAKE, 2, 80)
                report_battery()
