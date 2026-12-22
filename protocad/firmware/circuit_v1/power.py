"""
power.py - Configurable Power Management, MOSFET Cutoff Latch & Sleep Engine
Supports:
  - External P-MOSFET + NPN soft-latch auto-cutoff (`latch_pin`, `auto_cut_timeout_ms`)
  - RP2040 hardware DORMANT sleep fallback (`lowpower.py`)
  - Dynamic CPU frequency scaling (`freq_turbo_hz` / `freq_idle_hz`)
  - CYW43439 Wi-Fi shutdown on Pico W
  - Battery voltage monitoring via VSYS/3 ADC (`vsys_adc_pin`)
"""

import time

try:
    import machine
except ImportError:
    machine = None

try:
    import lowpower
except ImportError:
    lowpower = None


def is_pico_w():
    """Return True if running on a Raspberry Pi Pico W."""
    try:
        import os
        return "Pico W" in getattr(os.uname(), "machine", "")
    except Exception:
        return False


class PowerManager:
    """Manages MOSFET latch, Wi-Fi shutdown, CPU clocks, ADC battery monitor, and standby sleep."""

    def __init__(self, power_cfg):
        self.cfg = power_cfg or {}
        self.latch_pin_num = self.cfg.get("latch_pin", None)
        self.latch_active_high = bool(self.cfg.get("latch_active_high", True))
        self.auto_cut_timeout_ms = int(self.cfg.get("auto_cut_timeout_ms", 0) or 0)
        self.standby_timeout_ms = int(self.cfg.get("standby_timeout_ms", 3000) or 3000)
        self.dormant_enabled = bool(self.cfg.get("dormant_enabled", True))
        self.freq_turbo_hz = int(self.cfg.get("freq_turbo_hz", 125000000))
        self.freq_idle_hz = int(self.cfg.get("freq_idle_hz", 24000000))
        self.battery_mah = int(self.cfg.get("battery_mah", 500))
        self.vsys_adc_pin = self.cfg.get("vsys_adc_pin", 29)
        self.v_min = float(self.cfg.get("v_min", 3.2))
        self.v_max = float(self.cfg.get("v_max", 4.2))
        self.disable_wifi_flag = bool(self.cfg.get("disable_wifi", True))

        self.latch_pin = None
        self.latch_on()

    def _latch_level(self, active):
        return (1 if active else 0) if self.latch_active_high else (0 if active else 1)

    def latch_on(self):
        """Engage external MOSFET power latch immediately at boot."""
        if machine is None or self.latch_pin_num is None:
            return False
        try:
            self.latch_pin = machine.Pin(
                int(self.latch_pin_num),
                machine.Pin.OUT,
                value=self._latch_level(True),
            )
            return True
        except Exception:
            self.latch_pin = None
            return False

    def cut_power(self):
        """Release external MOSFET power latch (VSYS drops to 0V on battery)."""
        if self.latch_pin is None:
            return False
        try:
            self.latch_pin.value(self._latch_level(False))
            return True
        except Exception:
            return False

    def disable_wifi(self):
        """Shut down CYW43 Wi-Fi radio on Pico W to avoid parasitic idle draw."""
        if not self.disable_wifi_flag:
            return
        try:
            import network
            for if_mode in (network.STA_IF, network.AP_IF):
                wlan = network.WLAN(if_mode)
                try:
                    if wlan.active():
                        wlan.active(False)
                except Exception:
                    pass
                if hasattr(wlan, "deinit"):
                    try:
                        wlan.deinit()
                    except Exception:
                        pass
        except Exception:
            pass

        try:
            if machine is not None and is_pico_w():
                machine.Pin(23, machine.Pin.OUT, value=0)
        except Exception:
            pass

    def set_cpu_freq(self, hz):
        """Scale RP2040 CPU frequency safely."""
        if machine is not None and hasattr(machine, "freq"):
            try:
                machine.freq(int(hz))
            except Exception:
                try:
                    machine.freq(48000000)
                except Exception:
                    pass

    def set_turbo(self):
        self.set_cpu_freq(self.freq_turbo_hz)

    def set_idle(self):
        self.set_cpu_freq(self.freq_idle_hz)

    def is_usb_connected(self):
        """Detect active USB host connection."""
        if lowpower is not None:
            try:
                return bool(lowpower.is_usb_connected(is_pico_w=is_pico_w()))
            except Exception:
                pass
        return False

    def sleep_ms(self, ms):
        """Low-power sleep using hardware lightsleep when available."""
        if machine is not None and hasattr(machine, "lightsleep"):
            try:
                machine.lightsleep(ms)
                return
            except Exception:
                pass
        time.sleep_ms(ms)

    def read_battery(self):
        """
        Measure VSYS via RP2040 internal ADC3 (VSYS / 3).
        Returns (voltage_v, percentage, status_text) or (None, None, reason).
        """
        if machine is None or self.vsys_adc_pin is None:
            return (None, None, "SIMULATED")
        try:
            adc = machine.ADC(int(self.vsys_adc_pin))
            raw = adc.read_u16()
            voltage = raw * 3.3 / 65535.0 * 3.0
            span = max(0.1, self.v_max - self.v_min)
            pct = max(0, min(100, int((voltage - self.v_min) / span * 100)))
            if voltage > self.v_max + 0.05:
                status = "CHARGING / USB"
            elif voltage >= 3.70:
                status = "HEALTHY"
            elif voltage >= 3.30:
                status = "LOW BATTERY"
            else:
                status = "CRITICAL"
            return (voltage, pct, status)
        except Exception as exc:
            return (None, None, "ERROR: {}".format(exc))

    def _lightsleep_until_key(self, keypad, max_wait_ms=None):
        """Wait in lightsleep with falling-edge IRQ wake on keypad columns."""
        self.set_idle()
        wake_state = [False]
        irq_type = getattr(machine.Pin, "IRQ_FALLING", 2)
        wait_start = time.ticks_ms()

        def _wake_handler(_pin):
            wake_state[0] = True

        for col in keypad.cols:
            try:
                col.irq(trigger=irq_type, handler=_wake_handler)
            except Exception:
                pass

        try:
            while not wake_state[0]:
                if any(col.value() == 0 for col in keypad.cols):
                    return True
                chunk = 5000
                if max_wait_ms is not None:
                    elapsed = time.ticks_diff(time.ticks_ms(), wait_start)
                    remaining = max_wait_ms - elapsed
                    if remaining <= 0:
                        return False
                    chunk = min(1000, remaining)
                try:
                    machine.lightsleep(chunk)
                except Exception:
                    time.sleep_ms(min(100, chunk))
                    if any(col.value() == 0 for col in keypad.cols):
                        return True
            return True
        finally:
            for col in keypad.cols:
                try:
                    col.irq(handler=None)
                except Exception:
                    pass

    def standby_until_wake(self, keypad=None):
        """
        Enter configured power-saving standby:
          1. If keypad is active, drive all rows LOW to detect any keypress.
          2. On battery with `latch_pin` & `auto_cut_timeout_ms > 0`, wait remaining
             window then drop `latch_pin` to cut VSYS completely (0 uA).
          3. Otherwise enter RP2040 DORMANT mode on battery (if enabled), or lightsleep.
        """
        if machine is None:
            time.sleep_ms(100)
            return

        has_keypad = bool(keypad and getattr(keypad, "enabled", False) and keypad.rows and keypad.cols)
        if not has_keypad:
            if not self.is_usb_connected() and self.latch_pin is not None and self.auto_cut_timeout_ms > 0:
                self.sleep_ms(self.auto_cut_timeout_ms)
                self.cut_power()
                time.sleep_ms(150)
                self.latch_on()
            else:
                self.sleep_ms(200)
            return

        for r in keypad.rows:
            r.value(0)

        try:
            if any(c.value() == 0 for c in keypad.cols):
                return

            on_usb = self.is_usb_connected()
            if not on_usb and self.latch_pin is not None and self.auto_cut_timeout_ms > 0:
                wait_ms = max(0, self.auto_cut_timeout_ms - self.standby_timeout_ms)
                if self._lightsleep_until_key(keypad, max_wait_ms=wait_ms):
                    return
                self.cut_power()
                time.sleep_ms(150)
                if any(c.value() == 0 for c in keypad.cols):
                    self.latch_on()
                    return

            if self.dormant_enabled and lowpower is not None and hasattr(machine, "mem32") and not on_usb:
                try:
                    lowpower.dormant_until_pins(keypad.col_pin_nums, edge=False, high=False)
                    self.latch_on()
                    return
                except Exception as exc:
                    print("[Power] Dormant fallback ({})".format(exc))

            self._lightsleep_until_key(keypad)
            self.latch_on()
        finally:
            for r in keypad.rows:
                r.value(1)
            self.set_turbo()
