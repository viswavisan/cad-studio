"""
main.py - Universal IR Remote Controller for Raspberry Pi Pico (RP2040)
Direct 8x3 Keypad Matrix (24 Buttons: SW1-SW24) + Dedicated IR TX/RX Optics
3.7V 2000mAh 18650 Rechargeable Battery + TP4056 Onboard Charger
Internal Pico LED Status Feedback (Zero External RGB Dependencies)
Finalized 22x65 Perfboard Architecture (models/circuit_default.json, Pico @ B15 rot=90).

Hardware Pin Assignment Summary:
  1. Horizontal Pico (90° Rotated @ B15): Top Header Row 15 (Pins 40..21), Bottom Header Row 22 (Pins 1..20).
  2. Direct 8x3 Keypad Matrix (11 GPIOs on Pico Bottom Header, Physical Pins 1 to 20):
       - Rows (8 Outputs, active-LOW):
           * Row 0 -> GP3  (Physical Pin 5  @ F22 ➔ F31 Bus: SW4, SW3, SW2)
           * Row 1 -> GP4  (Physical Pin 6  @ G22 ➔ G32 ➔ Row 35 Bus: SW5, SW6, SW7)
           * Row 2 -> GP5  (Physical Pin 7  @ H22 ➔ H41 Bus: SW9, SW8, SW10)
           * Row 3 -> GP7  (Physical Pin 10 @ K22 ➔ J24 ➔ J45 Bus: SW1, SW11, SW13)
           * Row 4 -> GP9  (Physical Pin 12 @ M22 ➔ M49 Bus: SW14, SW12, SW15)
           * Row 5 -> GP10 (Physical Pin 14 @ O22 ➔ N24 ➔ N53 Bus: SW16, SW17, SW18)
           * Row 6 -> GP11 (Physical Pin 15 @ P22 ➔ O24 ➔ O57 Bus: SW20, SW19, SW21)
           * Row 7 -> GP6  (Physical Pin 9  @ J22 ➔ I24 ➔ I61 Bus: SW22, SW23, SW24)
       - Columns (3 Inputs with Internal Pull-Ups, idle HIGH):
           * Col 0 (Left Rail D)   -> GP2  (Physical Pin 4  @ E22 ➔ D24 ➔ D25..D59)
           * Col 1 (Center Rail K) -> GP8  (Physical Pin 11 @ L22 ➔ K24..K60)
           * Col 2 (Right Rail S)  -> GP13 (Physical Pin 17 @ R22 ➔ S24 ➔ S26..S59)

  3. Dedicated IR Optical Transceivers (Pico Top Header, Physical Pins 21 to 40):
       - IR Transmitter (Dual 940nm LEDs + Q1 @ O3 + R1 220Ω @ P4-P5):
           * SIG  -> GP20 (Physical Pin 26 @ P15 ➔ P5 ➔ R1 ➔ Q1 Base @ P3, 38kHz PWM)
           * GND  -> Pico Pin 28 (GND @ N15 ➔ Q1 Emitter @ O3)
           * VSYS -> TP4056 OUT+ / 3.7V via R2 (22Ω @ L1-M1) & R3 (22Ω @ L2-M2)
       - IR Demodulating Receiver (TSOP / RX1 @ M4, N4, O4):
           * DAT  -> GP22 (Physical Pin 29 @ M15, Active-LOW from RX1 OUT @ M4)
           * GND  -> Pico Pin 28 (GND @ N15) & TP4056 OUT- (@ K7)
           * Vs   -> GP21 (Physical Pin 27 @ O15, Switched GPIO power for 0mA idle draw)

  4. Power Supply (3.7V 2000mAh 18650 Battery @ B9 + TP4056 @ A1):
       - Battery (+) @ B11 ➔ TP4056 B+ (@ K3); Battery (-) @ V11 ➔ TP4056 B- (@ K5)
       - TP4056 OUT+ (@ K1) ➔ Pico Pin 39 (VSYS @ C15) & IR LEDs
       - TP4056 OUT- (@ K7) ➔ Pico Pin 28 (GND @ N15)
       - Battery Monitoring -> GP29 / ADC3 (Internal VSYS/3 divider)

  5. Status Feedback:
       - Pico Onboard LED ("LED" on Pico W / GP25 on standard Pico).
       - Zero external RGB strip required.

  6. Fixed System Buttons (Hardware-locked & Immutable):
       - Button 2 = LEARN (Row 0 GP3 x Col 1 GP8 -> SW3 @ K28): Handheld IR Learning Trigger
       - Button 3 = MODE  (Row 0 GP3 x Col 2 GP13 -> SW2 @ R26): Appliance Profile Switcher
       * Buttons 2 & 3 CANNOT be changed or overwritten!
       * All other 22 buttons (Button 1, and Buttons 4 to 24) can be programmed/learned freely.
"""

try:
    import machine
except ImportError:
    machine = None
import time
import sys

# Latch external P-MOSFET power switch ON as early as possible at boot
PIN_PWR_LATCH = 16   # GP16 (Pin 21 @ U15 on circuit_autocut.json; 28 for mosfet_auto_cut_board.json)
pwr_latch = None
if machine is not None and PIN_PWR_LATCH is not None:
    try:
        pwr_latch = machine.Pin(PIN_PWR_LATCH, machine.Pin.OUT, value=1)
    except Exception:
        pwr_latch = None

from universal_ir import UniversalIR
from keypad import KeypadMatrix8x8, create_keypad, DEFAULT_KEYMAP_8X8
try:
    import lowpower
except ImportError:
    lowpower = None

# =============================================================================
# PIN CONFIGURATION (Finalized PCB Layout @ B15 rot=90)
# =============================================================================
PIN_IR_TX = 20       # GP20 (Physical Pin 26 @ P15) -> 38kHz PWM Transmitter via R1
PIN_IR_RX = 22       # GP22 (Physical Pin 29 @ M15) -> Demodulated Data IN (Active-LOW from RX1.OUT)
PIN_IR_RX_PWR = 21   # GP21 (Physical Pin 27 @ O15) -> Switched Vs power for TSOP receiver (0mA idle)

# Direct Keypad Matrix (8 Rows x 3 Cols, 24 active buttons)
KEYPAD_ROWS = (3, 4, 5, 7, 9, 10, 11, 6)
KEYPAD_COLS = (2, 8, 13)

# Supported Appliances
SUPPORTED_DEVICES = ["tv", "ac", "soundbar", "projector"]
current_device_index = 0

# =============================================================================
# BUTTON DEFINITIONS & SYSTEM LOCKS
# =============================================================================
# Fixed System Buttons (IMMUTABLE: Cannot be overwritten or selected for learning)
FIXED_SYSTEM_BUTTONS = {
    "2": "LEARN",  # Dedicated Handheld IR Learning Trigger
    "3": "MODE",   # Dedicated Appliance Profile Switcher
}

# Optional Friendly Aliases for standard remote functions.
BUTTON_ALIASES = {
    "1": "power",
    "4": "mute",
    "5": "up",
    "6": "down",
    "7": "left",
    "8": "right",
    "9": "ok",
    "10": "vol_up",
    "11": "vol_down",
    "12": "ch_up",
    "13": "ch_down",
    "14": "back",
    "15": "home",
    "16": "menu",
}

# On-board LED indicator (Pico W uses "LED", standard Pico uses GP25)
status_led = None
if machine is not None:
    try:
        status_led = machine.Pin("LED", machine.Pin.OUT)
    except Exception:
        try:
            status_led = machine.Pin(25, machine.Pin.OUT)
        except Exception:
            status_led = None

def led_blink(times=1, delay_ms=50):
    """Blink the Pico onboard LED to provide crisp tactile feedback."""
    if status_led:
        for _ in range(times):
            status_led.value(1)
            time.sleep_ms(delay_ms)
            status_led.value(0)
            time.sleep_ms(delay_ms)

def wait_for_key_press(keypad, timeout_ms=8000):
    """Wait for any keypress on the keypad with timeout."""
    start = time.ticks_ms()
    while time.ticks_diff(time.ticks_ms(), start) < timeout_ms:
        k = keypad.scan()
        if k:
            return k
        low_power_sleep(15)
    return None


# =============================================================================
# ULTRA-LOW-POWER BATTERY OPTIMIZATIONS (RP2040 Eco Engine)
# =============================================================================
FREQ_TURBO = 125_000_000   # 125 MHz: Full clock only during microsecond-precise IR TX/RX
FREQ_IDLE = 24_000_000     # 24 MHz: Low-power active scan & lightsleep clock
STANDBY_TIMEOUT_MS = 3000  # 3 seconds: Enter standby sleep after last keypress
AUTO_CUT_TIMEOUT_MS = 30_000  # 30 seconds: Drop MOSFET latch (PIN_PWR_LATCH -> LOW) on battery for 0mA cut
DORMANT_ENABLED = True     # Option 2: True RP2040 hardware DORMANT fallback when USB disconnected / no MOSFET

def _is_pico_w():
    """Return True if running on a Raspberry Pi Pico W."""
    try:
        import os
        return 'Pico W' in getattr(os.uname(), 'machine', '')
    except Exception:
        return False

def set_cpu_freq(hz):
    """Dynamically scale CPU clock speed to minimize battery drain."""
    if machine is not None and hasattr(machine, 'freq'):
        try:
            machine.freq(hz)
        except Exception:
            try:
                machine.freq(48_000_000)  # Safe 48MHz fallback
            except Exception:
                pass

def disable_wifi_power():
    """Explicitly shut down and de-init CYW43 Wi-Fi radio on Pico W to eliminate idle draw."""
    try:
        import network
        for if_mode in (network.STA_IF, network.AP_IF):
            wlan = network.WLAN(if_mode)
            try:
                if wlan.active():
                    wlan.active(False)
            except Exception:
                pass
            if hasattr(wlan, 'deinit'):
                try:
                    wlan.deinit()
                except Exception:
                    pass
    except Exception:
        pass

    # Only pull GP23 LOW on Pico W (where GP23 = CYW43 WL_ON).
    # On non-W Pico, GP23 controls RT6150 PS mode and MUST stay untouched!
    try:
        if machine is not None and _is_pico_w():
            machine.Pin(23, machine.Pin.OUT, value=0)
    except Exception:
        pass

def low_power_sleep(ms=20):
    """Pause CPU execution using hardware lightsleep instead of busy-wait."""
    if machine is not None and hasattr(machine, 'lightsleep'):
        try:
            machine.lightsleep(ms)
            return
        except Exception:
            pass
    time.sleep_ms(ms)

def _lightsleep_until_key(keypad, max_wait_ms=None):
    """Standby wait: 24 MHz + falling-edge IRQ wake + lightsleep(). Returns True if key pressed, False on timeout."""
    set_cpu_freq(FREQ_IDLE)
    wake_state = [False]
    irq_type = getattr(machine.Pin, 'IRQ_FALLING', 2)
    wait_start = time.ticks_ms()

    def _wake_handler(_pin):
        wake_state[0] = True

    for c in keypad.cols:
        try:
            c.irq(trigger=irq_type, handler=_wake_handler)
        except Exception:
            pass

    try:
        while not wake_state[0]:
            if any(c.value() == 0 for c in keypad.cols):
                return True
            sleep_chunk = 5000
            if max_wait_ms is not None:
                elapsed = time.ticks_diff(time.ticks_ms(), wait_start)
                remaining = max_wait_ms - elapsed
                if remaining <= 0:
                    return False
                sleep_chunk = min(1000, remaining)
            try:
                machine.lightsleep(sleep_chunk)
            except Exception:
                time.sleep_ms(min(100, sleep_chunk))
                if any(c.value() == 0 for c in keypad.cols):
                    return True
        return True
    finally:
        for c in keypad.cols:
            try:
                c.irq(handler=None)
            except Exception:
                pass

def standby_sleep_until_key(keypad):
    """
    Ultra-low-power standby / auto-cut when remote is unused:
    - Drives all keypad rows LOW so any key press pulls its column LOW.
    - If Option B MOSFET latch is active on battery: waits up to AUTO_CUT_TIMEOUT_MS
      in lightsleep, then drops PIN_PWR_LATCH LOW to cut VSYS completely (0mA).
    - If power remains up (no MOSFET or USB connected): enters Option 2 DORMANT
      sleep on battery (~0.18-0.4mA) or lightsleep(5000) on USB.
    """
    if status_led:
        status_led.value(0)

    if machine is None or not hasattr(keypad, 'rows') or not hasattr(keypad, 'cols'):
        time.sleep_ms(100)
        return

    # Drive all rows LOW so any switch contact pulls its column LOW
    for r in keypad.rows:
        r.value(0)

    try:
        if any(c.value() == 0 for c in keypad.cols):
            return

        on_usb = (lowpower is not None and lowpower.is_usb_connected(is_pico_w=_is_pico_w()))

        # Option B: Timed hardware MOSFET auto-power-off on battery
        if not on_usb and pwr_latch is not None and AUTO_CUT_TIMEOUT_MS:
            wait_ms = max(0, AUTO_CUT_TIMEOUT_MS - STANDBY_TIMEOUT_MS)
            woke_by_key = _lightsleep_until_key(keypad, max_wait_ms=wait_ms)
            if woke_by_key:
                return
            pwr_latch.value(0)
            time.sleep_ms(150)
            # If MOSFET hardware is present, VSYS dies above; otherwise restore latch on wake
            if any(c.value() == 0 for c in keypad.cols):
                pwr_latch.value(1)
                return

        use_dormant = (
            DORMANT_ENABLED
            and lowpower is not None
            and hasattr(machine, 'mem32')
            and not on_usb
        )
        if use_dormant:
            try:
                lowpower.dormant_until_pins(KEYPAD_COLS, edge=False, high=False)
                if pwr_latch is not None:
                    pwr_latch.value(1)
                return
            except Exception:
                pass

        _lightsleep_until_key(keypad)
        if pwr_latch is not None:
            pwr_latch.value(1)
    finally:
        # Restore rows to idle HIGH and boost back to 125 MHz for immediate operation
        for r in keypad.rows:
            r.value(1)
        set_cpu_freq(FREQ_TURBO)


# =============================================================================
# KEYPAD REMOTE CONTROLLER ENGINE
# =============================================================================
def handle_keypad_matrix(ir):
    """
    Monitor direct 8x3 Keypad Matrix (24 buttons).
    - Button 2 (LEARN): Fixed system key to record new codes into flash.
    - Button 3 (MODE):  Fixed system key to cycle target appliances.
    - All other buttons: Transmit learned signal or learn a new one.
    """
    global current_device_index
    keypad = create_keypad(row_pins=KEYPAD_ROWS, col_pins=KEYPAD_COLS)

    rows_str = ", ".join(f"GP{p}" for p in KEYPAD_ROWS)
    cols_str = ", ".join(f"GP{p}" for p in KEYPAD_COLS)
    print("\n" + "=" * 70)
    print("      RASPBERRY PI PICO UNIVERSAL IR REMOTE (24 BUTTON MATRIX)")
    print("=" * 70)
    print("Hardware Configuration (Finalized 22x65 Perfboard):")
    print(f"  Rows ({len(KEYPAD_ROWS)}x) -> {rows_str}")
    print(f"  Cols ({len(KEYPAD_COLS)}x) -> {cols_str}")
    print(f"  Optics    -> IR RX @ GP{PIN_IR_RX} (Vs @ GP{PIN_IR_RX_PWR}) | IR TX @ GP{PIN_IR_TX}")
    print(f"  Indicator -> Onboard Pico LED")
    print(f"  Standby   -> Option 2 RP2040 DORMANT (Battery) / Lightsleep (USB)")
    print("-" * 70)
    print("Fixed System Buttons (IMMUTABLE - CANNOT BE OVERWRITTEN):")
    print("  [ Btn 02: LEARN ]  -->  Fixed Handheld IR Learning Trigger")
    print("  [ Btn 03: MODE  ]  -->  Fixed Appliance Switcher")
    print("-" * 70)
    print("Programmable Buttons (22 Total):")
    print("  Button 01, and Buttons 04 through 24 are ALL available for IR learning.")
    print("=" * 70)
    active_dev = SUPPORTED_DEVICES[current_device_index]
    print(f"Active Device: [{active_dev.upper()}] (Profile #{current_device_index + 1})")
    led_blink(current_device_index + 1, 80)
    print(">>> REMOTE IS READY! Press any button on the remote... <<<")
    print(">>> Press Button 2 anytime to LEARN a remote button. <<<\n")

    last_activity_time = time.ticks_ms()
    set_cpu_freq(FREQ_IDLE)

    try:
        while True:
            # If idle for >3s, enter IRQ-wake standby until a key is touched
            if time.ticks_diff(time.ticks_ms(), last_activity_time) > STANDBY_TIMEOUT_MS:
                standby_sleep_until_key(keypad)
                last_activity_time = time.ticks_ms()

            key = keypad.scan()
            if key:
                last_activity_time = time.ticks_ms()
                set_cpu_freq(FREQ_TURBO)  # 125 MHz boost for instant IR TX/RX execution
                # =============================================================
                # FIXED BUTTON 2: HANDHELD LEARN TRIGGER (IMMUTABLE)
                # =============================================================
                if key == "2":
                    active_dev = SUPPORTED_DEVICES[current_device_index]
                    print("\n" + "=" * 65)
                    print(f"  [LEARN MODE ACTIVATED] Target Device: [{active_dev.upper()}]")
                    print("  STEP 1: Press the button (1, 4..24) where you want to store the signal.")
                    print("  * Note: Button 2 (LEARN) and Button 3 (MODE) are fixed and cannot be changed.")
                    print("=" * 65)
                    led_blink(2, 60)

                    # Step 1: Wait for destination key to store
                    target_key = wait_for_key_press(keypad, timeout_ms=9000)

                    # Check for timeout or cancel
                    if not target_key:
                        print("[-] Canceled: Timed out waiting for destination key.")
                        print("    Returning to normal remote mode.\n")
                        led_blink(1, 150)
                        continue

                    # STRICT IMMUTABILITY CHECK: Reject Button 2 or Button 3
                    if target_key in FIXED_SYSTEM_BUTTONS:
                        sys_btn_role = FIXED_SYSTEM_BUTTONS[target_key]
                        print("\n" + "!" * 65)
                        print(f"  [-] REJECTED: Button [{target_key}] is a FIXED SYSTEM BUTTON ({sys_btn_role})!")
                        print(f"      Button {target_key} is permanently locked and CANNOT be overwritten.")
                        print("      Please pick any other button: Button 1, or Buttons 4 through 24.")
                        print("!" * 65 + "\n")
                        led_blink(4, 40)
                        continue

                    # Determine naming for the learnable button
                    alias = BUTTON_ALIASES.get(target_key)
                    btn_id = f"btn_{target_key}"
                    label = f"Button [{target_key}] ({alias})" if alias else f"Button [{target_key}]"

                    print("\n" + "=" * 65)
                    print(f"  STEP 2: SIGNAL MATCHING FOR {label}")
                    print(f"  Target Device: [{active_dev.upper()}]")
                    print(f"  Instructions : Point original remote at the TSOP IR sensor (GP{PIN_IR_RX})")
                    print("                 and press the button NOW!")
                    print("  Waiting for 38kHz infrared pulses (timeout in 7 seconds)...")
                    print("=" * 65)

                    if status_led:
                        status_led.value(1)

                    # Step 2: Signal Matching / Capture IR pulses
                    pulses = ir.capture_raw(timeout_ms=7000)
                    if status_led:
                        status_led.value(0)

                    if pulses and len(pulses) >= 4:
                        # Save under btn_id (e.g. btn_1, btn_4) and also alias if exists
                        ir.save_code(active_dev, btn_id, pulses)
                        if alias:
                            ir.save_code(active_dev, alias, pulses)

                        print("\n" + "*" * 65)
                        print(f"  [+] SIGNAL MATCHED & SAVED SUCCESSFULLY!")
                        print(f"  Device Name    : [{active_dev.upper()}]")
                        print(f"  Assigned Key   : {label}")
                        print(f"  Captured Pulses: {len(pulses)} raw microsecond transitions")
                        print(f"  Storage Keys   : '{btn_id}'" + (f" and '{alias}'" if alias else ""))
                        print(f"  Storage Status : Permanently saved in flash (ir_codes.json)")
                        print("*" * 65)
                        print(f"  --> Press Button [{target_key}] anytime to transmit this signal!\n")

                        led_blink(3, 80)
                        time.sleep_ms(300)
                    else:
                        print("\n[-] SIGNAL MATCHING TIMEOUT: No valid IR signal detected.")
                        print("    Tips:")
                        print(f"      - Point remote 2-5 cm directly in front of the GP{PIN_IR_RX} receiver.")
                        print("      - Press Button 2 anytime to try again.\n")
                        led_blink(2, 200)
                        time.sleep_ms(300)

                # =============================================================
                # FIXED BUTTON 3: APPLIANCE MODE SWITCHER (IMMUTABLE)
                # =============================================================
                elif key == "3":
                    current_device_index = (current_device_index + 1) % len(SUPPORTED_DEVICES)
                    active_dev = SUPPORTED_DEVICES[current_device_index]
                    print(f"\n[MODE BUTTON 3] Target Device Switched to: ---> [{active_dev.upper()}] <---")
                    # Blink onboard LED: 1x for TV, 2x for AC, 3x for Soundbar, 4x for Projector
                    led_blink(current_device_index + 1, 80)

                # =============================================================
                # ALL OTHER BUTTONS: TRANSMIT LEARNED SIGNAL
                # =============================================================
                else:
                    active_dev = SUPPORTED_DEVICES[current_device_index]
                    alias = BUTTON_ALIASES.get(key)
                    btn_id = f"btn_{key}"
                    label = f"Button [{key}] ({alias})" if alias else f"Button [{key}]"

                    # Check if learned signal exists under btn_id or alias
                    action_to_send = None
                    if ir.get_code(active_dev, btn_id):
                        action_to_send = btn_id
                    elif alias and ir.get_code(active_dev, alias):
                        action_to_send = alias

                    if action_to_send:
                        print(f"[*] Pressed {label} ➜ Transmitting '{active_dev}.{action_to_send}'...")
                        if status_led:
                            status_led.value(1)
                        ir.send(active_dev, action_to_send, repeat=1)
                        if status_led:
                            status_led.value(0)
                        print(f"    [+] Transmitted 38kHz signal for {label} successfully!")
                    else:
                        print(f"[*] Pressed {label}")
                        print(f"    [-] NOTICE: Button [{key}] has not been programmed for '{active_dev}' yet.")
                        print(f"        -> Press Button 2 (LEARN) on the remote to program it now!")
                        led_blink(2, 40)

            # Drop back to low-power idle clock & sleep between matrix scans
            set_cpu_freq(FREQ_IDLE)
            low_power_sleep(20)
    except KeyboardInterrupt:
        print("\n[!] Exited Keypad Remote Mode. Entering Serial CLI Loop...")
        cli_loop(ir)


# =============================================================================
# INTERACTIVE CLI & MENUS
# =============================================================================
def print_banner():
    print("=" * 60)
    print("      RASPBERRY PI PICO - UNIVERSAL IR REMOTE")
    print("=" * 60)
    print("Available Commands:")
    print("  learn <device> <button>   - Record IR signal for a button")
    print("  send <device> <button>    - Transmit a stored IR signal")
    print("  repeat <dev> <btn> <n>    - Send command n times (e.g. vol_up 5)")
    print("  list                      - View all learned devices & buttons")
    print("  delete <device> [button]  - Remove a button or entire device")
    print("  test-ir                   - Test IR LED connection & loopback")
    print("  keypad                    - Start 24-Button Keypad Remote")
    print("  help                      - Show this command list")
    print("=" * 60)
    print("System Rules:")
    print("  - Button 2 (LEARN) & Button 3 (MODE) are FIXED SYSTEM BUTTONS.")
    print("  - Buttons 1, and 4 to 24 are all fully programmable.")
    print("=" * 60)

def cli_loop(ir):
    """Main interactive serial loop."""
    print_banner()

    while True:
        try:
            line = input("\nIR-Remote> ").strip()
        except (KeyboardInterrupt, EOFError):
            print("\nExiting.")
            break

        if not line:
            continue

        parts = line.split()
        cmd = parts[0].lower()

        if cmd == "help":
            print_banner()

        elif cmd == "learn":
            if len(parts) < 3:
                print("Usage: learn <device> <button>  (e.g., learn tv 1, learn tv power, learn tv 45)")
                continue
            device = parts[1]
            button = parts[2].lower()

            # Protect fixed system buttons 2 and 3
            if button in ("2", "3", "btn_2", "btn_3", "learn", "mode"):
                print(f"[-] ERROR: '{button}' is a FIXED SYSTEM BUTTON and cannot be overwritten.")
                print("    All other buttons (Buttons 1, and 4 to 24) can be programmed freely.")
                continue

            # Standardize button storage key
            storage_key = button
            if button.isdigit():
                storage_key = f"btn_{button}"

            if status_led:
                status_led.value(1)
            success = ir.learn(device, storage_key)
            if status_led:
                status_led.value(0)
            if success:
                led_blink(3, 60)
            else:
                led_blink(2, 150)

        elif cmd == "send":
            if len(parts) < 3:
                print("Usage: send <device> <button>  (e.g., send tv 1, send tv power)")
                continue
            device = parts[1]
            button = parts[2].lower()

            action = button
            if button.isdigit():
                btn_id = f"btn_{button}"
                alias = BUTTON_ALIASES.get(button)
                if ir.get_code(device, btn_id):
                    action = btn_id
                elif alias and ir.get_code(device, alias):
                    action = alias
                else:
                    action = btn_id

            if status_led:
                status_led.value(1)
            ir.send(device, action, repeat=1)
            if status_led:
                status_led.value(0)

        elif cmd in ("test", "test-ir"):
            print(f"\n[*] Testing IR LED connection on GP{PIN_IR_TX} (Pin 26)...")
            detected_count = 0
            ir._enable_rx()
            pwm = ir._enable_tx_pwm()
            try:
                for i in range(5):
                    if pwm:
                        pwm.duty_u16(ir.duty_on)
                    if status_led:
                        status_led.value(1)
                    time.sleep_ms(8)
                    rx_val = ir.rx_pin.value() if ir.rx_pin else 1
                    if pwm:
                        pwm.duty_u16(0)
                    if status_led:
                        status_led.value(0)
                    time.sleep_ms(35)

                    if rx_val == 0:
                        print(f"  Pulse #{i+1}: [PASS] IR received! (LEDs firing & receiver detected signal)")
                        detected_count += 1
                    else:
                        print(f"  Pulse #{i+1}: [SENT] 38kHz burst sent")
            finally:
                ir._disable_tx_pwm()
                ir._disable_rx()

            if detected_count > 0:
                print(f"[+] Result: SUCCESS ({detected_count}/5 pulses confirmed by receiver).")
            else:
                print("[-] Result: No loopback detected. Ensure optics can see each other.")

        elif cmd == "repeat":
            if len(parts) < 4:
                print("Usage: repeat <device> <button> <count>  (e.g., repeat tv 1 5)")
                continue
            device = parts[1]
            button = parts[2].lower()
            try:
                count = int(parts[3])
            except ValueError:
                print("[-] Count must be a valid number.")
                continue

            action = button
            if button.isdigit():
                btn_id = f"btn_{button}"
                alias = BUTTON_ALIASES.get(button)
                if ir.get_code(device, btn_id):
                    action = btn_id
                elif alias and ir.get_code(device, alias):
                    action = alias
                else:
                    action = btn_id

            if status_led:
                status_led.value(1)
            ir.send(device, action, repeat=count)
            if status_led:
                status_led.value(0)

        elif cmd == "list":
            codes = ir.list_codes()
            if not codes:
                print("[-] No IR codes stored in database yet.")
                print("    Use: learn <device> <button> or press Button 2 on the remote to record one!")
            else:
                print("\nStored Devices and Buttons:")
                for dev, buttons in codes.items():
                    print(f"  Device: [{dev}]")
                    for b in sorted(buttons):
                        pulse_count = len(ir.get_code(dev, b) or [])
                        print(f"    - {b:<15} ({pulse_count} transitions)")

        elif cmd == "delete":
            if len(parts) < 2:
                print("Usage: delete <device> [button]")
                continue
            device = parts[1]
            button = parts[2] if len(parts) >= 3 else None

            if button:
                if ir.delete_code(device, button):
                    print(f"[+] Deleted button '{button}' from device '{device}'.")
                else:
                    print(f"[-] Button '{button}' not found for device '{device}'.")
            else:
                confirm = input(f"Are you sure you want to delete entire device '{device}'? (y/N): ").strip().lower()
                if confirm == "y":
                    if ir.delete_code(device):
                        print(f"[+] Deleted device '{device}'.")
                    else:
                        print(f"[-] Device '{device}' not found.")
                else:
                    print("Canceled.")

        elif cmd == "keypad":
            handle_keypad_matrix(ir)

        else:
            print(f"[-] Unknown command '{cmd}'. Type 'help' for available commands.")

def main():
    # 1. Shut down Wi-Fi radio immediately to eliminate 15-25mA parasitic draw
    disable_wifi_power()

    # 2. Establish full 125MHz turbo clock during startup initialization
    set_cpu_freq(FREQ_TURBO)

    # 3. 3 quick blinks on boot using Pico onboard LED
    led_blink(3, 40)
    ir = UniversalIR(
        rx_pin=PIN_IR_RX,
        tx_pin=PIN_IR_TX,
        carrier_freq=38000,
        duty_percent=33,
        rx_pwr_pin=PIN_IR_RX_PWR,
    )

    # 4. Launch direct Keypad Remote mode immediately on boot
    handle_keypad_matrix(ir)

if __name__ == "__main__":
    main()
