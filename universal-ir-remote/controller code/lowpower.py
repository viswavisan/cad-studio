"""
lowpower.py - RP2040 True Dormant Sleep Module for MicroPython (Raspberry Pi Pico)

Puts the RP2040 XOSC, ROSC, PLLs, and peripheral clocks into hardware DORMANT
state (~0.18 - 0.4 mA standby on standard Pico) until any configured GPIO wake
pin transitions LOW (e.g. a keypad matrix column pulled down by a keypress).

Safety features vs naive register pokes:
  - Uses standard machine.mem32 so it runs in stock RP2040 MicroPython and is unit-testable.
  - Saves & restores CLOCKS, PLL_SYS, PLL_USB, and ROSC registers cleanly.
  - Switches clk_ref/clk_sys to XOSC before shutting down PLL_SYS, PLL_USB, and ROSC.
  - Waits for XOSC_STATUS.STABLE and PLL LOCK flags in the right order before restoring clk_sys.
  - Clears both IO_BANK0 INTR and DORMANT_WAKE_INTE registers on wake so future sleeps
    and normal GPIO IRQs work cleanly.
"""

try:
    import machine
except ImportError:
    machine = None

# RP2040 Hardware Register Base Addresses & Offsets (RP2040 Datasheet)
IO_BANK0_BASE = 0x40014000
IO_BANK0_INTR0 = 0x0F0
IO_BANK0_DORMANT_WAKE_INTE0 = 0x160

EDGE_HIGH = 0x08
EDGE_LOW = 0x04
LEVEL_HIGH = 0x02
LEVEL_LOW = 0x01

CLOCKS_BASE = 0x40008000
CLK_REF_CTRL = 0x30
CLK_REF_SELECTED = 0x38
CLK_SYS_CTRL = 0x3C
CLK_SYS_SELECTED = 0x44
CLK_PERI_CTRL = 0x48
CLK_USB_CTRL = 0x54
CLK_ADC_CTRL = 0x60
CLK_RTC_CTRL = 0x6C

USB_SIE_STATUS = 0x50110050
USB_SIE_CONNECTED_BIT = 1 << 16

XOSC_BASE = 0x40024000
XOSC_STATUS = 0x04
XOSC_DORMANT = 0x08
XOSC_DORMANT_MAGIC = 0x636F6D61  # "coma"
XOSC_STATUS_STABLE_BIT = 0x80000000

PLL_SYS_BASE = 0x40028000
PLL_USB_BASE = 0x4002C000
PLL_CS = 0x00
PLL_PWR = 0x04
PLL_CS_LOCK_BIT = 0x80000000
PLL_PWR_OFF = 0x2D  # PD | DSMPD | POSTDIVPD | VCOPD

ROSC_BASE = 0x40060000
ROSC_CTRL = 0x00
ROSC_DISABLE = 0xD1EAA0
ROSC_ENABLE = 0xFFFAA0


def _read(addr):
    return machine.mem32[addr]


def _write(addr, val):
    machine.mem32[addr] = val


def _wait_bit(addr, mask):
    while not (_read(addr) & mask):
        pass


def is_usb_connected(is_pico_w=False):
    """
    Detect whether a PC USB host / VBUS connection is active:
      - Reads USBCTRL_REGS SIE_STATUS.CONNECTED (works on both Pico and Pico W).
      - Also checks GP24 (VBUS_SENSE) on standard non-W Pico.
    """
    if machine is None:
        return False
    try:
        if hasattr(machine, "mem32") and (_read(USB_SIE_STATUS) & USB_SIE_CONNECTED_BIT):
            return True
    except Exception:
        pass
    if is_pico_w:
        return False
    try:
        return machine.Pin(24, machine.Pin.IN).value() == 1
    except Exception:
        return False


def dormant_with_modes(pin_modes):
    """
    Enter RP2040 hardware DORMANT sleep until any GPIO pin in pin_modes triggers.
    :param pin_modes: dict mapping {gpio_num: wake_mode_bitmask}
    """
    if machine is None or not hasattr(machine, "mem32"):
        raise RuntimeError("machine.mem32 unavailable; cannot enter RP2040 dormant mode")

    if not pin_modes:
        raise ValueError("At least one wake pin must be configured before dormant sleep")

    # 1. Configure IO_BANK0 DORMANT_WAKE_INTE registers and clear pending IRQs
    reg_events = {}
    for gpio_pin, mode in pin_modes.items():
        if not isinstance(gpio_pin, int) or gpio_pin < 0 or gpio_pin > 29:
            raise ValueError("Invalid RP2040 GPIO pin: {}".format(gpio_pin))
        if not isinstance(mode, int) or mode < 1 or mode > 15:
            raise ValueError("Invalid wake mode bitmask: {}".format(mode))

        reg_idx = gpio_pin // 8
        shift = 4 * (gpio_pin % 8)

        # Clear any latched edge/level status before arming
        _write(IO_BANK0_BASE + IO_BANK0_INTR0 + reg_idx * 4, mode << shift)

        inte_addr = IO_BANK0_BASE + IO_BANK0_DORMANT_WAKE_INTE0 + reg_idx * 4
        reg_events[inte_addr] = reg_events.get(inte_addr, 0) | (mode << shift)

    for inte_addr, mask in reg_events.items():
        _write(inte_addr, mask)

    # 2. Save active clock & oscillator settings so we restore cleanly on wake
    saved_clk_ref = _read(CLOCKS_BASE + CLK_REF_CTRL)
    saved_clk_sys = _read(CLOCKS_BASE + CLK_SYS_CTRL)
    saved_clk_peri = _read(CLOCKS_BASE + CLK_PERI_CTRL)
    saved_clk_usb = _read(CLOCKS_BASE + CLK_USB_CTRL)
    saved_clk_adc = _read(CLOCKS_BASE + CLK_ADC_CTRL)
    saved_clk_rtc = _read(CLOCKS_BASE + CLK_RTC_CTRL)
    saved_pll_sys_pwr = _read(PLL_SYS_BASE + PLL_PWR)
    saved_pll_usb_pwr = _read(PLL_USB_BASE + PLL_PWR)
    saved_rosc = _read(ROSC_BASE + ROSC_CTRL)

    # 3. Ensure XOSC is stable, switch clk_ref & clk_sys to XOSC, and wait for glitchless muxes
    _wait_bit(XOSC_BASE + XOSC_STATUS, XOSC_STATUS_STABLE_BIT)
    _write(CLOCKS_BASE + CLK_REF_CTRL, 0x02)  # SRC=XOSC (one-hot bit 2)
    _wait_bit(CLOCKS_BASE + CLK_REF_SELECTED, 1 << 2)
    _write(CLOCKS_BASE + CLK_SYS_CTRL, 0x00)  # SRC=clk_ref (one-hot bit 0)
    _wait_bit(CLOCKS_BASE + CLK_SYS_SELECTED, 1 << 0)

    _write(CLOCKS_BASE + CLK_USB_CTRL, 0x00)
    _write(CLOCKS_BASE + CLK_ADC_CTRL, 0x00)
    _write(CLOCKS_BASE + CLK_RTC_CTRL, 0x60)
    _write(CLOCKS_BASE + CLK_PERI_CTRL, 0x00)
    _write(PLL_SYS_BASE + PLL_PWR, PLL_PWR_OFF)
    _write(PLL_USB_BASE + PLL_PWR, PLL_PWR_OFF)
    _write(ROSC_BASE + ROSC_CTRL, ROSC_DISABLE)

    # 4. Enter RP2040 DORMANT state — CPU halts here until wake event fires
    _write(XOSC_BASE + XOSC_DORMANT, XOSC_DORMANT_MAGIC)

    # =========================================================================
    # EXECUTION RESUMES HERE IMMEDIATELY ON KEYPRESS WAKE
    # =========================================================================

    # 5. Re-enable ROSC and wait for XOSC stability FIRST
    _write(ROSC_BASE + ROSC_CTRL, saved_rosc if saved_rosc else ROSC_ENABLE)
    _wait_bit(XOSC_BASE + XOSC_STATUS, XOSC_STATUS_STABLE_BIT)

    # 6. Power PLLs back up and wait for LOCK before routing clk_sys back to PLL_SYS
    _write(PLL_SYS_BASE + PLL_PWR, saved_pll_sys_pwr)
    if (saved_pll_sys_pwr & 0x01) == 0:
        _wait_bit(PLL_SYS_BASE + PLL_CS, PLL_CS_LOCK_BIT)

    _write(PLL_USB_BASE + PLL_PWR, saved_pll_usb_pwr)
    if (saved_pll_usb_pwr & 0x01) == 0:
        _wait_bit(PLL_USB_BASE + PLL_CS, PLL_CS_LOCK_BIT)

    # 7. Restore clock muxes and peripheral clocks (and confirm glitchless mux locks)
    _write(CLOCKS_BASE + CLK_REF_CTRL, saved_clk_ref)
    _wait_bit(CLOCKS_BASE + CLK_REF_SELECTED, 1 << (saved_clk_ref & 0x03))
    _write(CLOCKS_BASE + CLK_SYS_CTRL, saved_clk_sys)
    _wait_bit(CLOCKS_BASE + CLK_SYS_SELECTED, 1 << (saved_clk_sys & 0x01))
    _write(CLOCKS_BASE + CLK_PERI_CTRL, saved_clk_peri)
    _write(CLOCKS_BASE + CLK_USB_CTRL, saved_clk_usb)
    _write(CLOCKS_BASE + CLK_ADC_CTRL, saved_clk_adc)
    _write(CLOCKS_BASE + CLK_RTC_CTRL, saved_clk_rtc)

    # 8. Clear and disarm dormant wake interrupts so they don't immediately re-trigger
    for inte_addr in reg_events:
        _write(inte_addr, 0)
    for gpio_pin, mode in pin_modes.items():
        reg_idx = gpio_pin // 8
        shift = 4 * (gpio_pin % 8)
        _write(IO_BANK0_BASE + IO_BANK0_INTR0 + reg_idx * 4, mode << shift)


def dormant_until_pins(gpio_pins, edge=False, high=False):
    """
    Put RP2040 into DORMANT sleep until any pin in gpio_pins matches trigger.
    Defaults to LEVEL_LOW (edge=False, high=False), ideal for active-LOW keypad matrix cols.
    """
    if edge:
        event = EDGE_HIGH if high else EDGE_LOW
    else:
        event = LEVEL_HIGH if high else LEVEL_LOW

    dormant_with_modes({int(pin): event for pin in gpio_pins})
