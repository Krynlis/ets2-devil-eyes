"""Build a standalone ETS2 ZIP package from generated resources and text files."""
from pathlib import Path
from struct import pack_into, unpack_from
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED
import json

from .models import descriptor, export_obj, geometry, housing, ticker, panel, texture_object

ROOT = "vehicle/truck/upgrade/krynlis_eyes"
UI = "material/ui/accessory"
SLOTS = ("drv_plate", "codrv_plate")
OUT = Path("build/krynlis_eyes.scs")
ART = Path("build/art")


def colors():
    rows = Path("art/palette.txt").read_text(encoding="utf-8").splitlines()
    result = [row.split("|") for row in rows]
    if len(result) != 20 or len({row[0] for row in result}) != 20:
        raise ValueError("Expected 20 distinct colors")
    for number, (hex_rgb, slug, name, german) in enumerate(result, 1):
        assert len(bytes.fromhex(hex_rgb)) == 3 and slug.startswith(f"{number:02}-")
        assert '"' not in name and german
    return result


def messages():
    rows = Path("art/messages.txt").read_text(encoding="utf-8").splitlines()
    result = {k: (int(f), t) for k, f, t in (l.split("|") for l in rows)}
    assert list(result) == ["kdetxt1", "kdetxt2", "kdetxt3"]
    assert all(f == 100 and '"' not in t for f,t in result.values())
    return result


def linear(value):
    c = value / 255
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def finish(rgb, fire, message=None, total=48):
    # The fire atlas already contains the red corona and yellow core.
    color = "1, 1, 1" if fire else ", ".join(f"{linear(x):.8f}" for x in bytes.fromhex(rgb))
    atlas = "fire" if fire else "neutral"
    cols, fps = 4, (12 if message else 8)
    if message:
        atlas = message
    return f'''effect : "eut2.unlit.vcol.tex.flipsheet.a.rfx" {{
    diffuse : {{ {color} }}
    luminance_night : 100
    luminance_output : 1920
    animsheet_cfg_fps : {fps}
    animsheet_cfg_frames_row : {cols}
    animsheet_cfg_frames_total : {total}
    animsheet_cfg_loop_offset_rnd : 0
    animsheet_frame_width : {1/cols}
    animsheet_frame_height : {cols/total:.11f}
    texture : "texture_base" {{
        source : "/{ROOT}/{atlas}.tobj"
        sampler : default
    }}
}}
'''


def shop_material(icon):
    return f'''effect : "ui.rfx" {{
    texture : "texture" {{
        source : "/{ROOT}/{icon}.tobj"
        u_address : clamp
        v_address : clamp
        mip_filter : none
    }}
}}
'''


def accessory(truck, slot, code, name, icon, stem):
    base = f"{ROOT}/{truck}/{slot}"
    return f'''SiiNunit
{{
accessory_addon_data : {code}.{truck}.{slot}
{{
    name: "{name}"
    price: 1
    unlock: 0
    part_type: aftermarket
    icon: "{icon}"
    exterior_model: "/{base}/{stem}.pmd"
    interior_model: "/{base}/cab.pmd"
    exterior_model_uk: "/{base}/{stem}_uk.pmd"
    interior_model_uk: "/{base}/cab_uk.pmd"
}}
}}
'''


def static_material(path):
    return f'''effect : "eut2.dif.spec.rfx" {{
    additional_ambient : 0
    diffuse : {{ 1, 1, 1 }}
    reflection : 0
    shininess : 15
    specular : {{ 0, 0, 0 }}
    texture : "texture_base" {{
        source : "/{path}.tobj"
        mip_filter : none
        u_address : clamp
        v_address : clamp
    }}
}}
'''


def compact_animation(dds):
    """Use the first linear-light 2x2 mip as the top level, preserving all other mips."""
    header = bytearray(dds[:148])
    h, w, pitch = unpack_from("<3I", header, 12)
    levels, = unpack_from("<I", header, 28)
    assert w == 3840 and h % 96 == 0 and pitch == w*4 and levels == 12
    pack_into("<3I", header, 12, h//2, w//2, pitch//2)
    pack_into("<I", header, 28, levels-1)
    return bytes(header) + dds[148 + pitch*h:]


def package(write_obj=False):
    fits = json.loads(Path("src/mounts.json").read_text(encoding="utf-8"))
    palette = colors()
    signs = messages()
    with ZipFile(OUT, "w", allowZip64=False) as archive:
        def add(path, data):
            if path in archive.NameToInfo or len(path) >= 150:
                raise ValueError(path)
            info = ZipInfo(path, date_time=(2026, 12, 16, 0, 0, 0))
            info.create_system = 0
            archive.writestr(info, data, compress_type=ZIP_DEFLATED, compresslevel=7)
            info.external_attr = 0

        def texture(stem):
            pixels = (ART / f"{stem}.dds").read_bytes()
            if stem in ("neutral", "fire"):
                pixels = compact_animation(pixels)
            add(f"{ROOT}/{stem}.dds", pixels)
            add(f"{ROOT}/{stem}.tobj", texture_object(f"{ROOT}/{stem}.dds"))

        for filename in ("manifest.sii", "mod_description.txt"):
            add(filename, Path("mod", filename).read_text(encoding="utf-8"))
        add("license.txt", Path("LICENSE").read_text(encoding="utf-8"))
        add("mod_icon.jpg", (ART / "mod_icon.jpg").read_bytes())
        texture("neutral")
        texture("fire")
        texture("housing")
        casing = f"{ROOT}/housing.mat"
        ticker_materials = {code: descriptor(f"{ROOT}/{code}.mat", casing) for code in signs}
        add(casing, static_material(f"{ROOT}/housing"))
        # Both sockets resolve a given sign to the very same material resource.
        # The flipbook uses common time and zero randomized phase.
        for code, (frames, _) in signs.items():
            texture(code)
            texture(code+"_icon")
            add(f"{ROOT}/{code}.mat", finish("ffffff", False, code, frames))
            add(f"{UI}/{code}_icon.mat", shop_material(code+"_icon"))

        for i, (rgb, _, name, _) in enumerate(palette, 1):
            code = f"kde{i:02}"
            add(f"{ROOT}/{code}.mat", finish(rgb, i == 2))
            for side in ("l", "r"):
                icon = code + "_" + side
                texture(icon)
                add(f"{UI}/{icon}.mat", shop_material(icon))

        for truck, fit in fits.items():
            for slot in SLOTS:
                base = f"{ROOT}/{truck}/{slot}"
                defs = f"def/vehicle/truck/{truck}/accessory/{slot}"
                for code, (_, text) in signs.items():
                    add(f"{defs}/{code}.sii", accessory(truck, slot, code,
                        f"LED - {text}", code+"_icon", code))
                for i, (_, _, name, _) in enumerate(palette, 1):
                    code = f"kde{i:02}"
                    icon = code + ("_r" if slot == "drv_plate" else "_l")
                    add(f"{defs}/{code}.sii", accessory(truck, slot, code,
                        f"Devil Eyes {i:02} - {name}", icon, code))

                for rhd in (False, True):
                    suffix = "_uk" if rhd else ""
                    eye = panel(fit, slot, rhd)
                    back = housing(eye)
                    cab = housing(eye, capped=True)
                    add(f"{base}/cab{suffix}.pmg", geometry(*cab))
                    add(f"{base}/cab{suffix}.pmd", descriptor(casing))
                    tickers = {code: ticker(eye, frames) for code, (frames, _) in signs.items()}
                    for code, face in tickers.items():
                        add(f"{base}/{code}{suffix}.pmg", geometry(*face, back))
                        add(f"{base}/{code}{suffix}.pmd", ticker_materials[code])
                    binary = geometry(*eye, back)
                    for i in range(1, len(palette)+1):
                        code = f"kde{i:02}"
                        add(f"{base}/{code}{suffix}.pmg", binary)
                        add(f"{base}/{code}{suffix}.pmd", descriptor(f"{ROOT}/{code}.mat", casing))

                    if write_obj:
                        directory = Path("build/obj", truck)
                        directory.mkdir(exist_ok=True, parents=True)
                        drive = "rhd" if rhd else "lhd"
                        for label, mesh in dict(eye=eye, housing=back, cab=cab, **tickers).items():
                            export_obj(directory / f"{slot}_{drive}_{label}.obj", *mesh)
