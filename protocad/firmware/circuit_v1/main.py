"""
main.py - Configurable Universal IR Remote Controller (RP2040 / MicroPython)
All GPIO pins, power cutoff settings, keypad matrices, and RGB options are read
from config.py (+ optional config.json overrides on flash).
"""

try:
    import machine
except ImportError:
    machine = None
import time

from config import load_config
from power import PowerManager
from universal_ir import UniversalIR
from keypad import KeypadMatrix
from rgb_strip import RGBIndicator


class StatusIndicator:
    """Wrapper around Pico onboard LED + optional RGB strip."""

    def __init__(self, led_enabled=True, rgb=None):
        self.rgb = rgb
        self.led = None
        if led_enabled and machine is not None:
            try:
                self.led = machine.Pin("LED", machine.Pin.OUT)
            except Exception:
                try:
                    self.led = machine.Pin(25, machine.Pin.OUT)
                except Exception:
                    self.led = None

    def set(self, on):
        if self.led is not None:
            self.led.value(1 if on else 0)

    def blink(self, times=1, delay_ms=50):
        if self.led is None:
            return
        for _ in range(times):
            self.led.value(1)
            time.sleep_ms(delay_ms)
            self.led.value(0)
            time.sleep_ms(delay_ms)


def wait_for_key_press(keypad, pwr, timeout_ms=8000):
    """Wait for any keypad button press within timeout_ms."""
    start = time.ticks_ms()
    while time.ticks_diff(time.ticks_ms(), start) < timeout_ms:
        key = keypad.scan()
        if key:
            return key
        pwr.sleep_ms(15)
    return None


def resolve_button_action(ir, device, button, aliases):
    """Resolves numeric button IDs to stored btn_<n> or friendly alias keys."""
    if button.isdigit():
        btn_id = "btn_{}".format(button)
        alias = aliases.get(button)
        if ir.get_code(device, btn_id):
            return btn_id
        if alias and ir.get_code(device, alias):
            return alias
        return btn_id
    return button


def print_config_summary(cfg):
    """Prints the active hardware version, pins, and power settings."""
    ir_cfg = cfg["ir"]
    pwr_cfg = cfg["power"]
    kp_cfg = cfg["keypad"]
    rgb_cfg = cfg["rgb"]

    print("\n" + "=" * 70)
    print("  UNIVERSAL IR REMOTE | {} ({})".format(cfg["profile_id"], cfg["name"]))
    print("=" * 70)
    print("  Board   : {}".format(cfg.get("board", "RP2040")))
    print("  IR TX   : GP{} ({} Hz, {}% duty)".format(
        ir_cfg["tx_pin"], ir_cfg["carrier_freq"], ir_cfg["duty_percent"]
    ))
    print("  IR RX   : GP{} (Vs Power: {})".format(
        ir_cfg["rx_pin"],
        "GP{}".format(ir_cfg["rx_pwr_pin"]) if ir_cfg["rx_pwr_pin"] is not None else "Always-On",
    ))
    latch_str = "GP{} (auto-cut {} ms)".format(
        pwr_cfg["latch_pin"], pwr_cfg["auto_cut_timeout_ms"]
    ) if pwr_cfg.get("latch_pin") is not None else "Disabled"
    print("  Power   : {}mAh | Latch: {} | Dormant: {}".format(
        pwr_cfg["battery_mah"], latch_str, pwr_cfg["dormant_enabled"]
    ))
    if kp_cfg.get("enabled"):
        print("  Keypad  : {}x{} ({} buttons) | Rows={} | Cols={}".format(
            len(kp_cfg["rows"]), len(kp_cfg["cols"]),
            sum(1 for r in kp_cfg["keymap"] for c in r if c),
            kp_cfg["rows"], kp_cfg["cols"],
        ))
    else:
        print("  Keypad  : Disabled in config.py (Serial CLI / Auto-Cut mode)")
    print("  RGB     : {}".format(
        "GP{} ({} LEDs)".format(rgb_cfg["pin"], rgb_cfg["num_leds"]) if rgb_cfg.get("enabled") else "Disabled"
    ))
    for warn in cfg.get("warnings", []):
        print("  [WARN]  : {}".format(warn))
    print("=" * 70)


def handle_keypad_matrix(cfg, ir, keypad, pwr, status):
    """Main interactive keypad remote loop driven by config.py."""
    kp_cfg = cfg["keypad"]
    remote_cfg = cfg["remote"]
    devices = list(remote_cfg.get("devices") or ["tv", "ac", "soundbar", "projector"])
    default_dev = remote_cfg.get("default_device", devices[0])
    dev_idx = devices.index(default_dev) if default_dev in devices else 0
    system_buttons = kp_cfg.get("system_buttons", {})
    aliases = kp_cfg.get("button_aliases", {})
    standby_ms = int(cfg["power"].get("standby_timeout_ms", 3000))

    print_config_summary(cfg)
    if status.rgb:
        status.rgb.set_mode(devices[dev_idx])
    status.blink(dev_idx + 1, 80)
    print(">>> Active Device: [{}] | Ready for keypad input...".format(devices[dev_idx].upper()))

    last_activity = time.ticks_ms()
    pwr.set_idle()

    try:
        while True:
            if time.ticks_diff(time.ticks_ms(), last_activity) > standby_ms:
                pwr.standby_until_wake(keypad)
                last_activity = time.ticks_ms()

            key = keypad.scan()
            if not key:
                pwr.sleep_ms(20)
                continue

            last_activity = time.ticks_ms()
            pwr.set_turbo()

            sys_role = system_buttons.get(key)
            if sys_role == "LEARN":
                active_dev = devices[dev_idx]
                print("\n[LEARN] Device: [{}] - Press target button...".format(active_dev.upper()))
                if status.rgb:
                    status.rgb.show_learn_step1()
                status.blink(2, 60)

                target_key = wait_for_key_press(keypad, pwr, timeout_ms=9000)
                if not target_key:
                    print("[-] Learn canceled (timeout).")
                    if status.rgb:
                        status.rgb.flash_error()
                    status.blink(1, 150)
                    continue

                if target_key in system_buttons:
                    print("[-] Rejected: Button [{}] is locked ({}).".format(target_key, system_buttons[target_key]))
                    if status.rgb:
                        status.rgb.flash_warning()
                    status.blink(4, 40)
                    continue

                storage_key = "btn_{}".format(target_key) if target_key.isdigit() else target_key
                print("[LEARN] Aim remote at RX (GP{}) for Button [{}]...".format(ir.rx_pin_num, target_key))
                if status.rgb:
                    status.rgb.show_learn_step2()
                status.set(True)
                ok = ir.learn(active_dev, storage_key)
                status.set(False)
                if ok:
                    if status.rgb:
                        status.rgb.flash_success()
                    status.blink(3, 60)
                else:
                    if status.rgb:
                        status.rgb.flash_error()
                    status.blink(2, 150)

            elif sys_role == "MODE":
                dev_idx = (dev_idx + 1) % len(devices)
                active_dev = devices[dev_idx]
                print("\n[MODE] Switched device -> [{}]".format(active_dev.upper()))
                if status.rgb:
                    status.rgb.set_mode(active_dev)
                status.blink(dev_idx + 1, 80)

            else:
                active_dev = devices[dev_idx]
                action = resolve_button_action(ir, active_dev, key, aliases)
                status.set(True)
                sent = ir.send(active_dev, action, repeat=1)
                status.set(False)
                if sent:
                    if status.rgb:
                        status.rgb.flash_tx()
                    status.blink(1, 35)
                else:
                    if status.rgb:
                        status.rgb.flash_error()
                    status.blink(2, 100)

            pwr.set_idle()
    except KeyboardInterrupt:
        print("\n[!] Returning to Serial CLI...")
        pwr.set_turbo()


def print_cli_banner(cfg):
    print("\n" + "=" * 65)
    print("  IR REMOTE CLI | Firmware: {}".format(cfg["profile_id"]))
    print("=" * 65)
    print("  learn <dev> <btn>       - Capture & store IR code")
    print("  send <dev> <btn>        - Transmit stored IR code")
    print("  repeat <dev> <btn> <n>  - Transmit IR code n times")
    print("  list                    - Show stored devices & buttons")
    print("  delete <dev> [btn]      - Delete button or device")
    print("  test-ir                 - Optical TX->RX loopback check")
    print("  battery                 - Measure VSYS / battery %")
    print("  config                  - Show active pinout & settings")
    print("  cutoff                  - Drop MOSFET latch_pin (cut power)")
    if cfg["keypad"].get("enabled"):
        print("  keypad                  - Start keypad remote loop")
    print("  help                    - Show commands")
    print("=" * 65)


def cli_loop(cfg, ir, keypad, pwr, status):
    aliases = cfg["keypad"].get("button_aliases", {})
    system_buttons = cfg["keypad"].get("system_buttons", {})
    print_cli_banner(cfg)

    while True:
        try:
            line = input("\nIR-Remote({})> ".format(cfg["profile_id"])).strip()
        except (KeyboardInterrupt, EOFError):
            print("\nExiting.")
            break

        if not line:
            continue

        parts = line.split()
        cmd = parts[0].lower()

        if cmd == "help":
            print_cli_banner(cfg)

        elif cmd == "config":
            print_config_summary(cfg)

        elif cmd == "battery":
            v, pct, msg = pwr.read_battery()
            if v is None:
                print("[Battery] Status: {}".format(msg))
            else:
                print("[Battery] {:.2f}V | {}% ({}mAh) | {}".format(v, pct, pwr.battery_mah, msg))

        elif cmd == "cutoff":
            if pwr.latch_pin is None:
                print("[-] No latch_pin configured in '{}'.".format(cfg["profile_id"]))
            else:
                print("[*] Dropping latch_pin (GP{}) -> cutting VSYS...".format(pwr.latch_pin_num))
                time.sleep_ms(100)
                pwr.cut_power()

        elif cmd == "learn":
            if len(parts) < 3:
                print("Usage: learn <device> <button>")
                continue
            device, button = parts[1], parts[2].lower()
            if button in system_buttons or button in ("learn", "mode"):
                print("[-] '{}' is a fixed system button.".format(button))
                continue
            storage_key = "btn_{}".format(button) if button.isdigit() else button
            status.set(True)
            ok = ir.learn(device, storage_key)
            status.set(False)
            status.blink(3 if ok else 2, 60 if ok else 150)

        elif cmd == "send":
            if len(parts) < 3:
                print("Usage: send <device> <button>")
                continue
            action = resolve_button_action(ir, parts[1], parts[2].lower(), aliases)
            status.set(True)
            ir.send(parts[1], action, repeat=1)
            status.set(False)

        elif cmd == "repeat":
            if len(parts) < 4:
                print("Usage: repeat <device> <button> <count>")
                continue
            try:
                count = int(parts[3])
            except ValueError:
                print("[-] Count must be an integer.")
                continue
            action = resolve_button_action(ir, parts[1], parts[2].lower(), aliases)
            status.set(True)
            ir.send(parts[1], action, repeat=count)
            status.set(False)

        elif cmd == "test-ir":
            print("[*] Loopback test: TX GP{} -> RX GP{}...".format(ir.tx_pin_num, ir.rx_pin_num))
            detected = 0
            ir._enable_rx()
            pwm = ir._enable_tx_pwm()
            try:
                for i in range(5):
                    if pwm:
                        pwm.duty_u16(ir.duty_on)
                    status.set(True)
                    time.sleep_ms(8)
                    rx_val = ir.rx_pin.value() if ir.rx_pin else 1
                    if pwm:
                        pwm.duty_u16(0)
                    status.set(False)
                    time.sleep_ms(35)
                    if rx_val == 0:
                        detected += 1
                        print("  Pulse #{}: [PASS]".format(i + 1))
                    else:
                        print("  Pulse #{}: [SENT]".format(i + 1))
            finally:
                ir._disable_tx_pwm()
                ir._disable_rx()
            print("[*] Result: {}/5 pulses detected.".format(detected))

        elif cmd == "list":
            codes = ir.list_codes()
            if not codes:
                print("[-] No IR codes stored yet.")
            else:
                for dev, btns in codes.items():
                    print("  [{}]: {}".format(dev, ", ".join(sorted(btns))))

        elif cmd == "delete":
            if len(parts) < 2:
                print("Usage: delete <device> [button]")
                continue
            btn = parts[2] if len(parts) >= 3 else None
            ok = ir.delete_code(parts[1], btn)
            print("[+] Deleted." if ok else "[-] Not found.")

        elif cmd == "keypad":
            if not keypad.enabled:
                print("[-] Keypad is disabled in '{}'.".format(cfg["profile_id"]))
            else:
                handle_keypad_matrix(cfg, ir, keypad, pwr, status)

        else:
            print("[-] Unknown command '{}'. Type 'help'.".format(cmd))


def main():
    cfg = load_config()
    pwr = PowerManager(cfg["power"])
    pwr.disable_wifi()
    pwr.set_turbo()

    rgb = RGBIndicator.from_config(cfg)
    status = StatusIndicator(cfg["remote"].get("status_led_enabled", True), rgb)
    status.blink(3, 40)

    ir = UniversalIR.from_config(cfg)
    keypad = KeypadMatrix.from_config(cfg)
    print_config_summary(cfg)

    mode = cfg["remote"].get("auto_start_mode", "auto")
    if mode == "keypad" or (mode == "auto" and keypad.enabled):
        handle_keypad_matrix(cfg, ir, keypad, pwr, status)
    else:
        if not pwr.is_usb_connected() and pwr.latch_pin is not None and pwr.auto_cut_timeout_ms > 0:
            print("[Power] Battery boot without keypad: auto-cutoff in {} ms...".format(pwr.auto_cut_timeout_ms))
            pwr.sleep_ms(pwr.auto_cut_timeout_ms)
            pwr.cut_power()
            time.sleep_ms(150)
        cli_loop(cfg, ir, keypad, pwr, status)


if __name__ == "__main__":
    main()
