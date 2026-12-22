"""
config.py - Firmware Configuration for circuit_v1
Model: models/circuit_v1.json
Hardware: 22x65 Perfboard, Pico @ A21 (rot=90), 500mAh + TP4056 + Cutoff Module (GP19)

Edit any values below, or drop a `config.json` on Pico flash to override settings.
"""

import json

CONFIG_OVERRIDE_FILE = "config.json"

KEYMAP_8X3_24 = [
    ["1",  "2",  "3" ],
    ["4",  "5",  "6" ],
    ["7",  "8",  "9" ],
    ["10", "11", "12"],
    ["13", "14", "15"],
    ["16", "17", "18"],
    ["19", "20", "21"],
    ["22", "23", "24"],
]

CONFIG = {
    "profile_id": "circuit_v1",
    "name": "Circuit V1 (Charging + Cutoff + IR Optics)",
    "board": "22x65 Perfboard (Pico @ A21 rot=90)",
    "ir": {
        "tx_pin": 16,                   # GP16 (Pin 21 @ T21) -> TP10 Tx -> R1(220) -> Q1
        "rx_pin": 18,                   # GP18 (Pin 24 @ Q21) -> TP7 Rx <- RX1.OUT
        "rx_pwr_pin": 17,               # GP17 (Pin 22 @ S21) -> TP9 GPx(+) -> RX1.Vs
        "carrier_freq": 38000,
        "duty_percent": 33,
        "storage_file": "ir_codes.json",
        "learn_timeout_ms": 7000,
        "end_packet_timeout_us": 40000,
        "max_pulses": 1000,
        "repeat_delay_ms": 45,
    },
    "power": {
        "latch_pin": 19,                # GP19 (Pin 25 @ P21) -> TP3 DATA -> R5(10k) -> Q_LATCH.B
        "latch_active_high": True,
        "auto_cut_timeout_ms": 30000,   # Drop GP19 LOW after 30s idle on battery (0 uA cutoff)
        "standby_timeout_ms": 3000,
        "dormant_enabled": True,        # Fallback if MOSFET cutoff is bypassed
        "freq_turbo_hz": 125000000,
        "freq_idle_hz": 24000000,
        "battery_mah": 500,
        "vsys_adc_pin": 29,             # RP2040 internal ADC3 (VSYS / 3)
        "v_min": 3.2,
        "v_max": 4.2,
        "disable_wifi": True,
    },
    "keypad": {
        "enabled": False,               # Flip to True once keypad matrix buttons are added
        "rows": [3, 4, 5, 7, 9, 10, 11, 6],
        "cols": [2, 8, 13],
        "keymap": KEYMAP_8X3_24,
        "debounce_ms": 40,
        "hold_repeat_ms": 550,
        "system_buttons": {
            "2": "LEARN",
            "3": "MODE",
        },
        "button_aliases": {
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
        },
    },
    "rgb": {
        "enabled": False,
        "pin": None,
        "num_leds": 0,
        "brightness": 0.25,
        "device_colors": {
            "tv": [0, 140, 255],
            "ac": [160, 255, 255],
            "soundbar": [255, 120, 0],
            "projector": [180, 0, 255],
        },
    },
    "remote": {
        "devices": ["tv", "ac", "soundbar", "projector"],
        "default_device": "tv",
        "status_led_enabled": True,
        "auto_start_mode": "auto",      # "auto" (keypad if enabled else cli), "keypad", or "cli"
    },
}


def _clone(obj):
    if isinstance(obj, dict):
        return {k: _clone(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_clone(v) for v in obj]
    return obj


def _deep_merge(base, override):
    if not isinstance(override, dict):
        return base
    for key, val in override.items():
        if isinstance(val, dict) and isinstance(base.get(key), dict):
            _deep_merge(base[key], val)
        else:
            base[key] = _clone(val)
    return base


def read_overrides(path=CONFIG_OVERRIDE_FILE):
    try:
        with open(path, "r") as f:
            data = json.load(f)
            return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def write_overrides(data, path=CONFIG_OVERRIDE_FILE):
    with open(path, "w") as f:
        json.dump(data, f)


def validate_config(cfg):
    """Checks for duplicate GPIO assignments across subsystems."""
    used = {}
    warnings = []

    def claim(pin, owner):
        if pin is None:
            return
        if pin in used:
            warnings.append("GPIO GP{} assigned to both '{}' and '{}'".format(pin, used[pin], owner))
        else:
            used[pin] = owner

    ir = cfg.get("ir", {})
    claim(ir.get("tx_pin"), "ir.tx_pin")
    claim(ir.get("rx_pin"), "ir.rx_pin")
    claim(ir.get("rx_pwr_pin"), "ir.rx_pwr_pin")
    claim(cfg.get("power", {}).get("latch_pin"), "power.latch_pin")

    kp = cfg.get("keypad", {})
    if kp.get("enabled"):
        for idx, p in enumerate(kp.get("rows", [])):
            claim(p, "keypad.row[{}]".format(idx))
        for idx, p in enumerate(kp.get("cols", [])):
            claim(p, "keypad.col[{}]".format(idx))

    rgb = cfg.get("rgb", {})
    if rgb.get("enabled"):
        claim(rgb.get("pin"), "rgb.pin")

    return warnings


def load_config(override_file=CONFIG_OVERRIDE_FILE):
    """Loads CONFIG and merges any optional config.json overrides on flash."""
    cfg = _clone(CONFIG)
    overrides = read_overrides(override_file)
    _deep_merge(cfg, overrides)
    cfg["warnings"] = validate_config(cfg)
    return cfg
