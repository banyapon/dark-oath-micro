"use strict";

const spec = JSON.parse(document.getElementById("spec").textContent);
const canvas = document.getElementById("c");
const ctx = canvas.getContext("2d");
const VIEW_W = 480;
const VIEW_H = 270;
const GROUND = 196;
const keys = Object.create(null);
const demo = new URLSearchParams(location.search).has("demo");

const state = {
  mode: "play",
  cam: 0,
  time: 0,
  banner: 2.4,
};

function loadImage(src) {
  return new Promise((resolve) => {
    if (!src) {
      resolve(null);
      return;
    }
    const image = new Image();
    image.onload = () => resolve(image);
    image.onerror = () => resolve(null);
    image.src = src;
  });
}

function preloadFrames(frames) {
  const actions = {};
  const jobs = [];
  Object.keys(frames).forEach((action) => {
    actions[action] = [];
    frames[action].forEach((src, index) => {
      jobs.push(loadImage(src).then((image) => {
        actions[action][index] = image;
      }));
    });
  });
  return Promise.all(jobs).then(() => actions);
}

function makeActor(def, images) {
  return {
    id: def.id,
    role: def.role,
    x: def.x,
    foot: GROUND,
    vx: 0,
    vy: 0,
    face: 1,
    hp: def.hp,
    maxHp: def.hp,
    speed: def.speed,
    sight: def.sight,
    home: def.x,
    range: def.range,
    bodyW: Math.max(22, def.bodyW),
    bodyH: def.bodyH,
    frames: images,
    anim: "idle",
    animT: Math.random(),
    onGround: true,
    alive: true,
    dying: false,
    hidden: false,
    alpha: 1,
    deathT: 0,
    attackT: 0,
    attackCd: 0,
    swing: 0,
    didHit: false,
    hurtT: 0,
    hitSwing: -1,
  };
}

function hasFrame(actor, action) {
  return (actor.frames[action] || []).some(Boolean);
}

function beginDeath(actor) {
  if (!actor || actor.dying || actor.hidden) return;
  actor.dying = true;
  actor.hp = 0;
  actor.vx = 0;
  actor.vy = 0;
  actor.attackT = 0;
  actor.anim = hasFrame(actor, "death") ? "death" : "idle";
  actor.animT = 0;
  actor.deathT = 0;
  actor.alpha = 1;
}

function bodyOf(actor) {
  const h = Math.max(16, actor.bodyH * 0.5);
  return {
    x: actor.x - actor.bodyW / 2,
    y: actor.foot - h,
    w: actor.bodyW,
    h: h,
  };
}

function overlap(a, b) {
  return a.x < b.x + b.w && a.x + a.w > b.x && a.y < b.y + b.h && a.y + a.h > b.y;
}

function attackBox(actor) {
  const width = 30;
  const height = 24;
  const x = actor.face > 0 ? actor.x + 6 : actor.x - 6 - width;
  return { x, y: actor.foot - actor.bodyH * 0.62, w: width, h: height };
}

function currentFrame(actor) {
  if (actor.anim === "death") {
    const list = (actor.frames.death || actor.frames.idle || []).filter(Boolean);
    if (!list.length) return null;
    const index = Math.min(list.length - 1, Math.floor(actor.animT / 0.16));
    return list[index];
  }
  if (actor.anim === "attack") {
    const list = (actor.frames.attack || actor.frames.idle || []).filter(Boolean);
    if (!list.length) return null;
    const elapsed = Math.max(0, 0.36 - actor.attackT);
    const index = Math.min(list.length - 1, Math.floor((elapsed / 0.36) * list.length));
    return list[index];
  }
  const list = (actor.frames[actor.anim] || actor.frames.idle || []).filter(Boolean);
  if (!list.length) return null;
  const fps = actor.anim === "walk" ? 8 : 3;
  return list[Math.floor(actor.animT * fps) % list.length];
}

let player;
let actors = [];
let enemies = [];
let images = {};
let tiles = [];
let moon = null;
let props = [];
let pickups = [];

function boot(loaded) {
  tiles = loaded.tiles.filter(Boolean);
  moon = loaded.moon;
  props = loaded.props.filter((item) => item.image);
  pickups = loaded.pickups.filter((item) => item.image).map((item) => ({
    image: item.image,
    x: item.x,
    taken: false,
  }));
  actors = loaded.actors.map((item) => makeActor(item.def, item.images));
  player = actors.find((actor) => actor.role === "player");
  enemies = actors.filter((actor) => actor.role === "enemy");
  canvas.focus();
  requestAnimationFrame(loop);
}

function wantsJump() {
  return keys[" "] || keys["w"] || keys["arrowup"];
}

function wantsAttack() {
  return keys["j"] || keys["k"] || keys["z"];
}

function moveAxis() {
  let move = 0;
  if (keys["arrowleft"] || keys["a"]) move -= 1;
  if (keys["arrowright"] || keys["d"]) move += 1;
  return move;
}

function nearestEnemy(actor, limit) {
  let best = null;
  let bestDist = limit;
  enemies.forEach((enemy) => {
    if (!enemy.alive || enemy.dying) return;
    const dist = Math.abs(enemy.x - actor.x);
    if (dist < bestDist) {
      best = enemy;
      bestDist = dist;
    }
  });
  return best;
}

function damageEnemy(enemy, swing, face) {
  if (!enemy.alive || enemy.dying || enemy.hitSwing === swing) return;
  enemy.hitSwing = swing;
  enemy.hp -= 1;
  enemy.hurtT = 0.16;
  enemy.vx = face * 90;
  if (enemy.hp <= 0) beginDeath(enemy);
}

function update(dt) {
  if (state.mode !== "play" || !player) return;
  state.time += dt;
  if (state.banner > 0) state.banner -= dt;

  const move = player.alive && !player.dying ? moveAxis() : 0;
  if (player.dying) {
    player.vx = 0;
  } else if (player.hurtT > 0.55) {
    player.vx *= 0.9;
  } else if (player.alive) {
    player.vx = move * player.speed;
    if (move) player.face = move < 0 ? -1 : 1;
  } else {
    player.vx = 0;
  }
  if (player.alive && !player.dying && wantsJump() && player.onGround) {
    player.vy = -440;
    player.onGround = false;
  }
  if (player.alive && !player.dying && wantsAttack() && player.attackCd <= 0 && player.attackT <= 0) {
    player.attackT = 0.36;
    player.attackCd = 0.48;
    player.swing += 1;
    player.didHit = false;
  }

  actors.forEach((actor) => {
    if (actor === player || !actor.alive || actor.dying) return;
    if (actor.role === "enemy") {
      const dist = player.alive ? player.x - actor.x : 9999;
      if (player.alive && Math.abs(dist) < actor.sight) {
        actor.face = dist < 0 ? -1 : 1;
        actor.vx = actor.face * actor.speed;
      } else {
        if (actor.x > actor.home + actor.range) actor.face = -1;
        if (actor.x < actor.home - actor.range) actor.face = 1;
        actor.vx = actor.face * actor.speed * 0.7;
      }
    } else if (actor.role === "ally") {
      const target = nearestEnemy(actor, 240);
      if (target) {
        const gap = target.x - actor.x;
        actor.face = gap < 0 ? -1 : 1;
        if (Math.abs(gap) > 28) {
          actor.vx = actor.face * actor.speed;
        } else {
          actor.vx = 0;
          if (actor.attackCd <= 0 && actor.attackT <= 0) {
            actor.attackT = 0.36;
            actor.attackCd = 0.7;
            actor.swing += 1;
            actor.didHit = false;
          }
        }
      } else {
        const anchor = player.x - 42;
        const gap = anchor - actor.x;
        actor.vx = Math.abs(gap) > 6 ? Math.sign(gap) * actor.speed : 0;
        if (actor.vx) actor.face = actor.vx < 0 ? -1 : 1;
      }
    } else {
      actor.vx = 0;
    }
  });

  actors.forEach((actor) => {
    if (actor.hidden || (!actor.alive && !actor.dying)) return;
    actor.vy += 1500 * dt;
    actor.x += actor.vx * dt;
    actor.foot += actor.vy * dt;
    if (actor.foot >= GROUND) {
      actor.foot = GROUND;
      actor.vy = 0;
      actor.onGround = true;
    } else {
      actor.onGround = false;
    }
    actor.x = Math.max(20, Math.min(spec.worldW - 20, actor.x));
    if (actor.dying) {
      actor.vx = 0;
      actor.anim = hasFrame(actor, "death") ? "death" : "idle";
      actor.deathT += dt;
      actor.animT += dt;
      const count = Math.max(1, (actor.frames.death || []).filter(Boolean).length);
      const play = count * 0.16;
      const hold = 0.4;
      const fade = 0.45;
      if (actor.deathT < play + hold) actor.alpha = 1;
      else actor.alpha = Math.max(0, 1 - (actor.deathT - play - hold) / fade);
      if (actor.deathT >= play + hold + fade) {
        actor.dying = false;
        actor.alive = false;
        actor.hidden = true;
        actor.alpha = 0;
        if (actor === player) state.mode = "lose";
      }
      return;
    }
    if (actor.attackT > 0) {
      actor.anim = "attack";
      actor.attackT -= dt;
    } else if (Math.abs(actor.vx) > 8 && actor.onGround) {
      actor.anim = "walk";
    } else {
      actor.anim = "idle";
    }
    actor.animT += dt;
    if (actor.attackCd > 0) actor.attackCd -= dt;
    if (actor.hurtT > 0) actor.hurtT -= dt;
  });

  function strike(attacker) {
    if (attacker.attackT <= 0.08 || attacker.attackT >= 0.28 || attacker.didHit) return;
    const box = attackBox(attacker);
    enemies.forEach((enemy) => {
      if (enemy.dying || !enemy.alive) return;
      if (overlap(box, bodyOf(enemy))) damageEnemy(enemy, attacker.swing, attacker.face);
    });
    attacker.didHit = true;
  }
  if (player.alive && !player.dying) strike(player);
  actors.forEach((actor) => {
    if (actor.role === "ally" && actor.alive && !actor.dying) strike(actor);
  });

  if (player.alive && !player.dying && player.hurtT <= 0) {
    enemies.forEach((enemy) => {
      if (!enemy.alive || enemy.dying || !overlap(bodyOf(player), bodyOf(enemy))) return;
      player.hp -= 1;
      player.hurtT = 0.85;
      player.vy = -160;
      player.vx = Math.sign(player.x - enemy.x) * 120 || -120;
      if (player.hp <= 0) beginDeath(player);
    });
  }

  pickups.forEach((pickup) => {
    if (pickup.taken || !player.alive) return;
    if (Math.abs(player.x - pickup.x) < 18 && Math.abs(player.foot - GROUND) < 8) {
      pickup.taken = true;
      player.hp = Math.min(player.maxHp, player.hp + 1);
    }
  });

  const cleared = enemies.length && enemies.every((enemy) => enemy.hidden);
  if (player.alive && !player.dying && cleared) state.mode = "win";

  const maxCam = Math.max(0, spec.worldW - VIEW_W);
  state.cam = Math.max(0, Math.min(maxCam, player.x - VIEW_W * 0.38));
}

function drawActor(actor) {
  if (actor.hidden || (!actor.alive && !actor.dying)) return;
  const image = currentFrame(actor);
  if (!image) return;
  const dx = Math.round(actor.x - state.cam - image.width / 2);
  const dy = Math.round(actor.foot - image.height);
  ctx.save();
  ctx.globalAlpha = actor.alpha == null ? 1 : actor.alpha;
  if (actor.face < 0) {
    ctx.translate(Math.round(actor.x - state.cam), dy);
    ctx.scale(-1, 1);
    ctx.drawImage(image, Math.round(-image.width / 2), 0);
  } else {
    ctx.drawImage(image, dx, dy);
  }
  ctx.restore();
  if (actor.hurtT > 0) {
    ctx.fillStyle = "#c83a3a";
    ctx.fillRect(Math.round(actor.x - state.cam - 6), dy - 6, 12, 3);
  }
  if (actor.role === "enemy" && actor.alive && actor.maxHp > 3) {
    const bw = 28;
    const bx = Math.round(actor.x - state.cam - bw / 2);
    const by = dy - 8;
    ctx.fillStyle = "#1a1212";
    ctx.fillRect(bx, by, bw, 4);
    ctx.fillStyle = "#a32626";
    ctx.fillRect(bx, by, Math.max(0, bw * (actor.hp / actor.maxHp)), 4);
  }
}

function drawOverlay(text) {
  ctx.fillStyle = "rgba(8, 8, 10, 0.55)";
  ctx.fillRect(0, 0, VIEW_W, VIEW_H);
  ctx.fillStyle = "#f2eadc";
  ctx.font = "20px Tahoma, sans-serif";
  ctx.textAlign = "center";
  ctx.fillText(text, VIEW_W / 2, VIEW_H / 2);
  ctx.font = "12px Tahoma, sans-serif";
  ctx.fillText("R เริ่มใหม่", VIEW_W / 2, VIEW_H / 2 + 24);
  ctx.textAlign = "left";
}

function draw() {
  ctx.imageSmoothingEnabled = false;
  ctx.fillStyle = spec.sky;
  ctx.fillRect(0, 0, VIEW_W, VIEW_H);
  ctx.fillStyle = "rgba(255, 214, 170, 0.08)";
  ctx.fillRect(0, GROUND - 48, VIEW_W, 48);
  if (moon) {
    ctx.drawImage(moon, VIEW_W - moon.width - 28, 18);
  }
  if (tiles.length) {
    const tileStart = Math.floor(state.cam / spec.tile) * spec.tile;
    for (let x = tileStart; x < state.cam + VIEW_W + spec.tile; x += spec.tile) {
      const image = tiles[Math.abs(Math.floor(x / spec.tile)) % tiles.length];
      if (!image) continue;
      for (let row = 0; row < 3; row += 1) {
        ctx.drawImage(image, Math.round(x - state.cam), GROUND + row * spec.tile, spec.tile, spec.tile);
      }
    }
  }
  props.forEach((prop) => {
    const image = prop.image;
    ctx.drawImage(image, Math.round(prop.x - state.cam - image.width / 2), GROUND - image.height);
  });
  pickups.forEach((pickup) => {
    if (pickup.taken) return;
    const image = pickup.image;
    const bob = Math.sin(state.time * 4 + pickup.x) * 1.5;
    ctx.drawImage(image, Math.round(pickup.x - state.cam - image.width / 2), Math.round(GROUND - image.height - 4 + bob));
  });
  const drawList = actors.filter((actor) => !actor.hidden && (actor.alive || actor.dying));
  drawList.sort((a, b) => a.x - b.x);
  drawList.forEach(drawActor);

  for (let i = 0; i < (player ? player.maxHp : 0); i += 1) {
    ctx.fillStyle = i < player.hp ? "#a32626" : "#2a2424";
    ctx.fillRect(10 + i * 14, 10, 10, 10);
  }
  if (state.banner > 0 && state.mode === "play") {
    ctx.fillStyle = "#f2eadc";
    ctx.font = "16px Tahoma, sans-serif";
    ctx.textAlign = "center";
    ctx.fillText(spec.title, VIEW_W / 2, 28);
    ctx.textAlign = "left";
  }
  if (state.mode === "win") drawOverlay("เคลียร์ด่าน");
  if (state.mode === "lose") drawOverlay("แพ้");
}

let last = 0;
function loop(now) {
  const dt = Math.min(0.033, (now - last) / 1000 || 0.016);
  last = now;
  if (demo && state.mode === "play") {
    keys["d"] = true;
    keys["j"] = Math.floor(now / 500) % 2 === 0;
  }
  update(dt);
  draw();
  requestAnimationFrame(loop);
}

addEventListener("keydown", (event) => {
  keys[event.key.toLowerCase()] = true;
  if ([" ", "arrowup", "arrowdown", "arrowleft", "arrowright"].includes(event.key.toLowerCase())) {
    event.preventDefault();
  }
  if (event.key.toLowerCase() === "r") location.reload();
});
addEventListener("keyup", (event) => {
  if (demo && (event.key.toLowerCase() === "d" || event.key.toLowerCase() === "j")) return;
  keys[event.key.toLowerCase()] = false;
});

Promise.all([
  Promise.all((spec.tiles || []).map(loadImage)),
  loadImage(spec.moon),
  Promise.all(spec.props.map((item) => loadImage(item.file).then((image) => ({ image, x: item.x })))),
  Promise.all(spec.pickups.map((item) => loadImage(item.file).then((image) => ({ image, x: item.x })))),
  Promise.all(spec.actors.map((def) => preloadFrames(def.frames).then((frames) => ({ def, images: frames })))),
]).then(([tileImages, moonImage, propImages, pickupImages, actorImages]) => {
  boot({
    tiles: tileImages,
    moon: moonImage,
    props: propImages,
    pickups: pickupImages,
    actors: actorImages,
  });
});
