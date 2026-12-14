"""
HVAC symbol library.

Every symbol is described at size 1 around the point (0, 0).
One unit is about one inch of real size (a standard duct is 12 units wide).
The program multiplies by the symbol size and turns it by the rotation when placing it.

Shapes use the same format as the drawing code:
  ("polyline", [(x, y), ...], closed)
  ("circle", x, y, radius)
  ("text", x, y, text, height)       (x, y = bottom-left of the text)
"""

import math


# ---------------------------------------------------------------------------
# Library layout: categories and the symbols in each one
# ---------------------------------------------------------------------------
SYMBOL_CATEGORIES = {
    "Air terminals": [
        "Supply diffuser", "Return grille", "Exhaust grille", "Round diffuser", "Slot diffuser",
    ],
    "Dampers": [
        "Volume damper", "Fire damper", "Smoke damper", "Fire/smoke damper",
        "Backdraft damper", "Motorized damper",
    ],
    "Transitions and fittings": [
        "Reducer (concentric)", "Enlarger (concentric)", "Eccentric reducer",
        "Flexible connection", "Access door",
    ],
    "Air intakes and outlets": [
        "Fresh air intake (louvre)", "Bird screen (wire mesh)", "Rain hood", "Roof cowl (exhaust)",
    ],
    "Fans and equipment": [
        "Supply fan", "Return fan", "Exhaust fan", "Air handling unit (AHU)",
        "Fan coil unit (FCU)", "VAV box", "Heating coil", "Cooling coil",
        "Air filter", "Silencer (sound attenuator)",
    ],
    "Controls and sensors": [
        "Thermostat", "Humidistat", "Temperature sensor", "Pressure sensor", "CO2 sensor",
    ],
    "Airflow and markers": [
        "Airflow arrow", "Duct rises (up)", "Duct drops (down)",
    ],
}

SYMBOL_CATEGORY = {name: cat for cat, names in SYMBOL_CATEGORIES.items() for name in names}


# ---------------------------------------------------------------------------
# Small shape helpers
# ---------------------------------------------------------------------------
def _rect(x0, y0, x1, y1):
    return ("polyline", [(x0, y0), (x1, y0), (x1, y1), (x0, y1)], True)


def _line(*pts):
    return ("polyline", list(pts), False)


def _poly(pts, closed=False):
    return ("polyline", list(pts), closed)


def _circle(x, y, r):
    return ("circle", x, y, r)


def _text(x, y, s, h):
    return ("text", x, y, s, h)


def _label(s, height, cx=0.0, cy=0.0):
    """Text centred on (cx, cy), roughly."""
    return _text(cx - 0.3 * height * len(s), cy - 0.35 * height, s, height)


def _arrow(x0, y0, x1, y1, head=2.5):
    """A line with an arrow head at (x1, y1)."""
    ang = math.atan2(y1 - y0, x1 - x0)
    out = [_line((x0, y0), (x1, y1))]
    for turn in (math.radians(150), math.radians(-150)):
        out.append(_line((x1, y1), (x1 + head * math.cos(ang + turn), y1 + head * math.sin(ang + turn))))
    return out


# ---------------------------------------------------------------------------
# Air terminals
# ---------------------------------------------------------------------------
def _supply(s):
    h = 6 * s
    return [_rect(-h, -h, h, h), _line((-h, -h), (h, h)), _line((-h, h), (h, -h))]


def _return(s):
    h = 6 * s
    return [_rect(-h, -h, h, h)] + [_line((-h, f * h), (h, f * h)) for f in (-0.5, 0.0, 0.5)]


def _exhaust_grille(s):
    h = 6 * s
    return [_rect(-h, -h, h, h)] + [_line((f * h, -h), (f * h, h)) for f in (-0.5, 0.0, 0.5)]


def _round_diffuser(s):
    return [_circle(0, 0, 6 * s), _circle(0, 0, 3 * s)]


def _slot_diffuser(s):
    return [_rect(-12 * s, -2 * s, 12 * s, 2 * s), _line((-12 * s, 0), (12 * s, 0))]


# ---------------------------------------------------------------------------
# Dampers (square box, code letters underneath)
# ---------------------------------------------------------------------------
def _damper(code, inner):
    def build(s):
        h = 6 * s
        return [_rect(-h, -h, h, h)] + inner(s, h) + [_label(code, 3.5 * s, 0, -h - 4 * s)]
    return build


_volume_damper = _damper("VD", lambda s, h: [_line((-h, -h), (h, h))])
_fire_damper = _damper("FD", lambda s, h: [_line((-h, 0), (h, 0))])
_smoke_damper = _damper("SD", lambda s, h: [_line((-h, -h / 2), (h, -h / 2)), _line((-h, h / 2), (h, h / 2))])
_fire_smoke_damper = _damper("FSD", lambda s, h: [
    _line((-h, 0), (h, 0)), _line((-h, -h / 2), (h, -h / 2)), _line((-h, h / 2), (h, h / 2))])
_backdraft_damper = _damper("BD", lambda s, h: [_line((-h, -h * 0.8), (h * 0.6, h * 0.8))])


def _motorized_damper(s):
    h = 6 * s
    return [
        _rect(-h, -h, h, h),
        _line((-h, -h), (h, h)),
        _line((0, h), (0, h + 1.5 * s)),
        _circle(0, h + 4 * s, 2.5 * s),
        _label("M", 3 * s, 0, h + 4 * s),
        _label("MD", 3.5 * s, 0, -h - 4 * s),
    ]


# ---------------------------------------------------------------------------
# Transitions and fittings (flow arrow shows the air direction)
# ---------------------------------------------------------------------------
def _reducer(s):
    return [_poly([(-12 * s, -6 * s), (12 * s, -3 * s), (12 * s, 3 * s), (-12 * s, 6 * s)], True)] \
        + _arrow(-8 * s, 0, 8 * s, 0, 2 * s)


def _enlarger(s):
    return [_poly([(-12 * s, -3 * s), (12 * s, -6 * s), (12 * s, 6 * s), (-12 * s, 3 * s)], True)] \
        + _arrow(-8 * s, 0, 8 * s, 0, 2 * s)


def _eccentric(s):
    return [_poly([(-12 * s, 6 * s), (12 * s, 6 * s), (12 * s, -3 * s), (-12 * s, -6 * s)], True)] \
        + _arrow(-8 * s, 0, 8 * s, 0, 2 * s)


def _flex(s):
    xs = [-8, -6, -4, -2, 0, 2, 4, 6, 8]
    top = [(x * s, (6 + (2 if i % 2 else 0)) * s) for i, x in enumerate(xs)]
    bottom = [(x * s, -(6 + (2 if i % 2 else 0)) * s) for i, x in enumerate(xs)]
    return [_line((-8 * s, -6 * s), (-8 * s, 6 * s)), _line((8 * s, -6 * s), (8 * s, 6 * s)),
            _poly(top), _poly(bottom)]


def _access_door(s):
    h = 4 * s
    return [_rect(-h, -h, h, h), _line((-h, -h), (h, h)), _label("AD", 3 * s, 0, -h - 3.5 * s)]


# ---------------------------------------------------------------------------
# Air intakes and outlets
# ---------------------------------------------------------------------------
def _louvre(s):
    return [_rect(-12 * s, -5 * s, 12 * s, 5 * s)] + \
        [_line((x * s, -5 * s), ((x + 4) * s, 5 * s)) for x in (-10, -5, 0, 5)]


def _bird_screen(s):
    return [_rect(-12 * s, -6 * s, 12 * s, 6 * s)] + \
        [_line((x * s, -6 * s), (x * s, 6 * s)) for x in (-8, -4, 0, 4, 8)] + \
        [_line((-12 * s, y * s), (12 * s, y * s)) for y in (-3, 0, 3)]


def _rain_hood(s):
    return [_poly([(-12 * s, -4 * s), (0, 6 * s), (12 * s, -4 * s)]), _line((-12 * s, -4 * s), (12 * s, -4 * s))]


def _roof_cowl(s):
    return [_rect(-6 * s, -6 * s, 6 * s, 6 * s),
            _poly([(-8 * s, 6 * s), (0, 12 * s), (8 * s, 6 * s)]),
            _line((-8 * s, 6 * s), (8 * s, 6 * s))]


# ---------------------------------------------------------------------------
# Fans and equipment
# ---------------------------------------------------------------------------
def _supply_fan(s):
    return [_circle(0, 0, 7 * s), _poly([(-3 * s, -3 * s), (4 * s, 0), (-3 * s, 3 * s)], True),
            _label("SF", 3.5 * s, 0, -11 * s)]


def _return_fan(s):
    return [_circle(0, 0, 7 * s), _poly([(3 * s, -3 * s), (-4 * s, 0), (3 * s, 3 * s)], True),
            _label("RF", 3.5 * s, 0, -11 * s)]


def _exhaust_fan(s):
    return [_circle(0, 0, 7 * s), _label("EF", 4.5 * s)]


def _ahu(s):
    return [_rect(-20 * s, -10 * s, 20 * s, 10 * s), _label("AHU", 6 * s)]


def _fcu(s):
    return [_rect(-12 * s, -6 * s, 12 * s, 6 * s), _label("FCU", 4.5 * s)]


def _vav(s):
    return [_rect(-8 * s, -5 * s, 8 * s, 5 * s), _label("VAV", 4 * s)]


def _coil(code):
    def build(s):
        return [_rect(-3 * s, -6 * s, 3 * s, 6 * s)] + \
            [_line((-3 * s, y * s), (3 * s, y * s)) for y in (-4, 0, 4)] + \
            [_label(code, 3.5 * s, 0, -9 * s)]
    return build


def _filter(s):
    return [_rect(-3 * s, -6 * s, 3 * s, 6 * s),
            _poly([(-2 * s, -6 * s), (2 * s, -4 * s), (-2 * s, -2 * s), (2 * s, 0),
                   (-2 * s, 2 * s), (2 * s, 4 * s), (-2 * s, 6 * s)]),
            _label("F", 3.5 * s, 0, -9 * s)]


def _silencer(s):
    return [_rect(-12 * s, -6 * s, 12 * s, 6 * s)] + [_line((x * s, -6 * s), (x * s, 6 * s)) for x in (-6, -2, 2, 6)]


# ---------------------------------------------------------------------------
# Controls and sensors (circle with a letter code)
# ---------------------------------------------------------------------------
def _sensor(code, height):
    def build(s):
        return [_circle(0, 0, 5 * s), _label(code, height * s)]
    return build


# ---------------------------------------------------------------------------
# Airflow and markers
# ---------------------------------------------------------------------------
def _airflow(s):
    return _arrow(-12 * s, 0, 12 * s, 0, 3 * s)


def _duct_rises(s):
    return [_circle(0, 0, 5 * s), _label("UP", 3.5 * s)]


def _duct_drops(s):
    return [_circle(0, 0, 5 * s), _label("DN", 3.5 * s)]


BUILDERS = {
    "Supply diffuser": _supply,
    "Return grille": _return,
    "Exhaust grille": _exhaust_grille,
    "Round diffuser": _round_diffuser,
    "Slot diffuser": _slot_diffuser,

    "Volume damper": _volume_damper,
    "Fire damper": _fire_damper,
    "Smoke damper": _smoke_damper,
    "Fire/smoke damper": _fire_smoke_damper,
    "Backdraft damper": _backdraft_damper,
    "Motorized damper": _motorized_damper,

    "Reducer (concentric)": _reducer,
    "Enlarger (concentric)": _enlarger,
    "Eccentric reducer": _eccentric,
    "Flexible connection": _flex,
    "Access door": _access_door,

    "Fresh air intake (louvre)": _louvre,
    "Bird screen (wire mesh)": _bird_screen,
    "Rain hood": _rain_hood,
    "Roof cowl (exhaust)": _roof_cowl,

    "Supply fan": _supply_fan,
    "Return fan": _return_fan,
    "Exhaust fan": _exhaust_fan,
    "Air handling unit (AHU)": _ahu,
    "Fan coil unit (FCU)": _fcu,
    "VAV box": _vav,
    "Heating coil": _coil("HC"),
    "Cooling coil": _coil("CC"),
    "Air filter": _filter,
    "Silencer (sound attenuator)": _silencer,

    "Thermostat": _sensor("T", 5.5),
    "Humidistat": _sensor("H", 5.5),
    "Temperature sensor": _sensor("TS", 4.0),
    "Pressure sensor": _sensor("PS", 4.0),
    "CO2 sensor": _sensor("CO2", 3.2),

    "Airflow arrow": _airflow,
    "Duct rises (up)": _duct_rises,
    "Duct drops (down)": _duct_drops,
}


# ---------------------------------------------------------------------------
# Functions the rest of the program uses
# ---------------------------------------------------------------------------
def transform_shapes(shapes, x, y, rot_deg=0.0, scale=1.0):
    """Scale, turn and move library shapes so they sit at (x, y)."""
    a = math.radians(rot_deg)
    c, sn = math.cos(a), math.sin(a)

    def T(px, py):
        X, Y = px * scale, py * scale
        return (x + X * c - Y * sn, y + X * sn + Y * c)

    out = []
    for sh in shapes:
        kind = sh[0]
        if kind == "polyline":
            out.append(("polyline", [T(px, py) for px, py in sh[1]], sh[2]))
        elif kind == "circle":
            cx, cy = T(sh[1], sh[2])
            out.append(("circle", cx, cy, sh[3] * scale))
        elif kind == "text":
            tx, ty = T(sh[1], sh[2])
            out.append(("text", tx, ty, sh[3], sh[4] * scale))
    return out


def symbol_primitives(name, x, y, scale=1.0, rot=0.0):
    if name not in BUILDERS:
        return []
    return transform_shapes(BUILDERS[name](1.0), x, y, rot, scale)


def symbol_layer(name):
    """Controls and sensors go on the CONTROLS layer, everything else on EQUIPMENT."""
    return "CONTROLS" if SYMBOL_CATEGORY.get(name) == "Controls and sensors" else "EQUIPMENT"


def library_json():
    """Everything the web page needs to draw the library (size 1, no rotation)."""
    return {
        "categories": SYMBOL_CATEGORIES,
        "shapes": {name: BUILDERS[name](1.0) for name in BUILDERS},
    }


# Layout of the printable library sheet (inches)
CELL_W, CELL_H, COLS, HEADING_H = 70.0, 64.0, 5, 9.0
LABEL_H = 3.2


def library_sheet():
    """Drawing objects that make a printable picture of the whole library."""
    ents = []
    t = 0.0
    for cat, names in SYMBOL_CATEGORIES.items():
        ents.append({"kind": "text", "layer": "ANNOTATION", "pts": [[0.0, -t - 6.0]],
                     "text": cat, "height": 6.0})
        t += HEADING_H + 4
        for i, name in enumerate(names):
            col, row = i % COLS, i // COLS
            left = col * CELL_W
            top = -(t + row * CELL_H)
            cx = left + CELL_W / 2
            cy = top - 26
            ents.append({"kind": "symbol", "layer": symbol_layer(name), "pts": [[cx, cy]],
                         "symbol": name, "scale": 1.0, "rot": 0.0})
            ents.append({"kind": "text", "layer": "ANNOTATION",
                         "pts": [[cx - 0.3 * LABEL_H * len(name), top - 56]],
                         "text": name, "height": LABEL_H})
        rows = -(-len(names) // COLS)
        t += rows * CELL_H + 6
    return ents
