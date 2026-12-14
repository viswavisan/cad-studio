"""
test_all.py - Complete Hardware Diagnostics & Modular Test Suite
Raspberry Pi Pico Universal IR Remote (Finalized 22x65 Perfboard Layout, Pico @ B15 rot=90)

Hardware Pin Assignment (models/circuit_default.json):
  1. Direct 8x3 Keypad Matrix (24 Buttons, 11 GPIO Pins on Pico Bottom Header):
     - Rows (8 Outputs, Active-LOW):
         * Row 0 (Row 31 Bus @ SW4, SW3, SW2):   GP3  (Physical Pin 5  @ F22 ➔ F31)
         * Row 1 (Row 35 Bus @ SW5, SW6, SW7):   GP4  (Physical Pin 6  @ G22 ➔ G32)
         * Row 2 (Row 41 Bus @ SW9, SW8, SW10):  GP5  (Physical Pin 7  @ H22 ➔ H41)
         * Row 3 (Row 45 Bus @ SW1, SW11, SW13): GP7  (Physical Pin 10 @ K22 ➔ J24 ➔ J45)
         * Row 4 (Row 49 Bus @ SW14, SW12, SW15):GP9  (Physical Pin 12 @ M22 ➔ M49)
         * Row 5 (Row 53 Bus @ SW16, SW17, SW18):GP10 (Physical Pin 14 @ O22 ➔ N24 ➔ N53)
         * Row 6 (Row 57 Bus @ SW20, SW19, SW21):GP11 (Physical Pin 15 @ P22 ➔ O24 ➔ O57)
         * Row 7 (Row 61 Bus @ SW22, SW23, SW24):GP6  (Physical Pin 9  @ J22 ➔ I24 ➔ I61)
     - Columns (3 Inputs with Internal Pull-Ups, idle HIGH):
         * Col 0 (Left Rail D):   GP2  (Physical Pin 4  @ E22 ➔ D24 ➔ D25..D59)
         * Col 1 (Center Rail K): GP8  (Physical Pin 11 @ L22 ➔ K24..K60)
         * Col 2 (Right Rail S):  GP13 (Physical Pin 17 @ R22 ➔ S24 ➔ S26..S59)

  2. Dedicated IR Optics (Pico Top Header, Physical Pins 21 to 40):
     - IR Transmitter: GP20 (Physical Pin 26 @ P15 ➔ P5 ➔ R1 [220Ω] ➔ P4 ➔ Q1 Base @ P3, 38kHz PWM)
     - Q1 Emitter GND: Pico Pin 28 (GND @ N15 ➔ O3)
     - Dual 940nm LEDs: LED1 @ N1-O1 (R2 22Ω @ L1-M1) & LED2 @ Q2-R2 (R3 22Ω @ L2-M2)
     - IR Receiver   : GP22 (Physical Pin 29 @ M15, Active-LOW Data IN from RX1.OUT @ M4)
     - RX1 Ground    : Pico Pin 28 (GND @ N15 ➔ N4) & TP4056 OUT- (@ K7)
     - RX1 Vs Power  : GP21 (Physical Pin 27 @ O15 ➔ O4, switched GPIO supply)

  3. Optional Addressable RGB LED Strip (WS2812B / NeoPixel):
     - DIN -> GP16 (Physical Pin 21 @ U15)
     - VCC -> 3.3V (Pin 36 @ F15) or VSYS (Pin 39 @ C15)
     - GND -> Ground (Pin 28 @ N15)

  4. Power Architecture (3.7V 2000mAh 18650 Battery @ B9 + TP4056 @ A1):
     - Battery (+) @ B11 ➔ TP4056 B+ (@ K3); Battery (-) @ V11 ➔ TP4056 B- (@ K5)
     - TP4056 OUT+ (@ K1) ➔ Pico Pin 39 (VSYS @ C15) & IR LEDs
     - TP4056 OUT- (@ K7) ➔ Pico Pin 28 (GND @ N15)
     - Battery Monitoring  ➔ GP29 / ADC3 (Internal VSYS/3 divider)
"""

import time
import json
import gc

try:
    import machine
except ImportError:
    machine = None

# =============================================================================
# HARDWARE PIN DEFINITIONS (Finalized PCB @ B15 rot=90)
# =============================================================================
ROW_PINS = [3, 4, 5, 7, 9, 10, 11, 6]
COL_PINS = [2, 8, 13]

KEYPAD_ROWS = tuple(ROW_PINS)
KEYPAD_COLS = tuple(COL_PINS)

ROW_PIN_NAMES = {
    3:  "Row 0 / Row 31 Bus (Pin 5  @ F22 ➔ F31)",
    4:  "Row 1 / Row 35 Bus (Pin 6  @ G22 ➔ G32)",
    5:  "Row 2 / Row 41 Bus (Pin 7  @ H22 ➔ H41)",
    7:  "Row 3 / Row 45 Bus (Pin 10 @ K22 ➔ J24 ➔ J45)",
    9:  "Row 4 / Row 49 Bus (Pin 12 @ M22 ➔ M49)",
    10: "Row 5 / Row 53 Bus (Pin 14 @ O22 ➔ N24 ➔ N53)",
    11: "Row 6 / Row 57 Bus (Pin 15 @ P22 ➔ O24 ➔ O57)",
    6:  "Row 7 / Row 61 Bus (Pin 9  @ J22 ➔ I24 ➔ I61)",
}

COL_PIN_NAMES = {
    2:  "Col 0 / Left Rail D   (Pin 4  @ E22 ➔ D24 ➔ D25..D59)",
    8:  "Col 1 / Center Rail K (Pin 11 @ L22 ➔ K24..K60)",
    13: "Col 2 / Right Rail S  (Pin 17 @ R22 ➔ S24 ➔ S26..S59)",
}

# 8x3 Keymap (Rows 0 to 7 x Cols 0 to 2) - 24 Buttons Active
KEYMAP = [
    ["1",  "2",  "3" ],  # Row 0 (GP3):  SW4, SW3(LEARN), SW2(MODE)
    ["4",  "5",  "6" ],  # Row 1 (GP4):  SW5, SW6, SW7
    ["7",  "8",  "9" ],  # Row 2 (GP5):  SW9, SW8, SW10
    ["10", "11", "12"],  # Row 3 (GP7):  SW1, SW11, SW13
    ["13", "14", "15"],  # Row 4 (GP9):  SW14, SW12, SW15
    ["16", "17", "18"],  # Row 5 (GP10): SW16, SW17, SW18
    ["19", "20", "21"],  # Row 6 (GP11): SW20, SW19, SW21
    ["22", "23", "24"],  # Row 7 (GP6):  SW22, SW23, SW24
]

BUTTON_ROLES = {
    "1":  "Button 1 [POWER / SW4]",
    "2":  "Button 2 [FIXED SYSTEM: LEARN / SW3]",
    "3":  "Button 3 [FIXED SYSTEM: MODE / SW2]",
    "4":  "Button 4 [MUTE / SW5]",
    "5":  "Button 5 [UP / SW6]",
    "6":  "Button 6 [DOWN / SW7]",
    "7":  "Button 7 [LEFT / SW9]",
    "8":  "Button 8 [RIGHT / SW8]",
    "9":  "Button 9 [OK / SW10]",
    "10": "Button 10 [VOL+ / SW1]",
    "11": "Button 11 [VOL- / SW11]",
    "12": "Button 12 [CH+ / SW13]",
    "13": "Button 13 [CH- / SW14]",
    "14": "Button 14 [BACK / SW12]",
    "15": "Button 15 [HOME / SW15]",
    "16": "Button 16 [MENU / SW16]",
}

PIN_TX_PWM = 20               # GP20 (Physical Pin 26 @ P15) -> 38kHz PWM Transmitter (via R1 220Ω)
PIN_RX_OUT = 22               # GP22 (Physical Pin 29 @ M15) -> Demodulated Data IN (Active-LOW from RX1.OUT)
PIN_RX_PWR = 21               # GP21 (Physical Pin 27 @ O15) -> Switched Vs power for TSOP receiver
PIN_RGB_LED = 16              # GP16 (Physical Pin 21 @ U15) -> WS2812B NeoPixel DIN
NUM_RGB_LEDS = 8              # 8-pixel addressable strip

# Status LED helper
status_led = None
if machine is not None:
    try:
        status_led = machine.Pin("LED", machine.Pin.OUT)
    except Exception:
        try:
            status_led = machine.Pin(25, machine.Pin.OUT)
        except Exception:
            status_led = None

def blink(times=1, delay_ms=40):
    """Blink the onboard LED for visual confirmation."""
    if status_led:
        for _ in range(times):
            status_led.value(1)
            time.sleep_ms(delay_ms)
            status_led.value(0)
            time.sleep_ms(delay_ms)


def get_button_label(btn_id):
    if not btn_id:
        return "Empty"
    return BUTTON_ROLES.get(str(btn_id), "Button " + str(btn_id))


# =============================================================================
# 1. INDIVIDUAL TEST: 51-BUTTON DIRECT KEYPAD MATRIX
# =============================================================================
def test_keypad():
    """
    Test direct 24-button keypad matrix (8 Rows x 3 Cols).
    Press Ctrl+C to exit.
    """
    print("\n" + "=" * 70)
    print("  [INDIVIDUAL TEST] DIRECT 24-BUTTON MATRIX KEYPAD TESTER")
    print("=" * 70)
    print("Hardware Wiring:")
    print(f"  Rows ({len(ROW_PINS)} Outputs, Active-LOW):")
    for r in ROW_PINS:
        print("    - GP%-2d: %s" % (r, ROW_PIN_NAMES[r]))
    print(f"  Columns ({len(COL_PINS)} Inputs with Internal Pull-Ups):")
    for c in COL_PINS:
        print("    - GP%-2d: %s" % (c, COL_PIN_NAMES[c]))
    print("-" * 70)
    print("Fixed System Keys (Hardware-Locked):")
    print("  Button 2: [FIXED: LEARN] (Row 0 GP3 x Col 1 GP8)  --> IR Learning Trigger")
    print("  Button 3: [FIXED: MODE]  (Row 0 GP3 x Col 2 GP13) --> Appliance Switcher")
    print("-" * 70)

    all_active_buttons = set()
    for r_idx in range(len(KEYMAP)):
        for c_idx in range(len(KEYMAP[r_idx])):
            btn_id = KEYMAP[r_idx][c_idx]
            if btn_id:
                all_active_buttons.add(btn_id)

    total_buttons = len(all_active_buttons)
    print(f"Total Active Buttons on Motherboard: {total_buttons}")
    print("Press each button on the remote to verify! (Press Ctrl+C to stop):\n")

    if machine is None:
        print("[!] Offline mode: machine module not available.")
        return

    # Initialize Rows as Outputs, default HIGH (inactive)
    rows = [machine.Pin(p, machine.Pin.OUT, value=1) for p in ROW_PINS]
    # Initialize Columns as Inputs with internal Pull-Ups
    cols = [machine.Pin(p, machine.Pin.IN, machine.Pin.PULL_UP) for p in COL_PINS]

    verified = set()
    last_pressed = None

    try:
        while True:
            pressed_now = None
            for r_idx, r_pin in enumerate(rows):
                r_pin.value(0)
                time.sleep_us(5)

                for c_idx, c_pin in enumerate(cols):
                    if c_pin.value() == 0:
                        btn_id = KEYMAP[r_idx][c_idx]
                        if btn_id:
                            pressed_now = btn_id
                            break

                r_pin.value(1)
                if pressed_now:
                    break

            if pressed_now and pressed_now != last_pressed:
                verified.add(pressed_now)
                label = get_button_label(pressed_now)
                extra = ""
                if pressed_now == "2":
                    extra = " ==> [FIXED SYSTEM KEY: LEARN - Hardware-locked]"
                elif pressed_now == "3":
                    extra = " ==> [FIXED SYSTEM KEY: MODE - Hardware-locked]"
                elif pressed_now in ("5", "6", "7", "8", "9"):
                    extra = " ==> [D-PAD NAVIGATION KEY]"
                elif pressed_now in ("14", "16"):
                    extra = " ==> [NAVIGATION CONTROL KEY]"

                blink(1, 30)
                print(f"--> [BUTTON PRESSED]: {label:<32}{extra} ({len(verified)}/{total_buttons} verified)")

            last_pressed = pressed_now
            time.sleep_ms(20)

    except KeyboardInterrupt:
        print("\n" + "-" * 70)
        print(f"[+] Keypad test stopped. Verified {len(verified)} of {total_buttons} active buttons.")
        if len(verified) == total_buttons:
            print(f">>> ALL {total_buttons} BUTTONS VERIFIED 100% OPERATIONAL! <<<")
        print("-" * 70)


# =============================================================================
# 2. INDIVIDUAL TEST: IR LED TRANSMITTER (CAMERA BLINK TEST)
# =============================================================================
def test_ir_led():
    """
    Test IR LED Transmitter on GP20 (Physical Pin 26 @ P15).
    Flashes the IR LEDs (LED1 & LED2) with full-power DC pulses (500ms ON, 400ms OFF)
    so any smartphone camera clearly sees the bright purple flash.
    Press Ctrl+C to exit.
    """
    print("\n" + "=" * 65)
    print("  [INDIVIDUAL TEST] IR LED TRANSMITTER TEST (CAMERA BLINK)")
    print("=" * 65)
    print("Wiring:")
    print(f"  Drive Line: Pico GP{PIN_TX_PWM} (Pin 26 @ P15) ➔ P5 ➔ R1 (220Ω) ➔ P4 ➔ Q1 Base @ P3")
    print("  Ground Line: Pico Pin 28 (GND @ N15) ➔ Q1 Emitter @ O3")
    print("  LED Emitters: Dual 940nm LEDs (LED1 @ N1–O1, LED2 @ Q2–R2)")
    print("-" * 65)
    print("Look at the IR LEDs through your smartphone camera (front/selfie camera")
    print("typically has a weaker IR-cut filter and shows the purple glow best!).")
    print("Press Ctrl+C to stop.\n")

    if machine is None:
        print("[!] Offline mode.")
        return

    # Use direct GPIO output (100% duty) for maximum camera visibility
    tx = machine.Pin(PIN_TX_PWM, machine.Pin.OUT)

    count = 1
    try:
        while True:
            tx.value(1)
            if status_led:
                status_led.value(1)
            print(f"  [{count}] IR LEDs: FLASHING ON (100% Power) --> (Look at phone screen)", end="\r")
            time.sleep_ms(500)

            tx.value(0)
            if status_led:
                status_led.value(0)
            time.sleep_ms(400)
            count += 1
    except KeyboardInterrupt:
        tx.value(0)
        if status_led:
            status_led.value(0)
        print("\n[+] IR LED transmitter test stopped.")


# =============================================================================
# 3. INDIVIDUAL TEST: IR RECEIVER (LISTEN TO HOUSEHOLD REMOTES)
# =============================================================================
def test_ir_receiver():
    """
    Test TSOP / VS1838B IR Receiver sensor on GP22 (Physical Pin 29 @ M15).
    Powers sensor Vs via GP21 (Pin 27 @ O15) while listening. Press Ctrl+C to exit.
    """
    print("\n" + "=" * 65)
    print(f"  [INDIVIDUAL TEST] IR RECEIVER TEST (RX1 @ M4,N4,O4 on GP{PIN_RX_OUT})")
    print("=" * 65)
    print("Wiring:")
    print(f"  Pin 1 OUT (Data)   ──> Pad M4 ➔ Pico GP{PIN_RX_OUT} (Physical Pin 29 @ M15)")
    print("  Pin 2 GND (Ground) ──> Pad N4 ➔ Pico Pin 28 (GND @ N15) & TP4056 OUT-")
    print(f"  Pin 3 Vs  (Power)  ──> Pad O4 ➔ Pico GP{PIN_RX_PWR} (Physical Pin 27 @ O15)")
    print("-" * 65)

    if machine is None:
        print("[!] Offline mode.")
        return

    rx_pwr = machine.Pin(PIN_RX_PWR, machine.Pin.OUT, value=1)
    time.sleep_ms(5)
    rx = machine.Pin(PIN_RX_OUT, machine.Pin.IN, machine.Pin.PULL_UP)
    idle = rx.value()
    print(f"Status: Pin GP{PIN_RX_OUT} idle state is {'HIGH [OK - Ready]' if idle == 1 else 'LOW [ERROR - Check GND/Vs wiring!]'}")
    print(f"Hardware interrupt attached to GP{PIN_RX_OUT}.")
    print("Point ANY TV/AC remote at the sensor (2-10 cm away) and press buttons.")
    print("Press Ctrl+C to stop.\n")

    pulse_count = 0

    def irq_handler(pin):
        nonlocal pulse_count
        pulse_count += 1

    rx.irq(trigger=machine.Pin.IRQ_FALLING, handler=irq_handler)

    burst_num = 1
    last_reported = 0

    try:
        while True:
            if pulse_count > last_reported:
                # Give a moment for the full remote packet to finish transmitting
                time.sleep_ms(80)
                edges = pulse_count - last_reported
                blink(1, 40)
                print(f"  [{burst_num}] SIGNAL RECEIVED! Captured {edges} pulse edges (WORKING!)")
                burst_num += 1
                last_reported = pulse_count
            time.sleep_ms(30)
    except KeyboardInterrupt:
        rx.irq(handler=None)
        rx_pwr.value(0)
        print("\n[+] IR receiver test stopped.")


# =============================================================================
# 4. OPTICAL LOOPBACK SELF-TEST (IR LED BLASTS -> RECEIVER VERIFIES)
# =============================================================================
def test_loopback():
    """
    Automated hardware self-test:
    Fires 5 bursts of 38kHz PWM on PIN_TX_PWM and verifies reception on PIN_RX_OUT.
    """
    print("\n" + "=" * 65)
    print(f"  [OPTICAL LOOPBACK SELF-TEST] IR TX (GP{PIN_TX_PWM}) -> IR RX (GP{PIN_RX_OUT})")
    print("=" * 65)

    if machine is None:
        print("[!] Offline mode.")
        return

    rx_pwr = machine.Pin(PIN_RX_PWR, machine.Pin.OUT, value=1)
    time.sleep_ms(5)
    rx = machine.Pin(PIN_RX_OUT, machine.Pin.IN, machine.Pin.PULL_UP)
    pwm = machine.PWM(machine.Pin(PIN_TX_PWM))
    pwm.freq(38000)
    pwm.duty_u16(0)

    duty_33 = int(65535 * 0.33)
    detected = 0

    print("Firing 5 test bursts (hold your hand or a reflective card in front of LEDs/Sensor):")
    try:
        for i in range(5):
            pwm.duty_u16(duty_33)
            blink(1, 10)
            time.sleep_ms(8)

            rx_val = rx.value()
            pwm.duty_u16(0)
            time.sleep_ms(40)

            if rx_val == 0:
                print(f"  Pulse #{i+1}: [PASS] Receiver detected 38kHz burst!")
                detected += 1
            else:
                print(f"  Pulse #{i+1}: [WAIT] No reflection detected.")
    finally:
        pwm.deinit()
        rx_pwr.value(0)

    print("-" * 65)
    if detected >= 3:
        print(f"  RESULT: >>> SUCCESS ({detected}/5 bursts confirmed)! <<<")
    else:
        print(f"  RESULT: Detected {detected}/5. Try placing white paper 5-10cm in front.")


# =============================================================================
# 5. IR LEARN & INSTANT REPLAY TEST
# =============================================================================
def test_learn_replay():
    """
    Capture a remote signal on GP22, save it, and blast it immediately back on GP20.
    """
    print("\n" + "=" * 65)
    print("  [LEARN & INSTANT REPLAY] CAPTURE & TRANSMIT TEST")
    print("=" * 65)

    from universal_ir import UniversalIR
    ir = UniversalIR(rx_pin=PIN_RX_OUT, tx_pin=PIN_TX_PWM, carrier_freq=38000, duty_percent=33, rx_pwr_pin=PIN_RX_PWR)

    print(f"Point your household remote at the TSOP sensor (GP{PIN_RX_OUT} @ M4).")
    print("Press a button on your remote NOW to record it...")

    success = ir.learn("test_device", "test_btn", timeout_ms=7000)
    if not success:
        print("[-] Learning timed out. Try holding the remote closer (2-5 cm).")
        return

    pulses = ir.get_code("test_device", "test_btn")
    print(f"\n[+] Successfully captured {len(pulses)} raw microsecond transitions!")
    print(f"Blasting the signal back 3 times on GP{PIN_TX_PWM} (38kHz PWM)...")

    time.sleep_ms(1000)
    for i in range(3):
        print(f"  Transmission #{i+1}...")
        blink(1, 60)
        ir.send("test_device", "test_btn", repeat=1)
        time.sleep_ms(500)

    print("[+] Transmission complete! Target appliance should respond.")


# =============================================================================
# 6. INDIVIDUAL TEST: WS2812B RGB ADDRESSABLE LED STRIP
# =============================================================================
def test_rgb_strip():
    """
    Test WS2812B / NeoPixel addressable RGB LED strip on GP16 (Pin 21 @ U7).
    Demonstrates ambient device colors, transmit flash, learn indicators, and rainbow.
    """
    print("\n" + "=" * 65)
    print("  [INDIVIDUAL TEST] WS2812B RGB ADDRESSABLE LED STRIP TEST")
    print("=" * 65)
    print("Wiring:")
    print("  DIN (Data In)  ──> Pico GP16 (Physical Pin 21 @ Perfboard U7)")
    print("  VCC (Power)    ──> Pico Pin 36 (3V3 @ F7) or Pin 39 (VSYS @ C7)")
    print("  GND (Ground)   ──> Pico Pin 23 (GND @ S7)")
    print("-" * 65)

    from rgb_strip import RGBIndicator
    rgb = RGBIndicator(pin=PIN_RGB_LED, num_leds=NUM_RGB_LEDS, brightness=0.35)

    if not rgb.enabled:
        print("[-] RGB NeoPixel not initialized. (Running in offline/virtual mode)")
        return

    print("[1/5] Running Smooth Rainbow Cycle...")
    rgb.rainbow_cycle(loops=2, speed_ms=6)

    print("[2/5] Demonstrating Appliance Mode Indicator Colors:")
    modes = [("TV", "tv"), ("AC", "ac"), ("SOUNDBAR", "soundbar"), ("PROJECTOR", "projector")]
    for name, mode in modes:
        print(f"      * Mode: [{name}]")
        rgb.set_mode(mode)
        time.sleep_ms(700)

    print("[3/5] Simulating IR Transmit Flash (Emerald Green Pulse)...")
    for _ in range(3):
        rgb.flash_tx(80)
        time.sleep_ms(300)

    print("[4/5] Simulating Handheld Learning Indicators:")
    print("      * Step 1: Destination Key Selected (Pulsing Amber)")
    rgb.show_learn_step1()
    time.sleep_ms(1200)

    print("      * Step 2: Listening for Remote Signal (Flashing Magenta)")
    rgb.show_learn_step2()
    time.sleep_ms(1200)

    print("      * Step 3: Success Cascade Sweep (Bright Green)")
    rgb.flash_success()
    time.sleep_ms(800)

    print("      * Step 4: Error/Timeout Alert (Red Strobe)")
    rgb.flash_error()
    time.sleep_ms(800)

    print("[5/5] Re-establishing TV Ambient Backlight...")
    rgb.set_mode("tv")
    print("[+] RGB Addressable LED Strip Test Completed Successfully!")


# =============================================================================
# 7. BATTERY & POWER SUBSYSTEM TEST (3.7V 2000mAh 18650 LI-ION)
# =============================================================================
def test_battery():
    """Test 2000mAh 18650 Battery Voltage & Charge Level via Pico internal ADC3 (GP29 / VSYS)."""
    print("\n" + "-" * 60)
    print(">>> Testing 3.7V 2000mAh 18650 Battery & VSYS via ADC (GP29)...")
    print("-" * 60)
    if machine is None:
        print("[!] MicroPython 'machine' module not available (host simulation mode).")
        print("    Simulated 2000mAh Battery: 3.85V (Approx. 65% capacity)")
        return

    try:
        # Pico RP2040 internal ADC3 (GPIO 29) measures VSYS divided by 3
        adc = machine.ADC(29)
        raw = adc.read_u16()
        voltage = raw * 3.3 / 65535 * 3
        # 1S Li-ion voltage profile: 4.2V = 100%, 3.7V = ~50%, 3.2V = ~5%, <3.0V = Cutoff
        pct = max(0, min(100, int((voltage - 3.2) / (4.2 - 3.2) * 100)))

        print(f"[+] Raw ADC (16-bit):                {raw}")
        print(f"[+] Measured VSYS / Battery Voltage: {voltage:.2f} V")
        print(f"[+] Estimated 2000mAh Charge Level:  {pct}%")

        if voltage > 4.25:
            print("[+] Status: [CHARGING] TP4056 / USB connected.")
        elif voltage >= 3.70:
            print("[+] Status: [HEALTHY] Normal operating voltage (3.7V - 4.2V).")
        elif voltage >= 3.30:
            print("[!] Status: [LOW BATTERY] Voltage < 3.7V. Charging recommended.")
        else:
            print("[!] Status: [CRITICAL] Voltage < 3.3V. Recharge 18650 via TP4056!")
    except Exception as e:
        print(f"[-] Error reading battery voltage on GP29: {e}")


# =============================================================================
# 8. ALL-IN-ONE AUTOMATED PRE-FLIGHT DIAGNOSTICS
# =============================================================================
def test_all_hardware():
    """Run non-interactive hardware checks sequentially."""
    print("\n" + "#" * 65)
    print("  RUNNING COMPLETE HARDWARE DIAGNOSTICS (22x65 PERFBOARD)")
    print("#" * 65)

    print("\n>>> Step 1/4: Checking 2000mAh 18650 Battery & VSYS Voltage...")
    test_battery()

    print("\n>>> Step 2/4: Checking Onboard Pico LED Status Indicator...")
    blink(3, 80)
    print("    [+] Onboard Pico LED verified (3 confirmation blinks).")

    print(f"\n>>> Step 3/4: Checking Optical Loopback (GP{PIN_TX_PWM} -> GP{PIN_RX_OUT})...")
    test_loopback()

    print("\n>>> Step 4/4: Checking 24-Button Keypad Matrix...")
    print("Press Ctrl+C anytime to finish.")
    test_keypad()


# =============================================================================
# 9. OPTION 2: RP2040 HARDWARE DORMANT SLEEP & KEYPAD WAKE TEST
# =============================================================================
def test_dormant_wake():
    """Verify Option 2 RP2040 DORMANT mode & keypad wakeup via lowpower module."""
    print("\n" + "=" * 65)
    print("  [OPTION 2 TEST] RP2040 HARDWARE DORMANT SLEEP & KEYPAD WAKE")
    print("=" * 65)
    try:
        import lowpower
    except ImportError:
        print("[-] lowpower.py not found next to test_all.py.")
        return

    if machine is None or not hasattr(machine, "mem32"):
        print("[!] Offline host mode (no machine.mem32).")
        return

    rows = [machine.Pin(p, machine.Pin.OUT, value=0) for p in ROW_PINS]
    cols = [machine.Pin(p, machine.Pin.IN, machine.Pin.PULL_UP) for p in COL_PINS]
    print("[*] Entering DORMANT in 300ms. Note: USB REPL disconnects if plugged into PC!")
    print("[*] Press ANY button on the keypad to wake the Pico (3 blinks on wake)...")
    time.sleep_ms(300)
    try:
        lowpower.dormant_until_pins(COL_PINS, edge=False, high=False)
    finally:
        for r in rows:
            r.value(1)
    blink(3, 80)
    print("[+] Woke cleanly from RP2040 DORMANT mode!")


# =============================================================================
# INTERACTIVE TEST MENU
# =============================================================================
def print_menu():
    print("\n" + "=" * 65)
    print("      RASPBERRY PI PICO HARDWARE TEST SUITE (FINALIZED PCB)")
    print("=" * 65)
    print("  1. Test 24-Button Keypad Matrix (8x3 Grid, LEARN, MODE)")
    print(f"  2. Test IR LED Transmitter (Camera Flash on GP{PIN_TX_PWM} via R1)")
    print(f"  3. Test IR Receiver Sensor (Listen to Remotes on GP{PIN_RX_OUT})")
    print(f"  4. Optical Loopback Self-Test (GP{PIN_TX_PWM} TX -> GP{PIN_RX_OUT} RX)")
    print("  5. IR Learn & Instant Replay Test")
    print("  6. Test WS2812B RGB Addressable LED Strip (GP16 - Optional)")
    print("  7. Test 2000mAh 18650 Battery Voltage via Pico ADC (GP29 / VSYS)")
    print("  8. Run Full Automated Diagnostics")
    print("  9. Test Option 2 RP2040 DORMANT Wakeup (Battery/Standalone)")
    print("  0. Exit")
    print("=" * 65)

def main():
    while True:
        print_menu()
        try:
            choice = input("Select test [0-9]: ").strip()
        except (KeyboardInterrupt, EOFError):
            print("\nExiting.")
            break

        if choice == "1":
            test_keypad()
        elif choice == "2":
            test_ir_led()
        elif choice == "3":
            test_ir_receiver()
        elif choice == "4":
            test_loopback()
        elif choice == "5":
            test_learn_replay()
        elif choice == "6":
            test_rgb_strip()
        elif choice == "7":
            test_battery()
        elif choice == "8":
            test_all_hardware()
        elif choice == "9":
            test_dormant_wake()
        elif choice == "0":
            print("\nDiagnostics complete. Exiting.")
            break
        else:
            print("[-] Invalid selection. Enter 0 to 9.")

if __name__ == "__main__":
    main()
