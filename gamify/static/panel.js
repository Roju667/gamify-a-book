// The quiz panel on the right: HUD, question, answer feedback, buff cards.

const panel = (() => {
  const $ = (id) => document.getElementById(id);
  let handlers = { answer: () => {}, pick: () => {}, buy: () => {}, chapter: () => {} };
  let tab = "quiz";
  let busy = false;
  let current = null; // the state last rendered

  function button(html, onClick) {
    const b = document.createElement("button");
    b.type = "button";
    b.innerHTML = html;
    b.addEventListener("click", onClick);
    return b;
  }

  function escape(s) {
    return s.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }

  function submit(given) {
    if (busy || !given.trim()) return;
    handlers.answer(given);
  }

  function renderHud(p, s) {
    $("level").textContent = p.level;
    $("gold").textContent = p.gold;
    $("xp-text").textContent = `${p.xp} / ${p.xp_to_next}`;
    $("xp-fill").style.width = `${(100 * p.xp) / p.xp_to_next}%`;
    $("wins").textContent = s.wins;
    $("deaths").textContent = s.deaths;
  }

  function renderQuestion(q, locked) {
    $("quiz").hidden = !q || locked;
    if (!q || locked) return;
    $("source").textContent = q.source_ref || "";
    $("prompt").textContent = q.prompt;
    const choices = $("choices");
    choices.replaceChildren();
    $("typed").hidden = q.kind !== "typed";
    if (q.kind === "mc") {
      q.choices.forEach((c, i) =>
        choices.append(button(`<span class="key">${i + 1}</span>${escape(c)}`, () => submit(c))));
    } else if (q.kind === "tf") {
      choices.append(button(`<span class="key">T</span>True`, () => submit("true")));
      choices.append(button(`<span class="key">F</span>False`, () => submit("false")));
    } else {
      $("typed-input").value = "";
      $("typed-input").focus();
    }
  }

  function renderFeedback(r) {
    const box = $("feedback");
    box.hidden = !r;
    if (!r) return;
    box.className = r.correct ? "good" : "bad";
    let verdict = r.correct ? `Correct! +${r.reward.xp} XP +${r.reward.gold} gold` : `Wrong. Answer: ${r.answer}`;
    if (r.levels_gained) verdict += ` · LEVEL UP!`;
    $("verdict").textContent = verdict;
    $("explanation").textContent = `${r.explanation}${r.source_ref ? ` (${r.source_ref})` : ""}`;
  }

  function renderOffers(offers) {
    $("offers").hidden = offers.length === 0;
    const box = $("offer-cards");
    box.replaceChildren();
    offers.forEach((c, i) =>
      box.append(button(`<b><span class="key">${i + 1}</span>${escape(c.name)}</b>${escape(c.text)}`,
        () => !busy && handlers.pick(c.id))));
  }

  function renderBuffs(ids, catalog) {
    const names = Object.fromEntries(catalog.map((c) => [c.id, c.name]));
    const counts = {};
    ids.forEach((id) => (counts[id] = (counts[id] || 0) + 1));
    $("buffs").replaceChildren(...Object.entries(counts).map(([id, n]) => {
      const el = document.createElement("span");
      el.className = "buff";
      el.textContent = `${names[id] || id}${n > 1 ? ` x${n}` : ""}`;
      return el;
    }));
  }

  function renderShop(items, tiers) {
    $("shop").replaceChildren(...items.map((it) => {
      const el = document.createElement("div");
      el.className = "item";
      el.innerHTML = `<span class="swatch" style="background:${tiers[it.tier].light}"></span>
        <b>${escape(it.tier_name)} ${escape(it.name)}</b>
        <span class="now">${escape(it.effect)}</span>`;
      if (it.next) {
        const b = button(`Forge ${escape(it.next.tier_name)} &middot; ${escape(it.next.effect)} &middot; <span class="cost">${it.next.cost}G</span>`,
          () => !busy && handlers.buy(it.slot));
        b.disabled = busy || !it.next.affordable;
        el.append(b);
      } else {
        const done = document.createElement("span");
        done.className = "maxed";
        done.textContent = "Fully forged";
        el.append(done);
      }
      return el;
    }));
  }

  function renderMap(chapters, currentId) {
    const pct = (x) => `${Math.round(x * 100)}%`;
    $("map").replaceChildren(...chapters.map((c) => {
      const m = c.mastery;
      const el = document.createElement("div");
      el.className = `chapter${c.id === currentId ? " current" : ""}${c.unlocked ? "" : " locked"}`;
      const req = (ok, text) => `<span class="${ok ? "ok" : ""}">${ok ? "&#10003;" : "&middot;"} ${text}</span>`;
      el.innerHTML = `<b>Ch ${c.number} &middot; ${escape(c.title)}</b>
        <span class="enemy">vs ${escape(c.enemy_name)}</span>
        ${m.mastered ? '<span class="mastered"> &middot; MASTERED</span>' : ""}
        ${c.unlocked ? `<div class="req">
          <div class="meter"><div style="width:${Math.min(100, (100 * m.answers) / m.answers_needed)}%"></div></div>
          ${req(m.answers >= m.answers_needed, `${m.answers} / ${m.answers_needed} answers`)}
          ${req(m.accuracy >= m.accuracy_needed && m.answers >= m.accuracy_window,
                `${pct(m.accuracy)} right in your last ${m.accuracy_window} (need ${pct(m.accuracy_needed)})`)}
          ${req(m.questions_never_right === 0, m.questions_never_right
                ? `${m.questions_never_right} questions never answered right` : "every question answered right")}
        </div>` : '<div class="req">Locked: master the chapter before it.</div>'}`;
      if (c.unlocked && c.id !== currentId) {
        const b = button("Fight here", () => !busy && handlers.chapter(c.id));
        b.disabled = busy;
        el.append(b);
      }
      return el;
    }));
  }

  function showTab(name) {
    tab = name;
    $("tab-quiz").hidden = name !== "quiz";
    $("tab-shop").hidden = name !== "shop";
    $("tab-map").hidden = name !== "map";
    document.querySelectorAll("#tabs button").forEach((b) => b.classList.toggle("active", b.dataset.tab === name));
    if (name === "quiz" && current?.question?.kind === "typed" && !current.buff_offers.length) $("typed-input").focus();
  }
  document.querySelectorAll("#tabs button").forEach((b) => b.addEventListener("click", () => showTab(b.dataset.tab)));

  function render(state, { questionChanged = true } = {}) {
    current = state;
    renderHud(state.player, state);
    const locked = state.buff_offers.length > 0;
    if (questionChanged || locked || $("quiz").hidden) renderQuestion(state.question, locked);
    renderFeedback(state.last_result);
    renderOffers(state.buff_offers);
    renderBuffs(state.knight.buffs, state.buff_catalog);
    renderShop(state.shop, state.gear_tiers);
    renderMap(state.chapters, state.chapter_id);
  }

  $("typed").addEventListener("submit", (e) => {
    e.preventDefault();
    submit($("typed-input").value);
  });

  document.addEventListener("keydown", (e) => {
    if (!current || e.target === $("typed-input")) return;
    if (e.key.toLowerCase() === "s") return showTab(tab === "shop" ? "quiz" : "shop");
    if (e.key.toLowerCase() === "c") return showTab(tab === "map" ? "quiz" : "map");
    if (tab !== "quiz") return;
    const n = parseInt(e.key, 10);
    if (current.buff_offers.length) {
      if (!busy && n >= 1 && n <= current.buff_offers.length) handlers.pick(current.buff_offers[n - 1].id);
      return;
    }
    const q = current.question;
    if (!q) return;
    if (q.kind === "mc" && n >= 1 && n <= q.choices.length) submit(q.choices[n - 1]);
    if (q.kind === "tf" && "tf".includes(e.key.toLowerCase()) && e.key.length === 1)
      submit(e.key.toLowerCase() === "t" ? "true" : "false");
  });

  // A failed action (a rule the server refused, or no server) shows here until the next success.
  function showError(message) {
    $("error").hidden = !message;
    $("error").textContent = message ? `Couldn't do that: ${message}` : "";
  }

  return {
    on(name, fn) { handlers[name] = fn; },
    render,
    showTab,
    showError,
    setBusy(b) {
      busy = b;
      document.querySelectorAll("#panel button").forEach((el) => (el.disabled = b));
      if (!b && current) {
        renderShop(current.shop, current.gear_tiers);
        renderMap(current.chapters, current.chapter_id);
      }
    },
    get state() { return current; },
  };
})();
