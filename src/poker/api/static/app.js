/* Poker Egitim Masasi - arayuz mantigi (framework yok, sade JS). */

const state = {
  config: null,
  session: null,
  busy: false,
};

const el = (id) => document.getElementById(id);

const RED_SUITS = new Set(["\u2665", "\u2666"]);
const VARIANT = "holdem";

function setStatus(text, isError = false) {
  const node = el("status");
  node.textContent = text || "";
  node.classList.toggle("error", Boolean(isError));
}

async function api(path, options = {}) {
  const response = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!response.ok) {
    let detail = `HTTP ${response.status}`;
    try {
      const body = await response.json();
      detail = body.detail || detail;
    } catch {
      /* yoksay */
    }
    throw new Error(detail);
  }
  return response.json();
}

/* ---------- kart cizimi ---------- */
function cardElement(card, faceUp = true, small = false) {
  const node = document.createElement("div");
  node.className = "card" + (small ? " small" : "") + (faceUp ? "" : " back");
  if (faceUp && card) {
    if (RED_SUITS.has(card.suit)) node.classList.add("red");
    node.innerHTML = `<span class="rank">${card.label}</span><span class="suit">${card.suit}</span>`;
  }
  return node;
}

function renderCards(container, cards, { hideHidden = true, small = false } = {}) {
  container.innerHTML = "";
  for (const card of cards) {
    if (!card && hideHidden) {
      container.appendChild(cardElement(null, false, small));
    } else if (card) {
      container.appendChild(cardElement(card, true, small));
    }
  }
}

/* ---------- konfigurasyon ---------- */
async function loadConfig() {
  state.config = await api("/api/config");
  const catalog = state.config.agents;

  for (const selectId of ["opponent-1", "opponent-2", "opponent-3", "bench-a", "bench-b", "sim-1", "sim-2", "sim-3", "sim-4"]) {
    const select = el(selectId);
    select.innerHTML = "";
    for (const agent of catalog) {
      const option = document.createElement("option");
      option.value = agent.key;
      option.textContent = agent.label;
      option.title = agent.description;
      select.appendChild(option);
    }
  }

  ["heuristic", "equity", "random"].forEach((key, index) => {
    el(`opponent-${index + 1}`).value = key;
  });
  el("bench-a").value = "equity";
  el("bench-b").value = "random";

  // Simulasyon icin dengeli bir varsayilan dortlu: her aileden bir temsilci.
  const defaults = ["heuristic", "equity", "random", "mcts"];
  defaults.forEach((key, index) => {
    const select = el(`sim-${index + 1}`);
    select.value = key;
  });
}

/* ---------- oturum ---------- */
async function newGame() {
  if (state.busy) return;
  state.busy = true;
  setStatus("Yeni oyun hazirlaniyor...");
  try {
    const session = await api("/api/session", {
      method: "POST",
      body: JSON.stringify({
        variant: VARIANT,
        agent_keys: [1, 2, 3].map((seat) => el(`opponent-${seat}`).value),
        human_seat: Number(el("seat").value),
      }),
    });
    state.session = session;
    state.busy = false;
    render();
    setStatus("");
  } catch (error) {
    setStatus(error.message, true);
  } finally {
    state.busy = false;
  }
}

async function sendAction(kind) {
  if (!state.session || state.busy) return;
  state.busy = true;
  setStatus("Rakip dusunuyor...");
  try {
    state.session = await api(`/api/session/${state.session.session_id}/action`, {
      method: "POST",
      body: JSON.stringify({ kind }),
    });
    state.busy = false;
    render();
    setStatus("");
  } catch (error) {
    setStatus(error.message, true);
  } finally {
    state.busy = false;
  }
}

async function nextHand() {
  if (!state.session || state.busy) return;
  state.busy = true;
  try {
    state.session = await api(`/api/session/${state.session.session_id}/new-hand`, {
      method: "POST",
    });
    state.busy = false;
    render();
    setStatus("");
  } catch (error) {
    setStatus(error.message, true);
  } finally {
    state.busy = false;
  }
}

async function askCoach() {
  if (!state.session || state.busy) return;
  state.busy = true;
  setStatus("Koc hesapliyor...");
  try {
    const coaching = await api(`/api/session/${state.session.session_id}/coach`, {
      method: "POST",
    });
    state.busy = false;
    renderCoach(coaching);
    setStatus("");
  } catch (error) {
    setStatus(error.message, true);
  } finally {
    state.busy = false;
  }
}

/* ---------- ana cizim ---------- */
function renderEmpty() {
  el("player-seats").innerHTML = "";
  el("public-cards").innerHTML = "";
  el("human-cards").innerHTML = "";
  el("actions").innerHTML = "";
  el("history").innerHTML = "";
  el("feed").innerHTML = "";
  el("pot").textContent = "0";
  el("round-label").textContent = "";
  el("to-call").textContent = "";
  el("result-banner").hidden = true;
  el("next-hand").hidden = true;
  el("coach-content").className = "coach-empty";
  el("coach-content").textContent = "Henuz kocluk istenmedi.";
}

function render() {
  const session = state.session;
  if (!session) return;
  const view = session.state;
  const human = session.human_seat;
  el("hand-count").textContent = session.hands;
  el("score-mine").textContent = session.score[human].toFixed(0);
  el("score-theirs").textContent = session.score
    .filter((_score, seat) => seat !== human)
    .reduce((sum, score) => sum + score, 0)
    .toFixed(0);
  el("opponent-label").textContent =
    "AI: " + session.opponents.map((opponent) => opponent.label).join(" · ");

  const playerSeats = el("player-seats");
  playerSeats.innerHTML = view.private
    .map((cards, seat) => {
      const opponent = session.opponents.find((entry) => entry.seat === seat);
      const name = seat === human ? "Siz" : opponent.label;
      return `<div class="seat" id="seat-${seat}"><span class="seat-name">${name}${view.button === seat ? " · Button" : ""}</span><div class="cards" id="cards-${seat}"></div></div>`;
    })
    .join("");
  view.private.forEach((cards, seat) => {
    renderCards(el(`cards-${seat}`), cards);
  });
  renderCards(el("public-cards"), view.public);
  el("pot").textContent = view.pot;
  const roundIdx = Math.min(view.round_index, view.num_rounds - 1);
  const roundName =
    (view.round_names && view.round_names[roundIdx]) || `Tur ${roundIdx + 1}`;
  const boardInfo = view.public_total
    ? ` · ortak kart ${view.public.length}/${view.public_total}`
    : "";
  el("round-label").textContent = `${roundName} · Tur ${roundIdx + 1} / ${view.num_rounds}${boardInfo}`;
  const blindInfo = view.blinds
    ? ` · kör bahis ${view.blinds[0]}/${view.blinds[1]}`
    : view.ante
      ? ` · ante ${view.ante}`
      : "";
  if (view.to_call > 0) {
    el("to-call").textContent = `Gormek icin: ${view.to_call} fiş${blindInfo}`;
  } else {
    el("to-call").textContent = `Ortada bahis yok${blindInfo}`;
  }

  for (let seat = 0; seat < view.num_players; seat += 1) {
    el(`seat-${seat}`).classList.toggle(
      "active",
      !view.is_terminal && view.current_player === seat,
    );
    if (view.folded_players.includes(seat)) el(`seat-${seat}`).classList.add("folded");
  }

  const isMyTurn = !view.is_terminal && view.current_player === human;
  const actionsNode = el("actions");
  actionsNode.innerHTML = "";
  if (isMyTurn) {
    for (const action of view.legal_actions) {
      const button = document.createElement("button");
      button.textContent = action.label;
      button.dataset.kind = action.kind;
      button.addEventListener("click", () => sendAction(action.kind));
      actionsNode.appendChild(button);
    }
  } else if (!view.is_terminal) {
    actionsNode.innerHTML = '<span class="pill">Rakibin sirasi...</span>';
  }

  el("coach-btn").disabled = !isMyTurn || state.busy;
  el("next-hand").hidden = !view.is_terminal;

  renderHistory(view);
  renderFeed(session);

  const banner = el("result-banner");
  if (session.result) {
    const result = session.result;
    const reveal = result.reveal;
    const holeText = reveal.players
      .map((cards, index) =>
        `${index === human ? "Siz" : session.opponents.find((opponent) => opponent.seat === index).label}: ${cards.map((c) => `${c.label}${c.suit}`).join(" ")}`
      )
      .join(" · ");
    const publicText = reveal.public.length
      ? " · Board: " + reveal.public.map((c) => `${c.label}${c.suit}`).join(" ")
      : "";
    const handLabels =
      view.hands && view.hands[human]
        ? `<br><span class="why">En iyi eliniz: ${view.hands[human]}</span>`
        : "";
      const winnerText = result.winners
        .map((seat) =>
          seat === human
            ? "Siz"
            : session.opponents.find((opponent) => opponent.seat === seat).label,
        )
        .join(" · ");
      banner.innerHTML = `<strong>${result.summary}</strong><br><span class="why">Kazanan: ${winnerText}</span><br><span class="why">${holeText}${publicText}</span>${handLabels}`;
    banner.hidden = false;
  } else {
    banner.hidden = true;
  }
}

function renderHistory(view) {
  const node = el("history");
  node.innerHTML = "";
  const session = state.session;
  const humanSeat = session.human_seat;
  for (const item of view.history) {
    const pill = document.createElement("span");
    const mine = item.player === humanSeat;
    const opponent = session.opponents.find((entry) => entry.seat === item.player);
    pill.className = "pill " + (mine ? "me" : "them");
    pill.textContent = `${mine ? "Siz" : opponent?.label || "Oyuncu"}: ${item.label}`;
    node.appendChild(pill);
  }
}

function renderFeed(session) {
  const node = el("feed");
  node.innerHTML = "";
  const events = [...session.events].reverse();
  for (const event of events) {
    const item = document.createElement("li");
    item.className = event.actor;
    const opponent = session.opponents.find((entry) => entry.seat === event.seat);
    const who =
      event.actor === "human" ? "Siz" : event.actor === "agent" ? opponent?.label || "AI" : "Masa";
    const why = event.explanation ? `<span class="why">${event.explanation}</span>` : "";
    item.innerHTML = `<span class="who">${who} · ${event.label}</span>${why}`;
    node.appendChild(item);
  }
  if (!events.length) {
    node.innerHTML = '<li class="system">Henuz aksiyon yok.</li>';
  }
}

/* ---------- koc ---------- */
function renderCoach(coaching) {
  const node = el("coach-content");
  node.className = "";
  const approaches = coaching.approaches
    .map((approach) => {
      const probability =
        approach.probability !== null ? ` (%${Math.round(approach.probability * 100)})` : "";
      return `
        <div class="approach ${approach.fair ? "" : "unfair"}">
          <div class="head">
            <span>${approach.label}</span>
            <span class="rec">${approach.recommended}${probability}</span>
          </div>
          <div class="body">${approach.detail}</div>
        </div>`;
    })
    .join("");

  node.innerHTML = `
    <div class="metric-grid">
      <div class="metric"><span class="k">Eliniz</span><span class="v">${coaching.hand}</span></div>
      <div class="metric"><span class="k">Kazanma sansi</span><span class="v">%${Math.round(coaching.equity * 100)}</span></div>
      <div class="metric"><span class="k">Pot odds</span><span class="v">%${Math.round(coaching.pot_odds * 100)}</span></div>
      <div class="metric"><span class="k">Pot</span><span class="v">${coaching.pot}</span></div>
    </div>
    <div class="advice">${coaching.advice}</div>
    ${approaches}
  `;
  document.querySelector('.tab[data-tab="coach"]').click();
}

/* ---------- kiyaslama ---------- */
async function runBenchmark() {
  if (state.busy) return;
  state.busy = true;
  el("bench-run").disabled = true;
  setStatus("Kiyaslama kosuyor...");
  try {
    const report = await api("/api/benchmark", {
      method: "POST",
      body: JSON.stringify({
        variant: VARIANT,
        agent_a: el("bench-a").value,
        agent_b: el("bench-b").value,
        hands: Number(el("bench-hands").value),
        seed: 42,
      }),
    });
    renderBenchmark(report);
    setStatus("");
  } catch (error) {
    setStatus(error.message, true);
  } finally {
    el("bench-run").disabled = false;
    state.busy = false;
  }
}

function renderBenchmark(report) {
  const a = report.player_a;
  const b = report.player_b;
  const verdictClass = report.significant ? "verdict sig" : "verdict";
  const verdictText = report.significant
    ? `Fark istatistiksel olarak anlamli: ${a.label} el basina ortalama ${a.ev_per_hand.toFixed(
        3
      )} fiş kazaniyor (%95 GA: ${a.ci95_per_hand[0].toFixed(3)} .. ${a.ci95_per_hand[1].toFixed(
        3
      )}). Bu aralik 0'i icermiyor.`
    : `Fark anlamli degil: ${a.label} icin %95 guven araligi (${a.ci95_per_hand[0].toFixed(
        3
      )} .. ${a.ci95_per_hand[1].toFixed(3)}) 0'i iceriyor. Daha fazla el denenmeli.`;

  el("bench-result").innerHTML = `
    <table>
      <thead>
        <tr><th>Ajan</th><th>Net</th><th>El basi</th><th>%95 GA</th><th>G/K/B</th></tr>
      </thead>
      <tbody>
        <tr>
          <td>${a.label}</td><td>${a.net}</td><td>${a.ev_per_hand}</td>
          <td>${a.ci95_per_hand[0]} .. ${a.ci95_per_hand[1]}</td>
          <td>${a.wins}/${a.losses}/${a.pushes}</td>
        </tr>
        <tr>
          <td>${b.label}</td><td>${b.net}</td><td>${b.ev_per_hand}</td>
          <td>${b.ci95_per_hand[0]} .. ${b.ci95_per_hand[1]}</td>
          <td>${b.wins}/${b.losses}/${b.pushes}</td>
        </tr>
      </tbody>
    </table>
    <div class="${verdictClass}">${verdictText}</div>
    <p class="hint" style="margin-top:0.6rem">
      ${report.hands} el · ort. pot ${report.avg_pot} · ${report.elapsed_ms} ms
    </p>
  `;
}

/* ---------- simulasyon ---------- */
async function runSimulation() {
  if (state.busy) return;
  state.busy = true;
  el("sim-run").disabled = true;
  setStatus("Simulasyon kosuyor...");
  try {
    const agents = [1, 2, 3, 4].map((index) => el(`sim-${index}`).value);
    const report = await api("/api/simulation", {
      method: "POST",
      body: JSON.stringify({
        variant: VARIANT,
        agents,
        hands_per_table: Number(el("sim-hands").value),
        mode: el("sim-mode").value,
        seed: Number(el("sim-seed").value),
        adapt_window: Number(el("sim-window").value),
      }),
    });
    renderSimulation(report);
    setStatus("");
  } catch (error) {
    setStatus(error.message, true);
  } finally {
    el("sim-run").disabled = false;
    state.busy = false;
  }
}

function renderSimulation(report) {
  const modeText = report.mode === "adaptive" ? "Adaptif" : "Sabit";
  const rows = report.leaderboard
    .map(
      (row) => `
      <tr>
        <td>${row.rank}</td>
        <td>${row.label}${row.tunable ? "" : ' <span class="pill">ayarlanamaz</span>'}</td>
        <td>${row.ev_per_hand.toFixed(3)}</td>
        <td>${row.net}</td>
        <td>${row.ci95_per_hand[0].toFixed(2)} .. ${row.ci95_per_hand[1].toFixed(2)}</td>
        <td>${row.wins}/${row.losses}/${row.pushes}</td>
        <td>${row.hands}</td>
      </tr>`,
    )
    .join("");

  const params = report.leaderboard
    .filter((row) => row.tunable && Object.keys(row.params).length)
    .map((row) => {
      const values = Object.entries(row.params)
        .map(([name, value]) => `${name}=${value}`)
        .join(", ");
      return `<li><strong>${row.label}:</strong> ${values} <span class="why">(${row.adaptations.length} adim)</span></li>`;
    })
    .join("");

  const traces = report.leaderboard
    .filter((row) => row.adaptations.length)
    .map((row) => {
      const steps = row.adaptations
        .slice(0, 6)
        .map(
          (change) =>
            `<li>${change.hands}. elde <strong>${change.knob}</strong>: ${change.old} → ${change.new} <span class="why">${change.reason}</span></li>`,
        )
        .join("");
      return `<div class="trace"><span class="trace-title">${row.label}</span><ul>${steps}</ul></div>`;
    })
    .join("");

  const pairs = report.pairings
    .map(
      (pairing) => `
      <tr>
        <td>${pairing.a}</td><td>${pairing.b}</td>
        <td>${pairing.hands}</td>
        <td>${pairing.net_a}</td><td>${pairing.net_b}</td>
      </tr>`,
    )
    .join("");
  const tables = report.tables
    .map(
      (table) => `
      <tr>
        <td>${table.seats.join(" · ")}</td>
        <td>${table.hands}</td>
        <td>${table.net.join(" / ")}</td>
        <td>${table.button_hands_per_seat.join(" / ")}</td>
      </tr>`,
    )
    .join("");

  const notes = report.notes.map((note) => `<li>${note}</li>`).join("");

  el("sim-result").innerHTML = `
    <p class="hint" style="margin-top:0.8rem">
      <strong>${modeText}</strong> mod · ${report.leaderboard.length} ajan ·
      ${report.total_hands} el · tohum ${report.seed} · ${report.elapsed_ms} ms ·
      sifir toplam kontrolu ${report.zero_sum_check}
    </p>
    <table>
      <thead>
        <tr><th>#</th><th>Ajan</th><th>El basi</th><th>Net</th><th>%95 GA</th><th>G/K/B</th><th>El</th></tr>
      </thead>
      <tbody>${rows}</tbody>
    </table>
    ${params ? `<div class="sim-block"><h4>Son parametreler</h4><ul class="feed">${params}</ul></div>` : ""}
    ${traces ? `<div class="sim-block"><h4>Adaptasyon izleri</h4>${traces}</div>` : ""}
    ${tables
      ? `<div class="sim-block"><h4>Dört kişilik masa</h4><table><thead><tr><th>Koltuklar</th><th>El</th><th>Net sonuçlar</th><th>Button dağılımı</th></tr></thead><tbody>${tables}</tbody></table></div>`
      : `<div class="sim-block"><h4>Eslesmeler</h4><table><thead><tr><th>A</th><th>B</th><th>El</th><th>Net A</th><th>Net B</th></tr></thead><tbody>${pairs}</tbody></table></div>`}
    <div class="sim-block"><h4>Notlar</h4><ul class="feed">${notes}</ul></div>
  `;
}

/* ---------- sekmeler ---------- */
function setupTabs() {
  for (const tab of document.querySelectorAll(".tab")) {
    tab.addEventListener("click", () => {
      for (const other of document.querySelectorAll(".tab")) {
        other.classList.toggle("active", other === tab);
      }
      for (const body of document.querySelectorAll(".tab-body")) {
        body.classList.toggle("active", body.id === "tab-" + tab.dataset.tab);
      }
    });
  }
}

/* ---------- baslat ---------- */
async function boot() {
  setupTabs();
  el("new-game").addEventListener("click", newGame);
  el("next-hand").addEventListener("click", nextHand);
  el("coach-btn").addEventListener("click", askCoach);
  el("bench-run").addEventListener("click", runBenchmark);
  el("sim-run").addEventListener("click", runSimulation);
  try {
    await loadConfig();
    await newGame();
  } catch (error) {
    setStatus("Sunucuya baglanilamadi: " + error.message, true);
  }
}

boot();
