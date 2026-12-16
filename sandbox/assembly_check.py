#!/usr/bin/env python3
"""Where the parts of a model are, not only how many (2026-12-07, the user's review of 0.10.1: an assembly passed with the
right size and number of pieces while a wheel hung under the car's middle and a fan stood on a crossed base).

Reads a .glb with the standard library: every mesh's triangles in world coordinates (node transforms applied), split into
pieces that touch nothing else (welded by position), each with its box, centre, volume and main axis. Then checks what the
object's own description implies:

  car   four wheels of one size, round across their axle, their axles parallel and across the length, two on each side and
        two at each end, their bottoms on the ground (the model's lowest level); two axles across the car, each through a
        pair of wheels; a body that is the largest piece, above the wheels' centres; every piece touching another
  fan   a base at the bottom, the widest piece near the ground; a stand on it; a housing on the stand; three blades of one
        size, evenly round one axis (about 120 degrees apart), in front of the housing; a guard around the blades; every
        piece touching another

The up direction is the axis the wheels (car) or the stand (fan) say, so a file in Y-up glTF and one in Z-up both read.
Each check says what it found, so a failure explains itself.

    python3 sandbox/assembly_check.py car path/to/car.glb
"""
import json
import math
import struct
import sys

TOUCH = 0.06          # pieces closer than this share of the model's size count as touching
SAME = 0.15           # sizes within 15 % count as alike


# ---------------------------------------------------------------- reading a .glb

COMPONENTS = {5120: "b", 5121: "B", 5122: "h", 5123: "H", 5125: "I", 5126: "f"}
COUNTS = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}


def read_glb(path):
    data = open(path, "rb").read()
    magic, version, length = struct.unpack_from("<4sII", data, 0)
    if magic != b"glTF":
        raise ValueError("not a .glb file")
    offset, doc, binary = 12, None, b""
    while offset < len(data):
        size, kind = struct.unpack_from("<I4s", data, offset)
        chunk = data[offset + 8: offset + 8 + size]
        if kind == b"JSON":
            doc = json.loads(chunk)
        elif kind == b"BIN\0":
            binary = chunk
        offset += 8 + size
    return doc, binary


def accessor(doc, binary, index):
    acc = doc["accessors"][index]
    view = doc["bufferViews"][acc["bufferView"]]
    fmt = COMPONENTS[acc["componentType"]]
    n = COUNTS[acc["type"]]
    width = struct.calcsize("<" + fmt)
    stride = view.get("byteStride") or width * n
    start = view.get("byteOffset", 0) + acc.get("byteOffset", 0)
    out = []
    for i in range(acc["count"]):
        vals = struct.unpack_from("<" + fmt * n, binary, start + i * stride)
        out.append(vals if n > 1 else vals[0])
    return out


def matmul(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(4)) for j in range(4)] for i in range(4)]


def node_matrix(node):
    if "matrix" in node:
        m = node["matrix"]
        return [[m[c * 4 + r] for c in range(4)] for r in range(4)]          # column-major in glTF
    tx, ty, tz = node.get("translation", (0, 0, 0))
    qx, qy, qz, qw = node.get("rotation", (0, 0, 0, 1))
    sx, sy, sz = node.get("scale", (1, 1, 1))
    r = [[1 - 2 * (qy * qy + qz * qz), 2 * (qx * qy - qz * qw), 2 * (qx * qz + qy * qw)],
         [2 * (qx * qy + qz * qw), 1 - 2 * (qx * qx + qz * qz), 2 * (qy * qz - qx * qw)],
         [2 * (qx * qz - qy * qw), 2 * (qy * qz + qx * qw), 1 - 2 * (qx * qx + qy * qy)]]
    return [[r[0][0] * sx, r[0][1] * sy, r[0][2] * sz, tx], [r[1][0] * sx, r[1][1] * sy, r[1][2] * sz, ty],
            [r[2][0] * sx, r[2][1] * sy, r[2][2] * sz, tz], [0, 0, 0, 1]]


def triangles(path):
    """Every triangle of the scene in world coordinates."""
    doc, binary = read_glb(path)
    tris = []
    ident = [[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]]

    def walk(index, parent):
        node = doc["nodes"][index]
        m = matmul(parent, node_matrix(node))
        if "mesh" in node:
            for prim in doc["meshes"][node["mesh"]]["primitives"]:
                if prim.get("mode", 4) != 4 or "POSITION" not in prim["attributes"]:
                    continue
                pos = [tuple(m[r][0] * x + m[r][1] * y + m[r][2] * z + m[r][3] for r in range(3))
                       for x, y, z in accessor(doc, binary, prim["attributes"]["POSITION"])]
                idx = accessor(doc, binary, prim["indices"]) if "indices" in prim else list(range(len(pos)))
                tris.extend((pos[idx[i]], pos[idx[i + 1]], pos[idx[i + 2]]) for i in range(0, len(idx) - 2, 3))
        for child in node.get("children", []):
            walk(child, m)
    scene = doc.get("scenes", [{}])[doc.get("scene", 0)] if doc.get("scenes") else {"nodes": list(range(len(doc.get("nodes", []))))}
    for root in scene.get("nodes", []):
        walk(root, ident)
    return tris


# ---------------------------------------------------------------- pieces

class Piece:
    def __init__(self, tris):
        pts = [p for t in tris for p in t]
        self.lo = [min(p[i] for p in pts) for i in range(3)]
        self.hi = [max(p[i] for p in pts) for i in range(3)]
        self.size = [h - l for l, h in zip(self.lo, self.hi)]
        self.centre = [(l + h) / 2 for l, h in zip(self.lo, self.hi)]
        vol = sum(dot(a, cross(b, c)) for a, b, c in tris) / 6           # signed: a closed mesh gives its volume
        self.volume = abs(vol) or self.size[0] * self.size[1] * self.size[2]
        self.tris = len(tris)
        self.tris_list = tris
        areas = [0.5 * math.sqrt(dot(n, n)) for n in (cross(sub(b, a), sub(c, a)) for a, b, c in tris)]
        self.area = sum(areas) or 1e-12
        # the centre of its surface: turns with the piece, unlike the centre of its box
        self.middle = [sum(w * (a[i] + b[i] + c[i]) / 3 for w, (a, b, c) in zip(areas, tris)) / self.area for i in range(3)]
        self.name = ""

    def gap(self, other):
        """The distance between the two boxes (0 when they overlap)."""
        return math.sqrt(sum(max(0, max(self.lo[i], other.lo[i]) - min(self.hi[i], other.hi[i])) ** 2 for i in range(3)))

    def __repr__(self):
        return f"{self.name or 'piece'}(size {[round(s, 4) for s in self.size]}, centre {[round(c, 4) for c in self.centre]})"


def footprint_fill(tris, a, b, cells=48):
    """The share of a piece's box, seen along the third axis, that its triangles cover: a grid of cells whose centres
    fall inside a projected triangle. A disc covers about 78%, a square 100%, a cross of 20% arms about 36%."""
    lo = [min(p[k] for t in tris for p in t) for k in (a, b)]
    hi = [max(p[k] for t in tris for p in t) for k in (a, b)]
    w, h = hi[0] - lo[0], hi[1] - lo[1]
    if w <= 0 or h <= 0:
        return 1.0
    on = set()
    for t in tris:
        pts = [((p[a] - lo[0]) / w * cells, (p[b] - lo[1]) / h * cells) for p in t]
        (x1, y1), (x2, y2), (x3, y3) = pts
        den = (y2 - y3) * (x1 - x3) + (x3 - x2) * (y1 - y3)
        if abs(den) < 1e-12:
            continue
        for i in range(max(0, int(min(x1, x2, x3))), min(cells, int(max(x1, x2, x3)) + 1)):
            for j in range(max(0, int(min(y1, y2, y3))), min(cells, int(max(y1, y2, y3)) + 1)):
                if (i, j) in on:
                    continue
                x, y = i + 0.5, j + 0.5
                l1 = ((y2 - y3) * (x - x3) + (x3 - x2) * (y - y3)) / den
                l2 = ((y3 - y1) * (x - x3) + (x1 - x3) * (y - y3)) / den
                if l1 >= -1e-9 and l2 >= -1e-9 and 1 - l1 - l2 >= -1e-9:
                    on.add((i, j))
    return len(on) / (cells * cells)


def sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def pieces(path):
    """Groups of triangles joined by shared corners (positions welded to a fine grid)."""
    tris = triangles(path)
    if not tris:
        return []
    span = max(max(p[i] for t in tris for p in t) - min(p[i] for t in tris for p in t) for i in range(3)) or 1
    q = span * 1e-5
    parent = {}

    def find(x):
        while parent.setdefault(x, x) != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    keys = []
    for t in tris:
        k = [tuple(round(c / q) for c in p) for p in t]
        keys.append(k[0])
        for other in k[1:]:
            a, b = find(k[0]), find(other)
            if a != b:
                parent[a] = b
    groups = {}
    for t, k in zip(tris, keys):
        groups.setdefault(find(k), []).append(t)
    return sorted((Piece(g) for g in groups.values()), key=lambda p: -p.volume)


# ---------------------------------------------------------------- checks

def alike(a, b):
    return abs(a - b) <= SAME * max(abs(a), abs(b), 1e-9)


def connected(ps, touch):
    """Whether every piece reaches every other through pieces that touch."""
    seen, todo = {0}, [0]
    while todo:
        i = todo.pop()
        for j in range(len(ps)):
            if j not in seen and ps[i].gap(ps[j]) <= touch:
                seen.add(j)
                todo.append(j)
    return len(seen) == len(ps), [ps[j] for j in range(len(ps)) if j not in seen]


def wheel_like(p):
    """A wheel: two sides alike (round across its axle), the third (its width) shorter. Returns the axle's axis or None."""
    s = p.size
    for axis in range(3):
        a, b = [s[i] for i in range(3) if i != axis]
        if alike(a, b) and s[axis] < 0.8 * min(a, b):
            return axis
    return None


def findings(out):
    """fail(id, text) records a finding under a stable id (the user's review of the full benchmark, 2026-12-07: a report
    sorts checks by id, never by words in the text); done(ids) marks the ones that were reached and found nothing."""
    out["checks"] = {}

    def fail(check, text):
        out["why"].append(text)
        c = out["checks"].setdefault(check, {"ok": False, "evidence": []})
        c["ok"] = False
        c["evidence"].append(text)

    def done(*checks):
        for check in checks:
            out["checks"].setdefault(check, {"ok": True, "evidence": ["as asked"]})
    return fail, done


def check_car(ps):
    out = {"ok": False, "why": [], "found": {}}
    why = out["why"]
    fail, done = findings(out)
    if len(ps) < 7:
        fail("pieces", f"{len(ps)} separate pieces, not 7 (body, four wheels, two axles)")
        return out
    span = max(max(p.hi[i] for p in ps) - min(p.lo[i] for p in ps) for i in range(3))
    touch = TOUCH * span
    # four wheels: wheel-shaped pieces of one size with one axle axis
    cands = [(p, wheel_like(p)) for p in ps]
    best = []
    for p, ax in cands:
        if ax is None:
            continue
        group = [q for q, ax2 in cands if ax2 == ax and alike(max(q.size), max(p.size))]
        if len(group) >= 4 and (not best or len(group) < len(best[1])):
            best = (ax, group)
    if not best:
        fail("wheels_found", "no four wheel-shaped pieces of one size (round across their axle) found")
        done("pieces")
        return out
    axle_axis, wheels = best[0], sorted(best[1], key=lambda p: -p.volume)[:4]
    for w in wheels:
        w.name = "wheel"
    rest = [p for p in ps if p not in wheels]
    body = max(rest, key=lambda p: p.volume)
    body.name = "body"
    # up: of the two axes across the axle, the one along which the wheels sit lowest relative to the body
    others = [i for i in range(3) if i != axle_axis]
    length_axis = max(others, key=lambda i: body.size[i])
    up = [i for i in others if i != length_axis][0]
    sign = 1 if body.centre[up] >= sum(w.centre[up] for w in wheels) / 4 else -1   # the body is above the wheels
    ground = min(p.lo[up] for p in ps) if sign > 0 else max(p.hi[up] for p in ps)
    out["found"] = {"axle_axis": "xyz"[axle_axis], "length_axis": "xyz"[length_axis], "up": ("+" if sign > 0 else "-") + "xyz"[up],
                    "body_length": body.size[length_axis]}
    radius = max(wheels[0].size[i] for i in others) / 2
    for w in wheels:
        bottom = w.lo[up] if sign > 0 else w.hi[up]
        if abs(bottom - ground) > 0.15 * radius + 1e-9:
            fail("wheels_on_ground", f"a wheel does not stand on the ground: its bottom is {abs(bottom - ground):.4g} above the model's lowest point ({w})")
    mid_side = body.centre[axle_axis]
    mid_len = body.centre[length_axis]
    left = [w for w in wheels if w.centre[axle_axis] < mid_side]
    front = [w for w in wheels if w.centre[length_axis] > mid_len]
    if len(left) != 2:
        fail("wheels_two_sides", f"{len(left)} wheels on one side of the body and {4 - len(left)} on the other, not two and two")
    if len(front) != 2:
        fail("wheels_two_ends", f"{len(front)} wheels at one end and {4 - len(front)} at the other, not two and two "
                   f"(a wheel under the middle of the car?)")
    half = body.size[length_axis] / 2
    for w in wheels:
        if abs(w.centre[length_axis] - mid_len) < 0.25 * half:
            fail("wheel_position", f"a wheel sits under the middle of the body, not near an end ({w})")
        if abs(w.centre[axle_axis] - mid_side) < 0.5 * body.size[axle_axis] / 2:
            fail("wheel_position", f"a wheel is inside the body's width, not at its side ({w})")
    if sign * (body.centre[up] - sum(w.centre[up] for w in wheels) / 4) <= 0:
        fail("body_above", "the body is not above the wheels' centres")
    # axles: long thin pieces across the car at the height and place of a pair of wheels' centres; other pieces across the
    # car (a bumper, lights, a spoiler) are extras, not axles (the full benchmark's smoke run, 2026-12-07: a bumper counted)
    def on_wheel_line(p):
        return any(abs(p.centre[up] - w.centre[up]) < 0.35 * radius and abs(p.centre[length_axis] - w.centre[length_axis]) < 0.35 * radius
                   for w in wheels)
    axles = [p for p in rest if p is not body and p.size[axle_axis] > 2 * max(p.size[i] for i in others) and on_wheel_line(p)]
    for a in axles:
        a.name = "axle"
    if len(axles) < 2:
        fail("axles_found", f"{len(axles)} axles (long pieces across the car through the wheels' centres), not 2")
    for a in axles:
        through = [w for w in wheels if a.gap(w) <= touch and abs(a.centre[length_axis] - w.centre[length_axis]) < radius]
        if len(through) != 2:
            fail("axles_join_wheels", f"an axle does not join two wheels at one end ({a}; wheels touching it: {len(through)})")
    whole, loose = connected(ps, touch)
    if not whole:
        fail("connected", f"pieces that touch nothing of the rest: {loose[:3]}")
    done("pieces", "wheels_found", "wheels_on_ground", "wheels_two_sides", "wheels_two_ends", "wheel_position", "body_above", "axles_found", "connected",
         *(("axles_join_wheels",) if axles else ()))
    out["ok"] = not why
    return out


def check_fan(ps):
    out = {"ok": False, "why": [], "found": {}}
    why = out["why"]
    fail, done = findings(out)
    if len(ps) < 7:
        fail("pieces", f"{len(ps)} separate pieces, not 7 (base, stand, housing, three blades, guard)")
    if len(ps) < 4:
        return out
    span = max(max(p.hi[i] for p in ps) - min(p.lo[i] for p in ps) for i in range(3))
    touch = TOUCH * span
    # three blades: three pieces alike (surface and triangles, which do not change when a piece turns) whose surface
    # centres lie evenly round one axis; a guard's spokes or rings may also come in alike sets, so every triple is tried
    blades, axis_found, plane, best = None, None, None, None
    for i in range(len(ps)):
        for j in range(i + 1, len(ps)):
            if not (alike(ps[i].area, ps[j].area) and alike(ps[i].tris, ps[j].tris)):
                continue
            for k in range(j + 1, len(ps)):
                trio = (ps[i], ps[j], ps[k])
                if not (alike(ps[i].area, ps[k].area) and alike(ps[i].tris, ps[k].tris)):
                    continue
                hub = [sum(b.middle[x] for b in trio) / 3 for x in range(3)]
                axis = min(range(3), key=lambda x: max(abs(b.middle[x] - hub[x]) for b in trio))
                pl = [x for x in range(3) if x != axis]
                radii = [math.hypot(b.middle[pl[0]] - hub[pl[0]], b.middle[pl[1]] - hub[pl[1]]) for b in trio]
                if min(radii) < 1e-9 or not alike(min(radii), max(radii)):
                    continue                  # pieces on the axis itself, or at different distances from it
                angles = sorted(math.degrees(math.atan2(b.middle[pl[1]] - hub[pl[1]], b.middle[pl[0]] - hub[pl[0]])) % 360 for b in trio)
                gaps = [(angles[(n + 1) % 3] - angles[n]) % 360 for n in range(3)]
                off = max(abs(g - 120) for g in gaps)
                score = (off > 20, -ps[i].area)      # evenly spaced first, then the largest
                if best is None or score < best[0]:
                    best = (score, trio, axis, pl, gaps)
    if best is None:
        fail("blades_found", "no three blades of one size found (pieces alike in surface and shape, round one axis)")
    else:
        _, blades, axis_found, plane, gaps = best
        blades = list(blades)
        for b in blades:
            b.name = "blade"
        out["found"]["blade_angles"] = [round(g) for g in gaps]
        if any(abs(g - 120) > 20 for g in gaps):
            fail("blades_even", f"the blades are not evenly round their axis: {', '.join(str(round(g)) for g in gaps)} degrees apart, not 120")
    rest = [p for p in ps if not blades or p not in blades]
    # up: the axis along which the model is tallest among those the blades do not turn about... use the stand's long axis
    candidates = [i for i in range(3) if i != axis_found] if axis_found is not None else list(range(3))
    up = max(candidates, key=lambda i: max(p.hi[i] for p in ps) - min(p.lo[i] for p in ps))
    lowest = min(rest, key=lambda p: p.lo[up])
    top_is_high = sum(p.centre[up] for p in rest) / len(rest) > lowest.centre[up]
    if not top_is_high:                       # the model stands the other way along this axis
        lowest = max(rest, key=lambda p: p.hi[up])
    base = lowest
    base.name = "base"
    out["found"]["up"] = "xyz"[up]
    across = [i for i in range(3) if i != up]
    widest = max(rest, key=lambda p: p.size[across[0]] * p.size[across[1]])
    if base is not widest and base.size[across[0]] * base.size[across[1]] < 0.5 * widest.size[across[0]] * widest.size[across[1]]:
        fail("base_lowest", f"the lowest piece is not a base: it is much narrower than {widest}")
    # a base that is round or square, not a cross: seen from above it covers most of its footprint box. Volume against
    # the 3D box failed a stepped round pedestal that narrows upward (3rep, Swift: 45%); from above a disc covers about
    # 78% of its box, a square 100%, a cross of 20% arms about 36%
    fill = footprint_fill(base.tris_list, across[0], across[1])
    out["found"]["base_fill"] = round(fill, 3)
    if fill < 0.6:
        fail("base_round", f"the base's outline from above fills only {fill:.0%} of its box: a cross or frame, not a round base")
    if blades:
        hub = [sum(b.centre[i] for b in blades) / 3 for i in range(3)]
        if (hub[up] - base.centre[up]) * (1 if top_is_high else -1) < 0.3 * (max(p.hi[up] for p in ps) - min(p.lo[up] for p in ps)):
            fail("blades_raised", "the blades are not well above the base")
        guards = [p for p in rest if all(p.lo[i] - 1e-9 <= min(b.lo[i] for b in blades) + touch and
                                         p.hi[i] + 1e-9 >= max(b.hi[i] for b in blades) - touch for i in plane)]
        if not guards:
            fail("guard", "no guard around the blades (a piece whose outline holds all three)")
        else:
            min(guards, key=lambda p: p.volume).name = "guard"
        if not any(b.gap(p) <= touch for b in blades for p in rest):
            fail("blades_held", "the blades touch nothing: no hub or housing holds them")
    whole, loose = connected(ps, touch)
    if not whole:
        fail("connected", f"pieces that touch nothing of the rest: {loose[:3]}")
    done("pieces", "blades_found", "base_lowest", "base_round", "connected", *(("blades_even", "blades_raised", "guard", "blades_held") if blades else ()))
    out["ok"] = not why
    return out


CHECKS = {"car": check_car, "fan": check_fan}


def check(kind, path):
    try:
        ps = pieces(path)
    except (OSError, ValueError, KeyError, IndexError, struct.error) as exc:
        return {"ok": False, "why": [f"could not read the file: {exc}"]}
    res = CHECKS[kind](ps)
    res["pieces"] = len(ps)
    return res


if __name__ == "__main__":
    print(json.dumps(check(sys.argv[1], sys.argv[2]), indent=1, default=str))
