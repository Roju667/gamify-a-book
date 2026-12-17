// The real-time fight, drawn in Phaser at NES resolution (256x224) and scaled up with crisp pixels.
// Knight and enemy are placeholder boxes until the pixel art commit.

const W = 256, H = 224;
const COLORS = { knight: 0x3cbcfc, enemy: 0x58d854, bp: 0xe45c10, hp: 0x58d854, frame: 0x565a75, block: 0xf8b800 };

class ArenaScene extends Phaser.Scene {
  constructor() {
    super("arena");
    this.fight = null;      // live numbers, see apply()
    this.paused = true;     // stopped while a death or win is being stored
    this.finishing = false; // a death or win animation is playing; it must be stored before we resume
    this.events_ = { death: () => {}, win: () => {} };
  }

  create() {
    this.add.rectangle(0, 0, W, H, 0x203048).setOrigin(0);       // sky
    this.add.rectangle(0, 150, W, H - 150, 0x503000).setOrigin(0); // ground
    this.add.rectangle(0, 150, W, 4, 0x008800).setOrigin(0);       // grass edge

    this.knight = this.add.rectangle(70, 150, 24, 32, COLORS.knight).setOrigin(0.5, 1);
    this.enemy = this.add.rectangle(186, 150, 32, 28, COLORS.enemy).setOrigin(0.5, 1);
    this.shield = this.add.rectangle(86, 136, 4, 20, COLORS.block).setVisible(false);

    const text = (x, y, s, color = "#f0f0dc") => new PixelText(this, x, y, s, color).setOrigin(0);

    this.knightName = text(8, 7, "KNIGHT");
    this.bpBar = this.bar(8, 18, COLORS.bp);
    this.bpText = text(8, 27, "");
    this.enemyName = text(W - 8, 7, "").setOrigin(1, 0);
    this.hpBar = this.bar(W - 108, 18, COLORS.hp);
    this.hpText = text(W - 8, 27, "").setOrigin(1, 0);
    this.banner = text(W / 2, 80, "", "#f8b800").setOrigin(0.5);
    this.text = text;

    if (this.fight) this.redraw();
  }

  bar(x, y, color) {
    this.add.rectangle(x, y, 100, 6, 0x000000).setOrigin(0).setStrokeStyle(1, COLORS.frame);
    return this.add.rectangle(x + 1, y + 1, 98, 4, color).setOrigin(0);
  }

  on(name, fn) { this.events_[name] = fn; }

  // Take the server's battle state as the truth.
  apply(state) {
    const s = state.knight.stats;
    this.fight = {
      bp: state.knight.bp,
      maxBp: s.max_bp,
      blockLeft: state.knight.block_left,
      stats: s,
      enemy: { ...state.enemy },
      knightTimer: this.fight ? this.fight.knightTimer : s.attack_every_s,
      enemyTimer: this.fight ? this.fight.enemyTimer : state.enemy.attack_every_s,
    };
    this.paused = this.finishing;
    if (this.knight) this.redraw();
  }

  snapshot() {
    if (!this.fight) return null;
    return {
      knight_bp: Math.max(1, Math.ceil(this.fight.bp)),
      enemy_hp: Math.max(1, Math.ceil(this.fight.enemy.hp)),
      block_left: this.fight.blockLeft,
    };
  }

  update(_time, deltaMs) {
    const f = this.fight;
    if (!f || this.paused) return;
    const dt = deltaMs / 1000;

    f.bp = Math.min(f.maxBp, f.bp + f.stats.regen * dt);

    f.knightTimer -= dt;
    if (f.knightTimer <= 0) {
      f.knightTimer += f.stats.attack_every_s;
      const crit = Math.random() < f.stats.crit;
      const dmg = f.stats.atk * (crit ? 2 : 1);
      f.enemy.hp -= dmg;
      this.lunge(this.knight, 1);
      this.popup(this.enemy, crit ? `${dmg}!` : `${dmg}`, crit ? "#f8b800" : "#f0f0dc");
    }

    f.enemyTimer -= dt;
    if (f.enemyTimer <= 0 && f.enemy.hp > 0) {
      f.enemyTimer += f.enemy.attack_every_s;
      this.lunge(this.enemy, -1);
      if (f.blockLeft > 0) {
        f.blockLeft -= 1;
        this.popup(this.knight, "BLOCK", "#f8b800");
      } else {
        const dmg = f.enemy.atk * (1 - f.stats.armor);
        f.bp -= dmg;
        this.popup(this.knight, `-${Math.round(dmg * 10) / 10}`, "#e45c10");
      }
    }

    if (f.enemy.hp <= 0) return this.finish("win");
    if (f.bp <= 0) return this.finish("death");
    this.redraw();
  }

  finish(kind) {
    this.paused = true;
    this.finishing = true;
    this.redraw();
    const target = kind === "win" ? this.enemy : this.knight;
    this.banner.setText(kind === "win" ? `${this.fight.enemy.name} destroyed!` : "The knight falls...");
    this.tweens.add({ targets: target, alpha: 0.2, yoyo: true, repeat: 3, duration: 150,
                      onComplete: () => target.setAlpha(1) });
    this.time.delayedCall(1200, () => {
      this.banner.setText(kind === "win" ? "A new chip spawns" : "...and rises again");
      this.finishing = false;
      this.events_[kind]();
      this.time.delayedCall(800, () => this.banner.setText(""));
    });
  }

  // Wrong answer: the enemy smacks the knight. The server already applied the damage.
  smack(damage) {
    this.lunge(this.enemy, -1, 24);
    this.popup(this.knight, `-${damage} SMACK`, "#e45c10");
    this.cameras.main.shake(200, 0.01);
  }

  lunge(obj, dir, dist = 10) {
    obj.homeX ??= obj.x;
    this.tweens.killTweensOf(obj);
    obj.x = obj.homeX;
    this.tweens.add({ targets: obj, x: obj.homeX + dir * dist, duration: 80, yoyo: true });
  }

  popup(obj, msg, color) {
    const t = this.text(obj.x, obj.y - obj.height - 6, msg, color).setOrigin(0.5);
    this.tweens.add({ targets: t, y: t.y - 16, alpha: 0, duration: 700, onComplete: () => t.destroy() });
  }

  redraw() {
    const f = this.fight;
    this.bpBar.width = 98 * Math.max(0, f.bp) / f.maxBp;
    this.bpText.setText(`BP ${Math.max(0, Math.ceil(f.bp))}/${f.maxBp}`);
    this.hpBar.width = 98 * Math.max(0, f.enemy.hp) / f.enemy.max_hp;
    this.enemyName.setText(f.enemy.name.toUpperCase());
    this.hpText.setText(`HP ${Math.max(0, Math.ceil(f.enemy.hp))}/${f.enemy.max_hp}`);
    this.shield.setVisible(f.blockLeft > 0);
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
