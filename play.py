"""Ask the local CPU model for a stage, then write a playable game."""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

from src.cast import MODEL, keyword_spec, layout, llm_spec, validate
from src.emit import emit
from src.reduce import fit

HELP = """ใช้โมเดลท้องถิ่นวางด่านจากคำสั่ง แล้วได้เกมในโฟลเดอร์ games/

  python fit.py
  python play.py "ป่ามืด อัศวินดาบ พบคนถือขวาน 3 ตัว"
  python play.py "หมู่บ้าน ชาวบ้านกับพันธมิตรโล่ โครงกระดูก 4 ตัว"
  python play.py --no-llm "ซากปราสาท บอสและลูกตุ้ม 2 ตัว"

เปิดไฟล์ index.html ในเกมที่สร้าง เดินด้วย A D กระโดดด้วย Space โจมตีด้วย J
โมเดลถูกเรียกครั้งเดียวตอนสร้างด่าน ตัวเกมเองรันบนเบราว์เซอร์โดยไม่ใช้โมเดล
"""


def main():
    parser = argparse.ArgumentParser(description="สร้างเกมด้านข้างจากคำสั่งสั้นๆ", add_help=False)
    parser.add_argument("prompt", nargs="*", help="คำอธิบายด่าน")
    parser.add_argument("--no-llm", action="store_true", help="ไม่เรียก Ollama ใช้ตัวจับคำในเครื่อง")
    parser.add_argument("--list", action="store_true", help="แสดงตัวละครในชุดที่ลดแล้ว")
    parser.add_argument("-h", "--help", action="store_true")
    args = parser.parse_args()
    if args.help:
        print(HELP)
        return 0

    root = Path(__file__).resolve().parent
    manifest = root / "model" / "kit" / "manifest.json"
    if not manifest.exists():
        fit(root)
    catalog = json.loads(manifest.read_text(encoding="utf-8"))

    if args.list:
        for actor in catalog["actors"]:
            print(f"{actor['id']:12} {actor['role']:7} {', '.join(actor['tags'])}")
        return 0

    prompt = " ".join(args.prompt).strip()
    if not prompt:
        print(HELP)
        return 1

    source = "keyword"
    if args.no_llm:
        raw = keyword_spec(prompt, catalog)
    else:
        print(f"วางด่านด้วยโมเดลท้องถิ่น {MODEL} บน CPU")
        try:
            raw = llm_spec(prompt, catalog)
            source = "ollama"
        except Exception as exc:
            print(f"โมเดลใช้ไม่ได้ ({exc}) ใช้ตัวจับคำแทน")
            raw = keyword_spec(prompt, catalog)
    spec = validate(raw, catalog, prompt)
    world = layout(spec, catalog, prompt)
    dest = emit(world, root, prompt)
    print(f"ที่มา {source}")
    print(f"ด่าน {spec['title']} | {spec['biome']} | ผู้เล่น {spec['player']} | ศัตรู {spec['enemies']} | บอส {spec['boss'] or '-'}")
    print(dest / "index.html")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
