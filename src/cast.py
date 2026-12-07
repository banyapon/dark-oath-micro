"""Turn a short prompt into a placed game, using the local model or keywords."""

from __future__ import annotations

import json
import os
import random
import re
import urllib.error
import urllib.request

BIOMES = ("wilds", "village", "ruins")
MODEL = os.environ.get("QWLLP_MODEL", "huihui_ai/qwen3-abliterated:4b")
HOST = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434")


def _actors(catalog):
    return {actor["id"]: actor for actor in catalog["actors"]}


def _hit_ids(text, catalog, role):
    found = []
    for actor in catalog["actors"]:
        if actor["role"] != role:
            continue
        if any(tag.lower() in text for tag in actor["tags"]):
            found.append(actor["id"])
    return found


def keyword_spec(prompt, catalog):
    text = prompt.lower()
    biome = "wilds"
    if any(word in text for word in ("ซาก", "ปราสาท", "โบสถ์", "ruins", "castle")):
        biome = "ruins"
    elif any(word in text for word in ("หมู่บ้าน", "village", "town")):
        biome = "village"

    number = re.search(r"(\d+)", text)
    count = int(number.group(1)) if number else 3
    count = max(1, min(5, count))

    players = _hit_ids(text, catalog, "player")
    allies = _hit_ids(text, catalog, "ally")
    npcs = _hit_ids(text, catalog, "npc")
    enemies = [actor_id for actor_id in _hit_ids(text, catalog, "enemy") if not actor_id.startswith("boss")]
    bosses = [actor_id for actor_id in _hit_ids(text, catalog, "enemy") if actor_id.startswith("boss")]

    if any(word in text for word in ("พันธมิตร", "เพื่อน", "ally")) and not allies:
        allies = ["ally1"] if _actors(catalog).get("ally1", {}).get("role") == "ally" else allies
    if any(word in text for word in ("ชาวบ้าน", "villager")):
        for actor in catalog["actors"]:
            if actor["role"] == "npc" and actor["id"] not in npcs:
                npcs.append(actor["id"])
            if len(npcs) >= 2:
                break
    peaceful = any(word in text for word in ("สงบ", "ไม่มีศัตรู", "no enemy"))
    if not enemies and not peaceful:
        enemies = ["enemy1"] if "enemy1" in _actors(catalog) else []
    if any(word in text for word in ("บอส", "boss")) and not bosses:
        bosses = [actor["id"] for actor in catalog["actors"] if actor["id"].startswith("boss")][:1]

    title = prompt.strip()
    if len(title) > 60:
        title = title[:60].rstrip()
    return {
        "title": title or "ด่านใหม่",
        "biome": biome,
        "player": players[0] if players else "hero1",
        "allies": allies[:2],
        "npcs": npcs[:3],
        "enemies": [{"id": actor_id, "count": count if len(enemies) == 1 else 1} for actor_id in enemies[:3]],
        "boss": bosses[0] if bosses else "",
    }


def _catalog_lines(catalog):
    lines = []
    for actor in catalog["actors"]:
        tags = ",".join(actor["tags"][:8])
        lines.append(f"{actor['id']} role={actor['role']} tags={tags}")
    return "\n".join(lines)


def llm_spec(prompt, catalog):
    schema = {
        "type": "object",
        "properties": {
            "title": {"type": "string"},
            "biome": {"type": "string", "enum": list(BIOMES)},
            "player": {"type": "string"},
            "allies": {"type": "array", "items": {"type": "string"}},
            "npcs": {"type": "array", "items": {"type": "string"}},
            "enemies": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "id": {"type": "string"},
                        "count": {"type": "integer"},
                    },
                    "required": ["id", "count"],
                },
            },
            "boss": {"type": "string"},
        },
        "required": ["title", "biome", "player", "allies", "npcs", "enemies", "boss"],
    }
    system = (
        "แปลงคำสั่งเป็น JSON ของด่านเกมเท่านั้น "
        "ใช้ได้เฉพาะ id ในรายการ ห้ามสร้าง id ใหม่ "
        "player ต้องเป็น role=player "
        "allies ว่างหรือเป็น role=ally "
        "npcs ว่างหรือเป็น role=npc "
        "enemies เป็น role=enemy ที่ไม่ได้ขึ้นต้นด้วย boss และ count เป็นจำนวนเต็ม 1 ถึง 4 "
        "boss เป็น id ที่ขึ้นต้นด้วย boss หรือเป็นสตริงว่าง "
        "allies และ npcs ต้องเป็น [] ถ้าคำสั่งไม่ได้ขอพันธมิตรหรือชาวบ้าน "
        "ถ้าไม่ระบุตัวละคร ให้ player=hero1 และมีศัตรูอย่างน้อย 1 "
        "title เป็นชื่อด่านสั้น\n"
        + _catalog_lines(catalog)
    )
    use_gpu = os.environ.get("QWLLP_GPU", "0") == "1"
    body = {
        "model": MODEL,
        "think": False,
        "stream": False,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": prompt + "\n/no_think"},
        ],
        "format": schema,
        "options": {
            "temperature": 0.3,
            "num_predict": 400,
            "num_ctx": 4096,
            "num_gpu": 999 if use_gpu else 0,
        },
    }
    request = urllib.request.Request(
        HOST.rstrip("/") + "/api/chat",
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=180) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.URLError as exc:
        raise RuntimeError(f"ollama ไม่ตอบ: {exc}") from exc
    content = (payload.get("message") or {}).get("content") or ""
    content = content.strip()
    if content.startswith("```"):
        content = re.sub(r"^```(?:json)?", "", content).strip()
        content = re.sub(r"```$", "", content).strip()
    try:
        return json.loads(content)
    except json.JSONDecodeError as exc:
        match = re.search(r"\{.*\}", content, re.S)
        if not match:
            raise RuntimeError("โมเดลไม่ได้ส่ง JSON") from exc
        return json.loads(match.group(0))


def validate(raw, catalog, prompt):
    known = _actors(catalog)
    fallback = keyword_spec(prompt, catalog)
    raw = raw if isinstance(raw, dict) else {}
    biome = raw.get("biome")
    if biome not in BIOMES:
        biome = fallback["biome"]

    def keep(actor_id, role):
        actor = known.get(actor_id)
        return actor_id if actor and actor["role"] == role else None

    player = keep(raw.get("player"), "player") or fallback["player"]
    if player not in known:
        players = [actor["id"] for actor in catalog["actors"] if actor["role"] == "player"]
        if not players:
            raise RuntimeError("ชุดภาพไม่มีตัวละครผู้เล่น")
        player = players[0]

    text = prompt.lower()

    def asked(actor_id, generics):
        actor = known.get(actor_id)
        if actor and any(tag.lower() in text for tag in actor["tags"]):
            return True
        return any(word in text for word in generics)

    allies = []
    for actor_id in raw.get("allies") or []:
        if keep(actor_id, "ally") and actor_id not in allies and asked(actor_id, ("พันธมิตร", "เพื่อน", "ally")):
            allies.append(actor_id)
    npcs = []
    for actor_id in raw.get("npcs") or []:
        if keep(actor_id, "npc") and actor_id not in npcs and asked(actor_id, ("ชาวบ้าน", "ชาวนา", "villager")):
            npcs.append(actor_id)

    enemies = []
    for item in raw.get("enemies") or []:
        if not isinstance(item, dict):
            continue
        actor_id = item.get("id")
        if not keep(actor_id, "enemy") or str(actor_id).startswith("boss"):
            continue
        count = item.get("count", 1)
        try:
            count = int(count)
        except (TypeError, ValueError):
            count = 1
        enemies.append({"id": actor_id, "count": max(1, min(4, count))})
    if not enemies:
        enemies = fallback["enemies"] or [{"id": "enemy1", "count": 2}]
        enemies = [item for item in enemies if item["id"] in known]

    boss = raw.get("boss") if isinstance(raw, dict) else ""
    if not (isinstance(boss, str) and boss.startswith("boss") and keep(boss, "enemy")):
        boss = fallback["boss"] if keep(fallback["boss"], "enemy") else ""

    title = raw.get("title") if isinstance(raw, dict) else ""
    if not isinstance(title, str) or not title.strip():
        title = fallback["title"]
    title = title.strip()[:60]

    total = sum(item["count"] for item in enemies) + (1 if boss else 0)
    width = max(28, min(64, 26 + total * 5))
    return {
        "title": title,
        "biome": biome,
        "player": player,
        "allies": allies[:2],
        "npcs": npcs[:3],
        "enemies": enemies[:4],
        "boss": boss,
        "width": width,
    }


def layout(spec, catalog, prompt):
    rng = random.Random(prompt)
    known = _actors(catalog)
    biome = spec["biome"]
    tile = catalog["tileSize"]
    world_w = spec["width"] * tile
    placed = []

    def add(actor_id, x, role, hp, speed, sight):
        actor = known[actor_id]
        placed.append(
            {
                "id": actor_id,
                "role": role,
                "x": int(x),
                "hp": hp,
                "speed": speed,
                "sight": sight,
                "range": 80 + rng.randint(0, 40),
                "bodyW": actor["bodyW"],
                "bodyH": actor["bodyH"],
                "frames": actor["frames"],
            }
        )

    add(spec["player"], 96, "player", 5, 120, 0)
    for index, actor_id in enumerate(spec["allies"]):
        add(actor_id, 64 - index * 8, "ally", 4, 90, 150)
    for index, actor_id in enumerate(spec["npcs"]):
        add(actor_id, 180 + index * 36, "npc", 3, 0, 0)

    cursor = 560
    for group in spec["enemies"]:
        for _ in range(group["count"]):
            add(group["id"], cursor, "enemy", 3, 48, 170)
            cursor += 150 + rng.randint(0, 40)
    if spec["boss"]:
        add(spec["boss"], max(cursor, world_w - 180), "enemy", 8, 36, 220)

    prop_pool = catalog["props"].get(biome) or catalog["props"].get("wilds") or []
    props = []
    if prop_pool:
        for x in range(360, world_w - 40, 220):
            props.append({"file": rng.choice(prop_pool), "x": x + rng.randint(-24, 24)})

    pickups = []
    if catalog.get("pickup"):
        for x in range(300, world_w - 120, 340):
            pickups.append({"file": catalog["pickup"], "x": x})

    return {
        "title": spec["title"],
        "biome": biome,
        "sky": catalog["sky"].get(biome, "#16171c"),
        "tile": tile,
        "worldW": world_w,
        "tiles": catalog["tiles"].get(biome) or catalog["tiles"]["wilds"],
        "moon": catalog.get("moon"),
        "props": props,
        "pickups": pickups,
        "actors": placed,
    }
