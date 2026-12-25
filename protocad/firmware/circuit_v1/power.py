"""
power.py - RP2040 Hardware Power Latch Cutoff, RGB LED, Wi-Fi Shutdown & Battery ADC
Tailored for circuit_v1 (AO3401A P-MOSFET + 1N5819W Schottky + Q_LATCH_2_2 on GP16).
"""

import time

try:
    import machine
except ImportError:
    machine = None

_USB_SIE_STATUS = 0x50110050
_USB_SIE_CONNECTED_BIT = 1 << 16

_power_hold_pin = None
_rgb_pins = None
_rgb_common_anode = False
_wifi_powered_down = False
status_led = None


def is_pico_w():
    """Return True if running on a Raspberry Pi Pico W."""
    try:
        import os
        return "Pico W" in getattr(os.uname(), "machine", "")
    except Exception:
        return False


def is_usb_connected():
    """Return True when a USB host / VBUS connection is active."""
    if machine is None:
        return False
    try:
        if hasattr(machine, "mem32") and (machine.mem32[_USB_SIE_STATUS] & _USB_SIE_CONNECTED_BIT):
            return True
    except Exception:
        pass
    if not is_pico_w():
        try:
            return machine.Pin(24, machine.Pin.IN).value() == 1
        except Exception:
            pass
    return False


def hold_power_on(hold_gpio):
    """Latch the AO3401A cutoff circuit ON immediately at boot (call ASAP)."""
    global _power_hold_pin
    if machine is None:
        _power_hold_pin = None
        return None
    _power_hold_pin = machine.Pin(int(hold_gpio), machine.Pin.OUT, value=1)
    return _power_hold_pin


def cut_power(hold_gpio=None):
    """Release Q_LATCH_2_2 so R4_2_2 (100k) pulls AO3401A Gate HIGH (< 1 uA cutoff)."""
    global _power_hold_pin
    if machine is None:
        return
    if _power_hold_pin is None and hold_gpio is not None:
        _power_hold_pin = machine.Pin(int(hold_gpio), machine.Pin.OUT, value=0)
    elif _power_hold_pin is not None:
        _power_hold_pin.value(0)


def init_rgb(r_pin, g_pin, b_pin, common_anode=False):
    """Initialize 4-pin RGB LED on direct RP2040 GPIOs (works with CYW43 fully OFF)."""
    global _rgb_pins, _rgb_common_anode
    _rgb_common_anode = bool(common_anode)
    if machine is None:
        _rgb_pins = None
        return None
    off_val = 1 if _rgb_common_anode else 0
    _rgb_pins = (
        machine.Pin(int(r_pin), machine.Pin.OUT, value=off_val),
        machine.Pin(int(g_pin), machine.Pin.OUT, value=off_val),
        machine.Pin(int(b_pin), machine.Pin.OUT, value=off_val),
    )
    return _rgb_pins


def init_led():
    """Fallback onboard LED initializer ('LED' on Pico W, GP25 on standard Pico)."""
    global status_led
    if machine is None:
        status_led = None
        return None
    try:
        status_led = machine.Pin("LED", machine.Pin.OUT)
    except Exception:
        try:
            status_led = machine.Pin(25, machine.Pin.OUT)
        except Exception:
            status_led = None
    return status_led


def set_rgb(r=0, g=0, b=0):
    """Set RGB LED channels (0/1). Falls back to status_led if RGB is not initialized."""
    if _rgb_pins is not None:
        for pin, level in zip(_rgb_pins, (r, g, b)):
            on = 1 if level else 0
            pin.value((1 - on) if _rgb_common_anode else on)
        return
    if status_led:
        status_led.value(1 if (r or g or b) else 0)


def rgb_blink(color=(0, 0, 1), times=1, delay_ms=50):
    """Blink the RGB LED with color=(r, g, b)."""
    r, g, b = color
    for _ in range(times):
        set_rgb(r, g, b)
        time.sleep_ms(delay_ms)
        set_rgb(0, 0, 0)
        time.sleep_ms(delay_ms)


def led_off():
    """Turn status RGB / onboard LED OFF."""
    set_rgb(0, 0, 0)


def set_cpu_freq(hz=125_000_000):
    """Scale RP2040 CPU frequency with safe fallbacks."""
    if machine is None or not hasattr(machine, "freq"):
        return
    for target in (int(hz), 24_000_000, 48_000_000):
        try:
            machine.freq(target)
            return
        except Exception:
            pass


def wifi_off(hard_power_down=True):
    """Shut down CYW43439 Wi-Fi radio once on Pico W (safe no-op on standard Pico)."""
    global status_led, _wifi_powered_down
    if hard_power_down and _wifi_powered_down:
        if is_pico_w():
            status_led = None
        return
    try:
        import network
        for if_mode in (network.STA_IF, network.AP_IF):
            wlan = network.WLAN(if_mode)
            try:
                if hasattr(wlan, "disconnect"):
                    wlan.disconnect()
            except Exception:
                pass
            try:
                if wlan.active():
                    wlan.active(False)
            except Exception:
                pass
        if hard_power_down:
            sta = network.WLAN(network.STA_IF)
            if hasattr(sta, "deinit"):
                try:
                    sta.deinit()
                    _wifi_powered_down = True
                except Exception:
                    pass
    except Exception:
        pass

    if hard_power_down and is_pico_w():
        status_led = None


def confirm_battery_mode(samples=10, interval_ms=50):
    """Return True only if USB stays disconnected across multiple samples."""
    for i in range(int(samples)):
        if is_usb_connected():
            return False
        if machine is not None and i < samples - 1:
            time.sleep_ms(interval_ms)
    return True


def poll_sleep_ms(ms=50):
    """Safe idle delay between keypad scans."""
    time.sleep_ms(int(ms))


_LIION_CURVE = (
    (4.20, 100),
    (4.05, 90),
    (3.95, 75),
    (3.85, 60),
    (3.78, 45),
    (3.70, 30),
    (3.58, 15),
    (3.40, 5),
    (3.20, 0),
)


def _voltage_to_pct(voltage):
    """Interpolate 1S Li-ion/Li-Po cell voltage (3.20V-4.20V) to 0-100%."""
    if voltage >= _LIION_CURVE[0][0]:
        return 100
    if voltage <= _LIION_CURVE[-1][0]:
        return 0
    for i in range(len(_LIION_CURVE) - 1):
        v_hi, p_hi = _LIION_CURVE[i]
        v_lo, p_lo = _LIION_CURVE[i + 1]
        if voltage >= v_lo:
            ratio = (voltage - v_lo) / (v_hi - v_lo)
            return int(p_lo + ratio * (p_hi - p_lo))
    return 0


def read_battery(adc_pin=29, samples=8):
    """Read VSYS via internal 1/3 ADC divider (GP29) -> (voltage_v, pct, status).

    Note: On Pico W with CYW43 de-initialized, GP29 shares its divider FET with
    WL_CS (GP25). Verify printed voltage once over Thonny.
    """
    if machine is None or not hasattr(machine, "ADC"):
        return (None, None, "SIMULATED")
    try:
        adc = machine.ADC(int(adc_pin))
        adc.read_u16()  # discard first sample after mux switch
        total = 0
        count = max(1, int(samples))
        for _ in range(count):
            total += adc.read_u16()

        voltage = round((total / count) * (3.3 / 65535.0) * 3.0, 2)
        if is_usb_connected() or voltage > 4.28:
            return (voltage, 100, "USB")

        pct = _voltage_to_pct(voltage)
        status = "OK" if pct >= 30 else ("LOW" if pct > 15 else "CRITICAL")
        return (voltage, pct, status)
    except Exception as exc:
        return (None, None, "ERROR: {}".format(exc))
