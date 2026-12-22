"""
test_all.py - Config-Driven Hardware Diagnostics & Modular Test Suite
Reads all GPIO pins, battery capacity, keypad matrix, RGB strip, and latch settings
directly from config.py (+ optional config.json overrides).
"""

import time

try:
    import machine
except ImportError:
    machine = None

from config import load_config
from power import PowerManager
from universal_ir import UniversalIR
from keypad import KeypadMatrix
from rgb_strip import RGBIndicator


def _get_status_led(cfg):
    if machine is None or not cfg["remote"].get("status_led_enabled", True):
        return None
    try:
        return machine.Pin("LED", machine.Pin.OUT)
    except Exception:
        try:
            return machine.Pin(25, machine.Pin.OUT)
        except Exception:
            return None


def blink(led, times=1, delay_ms=40):
    if led is None:
        return
    for _ in range(times):
        led.value(1)
        time.sleep_ms(delay_ms)
        led.value(0)
        time.sleep_ms(delay_ms)


def test_keypad(cfg, led):
    kp_cfg = cfg["keypad"]
    if not kp_cfg.get("enabled"):
        print("\n[!] Keypad is DISABLED in '{}' (set keypad.enabled=True in config.py).".format(cfg["profile_id"]))
        return

    rows = kp_cfg["rows"]
    cols = kp_cfg["cols"]
    keymap = kp_cfg["keymap"]
    sys_btns = kp_cfg.get("system_buttons", {})
    aliases = kp_cfg.get("button_aliases", {})
    all_buttons = [cell for row in keymap for cell in row if cell]

    print("\n" + "=" * 65)
    print("  [1] KEYPAD MATRIX TEST ({}x{}, {} buttons) | {}".format(
        len(rows), len(cols), len(all_buttons), cfg["profile_id"]
    ))
    print("  Rows: {} | Cols: {}".format(rows, cols))
    print("=" * 65)

    if machine is None:
        print("[!] Offline host mode (machine module unavailable).")
        return

    kp = KeypadMatrix.from_config(cfg)
    verified = set()
    last_raw = None

    try:
        while True:
            raw = kp.get_raw_key()
            if raw and raw != last_raw:
                verified.add(raw)
                blink(led, 1, 30)
                role = sys_btns.get(raw) or aliases.get(raw) or "Btn {}".format(raw)
                print("  Pressed [{}] ({}) -> {}/{} verified".format(
                    raw, role, len(verified), len(all_buttons)
                ))
            last_raw = raw
            time.sleep_ms(20)
    except KeyboardInterrupt:
        print("\n[+] Verified {}/{} buttons.".format(len(verified), len(all_buttons)))


def test_ir_led(cfg, led):
    ir_cfg = cfg["ir"]
    tx_pin = ir_cfg["tx_pin"]
    print("\n" + "=" * 65)
    print("  [2] IR LED TRANSMITTER CAMERA BLINK (GP{})".format(tx_pin))
    print("  View IR LEDs through smartphone camera. Press Ctrl+C to stop.")
    print("=" * 65)

    if machine is None:
        print("[!] Offline host mode.")
        return

    tx = machine.Pin(tx_pin, machine.Pin.OUT)
    count = 1
    try:
        while True:
            tx.value(1)
            if led:
                led.value(1)
            print("  [{}] IR LEDs ON".format(count), end="\r")
            time.sleep_ms(500)
            tx.value(0)
            if led:
                led.value(0)
            time.sleep_ms(400)
            count += 1
    except KeyboardInterrupt:
        tx.value(0)
        if led:
            led.value(0)
        print("\n[+] IR LED test stopped.")


def test_ir_receiver(cfg, led):
    ir_cfg = cfg["ir"]
    rx_pin_num = ir_cfg["rx_pin"]
    rx_pwr_num = ir_cfg.get("rx_pwr_pin")
    print("\n" + "=" * 65)
    print("  [3] IR RECEIVER TEST (RX=GP{}, Vs={})".format(
        rx_pin_num, "GP{}".format(rx_pwr_num) if rx_pwr_num is not None else "Always-On"
    ))
    print("=" * 65)

    if machine is None:
        print("[!] Offline host mode.")
        return

    rx_pwr = machine.Pin(rx_pwr_num, machine.Pin.OUT, value=1) if rx_pwr_num is not None else None
    if rx_pwr is not None:
        time.sleep_ms(5)
    rx = machine.Pin(rx_pin_num, machine.Pin.IN, machine.Pin.PULL_UP)
    print("Idle state GP{}: {}".format(rx_pin_num, "HIGH [OK]" if rx.value() == 1 else "LOW [CHECK WIRING]"))

    pulse_count = 0

    def _irq(_pin):
        nonlocal pulse_count
        pulse_count += 1

    rx.irq(trigger=machine.Pin.IRQ_FALLING, handler=_irq)
    last_reported = 0
    burst = 1

    try:
        while True:
            if pulse_count > last_reported:
                time.sleep_ms(80)
                edges = pulse_count - last_reported
                blink(led, 1, 40)
                print("  [{}] Received {} pulse edges".format(burst, edges))
                burst += 1
                last_reported = pulse_count
            time.sleep_ms(30)
    except KeyboardInterrupt:
        rx.irq(handler=None)
        if rx_pwr is not None:
            rx_pwr.value(0)
        print("\n[+] IR receiver test stopped.")


def test_loopback(cfg, led):
    ir = UniversalIR.from_config(cfg)
    print("\n" + "=" * 65)
    print("  [4] OPTICAL LOOPBACK (TX GP{} -> RX GP{})".format(ir.tx_pin_num, ir.rx_pin_num))
    print("=" * 65)

    if machine is None:
        print("[!] Offline host mode.")
        return

    detected = 0
    ir._enable_rx()
    pwm = ir._enable_tx_pwm()
    try:
        for i in range(5):
            if pwm:
                pwm.duty_u16(ir.duty_on)
            blink(led, 1, 10)
            time.sleep_ms(8)
            rx_val = ir.rx_pin.value() if ir.rx_pin else 1
            if pwm:
                pwm.duty_u16(0)
            time.sleep_ms(40)
            if rx_val == 0:
                detected += 1
                print("  Pulse #{}: [PASS]".format(i + 1))
            else:
                print("  Pulse #{}: [MISS]".format(i + 1))
    finally:
        ir._disable_tx_pwm()
        ir._disable_rx()
    print("Result: {}/5 bursts confirmed.".format(detected))


def test_learn_replay(cfg, led):
    ir = UniversalIR.from_config(cfg)
    print("\n" + "=" * 65)
    print("  [5] IR LEARN & REPLAY (RX GP{} -> TX GP{})".format(ir.rx_pin_num, ir.tx_pin_num))
    print("=" * 65)
    if not ir.learn("test_device", "test_btn"):
        print("[-] Learning failed or timed out.")
        return
    time.sleep_ms(800)
    for i in range(3):
        print("  Replay #{}...".format(i + 1))
        blink(led, 1, 50)
        ir.send("test_device", "test_btn", repeat=1)
        time.sleep_ms(400)


def test_rgb_strip(cfg):
    rgb = RGBIndicator.from_config(cfg)
    if not rgb.enabled:
        print("\n[!] RGB strip is disabled in '{}'.".format(cfg["profile_id"]))
        return
    print("\n[*] Testing RGB strip on GP{} ({} LEDs)...".format(rgb.pin_num, rgb.num_leds))
    rgb.rainbow_cycle(loops=1, speed_ms=8)
    for dev in cfg["remote"]["devices"]:
        rgb.set_mode(dev)
        time.sleep_ms(500)
    rgb.flash_tx(60)
    rgb.flash_success()
    rgb.clear()


def test_battery(cfg):
    pwr = PowerManager(cfg["power"])
    v, pct, status = pwr.read_battery()
    print("\n" + "-" * 60)
    print("  Battery Profile: {} mAh | ADC: GP{}".format(pwr.battery_mah, pwr.vsys_adc_pin))
    if v is None:
        print("  Status: {}".format(status))
    else:
        print("  Voltage: {:.2f} V ({}%) -> {}".format(v, pct, status))
    print("-" * 60)


def test_cutoff_latch(cfg):
    pwr = PowerManager(cfg["power"])
    if pwr.latch_pin is None:
        print("\n[!] No latch_pin configured in '{}'.".format(cfg["profile_id"]))
        return
    print("\n[*] Latch GP{} is currently ACTIVE (ON).".format(pwr.latch_pin_num))
    confirm = input("Drop latch to test hardware cutoff? (y/N): ").strip().lower()
    if confirm == "y":
        print("[*] Cutting VSYS in 200ms...")
        time.sleep_ms(200)
        pwr.cut_power()
        time.sleep_ms(300)
        print("[!] Still powered (USB connected or MOSFET latch bypassed); re-engaging latch.")
        pwr.latch_on()


def test_dormant_wake(cfg, led):
    if not cfg["keypad"].get("enabled"):
        print("\n[!] Keypad disabled in '{}'—no wake pins configured.".format(cfg["profile_id"]))
        return
    try:
        import lowpower
    except ImportError:
        print("[-] lowpower.py missing.")
        return
    if machine is None or not hasattr(machine, "mem32"):
        print("[!] Offline host mode.")
        return

    kp = KeypadMatrix.from_config(cfg)
    for r in kp.rows:
        r.value(0)
    print("[*] Entering DORMANT in 300ms. Press any keypad button to wake...")
    time.sleep_ms(300)
    try:
        lowpower.dormant_until_pins(kp.col_pin_nums, edge=False, high=False)
    finally:
        for r in kp.rows:
            r.value(1)
    blink(led, 3, 80)
    print("[+] Woke from DORMANT mode!")


def print_menu(cfg):
    ir_cfg = cfg["ir"]
    kp_cfg = cfg["keypad"]
    pwr_cfg = cfg["power"]
    print("\n" + "=" * 65)
    print("  HARDWARE TEST SUITE | Firmware: {}".format(cfg["profile_id"]))
    print("=" * 65)
    print("  1. Keypad Matrix ({})".format(
        "{}x{}".format(len(kp_cfg["rows"]), len(kp_cfg["cols"])) if kp_cfg.get("enabled") else "Disabled"
    ))
    print("  2. IR LED Transmitter (GP{})".format(ir_cfg["tx_pin"]))
    print("  3. IR Receiver Sensor (GP{})".format(ir_cfg["rx_pin"]))
    print("  4. Optical Loopback (GP{} -> GP{})".format(ir_cfg["tx_pin"], ir_cfg["rx_pin"]))
    print("  5. IR Learn & Replay")
    print("  6. RGB LED Strip ({})".format("GP{}".format(cfg["rgb"]["pin"]) if cfg["rgb"].get("enabled") else "Disabled"))
    print("  7. Battery & VSYS ADC ({}mAh @ GP{})".format(pwr_cfg["battery_mah"], pwr_cfg["vsys_adc_pin"]))
    print("  8. Cutoff Latch Test ({})".format(
        "GP{}".format(pwr_cfg["latch_pin"]) if pwr_cfg.get("latch_pin") is not None else "Disabled"
    ))
    print("  9. RP2040 DORMANT Wake Test")
    print("  0. Exit")
    print("=" * 65)


def main():
    cfg = load_config()
    led = _get_status_led(cfg)

    while True:
        print_menu(cfg)
        try:
            choice = input("Select test [0-9]: ").strip()
        except (KeyboardInterrupt, EOFError):
            print("\nExiting.")
            break

        if choice == "1":
            test_keypad(cfg, led)
        elif choice == "2":
            test_ir_led(cfg, led)
        elif choice == "3":
            test_ir_receiver(cfg, led)
        elif choice == "4":
            test_loopback(cfg, led)
        elif choice == "5":
            test_learn_replay(cfg, led)
        elif choice == "6":
            test_rgb_strip(cfg)
        elif choice == "7":
            test_battery(cfg)
        elif choice == "8":
            test_cutoff_latch(cfg)
        elif choice == "9":
            test_dormant_wake(cfg, led)
        elif choice == "0":
            print("\nDiagnostics complete. Exiting.")
            break
        else:
            print("[-] Invalid choice.")


if __name__ == "__main__":
    main()
