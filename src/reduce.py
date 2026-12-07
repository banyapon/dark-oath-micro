"""Fit a reduced CPU sprite kit from art/.

Painted frames become small indexed sprites that share one palette.
The kit is the visual half of the local game model.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from PIL import Image, ImageDraw

from src.tags import TAGS

HUMAN_H = 96
BOSS_H = 124
TREE_H = 168
HOUSE_H = 132
ARCH_H = 196
TILE = 32
COLORS = 24
FRAME_RE = re.compile(r"^(?P<id>.+)_(?P<action>idle|walk|attack|death)_(?P<frame>\d+)$", re.I)
SKIP_DIRS = {"sheets", "blood", "fire", "items", "camp"}


def _pixels(im):
    if hasattr(im, "get_flattened_data"):
        return list(im.get_flattened_data())
    return list(im.getdata())


def _opaque_bbox(im, threshold=32):
    im = im.convert("RGBA")
    w, h = im.size
    px = _pixels(im)
    xs = [i % w for i, c in enumerate(px) if c[3] > threshold]
    ys = [i // w for i, c in enumerate(px) if c[3] > threshold]
    if not xs:
        return None
    return (min(xs), min(ys), max(xs) + 1, max(ys) + 1)


def _sample_colors(im, limit=2500):
    px = [c[:3] for c in _pixels(im.convert("RGBA")) if c[3] > 140]
    if not px:
        return []
    step = max(1, len(px) // limit)
    return px[::step]


def _palette_from_samples(samples):
    if not samples:
        colors = [(20, 16, 18), (180, 180, 180)]
    else:
        side = 64
        sheet = Image.new("RGB", (side, side))
        pix = sheet.load()
        for i, color in enumerate(samples[: side * side]):
            pix[i % side, i // side] = color
        reduced = sheet.quantize(colors=COLORS, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
        raw = reduced.getpalette() or []
        count = min(COLORS, len(raw) // 3)
        colors = [tuple(raw[i * 3 : i * 3 + 3]) for i in range(count)]
        colors = [c for c in colors if c is not None]
    colors.sort(key=lambda c: 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2])
    pal = Image.new("P", (1, 1))
    flat = []
    for r, g, b in colors:
        flat.extend((r, g, b))
    flat.extend([0] * (768 - len(flat)))
    pal.putpalette(flat)
    ink = colors[0] if colors and sum(colors[0]) < 90 else (16, 12, 14)
    return pal, colors, ink


def _quantize(im, palette):
    alpha = im.getchannel("A")
    base = Image.new("RGB", im.size, (0, 0, 0))
    base.paste(im.convert("RGB"), mask=alpha)
    mapped = base.quantize(palette=palette, dither=Image.Dither.NONE).convert("RGBA")
    mapped.putalpha(alpha)
    return mapped


def _hard_alpha(im, threshold=128):
    im = im.convert("RGBA")
    alpha = im.getchannel("A").point(lambda v: 255 if v >= threshold else 0)
    im.putalpha(alpha)
    return im


def _outline(im, ink):
    im = im.convert("RGBA")
    px = im.load()
    w, h = im.size
    marks = []
    for y in range(h):
        for x in range(w):
            if px[x, y][3] < 128:
                continue
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nx, ny = x + dx, y + dy
                if nx < 0 or ny < 0 or nx >= w or ny >= h or px[nx, ny][3] < 128:
                    marks.append((x, y))
                    break
    r, g, b = ink
    for x, y in marks:
        px[x, y] = (r, g, b, 255)
    return im


def _downscale(im, height):
    im = im.convert("RGBA")
    if im.height <= 0:
        return im
    width = max(1, round(im.width * (height / im.height)))
    return im.resize((width, height), Image.Resampling.BOX)


def _fit_frame(im, scale, palette, ink, action, standing_h):
    box = _opaque_bbox(im)
    if box is None:
        return None
    cropped = im.convert("RGBA").crop(box)
    ratio = cropped.height / standing_h if standing_h else 1
    lying = action == "death" and cropped.width > cropped.height * 1.35 and ratio < 0.45
    if action == "attack" and ratio < 0.88 and not lying:
        scale = (0.88 * standing_h * scale) / cropped.height
    height = max(1, round(cropped.height * scale))
    width = max(1, round(cropped.width * scale))
    resized = cropped.resize((width, height), Image.Resampling.BOX)
    resized = _hard_alpha(resized)
    resized = _quantize(resized, palette)
    return _outline(resized, ink)


def _hex(color):
    return "#{:02x}{:02x}{:02x}".format(*color)


def _average(path):
    im = Image.open(path).convert("RGB")
    im = im.crop((0, 0, im.width, max(1, int(im.height * 0.45))))
    pixel = im.resize((1, 1), Image.Resampling.BOX).getpixel((0, 0))
    return pixel[:3]


def _save_prop(path, height, palette, ink, dest):
    im = Image.open(path)
    box = _opaque_bbox(im)
    if box is None:
        im = _downscale(im.convert("RGBA"), height)
        im = _hard_alpha(im)
    else:
        cropped = im.convert("RGBA").crop(box)
        im = _downscale(cropped, height)
        im = _hard_alpha(im)
        im = _quantize(im, palette)
        im = _outline(im, ink)
    dest.parent.mkdir(parents=True, exist_ok=True)
    im.save(dest)
    return im.size


def _collect_actors(sprite_root):
    found = []
    for folder in sorted(p for p in sprite_root.iterdir() if p.is_dir()):
        if folder.name.lower() in SKIP_DIRS:
            continue
        frames = {}
        actor_id = None
        for png in folder.glob("*.png"):
            match = FRAME_RE.match(png.stem)
            if not match:
                continue
            actor_id = match.group("id")
            action = match.group("action").lower()
            number = int(match.group("frame"))
            frames.setdefault(action, []).append((number, png))
        if not actor_id or "idle" not in frames:
            continue
        for action in frames:
            frames[action].sort(key=lambda item: item[0])
        found.append((actor_id, folder.name, frames))
    return found


def _role_for(folder_name, actor_id):
    if folder_name.startswith("hero") or actor_id.startswith("hero"):
        return "player"
    if folder_name.startswith("ally") or actor_id.startswith("ally"):
        return "ally"
    if folder_name.startswith("villager"):
        return "npc"
    if folder_name.startswith(("enemy", "boss", "skel")) or actor_id.startswith(("enemy", "boss", "skel")):
        return "enemy"
    return None


def fit(root: Path) -> Path:
    root = Path(root)
    art = root / "art"
    kit = root / "model" / "kit"
    actor_dir = kit / "actors"
    tile_dir = kit / "tiles"
    prop_dir = kit / "props"
    for folder in (actor_dir, tile_dir, prop_dir):
        folder.mkdir(parents=True, exist_ok=True)

    actors = _collect_actors(art / "sprites")
    samples = []
    idles = []
    for actor_id, _folder, frames in actors:
        idle_path = frames["idle"][0][1]
        idle = Image.open(idle_path)
        idles.append(idle_path)
        samples.extend(_sample_colors(idle, 800))

    extra_samples = [
        art / "env" / "ground_dirt_tile.png",
        art / "env" / "tree_1.png",
        art / "env" / "house_timber.png",
        art / "environment" / "act4" / "ground_reclaim_tile.png",
        art / "sprites" / "Items" / "icon_50.png",
    ]
    for path in extra_samples:
        if path.exists():
            samples.extend(_sample_colors(Image.open(path), 600))

    if len(samples) > 4096:
        step = len(samples) / 4096
        samples = [samples[int(i * step)] for i in range(4096)]
    palette, colors, ink = _palette_from_samples(samples)

    manifest_actors = []
    preview_cells = []
    for actor_id, folder_name, frames in actors:
        role = _role_for(folder_name, actor_id)
        if role is None:
            continue
        idle_im = Image.open(frames["idle"][0][1])
        box = _opaque_bbox(idle_im)
        if box is None:
            continue
        body_h = box[3] - box[1]
        target = BOSS_H if actor_id.startswith("boss") else HUMAN_H if role != "npc" else 88
        scale = target / body_h
        stored = {}
        body_w = 20
        for action, items in frames.items():
            stored[action] = []
            for number, path in items:
                fitted = _fit_frame(Image.open(path), scale, palette, ink, action, body_h)
                if fitted is None:
                    continue
                name = f"{actor_id}_{action}_{number}.png"
                fitted.save(actor_dir / name)
                stored[action].append(f"actors/{name}")
                if action == "idle" and number == items[0][0]:
                    body_w = max(12, round(fitted.width * 0.34))
                    preview_cells.append((actor_id, fitted))
        if not stored.get("idle"):
            continue
        manifest_actors.append(
            {
                "id": actor_id,
                "role": role,
                "tags": TAGS.get(actor_id, [actor_id]),
                "bodyW": body_w,
                "bodyH": target,
                "frames": stored,
            }
        )
        print(f"actor {actor_id} ({role})")

    def write_tile(im, name):
        im = _hard_alpha(im, threshold=1)
        im = _quantize(im, palette)
        tile_dir.mkdir(parents=True, exist_ok=True)
        im.save(tile_dir / name)
        return f"tiles/{name}"

    def crop_tiles(source, prefix, origins):
        if not source.exists():
            return []
        image = Image.open(source).convert("RGBA")
        paths = []
        for index, (x, y) in enumerate(origins):
            size = min(96, image.width - x, image.height - y)
            if size < 8:
                continue
            crop = image.crop((x, y, x + size, y + size)).resize((TILE, TILE), Image.Resampling.BOX)
            paths.append(write_tile(crop, f"{prefix}_{index}.png"))
        return paths

    def seamless_tile(source, name):
        if not source.exists():
            return []
        image = Image.open(source).convert("RGBA").resize((TILE, TILE), Image.Resampling.BOX)
        return [write_tile(image, name)]

    dirt = art / "env" / "ground_dirt_tile.png"
    reclaim = art / "environment" / "act4" / "ground_reclaim_tile.png"
    wild_tiles = crop_tiles(dirt, "wilds", [(40, 40), (180, 90), (300, 240), (90, 340)])
    ruin_tiles = seamless_tile(reclaim, "ruins_0.png") or wild_tiles

    props = {"wilds": [], "village": [], "ruins": []}

    def add_prop(src, height, biome, name):
        if not src.exists():
            return
        dest = prop_dir / name
        _save_prop(src, height, palette, ink, dest)
        props[biome].append(f"props/{name}")

    for index, name in enumerate(("tree_1.png", "tree_2.png", "tree_3.png"), start=1):
        add_prop(art / "env" / name, TREE_H, "wilds", f"tree_{index}.png")
    add_prop(art / "environment" / "act4" / "prop_tree.png", TREE_H, "ruins", "ruin_tree.png")
    for biome in ("village", "ruins"):
        props[biome].extend(props["wilds"][:1])
    for index, name in enumerate(("house_timber.png", "house_stone.png", "house_thatch.png"), start=1):
        add_prop(art / "env" / name, HOUSE_H, "village", f"house_{index}.png")
    add_prop(art / "environment" / "act4" / "prop_arch.png", ARCH_H, "ruins", "arch.png")

    moon_path = art / "env" / "gothic_moon.png"
    moon_rel = None
    if moon_path.exists():
        _save_prop(moon_path, 56, palette, ink, prop_dir / "moon.png")
        moon_rel = "props/moon.png"

    pickup_rel = None
    potion = art / "sprites" / "Items" / "icon_50.png"
    if potion.exists():
        icon = _hard_alpha(Image.open(potion).convert("RGBA"), threshold=1)
        icon = _quantize(icon, palette)
        icon.save(prop_dir / "potion.png")
        pickup_rel = "props/potion.png"

    sky = {
        "wilds": _hex(_average(art / "env" / "sky_gothic_tile.png")) if (art / "env" / "sky_gothic_tile.png").exists() else "#17181c",
        "village": "#241c18",
        "ruins": _hex(_average(art / "environment" / "act4" / "sky_reclaim_tile.png")) if (art / "environment" / "act4" / "sky_reclaim_tile.png").exists() else "#14141a",
    }

    _write_preview(kit / "preview.png", preview_cells, colors)

    manifest = {
        "name": "dark-oath-micro",
        "palette": [_hex(c) for c in colors],
        "ink": _hex(ink),
        "sky": sky,
        "tileSize": TILE,
        "tiles": {"wilds": wild_tiles, "village": wild_tiles, "ruins": ruin_tiles},
        "props": props,
        "moon": moon_rel,
        "pickup": pickup_rel,
        "actors": manifest_actors,
    }
    dest = kit / "manifest.json"
    dest.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"kit {dest} actors={len(manifest_actors)} colors={len(colors)}")
    return dest


def _write_preview(path, cells, colors):
    cell_w, cell_h = 150, 168
    cols = 8
    rows = max(1, (len(cells) + cols - 1) // cols)
    sheet = Image.new("RGB", (cols * cell_w, rows * cell_h + 28), (12, 13, 16))
    draw = ImageDraw.Draw(sheet)
    for i, color in enumerate(colors):
        draw.rectangle((4 + i * 14, 6, 16 + i * 14, 18), fill=color)
    for index, (actor_id, image) in enumerate(cells):
        col = index % cols
        row = index // cols
        x = col * cell_w
        y = 28 + row * cell_h
        ox = x + (cell_w - image.width) // 2
        oy = y + cell_h - 18 - image.height
        sheet.paste(image, (ox, max(y, oy)), image)
        draw.text((x + 4, y + cell_h - 14), actor_id, fill=(220, 210, 196))
    path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(path)
