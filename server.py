"""
HVAC Draw & Review - local server
=================================
This program runs only on YOUR computer (address 127.0.0.1).
Start it with START HVAC CAD.bat. It opens the drawing app in your web browser.

It does three jobs:
  - serves the drawing page (web/index.html)
  - turns your drawing into DXF, DWG and PNG files
  - reads DXF / DWG files you open
"""

import glob
import io
import json
import math
import os
import shutil
import subprocess
import tempfile
import threading
import traceback
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

import ezdxf
from ezdxf import units as dxf_units
from matplotlib.figure import Figure
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.patches import Circle as MplCircle

import hvac_symbols as lib


APP_DIR = os.path.dirname(os.path.abspath(__file__))
WEB_DIR = os.path.join(APP_DIR, "web")
SETTINGS_FILE = os.path.join(APP_DIR, "settings.json")
HOST = "127.0.0.1"
PORT = 8765

# name -> AutoCAD colour number and the colour shown on screen and in PNG
DEFAULT_LAYERS = {
    "DUCT-SUPPLY": (5, "#1565c0"),
    "DUCT-RETURN": (3, "#2e7d32"),
    "DUCT-EXHAUST": (30, "#ef6c00"),
    "EQUIPMENT": (6, "#8e24aa"),
    "CONTROLS": (1, "#c62828"),
    "ANNOTATION": (7, "#000000"),
    "REVIEW": (2, "#f9a825"),
}
ACI_HEX = {1: "#c62828", 2: "#f9a825", 3: "#2e7d32", 4: "#00838f",
           5: "#1565c0", 6: "#8e24aa", 7: "#000000"}

DWG_HELP = (
    "DWG needs one free helper program: the ODA File Converter.\n\n"
    "1. Search the internet for \"ODA File Converter\" and install it (free, Windows).\n"
    "2. In this program, open the Settings tab on the left and press \"Search automatically\". "
    "If it is not found, paste the path to ODAFileConverter.exe and press \"Save path\".\n"
    "3. Try again.\n\n"
    "Until then, Save DXF works. Open the DXF in AutoCAD and choose "
    "File > Save As > AutoCAD Drawing (*.dwg)."
)


# ---------------------------------------------------------------------------
# Settings and the ODA converter
# ---------------------------------------------------------------------------
def load_settings():
    try:
        with open(SETTINGS_FILE, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_settings(settings):
    with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
        json.dump(settings, f, indent=2)


def find_oda(settings):
    saved = settings.get("oda_path")
    if saved and os.path.exists(saved):
        return saved
    patterns = [
        r"C:\Program Files\ODA\ODAFileConverter*\ODAFileConverter.exe",
        r"C:\Program Files (x86)\ODA\ODAFileConverter*\ODAFileConverter.exe",
    ]
    for pattern in patterns:
        hits = sorted(glob.glob(pattern))
        if hits:
            return hits[-1]
    return None


def convert_with_oda(oda_exe, src_path, out_type, dest_path):
    """Convert one drawing with the ODA File Converter and copy the result to dest_path."""
    tmp = tempfile.mkdtemp(prefix="hvac_oda_")
    try:
        in_dir = os.path.join(tmp, "in")
        out_dir = os.path.join(tmp, "out")
        os.makedirs(in_dir)
        os.makedirs(out_dir)
        ext = os.path.splitext(src_path)[1].lower()
        shutil.copyfile(src_path, os.path.join(in_dir, "drawing" + ext))
        subprocess.run([oda_exe, in_dir, out_dir, "ACAD2018", out_type, "0", "1"],
                       capture_output=True, text=True, timeout=300)
        found = glob.glob(os.path.join(out_dir, "*." + out_type.lower()))
        if not found:
            raise RuntimeError("The ODA File Converter did not create the file. "
                               "Check that it is installed correctly (Settings tab).")
        shutil.copyfile(found[0], dest_path)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ---------------------------------------------------------------------------
# Geometry: turns each drawing object into simple lines, circles and text
# ---------------------------------------------------------------------------
def _pts(e):
    return [(float(p[0]), float(p[1])) for p in e.get("pts", [])]


def dedupe(points):
    out = []
    for p in points:
        if not out or out[-1] != p:
            out.append(p)
    return out


def duct_primitives(pts, width):
    """Two offset lines either side of the duct centre line, mitred at the bends."""
    if len(pts) < 2:
        return []
    half = width / 2.0
    n = len(pts)
    normals = []
    for i in range(n - 1):
        (x1, y1), (x2, y2) = pts[i], pts[i + 1]
        dx, dy = x2 - x1, y2 - y1
        length = math.hypot(dx, dy) or 1e-9
        normals.append((-dy / length, dx / length))
    left, right = [], []
    for i in range(n):
        if i == 0:
            nx, ny = normals[0]
            mult = 1.0
        elif i == n - 1:
            nx, ny = normals[-1]
            mult = 1.0
        else:
            n1, n2 = normals[i - 1], normals[i]
            mx, my = n1[0] + n2[0], n1[1] + n2[1]
            ml = math.hypot(mx, my)
            if ml < 1e-9:
                nx, ny = n1
                mult = 1.0
            else:
                nx, ny = mx / ml, my / ml
                cos_half = nx * n1[0] + ny * n1[1]
                mult = 1.0 / max(cos_half, 0.2)
        px, py = pts[i]
        d = half * mult
        left.append((px + nx * d, py + ny * d))
        right.append((px - nx * d, py - ny * d))
    return [("polyline", left, False), ("polyline", right, False)]


def dimension_primitives(p1, p2, offset, text_height=4.0, text_override=None):
    """Linear dimension: extension lines, dimension line with ticks, and the length text."""
    import math
    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
    L = math.hypot(dx, dy)
    if L < 1e-9:
        return []
    ux, uy = dx / L, dy / L            # along the measured line
    nx, ny = -uy, ux                   # perpendicular (the side the dimension sits on)
    off = float(offset)
    s = 1.0 if off >= 0 else -1.0
    gap, ext, tick = 1.0, 2.0, 1.5     # gap from the object, extension past the dim line, tick size
    def at(p, d):
        return (p[0] + nx * d, p[1] + ny * d)
    a, b = at(p1, off), at(p2, off)
    prims = [
        ("polyline", [at(p1, gap * s), at(p1, off + ext * s)], False),   # extension line 1
        ("polyline", [at(p2, gap * s), at(p2, off + ext * s)], False),   # extension line 2
        ("polyline", [a, b], False),                                     # dimension line
    ]
    # 45-degree architectural ticks at both ends
    tx, ty = (ux + nx) * tick / math.sqrt(2), (uy + ny) * tick / math.sqrt(2)
    for (x, y) in (a, b):
        prims.append(("polyline", [(x - tx, y - ty), (x + tx, y + ty)], False))
    mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
    txt = text_override if text_override else f"{L:.1f}\""
    prims.append(("text", mx + nx * text_height * 0.4, my + ny * text_height * 0.4, txt, text_height))
    return prims


def entity_primitives(e):
    kind = e.get("kind")
    pts = _pts(e)
    if kind in ("line", "polyline"):
        return [("polyline", pts, bool(e.get("closed")))] if pts else []
    if kind == "dimension" and len(pts) >= 2:
        return dimension_primitives(pts[0], pts[1], float(e.get("offset", 12)),
                                    float(e.get("textHeight", 4)))
    if kind == "circle" and pts:
        return [("circle", pts[0][0], pts[0][1], float(e.get("r", 0)))]
    if kind == "duct":
        return duct_primitives(pts, float(e.get("width", 12)))
    if kind == "text" and pts:
        return [("text", pts[0][0], pts[0][1], str(e.get("text", "")), float(e.get("height", 6)))]
    if kind == "symbol" and pts:
        return lib.symbol_primitives(e.get("symbol", ""), pts[0][0], pts[0][1],
                                     float(e.get("scale", 1)), float(e.get("rot", 0)))
    if kind == "comment" and pts:
        x, y = pts[0]
        return [("circle", x, y, 1.5), ("text", x + 3, y + 3, str(e.get("text", "")), 4.0)]
    return []


def bbox_of(prims):
    xs, ys = [], []
    for p in prims:
        if p[0] == "polyline":
            xs += [q[0] for q in p[1]]
            ys += [q[1] for q in p[1]]
        elif p[0] == "circle":
            xs += [p[1] - p[3], p[1] + p[3]]
            ys += [p[2] - p[3], p[2] + p[3]]
        elif p[0] == "text":
            xs += [p[1], p[1] + 0.6 * p[4] * max(len(p[3]), 1)]
            ys += [p[2], p[2] + p[4]]
    if not xs:
        return None
    return min(xs), min(ys), max(xs), max(ys)


# ---------------------------------------------------------------------------
# Writing DXF, PNG
# ---------------------------------------------------------------------------
def _ensure_layer(doc, name, aci=7):
    if not doc.layers.has_entry(name):
        doc.layers.add(name, color=aci if 0 < aci < 256 else 7)


def build_dxf(entities, layers):
    doc = ezdxf.new("R2013")
    doc.units = dxf_units.IN
    for name, info in layers.items():
        _ensure_layer(doc, name, int(info.get("aci", 7)))
    msp = doc.modelspace()
    for e in entities:
        layer = str(e.get("layer", "0"))
        _ensure_layer(doc, layer)
        for prim in entity_primitives(e):
            if prim[0] == "polyline":
                if len(prim[1]) >= 2:
                    msp.add_lwpolyline(prim[1], close=prim[2], dxfattribs={"layer": layer})
            elif prim[0] == "circle":
                if prim[3] > 0:
                    msp.add_circle((prim[1], prim[2]), prim[3], dxfattribs={"layer": layer})
            elif prim[0] == "text":
                if prim[3]:
                    msp.add_text(prim[3], dxfattribs={"layer": layer, "height": prim[4]}) \
                        .set_placement((prim[1], prim[2]))
    return doc


def dxf_bytes(entities, layers):
    tmp = tempfile.mkdtemp(prefix="hvac_dxf_")
    try:
        path = os.path.join(tmp, "drawing.dxf")
        build_dxf(entities, layers).saveas(path)
        with open(path, "rb") as f:
            return f.read()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def png_bytes(entities, layers):
    shown = [e for e in entities if layers.get(str(e.get("layer")), {}).get("visible", True) is not False]
    prims_list = [(e, entity_primitives(e)) for e in shown]
    boxes = [b for b in (bbox_of(p) for _, p in prims_list) if b]
    if not boxes:
        raise ValueError("The drawing is empty (or every layer is hidden), so there is nothing to save.")
    x0 = min(b[0] for b in boxes)
    y0 = min(b[1] for b in boxes)
    x1 = max(b[2] for b in boxes)
    y1 = max(b[3] for b in boxes)
    margin = max(x1 - x0, y1 - y0) * 0.05 + 12
    x0 -= margin
    y0 -= margin
    x1 += margin
    y1 += margin
    w, h = x1 - x0, y1 - y0
    long_side = 14.0                              # inches on the picture
    if w >= h:
        fig_w, fig_h = long_side, long_side * h / w
    else:
        fig_w, fig_h = long_side * w / h, long_side
    dpi = 200
    inch_per_unit = fig_w / w

    fig = Figure(figsize=(fig_w, fig_h), dpi=dpi, facecolor="white")
    FigureCanvasAgg(fig)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_axis_off()
    for e, prims in prims_list:
        info = layers.get(str(e.get("layer")), {})
        color = info.get("hex", ACI_HEX.get(7))
        for prim in prims:
            if prim[0] == "polyline":
                pts = prim[1] + ([prim[1][0]] if prim[2] and prim[1] else [])
                if len(pts) >= 2:
                    ax.plot([p[0] for p in pts], [p[1] for p in pts], color=color, linewidth=1.0)
            elif prim[0] == "circle":
                ax.add_patch(MplCircle((prim[1], prim[2]), prim[3], fill=False, edgecolor=color, linewidth=1.0))
            elif prim[0] == "text":
                ax.text(prim[1], prim[2], prim[3].replace("$", r"\$"), color=color,
                        fontsize=max(prim[4] * inch_per_unit * 72, 1), ha="left", va="baseline")
    ax.set_xlim(x0, x1)
    ax.set_ylim(y0, y1)
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=dpi, facecolor="white")
    return buf.getvalue()


def default_layers_dict():
    return {name: {"aci": aci, "hex": hexcol, "visible": True} for name, (aci, hexcol) in DEFAULT_LAYERS.items()}


# ---------------------------------------------------------------------------
# Reading DXF
# ---------------------------------------------------------------------------
def dxf_to_entities(path):
    doc = ezdxf.readfile(path)
    layers = default_layers_dict()
    for layer in doc.layers:
        name = layer.dxf.name
        aci = abs(layer.dxf.color) or 7
        if name not in layers:
            layers[name] = {"aci": aci, "hex": ACI_HEX.get(aci, "#555555"), "visible": True}
    out, skipped = [], [0]

    def add(de):
        t = de.dxftype()
        layer = de.dxf.layer
        try:
            if t == "INSERT":
                for ve in de.virtual_entities():
                    add(ve)
                return
            if t == "LINE":
                s, e = de.dxf.start, de.dxf.end
                out.append({"kind": "line", "layer": layer, "pts": [[s.x, s.y], [e.x, e.y]]})
            elif t == "LWPOLYLINE":
                pts = [[p[0], p[1]] for p in de.get_points()]
                if len(pts) >= 2:
                    out.append({"kind": "polyline", "layer": layer, "pts": pts,
                                "closed": bool(getattr(de, "closed", False))})
            elif t == "POLYLINE":
                verts = de.vertices() if callable(de.vertices) else de.vertices
                pts = [[v.dxf.location.x, v.dxf.location.y] for v in verts]
                if len(pts) >= 2:
                    out.append({"kind": "polyline", "layer": layer, "pts": pts,
                                "closed": bool(getattr(de, "is_closed", False))})
            elif t == "CIRCLE":
                c = de.dxf.center
                out.append({"kind": "circle", "layer": layer, "pts": [[c.x, c.y]], "r": de.dxf.radius})
            elif t in ("ARC", "ELLIPSE", "SPLINE"):
                pts = [[v.x, v.y] for v in de.flattening(0.5)]
                if len(pts) >= 2:
                    out.append({"kind": "polyline", "layer": layer, "pts": pts})
            elif t == "TEXT":
                ins = de.dxf.insert
                out.append({"kind": "text", "layer": layer, "pts": [[ins.x, ins.y]],
                            "text": de.dxf.text, "height": de.dxf.height or 2.5})
            elif t == "MTEXT":
                ins = de.dxf.insert
                out.append({"kind": "text", "layer": layer, "pts": [[ins.x, ins.y]],
                            "text": de.plain_text(), "height": de.dxf.char_height or 2.5})
            else:
                skipped[0] += 1
        except Exception:  # noqa: BLE001 - skip anything odd rather than failing
            skipped[0] += 1

    for de in doc.modelspace():
        add(de)
    for e in out:
        if e["layer"] not in layers:
            layers[e["layer"]] = {"aci": 7, "hex": "#555555", "visible": True}
    return out, layers, skipped[0]


# ---------------------------------------------------------------------------
# Web server
# ---------------------------------------------------------------------------
def server_status():
    settings = load_settings()
    found = find_oda(settings)
    return {
        "oda_found": found is not None,
        "oda_path": found or "",
        "oda_saved": settings.get("oda_path", ""),
    }


class Handler(BaseHTTPRequestHandler):
    server_version = "HVACDraw/2"

    def log_message(self, fmt, *args):   # keep the console quiet
        pass

    def _send(self, code, body, ctype, extra=None):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code, obj):
        self._send(code, json.dumps(obj).encode("utf-8"), "application/json; charset=utf-8")

    def do_GET(self):
        path = urlparse(self.path).path
        if path in ("/", "/index.html"):
            with open(os.path.join(WEB_DIR, "index.html"), "rb") as f:
                self._send(200, f.read(), "text/html; charset=utf-8")
        elif path == "/api/library":
            self._json(200, lib.library_json())
        elif path == "/api/status":
            self._json(200, server_status())
        elif path == "/favicon.ico":
            self._send(204, b"", "image/x-icon")
        else:
            self._json(404, {"error": "Not found"})

    def do_POST(self):
        url = urlparse(self.path)
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b""
        try:
            if url.path == "/api/export":
                return self.handle_export(parse_qs(url.query), raw)
            if url.path == "/api/open":
                return self.handle_open(raw)
            if url.path == "/api/settings":
                return self.handle_settings(raw)
            self._json(404, {"error": "Not found"})
        except ValueError as err:           # problems the user can fix (for example an empty drawing)
            self._json(422, {"error": str(err)})
        except Exception as err:            # noqa: BLE001
            traceback.print_exc()
            self._json(500, {"error": f"Something went wrong: {err}"})

    def handle_export(self, qs, raw):
        fmt = (qs.get("format") or ["dxf"])[0].lower()
        body = json.loads(raw or b"{}")
        if (qs.get("sheet") or ["0"])[0] == "1":
            entities, layers = lib.library_sheet(), default_layers_dict()
            name = "hvac_symbol_library"
        else:
            entities = body.get("entities", [])
            layers = body.get("layers") or default_layers_dict()
            name = "".join(c for c in str(body.get("name", "hvac_drawing")) if c.isalnum() or c in "-_") \
                or "hvac_drawing"

        if fmt == "dxf":
            data = dxf_bytes(entities, layers)
            ctype = "application/dxf"
        elif fmt == "png":
            data = png_bytes(entities, layers)
            ctype = "image/png"
        elif fmt == "dwg":
            oda = find_oda(load_settings())
            if oda is None:
                return self._json(422, {"error": DWG_HELP, "code": "no_oda"})
            tmp = tempfile.mkdtemp(prefix="hvac_dwg_")
            try:
                dxf_path = os.path.join(tmp, "drawing.dxf")
                build_dxf(entities, layers).saveas(dxf_path)
                dwg_path = os.path.join(tmp, "result.dwg")
                convert_with_oda(oda, dxf_path, "DWG", dwg_path)
                with open(dwg_path, "rb") as f:
                    data = f.read()
            finally:
                shutil.rmtree(tmp, ignore_errors=True)
            ctype = "application/acad"
        else:
            return self._json(400, {"error": f"Unknown format: {fmt}"})

        self._send(200, data, ctype,
                   {"Content-Disposition": f'attachment; filename="{name}.{fmt}"'})

    def handle_open(self, raw):
        name = unquote(self.headers.get("X-Filename", "drawing.dxf"))
        ext = os.path.splitext(name)[1].lower()
        if ext not in (".dxf", ".dwg"):
            return self._json(422, {"error": "Please choose a .dxf or .dwg file."})
        tmp = tempfile.mkdtemp(prefix="hvac_open_")
        try:
            src = os.path.join(tmp, "input" + ext)
            with open(src, "wb") as f:
                f.write(raw)
            if ext == ".dwg":
                oda = find_oda(load_settings())
                if oda is None:
                    return self._json(422, {"error": DWG_HELP, "code": "no_oda"})
                dxf_path = os.path.join(tmp, "opened.dxf")
                convert_with_oda(oda, src, "DXF", dxf_path)
                src = dxf_path
            entities, layers, skipped = dxf_to_entities(src)
        except (ezdxf.DXFError, OSError) as err:
            return self._json(422, {"error": f"This file could not be read. Is it a real DXF or DWG drawing? ({err})"})
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        message = (f"Loaded {len(entities)} objects.\n\nSkipped {skipped} items this viewer does not draw yet "
                   "(for example hatching, dimensions, images or 3D objects).")
        self._json(200, {"entities": entities, "layers": layers, "message": message})

    def handle_settings(self, raw):
        body = json.loads(raw or b"{}")
        settings = load_settings()
        path = str(body.get("oda_path", "")).strip().strip('"')
        if path == "":
            settings.pop("oda_path", None)
        elif os.path.isfile(path) and path.lower().endswith(".exe"):
            settings["oda_path"] = path
        else:
            return self._json(422, {"error": "That file was not found. Choose ODAFileConverter.exe."})
        save_settings(settings)
        self._json(200, server_status())


def main():
    httpd = None
    port = PORT
    for candidate in range(PORT, PORT + 20):
        try:
            httpd = ThreadingHTTPServer((HOST, candidate), Handler)
            port = candidate
            break
        except OSError:
            continue
    if httpd is None:
        print("Could not start the program: no free network port was found.")
        return
    url = f"http://{HOST}:{port}/"
    print("HVAC Draw & Review is running.")
    print(f"If your browser did not open by itself, go to: {url}")
    print("Keep this window open while you work. Close it (or press Ctrl+C) to stop the program.")
    threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
