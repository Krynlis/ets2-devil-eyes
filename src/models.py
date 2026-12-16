"""Create the curved, double-sided panels and write static Prism3D models."""
import math
from struct import pack

# Dimensions in metres. The driver and passenger panels never share a mesh.
WIDTH = 0.850
HEIGHT = 0.170
GAP = 0.080
GLASS_OFFSET = 0.014
STATIONS = (0.01, 0.15, 0.30, 0.45, 0.60, 0.75, 0.90, 0.95)
ACROSS = 12
DOWN = 2


def sub(a, b):
    return tuple(x - y for x, y in zip(a, b))


def add(a, b):
    return tuple(x + y for x, y in zip(a, b))


def scale(a, k):
    return tuple(k * x for x in a)


def cross(a, b):
    x, y, z = a
    u, v, w = b
    return y * w - z * v, z * u - x * w, x * v - y * u


def rotate(v, quat, inverse=False):
    """Apply a unit quaternion stored in w, x, y, z order."""
    w, *axis = quat
    if inverse:
        axis = scale(axis, -1)
    t = scale(cross(axis, v), 2)
    return add(v, add(scale(t, w), cross(axis, t)))


def depth(row, x):
    samples = [(a, b) for a, b in zip(STATIONS, row) if b is not None]
    i = next((i for i in range(1, len(samples)) if x <= samples[i][0]), len(samples) - 1)
    x1, z1 = samples[i - 1]
    x2, z2 = samples[i]
    return z1 + (z2 - z1) * (x - x1) / (x2 - x1)


def panel(fit, slot, rhd):
    """Return positions, normals and UVs in the coordinate system of one nameplate."""
    mount = fit[slot][int(rhd)]
    # Viewed from in front of the cab, positive truck X is on the left.
    left = mount[0] > 0
    assert left == ((slot == "codrv_plate") != rhd)

    def point(u, v):
        x = GAP / 2 + (1 - u if left else u) * WIDTH
        y = fit["height"] + HEIGHT * (0.5 - v)
        low = depth(fit["lower"], x)
        high = depth(fit["upper"], x)
        z = low + (y - 0.04) * (high - low) / 0.10 + GLASS_OFFSET
        position = (x if left else -x, y, z)
        return rotate(sub(position, mount[:3]), mount[3:], inverse=True)

    vertices, triangles = [], []
    for j in range(DOWN + 1):
        for i in range(ACROSS + 1):
            u, v = i / ACROSS, j / DOWN
            du = 0.5 / ACROSS
            dx = sub(point(min(1, u + du), v), point(max(0, u - du), v))
            dy = sub(point(u, 1), point(u, 0))
            n = cross(dy, dx)
            normal = scale(n, 1 / math.hypot(*n))
            # Only the outward-facing surface can sample an animation frame.
            uv = ((int(not left) + u) / 8, v / 12)
            vertices.append((point(u, v), normal, uv))
            if i < ACROSS and j < DOWN:
                a = j * (ACROSS + 1) + i
                b = a + ACROSS + 1
                triangles.extend(((a, a + 1, b), (b, a + 1, b + 1)))
    return vertices, triangles


def token(text):
    """Prism3D names use up to 12 little-endian base-38 digits."""
    alphabet = " 0123456789abcdefghijklmnopqrstuvwxyz_"
    if not 0 < len(text) <= 12:
        raise ValueError(text)
    return sum(alphabet.index(c) * 38**i for i, c in enumerate(text))


THICKNESS = 0.009


def housing(mesh, capped=False):
    """Opaque cab-facing back, perimeter walls and optional plain front cap."""
    front, faces = mesh
    stride = ACROSS + 1
    count = len(front)
    offset = (0.0, 0.0, THICKNESS)
    nodes = []
    for i, (p, n, _) in enumerate(front):
        u, v = i % stride / ACROSS, i // stride / DOWN
        nodes.append((add(p, offset), scale(n, -1), (1 - u, v)))
    triangles = [(p, r, q) for p, q, r in faces]

    # Corners are duplicated for flat edge normals. A small neutral strip
    # of the matte texture covers the sides. No screen UVs are used here.
    loop = (list(range(ACROSS)) +
            [j*stride + ACROSS for j in range(DOWN)] +
            list(range(count - 1, count - stride, -1)) +
            [j*stride for j in range(DOWN, 0, -1)])
    for a, b in zip(loop, loop[1:] + loop[:1]):
        p, q = front[a][0], front[b][0]
        n = cross(sub(q, p), offset)
        normal = scale(n, 1 / math.hypot(*n))
        k = len(nodes)
        nodes.extend(((p, normal, (0.32, 0.03)), (add(p, offset), normal, (0.32, 0.07)),
                      (q, normal, (0.44, 0.03)), (add(q, offset), normal, (0.44, 0.07))))
        triangles.extend(((k, k+1, k+2), (k+2, k+1, k+3)))
    if capped:
        # The interior model contains no eye or text surface on either side.
        base = len(nodes)
        for i, (p, n, _) in enumerate(front):
            nodes.append((p, n, (i % stride / ACROSS, i // stride / DOWN)))
        triangles.extend((a + base, b + base, c + base) for a, b, c in faces)
    return nodes, triangles


def ticker(mesh, frames):
    """Sample adjacent halves according to physical position, as viewed from the front."""
    vertices, triangles = mesh
    front = [(p, n, (u, v*12*4/frames)) for p, n, (u,v) in vertices]
    return front, triangles


def bounds(vertices):
    positions = [pos for pos, _, _ in vertices]
    minimum = tuple(map(min, zip(*positions)))
    maximum = tuple(map(max, zip(*positions)))
    center = scale(add(minimum, maximum), 0.5)
    radius = max(math.dist(center, p) for p in positions) + 0.0001
    return pack("<10f", *center, radius, *minimum, *maximum)


def geometry(vertices, triangles, *additional):
    """PMG v0x15. One rigid part with one UV channel per piece."""
    meshes = [(vertices, triangles), *additional]
    vertex_data, index_data, pieces = bytearray(), bytearray(), bytearray()
    vertex_start = 112 + 24 + 100 * len(meshes)
    index_start = vertex_start + sum(len(verts) * 36 for verts, _ in meshes)
    for number, (verts, faces) in enumerate(meshes):
        v = vertex_start + len(vertex_data)
        pieces += pack("<5I", 3 * len(faces), len(verts), 0xfffffff0, 1, number)
        pieces += bounds(verts)
        pieces += pack("<10i", 36, v, v + 12, v + 28, v + 24, -1, -1, -1, -1,
                       index_start + len(index_data))
        for p, n, uv in verts:
            vertex_data += pack("<6fI2f", *p, *n, 0xffffffff, *uv)
        for tri in faces:
            index_data += pack("<3H", *tri)
    header = pack("<4s5IQ", b"\x15gmP", len(meshes), 1, 0, 0, 0, 0)
    header += bounds([node for verts, _ in meshes for node in verts])
    header += pack("<10I", 112, 112, 136, 136, vertex_start, 0,
                   vertex_start, len(vertex_data), index_start, len(index_data))
    part = pack("<Q4I", token("defaultpart"), len(meshes), 0, 0, 0)
    return header + part + pieces + vertex_data + index_data


def descriptor(*materials):
    """PMD v4 descriptor with a default look and one visible part."""
    first = 108 + 4 * len(materials)
    paths, offsets = b"", b""
    for material in materials:
        offsets += pack("<I", first + len(paths))
        paths += ("/" + material).encode("ascii") + b"\0"
    header = pack("<16I", 4, len(materials), 1, 0, 1, 1, 1, 4, len(paths),
                  64, 72, 80, 104, 88, 108, first)
    look_variant = pack("<QQ", token("default"), token("default"))
    visible = pack("<IIQIII", 0, 1, token("visible"), 0, 0, 1)
    return header + look_variant + visible + offsets + paths


def texture_object(texture):
    """2D sRGB TOBJ with linear filtering and edge clamping."""
    path = ("/" + texture).encode("ascii")
    header = bytearray(40)
    header[:4] = pack("<I", 0x70b10a01)
    header[20] = 1
    header[24] = 2
    header[26:29] = bytes([1, 1, 2])
    header[30:32] = bytes([2, 2])
    header[37] = 1
    return header + pack("<II", len(path), 0) + path


def export_obj(path, vertices, triangles):
    """Write an editable reference mesh with OBJ's bottom-up UV convention."""
    lines = ["# Devil Eyes by Krynlis", "o " + path.stem]
    for p, n, (u, v) in vertices:
        lines.append("v %.8f %.8f %.8f" % p)
        lines.append("vn %.8f %.8f %.8f" % n)
        lines.append("vt %.8f %.8f" % (u, 1 - v))
    for a, b, c in triangles:
        # OBJ viewers use counterclockwise front faces.
        lines.append("f " + " ".join(f"{i}/{i}/{i}" for i in (a + 1, c + 1, b + 1)))
    path.write_text("\n".join(lines) + "\n", encoding="ascii", newline="\n")
