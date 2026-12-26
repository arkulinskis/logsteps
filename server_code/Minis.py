"""Small copies of rooms: about 9,000 points (80 KB) instead of a full scan (often 7 MB), for the 3D models people pick up
on Home and put together in a home. Made from the PLY file the first time one is asked for, then kept with the version.

Format (read by LS.parseMini in theme/assets/ls-mini.js), little-endian:
    b"LSM1", uint32 count, float32 x 6 (min x, y, z, max x, y, z), then count x (uint16 x 3 position, uint8 x 3 colour)
Points in the top fifth of the room are left out, so the small room is open from above like a dollhouse.
tools/make_demo_scans.py uses build() for the example rooms' files. No imports from the app here.
"""
import re
import struct

COUNT = 9000
TYPES = {"char": "b", "int8": "b", "uchar": "B", "uint8": "B", "short": "h", "int16": "h", "ushort": "H", "uint16": "H",
         "int": "i", "int32": "i", "uint": "I", "uint32": "I", "float": "f", "float32": "f", "double": "d", "float64": "d"}


def build(data, count=COUNT):
    """PLY bytes -> mini bytes, or None when the file isn't a binary little-endian PLY with x, y, z."""
    end = data.find(b"end_header")
    if end < 0 or end > 8000:
        return None
    start = data.index(b"\n", end) + 1
    head = data[:end].decode("ascii", "replace")
    if "binary_little_endian" not in head:
        return None
    first = re.search(r"element\s+(\w+)\s+(\d+)([\s\S]*?)(?=element\s|$)", head)
    if not first or first.group(1) != "vertex":
        return None
    n, props = int(first.group(2)), re.findall(r"property\s+(\w+)\s+(\w+)", first.group(3))
    if any(t not in TYPES for t, _ in props):
        return None
    names = [p for _, p in props]
    if not all(c in names for c in "xyz"):
        return None
    st = struct.Struct("<" + "".join(TYPES[t] for t, _ in props))
    n = min(n, (len(data) - start) // st.size)
    if n < 1:
        return None
    at = [names.index(c) for c in "xyz"]
    col = [names.index(c) for c in ("red", "green", "blue")] if "red" in names and "blue" in names and "green" in names else None
    want = min(n, int(count * 1.6))
    pts, seed = [], 7
    for i in range(want):  # one point from each equal stretch of the file, at a scattered place in it
        seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF
        a, b = i * n // want, (i + 1) * n // want
        r = st.unpack_from(data, start + (a + seed % max(1, b - a)) * st.size)
        p = [float(r[k]) for k in at]
        if all(v == v and abs(v) < 1e5 for v in p):
            pts.append((p, [int(r[k]) if 0 <= r[k] <= 255 else 200 for k in col] if col else [200, 190, 178]))
    if not pts:
        return None
    ys = sorted(p[1] for p, _ in pts)
    lo, hi = ys[len(ys) // 50], ys[-1 - len(ys) // 50]
    cut = lo + (hi - lo) * 0.8 if hi - lo > 1.2 else hi + 1
    pts = [q for q in pts if q[0][1] <= cut][:count]
    if not pts:
        return None
    mn = [min(p[k] for p, _ in pts) for k in range(3)]
    mx = [max(p[k] for p, _ in pts) for k in range(3)]
    out = [b"LSM1", struct.pack("<I6f", len(pts), *(mn + mx))]
    for p, c in pts:
        out.append(struct.pack("<3H3B", *([int(round((p[k] - mn[k]) / ((mx[k] - mn[k]) or 1) * 65535)) for k in range(3)] + c)))
    return b"".join(out)


def of_version(ver):
    """The mini of a scan_versions row as Media (made and stored the first time), or None."""
    from . import common as C
    try:
        if ver["mini"] is not None:
            return ver["mini"]
        keep = True
    except Exception as e:  # the column isn't in the database yet: made each time (the browser keeps it for a day)
        print("mini column not read: %r" % (e,))
        keep = False
    src = ver["cloud"] or ver["mesh"]
    data = build(src.get_bytes()) if src is not None else None
    if data is None:
        return None
    m = C.blob("application/octet-stream", data, "mini.bin")
    if keep:
        ver["mini"] = m
    return m
