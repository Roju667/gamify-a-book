// All server calls go through one queue so they reach the server in order: a snapshot sent just
// before an answer is stored before the answer's damage is applied to it.
const api = (() => {
  let queue = Promise.resolve();

  function call(method, path, body, keepalive = false) {
    const run = () => fetch(path, {
      method,
      keepalive,
      headers: body ? { "Content-Type": "application/json" } : {},
      body: body ? JSON.stringify(body) : undefined,
    }).then(async (r) => {
      const data = await r.json().catch(() => ({}));  // a crash or a proxy may answer in plain text
      if (!r.ok) throw new Error(data.detail || r.statusText || `HTTP ${r.status}`);
      return data;
    }, () => { throw new Error("the game server isn't answering"); });
    const p = queue.then(run, run);
    queue = p.catch(() => {});
    return p;
  }

  return {
    state: () => call("GET", "/api/battle"),
    snapshot: (s, keepalive) => call("PUT", "/api/battle/snapshot", s, keepalive),
    answer: (given) => call("POST", "/api/battle/answer", { given }),
    pickBuff: (cardId) => call("POST", "/api/battle/buff", { card_id: cardId }),
    chapter: (id) => call("POST", "/api/battle/chapter", { chapter_id: id }),
    buy: (slot) => call("POST", "/api/shop/buy", { slot }),
    summon: () => call("POST", "/api/battle/summon"),
    minionDown: () => call("POST", "/api/battle/minion_down"),
    death: () => call("POST", "/api/battle/death"),
    win: () => call("POST", "/api/battle/win"),
  };
})();
