"""
universal_ir.py - Universal IR Remote Engine for Raspberry Pi Pico (RP2040)
Captures, stores, and transmits raw infrared pulse timings for universal protocol compatibility.
All GPIO pins and timing parameters are configurable via config.py / UniversalIR.from_config().
"""

try:
    import machine
except ImportError:
    machine = None
import time
import json
import gc


class UniversalIR:
    """Universal Infrared Receiver, Transmitter, and Code Database."""

    def __init__(self, rx_pin=22, tx_pin=20, carrier_freq=38000, duty_percent=33,
                 storage_file="ir_codes.json", rx_pwr_pin=21,
                 learn_timeout_ms=7000, end_packet_timeout_us=40000,
                 max_pulses=1000, repeat_delay_ms=45):
        self.rx_pin_num = rx_pin
        self.tx_pin_num = tx_pin
        self.rx_pwr_pin_num = rx_pwr_pin
        self.carrier_freq = int(carrier_freq)
        self.storage_file = storage_file
        self.learn_timeout_ms = int(learn_timeout_ms)
        self.end_packet_timeout_us = int(end_packet_timeout_us)
        self.max_pulses = int(max_pulses)
        self.repeat_delay_ms = int(repeat_delay_ms)

        self.duty_on = int(65535 * (duty_percent / 100.0))
        self.duty_off = 0

        self.rx_pin = None
        self.rx_pwr_pin = None
        self.tx_pwm = None
        self.tx_pin_out = None

        if machine is not None:
            self.tx_pin_out = machine.Pin(self.tx_pin_num, machine.Pin.OUT, value=0)
            if self.rx_pwr_pin_num is not None:
                self.rx_pwr_pin = machine.Pin(self.rx_pwr_pin_num, machine.Pin.OUT, value=0)
                self.rx_pin = machine.Pin(self.rx_pin_num, machine.Pin.IN)
            else:
                self.rx_pin = machine.Pin(self.rx_pin_num, machine.Pin.IN, machine.Pin.PULL_UP)

        self.database = {}
        self.load_database()

    @classmethod
    def from_config(cls, cfg):
        """Constructs UniversalIR from a loaded config dictionary."""
        ir = cfg.get("ir", {})
        return cls(
            rx_pin=ir.get("rx_pin", 22),
            tx_pin=ir.get("tx_pin", 20),
            carrier_freq=ir.get("carrier_freq", 38000),
            duty_percent=ir.get("duty_percent", 33),
            storage_file=ir.get("storage_file", "ir_codes.json"),
            rx_pwr_pin=ir.get("rx_pwr_pin", None),
            learn_timeout_ms=ir.get("learn_timeout_ms", 7000),
            end_packet_timeout_us=ir.get("end_packet_timeout_us", 40000),
            max_pulses=ir.get("max_pulses", 1000),
            repeat_delay_ms=ir.get("repeat_delay_ms", 45),
        )

    def _enable_tx_pwm(self):
        if machine is None:
            return None
        self.tx_pwm = machine.PWM(machine.Pin(self.tx_pin_num))
        self.tx_pwm.freq(self.carrier_freq)
        self.tx_pwm.duty_u16(self.duty_off)
        return self.tx_pwm

    def _disable_tx_pwm(self):
        if self.tx_pwm is not None:
            try:
                self.tx_pwm.duty_u16(0)
                self.tx_pwm.deinit()
            except Exception:
                pass
            self.tx_pwm = None
        if machine is not None:
            self.tx_pin_out = machine.Pin(self.tx_pin_num, machine.Pin.OUT, value=0)

    def _enable_rx(self):
        if machine is None:
            return
        if self.rx_pwr_pin is not None:
            self.rx_pwr_pin.value(1)
            self.rx_pin = machine.Pin(self.rx_pin_num, machine.Pin.IN, machine.Pin.PULL_UP)
            time.sleep_ms(5)

    def _disable_rx(self):
        if machine is None:
            return
        if self.rx_pwr_pin is not None:
            self.rx_pin = machine.Pin(self.rx_pin_num, machine.Pin.IN)
            self.rx_pwr_pin.value(0)

    def load_database(self):
        try:
            with open(self.storage_file, "r") as f:
                self.database = json.load(f)
            print("[Storage] Loaded {} device(s) from '{}'.".format(len(self.database), self.storage_file))
        except (OSError, ValueError):
            print("[Storage] Initializing new database at '{}'.".format(self.storage_file))
            self.database = {}
            self.save_database()

    def save_database(self):
        try:
            with open(self.storage_file, "w") as f:
                json.dump(self.database, f)
            print("[Storage] Saved database to '{}'.".format(self.storage_file))
            return True
        except Exception as exc:
            print("[Storage Error] Failed to save database: {}".format(exc))
            return False

    def save_code(self, device, button, pulses):
        device = device.strip().lower()
        button = button.strip().lower()
        if device not in self.database:
            self.database[device] = {}
        self.database[device][button] = pulses
        return self.save_database()

    def get_code(self, device, button):
        return self.database.get(device.strip().lower(), {}).get(button.strip().lower(), None)

    def delete_code(self, device, button=None):
        device = device.strip().lower()
        if device not in self.database:
            return False
        if button is None:
            del self.database[device]
            self.save_database()
            return True
        button = button.strip().lower()
        if button in self.database[device]:
            del self.database[device][button]
            if not self.database[device]:
                del self.database[device]
            self.save_database()
            return True
        return False

    def list_codes(self):
        return {dev: list(btns.keys()) for dev, btns in self.database.items()}

    def capture_raw(self, timeout_ms=None, end_packet_timeout_us=None, max_pulses=None):
        timeout_ms = self.learn_timeout_ms if timeout_ms is None else timeout_ms
        end_packet_timeout_us = self.end_packet_timeout_us if end_packet_timeout_us is None else end_packet_timeout_us
        max_pulses = self.max_pulses if max_pulses is None else max_pulses

        self._enable_rx()
        try:
            rx = self.rx_pin
            if rx is None:
                print("[-] Capture skipped: hardware RX pin not initialized.")
                return None

            pulses = []
            gc.collect()
            print("[*] Point remote at receiver (GP{}) and press the button...".format(self.rx_pin_num))

            start_wait = time.ticks_ms()
            while rx.value() == 1:
                if time.ticks_diff(time.ticks_ms(), start_wait) > timeout_ms:
                    print("[-] Timeout: No IR signal detected.")
                    return None

            current_state = 0
            last_tick = time.ticks_us()

            while len(pulses) < max_pulses:
                while rx.value() == current_state:
                    now = time.ticks_us()
                    elapsed = time.ticks_diff(now, last_tick)
                    if current_state == 1 and elapsed > end_packet_timeout_us:
                        return pulses

                now = time.ticks_us()
                duration = time.ticks_diff(now, last_tick)
                last_tick = now
                current_state = 1 if current_state == 0 else 0
                pulses.append(duration)

            return pulses
        finally:
            self._disable_rx()

    def learn(self, device, button, timeout_ms=None):
        pulses = self.capture_raw(timeout_ms=timeout_ms)
        if not pulses:
            return False
        if len(pulses) < 4:
            print("[-] Signal too short ({} transitions). Ignored as noise.".format(len(pulses)))
            return False

        print("[+] Captured {} pulse edges (mark0={}us, space0={}us).".format(len(pulses), pulses[0], pulses[1]))
        success = self.save_code(device, button, pulses)
        if success:
            print("[+] Stored under Device: '{}', Button: '{}'".format(device, button))
        return success

    def transmit_raw(self, pulses):
        if not pulses or len(pulses) < 2:
            print("[-] Invalid pulse data to transmit.")
            return
        if machine is None:
            print("[-] Transmit skipped: hardware PWM pin not initialized.")
            return

        pwm = self._enable_tx_pwm()
        if pwm is None:
            print("[-] Transmit skipped: hardware PWM pin not initialized.")
            return

        duty_on = self.duty_on
        duty_off = self.duty_off
        duty_u16 = pwm.duty_u16
        sleep_us = getattr(time, "sleep_us", lambda us: time.sleep(us / 1e6))

        gc.collect()
        try:
            is_mark = True
            for duration in pulses:
                duty_u16(duty_on if is_mark else duty_off)
                sleep_us(duration)
                is_mark = not is_mark
        finally:
            self._disable_tx_pwm()

    def send(self, device, button, repeat=1, delay_between_repeats_ms=None):
        delay_ms = self.repeat_delay_ms if delay_between_repeats_ms is None else delay_between_repeats_ms
        pulses = self.get_code(device, button)
        if not pulses:
            print("[-] Command '{}' for device '{}' not found in database.".format(button, device))
            return False

        print("[>] Sending '{}.{}' ({} pulses, {}x)...".format(device, button, len(pulses), repeat))
        for i in range(repeat):
            self.transmit_raw(pulses)
            if i < repeat - 1:
                time.sleep_ms(delay_ms)

        print("[+] Sent successfully.")
        return True
