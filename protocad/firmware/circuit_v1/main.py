"""
main.py - Firmware for circuit_v1 (AO3401A Hardware Cutoff + 1N5819W + RGB LED)
Modular architecture: power.py | keypad.py | db.py | ir.py

Press SW8 (Wake) -> Pico boots & latches GP16 HIGH immediately.
After ACTIVE_TIMEOUT_MS of inactivity on battery (or POWER_OFF_KEY press),
GP16 drops LOW so AO3401A cuts battery power completely (< 1 uA standby).
"""

import time

from power import (
    hold_power_on,
    cut_power,
    init_rgb,
    set_rgb,
    rgb_blink,
    led_off,
    wifi_off,
    is_usb_connected,
    confirm_battery_mode,
    set_cpu_freq,
    poll_sleep_ms,
    read_battery,
)
from keypad import Keypad
from db import CodeDB
from ir import UniversalIR

# =============================================================================
# HARDWARE PINOUT (verified against circuit_v1.json, U11 Pico @ B31 rot=90)
# =============================================================================
POWER_HOLD_PIN = 16      # GP16 (U31) -> R5_2_2 (10k) -> Q_LATCH_2_2.B (HIGH=ON, LOW=OFF)

# Latch battery power IMMEDIATELY before any slow initialization
hold_power_on(POWER_HOLD_PIN)

# 4-pin common-cathode RGB LED (LED3 @ Q29-T29 rot=180, R10/R11/R12 = 220 ohm)
RGB_PINS = (17, 18, 19)  # (R=GP17, G=GP18, B=GP19), COM -> GND (S31)
RGB_COMMON_ANODE = False

IR_TX_PIN = 28           # GP28 (H31) -> R1 (220) -> Q1 -> LED1/LED2
IR_RX_PIN = 27           # GP27 (J31) <- RX1.OUT
IR_RX_PWR_PIN = 26       # GP26 (K31) -> RX1.Vs (switched ON only during capture)

# Update ROW_PINS / COL_PINS if you wire your keypad matrix differently
ROW_PINS = (0, 1, 2, 3, 4, 5, 6, 7)
COL_PINS = (8, 9, 10, 11, 12, 13, 14, 15)

LEARN_KEY = "GP0-GP8"
BATT_KEY = "GP0-GP9"
POWER_OFF_KEY = "GP0-GP10"
SYSTEM_KEYS = (LEARN_KEY, BATT_KEY, POWER_OFF_KEY)
DB_FILE = "ir_codes.json"

ACTIVE_TIMEOUT_MS = 15000  # 15s inactivity window before hardware power cutoff
CPU_FREQ = 125_000_000
DEBOUNCE_MS = 40

COLOR_BOOT = (0, 1, 0)     # Green
COLOR_TX = (0, 0, 1)       # Blue
COLOR_LEARN = (1, 0, 1)    # Magenta
COLOR_OFF = (1, 0, 0)      # Red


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


def power_off_if_battery():
    """Cut battery power via GP16 LOW if USB is disconnected (never locks Thonny/USB)."""
    if not confirm_battery_mode():
        return False
    print("[PWR] Cutting battery power...")
    rgb_blink(COLOR_OFF, 2, 80)
    led_off()
    time.sleep_ms(40)
    cut_power(POWER_HOLD_PIN)
    # Wait safely in case user is still holding SW8 (Wake) down
    for _ in range(25):
        time.sleep_ms(100)
    # Still powered (e.g. SW8 held or USB plugged in): restore latch cleanly
    hold_power_on(POWER_HOLD_PIN)
    return True


# =============================================================================
# INITIALIZE MODULES
# =============================================================================
set_cpu_freq(CPU_FREQ)
init_rgb(*RGB_PINS, common_anode=RGB_COMMON_ANODE)
wifi_off(hard_power_down=True)
rgb_blink(COLOR_BOOT, 2, 90)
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
    """Handle one awake session until ACTIVE_TIMEOUT_MS of inactivity or POWER_OFF_KEY."""
    set_cpu_freq(CPU_FREQ)
    last_activity = time.ticks_ms()
    print("[Active] {}x{} (auto-off in {}s)".format(len(ROW_PINS), len(COL_PINS), ACTIVE_TIMEOUT_MS // 1000))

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
        if key == POWER_OFF_KEY:
            return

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
            power_off_if_battery()
