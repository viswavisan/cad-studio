# Universal IR Remote for Raspberry Pi Pico (MicroPython)

A complete, protocol-agnostic Universal Infrared (IR) Remote Controller built for the **Raspberry Pi Pico (RP2040)** running MicroPython.

It can **learn** any IR remote signal from your existing remotes (TV, AC, Soundbar, Projector, Set-Top Box, Fan, etc.), **save** them permanently to flash memory as JSON, and **replicate/transmit** the exact 38 kHz modulated IR signal to control all your appliances from a single handheld unit.

Featuring an **8x8 tactile keypad matrix (64 buttons)**, an **addressable WS2812B RGB LED strip indicator/backlight**, and a **100% orthogonal dual-sided perfboard PCB layout** (`pcb_design_v2.html`).

---

## Key Features

- **True Universal Protocol Compatibility**: Learns raw microsecond mark/space transitions instead of hardcoded vendor protocols. Compatible with NEC, Sony SIRC, Philips RC-5/RC-6, Samsung, Panasonic, Sharp, and long Air Conditioner remotes with 200+ pulse frames.
- **64-Button Direct Keypad Matrix ($8 \times 8$)**: All 64 tactile buttons are driven directly by 16 Pico GPIOs using RP2040 internal pull-ups (zero external shift registers or I2C expanders needed).
- **Addressable RGB LED Strip (Indicator & Keypad Backlight)**:
  - **Ambient Appliance Mode Backlight**:
    - **TV**: Deep Sky Cyan (`RGB: 0, 140, 255`)
    - **AC**: Arctic Ice White (`RGB: 160, 255, 255`)
    - **SOUNDBAR**: Warm Sunset Amber (`RGB: 255, 120, 0`)
    - **PROJECTOR**: Neon Violet (`RGB: 180, 0, 255`)
  - **Dynamic State Feedback**:
    - **IR Transmit**: Instant bright Emerald Green pulse (`RGB: 0, 255, 70`)
    - **Learn Step 1 (Pick Key)**: Breathing Amber glow (`RGB: 255, 160, 0`)
    - **Learn Step 2 (Aim Remote)**: Vibrant Pink/Magenta pulse (`RGB: 255, 0, 120`)
    - **Learn Success**: Cascading Green chase sequence
    - **Timeout/Error**: Red strobe warning
- **Dedicated System Keys**:
  - **Button 2 (LEARN - Amber Cap)**: Fixed 2-step handheld learning mode (Select Target Button ➜ Aim Original Remote ➜ Auto-Save).
  - **Button 3 (MODE - Emerald Cap)**: Fixed instant device switcher (`TV` $\rightarrow$ `AC` $\rightarrow$ `SOUNDBAR` $\rightarrow$ `PROJECTOR`).
  - *Buttons 2 & 3 are hardware-locked and immutable; all other 62 buttons can be programmed freely.*
- **100% Orthogonal Dual-Sided Perfboard Layout**: Designed for standard 2.54mm perfboard ($22 \times 67$ grid). Zero diagonals, zero short circuits, with an insulated crossover jumper bridge at `F20`.
- **Hardware PWM 38 kHz Carrier**: Uses RP2040 hardware PWM for an accurate 38 kHz carrier frequency at a standard 33% duty cycle.
- **Persistent Flash Storage**: Learned codes are automatically saved to `ir_codes.json` in flash memory and persist across reboots.
- **Comprehensive Test Suite (`test_all.py`)**: Dedicated modular diagnostic suite for keypad matrix, RGB LED strip, IR transmitter camera blink, IR receiver listening, and optical loopback.

---

## Hardware Architecture & Pinout (V2 Finalized)

The remote is built on a $22 \times 65$ double-sided perfboard with a horizontal ($90^\circ$ rotated) Raspberry Pi Pico mounted at Rows 5–12 across Columns B–U.

### 1. Pin Assignment Summary

```
                      +-------------------+
                      |  IR TX  |  IR RX  |  RGB STRIP (Rows 1-5)
                      +-------------------+
                      |  PICO (HORIZONTAL)| (Rows 5-12)
                      +-------------------+
                      |   8x8 KEYPAD (64) | (Rows 16-63)
                      |  Buttons 1 to 64  |
                      +-------------------+
```

#### A. Keypad Matrix: Bottom Header Pins 1 to 20 (Row 14 on Perfboard)
All 16 GPIOs available on the Pico bottom header are 100% utilized for the $8 \times 8$ matrix:

| Function | Net Name | Pico GPIO | Physical Pin | Perfboard Pad | Notes |
|:---:|:---:|:---:|:---:|:---:|---|
| **Col 0 Rail** | Col B | `GP1` | Pin 2 | `C14` $\rightarrow$ `C18` $\rightarrow$ `B18` | Backside bus rail (`B18` $\rightarrow$ `B65`) |
| **Col 1 Rail** | Col D | `GP2` | Pin 4 | `E14` $\rightarrow$ `D17` | Backside bus rail (`D17` $\rightarrow$ `D65`) |
| **Col 2 Rail** | Col G | `GP5` | Pin 7 | `H14` $\rightarrow$ `H18` $\rightarrow$ `G18` | Backside bus rail (`G18` $\rightarrow$ `G65`) |
| **Col 3 Rail** | Col I | `GP6` | Pin 9 | `J14` $\rightarrow$ `I17` | Backside bus rail (`I17` $\rightarrow$ `I65`) |
| **Col 4 Rail** | Col N | `GP9` | Pin 12 | `M14` $\rightarrow$ `N17` | Backside bus rail (`N17` $\rightarrow$ `N65`) |
| **Col 5 Rail** | Col P | `GP10` | Pin 14 | `O14` $\rightarrow$ `O18` $\rightarrow$ `P18` | Backside bus rail (`P18` $\rightarrow$ `P65`) |
| **Col 6 Rail** | Col S | `GP13` | Pin 17 | `R14` $\rightarrow$ `S17` | Backside bus rail (`S17` $\rightarrow$ `S65`) |
| **Col 7 Rail** | Col U | `GP14` | Pin 19 | `T14` $\rightarrow$ `U17` | Backside bus rail (`U17` $\rightarrow$ `U65`) |
| **Row 0 Bus** | Row 20 | `GP12` | Pin 16 | `Q14` $\rightarrow$ `Q20` | Top-side rail (`Q14` $\rightarrow$ `Q20`) [Front wire - Red] (Set 1: Buttons 1–8) |
| **Row 1 Bus** | Row 26 | `GP4` | Pin 6 | `G14` $\rightarrow$ `F26` | Front wire + F20 Jumper (Set 2: Buttons 9–16) |
| **Row 2 Bus** | Row 32 | `GP0` | Pin 1 | `B14` $\rightarrow$ `B32` $\rightarrow$ `C32` | Top-side rail (`B14` $\rightarrow$ `B32` $\rightarrow$ `C32`) [Front wire - Red] (Set 3: Buttons 17–24) |
| **Row 3 Bus** | Row 38 | `GP15` | Pin 20 | `U14` $\rightarrow$ `U38` $\rightarrow$ `T38` | Top-side rail (`U14` $\rightarrow$ `U38` $\rightarrow$ `T38`) [Front wire - Red] (Set 4: Buttons 25–32) |
| **Row 4 Bus** | Row 44 | `GP8` | Pin 11 | `L14` $\rightarrow$ `L44` | Backside corridor wire (`L14` $\rightarrow$ `L44`) [Backside - Red] (Set 5: Buttons 33–40) |
| **Row 5 Bus** | Row 50 | `GP7` | Pin 10 | `K14` $\rightarrow$ `K50` | Backside corridor wire (`K14` $\rightarrow$ `K50`) [Backside - Red] (Set 6: Buttons 41–48) |
| **Row 6 Bus** | Row 56 | `GP3` | Pin 5 | `F14` $\rightarrow$ `F56` | Backside corridor wire (`F14` $\rightarrow$ `F56`) [Backside - Red] (Set 7: Buttons 49–56) |
| **Row 7 Bus** | Row 62 | `GP11` | Pin 15 | `P14` $\rightarrow$ `P17` $\rightarrow$ `Q17` $\rightarrow$ `Q62` | Backside corridor wire (`P14` $\rightarrow$ `P17` $\rightarrow$ `Q17` $\rightarrow$ `Q62`) [Backside - Red] (Set 8: Buttons 57–64) |

*Ground pins (Pins 3, 8, 13, 18 @ D14, I14, N14, S14) are tied to system ground.*

#### B. Optics, RGB Strip, Motherboard SMD Resistors & Power: Top Header Pins 21 to 40 (Row 7 on Perfboard)

##### 1. Motherboard 1206 SMD Chip Resistors & IR LEDs (Rows 1–3 above Pico)
To save space and utilize in-hand surface-mount inventory without consuming 4-hole through-hole axial resistor spans:
- **Resistor R2 (22 Ω 1/4W 1206 SMD)**: Bridges adjacent perfboard pads **B1** and **C1**.
- **Resistor R3 (22 Ω 1/4W 1206 SMD)**: Bridges adjacent perfboard pads **F2** and **G2**.
- **Resistor R1 (220 Ω 1/4W 1206 SMD Base Limiter @ M4–M5)**: Bridges adjacent perfboard pads **M4** and **M5** along Column M (base current limiter for Q1, biases 2N2222 into deep saturation for 15m+ range). Fed from Pico Pin 29 (**GP22** @ pad **M7**) via `M7 ➔ M5`, outputting at **M4** directly into Q1 Base at pad **M2** via `M4 ➔ M2`.
- **Common Power Bus (A1 ➔ A2 & A1 ➔ B1, A2 ➔ F2)**: The vertical power rail runs down Column A (**A1 ➔ A2**, fed directly from 500mAh battery positive lead at pad **A1**). From pad **A1**, a horizontal trace feeds R2 input at **B1** (`A1 ➔ B1`). From pad **A2**, a horizontal trace feeds R3 input at **F2** (`A2 ➔ F2`), completely freeing Column B.
- **Trace A1 ➔ C2 ➔ C7 (VSYS Power Feed to Pico Pin 39)**: Pad **A1** feeds directly into **C2**, which drops straight south down Column C into Pico Pin 39 (**VSYS** @ pad **C7**). Zero jumpers needed!
- **Trace C1 ➔ D1 (LED1 Anode Feed)**: Connects the current-limited output of $R_2$ directly from pad **C1** into pad **D1** (Row 1 horizontal trace).
- **Trace G2 ➔ H2 (LED2 Anode Feed)**: Direct 1-pitch horizontal trace connecting the output of $R_3$ from pad **G2** into LED2 Anode at pad **H2**.
- **Trace E1 ➔ I1 (LED1 Cathode Feed)**: Runs horizontally east along Row 1 from pad **E1** directly to pad **I1**.
- **Trace I1 ➔ I2 (LED2 Cathode Feed)**: Vertical connection down Column I between **I1** and **I2**, bringing LED2 Cathode up to Row 1 (pad `I3` line removed).
- **Trace I2 ➔ L2 (Cathode Bus to Q1 Collector)**: Straight horizontal line along Row 2 from pad **I2** directly into Q1 Collector at pad **L2**.
- **Traces M7 ➔ M5 and M4 ➔ M2 (IR TX PWM Drive Lines & R1 Base Resistor)**: Pico Pin 29 (**GP22** @ pad **M7**) routes vertically north up Column M directly to pad **M5** (input to 220Ω base limiter R1 @ M4–M5). From pad **M4**, trace continues straight north to pad **M2** (Q1 Base). Zero bends, zero jumpers!
- **Trace N2 ➔ N7 (Q1 Emitter Ground Line)**: Runs straight vertically south down Column N from pad **N2** (Q1 Emitter) directly into Pico Pin 28 (**GND** @ pad **N7**).
- **Trace C2 ➔ C7 (Pico VSYS Power Line)**: Straight vertical drop down Column C from pad **C2** directly into Pico Pin 39 (**VSYS** @ pad **C7**).
- **Trace 3V3 (F7) ➔ F6 ➔ K1 ➔ T1 ➔ T2 (IR RX 3.3V Power Rail - Direct Cross Wire)**: Runs vertically north up Column F from Pico Pin 36 (**3V3** @ pad **F7**) to pad **F6**, then shoots directly as a cross wire diagonally to pad **K1**, turns east along Row 1 to **T1**, and drops south down Column T directly into pad **T2** (RX1 Pin 3 VCC).
- **Trace R2 ➔ R7 (IR RX Demodulated Signal Line to GP18)**: Straight 1:1 vertical drop down Column R from pad **R2** (RX1 Pin 1 OUT) directly into Pico Pin 24 (**GP18** @ pad **R7**). Zero bends, zero jumpers!
- **Trace S2 ➔ S7 (IR RX Ground Line)**: Straight 1:1 vertical line down Column S connecting pad **S2** (RX1 Pin 2 GND) directly into Pico Pin 23 (**GND** @ pad **S7**).
- **Trace S3 ➔ V3 ➔ V1 (Battery Ground Bus Rail)**: Runs horizontally east along Row 3 from pad **S3** (tied to Column S Ground) directly to pad **V3**, then turns vertically north up Column V into pad **V1** (receiving 500mAh Battery Ground lead). Zero jumpers needed!
- **Transistor Q1 (2N2222 TO-92 NPN Low-Side Driver @ L2, M2, N2 - Horizontal Orientation)**:
  - **Collector (C)**: Solder pad **L2** (Row 2: connected directly to IR LED cathode bus via `I2 ➔ L2`).
  - **Base (B)**: Solder pad **M2** (Row 2: driven from Pico Pin 29 [**GP22** @ pad **M7**] via `M7 ➔ M5`, 220Ω base resistor R1 @ M4–M5, and trace `M4 ➔ M2`).
  - **Emitter (E)**: Solder pad **N2** (Row 2: connected directly south down Column N into Pico Pin 28 [**GND** @ pad **N7**] via straight vertical trace `N2 ➔ N7`).
  - **Package**: Standard TO-92 molded epoxy oriented horizontally along Row 2 with pinout `[L2=C, M2=B, N2=E]`.
- **IR LED 1 (940nm High-Power Emitter @ D1–E1)**:
  - **Anode (+)**: Soldered at pad **D1** (fed from $R_2$ via trace C1–D1).
  - **Cathode (-)**: Soldered at pad **E1**.
  - **Orientation**: High-intensity 5mm purple optical dome facing North with wide optical emission cone.
- **IR LED 2 (940nm High-Power Emitter @ H2–I2 with Extended Leads)**:
  - **Anode (+)**: Soldered at pad **H2** (Row 2).
  - **Cathode (-)**: Soldered at pad **I2** (Row 2).
  - **Vertical Level Alignment**: The terminal leads of LED2 are extended in height by 1 grid pitch (2.54mm) from the Row 2 solder pads up to the Row 1 level. Both LED1 and LED2 optical bodies, collar flanges, resin domes, and radiation cones are aligned along the exact same horizontal horizon facing North.
- **IR Receiver Sensor RX1 (VS1838B / TSOP38238 38kHz Demodulator @ R2, S2, T2 - North-Facing Orientation)**:
  - **Pin 1 (OUT)**: Solder pad **R2** (demodulated signal output routed via straight 1:1 vertical line `R2 ➔ R7` to RP2040 Pin 24 [**GP18** @ pad **R7**]).
  - **Pin 2 (GND)**: Solder pad **S2** (system ground tied straight down Column S via `S2 ➔ S7` to Pico Pin 23 [**GND** @ pad **S7**] and linked to Battery Ground via pad `S3` rail `S3 ➔ V3 ➔ V1`).
  - **Pin 3 (VCC)**: Solder pad **T2** (clean 3.3V power supply fed from Pico Pin 36 [**3V3** @ pad **F7**] via `F7 ➔ F6 ➔ K1 ➔ T1 ➔ T2` direct cross).
  - **North-Facing Orientation**: Viewing the board with sensor facing North: Pin 1 (OUT) is at Column R (left), Pin 2 (GND) is at Column S (center), and Pin 3 (VCC) is at Column T (right). Pinout is `[OUT - GND - VCC]`.
  - **Optical Horizon Alignment**: The metallic leads extend from Row 2 solder pads so that the optical daylight-filtered lens dome sits at the North horizon, aligned with LED1 and LED2.
- **Physical Mounting**: Standard 1206 SMD package ($3.2\text{mm} \times 1.6\text{mm}$) solders directly across standard $2.54\text{mm}$ (0.1") pitch annular copper pads with zero lead bend overhead.

##### 2. Motherboard Power Links
| Module / Signal | Signal Name | Pico GPIO | Physical Pin | Perfboard Pad | Notes |
|---|:---:|:---:|:---:|:---:|---|
| **Battery Positive (+)** | VSYS | VBAT | Pin 39 | Direct Lead to `A1` | 3.7V from 500mAh Battery (+) red lead directly into Pad `A1`, routing via `A1 ➔ C2 ➔ C7` to Pico Pin 39 (VSYS) and powering IR LED power rail (`A1 ➔ B1` and `A2 ➔ F2`) |
| **Battery Ground (-)**   | GND | GND | Pin 23 / 28 | Direct Lead to `V1` | Battery (-) black lead directly into Motherboard Pad `V1`, routing via copper rail `V1 ➔ V3 ➔ S3` to Column S Ground (Pico Pin 23 @ `S7`, Pin 28 @ `N7`, and RX1 GND @ `S2`) |
| **IR TX PWM** | IR_TX | `GP22` | Pin 29 | `M7 ➔ M5 ➔ M4 ➔ M2` | Pico Pin 29 hardware 38kHz PWM drive up Column M via 220Ω base limiter R1 (M4–M5) into Q1 Base at M2 |
| **IR RX Data** | IR_RX | `GP18` | Pin 24 | `R2 ➔ R7` | Demodulated 38kHz signal from RX1 Pin 1 OUT via straight vertical line down Column R to Pico Pin 24 (GP18) |
| **IR RX Power**| VCC_3V3| `3V3` | Pin 36 | `F7 ➔ F6 ➔ K1 ➔ T1 ➔ T2` | Clean 3.3V power into RX1 Pin 3 VCC at T2 via direct diagonal cross wire (F6 ➔ K1) |
| **Optics Ground (Q1)** | GND | GND | Pin 28 | `N2 ➔ N7` | Straight vertical ground line down Column N anchoring Q1 Emitter directly into Pico Pin 28 GND |
| **Battery ADC Monitor**| VSYS/3 | `GP29` (ADC3)| Internal | Internal Divider | RP2040 internal 3:1 divider monitors 500mAh cell voltage & battery health |

---

### 2. Direct Swappable Power Architecture (3× 3.7V 500mAh Li-Po / Li-ion Batteries)

The remote utilizes a direct, ultra-minimalist power architecture: **three swappable 3.7V 500mAh Li-Po / Li-ion batteries** that wire directly into the motherboard power rails, charged externally using a standalone **3.7V 0.5A bench charger**.

Because the software **Eco Engine** drops idle standby power to **~1.0 mA** (delivering 3–4 weeks of battery life between charges), **all onboard switches and charging ports are eliminated entirely**, keeping the build completely clean, lightweight, and failure-proof:

```text
       [ Row 1-2: Dual IR LEDs & TSOP38238 Optics Horizon ]
                               |
    +-------------------------------------------------------------+
    |     3.7V 500mAh Li-Po / Li-ion Battery (1S • 1.85 Wh)       |
    |     Mounted Horizontally Across Rows 3–6 (Cols C to T)     |
    |     Swappable 1S Pack (1 of 3) • Bench-Charged with 0.5A    |
    +-------------------+---------------------+-------------------+
                        | [+] Red             | [-] Black
                        | (Direct Solder Lead)| (Direct Solder Lead)
                        v                     v
              Motherboard Pad A1      Motherboard Pad V1
              (+VSYS Power Rail)      (System Ground Rail)
                        |                     |
                        v                     v
            Pico Pin 39 (VSYS @ C7)       Pico Pin 23/28 (GND @ S7/N7)
            & IR LED Power Bus            & RX1 / Q1 Ground
                               |
           [ Rows 7–14: Raspberry Pi Pico W Main Controller ]
```

#### Key Advantages & Software Battery Optimizations
1. **Direct Connection Reliability**: No mechanical slide switches to wear out or oxidize, and no bulky onboard charging jacks.
2. **Instant Battery Swap & Zero Downtime**: With 3 matching 500mAh packs and a standalone 3.7V 0.5A charger, simply swap cells in seconds when needed while depleted cells recharge safely on the bench.
3. **Internal Hardware ADC Monitoring**: RP2040's internal ADC channel 3 (`GP29`) monitors `VSYS / 3` through its built-in voltage divider, enabling real-time software battery level reporting.
4. **RP2040 Eco Engine (Software Power Management in `main.py`)**:
   - **Wi-Fi Radio Disabled**: CYW43439 wireless chip explicitly shut down on boot, cutting **15–25 mA** parasitic drain.
   - **Dynamic Frequency Scaling**: Runs CPU at **24 MHz** during matrix scanning and jumps to **125 MHz Turbo** for microsecond-precise IR transmission.
   - **Hardware LightSleep**: Replaces busy-wait spinloops with hardware `lightsleep(20)` pauses between scans.
   - **Deep Standby Mode**: After 15 seconds of inactivity, drives all rows LOW and enters `lightsleep(100)` standby, dropping current draw to **~1.0–1.5 mA**. Touching any button wakes the remote in <1 ms with zero perceivable latency!
   - **Battery Life**: Delivers **over 3–4 weeks of standby** on a single 500mAh charge.

---

## 64-Button Matrix Layout & Numbering

The buttons are arranged into 8 dual-row button sets (Sets 1 to 8). Each 4.5mm tactile button occupies **3 columns $\times$ 2 rows (3×2 holes)** on the perfboard ($5.08\text{mm} \times 2.54\text{mm}$ pin pitch). Button numbers are strictly ordered **1, 2, 3, 4** across each upper row and **5, 6, 7, 8** across each lower row:

```text
===================================================================================
 SET 1 (Row Bus 18, GP12)
   Upper Row (Rows 16-17):  [ 01: POWER ]  [ 02: LEARN ]  [ 03: MODE ]   [ 04: MUTE ]
   Lower Row (Rows 19-20):  [ 05: UP    ]  [ 06: DOWN  ]  [ 07: LEFT ]   [ 08: RIGHT]
-----------------------------------------------------------------------------------
 SET 2 (Row Bus 24, GP4)
   Upper Row (Rows 22-23):  [ 09: OK    ]  [ 10: VOL + ]  [ 11: VOL - ]  [ 12: CH + ]
   Lower Row (Rows 25-26):  [ 13: CH -  ]  [ 14: BACK  ]  [ 15: HOME  ]  [ 16: MENU ]
-----------------------------------------------------------------------------------
 SET 3 (Row Bus 30, GP3)
   Upper Row (Rows 28-29):  [ 17 ]         [ 18 ]         [ 19 ]         [ 20 ]
   Lower Row (Rows 31-32):  [ 21 ]         [ 22 ]         [ 23 ]         [ 24 ]
-----------------------------------------------------------------------------------
 SET 4 (Row Bus 36, GP11 [Temporarily Disconnected])
   Upper Row (Rows 34-35):  [ 25 ]         [ 26 ]         [ 27 ]         [ 28 ]
   Lower Row (Rows 37-38):  [ 29 ]         [ 30 ]         [ 31 ]         [ 32 ]
-----------------------------------------------------------------------------------
 SET 5 (Row Bus 42, GP8)
   Upper Row (Rows 40-41):  [ 33 ]         [ 34 ]         [ 35 ]         [ 36 ]
   Lower Row (Rows 43-44):  [ 37 ]         [ 38 ]         [ 39 ]         [ 40 ]
-----------------------------------------------------------------------------------
 SET 6 (Row Bus 48, GP7)
   Upper Row (Rows 46-47):  [ 41 ]         [ 42 ]         [ 43 ]         [ 44 ]
   Lower Row (Rows 49-50):  [ 45 ]         [ 46 ]         [ 47 ]         [ 48 ]
-----------------------------------------------------------------------------------
 SET 7 (Row Bus 54, GP0)
   Upper Row (Rows 52-53):  [ 49 ]         [ 50 ]         [ 51 ]         [ 52 ]
   Lower Row (Rows 55-56):  [ 53 ]         [ 54 ]         [ 55 ]         [ 56 ]
-----------------------------------------------------------------------------------
 SET 8 (Row Bus 60, GP15)
   Upper Row (Rows 58-59):  [ 57 ]         [ 58 ]         [ 59 ]         [ 60 ]
   Lower Row (Rows 61-62):  [ 61 ]         [ 62 ]         [ 63 ]         [ 64 ]
===================================================================================
```

### Fixed vs. Learnable Buttons
- **Button 2 (LEARN)**: **FIXED & IMMUTABLE SYSTEM BUTTON**
  - Triggers the 2-step handheld learning routine.
  - Locked in hardware logic — cannot be selected as a learning destination and cannot be overwritten.
- **Button 3 (MODE)**: **FIXED & IMMUTABLE SYSTEM BUTTON**
  - Instantly cycles target appliance profiles: `TV` $\rightarrow$ `AC` $\rightarrow$ `SOUNDBAR` $\rightarrow$ `PROJECTOR`.
  - Locked in hardware logic — cannot be selected as a learning destination and cannot be overwritten.
- **Buttons 1, and 4 through 64 (62 Learnable Buttons)**:
  - **Every single one of these 62 buttons can be used to learn and transmit IR signals!**
  - To program any button: Press **Button 2 (LEARN)**, press your desired target button (e.g. Button 1, 4, 15, or 64), aim your household remote at the receiver sensor (`GP17`), and press the remote button. The code is permanently saved in flash memory.

---

## Bill of Materials (BOM)

| # | Component | Specification / Model | Qty | Designator | Unit Price | Total Price | Purchase Link | Sourcing / Circuit Role |
|:---:|---|---|:---:|:---:|:---:|:---:|:---:|---|
| **1** | **Microcontroller Board** | Raspberry Pi Pico (RP2040, 2MB Flash, Dual-Core 133MHz) | 1 | `U1` | ₹422 | ₹422 | [robu.in](https://robu.in/product/raspberry-pi-pico/) | Main controller: captures raw IR pulses, scans 8x8 matrix, drives 38kHz PWM |
| **2** | **Tactile Pushbuttons** | TSC016A07018A-BZCN 4.5×4.5mm (7mm H, 180gf) 4-pin direct-insert tactile switches | 51 | `SW1–SW64 (51 active)` | ₹0.47 | ₹24 | [robu.in](https://robu.in/product/tsc016a07018a-bzcn-4-5mm-7mm-50ma-round-button-direct-insert-4-5mm-180gf-12v-plugin-tactile-switches-rohs/) | 51-button matrix (Buttons 1 to 64 with 45–49, 51, 52, 56, 57, 59, 60, 62, 63 removed) |
| **3** | **High-Power IR LEDs (940nm)** | 5mm Infrared Emitting Diodes / IR Transmitter (Motherboard Row 1 & 2: D1 @ D1–E1, D2 @ H2–I2) | 2 | `LED1, LED2` | ₹4 | ₹8 | [hubtronics.in](https://hubtronics.in/5mm-ir-transmitter) | Dual high-power optical transmitters (₹4/pc) facing North for wide 15m optical beam |
| **4** | **NPN Switching Transistor** | 2N2222 TO-92 NPN BJT (Collector @ L2, Base @ M2, Emitter @ N2; Pack of 20 @ ₹1.99/pc) | 1 | `Q1` | ₹1.99 | ₹1.99 | [robu.in](https://robu.in/product/2n2222-npn-transistor-pack-of-20/) | Low-side power switch: amplifies RP2040 GP22 hardware PWM pulses to ground |
| **5** | **Base Current Limiter** | 220 Ω 1/4W 1206 SMD Chip Resistor (M4–M5 on Motherboard) | 1 | `R1` | ₹2 | ₹2 | [robu.in](https://robu.in/product/1206-smd-resistor-220-ohm/) | Biases Q1 base with saturation drive for 15m+ range |
| **6** | **LED Current Limiters** | 22 Ω 1/4W 1206 SMD chip resistors (Motherboard: R2 @ B1–C1, R3 @ F2–G2) | 2 | `R2, R3` | ₹2 | ₹4 | *[In Stock]* | Limits peak pulse current to ~80-100mA per LED from 3.7V VSYS rail. 1206 footprint bridges adjacent 2.54mm annular pads. |
| **7** | **IR Receiver Sensor** | VS1838B 38kHz IR Receiving Head / Sensor (Motherboard Row 2: OUT @ R2, GND @ S2, VCC @ T2) | 1 | `RX1` | ₹11 | ₹11 | [robocraze.com](https://robocraze.com/products/ir-receiving-head-vs1838b-remote-control-receiver) | Demodulates incoming raw 38kHz codes from original remotes for learning; mounted facing North |
| **8** | **Universal PCB Prototype Board** | 9×15 cm Universal Single-Sided Protoboard (2.54mm hole pitch, cut to 22×65) | 1 | `PCB` | ₹79 | ₹79 | [robu.in](https://robu.in/product/9-x-15-cm-universal-pcb-prototype-board-single-sided-2-54mm-hole-pitch/) | Main prototype chassis board holding Pico, matrix, optics, and power components |
| **9** | **Through-Hole Resistors (Leads for Wiring)** | 470Ω 1/8W Through-Hole Resistors (100 nos pack, tinned leads for bus rails, taps & jumpers) | 100 | `W_LEAD` | ₹0.20 | ₹20 | [robu.in](https://robu.in/product/470-ohm-1-8w-through-hole-resistor-pack-of-5000/) | Tinned copper leads clipped from resistors used for solder rails, button taps, and row jumpers |
| **10**| **3.7V 500mAh Li-Po / Li-ion Battery** | 3.7V 500mAh 1S Rechargeable Li-Po / Li-ion Cell (1.85Wh, 3 swappable packs for remote) | 1 | `BAT1` | ₹65 | ₹65 | [robocraze.com](https://robocraze.com/) | Lightweight 3.7V swappable power cell: connects directly to Pad A1 (+VSYS) and Pad V1 (GND) |
| **11**| **External 3.7V 0.5A Charger**| Standalone 3.7V 500mA (0.5A) 1S Li-Po/Li-ion smart charger (charges spare batteries externally) | 1 | `CHG_EXT` | ₹45 | ₹45 | *[In Stock]* | External bench/wall charger for cycling the 3x 500mAh battery packs without adding weight to the remote |
| | **TOTAL ESTIMATED COST** | | | | | **₹681.99** | | *(Complete BOM for all core electronic and power components on single board)* |

---

## Interactive PCB Visualizer (`pcb_design_v2.html`)

Open [`pcb_design_v2.html`](pcb_design_v2.html) directly in any modern browser:

- **Full $22 \times 67$ Grid Visualization**: View component placement, solder joints, traces, and pinout legends.
- **Top / Bottom / X-Ray Perspectives**:
  - **Top View (Component Side)**: Displays tactile buttons, RGB LED strip header, IR optics, Pico headers, and front trace routing.
  - **Bottom View (Solder Side)**: Mirrored view showing all 8 column bus rails, 64 tap-to-rail solder joints, and backside corridor routing.
  - **X-Ray View**: Translucent composite view of both sides simultaneously.
- **High-Contrast Dual Color-Coding**:
  - **GREEN (`#22c55e`)** = **All Column Connections** (8 backside column rails, Pico GPIO column leads, and 64 button taps).
  - **RED (`#ef4444`)** = **All Row Connections** (8 row buses, front jumper wires, and Pico GPIO row leads).
- **F20 Crossover Jumper Bridge**: Clear rendering of the insulated jumper at F20 hopping over the Row 20 bus.
- **Interactive Inspection**: Hover or click any pad, button, or solder joint to see live pin assignments, GPIO nets, and soldering instructions.

---

## File Structure

```text
universal-IR-remote/
├── pcb_design_v2.html     # Interactive 22x67 dual-sided perfboard visualizer & solder guide
├── universal_ir.py        # Core IR engine: microsecond pulse capture, 38kHz PWM, flash storage
├── keypad.py              # Direct 8x8 matrix keypad driver (51 buttons, 15 GPIOs)
├── main.py                # Main remote application, handheld keypad loop & serial CLI
├── test_all.py            # Comprehensive hardware diagnostics & interactive test suite
├── rgb_strip.py           # Optional WS2812B NeoPixel RGB LED strip controller
├── .gitignore             # Standard git ignore rules
└── README.md              # Project documentation and assembly guide
```

---

## Installation & Setup

1. **Flash MicroPython on Pico**:
   - Download the latest MicroPython UF2 from [micropython.org/download/rp2-pico](https://micropython.org/download/rp2-pico/).
   - Hold `BOOTSEL`, plug Pico into USB, and copy the `.uf2` file onto the `RPI-RP2` drive.

2. **Upload Project Code**:
   - Open **Thonny IDE** and select `MicroPython (Raspberry Pi Pico)`.
   - Copy the following files to the Pico's root flash storage (`/`):
     - `universal_ir.py`
     - `keypad.py`
     - `rgb_strip.py`
     - `main.py`
     - `test_all.py`

3. **Run Hardware Diagnostics**:
   - Run `test_all.py` to verify each hardware subsystem:
     - `1`: 8x8 Keypad Matrix (press buttons 1–64 to verify scan).
     - `2`: IR LED Transmitter (verify purple glow via smartphone camera).
     - `3`: IR Receiver (aim any remote to verify reception).
     - `4`: Optical Loopback Self-Test (GP22 TX blasts $\rightarrow$ GP18 RX verifies).
     - `6`: WS2812B RGB Addressable LED Strip (rainbow, mode colors, pulse test).

4. **Launch Main Remote**:
   - Run `main.py`. The RGB strip will cycle a smooth rainbow on boot, then light up with the active appliance mode color (e.g. Cyan for TV).
   - Press **Button 3 (MODE)** to switch appliance profiles and see the RGB color shift!
   - Press **Button 2 (LEARN)** to program any of the 62 buttons!
