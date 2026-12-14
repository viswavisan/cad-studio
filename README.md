# CAD Studio — Unified HomeCAD & ProtoBoard CAD

A unified, local-first CAD web workspace served by **FastAPI**, merging **HomeCAD** (Architectural Floorplan & 3D Building CAD) and **ProtoBoard CAD** (Universal 2.54mm Perfboard & Electronics CAD, including the **Universal IR Remote** RP2040 project) behind a common home page.

---

## Included Studios

1. **Common Studio Home (`/`)** — `index.html`
   - Choose between **HomeCAD** and **ProtoBoard CAD**, preview each studio's active component library and options, and jump straight into any saved model or custom block.
   - Both editors also feature a top-bar **Studio Switcher** (`⌂ Studio` · `🏠 HomeCAD` · `⚡ ProtoBoard`) so you can switch studios anytime.

2. **HomeCAD (`/homecad/`)** — `homecad/homecad.html`
   - 2D architectural floorplans & zero-dependency 3D WebGL building viewer (`Iso` / `Front` / `Side` / `Top`, cutaway mode, multi-floor ghost underlay).
   - Smart wall snapping, room zones with area/perimeter calculations, doors/windows, staircases, columns, furniture, kitchen/bath, electrical/site items, Metric/Imperial units, Architectural Code Check, SVG export, and Area BOM.
   - Models & custom blocks stored in `homecad/models/` (`floorplan_default.json`) and `homecad/custom_components/` (`compact_bath_suite.json`).

3. **ProtoBoard CAD (`/protocad/`)** — `protocad/protocad.html`
   - Dual-sided 2.54mm perfboard layout & electronics prototyping (`Top`, `Bottom` mirrored, and `X-Ray` views).
   - RP2040 Pico, ESP32 variants, PCF8575 breakouts, discrete passives, tactile switches, IR optics, orthogonal wiring, netlist/DRC circuit check, custom modules, and Electronics BOM.
   - Models & custom modules stored in `protocad/models/` (`circuit_default.json`) and `protocad/custom_components/`.

4. **Universal IR Remote Hardware & MicroPython Firmware** — `universal-ir-remote/`
   - Raspberry Pi Pico (RP2040) MicroPython source (`universal-ir-remote/controller code/`), hardware photo, and detailed assembly guide (`universal-ir-remote/README.md`).

---

## Project Structure

```text
cad-studio/
├── app.py                              # Unified FastAPI server (/, /homecad/, /protocad/)
├── index.html                          # Common CAD Studio home & studio selector
├── properties.ini                      # Port, snapshot counts, and optional storage paths
├── requirements.txt                    # Python dependencies
├── homecad/
│   ├── homecad.html                    # HomeCAD architectural editor
│   ├── models/
│   │   └── floorplan_default.json
│   └── custom_components/
│       └── compact_bath_suite.json
├── protocad/
│   ├── protocad.html                   # ProtoBoard CAD electronics editor
│   ├── models/
│   │   └── circuit_default.json
│   └── custom_components/
└── universal-ir-remote/
    ├── README.md                       # Hardware & assembly documentation
    ├── IMG_20261129_120350.jpg
    └── controller code/                # RP2040 MicroPython firmware
```

---

## Quick Start

1. **Install dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

2. **Run CAD Studio**:
   ```bash
   python app.py
   ```
   Or with Uvicorn:
   ```bash
   uvicorn app:app --reload --port 5000
   ```

3. **Open in browser**:
   - Studio Home: [http://127.0.0.1:5000/](http://127.0.0.1:5000/)
   - HomeCAD: [http://127.0.0.1:5000/homecad/](http://127.0.0.1:5000/homecad/)
   - ProtoBoard CAD: [http://127.0.0.1:5000/protocad/](http://127.0.0.1:5000/protocad/)
