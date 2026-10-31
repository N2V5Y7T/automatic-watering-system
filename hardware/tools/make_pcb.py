#!/usr/bin/env python3
"""
Automatic Plant Watering System - KiCad PCB generator
Writes: watering_system.kicad_pcb, watering_system.kicad_pro, DESIGN_NOTES.md
Format: KiCad 7 file format (opens in KiCad 7, 8, 9).

Usage:  python3 make_pcb.py <output_dir>
"""
import json
import math
import os
import sys
import uuid

OUT = sys.argv[1] if len(sys.argv) > 1 else "."
NAME = "watering_system"
OX, OY = 100.0, 100.0          # board origin on the KiCad page (mm)
BW, BH = 90.0, 65.0            # board size (mm)

# ----------------------------------------------------------------------------
# 1. Trace width calculation (IPC-2221, external layer, 1 oz copper)
# ----------------------------------------------------------------------------
def ipc2221_width_mm(i_amp, dt=10.0, oz=1.0):
    k = 0.048
    area_mil2 = (i_amp / (k * dt ** 0.44)) ** (1 / 0.725)
    w_mil = area_mil2 / (1.378 * oz)
    return w_mil * 0.0254

def ipc2221_current(width_mm, dt=10.0, oz=1.0):
    k = 0.048
    area_mil2 = (width_mm / 0.0254) * 1.378 * oz
    return k * dt ** 0.44 * area_mil2 ** 0.725

PUMP_I = 1.0   # ASSUMPTION: pump max current 1 A (change if your pump is bigger)
LOGIC5_I = 0.30  # relay coil ~90mA + LCD backlight ~20mA + LCD + sensor, rounded up

# (class name, nets, load current, chosen width, clearance, via dia, via drill, why)
CLASSES = [
    ("Default",   [],                      0.020, 0.25, 0.20, 0.8, 0.4,
     "Signal lines (A0, D7, LCD data) - only a few mA"),
    ("Power_5V",  ["+5V"],                 LOGIC5_I, 0.50, 0.25, 0.8, 0.4,
     "5V rail: relay coil + LCD + sensor ~0.3 A"),
    ("Power_9V",  ["+9V", "PUMP_SW"],      PUMP_I, 1.00, 0.30, 1.0, 0.5,
     "Battery -> relay COM, relay NO -> pump (pump current)"),
    ("Ground",    ["GND"],                 PUMP_I, 0.50, 0.25, 0.8, 0.4,
     "GND: pump return 1 A; also GND copper pour on bottom layer"),
]

# ----------------------------------------------------------------------------
# 2. Nets
# ----------------------------------------------------------------------------
NETS = ["", "GND", "+5V", "+9V", "PUMP_SW", "SENSOR_A0", "RELAY_IN",
        "LCD_RS", "LCD_E", "LCD_D4", "LCD_D5", "LCD_D6", "LCD_D7",
        "LCD_VO", "LCD_LED_A"]
NID = {n: i for i, n in enumerate(NETS)}

def u():
    return str(uuid.uuid4())

NS = uuid.UUID("6f1f2c0e-5a3b-4c7d-9e11-0a1b2c3d4e5f")
ROOT_UUID = str(uuid.uuid5(NS, "root-sheet"))
def sym_uuid(ref):
    return str(uuid.uuid5(NS, "symbol-" + ref))

def f(v):
    return ("%.4f" % v).rstrip("0").rstrip(".")

# ----------------------------------------------------------------------------
# 3. Footprint builder
# ----------------------------------------------------------------------------
class Pad:
    def __init__(self, num, x, y, net, func, shape="circle", size=1.7, drill=1.0):
        self.num, self.x, self.y = num, x, y
        self.net, self.func = net, func
        self.shape, self.size, self.drill = shape, size, drill

def fp_text_user(text, x, y, rot=0, size=0.8, layer="F.SilkS"):
    return ('    (fp_text user "%s" (at %s %s %s) (layer "%s")\n'
            '      (effects (font (size %s %s) (thickness 0.12)))\n'
            '      (tstamp %s)\n    )\n') % (text, f(x), f(y), f(rot), layer,
                                              f(size), f(size), u())

def line(x1, y1, x2, y2, layer="F.SilkS", w=0.15):
    return ('    (fp_line (start %s %s) (end %s %s) (stroke (width %s) (type solid)) '
            '(layer "%s") (tstamp %s))\n') % (f(x1), f(y1), f(x2), f(y2), f(w), layer, u())

def rect_lines(x1, y1, x2, y2, layer="F.SilkS", w=0.15):
    return (line(x1, y1, x2, y1, layer, w) + line(x2, y1, x2, y2, layer, w) +
            line(x2, y2, x1, y2, layer, w) + line(x1, y2, x1, y1, layer, w))

class Footprint:
    def __init__(self, ref, value, libname, x, y, pads, labels=(),
                 ref_at=(0, -3), outline=None, pad_attr="through_hole"):
        self.ref, self.value, self.libname = ref, value, libname
        self.x, self.y = OX + x, OY + y
        self.pads, self.labels = pads, labels
        self.ref_at, self.outline = ref_at, outline
        self.attr = pad_attr

    def bbox(self):
        xs1 = [p.x - p.size / 2 for p in self.pads]
        xs2 = [p.x + p.size / 2 for p in self.pads]
        ys1 = [p.y - p.size / 2 for p in self.pads]
        ys2 = [p.y + p.size / 2 for p in self.pads]
        x1, x2, y1, y2 = min(xs1), max(xs2), min(ys1), max(ys2)
        if self.outline:
            x1 = min(x1, self.outline[0]); y1 = min(y1, self.outline[1])
            x2 = max(x2, self.outline[2]); y2 = max(y2, self.outline[3])
        return (self.x + x1 - 0.25, self.y + y1 - 0.25,
                self.x + x2 + 0.25, self.y + y2 + 0.25)

    def render(self):
        s = '  (footprint "%s" (layer "F.Cu")\n' % self.libname
        s += '    (tstamp %s)\n    (at %s %s)\n' % (u(), f(self.x), f(self.y))
        s += '    (path "/%s")\n' % sym_uuid(self.ref)
        s += '    (attr %s)\n' % self.attr
        s += ('    (fp_text reference "%s" (at %s %s) (layer "F.SilkS")\n'
              '      (effects (font (size 0.9 0.9) (thickness 0.14)))\n'
              '      (tstamp %s)\n    )\n') % (self.ref, f(self.ref_at[0]), f(self.ref_at[1]), u())
        s += ('    (fp_text value "%s" (at 0 0) (layer "F.Fab") hide\n'
              '      (effects (font (size 1 1) (thickness 0.15)))\n'
              '      (tstamp %s)\n    )\n') % (self.value, u())
        if self.outline:
            s += rect_lines(*self.outline)
        for lbl in self.labels:
            s += fp_text_user(*lbl)
        # courtyard
        b = self.bbox()
        s += rect_lines(b[0] - self.x, b[1] - self.y, b[2] - self.x, b[3] - self.y,
                        layer="F.CrtYd", w=0.05)
        for p in self.pads:
            shape = "rect" if p.shape == "rect" else ("oval" if p.shape == "oval" else "circle")
            netpart = ""
            if p.net:
                netpart = ' (net %d "%s")' % (NID[p.net], p.net)
            s += ('    (pad "%s" thru_hole %s (at %s %s) (size %s %s) (drill %s) '
                  '(layers "*.Cu" "*.Mask")%s (pinfunction "%s") (pintype "passive") (tstamp %s))\n'
                  ) % (p.num, shape, f(p.x), f(p.y), f(p.size), f(p.size), f(p.drill),
                       netpart, p.func, u())
        s += '  )\n'
        return s

# ---- footprint factories ---------------------------------------------------
def header(ref, value, x, y, nets_funcs, horizontal, label_size=0.8, label_rot=None,
           label_off=2.6, ref_at=None, title=None):
    """1xN 2.54 mm pin header/socket. nets_funcs: list of (net, funcname, silk label)."""
    n = len(nets_funcs)
    pads, labels = [], []
    for i, (net, func, lbl) in enumerate(nets_funcs):
        px, py = (2.54 * i, 0) if horizontal else (0, 2.54 * i)
        pads.append(Pad(str(i + 1), px, py, net, func,
                        shape="rect" if i == 0 else "circle", size=1.7, drill=1.0))
        if lbl:
            if horizontal:
                rot = 90 if label_rot is None else label_rot
                labels.append((lbl, px, py + label_off if label_off > 0 else py + label_off, rot, label_size))
            else:
                labels.append((lbl, px + label_off, py, 0, label_size))
    if horizontal:
        outline = (-1.27, -1.27, 2.54 * (n - 1) + 1.27, 1.27)
    else:
        outline = (-1.27, -1.27, 1.27, 2.54 * (n - 1) + 1.27)
    if ref_at is None:
        ref_at = (0, -2.5) if horizontal else (0, -2.5)
    if title:
        labels = list(labels) + [title]
    return Footprint(ref, value, "Connector_PinHeader_2.54mm:PinHeader_1x%02d_P2.54mm" % n,
                     x, y, pads, labels, ref_at, outline)

def screw_terminal(ref, value, x, y, nets_funcs, titles=()):
    pads, labels = [], []
    for i, (net, func, lbl) in enumerate(nets_funcs):
        px = 5.08 * i
        pads.append(Pad(str(i + 1), px, 0, net, func, shape="rect" if i == 0 else "circle",
                        size=2.6, drill=1.4))
        labels.append((lbl, px, 3.6, 0, 0.8))
    labels += list(titles)
    outline = (-2.54, -4.2, 5.08 * (len(nets_funcs) - 1) + 2.54, 3.0)
    return Footprint(ref, value, "TerminalBlock:TerminalBlock_bornier-%d_P5.08mm" % len(nets_funcs),
                     x, y, pads, labels, (2.54, -5.3), outline)

# ----------------------------------------------------------------------------
# 4. Components & placement (coordinates in mm relative to board top-left)
# ----------------------------------------------------------------------------
FPS = []

# J1 : LCD 16x2 header (LCD pins 1..16), horizontal across the top edge
lcd_pins = [
    ("GND", "VSS", "GND"), ("+5V", "VDD", "5V"), ("LCD_VO", "VO", "VO"),
    ("LCD_RS", "RS", "RS"), ("GND", "RW", "RW"), ("LCD_E", "E", "E"),
    (None, "D0", "D0"), (None, "D1", "D1"), (None, "D2", "D2"), (None, "D3", "D3"),
    ("LCD_D4", "D4", "D4"), ("LCD_D5", "D5", "D5"), ("LCD_D6", "D6", "D6"),
    ("LCD_D7", "D7", "D7"), ("LCD_LED_A", "LED+", "A"), ("GND", "LED-", "K"),
]
FPS.append(header("J1", "LCD_16x2", 22, 9, lcd_pins, True, label_off=-3.2, ref_at=(19.05, 2.7),
                  title=("LCD 16x2", 19.05, -5.8, 0, 1.0)))

# RV1 : 10k contrast pot (3-pin in-line), below LCD pins 2..4
FPS.append(header("RV1", "10k_contrast", 24.54, 18,
                  [("+5V", "CW", "5V"), ("LCD_VO", "WIPER", "VO"), ("GND", "CCW", "GND")],
                  True, label_off=2.5, ref_at=(2.54, -2.5)))

# R1 : 220 ohm backlight resistor, vertical, under LCD pin 15 (A)
r1 = Footprint("R1", "220R", "Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P10.16mm_Horizontal",
               57.56, 17.0,
               [Pad("1", 0, 10.16, "+5V", "1", "circle", 1.8, 0.9),
                Pad("2", 0, 0, "LCD_LED_A", "2", "circle", 1.8, 0.9)],
               [("220R", 2.4, 5.08, 90, 0.8)], (3.4, 5.08),
               (-1.5, -1.5, 1.5, 11.66))
FPS.append(r1)

# J2 : Arduino header (vertical, left edge)
ard = [
    ("+5V", "5V", "5V"), ("GND", "GND", "GND"), ("SENSOR_A0", "A0", "A0"),
    ("RELAY_IN", "D7", "D7"), ("LCD_RS", "D12", "D12"), ("LCD_E", "D11", "D11"),
    ("LCD_D4", "D5", "D5"), ("LCD_D5", "D4", "D4"), ("LCD_D6", "D3", "D3"),
    ("LCD_D7", "D2", "D2"),
]
FPS.append(header("J2", "ARDUINO_UNO", 9, 18, ard, False, label_off=-3.6, ref_at=(0, -2.6),
                  title=("ARDUINO", 0, -5.0, 0, 1.0)))

# C1 : 100uF 10V electrolytic on 5V rail (steadies 5V when relay clicks)
FPS.append(Footprint("C1", "100uF/10V", "Capacitor_THT:CP_Radial_D6.3mm_P2.50mm",
                     22, 44,
                     [Pad("1", 0, 0, "+5V", "+", "rect", 1.8, 0.9),
                      Pad("2", 2.5, 0, "GND", "-", "circle", 1.8, 0.9)],
                     [("+", -2.2, 0, 0, 1.0)], (1.25, -4.4),
                     (-1.9, -3.4, 4.4, 3.4)))

# J3 : soil moisture sensor, bottom edge
FPS.append(header("J3", "SOIL_SENSOR", 10, 56,
                  [("+5V", "VCC", "VCC"), ("GND", "GND", "GND"), ("SENSOR_A0", "AO", "AO")],
                  True, label_off=2.7, ref_at=(2.54, -2.5),
                  title=("SOIL SENSOR", 2.54, 5.4, 0, 0.9)))

# J4 : relay module control (VCC / GND / IN)
FPS.append(header("J4", "RELAY_CTRL", 27, 56,
                  [("+5V", "VCC", "VCC"), ("GND", "GND", "GND"), ("RELAY_IN", "IN", "IN")],
                  True, label_off=2.7, ref_at=(2.54, -2.5),
                  title=("RELAY  VCC/GND/IN", 2.54, 5.4, 0, 0.9)))

# J5 : 9V battery in (GND, +9V)
FPS.append(screw_terminal("J5", "BAT_9V", 46, 56,
                          [("GND", "BAT-", "BAT-"), ("+9V", "BAT+", "BAT+")],
                          [("9V BATTERY", 2.54, 6.2, 0, 0.9)]))
# J6 : relay power contacts (COM = +9V, NO -> pump)
FPS.append(screw_terminal("J6", "RELAY_COM_NO", 60, 56,
                          [("+9V", "COM", "COM"), ("PUMP_SW", "NO", "NO")],
                          [("RELAY COM/NO", 2.54, 6.2, 0, 0.9)]))
# J7 : pump (PUMP_SW, GND)
FPS.append(screw_terminal("J7", "PUMP", 74, 56,
                          [("PUMP_SW", "PUMP+", "PUMP+"), ("GND", "PUMP-", "PUMP-")],
                          [("WATER PUMP", 2.54, 6.2, 0, 0.9)]))

# D1 : 1N4007 flyback diode across pump (cathode to PUMP+)
FPS.append(Footprint("D1", "1N4007", "Diode_THT:D_DO-41_SOD81_P7.62mm_Horizontal",
                     72, 44,
                     [Pad("1", 0, 0, "PUMP_SW", "K", "rect", 2.0, 1.0),
                      Pad("2", 7.62, 0, "GND", "A", "circle", 2.0, 1.0)],
                     [("K", -2.4, 0, 0, 0.8), ("A", 10.0, 0, 0, 0.8)], (3.81, -2.9),
                     (-1.0, -1.8, 8.62, 1.8)))

# Mounting holes (M3)
HOLES = [(4, 4), (BW - 4, 4), (4, BH - 4), (BW - 4, BH - 4)]
for i, (hx, hy) in enumerate(HOLES):
    FPS.append(Footprint("H%d" % (i + 1), "M3", "MountingHole:MountingHole_3.2mm_M3",
                         hx, hy, [], [], (0, -3.0), None, "exclude_from_pos_files"))

def mounting_hole_render(fp):
    s = '  (footprint "%s" (layer "F.Cu")\n' % fp.libname
    s += '    (tstamp %s)\n    (at %s %s)\n    (path "/%s")\n    (attr exclude_from_pos_files exclude_from_bom)\n' % (
        u(), f(fp.x), f(fp.y), sym_uuid(fp.ref))
    s += ('    (fp_text reference "%s" (at 0 -3) (layer "F.SilkS") hide\n'
          '      (effects (font (size 1 1) (thickness 0.15)))\n      (tstamp %s)\n    )\n') % (fp.ref, u())
    s += ('    (fp_text value "M3" (at 0 3) (layer "F.Fab") hide\n'
          '      (effects (font (size 1 1) (thickness 0.15)))\n      (tstamp %s)\n    )\n') % u()
    s += ('    (pad "" np_thru_hole circle (at 0 0) (size 3.2 3.2) (drill 3.2) '
          '(layers "*.Cu" "*.Mask") (tstamp %s))\n  )\n') % u()
    return s

# ----------------------------------------------------------------------------
# 5. Sanity checks on placement (courtyard overlap / inside board)
# ----------------------------------------------------------------------------
def overlap(a, b):
    return not (a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1])

boxes = [(fp.ref, fp.bbox()) for fp in FPS if fp.pads]
problems = []
for i in range(len(boxes)):
    r, b = boxes[i]
    if b[0] < OX + 0.5 or b[1] < OY + 0.5 or b[2] > OX + BW - 0.5 or b[3] > OY + BH - 0.5:
        problems.append("%s outside board margin: %s" % (r, [round(v, 1) for v in b]))
    for j in range(i + 1, len(boxes)):
        if overlap(b, boxes[j][1]):
            problems.append("courtyard overlap %s / %s" % (r, boxes[j][0]))
if problems:
    print("PLACEMENT PROBLEMS:")
    for p in problems:
        print("  ", p)
    sys.exit(1)

# ----------------------------------------------------------------------------
# 6. Notes text on the board (User.Comments layer)
# ----------------------------------------------------------------------------
rows = []
for name, nets, cur, width, clr, via, drill, why in CLASSES:
    need = ipc2221_width_mm(cur)
    cap = ipc2221_current(width)
    rows.append((name, nets, cur, need, width, cap, clr, why))

note_lines = ["TRACK WIDTH RULES (IPC-2221, 1oz Cu, 10C rise)"]
for name, nets, cur, need, width, cap, clr, why in rows:
    note_lines.append("%s: %.2fmm (min needed %.2fmm for %.2fA, safe up to %.1fA)" %
                      (name, width, need, cur, cap))
note_lines.append("Assumed pump current: %.1fA. Bigger pump -> widen Power_9V / GND" % PUMP_I)
note_text = "\\n".join(note_lines)

# ----------------------------------------------------------------------------
# 7. Write .kicad_pcb
# ----------------------------------------------------------------------------
LAYERS = '''  (layers
    (0 "F.Cu" signal)
    (31 "B.Cu" signal)
    (32 "B.Adhes" user "B.Adhesive")
    (33 "F.Adhes" user "F.Adhesive")
    (34 "B.Paste" user)
    (35 "F.Paste" user)
    (36 "B.SilkS" user "B.Silkscreen")
    (37 "F.SilkS" user "F.Silkscreen")
    (38 "B.Mask" user)
    (39 "F.Mask" user)
    (40 "Dwgs.User" user "User.Drawings")
    (41 "Cmts.User" user "User.Comments")
    (42 "Eco1.User" user "User.Eco1")
    (43 "Eco2.User" user "User.Eco2")
    (44 "Edge.Cuts" user)
    (45 "Margin" user)
    (46 "B.CrtYd" user "B.Courtyard")
    (47 "F.CrtYd" user "F.Courtyard")
    (48 "B.Fab" user)
    (49 "F.Fab" user)
    (50 "User.1" user)
    (51 "User.2" user)
  )
'''

pcb = '(kicad_pcb (version 20221018) (generator pcbnew)\n\n'
pcb += '  (general (thickness 1.6))\n\n  (paper "A4")\n'
pcb += LAYERS + '\n'
pcb += '  (setup\n    (pad_to_mask_clearance 0)\n    (pcbplotparams (layerselection 0x00010fc_ffffffff) '\
       '(plot_on_all_layers_selection 0x0000000_00000000) (disableapertmacros false) (usegerberextensions false) '\
       '(usegerberattributes true) (usegerberadvancedattributes true) (creategerberjobfile true) '\
       '(svguseinch false) (svgprecision 4) (excludeedgelayer true) (plotframeref false) (viasonmask false) '\
       '(mode 1) (useauxorigin false) (hpglpennumber 1) (hpglpenspeed 20) (hpglpendiameter 15.000000) '\
       '(dxfpolygonmode true) (dxfimperialunits true) (dxfusepcbnewfont true) (psnegative false) (psa4output false) '\
       '(plotreference true) (plotvalue true) (plotinvisibletext false) (sketchpadsonfab false) '\
       '(subtractmaskfromsilk false) (outputformat 1) (mirror false) (drillshape 1) (scaleselection 1) '\
       '(outputdirectory "gerber/"))\n  )\n\n'

for i, n in enumerate(NETS):
    pcb += '  (net %d "%s")\n' % (i, n)
pcb += '\n'

# board outline
x1, y1, x2, y2 = OX, OY, OX + BW, OY + BH
for (a, b, c, d) in [(x1, y1, x2, y1), (x2, y1, x2, y2), (x2, y2, x1, y2), (x1, y2, x1, y1)]:
    pcb += ('  (gr_line (start %s %s) (end %s %s) (stroke (width 0.1) (type default)) '
            '(layer "Edge.Cuts") (tstamp %s))\n') % (f(a), f(b), f(c), f(d), u())

# titles and notes
pcb += ('  (gr_text "AUTO PLANT WATERING v1" (at %s %s) (layer "F.SilkS") (tstamp %s)\n'
        '    (effects (font (size 1.4 1.4) (thickness 0.2)))\n  )\n') % (f(OX + 50), f(OY + 31), u())
pcb += ('  (gr_text "%s" (at %s %s) (layer "Cmts.User") (tstamp %s)\n'
        '    (effects (font (size 1.2 1.2) (thickness 0.15)) (justify left))\n  )\n') % (
            note_text, f(OX), f(OY + BH + 8), u())

for fp in FPS:
    pcb += (mounting_hole_render(fp) if not fp.pads else fp.render())

# GND copper pour on bottom layer (press B in pcbnew to fill after routing)
pcb += ('  (zone (net %d) (net_name "GND") (layer "B.Cu") (tstamp %s) (hatch edge 0.5)\n'
        '    (connect_pads (clearance 0.3))\n    (min_thickness 0.25) (filled_areas_thickness no)\n'
        '    (fill (thermal_gap 0.4) (thermal_bridge_width 0.5))\n'
        '    (polygon (pts (xy %s %s) (xy %s %s) (xy %s %s) (xy %s %s)))\n  )\n') % (
            NID["GND"], u(), f(x1 + 0.5), f(y1 + 0.5), f(x2 - 0.5), f(y1 + 0.5),
            f(x2 - 0.5), f(y2 - 0.5), f(x1 + 0.5), f(y2 - 0.5))
pcb += ')\n'

os.makedirs(OUT, exist_ok=True)
with open(os.path.join(OUT, NAME + ".kicad_pcb"), "w") as fh:
    fh.write(pcb)

# ----------------------------------------------------------------------------
# 8. Write .kicad_pro (net classes => track widths used by pcbnew AND Freerouting)
# ----------------------------------------------------------------------------
classes_json, patterns = [], []
for name, nets, cur, width, clr, via, drill, why in CLASSES:
    classes_json.append({
        "name": name, "clearance": clr, "track_width": width,
        "via_diameter": via, "via_drill": drill,
        "diff_pair_gap": 0.25, "diff_pair_via_gap": 0.25, "diff_pair_width": 0.2,
        "microvia_diameter": 0.3, "microvia_drill": 0.1,
        "wire_width": 6, "bus_width": 12, "line_style": 0,
        "pcb_color": "rgba(0, 0, 0, 0.000)", "schematic_color": "rgba(0, 0, 0, 0.000)",
    })
    for n in nets:
        patterns.append({"netclass": name, "pattern": n})

pro = {
    "board": {"design_settings": {
        "defaults": {"board_outline_line_width": 0.1, "copper_line_width": 0.2,
                     "silk_line_width": 0.15, "silk_text_size_h": 1.0,
                     "silk_text_size_v": 1.0, "silk_text_thickness": 0.15},
        "rules": {"min_clearance": 0.2, "min_copper_edge_clearance": 0.5,
                  "min_hole_clearance": 0.25, "min_hole_to_hole": 0.25,
                  "min_through_hole_diameter": 0.3, "min_track_width": 0.2,
                  "min_via_diameter": 0.6, "min_via_annular_width": 0.15,
                  "min_silk_clearance": 0.0},
        "track_widths": [0.0, 0.25, 0.5, 1.0, 1.5],
        "via_dimensions": [{"diameter": 0.0, "drill": 0.0},
                           {"diameter": 0.8, "drill": 0.4}, {"diameter": 1.0, "drill": 0.5}],
    }},
    "meta": {"filename": NAME + ".kicad_pro", "version": 1},
    "net_settings": {"classes": classes_json,
                     "meta": {"version": 2}, "net_colors": None,
                     "netclass_assignments": None, "netclass_patterns": patterns},
    "pcbnew": {"last_paths": {}, "page_layout_descr_file": ""},
    "sheets": [], "text_variables": {},
}
with open(os.path.join(OUT, NAME + ".kicad_pro"), "w") as fh:
    json.dump(pro, fh, indent=2)

# ----------------------------------------------------------------------------
# 9. Design notes
# ----------------------------------------------------------------------------
md = ["# Automatic Plant Watering PCB - Design Notes\n",
      "Board: %.0f x %.0f mm, 2 layers, 1.6 mm FR4, 1 oz copper. 4x M3 mounting holes.\n" % (BW, BH),
      "## Net connections\n",
      "| Net | Connects |", "|---|---|",
      "| +5V | J2.5V, J1.VDD, RV1.CW, R1.1, J3.VCC, J4.VCC, C1+ |",
      "| GND | J2.GND, J1.VSS/RW/LED-, RV1.CCW, J3.GND, J4.GND, J5.BAT-, J7.PUMP-, D1.A, C1- |",
      "| +9V | J5.BAT+ -> J6.COM |",
      "| PUMP_SW | J6.NO -> J7.PUMP+, D1.K |",
      "| SENSOR_A0 | J2.A0 - J3.AO |",
      "| RELAY_IN | J2.D7 - J4.IN |",
      "| LCD_RS / E / D4-D7 | J2.D12 / D11 / D5 / D4 / D3 / D2 -> J1 pins 4 / 6 / 11 / 12 / 13 / 14 |",
      "| LCD_VO | RV1 wiper - J1.VO |",
      "| LCD_LED_A | R1.2 - J1.A (via 220R from 5V) |\n",
      "## Track widths (IPC-2221, external layer, 1 oz, 10 C rise)\n",
      "| Class | Nets | Design current | Min width needed | Width used | Safe current at that width |",
      "|---|---|---|---|---|---|"]
for name, nets, cur, need, width, cap, clr, why in rows:
    md.append("| %s | %s | %.2f A | %.2f mm | **%.2f mm** | %.1f A |" %
              (name, ", ".join(nets) if nets else "all other signals", cur, need, width, cap))
md += ["", "Pump current is assumed to be %.1f A. Check the pump's label; if it draws more, "
       "raise Power_9V and Ground widths in Board Setup > Net Classes." % PUMP_I, ""]
with open(os.path.join(OUT, "DESIGN_NOTES.md"), "w") as fh:
    fh.write("\n".join(md))


# ----------------------------------------------------------------------------
# 10. Schematic (.kicad_sch) + project symbol library (.kicad_sym) + sym-lib-table
# ----------------------------------------------------------------------------
LIB = "watering"
SCH_POS = {   # ref: (x, y) symbol origin on A3 sheet, mm (multiples of 2.54)
    "J2": (63.5, 50.8), "J3": (63.5, 109.22), "J4": (63.5, 142.24),
    "J1": (152.4, 50.8), "RV1": (152.4, 114.3), "R1": (152.4, 144.78), "C1": (152.4, 172.72),
    "J5": (241.3, 50.8), "J6": (241.3, 81.28), "J7": (241.3, 111.76), "D1": (241.3, 142.24),
    "H1": (330.2, 50.8), "H2": (330.2, 76.2), "H3": (330.2, 101.6), "H4": (330.2, 127.0),
}
FONT = "(effects (font (size 1.27 1.27)))"
FONT_H = "(effects (font (size 1.27 1.27)) hide)"

def lib_symbol_body(fp, prefix=""):
    """Return the (symbol ...) text for one component. prefix = 'watering:' when embedded."""
    n = len(fp.pads)
    refletter = "".join(c for c in fp.ref if c.isalpha())
    bottom = -2.54 * max(n - 1, 0) - 2.54
    t = '(symbol "%s%s" (pin_names (offset 1.016)) (in_bom %s) (on_board yes)\n' % (
        prefix, fp.ref, "yes" if n else "no")
    t += '  (property "Reference" "%s" (at 0 5.08 0) %s)\n' % (refletter, FONT)
    t += '  (property "Value" "%s" (at 0 %s 0) %s)\n' % (fp.value, f(bottom - 2.54), FONT)
    t += '  (property "Footprint" "%s" (at 0 0 0) %s)\n' % (fp.libname, FONT_H)
    t += '  (property "Datasheet" "~" (at 0 0 0) %s)\n' % FONT_H
    t += '  (symbol "%s_0_1"\n' % fp.ref
    if n:
        t += ('    (rectangle (start -7.62 2.54) (end 5.08 %s) '
              '(stroke (width 0.254) (type default)) (fill (type background)))\n') % f(bottom)
    else:
        t += '    (circle (center 0 0) (radius 2.54) (stroke (width 0.254) (type default)) (fill (type none)))\n'
    t += '  )\n  (symbol "%s_1_1"\n' % fp.ref
    for i, p in enumerate(fp.pads):
        t += ('    (pin passive line (at -10.16 %s 0) (length 2.54) (name "%s" %s) (number "%s" %s))\n'
              ) % (f(-2.54 * i), p.func, FONT, p.num, FONT)
    t += '  )\n)\n'
    return t

parts = [fp for fp in FPS]

# project-local symbol library
lib = '(kicad_symbol_lib (version 20220914) (generator eeschema)\n'
for fp in parts:
    lib += lib_symbol_body(fp)
lib += ')\n'
with open(os.path.join(OUT, LIB + ".kicad_sym"), "w") as fh:
    fh.write(lib)
with open(os.path.join(OUT, "sym-lib-table"), "w") as fh:
    fh.write('(sym_lib_table\n  (version 7)\n  (lib (name "%s")(type "KiCad")(uri "${KIPRJMOD}/%s.kicad_sym")(options "")(descr "Project symbols"))\n)\n' % (LIB, LIB))

sch = '(kicad_sch (version 20230121) (generator eeschema)\n\n  (uuid %s)\n\n  (paper "A3")\n\n' % ROOT_UUID
sch += ('  (title_block\n    (title "Automatic Plant Watering System")\n    (date "2026-10-31")\n'
        '    (rev "1")\n    (comment 1 "Arduino Uno + soil sensor + relay + 16x2 LCD")\n  )\n\n')
sch += '  (lib_symbols\n'
for fp in parts:
    sch += "".join("    " + ln + "\n" for ln in lib_symbol_body(fp, LIB + ":").rstrip("\n").split("\n"))
sch += '  )\n\n'

def sch_pt(x, y):
    return "%s %s" % (f(x), f(y))

body = ""
for fp in parts:
    X, Y = SCH_POS[fp.ref]
    n = len(fp.pads)
    sid = sym_uuid(fp.ref)
    bottom_y = Y + 2.54 * max(n - 1, 0) + 2.54
    body += '  (symbol (lib_id "%s:%s") (at %s %s 0) (unit 1)\n' % (LIB, fp.ref, f(X), f(Y))
    body += '    (in_bom %s) (on_board yes) (dnp no) (fields_autoplaced)\n    (uuid %s)\n' % (
        "yes" if n else "no", sid)
    body += '    (property "Reference" "%s" (at %s %s 0) %s)\n' % (fp.ref, f(X - 1.27), f(Y - 5.08), FONT)
    body += '    (property "Value" "%s" (at %s %s 0) %s)\n' % (fp.value, f(X - 1.27), f(bottom_y + 2.54), FONT)
    body += '    (property "Footprint" "%s" (at %s %s 0) %s)\n' % (fp.libname, f(X), f(Y), FONT_H)
    body += '    (property "Datasheet" "~" (at %s %s 0) %s)\n' % (f(X), f(Y), FONT_H)
    for p in fp.pads:
        body += '    (pin "%s" (uuid %s))\n' % (p.num, u())
    body += ('    (instances (project "%s" (path "/%s" (reference "%s") (unit 1))))\n  )\n' % (
        NAME, ROOT_UUID, fp.ref))
    # wires + labels / no-connects
    for i, p in enumerate(fp.pads):
        px, py = X - 10.16, Y + 2.54 * i
        if p.net is None:
            body += '  (no_connect (at %s) (uuid %s))\n' % (sch_pt(px, py), u())
            continue
        ex = px - 5.08
        body += ('  (wire (pts (xy %s) (xy %s)) (stroke (width 0) (type default)) (uuid %s))\n'
                 ) % (sch_pt(px, py), sch_pt(ex, py), u())
        body += ('  (label "%s" (at %s 180) (fields_autoplaced)\n'
                 '    (effects (font (size 1.27 1.27)) (justify right bottom)) (uuid %s))\n'
                 ) % (p.net, sch_pt(ex, py), u())
sch += body

notes = ("NOTES\\n"
         "1. Nets connect by label name (GND, +5V, +9V, PUMP_SW ...). Same names exist on the PCB.\\n"
         "2. 9V path: BAT+ -> relay COM; relay NO -> pump +; pump - -> BAT-. D1 is a flyback diode across the pump.\\n"
         "3. Arduino powered by USB. Pump battery GND is common with Arduino GND (J2.GND).\\n"
         "4. LCD pins D0-D3 unused (4-bit mode). RW tied to GND.\\n"
         "5. Track widths: signal 0.25mm, 5V 0.5mm, 9V/pump 1.0mm, GND 0.5mm + bottom pour (see DESIGN_NOTES.md).")
sch += ('  (text "%s" (at 30.48 215.9 0)\n    (effects (font (size 1.8 1.8)) (justify left bottom))\n    (uuid %s)\n  )\n\n'
        ) % (notes, u())
sch += '  (sheet_instances\n    (path "/" (page "1"))\n  )\n)\n'
with open(os.path.join(OUT, NAME + ".kicad_sch"), "w") as fh:
    fh.write(sch)

print("OK ->", OUT)
for r in rows:
    print("  %-9s width %.2f  needs %.2f for %.2fA  (safe %.1fA)" % (r[0], r[4], r[3], r[2], r[5]))
