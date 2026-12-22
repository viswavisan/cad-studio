"""
ir.py - Pure Hardware Infrared Receiver & Transmitter Driver (RP2040)
Captures and transmits raw microsecond pulse arrays with zero database dependency.
"""

try:
    import machine
except ImportError:
    machine = None
import gc
import time


class UniversalIR:
    """Universal Infrared Receiver & Transmitter (raw pulse capture & send)."""

    def __init__(self, rx_pin=18, tx_pin=22, rx_pwr_pin=None,
                 carrier_freq=38000, duty_percent=33,
                 learn_timeout_ms=7000, end_packet_timeout_us=40000,
                 max_pulses=1000, repeat_delay_ms=45):
        self.rx_pin_num = rx_pin
        self.tx_pin_num = tx_pin
        self.rx_pwr_pin_num = rx_pwr_pin
        self.carrier_freq = int(carrier_freq)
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
        if machine is None or self.rx_pwr_pin is None:
            return
        self.rx_pwr_pin.value(1)
        self.rx_pin = machine.Pin(self.rx_pin_num, machine.Pin.IN, machine.Pin.PULL_UP)
        time.sleep_ms(5)

    def _disable_rx(self):
        if machine is None or self.rx_pwr_pin is None:
            return
        self.rx_pin = machine.Pin(self.rx_pin_num, machine.Pin.IN)
        self.rx_pwr_pin.value(0)

    def capture(self, timeout_ms=None):
        """Capture and return raw microsecond pulse list, or None on timeout/noise."""
        timeout_ms = self.learn_timeout_ms if timeout_ms is None else timeout_ms
        self._enable_rx()
        try:
            rx = self.rx_pin
            if rx is None:
                return None

            pulses = []
            gc.collect()
            start_wait = time.ticks_ms()
            while rx.value() == 1:
                if time.ticks_diff(time.ticks_ms(), start_wait) > timeout_ms:
                    return None

            current_state = 0
            last_tick = time.ticks_us()
            while len(pulses) < self.max_pulses:
                while rx.value() == current_state:
                    now = time.ticks_us()
                    if current_state == 1 and time.ticks_diff(now, last_tick) > self.end_packet_timeout_us:
                        return pulses if len(pulses) >= 4 else None
                now = time.ticks_us()
                pulses.append(time.ticks_diff(now, last_tick))
                last_tick = now
                current_state = 1 if current_state == 0 else 0

            return pulses if len(pulses) >= 4 else None
        finally:
            self._disable_rx()

    def transmit_raw(self, pulses):
        """Transmit raw microsecond pulse durations via 38kHz PWM."""
        if not pulses or len(pulses) < 2 or machine is None:
            return False
        pwm = self._enable_tx_pwm()
        if pwm is None:
            return False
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
            return True
        finally:
            self._disable_tx_pwm()

    def send(self, pulses, repeat=1):
        """Transmit pulse array `repeat` times."""
        if not pulses:
            return False
        for i in range(repeat):
            if not self.transmit_raw(pulses):
                return False
            if i < repeat - 1:
                time.sleep_ms(self.repeat_delay_ms)
        return True
