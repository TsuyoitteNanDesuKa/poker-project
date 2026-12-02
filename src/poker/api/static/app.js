/* Poker Training Table UI logic. */

const state = {
  config: null,
  session: null,
  busy: false,
};

const el = (id) => document.getElementById(id);
const SAVED_SESSION_KEY = "poker-session-id";

const RED_SUITS = new Set(["\u2665", "\u2666"]);
const VARIANT = "holdem";
const PIP_POSITIONS = {
  2: [[2, 1], [2, 5]],
  3: [[2, 1], [2, 3], [2, 5]],
  4: [[1, 1], [3, 1], [1, 5], [3, 5]],
  5: [[1, 1], [3, 1], [2, 3], [1, 5], [3, 5]],
  6: [[1, 1], [3, 1], [1, 3], [3, 3], [1, 5], [3, 5]],
  7: [[1, 1], [3, 1], [1, 2], [3, 2], [2, 3], [1, 5], [3, 5]],
  8: [[1, 1], [3, 1], [1, 2], [3, 2], [1, 4], [3, 4], [1, 5], [3, 5]],
  9: [[1, 1], [3, 1], [1, 2], [3, 2], [2, 3], [1, 4], [3, 4], [1, 5], [3, 5]],
  10: [[1, 1], [3, 1], [1, 2], [3, 2], [1, 3], [3, 3], [1, 4], [3, 4], [1, 5], [3, 5]],
};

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
      /* Ignore non-JSON error bodies. */
    }
    throw new Error(detail);
  }
  return response.json();
}

/* ---------- kart cizimi ---------- */
function cardCorner(card, position) {
  const corner = document.createElement("span");
  corner.className = `corner ${position}`;

  const rank = document.createElement("span");
  rank.className = "rank";
  rank.textContent = card.label;

  const suit = document.createElement("span");
  suit.className = "suit";
  suit.textContent = card.suit;

  corner.append(rank, suit);
  return corner;
}

function cardElement(card, faceUp = true, small = false) {
  const node = document.createElement("div");
  node.className = "card" + (small ? " small" : "") + (faceUp ? "" : " back");
  if (faceUp && card) {
    if (RED_SUITS.has(card.suit)) node.classList.add("red");
    node.setAttribute("role", "img");
    node.setAttribute("aria-label", `${card.label} ${card.suit}`);
    node.append(cardCorner(card, "top"));

    const pipGrid = document.createElement("span");
    const rankValue = card.label === "T" ? 10 : Number(card.label);
    const positions = PIP_POSITIONS[rankValue];
    pipGrid.className = "pip-grid" + (positions ? "" : " face-pip-grid");
    pipGrid.setAttribute("aria-hidden", "true");
    for (const [column, row] of positions || [[2, 3]]) {
      const pip = document.createElement("span");
      pip.className = "pip";
      pip.style.gridColumn = String(column);
      pip.style.gridRow = String(row);
      pip.textContent = card.suit;
      pipGrid.appendChild(pip);
    }

    node.append(pipGrid, cardCorner(card, "bottom"));
  } else if (!faceUp) {
    node.setAttribute("aria-label", "Face-down card");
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

  // Use one representative from each agent family by default.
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
  setStatus("Preparing a new game...");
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
    localStorage.setItem(SAVED_SESSION_KEY, session.session_id);
    el("home-continue").hidden = false;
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
  setStatus("Opponents are thinking...");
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
  const dialog = el("coach-dialog");
  const content = el("coach-content");
  content.className = "coach-empty";
  content.textContent = "The coach is reviewing the hand...";
  if (!dialog.open) dialog.showModal();
  state.busy = true;
  setStatus("The coach is analyzing the hand...");
  try {
    const coaching = await api(`/api/session/${state.session.session_id}/coach`, {
      method: "POST",
    });
    state.busy = false;
    renderCoach(coaching);
    setStatus("");
  } catch (error) {
    setStatus(error.message, true);
    content.textContent = "The coach could not respond: " + error.message;
  } finally {
    state.busy = false;
  }
}

/* ---------- ana cizim ---------- */
function renderEmpty() {
  el("player-seats").innerHTML = "";
  el("public-cards").innerHTML = "";
  el("actions").innerHTML = "";
  el("history").innerHTML = "";
  el("feed").innerHTML = "";
  el("pot").textContent = "0";
  el("round-label").textContent = "";
  el("to-call").textContent = "";
  el("result-banner").hidden = true;
  el("next-hand").hidden = true;
  el("coach-content").className = "coach-empty";
  el("coach-content").textContent = "No coaching requested yet.";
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
      const name = seat === human ? "You" : opponent.label;
      const position =
        seat === human
          ? "human"
          : ["", "right", "top", "left"][(seat - human + view.num_players) % view.num_players];
      return `<div class="seat position-${position}" id="seat-${seat}"><span class="seat-name">${name}${view.button === seat ? " · Button" : ""}</span><div class="cards" id="cards-${seat}"></div></div>`;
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
    ? ` · community cards ${view.public.length}/${view.public_total}`
    : "";
  el("round-label").textContent = `${roundName} · Round ${roundIdx + 1} / ${view.num_rounds}${boardInfo}`;
  const blindInfo = view.blinds
    ? ` · blinds ${view.blinds[0]}/${view.blinds[1]}`
    : view.ante
      ? ` · ante ${view.ante}`
      : "";
  if (view.to_call > 0) {
    el("to-call").textContent = `To call: ${view.to_call} chips${blindInfo}`;
  } else {
    el("to-call").textContent = `No bet to call${blindInfo}`;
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
    actionsNode.innerHTML = "<span class=\"pill\">Opponents' turn...</span>";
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
        `${index === human ? "You" : session.opponents.find((opponent) => opponent.seat === index).label}: ${cards.map((c) => `${c.label}${c.suit}`).join(" ")}`
      )
      .join(" · ");
    const publicText = reveal.public.length
      ? " · Board: " + reveal.public.map((c) => `${c.label}${c.suit}`).join(" ")
      : "";
    const handLabels =
      view.hands && view.hands[human]
        ? `<br><span class="why">Your best hand: ${view.hands[human]}</span>`
        : "";
      const winnerText = result.winners
        .map((seat) =>
          seat === human
            ? "You"
            : session.opponents.find((opponent) => opponent.seat === seat).label,
        )
        .join(" · ");
      banner.innerHTML = `<strong>${result.summary}</strong><br><span class="why">Winner: ${winnerText}</span><br><span class="why">${holeText}${publicText}</span>${handLabels}`;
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
    pill.textContent = `${mine ? "You" : opponent?.label || "Player"}: ${item.label}`;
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
      event.actor === "human" ? "You" : event.actor === "agent" ? opponent?.label || "AI" : "Table";
    const why = event.explanation ? `<span class="why">${event.explanation}</span>` : "";
    item.innerHTML = `<span class="who">${who} · ${event.label}</span>${why}`;
    node.appendChild(item);
  }
  if (!events.length) {
    node.innerHTML = '<li class="system">No actions yet.</li>';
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
      <div class="metric"><span class="k">Your hand</span><span class="v">${coaching.hand}</span></div>
      <div class="metric"><span class="k">Win probability</span><span class="v">${Math.round(coaching.equity * 100)}%</span></div>
      <div class="metric"><span class="k">Pot odds</span><span class="v">${Math.round(coaching.pot_odds * 100)}%</span></div>
      <div class="metric"><span class="k">Pot</span><span class="v">${coaching.pot}</span></div>
    </div>
    <div class="advice">${coaching.advice}</div>
    ${approaches}
  `;
}

/* ---------- kiyaslama ---------- */
async function runBenchmark() {
  if (state.busy) return;
  state.busy = true;
  el("bench-run").disabled = true;
  setStatus("Running benchmark...");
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
    ? `Statistically significant difference: ${a.label} wins an average of ${a.ev_per_hand.toFixed(
        3
      )} chips per hand (95% CI: ${a.ci95_per_hand[0].toFixed(3)} .. ${a.ci95_per_hand[1].toFixed(
        3
      )}). This interval excludes 0.`
    : `No statistically significant difference: ${a.label}'s 95% confidence interval (${a.ci95_per_hand[0].toFixed(
        3
      )} .. ${a.ci95_per_hand[1].toFixed(3)}) includes 0. Consider playing more hands.`;

  el("bench-result").innerHTML = `
    <table>
      <thead>
        <tr><th>Agent</th><th>Net</th><th>Per hand</th><th>95% CI</th><th>W/L/T</th></tr>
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
      ${report.hands} hands · avg. pot ${report.avg_pot} · ${report.elapsed_ms} ms
    </p>
  `;
}

/* ---------- simulasyon ---------- */
async function runSimulation() {
  if (state.busy) return;
  state.busy = true;
  el("sim-run").disabled = true;
  setStatus("Running simulation...");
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
  const modeText = report.mode === "adaptive" ? "Adaptive" : "Fixed";
  const rows = report.leaderboard
    .map(
      (row) => `
      <tr>
        <td>${row.rank}</td>
        <td>${row.label}${row.tunable ? "" : ' <span class="pill">not tunable</span>'}</td>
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
      return `<li><strong>${row.label}:</strong> ${values} <span class="why">(${row.adaptations.length} steps)</span></li>`;
    })
    .join("");

  const traces = report.leaderboard
    .filter((row) => row.adaptations.length)
    .map((row) => {
      const steps = row.adaptations
        .slice(0, 6)
        .map(
          (change) =>
            `<li>After ${change.hands} hands, <strong>${change.knob}</strong>: ${change.old} → ${change.new} <span class="why">${change.reason}</span></li>`,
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
      <strong>${modeText}</strong> mode · ${report.leaderboard.length} agents ·
      ${report.total_hands} hands · seed ${report.seed} · ${report.elapsed_ms} ms ·
      zero-sum check ${report.zero_sum_check}
    </p>
    <table>
      <thead>
        <tr><th>#</th><th>Agent</th><th>Per hand</th><th>Net</th><th>95% CI</th><th>W/L/T</th><th>Hands</th></tr>
      </thead>
      <tbody>${rows}</tbody>
    </table>
    ${params ? `<div class="sim-block"><h4>Final parameters</h4><ul class="feed">${params}</ul></div>` : ""}
    ${traces ? `<div class="sim-block"><h4>Adaptation history</h4>${traces}</div>` : ""}
    ${tables
      ? `<div class="sim-block"><h4>Four-player table</h4><table><thead><tr><th>Seats</th><th>Hands</th><th>Net results</th><th>Button distribution</th></tr></thead><tbody>${tables}</tbody></table></div>`
      : `<div class="sim-block"><h4>Pairings</h4><table><thead><tr><th>A</th><th>B</th><th>Hands</th><th>Net A</th><th>Net B</th></tr></thead><tbody>${pairs}</tbody></table></div>`}
    <div class="sim-block"><h4>Notes</h4><ul class="feed">${notes}</ul></div>
  `;
}

function showScreen(screenId) {
  for (const id of ["home-screen", "game-screen", "simulation-screen", "benchmark-screen"]) {
    el(id).hidden = id !== screenId;
  }
}

async function continueGame() {
  if (state.busy) return;
  const sessionId = localStorage.getItem(SAVED_SESSION_KEY);
  if (!sessionId) {
    setStatus("No saved game is available.", true);
    return;
  }
  state.busy = true;
  setStatus("Loading saved game...");
  try {
    const session = await api(`/api/session/${encodeURIComponent(sessionId)}`);
    state.session = session;
    el("seat").value = String(session.human_seat);
    session.opponents.forEach((opponent, index) => {
      el(`opponent-${index + 1}`).value = opponent.key;
    });
    state.busy = false;
    render();
    showScreen("game-screen");
    setStatus("");
  } catch (error) {
    setStatus("Could not load the saved game: " + error.message, true);
  } finally {
    state.busy = false;
  }
}

/* ---------- baslat ---------- */
async function boot() {
  el("home-continue").addEventListener("click", continueGame);
  el("home-play").addEventListener("click", () => {
    if (state.busy) {
      setStatus("Please wait for the current operation to finish.", true);
      return;
    }
    showScreen("game-screen");
    state.session = null;
    renderEmpty();
    el("game-setup").hidden = true;
    el("setup-toggle").setAttribute("aria-expanded", "false");
    newGame();
  });
  el("home-simulation").addEventListener("click", () => showScreen("simulation-screen"));
  el("home-benchmark").addEventListener("click", () => showScreen("benchmark-screen"));
  for (const button of document.querySelectorAll("[data-home]")) {
    button.addEventListener("click", () => showScreen("home-screen"));
  }
  el("back-home").addEventListener("click", () => showScreen("home-screen"));
  el("new-game").addEventListener("click", () => {
    el("game-setup").hidden = true;
    el("setup-toggle").setAttribute("aria-expanded", "false");
    newGame();
  });
  el("setup-toggle").addEventListener("click", () => {
    const setup = el("game-setup");
    setup.hidden = !setup.hidden;
    el("setup-toggle").setAttribute("aria-expanded", String(!setup.hidden));
  });
  el("history-open").addEventListener("click", () => el("rationale-dialog").showModal());
  el("rationale-close").addEventListener("click", () => el("rationale-dialog").close());
  el("coach-close").addEventListener("click", () => el("coach-dialog").close());
  el("next-hand").addEventListener("click", nextHand);
  el("coach-btn").addEventListener("click", askCoach);
  el("bench-run").addEventListener("click", runBenchmark);
  el("sim-run").addEventListener("click", runSimulation);
  try {
    await loadConfig();
    el("home-continue").hidden = !localStorage.getItem(SAVED_SESSION_KEY);
    for (const button of document.querySelectorAll(".mode-card")) {
      button.disabled = false;
    }
  } catch (error) {
    setStatus("Could not connect to the server: " + error.message, true);
  }
}

boot();
