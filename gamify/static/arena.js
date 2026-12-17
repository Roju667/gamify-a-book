// The real-time fight, drawn in Phaser at NES resolution (256x224) and scaled up with crisp pixels.

const W = 256, H = 224, GROUND_Y = 176;
const KNIGHT_X = 60, ENEMY_X = 176, MINION_X = 124, SCALE = 2, MINION_SCALE = 1.5;
const KNIGHT_TOP = GROUND_Y - 24 * SCALE;

class ArenaScene extends Phaser.Scene {
  constructor() {
    super("arena");
    this.fight = null;      // live numbers, see apply()
    this.paused = true;     // stopped while a death or win is being stored
    this.finishing = false; // a death or win animation is playing; it must be stored before we resume
    this.events_ = { death: () => {}, win: () => {}, summon: () => {}, minionDown: () => {} };
    this.summoning = false; // a boss summon request is on its way to the server
  }

  preload() {
    this.load.json("sprites", "/static/sprites.json");
  }

  create() {
    this.spriteData = this.cache.json.get("sprites");
    buildSprites(this, this.spriteData);
    this.gearKey = null;
    drawBackground(this, W, H, GROUND_Y);

    this.knight = this.add.image(KNIGHT_X, GROUND_Y + 2, "knight_idle").setScale(SCALE);
    this.shield = this.add.image(KNIGHT_X + 10, GROUND_Y - 12, "shield").setOrigin(0.5, 1).setScale(SCALE);
    this.enemyId = null;
    this.enemy = this.add.image(ENEMY_X, GROUND_Y + 2, "chip_idle").setOrigin(0.5, 1).setScale(SCALE);
    this.knight.homeX = KNIGHT_X;
    this.enemy.homeX = ENEMY_X;
    this.minionSprite = this.add.image(MINION_X, GROUND_Y + 2, "chip_idle").setOrigin(0.5, 1)
      .setScale(MINION_SCALE).setVisible(false);
    this.minionSprite.homeX = MINION_X;
    this.minionId = null;
    this.minionBarBg = this.add.rectangle(MINION_X - 20, 0, 40, 4, 0x000000).setOrigin(0).setVisible(false);
    this.minionBar = this.add.rectangle(MINION_X - 19, 0, 38, 2, 0xe45c10).setOrigin(0).setVisible(false);
    this.shield.homeX = this.shield.x;
    // Knight frames are wider than his body (room for the sword); shift so his body sits at KNIGHT_X.
    this.knight.setDisplayOrigin(10, this.knight.height);
    this.knightPose = "idle";

    const text = (x, y, s, color = "#f0f0dc") => new PixelText(this, x, y, s, color).setOrigin(0);
    this.text = text;
    text(8, 7, "KNIGHT");
    this.bpBar = this.bar(8, 17, 0xe45c10);
    this.bpText = text(8, 25, "");
    this.enemyName = text(W - 8, 7, "", "#f0f0dc").setOrigin(1, 0);
    this.hpBar = this.bar(W - 108, 17, 0x58d854);
    this.hpText = text(W - 8, 25, "").setOrigin(1, 0);
    this.lockText = text(W - 8, 34, "", "#f83800").setOrigin(1, 0);
    this.banner = text(W / 2, 48, "", "#f8b800").setOrigin(0.5);
    this.blockText = text(KNIGHT_X + 22, GROUND_Y - 40, "", "#f8b800").setOrigin(0, 0.5);

    // Idle animation: knight breathes, chip shuffles on its pins.
    this.time.addEvent({ delay: 420, loop: true, callback: () => {
      if (this.knightPose === "idle") this.knight.setTexture(this.knight.texture.key === "knight_idle" ? "knight_bob" : "knight_idle");
    }});
    this.time.addEvent({ delay: 300, loop: true, callback: () => {
      if (this.minionId && this.minionSprite.visible && !this.minionSprite.texture.key.includes("_fire")) {
        const idle = `${this.minionId}_idle`;
        this.minionSprite.setTexture(this.minionSprite.texture.key === idle ? `${this.minionId}_step` : idle);
      }
      if (this.enemyPose === "fire" || !this.enemyId) return;
      const idle = `${this.enemyId}_idle`;
      this.enemy.setTexture(this.enemy.texture.key === idle ? `${this.enemyId}_step` : idle);
    }});

    if (this.fight) this.redraw();
  }

  bar(x, y, color) {
    this.add.rectangle(x, y, 100, 6, 0x000000).setOrigin(0).setStrokeStyle(1, 0x565a75);
    return this.add.rectangle(x + 1, y + 1, 98, 4, color).setOrigin(0);
  }

  on(name, fn) { this.events_[name] = fn; }

  // Take the server's battle state as the truth.
  apply(state) {
    const s = state.knight.stats;
    this.gear = { gear: state.player.gear, tiers: state.gear_tiers };
    this.fight = {
      bp: state.knight.bp,
      maxBp: s.max_bp,
      blockLeft: state.knight.block_left,
      stats: s,
      enemy: { ...state.enemy },
      minion: state.minion ? { ...state.minion } : null,
      knightTimer: this.fight ? this.fight.knightTimer : s.attack_every_s,
      enemyTimer: this.fight ? this.fight.enemyTimer : state.enemy.attack_every_s,
      minionTimer: this.fight && this.fight.minion ? this.fight.minionTimer : 1.0,
    };
    this.summoning = false;
    this.paused = this.finishing;
    if (this.knight) this.redraw();
  }

  snapshot() {
    if (!this.fight) return null;
    return {
      knight_bp: Math.max(1, Math.ceil(this.fight.bp)),
      enemy_hp: Math.max(1, Math.ceil(this.fight.enemy.hp)),
      block_left: this.fight.blockLeft,
      minion_hp: this.fight.minion ? Math.max(1, Math.ceil(this.fight.minion.hp)) : null,
    };
  }

  update(_time, deltaMs) {
    const f = this.fight;
    if (!f || this.paused || !this.knight) return;
    const dt = deltaMs / 1000;

    f.bp = Math.min(f.maxBp, f.bp + f.stats.regen * dt);

    f.knightTimer -= dt;
    if (f.knightTimer <= 0) {
      f.knightTimer += f.stats.attack_every_s;
      this.knightAttack();
    }

    f.enemyTimer -= dt;
    if (f.enemyTimer <= 0 && f.enemy.hp > 0) {
      f.enemyTimer += f.enemy.attack_every_s;
      this.burst(f.enemy, this.enemy, this.enemyId, SCALE, () => (this.enemyPose = "fire"), () => (this.enemyPose = "idle"));
    }

    if (f.minion) {
      f.minionTimer -= dt;
      if (f.minionTimer <= 0) {
        f.minionTimer += f.minion.attack_every_s;
        this.burst(f.minion, this.minionSprite, this.minionId, MINION_SCALE, () => {}, () => {});
      }
    }

    // A boss calls a minion when its HP first drops to each summon threshold.
    const plan = f.enemy.summons;
    if (plan && !f.minion && !this.summoning && f.enemy.summons_done < plan.at.length
        && f.enemy.hp <= plan.at[f.enemy.summons_done] * f.enemy.max_hp) {
      this.summoning = true;
      this.banner.setText(`${f.enemy.name} calls for backup!`);
      this.time.delayedCall(1500, () => this.banner.text.endsWith("backup!") && this.banner.setText(""));
      this.events_.summon();
    }

    if (f.enemy.hp <= 0) return this.finish("win");
    if (f.bp <= 0) return this.finish("death");
    this.redraw();
  }

  knightAttack() {
    const f = this.fight;
    this.knightPose = "attack";
    this.knight.setTexture("knight_windup");
    this.time.delayedCall(90, () => {
      if (this.knightPose !== "attack") return;
      this.knight.setTexture("knight_slash");
      this.lunge(this.knight, 1, 8);
      const crit = Math.random() < f.stats.crit;
      const dmg = Math.round(f.stats.atk * (crit ? 2 : 1) * 10) / 10;
      if (f.minion) return this.hitMinion(dmg, crit);
      this.flash(this.enemy, "chip");
      if (this.summoning && f.enemy.hp - dmg < 1) {
        f.enemy.hp = 1; // its backup is on the way
      } else if (f.enemy.locks_left > 0 && f.enemy.hp - dmg < 1) {
        // Locked: it cannot drop below 1 HP until enough questions are answered.
        f.enemy.hp = 1;
        this.popup(ENEMY_X, this.enemyMid - 22, "LOCKED", "#f83800");
        if (!this.banner.text) {
          this.banner.setText("Answer to break its lock!");
          this.time.delayedCall(1500, () => this.banner.text === "Answer to break its lock!" && this.banner.setText(""));
        }
      } else {
        f.enemy.hp -= dmg;
        this.popup(ENEMY_X, this.enemyMid - 22, crit ? `${dmg}!` : `${dmg}`, crit ? "#f8b800" : "#fcfcfc");
      }
      this.endAttackPose();
    });
  }

  endAttackPose() {
    this.time.delayedCall(160, () => {
      if (this.knightPose === "attack") { this.knightPose = "idle"; this.knight.setTexture("knight_idle"); }
    });
  }

  // While a minion lives, it takes the knight's blows and the boss is shielded.
  hitMinion(dmg, crit) {
    const m = this.fight.minion;
    this.endAttackPose();
    this.flash(this.minionSprite);
    m.hp -= dmg;
    this.popup(MINION_X, this.minionTop - 8, crit ? `${dmg}!` : `${dmg}`, crit ? "#f8b800" : "#fcfcfc");
    if (m.hp > 0 || m.dying) return;
    m.dying = true;
    this.popup(MINION_X, this.minionTop - 18, `+${m.gold}G`, "#f8b800");
    this.tweens.add({ targets: this.minionSprite, angle: 90, alpha: 0, duration: 400, onComplete: () => {
      this.minionSprite.setVisible(false).setAngle(0).setAlpha(1);
      this.events_.minionDown();
    } });
  }

  get minionTop() { return GROUND_Y - this.minionSprite.height * MINION_SCALE; }

  // An enemy spits a burst of bits: a 0 does nothing, a 1 does bit_damage.
  burst(e, sprite, textureId, scale, onFire, onDone) {
    const f = this.fight;
    onFire();
    sprite.setTexture(`${textureId}_fire`);
    this.time.delayedCall(450, () => { onDone(); sprite.setTexture(`${textureId}_idle`); });
    // Oak Shield charges block first; otherwise the gear shield may block the whole burst.
    const blocked = f.blockLeft > 0 || Math.random() < f.stats.block_chance;
    if (f.blockLeft > 0) f.blockLeft -= 1;
    const [zero, oneGlyph] = e.glyphs || ["0", "1"];
    const startX = sprite.x - (sprite.width * scale) / 2 + 4;
    const startY = GROUND_Y - (sprite.height * scale) / 2;
    for (let i = 0; i < e.bits_per_attack; i++) {
      const one = Math.random() < e.one_chance;
      const bit = new PixelText(this, startX, startY, one ? oneGlyph : zero, one ? "#b8f818" : "#00a800").setOrigin(0.5);
      this.tweens.add({
        targets: bit, x: KNIGHT_X + 10, y: GROUND_Y - 26 + (i % 2 ? -4 : 4), duration: 380, delay: i * 110,
        onComplete: () => {
          bit.destroy();
          if (!this.fight || this.paused) return;
          if (blocked) {
            if (i === 0) this.lunge(this.shield, -1, 3);
            return this.popup(KNIGHT_X + 4, KNIGHT_TOP - 6, "BLOCK", "#f8b800");
          }
          if (!one) return this.popup(KNIGHT_X, KNIGHT_TOP - 6, zero, "#7c7c7c");
          const dmg = e.bit_damage * (1 - this.fight.stats.armor);
          this.fight.bp -= dmg;
          this.flash(this.knight, null);
          this.popup(KNIGHT_X, KNIGHT_TOP - 6, `-${Math.round(dmg * 10) / 10}`, "#e45c10");
        },
      });
    }
  }

  finish(kind) {
    this.paused = true;
    this.finishing = true;
    this.redraw();
    if (kind === "win") {
      this.banner.setText(`${this.fight.enemy.name} destroyed!`);
      this.tweens.add({ targets: this.enemy, angle: 90, alpha: 0, duration: 600 });
      this.dropCoin();
    } else {
      this.banner.setText("The knight falls...");
      this.minionSprite.setVisible(false);
      this.knightPose = "dead";
      this.knight.setTexture("knight_idle");
      this.tweens.add({ targets: this.knight, angle: -90, alpha: 0.4, duration: 500 });
      this.redraw();
    }
    this.time.delayedCall(1300, () => {
      this.banner.setText(kind === "win" ? "A new chip spawns" : "...and rises again");
      if (kind === "win") {
        this.enemy.setAngle(0).setAlpha(0).setPosition(W + 40, GROUND_Y + 2);
        this.tweens.add({ targets: this.enemy, x: ENEMY_X, alpha: 1, duration: 500 });
      } else {
        this.knightPose = "idle";
        this.tweens.add({ targets: this.knight, angle: 0, alpha: 1, duration: 300 });
      }
      this.finishing = false;
      this.events_[kind]();
      this.time.delayedCall(900, () => this.banner.setText(""));
    });
  }

  dropCoin() {
    const coin = this.add.image(ENEMY_X, this.enemyMid, "coin").setScale(SCALE);
    this.tweens.add({ targets: coin, y: this.enemyMid - 30, duration: 250, yoyo: true, ease: "Quad.easeOut",
      onComplete: () => this.tweens.add({ targets: coin, x: KNIGHT_X, y: GROUND_Y - 24, duration: 450,
        onComplete: () => {
          coin.destroy();
          this.popup(KNIGHT_X, KNIGHT_TOP - 10, `+${this.fight.enemy.gold}G`, "#f8b800");
        } }) });
  }

  // A different enemy walks in (chapter switch).
  newEnemy() {
    if (!this.enemy) return;
    this.tweens.killTweensOf(this.enemy);
    this.enemy.setAngle(0).setAlpha(0).setPosition(W + 40, GROUND_Y + 2);
    this.tweens.add({ targets: this.enemy, x: ENEMY_X, alpha: 1, duration: 500 });
  }

  // Wrong answer: the chip smacks the knight and repairs itself. The server already applied both.
  smack(damage, heal) {
    if (heal > 0) this.time.delayedCall(250, () => this.popup(ENEMY_X, this.enemyMid - 22, `+${heal}`, "#58d854"));
    this.lunge(this.enemy, -1, 40);
    this.flash(this.knight, null);
    this.popup(KNIGHT_X, KNIGHT_TOP - 10, `-${damage} SMACK`, "#e45c10");
    this.cameras.main.shake(200, 0.01);
  }

  flash(obj) {
    const key = obj.texture.key;
    if (key.endsWith("_flash")) return;
    obj.setTexture(`${key}_flash`);
    this.time.delayedCall(70, () => { if (obj.texture.key === `${key}_flash`) obj.setTexture(key); });
  }

  lunge(obj, dir, dist = 10) {
    this.tweens.killTweensOf(obj);
    obj.x = obj.homeX;
    this.tweens.add({ targets: obj, x: obj.homeX + dir * dist, duration: 80, yoyo: true });
  }

  popup(x, y, msg, color) {
    const t = this.text(x, y, msg, color).setOrigin(0.5);
    this.tweens.add({ targets: t, y: y - 14, alpha: 0, duration: 800, onComplete: () => t.destroy() });
  }

  get enemyMid() { return GROUND_Y - (this.enemy.height * SCALE) / 2; }

  redraw() {
    const f = this.fight;
    if (f.enemy.id !== this.enemyId) {
      ensureEnemyTextures(this, this.spriteData, f.enemy);
      this.enemyId = f.enemy.id;
      this.enemyPose = "idle";
      this.enemy.setTexture(`${this.enemyId}_idle`);
    }
    const gearKey = JSON.stringify(this.gear.gear);
    if (gearKey !== this.gearKey) {
      this.gearKey = gearKey;
      paintGear(this, this.spriteData, this.gear.gear, this.gear.tiers);
    }
    this.bpBar.width = 98 * Math.max(0, f.bp) / f.maxBp;
    this.bpText.setText(`BP ${Math.max(0, Math.ceil(f.bp))}/${f.maxBp}`);
    this.hpBar.width = 98 * Math.max(0, f.enemy.hp) / f.enemy.max_hp;
    this.enemyName.setText(f.enemy.name);
    this.hpText.setText(`HP ${Math.max(0, Math.ceil(f.enemy.hp))}/${f.enemy.max_hp}`);
    this.lockText.setText(f.enemy.locks_left > 0 ? `LOCK: ${f.enemy.locks_left} ANSWERS` : "");
    this.shield.setVisible(this.knightPose !== "dead");
    const m = f.minion;
    if (m && m.id !== this.minionId) {
      ensureEnemyTextures(this, this.spriteData, m);
      this.minionId = m.id;
      this.minionSprite.setTexture(`${m.id}_idle`);
    }
    if (m && !this.minionSprite.visible && !m.dying) {
      this.minionSprite.setVisible(true).setAlpha(0).setPosition(ENEMY_X, GROUND_Y + 2);
      this.tweens.add({ targets: this.minionSprite, x: MINION_X, alpha: 1, duration: 400 });
    }
    if (!m) this.minionSprite.setVisible(false);
    const showBar = !!m && !m.dying;
    this.minionBarBg.setVisible(showBar).setY(this.minionTop - 6);
    this.minionBar.setVisible(showBar).setY(this.minionTop - 5);
    if (m) this.minionBar.width = 38 * Math.max(0, m.hp) / m.max_hp;
    this.blockText.setText(f.blockLeft > 0 && this.knightPose !== "dead" ? `x${f.blockLeft}` : "");
  }
}

const arena = (() => {
  const scene = new ArenaScene();
  new Phaser.Game({
    type: Phaser.AUTO,
    parent: "arena",
    width: W,
    height: H,
    pixelArt: true,
    backgroundColor: "#000000",
    scale: { mode: Phaser.Scale.FIT, autoCenter: Phaser.Scale.CENTER_BOTH },
    scene,
  });
  return scene;
})();
