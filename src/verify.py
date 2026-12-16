"""Static archive, nameplate, animation, geometry and gallery checks."""
from collections import Counter
from pathlib import Path
from struct import iter_unpack, unpack_from as unpack
from zipfile import ZipFile
import json
import math
import re
import zlib

from .models import rotate, add, cross, sub, WIDTH, GAP, HEIGHT, THICKNESS
from .pack import ROOT, UI, SLOTS, colors, messages


def check_gallery(palette):
    readme = Path("README.md").read_text(encoding="utf-8")
    gifs = set()
    for _, slug, _, _ in palette:
        path = f"docs/colors/{slug}.gif"
        assert readme.count(f"]({path})") == 1, path
        data = Path(path).read_bytes()
        assert data[:6] == b"GIF89a" and data[-1] == 59
        assert b"NETSCAPE2.0\x03\x01\x00\x00" in data
        assert unpack("<HH", data, 6) == (528, 72)
        delays = re.findall(rb"\x21\xf9\x04\x04(..)\x00\x00\x2c", data, re.DOTALL)
        assert len(delays) >= 10 and sum(int.from_bytes(x, "little") for x in delays) == 600
        gifs.add(zlib.crc32(data))
    assert len(gifs) == 20
    print("20 different looping GIFs, six seconds each")


def check_dds(path, data):
    if path.endswith(tuple("/"+code+".dds" for code in messages())):
        assert data[:4] == b"DDS " and unpack("<II", data, 128) == (78, 3)
        h, w, size = unpack("<3I", data, 12)
        levels, = unpack("<I", data, 28)
        assert size == w*h and levels == 11
        assert len(data)==148+16*sum(((max(w>>i,1)+3)//4)*((max(h>>i,1)+3)//4) for i in range(levels))
        return
    assert data[:4] == b"DDS " and unpack("<II", data, 128) == (91, 3)
    h, w, pitch = unpack("<3I", data, 12)
    levels, = unpack("<I", data, 28)
    assert pitch == w * 4 and levels in (1, max(w, h).bit_length())
    assert len(data) == 148 + sum(4 * max(1, w >> i) * max(1, h >> i) for i in range(levels))
    if path.endswith(("/neutral.dds", "/fire.dds")):
        assert (w, h, levels) == (1920, 576, 11)
        hashes = []
        for f in range(48):
            x, y = f % 4 * 480, f // 4 * 48
            start = 148 + 4 * (y*w + x)
            frame = b"".join(data[start + 4*r*w:start + 4*(r*w + 480)] for r in range(48))
            hashes.append(zlib.crc32(frame))
            assert frame[3] == 0 and frame[(24*480 + 60)*4 + 3] == 255
            if f in (0, 28, 37, 47):
                row = frame[24*480*4:25*480*4]
                assert row[0::4] == row[0::4][::-1] and row[2::4] == row[2::4][::-1]
        assert len(set(hashes)) >= 11 and hashes[0] == hashes[-1] != hashes[37]


def materials(data):
    version, count = unpack("<II", data)
    assert version == 4 and count in (1, 2, 3)
    result = []
    for pos in unpack(f"<{count}I", data, 108):
        assert data[pos] == 47
        result.append(data[pos+1:data.index(b"\0", pos)].decode())
    return result


def check_geometry(mesh, fit, slot, rhd, kind):
    """Check all face directions and watertight shells in the shipped PMGs."""
    roles = {"eye": ("eye", "back"), "cab": ("cab",),
             "ticker": ("ticker", "back")}[kind if kind in ("cab", "eye") else "ticker"]
    assert mesh[:4] == b"\x15gmP" and unpack("<I", mesh, 4)[0] == len(roles)
    vbase, vsize, ibase, isize = unpack("<4I", mesh, 96)
    assert vbase == 136 + 100*len(roles)
    assert ibase == vbase + vsize and ibase + isize == len(mesh)
    mount = fit[slot][int(rhd)]
    left = (slot == "codrv_plate") != rhd
    edges = Counter()
    center = unpack("<3f", mesh, 32)
    for part, role in enumerate(roles):
        off = 136 + 100*part
        indices, vertices = {"cab": (456, 190), "back": (312, 151)}.get(role, (144, 39))
        assert unpack("<5I", mesh, off) == (indices, vertices, 0xfffffff0, 1, part)
        v = unpack("<I", mesh, off + 64)[0]
        idx = unpack("<I", mesh, off + 96)[0]
        pts = list(iter_unpack("<6fI2f", mesh[v:v + vertices*36]))
        assert max(math.dist(p[:3], center) for p in pts) <= unpack("<f", mesh, 44)[0]
        assert set(unpack(f"<{indices}H", mesh, idx)) == set(range(vertices))
        for a,b,c in iter_unpack("<3H", mesh[idx:idx + 2*indices]):
            p,q,r = pts[a],pts[b],pts[c]
            area = cross(sub(q[:3], p[:3]), sub(r[:3], p[:3]))
            for corner in (p,q,r):
                assert sum(x*y for x,y in zip(area, corner[3:6])) < -1e-6
            for start, end in ((p,q), (q,r), (r,p)):
                edges[start[:3], end[:3]] += 1
        if role in ("back", "cab"):
            assert all(p[5] > 0.72 for p in pts[:39])
            assert all(abs(p[5]) < 1e-6 for p in pts[39:151])
            if role == "cab":
                for p, q in zip(pts[:39], pts[151:]):
                    assert p[:2] == q[:2] and q[5] < -0.72
                    assert abs(p[2] - q[2] - THICKNESS) < 1e-6
            continue
        for i,p in enumerate(pts):
            assert p[5] < -0.72
            u, vcoord = (i % 13)/12, (i // 13)/2
            pos = add(rotate(p[:3], mount[3:]), mount[:3])
            x = (WIDTH + GAP/2 if left else -GAP/2) - WIDTH*u
            y = fit["height"] + HEIGHT*(0.5 - vcoord)
            assert abs(pos[0] - x) < 1e-5 and abs(pos[1] - y) < 1e-5
            assert abs(pos[2] - mount[2]) < 0.21
            if role == "eye":
                u, vcoord = ((not left) + u)/8, vcoord/12
            else:
                u, vcoord = ((not left) + u)/8, vcoord*4/messages()[kind][0]
            assert abs(p[-2] - u) < 1e-6 and abs(p[-1] - vcoord) < 1e-6
    assert len(edges) == 456
    assert all(n == edges[b,a] == 1 for (a,b),n in edges.items())


def check_casing(z):
    mat = z.read(ROOT + "/housing.mat")
    assert b'eut2.dif.spec.rfx' in mat and b"reflection : 0" in mat
    assert b"specular : { 0, 0, 0 }" in mat and b"additional_ambient : 0" in mat
    assert not any(term in mat for term in (b"unlit", b"luminance", b"anim", b"emiss"))
    assert f'"/{ROOT}/housing.tobj"'.encode() in mat
    assert z.read(ROOT + "/housing.tobj")[48:] == f"/{ROOT}/housing.dds".encode()
    pixels = z.read(ROOT + "/housing.dds")[148:]
    assert min(pixels[3::4]) == 255 and max(max(pixels[i::4]) for i in range(3)) <= 48


def bc3_rgb(data, x, y):
    """Decode a pixel in the packaged BC3 top level for independent LED checks."""
    at = 148+16*((y//4)*480+x//4)
    a0, a1 = data[at:at+2]
    assert a0 == a1 == 255
    c0,c1,mask = unpack("<HHI", data, at+8)
    def expand(c):
        return ((c>>11)*255//31, ((c>>5)&63)*255//63, (c&31)*255//31)
    lo, hi = expand(c0), expand(c1)
    index = (mask >> (2*(4*(y%4)+x%4)))&3
    if index < 2:
        return (lo,hi)[index]
    return tuple(((4-index)*a+(index-1)*b)//3 for a,b in zip(lo,hi))


def check_tickers(z, signs):
    readme = Path("README.md").read_text(encoding="utf-8")
    for code,(count,text) in signs.items():
        path = f"docs/messages/{code}.gif"
        gif = Path(path).read_bytes()
        assert readme.count(f"]({path})") == 1 and text in readme
        assert gif.startswith(b"GIF89a") and b"NETSCAPE2.0\x03\x01\x00\x00" in gif
        delays = re.findall(rb"\x21\xf9\x04\x04(..)\x00\x00\x2c", gif, re.DOTALL)
        assert len(delays) == count and sum(int.from_bytes(x,"little") for x in delays)==count*100//12
        data = z.read(f"{ROOT}/{code}.dds")
        assert unpack("<II", data, 12) == (48*(count//4),1920)
        all_frames = []
        for f in range(count):
            frame = []
            for x in range(88):
                bits = 0
                for y in range(7):
                    xpos = f%4*480+(x//44)*240+12+(x%44)*5
                    ypos = f//4*48+9+y*5
                    r,g,b = bc3_rgb(data,xpos,ypos)
                    assert max(r,g,b) < 40 or (r >= 240 and b == g == 0), (r,g,b,x,y,f)
                    bits |= int(r>=240) << y
                frame.append(bits)
            assert any(frame)
            all_frames.append(bytes(frame))
        assert len(set(all_frames)) == count
        # Independently derive spacing from the physical glass gap and measured
        # 10-pixel margins on each 240-pixel face. One LED pitch spans 5 pixels.
        blind = round((GAP / WIDTH * 240 + 2*10)/5)
        assert blind == 9
        stream = bytes(frame[0] for frame in all_frames)
        for i,current in enumerate(all_frames):
            loop = stream*2
            assert current[:44] == loop[i:i+44]
            assert current[44:] == loop[i+44+blind:i+88+blind]
            assert current[44] == all_frames[(i+blind+1)%count][43]
        assert bytes(all_frames[(i-44-blind)%count][44] for i in range(count)) == stream
        print(f"{text} / {count} frames, red, same stream both sides, {blind} hidden center columns")


def check_pairs(z, fits, signs):
    pairs = 0
    for truck in fits:
        for suffix in ("", "_uk"):
            for code, (count, _) in signs.items():
                bases = [f"{ROOT}/{truck}/{s}/{code}{suffix}" for s in SLOTS]
                descriptors = [z.read(base+".pmd") for base in bases]
                assert descriptors[0] == descriptors[1]
                material = materials(descriptors[0])[0]
                assert material == f"{ROOT}/{code}.mat"
                config = z.read(material)
                assert b"animsheet_cfg_loop_offset_rnd : 0\n" in config
                assert b"animsheet_cfg_fps : 12\n" in config
                assert f"animsheet_cfg_frames_total : {count}\n".encode() in config
                uv = []
                for base in bases:
                    mesh = z.read(base+".pmg")
                    offset, = unpack("<I", mesh, 136+64)
                    uv.append([unpack("<2f", mesh, offset+36*i+28) for i in range(39)])
                left, right = uv if suffix else uv[::-1]
                assert all(abs(u+.125-r) < 1e-6 and v==t for (u,v),(r,t) in zip(left,right))
                assert max(u for u,_ in left) == min(u for u,_ in right) == .125
                pairs += 1
    print(f"{pairs} pairs use adjacent halves, one material and zero random offset")


def verify(path):
    if not __debug__:
        raise RuntimeError("Run checks without Python's -O option")
    fits = json.loads(Path("src/mounts.json").read_text(encoding="utf-8"))
    palette = colors()
    with ZipFile(path) as z:
        names = set(z.namelist())
        assert z.testzip() is None and len(names) == len(z.namelist())
        meta = {"manifest.sii", "mod_description.txt", "mod_icon.jpg", "license.txt"}
        refs, units, tests = meta.copy(), set(), set()
        manifest = z.read("manifest.sii")
        assert b'author: "Krynlis"' in manifest and b'package_version: "1.0.0.6"' in manifest
        assert b'Krynlis' in z.read("license.txt")
        check_gallery(palette)
        check_casing(z)
        signs = messages()
        check_tickers(z, signs)
        check_pairs(z, fits, signs)
        assert not any(n.startswith("ui/") or n.endswith("/plate.sii") for n in names)
        for file in names:
            assert re.fullmatch(r"[a-z0-9_][a-z0-9_./]*", file) and ".." not in file
            if file in meta:
                continue
            data = z.read(file)
            if file.endswith(".dds"):
                check_dds(file, data)
            elif file.endswith(".tobj"):
                assert unpack("<I", data)[0] == 0x70b10a01
                assert unpack("<Q", data, 40)[0] == len(data)-48 and data[48] == 47
                refs.add(data[49:].decode())
            elif file.endswith(".mat"):
                src = re.search(rb'source : "/([^"]+)"', data)[1].decode()
                refs.add(src)
                if b"flipsheet" in data:
                    assert b"animsheet_cfg_loop_offset_rnd : 0" in data
                    n = int(re.search(rb"frames_total : (\d+)", data)[1])
                    code = Path(file).stem
                    if code in signs:
                        assert src == f"{ROOT}/{code}.tobj" and n == signs[code][0]
                        assert b"cfg_fps : 12" in data and b"frames_row : 4" in data
                        assert b"frame_width : 0.25" in data and f"frame_height : {4/n:.11f}".encode() in data
                        assert b"diffuse : { 1.00000000, 1.00000000, 1.00000000 }" in data
                        continue
                    assert n == 48 and b"cfg_fps : 8" in data
                    index = int(file[-6:-4]) - 1
                    assert ("fire.tobj" in src) == (index == 1)
                    values = re.search(rb"diffuse : { (.*?) }", data)[1].split(b",")
                    rgb = bytes.fromhex("ffffff" if index == 1 else palette[index][0])
                    for value, channel in zip(values, rgb):
                        x = float(value)
                        assert round(255*(12.92*x if x<=.0031308 else 1.055*x**(1/2.4)-.055)) == channel
            elif file.endswith(".pmd"):
                refs.update(materials(data))
            elif file.endswith(".sii"):
                _,_,_,truck,_,slot,name = file.split("/")
                assert slot in SLOTS and truck in fits
                code = name[:-4]
                content = data.decode()
                uid = f"{code}.{truck}.{slot}"
                assert uid not in units and "accessory_addon_data : " + uid + "\n" in content
                units.add(uid)
                refs.add(file)
                icon = re.search(r'icon: "(\w+)"', content)[1]
                is_panel = code in signs
                refs.add(f"{UI}/{icon}.mat")
                assert not any(key in content for key in ("overrides[", "defaults[", "require[", "conflict_with["))
                if is_panel:
                    assert icon == code+"_icon" and f'name: "LED - {signs[code][1]}"' in content
                else:
                    assert slot in SLOTS and re.fullmatch(r"kde(0[1-9]|1[0-9]|20)", code)
                paths = re.findall(r'((?:interior|exterior)_model(?:_uk)?): "/([^"]+)"', content)
                assert len(paths) == len(set(tag for tag, _ in paths)) == 4
                for tag, model in paths:
                    mesh = model[:-1] + "g"
                    refs.update((model, mesh))
                    rhd = tag.endswith("_uk")
                    interior = tag.startswith("interior_")
                    kind = "cab" if interior else (code if is_panel else "eye")
                    stem = code if kind == "eye" else kind
                    suffix = "_uk" if rhd else ""
                    assert model == f"{ROOT}/{truck}/{slot}/{stem}{suffix}.pmd"
                    expected = ["housing"] if interior else [code, "housing"]
                    assert materials(z.read(model)) == [f"{ROOT}/{m}.mat" for m in expected]
                    key = (truck, slot, rhd, kind, z.getinfo(mesh).CRC)
                    if key not in tests:
                        check_geometry(z.read(mesh), fits[truck], slot, rhd, kind)
                        tests.add(key)
            else:
                assert file.endswith(".pmg")
        assert len(units) == len(fits)*2*23
        assert len(tests) == len(fits)*2*2*5
        assert all(sum(uid.startswith(k+".") for uid in units) == len(fits)*2 for k in signs)
        assert refs == names, (refs - names, names - refs)
        animated = [f"{ROOT}/{name}.dds" for name in ("fire", "neutral", *signs)]
        pixels = sum(z.getinfo(n).file_size-148 for n in animated)
        assert pixels <= 21*1024**2
        print(f"Five shared animated textures with mipmaps: {pixels/1024**2:.2f} MiB")
        print(f"{len(units)} accessory definitions, {len(tests)} fitted layouts, {len(refs)} files verified")
        print(f"{2*len(units)} interior references checked. All use only the opaque matte housing.")
