// The quiz panel on the right: HUD, question, answer feedback, buff cards.

const panel = (() => {
  const $ = (id) => document.getElementById(id);
  let handlers = { answer: () => {}, pick: () => {} };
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

  function render(state, { questionChanged = true } = {}) {
    current = state;
    renderHud(state.player, state);
    const locked = state.buff_offers.length > 0;
    if (questionChanged || locked || $("quiz").hidden) renderQuestion(state.question, locked);
    renderFeedback(state.last_result);
    renderOffers(state.buff_offers);
    renderBuffs(state.knight.buffs, state.buff_catalog);
  }

  $("typed").addEventListener("submit", (e) => {
    e.preventDefault();
    submit($("typed-input").value);
  });

  document.addEventListener("keydown", (e) => {
    if (!current || e.target === $("typed-input")) return;
    const n = parseInt(e.key, 10);
    if (current.buff_offers.length) {
      if (n >= 1 && n <= current.buff_offers.length) handlers.pick(current.buff_offers[n - 1].id);
      return;
    }
    const q = current.question;
    if (!q) return;
    if (q.kind === "mc" && n >= 1 && n <= q.choices.length) submit(q.choices[n - 1]);
    if (q.kind === "tf" && "tf".includes(e.key.toLowerCase()) && e.key.length === 1)
      submit(e.key.toLowerCase() === "t" ? "true" : "false");
  });

  return {
    on(name, fn) { handlers[name] = fn; },
    render,
    setBusy(b) {
      busy = b;
      document.querySelectorAll("#panel button").forEach((el) => (el.disabled = b));
    },
    get state() { return current; },
  };
})();
