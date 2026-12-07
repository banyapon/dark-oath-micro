---
pretty_name: Dark Oath Micro
license: other
language:
  - th
  - en
tags:
  - game
  - sprite
  - ollama
  - cpu
---

# Dark Oath Micro

Local CPU stage compiler for a side-view Dark Oath game. A short Thai or English prompt goes to an Ollama chat model once. The model picks a biome and a cast. This repo then builds a browser game from a 24-color sprite kit reduced from the game's `art/` pack. Gameplay does not call the model.

This repository is the generator and the reduced kit. It is not a new set of neural-network weights.

Source and the full art pack: https://github.com/banyapon/dark-oath-micro

## Use

Requirements: Python 3.10+, Pillow, and Ollama on `http://127.0.0.1:11434`.

```powershell
pip install pillow
python fit.py
python play.py "ป่ามืด อัศวินดาบ พบคนถือขวาน 3 ตัว"
```

Open the printed `games/<stage>/index.html`.

| Key | Action |
| --- | --- |
| A D | Move |
| Space | Jump |
| J | Attack, four frames at standing scale |
| R | Restart |

A defeated fighter plays the fall, lies down, then fades out.

Default model:

```text
huihui_ai/qwen3-abliterated:4b
```

Override with `QWLLP_MODEL`. CPU is the default. Set `QWLLP_GPU=1` to let Ollama use a GPU. If Ollama is down:

```powershell
python play.py --no-llm "ซากปราสาท บอสและลูกตุ้ม 2 ตัว"
```

## Prompt words

| Words | Result |
| --- | --- |
| ป่า, forest | Woods and dirt |
| หมู่บ้าน, village | Houses and villagers |
| ซาก, ปราสาท, ruins | Ruin and stone ground |
| อัศวิน, ดาบ | hero1 |
| ค้อน | hero2 |
| ธนู | hero3 |
| หอก | hero4 |
| พันธมิตร, โล่ | ally1 |
| ขวาน | enemy1 |
| แม่มด, คทา | enemy2 |
| ลูกตุ้ม | enemy5 |
| โครงกระดูก | skel1 |
| บอส | boss1 |
| ชาวบ้าน | Two villagers |

A number such as `3 ตัว` sets the enemy count.

## Editors

VS Code chat: install the Ollama extension `Ollama.ollama` (VS Code 1.127+) and pick this model in the chat picker. Copilot inline completions stay on GitHub's model.

OpenCode:

```powershell
npm install -g opencode-ai
ollama launch opencode --model huihui_ai/qwen3-abliterated:4b
```

OpenCode expects a context window of at least 64k.

## Layout

| Path | Role |
| --- | --- |
| `fit.py` | Reduce `art/` into `model/kit/` |
| `play.py` | Compile one stage |
| `src/` | Reducer, prompt parser, HTML emitter |
| `runtime/` | Browser game |
| `model/kit/` | 24-color sprites, about 96px tall |
| `games/` | Generated stages |

The kit only restages characters that already exist under `art/sprites/`. New frames use the names `<id>_idle_1.png`, `_walk_1`–`_walk_4`, `_attack_1`–`_attack_4`, and `_death_1`–`_death_4`. Run `python fit.py` again after adding them.

## Attribution

The potion icon is from Henrique Lazarini, CC BY. See `art/sprites/Items/info.txt`. The other pictures belong to the Dark Oath art pack.

## Upload this card

Hugging Face renders `README.md` at the repository root. From a checkout of this project, the card in this file is the page to publish. Example for a dataset repo:

```powershell
hf repos create banyapon/dark-oath-micro --type dataset --public
hf upload banyapon/dark-oath-micro huggingface/README.md README.md --repo-type dataset
hf upload banyapon/dark-oath-micro fit.py fit.py --repo-type dataset
hf upload banyapon/dark-oath-micro play.py play.py --repo-type dataset
hf upload banyapon/dark-oath-micro src src --repo-type dataset
hf upload banyapon/dark-oath-micro runtime runtime --repo-type dataset
hf upload banyapon/dark-oath-micro model/kit model/kit --repo-type dataset
```

Leave out `games/` and the original `art/` pack unless you mean to publish those files too.
