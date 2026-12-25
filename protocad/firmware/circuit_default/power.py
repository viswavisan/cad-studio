"""
power.py - RP2040 Power Management, Wi-Fi Control, Onboard LED & DORMANT Sleep
"""

import time

try:
    import machine
except ImportError:
    machine = None

# RP2040 Hardware Register Addresses (RP2040 Datasheet)
_IO_BANK0_BASE = 0x40014000
_IO_BANK0_INTR0 = 0x0F0
_IO_BANK0_DORMANT_WAKE_INTE0 = 0x160

_LEVEL_LOW = 0x01

_CLOCKS_BASE = 0x40008000
_CLK_REF_CTRL = 0x30
_CLK_REF_SELECTED = 0x38
_CLK_SYS_CTRL = 0x3C
_CLK_SYS_SELECTED = 0x44
_CLK_PERI_CTRL = 0x48
_CLK_USB_CTRL = 0x54
_CLK_ADC_CTRL = 0x60
_CLK_RTC_CTRL = 0x6C

_XOSC_BASE = 0x40024000
_XOSC_STATUS = 0x04
_XOSC_DORMANT = 0x08
_XOSC_DORMANT_MAGIC = 0x636F6D61
_XOSC_STATUS_STABLE_BIT = 0x80000000

_PLL_SYS_BASE = 0x40028000
_PLL_USB_BASE = 0x4002C000
_PLL_PWR = 0x04
_PLL_CS = 0x00
_PLL_CS_LOCK_BIT = 0x80000000
_PLL_PWR_OFF = 0x2D

_ROSC_BASE = 0x40060000
_ROSC_CTRL = 0x00
_ROSC_DISABLE = 0xD1EAA0
_ROSC_ENABLE = 0xFFFAA0

_ADC_CS = 0x4004C000
_USB_SIE_STATUS = 0x50110050
_USB_SIE_CONNECTED_BIT = 1 << 16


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


# Status LED indicator: external RGB LED (RP2040 GPIOs, works with CYW43 fully OFF)
# or fallback to onboard status_led ('LED' on Pico W, GP25 on standard Pico).
status_led = None
_rgb_pins = None
_rgb_common_anode = False


def init_rgb(r_pin, g_pin, b_pin, common_anode=False):
    """Initialize 3-pin RGB LED on direct RP2040 GPIOs (stays working with Wi-Fi deinit)."""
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
    """Initialize onboard LED pin ('LED' on Pico W, fallback GP25 on standard Pico)."""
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


init_led()


def _set_led(val):
    """Drive the shared status indicator (RGB white/off if configured, else status_led)."""
    if _rgb_pins is not None:
        set_rgb(1, 1, 1) if val else set_rgb(0, 0, 0)
        return
    if status_led:
        status_led.value(1 if val else 0)


def set_rgb(r=0, g=0, b=0):
    """Set RGB LED channels (0/1). Falls back to status_led when RGB is not configured."""
    if _rgb_pins is not None:
        for pin, level in zip(_rgb_pins, (r, g, b)):
            on = 1 if level else 0
            pin.value((1 - on) if _rgb_common_anode else on)
        return
    if status_led:
        status_led.value(1 if (r or g or b) else 0)


def rgb_blink(color=(0, 0, 1), times=1, delay_ms=50):
    """Blink the RGB LED with color=(r,g,b) (falls back to status_led)."""
    r, g, b = color
    for _ in range(times):
        set_rgb(r, g, b)
        time.sleep_ms(delay_ms)
        set_rgb(0, 0, 0)
        time.sleep_ms(delay_ms)


def led_on():
    """Turn status LED ON."""
    _set_led(1)


def led_off():
    """Turn status LED OFF."""
    _set_led(0)


def led_blink(times=1, delay_ms=50):
    """Blink the status LED to provide crisp tactile feedback."""
    rgb_blink((1, 1, 1), times=times, delay_ms=delay_ms)


_wifi_powered_down = False


def wifi_on():
    """Power on and activate CYW43439 Wi-Fi (STA_IF) on Pico W."""
    global _wifi_powered_down
    try:
        import network
        wlan = network.WLAN(network.STA_IF)
        if not wlan.active():
            wlan.active(True)
        _wifi_powered_down = False
    except Exception:
        pass


def wifi_off(hard_power_down=False):
    """Shut down CYW43439 Wi-Fi radio on Pico W (let MicroPython handle WL_ON cleanly)."""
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


def cyw43_wake():
    """Re-initialize CYW43 driver via WLAN API after deinit() so onboard LED works cleanly."""
    global _wifi_powered_down
    try:
        import network
        wlan = network.WLAN(network.STA_IF)
        wlan.active(True)
        time.sleep_ms(50)
        wlan.active(False)
        _wifi_powered_down = False
    except Exception as exc:
        print("[CYW43] wake error: {}".format(exc))
    return init_led()


def set_cpu_freq(hz=12_000_000):
    """Scale RP2040 CPU frequency with safe fallbacks."""
    if machine is None or not hasattr(machine, "freq"):
        return
    for target in (int(hz), 24_000_000, 48_000_000):
        try:
            machine.freq(target)
            return
        except Exception:
            pass


def turn_off_unused_peripherals(keep_usb=True):
    """Disable unused internal clocks/peripherals (ADC, RTC, and PERI/USB on battery)."""
    if machine is None or not hasattr(machine, "mem32"):
        return
    mem = machine.mem32

    try:
        mem[_ADC_CS] = 0
        mem[_CLOCKS_BASE + _CLK_ADC_CTRL] = 0
    except Exception:
        pass

    try:
        mem[_CLOCKS_BASE + _CLK_RTC_CTRL] = 0
    except Exception:
        pass

    if not keep_usb:
        try:
            mem[_CLOCKS_BASE + _CLK_PERI_CTRL] = 0
            mem[_CLOCKS_BASE + _CLK_USB_CTRL] = 0
            mem[_PLL_USB_BASE + _PLL_PWR] = _PLL_PWR_OFF
        except Exception:
            pass


def setup_wake_pins(wake_pins):
    """Configure wake pins as inputs with internal pull-up (idle HIGH, press -> GND)."""
    pins = []
    if machine is None:
        return pins
    for gpio_pin in wake_pins or ():
        pins.append(machine.Pin(int(gpio_pin), machine.Pin.IN, machine.Pin.PULL_UP))
    return pins


def _arm_wake_pins(wake_pins, event=_LEVEL_LOW):
    pins = setup_wake_pins(wake_pins)
    for p in pins:
        while p.value() == 0:
            time.sleep_ms(10)

    mem = machine.mem32
    reg_events = {}
    for gpio_pin in wake_pins or ():
        reg_idx = int(gpio_pin) // 8
        shift = 4 * (int(gpio_pin) % 8)
        mem[_IO_BANK0_BASE + _IO_BANK0_INTR0 + reg_idx * 4] = event << shift
        addr = _IO_BANK0_BASE + _IO_BANK0_DORMANT_WAKE_INTE0 + reg_idx * 4
        reg_events[addr] = reg_events.get(addr, 0) | (event << shift)
    for addr, mask in reg_events.items():
        mem[addr] = mask
    return reg_events


def _disarm_wake_pins(wake_pins, reg_events, event=_LEVEL_LOW):
    mem = machine.mem32
    for addr in reg_events:
        mem[addr] = 0
    for gpio_pin in wake_pins or ():
        reg_idx = int(gpio_pin) // 8
        shift = 4 * (int(gpio_pin) % 8)
        mem[_IO_BANK0_BASE + _IO_BANK0_INTR0 + reg_idx * 4] = event << shift


def dormant_sleep(wake_pins=None):
    """Enter RP2040 hardware XOSC_DORMANT state until any pin in wake_pins goes LOW."""
    if machine is None or not hasattr(machine, "mem32"):
        return
    mem = machine.mem32

    reg_events = _arm_wake_pins(wake_pins) if wake_pins else {}

    saved_clk_ref = mem[_CLOCKS_BASE + _CLK_REF_CTRL]
    saved_clk_sys = mem[_CLOCKS_BASE + _CLK_SYS_CTRL]
    saved_clk_peri = mem[_CLOCKS_BASE + _CLK_PERI_CTRL]
    saved_clk_usb = mem[_CLOCKS_BASE + _CLK_USB_CTRL]
    saved_clk_adc = mem[_CLOCKS_BASE + _CLK_ADC_CTRL]
    saved_clk_rtc = mem[_CLOCKS_BASE + _CLK_RTC_CTRL]
    saved_pll_sys = mem[_PLL_SYS_BASE + _PLL_PWR]
    saved_pll_usb = mem[_PLL_USB_BASE + _PLL_PWR]
    saved_rosc = mem[_ROSC_BASE + _ROSC_CTRL]
    saved_adc_cs = mem[_ADC_CS]

    while not (mem[_XOSC_BASE + _XOSC_STATUS] & _XOSC_STATUS_STABLE_BIT):
        pass

    mem[_CLOCKS_BASE + _CLK_REF_CTRL] = 0x02
    while not (mem[_CLOCKS_BASE + _CLK_REF_SELECTED] & (1 << 2)):
        pass

    mem[_CLOCKS_BASE + _CLK_SYS_CTRL] = 0x00
    while not (mem[_CLOCKS_BASE + _CLK_SYS_SELECTED] & (1 << 0)):
        pass

    mem[_ADC_CS] = 0
    mem[_CLOCKS_BASE + _CLK_PERI_CTRL] = 0
    mem[_CLOCKS_BASE + _CLK_USB_CTRL] = 0
    mem[_CLOCKS_BASE + _CLK_ADC_CTRL] = 0
    mem[_CLOCKS_BASE + _CLK_RTC_CTRL] = 0
    mem[_PLL_SYS_BASE + _PLL_PWR] = _PLL_PWR_OFF
    mem[_PLL_USB_BASE + _PLL_PWR] = _PLL_PWR_OFF
    mem[_ROSC_BASE + _ROSC_CTRL] = _ROSC_DISABLE

    mem[_XOSC_BASE + _XOSC_DORMANT] = _XOSC_DORMANT_MAGIC

    # Execution resumes here on wake
    mem[_ROSC_BASE + _ROSC_CTRL] = saved_rosc if saved_rosc else _ROSC_ENABLE
    while not (mem[_XOSC_BASE + _XOSC_STATUS] & _XOSC_STATUS_STABLE_BIT):
        pass

    mem[_PLL_SYS_BASE + _PLL_PWR] = saved_pll_sys
    if (saved_pll_sys & 0x01) == 0:
        while not (mem[_PLL_SYS_BASE + _PLL_CS] & _PLL_CS_LOCK_BIT):
            pass

    mem[_PLL_USB_BASE + _PLL_PWR] = saved_pll_usb
    if (saved_pll_usb & 0x01) == 0:
        while not (mem[_PLL_USB_BASE + _PLL_CS] & _PLL_CS_LOCK_BIT):
            pass

    mem[_CLOCKS_BASE + _CLK_REF_CTRL] = saved_clk_ref
    while not (mem[_CLOCKS_BASE + _CLK_REF_SELECTED] & (1 << (saved_clk_ref & 0x03))):
        pass

    mem[_CLOCKS_BASE + _CLK_SYS_CTRL] = saved_clk_sys
    while not (mem[_CLOCKS_BASE + _CLK_SYS_SELECTED] & (1 << (saved_clk_sys & 0x01))):
        pass

    mem[_CLOCKS_BASE + _CLK_PERI_CTRL] = saved_clk_peri
    mem[_CLOCKS_BASE + _CLK_USB_CTRL] = saved_clk_usb
    mem[_CLOCKS_BASE + _CLK_ADC_CTRL] = saved_clk_adc
    mem[_CLOCKS_BASE + _CLK_RTC_CTRL] = saved_clk_rtc
    mem[_ADC_CS] = saved_adc_cs

    if reg_events:
        _disarm_wake_pins(wake_pins, reg_events)

def confirm_battery_mode(samples=10, interval_ms=50):
    """Return True only if USB stays disconnected across multiple samples."""
    for i in range(int(samples)):
        if is_usb_connected():
            return False
        if machine is not None and i < samples - 1:
            time.sleep_ms(interval_ms)
    return True


def power_init(usb_wait_ms=1000):
    """Wait for USB enum; keep full clocks on USB or drop clocks/peripherals on battery."""
    on_usb = False
    waited = 0
    while True:
        on_usb = is_usb_connected()
        if on_usb or machine is None or waited >= usb_wait_ms:
            break
        time.sleep_ms(50)
        waited += 50
    set_cpu_freq(125_000_000 if on_usb else 12_000_000)
    turn_off_unused_peripherals(keep_usb=on_usb)
    return on_usb


def poll_sleep_ms(ms=50):
    """Safe idle delay between keypad scans (avoids lightsleep glitches before DORMANT)."""
    time.sleep_ms(int(ms))


def idle_or_dormant(wake_pins=None):
    """Enter DORMANT only when battery mode is confirmed; preserve clocks cleanly on wake."""
    if not confirm_battery_mode():
        set_cpu_freq(125_000_000)
        return False
    dormant_sleep(wake_pins=wake_pins)
    set_cpu_freq(125_000_000)
    return True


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
    """Read VSYS via internal 1/3 ADC divider (GP29) -> (voltage_v, pct, status)."""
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
