"""Write a self-contained browser game from a placed spec."""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path


def _slug(title, prompt):
    chars = []
    for char in title.lower():
        if char.isalnum() or "\u0e00" <= char <= "\u0e7f":
            chars.append(char)
        elif chars and chars[-1] != "-":
            chars.append("-")
    cleaned = "".join(chars).strip("-")
    digest = hashlib.sha1(prompt.encode("utf-8")).hexdigest()[:4]
    return f"{(cleaned or 'game')[:36]}-{digest}"


def _copy_asset(kit: Path, rel: str, dest_dir: Path, used: dict):
    if rel in used:
        return used[rel]
    source = kit / rel
    name = Path(rel).name
    target = dest_dir / name
    if source.exists():
        shutil.copyfile(source, target)
    used[rel] = f"assets/{name}"
    return used[rel]


def emit(world, root: Path, prompt: str) -> Path:
    root = Path(root)
    kit = root / "model" / "kit"
    game_dir = root / "games" / _slug(world["title"], prompt)
    asset_dir = game_dir / "assets"
    if game_dir.exists():
        shutil.rmtree(game_dir)
    asset_dir.mkdir(parents=True)
    used = {}

    def rel(path):
        return _copy_asset(kit, path, asset_dir, used) if path else None

    client = {
        "title": world["title"],
        "sky": world["sky"],
        "tile": world["tile"],
        "worldW": world["worldW"],
        "tiles": [rel(path) for path in world["tiles"]],
        "moon": rel(world.get("moon")),
        "props": [{"file": rel(item["file"]), "x": item["x"]} for item in world["props"]],
        "pickups": [{"file": rel(item["file"]), "x": item["x"]} for item in world["pickups"]],
        "actors": [],
    }
    for actor in world["actors"]:
        frames = {}
        for action, paths in actor["frames"].items():
            frames[action] = [rel(path) for path in paths]
        client["actors"].append(
            {
                "id": actor["id"],
                "role": actor["role"],
                "x": actor["x"],
                "hp": actor["hp"],
                "speed": actor["speed"],
                "sight": actor["sight"],
                "range": actor["range"],
                "bodyW": actor["bodyW"],
                "bodyH": actor["bodyH"],
                "frames": frames,
            }
        )

    runtime = Path(__file__).resolve().parents[1] / "runtime"
    shutil.copyfile(runtime / "game.js", game_dir / "game.js")
    shell = (runtime / "shell.html").read_text(encoding="utf-8")
    spec_json = json.dumps(client, ensure_ascii=False).replace("<", "\\u003c")
    page = shell.replace("__TITLE__", client["title"].replace("<", "")).replace("__SPEC__", spec_json)
    (game_dir / "index.html").write_text(page, encoding="utf-8")
    (game_dir / "spec.json").write_text(json.dumps(client, ensure_ascii=False, indent=2), encoding="utf-8")
    return game_dir
