// Wires the arena and the panel to the server. The server is the source of truth; the browser
// saves the real-time numbers every few seconds and when the tab is hidden or closed.

const SNAPSHOT_EVERY_MS = 2000;

function show(state, opts) {
  arena.apply(state);
  panel.render(state, opts);
}

async function act(request, opts) {
  panel.setBusy(true);
  try {
    const snap = arena.snapshot();
    if (snap) await api.snapshot(snap);   // store the live numbers before the action uses them
    const state = await request();
    show(state, opts);
    panel.showError(null);
    return state;
  } catch (e) {
    console.error(e);
    panel.showError(e.message);
  } finally {
    panel.setBusy(false);
  }
}

panel.on("answer", async (given) => {
  const before = panel.state;
  const state = await act(() => api.answer(given));
  if (state && !state.last_result.correct && state.deaths === before.deaths) {
    arena.smack(before.knight.bp - state.knight.bp, Math.round(state.enemy.max_hp * state.enemy.wrong_heal));
  }
});

panel.on("chapter", async (id) => {
  const state = await act(() => api.chapter(id));
  if (state) { arena.newEnemy(); panel.showTab("quiz"); }
});

panel.on("buy", (slot) => act(() => api.buy(slot), { questionChanged: false }));

panel.on("pick", (cardId) => act(() => api.pickBuff(cardId), { questionChanged: true }));

arena.on("summon", () => act(api.summon, { questionChanged: false }));
arena.on("minionDown", () => act(api.minionDown, { questionChanged: false }));
arena.on("death", () => act(api.death, { questionChanged: false }));
arena.on("win", () => act(api.win, { questionChanged: false }));

setInterval(() => {
  const snap = arena.snapshot();
  if (snap && !arena.paused) api.snapshot(snap).catch(console.error);
}, SNAPSHOT_EVERY_MS);

function saveNow() {
  const snap = arena.snapshot();
  if (snap) api.snapshot(snap, true);
}
document.addEventListener("visibilitychange", () => document.hidden && saveNow());
window.addEventListener("pagehide", saveNow);

api.state().then((s) => show(s)).catch((e) => {
  document.getElementById("prompt").textContent = `Could not load the battle: ${e.message}`;
});
