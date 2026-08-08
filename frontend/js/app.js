// app.js — CppQuest front-end controller: auth, learning drawers, code editor,
// gamification (XP/level/streak/achievements/rewards) and theme switching.
// The 3D galaxy (and its Three.js CDN dependency) is lazy-loaded after login,
// so the auth screen and core app never hard-depend on the 3D CDN being reachable.
let G = null;

const TOKEN_KEY = "cppquest_token";
const $ = (id) => document.getElementById(id);

const state = {
  token: localStorage.getItem(TOKEN_KEY) || null,
  user: null,
  topics: [],
  topicsById: {},
  galaxyReady: false,
  fallbackMode: false,
  editor: null,
};

// ---------------------------------------------------------------- API client
async function api(path, { method = "GET", body, auth = true } = {}) {
  const headers = { "Content-Type": "application/json" };
  if (auth && state.token) headers["Authorization"] = `Bearer ${state.token}`;
  const res = await fetch(path, { method, headers, body: body ? JSON.stringify(body) : undefined });
  let data = null;
  try { data = await res.json(); } catch { /* empty body */ }
  if (!res.ok) throw new Error((data && data.detail) || `Request failed (${res.status})`);
  return data;
}

// ------------------------------------------------------------------- helpers
function solvedSet() { return new Set(state.user ? state.user.solved : []); }

function progressMap() {
  const solved = solvedSet();
  const map = {};
  state.topics.forEach((t) => {
    const keys = [...t.quiz.map((q) => q.key), ...t.challenges.map((c) => c.key)];
    const done = keys.filter((k) => solved.has(k)).length;
    map[t.id] = { done, total: t.item_count };
  });
  return map;
}

function esc(s) {
  return String(s).replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

// Colors land inside style="..." attributes, where escaping alone still permits
// CSS-value injection. Allow only literal hex colors; anything else falls back.
function safeColor(v, fallback = "var(--accent)") {
  return /^#[0-9a-fA-F]{3,8}$/.test(String(v || "")) ? String(v) : fallback;
}

// Whitelist for values interpolated into data-* attributes and used as lookup keys.
function safeKey(v) {
  return /^[A-Za-z0-9_-]{1,64}$/.test(String(v || "")) ? String(v) : "";
}

// Force a value to a finite integer before it reaches any HTML sink.
function num(v) {
  const n = Number(v);
  return Number.isFinite(n) ? String(Math.trunc(n)) : "0";
}

// --------------------------------------------------------------- HUD + theme
function applyTheme(themeKey) {
  const theme = (state.user.all_themes || []).find((t) => t.key === themeKey)
    || { accent: "#6be3d0", accent2: "#8b9cff" };
  document.documentElement.style.setProperty("--accent", theme.accent);
  document.documentElement.style.setProperty("--accent2", theme.accent2);
  if (state.galaxyReady && G) G.setTheme(theme.accent, theme.accent2);
}

function renderHud() {
  const u = state.user;
  $("hud-level").textContent = u.level;
  $("hud-title").textContent = u.title;
  $("hud-name").textContent = u.username;
  $("hud-xp").textContent = u.xp_into_level;
  $("hud-xpnext").textContent = u.xp_for_next;
  $("hud-xpfill").style.width = `${Math.min(100, (u.xp_into_level / u.xp_for_next) * 100)}%`;
  $("hud-streak").textContent = u.streak;
  $("hud-coins").textContent = u.coins;
}

function applyUserState(user) {
  state.user = user;
  renderHud();
  applyTheme(user.theme);
  if (state.galaxyReady && G) G.updateGalaxyProgress(progressMap());
  else if (state.fallbackMode) renderTopicFallback(state.topics);
}

// 2D fallback if the 3D galaxy (Three.js CDN) can't load — the app stays fully usable.
function renderTopicFallback(topics) {
  state.fallbackMode = true;
  const layer = $("labels");
  const map = progressMap();
  layer.innerHTML =
    `<div class="fallback-grid">` +
    topics.map((t) => {
      const p = map[t.id];
      const done = p.done >= p.total;
      return `<button class="fallback-card ${done ? "complete" : ""}" data-topic="${esc(safeKey(t.id))}" style="--tc:${safeColor(t.color)}">
        <div class="fc-ico">${esc(t.icon)}</div>
        <div class="fc-title">${esc(t.title)}</div>
        <div class="fc-pct">${done ? "✓ complete" : `${num(p.done)}/${num(p.total)}`}</div>
      </button>`;
    }).join("") +
    `</div>`;
  layer.querySelectorAll("button[data-topic]").forEach((b) =>
    b.addEventListener("click", () => openTopic(b.dataset.topic)));
}

// -------------------------------------------------------------------- toasts
// `em` is always escaped. `html` is trusted markup built by callers, who are
// responsible for escaping any interpolated values with esc() first.
function toast(em, html, cls = "") {
  const el = document.createElement("div");
  el.className = `toast ${cls}`;
  el.innerHTML = `<span class="em">${esc(em)}</span><span>${html}</span>`;
  $("toasts").appendChild(el);
  setTimeout(() => el.remove(), 4000);
}

function showLevelUp(level, title) {
  $("lu-level").textContent = level;
  $("lu-title").textContent = title;
  const el = $("levelup");
  el.classList.remove("show");
  void el.offsetWidth; // restart animation
  el.classList.add("show");
  setTimeout(() => el.classList.remove("show"), 2400);
}

function celebrate(reward) {
  if (!reward) return;
  if (reward.xp_gained > 0) toast("✨", `<b>+${num(reward.xp_gained)} XP</b>${reward.events.length > 1 ? " — " + esc(reward.events.slice(1).join(", ")) : ""}`, "xp");
  (reward.new_achievements || []).forEach((a) => toast(a.icon, `Achievement unlocked — <b>${esc(a.name)}</b>`));
  if (reward.theme_unlocked) toast("🎨", `New theme unlocked — <b>${esc(reward.theme_unlocked.name)}</b>`);
  if (reward.leveled_up) showLevelUp(state.user.level, state.user.title);
}

// --------------------------------------------------------------- drawers
const drawers = ["topic-drawer", "ach-drawer", "rewards-drawer", "lb-drawer"];
function openDrawer(id) { drawers.forEach((d) => $(d).classList.toggle("open", d === id)); }
function closeDrawers() {
  drawers.forEach((d) => $(d).classList.remove("open"));
  if (state.editor) { state.editor.destroy(); state.editor = null; }
}

// --------------------------------------------------------------- topic view
function openTopic(id) {
  const t = state.topicsById[id];
  if (!t) return;
  if (state.galaxyReady && G) G.focusTopic(id);
  const solved = solvedSet();
  $("td-ico").textContent = t.icon;
  $("td-title").textContent = t.title;
  const p = progressMap()[id];
  $("td-progress").textContent = `${p.done}/${p.total} completed`;

  const body = $("td-body");
  body.innerHTML = `<div class="blurb">${esc(t.blurb)}</div>`;

  // ---- quizzes
  if (t.quiz.length) {
    body.insertAdjacentHTML("beforeend", `<div class="section-title">Concept Quiz</div>`);
    t.quiz.forEach((q) => {
      const wrap = document.createElement("div");
      wrap.className = "q";
      const done = solved.has(q.key);
      wrap.innerHTML =
        `<div class="prompt">${esc(q.prompt)} ${done ? '<span class="solved-tag">✓ solved</span>' : ""}</div>` +
        (q.code ? `<pre>${esc(q.code)}</pre>` : "") +
        `<div class="opts"></div><div class="explain hidden"></div>`;
      const optsEl = wrap.querySelector(".opts");
      q.options.forEach((opt, i) => {
        const b = document.createElement("button");
        b.className = "opt";
        b.textContent = opt;
        b.addEventListener("click", () => gradeQuiz(q, i, optsEl, wrap));
        optsEl.appendChild(b);
      });
      body.appendChild(wrap);
    });
  }

  // ---- coding challenge
  if (t.challenges.length) {
    const ch = t.challenges[0];
    const done = solved.has(ch.key);
    body.insertAdjacentHTML("beforeend",
      `<div class="section-title">Coding Challenge</div>
       <div class="q">
         <div class="prompt">${esc(ch.title)} ${done ? '<span class="solved-tag">✓ solved</span>' : ""}</div>
         <div class="explain" style="border:none;padding:0;margin:6px 0 12px">${esc(ch.prompt)}</div>
         <div class="editor-wrap"><div class="editor" id="code-editor"></div></div>
         <div class="run-row">
           <button class="btn" id="btn-run">▶ Run</button>
           <button class="btn primary" id="btn-submit">Submit for XP</button>
         </div>
         <div class="console muted" id="code-console">Output will appear here. Real C++ compiled &amp; run in the cloud.</div>
       </div>`);

    state.editor = ace.edit("code-editor", {
      mode: "ace/mode/c_cpp",
      theme: "ace/theme/dracula",
      fontSize: "13px",
      showPrintMargin: false,
      tabSize: 4,
      useSoftTabs: true,
    });
    state.editor.setValue(ch.starter, -1);
    $("btn-run").addEventListener("click", () => runChallenge(ch, false));
    $("btn-submit").addEventListener("click", () => runChallenge(ch, true));
  }

  openDrawer("topic-drawer");
}

async function gradeQuiz(q, choice, optsEl, wrap) {
  const buttons = [...optsEl.querySelectorAll(".opt")];
  buttons.forEach((b) => (b.disabled = true));
  try {
    const r = await api("/api/answer", { method: "POST", body: { key: q.key, choice } });
    buttons[r.correct_choice]?.classList.add("correct");
    if (!r.correct) buttons[choice]?.classList.add("wrong");
    const ex = wrap.querySelector(".explain");
    ex.textContent = r.explain;
    ex.classList.remove("hidden");
    applyUserState(r.user);
    celebrate(r.reward);
    if (!r.correct) setTimeout(() => buttons.forEach((b) => (b.disabled = false)), 900);
  } catch (e) {
    buttons.forEach((b) => (b.disabled = false));
    toast("⚠️", esc(e.message), "");
  }
}

async function runChallenge(ch, forXp) {
  const con = $("code-console");
  const runBtn = $("btn-run"), subBtn = $("btn-submit");
  // Read the source BEFORE disabling anything. If this throws (editor torn down
  // by a drawer close mid-click), we bail with the buttons still live instead of
  // stranding the user on a permanent "Compiling…" with both buttons dead.
  if (!state.editor) { toast("⚠️", "Editor isn't ready — reopen the topic and try again."); return; }
  const source = state.editor.getValue();

  runBtn.disabled = subBtn.disabled = true;
  con.className = "console muted";
  con.textContent = "Compiling & running in the cloud…";
  try {
    if (forXp) {
      const r = await api("/api/challenge", { method: "POST", body: { key: ch.key, source } });
      renderRunOutput(con, r);
      if (r.passed) {
        con.insertAdjacentHTML("afterbegin", `<span class="ok">✓ Passed! Expected output matched.</span>\n\n`);
        applyUserState(r.user);
        celebrate(r.reward);
        openTopic(ch_topic_id(ch)); // refresh solved tags
      } else if (r.ok) {
        con.insertAdjacentHTML("afterbegin", `<span class="err">✗ Not quite. Expected:</span> ${esc(r.expected)}\n<span class="muted">Got:</span> ${esc(r.got)}\n\n`);
      }
    } else {
      const r = await api("/api/run", { method: "POST", body: { source, stdin: ch.stdin || "" } });
      renderRunOutput(con, r);
    }
  } catch (e) {
    con.className = "console err";
    con.textContent = e.message;
  } finally {
    runBtn.disabled = subBtn.disabled = false;
  }
}

function ch_topic_id(ch) {
  const t = state.topics.find((x) => x.challenges.some((c) => c.key === ch.key));
  return t ? t.id : null;
}

function renderRunOutput(con, r) {
  if (r.error) { con.className = "console err"; con.textContent = r.error; return; }
  con.className = "console";
  let out = "";
  if (r.compile_output && r.compile_output.trim()) out += `<span class="err">${esc(r.compile_output)}</span>\n`;
  if (r.stdout) out += esc(r.stdout);
  if (r.stderr && r.stderr.trim()) out += `\n<span class="err">${esc(r.stderr)}</span>`;
  con.innerHTML = out || `<span class="muted">(no output)</span>`;
}

// --------------------------------------------------------- achievements view
function renderAchievements() {
  const unlocked = state.user.achievements.filter((a) => a.unlocked).length;
  $("ach-count").textContent = `${unlocked} / ${state.user.achievements.length} unlocked`;
  $("ach-grid").innerHTML = state.user.achievements.map((a) => `
    <div class="ach ${a.unlocked ? "unlocked" : ""}">
      <div class="em">${esc(a.icon)}</div>
      <div><div class="t">${esc(a.name)}</div><div class="d">${esc(a.desc)}</div></div>
    </div>`).join("");
  openDrawer("ach-drawer");
}

// -------------------------------------------------------------- rewards view
function renderRewards() {
  const u = state.user;
  const unlockedKeys = new Set(u.themes.map((t) => t.key));
  $("rw-grid").innerHTML = u.all_themes.map((t) => {
    const locked = !unlockedKeys.has(t.key);
    const active = u.theme === t.key;
    return `<div class="theme-card ${active ? "active" : ""} ${locked ? "locked" : ""}">
      <div class="swatch" style="background:linear-gradient(135deg,${safeColor(t.accent)},${safeColor(t.accent2)})"></div>
      <div class="t"><b>${esc(t.name)}</b></div>
      <div class="d pill">${locked ? `🔒 Level ${num(t.unlock_level)}` : active ? "Active" : "Unlocked"}</div>
      ${locked ? "" : `<button class="btn ${active ? "" : "primary"}" data-theme="${esc(safeKey(t.key))}" ${active ? "disabled" : ""}>${active ? "Selected" : "Use theme"}</button>`}
    </div>`;
  }).join("");
  $("rw-grid").querySelectorAll("button[data-theme]").forEach((b) => {
    b.addEventListener("click", () => chooseTheme(b.dataset.theme));
  });
  openDrawer("rewards-drawer");
}

async function chooseTheme(themeKey) {
  try {
    await api("/api/theme", { method: "POST", body: { theme: themeKey } });
    state.user.theme = themeKey;
    applyTheme(themeKey);
    renderRewards();
    toast("🎨", `Theme set to <b>${esc(themeKey)}</b>`);
  } catch (e) { toast("⚠️", esc(e.message)); }
}

// ----------------------------------------------------------- leaderboard view
async function renderLeaderboard() {
  const body = $("lb-body");
  body.innerHTML = `<div class="center-dim">Loading…</div>`;
  openDrawer("lb-drawer");
  try {
    const { leaderboard } = await api("/api/leaderboard", { auth: false });
    if (!leaderboard.length) { body.innerHTML = `<div class="center-dim">No learners yet — be the first!</div>`; return; }
    body.innerHTML = leaderboard.map((r, i) => `
      <div class="lb-row ${r.username === state.user.username ? "me" : ""}">
        <div class="rank">${i === 0 ? "👑" : num(i + 1)}</div>
        <div class="who">${esc(r.username)} <span class="lvl">Lv ${num(r.level)}</span></div>
        <div>🔥 ${num(r.streak)}</div>
        <div><b>${num(r.xp)}</b> XP</div>
      </div>`).join("");
  } catch (e) { body.innerHTML = `<div class="center-dim">${esc(e.message)}</div>`; }
}

// -------------------------------------------------------------------- auth UI
let authMode = "login";
function setAuthMode(mode) {
  authMode = mode;
  $("tab-login").classList.toggle("active", mode === "login");
  $("tab-register").classList.toggle("active", mode === "register");
  $("field-username").style.display = mode === "register" ? "block" : "none";
  $("au-username").required = mode === "register";
  $("auth-h").textContent = mode === "register" ? "Create your account" : "Welcome back";
  $("auth-submit").textContent = mode === "register" ? "Create account" : "Log in";
  $("auth-msg").textContent = "";
}

async function submitAuth(e) {
  e.preventDefault();
  const msg = $("auth-msg");
  msg.className = "auth-msg";
  msg.textContent = "Please wait…";
  const email = $("au-email").value.trim();
  const password = $("au-password").value;
  try {
    let data;
    if (authMode === "register") {
      data = await api("/api/auth/register", {
        method: "POST", auth: false,
        body: { email, password, username: $("au-username").value.trim() },
      });
    } else {
      data = await api("/api/auth/login", { method: "POST", auth: false, body: { email, password } });
    }
    state.token = data.token;
    localStorage.setItem(TOKEN_KEY, data.token);
    msg.className = "auth-msg ok";
    msg.textContent = "Success!";
    await enterApp(data.user);
  } catch (err) {
    msg.className = "auth-msg err";
    msg.textContent = err.message;
  }
}

async function logout() {
  // Revoke server-side first, so a token captured earlier dies with the session
  // instead of staying valid for its full 14-day lifetime.
  try { await api("/api/auth/logout-all", { method: "POST" }); } catch { /* log out locally regardless */ }
  localStorage.removeItem(TOKEN_KEY);
  state.token = null; state.user = null;
  location.reload();
}

// --------------------------------------------------------------- app bootstrap
async function enterApp(user) {
  state.user = user;
  const { topics } = await api("/api/topics", { auth: false });
  state.topics = topics;
  state.topicsById = Object.fromEntries(topics.map((t) => [t.id, t]));

  $("auth").classList.add("hidden");
  $("hud").classList.remove("hidden");
  $("hint").classList.remove("hidden");

  if (!state.galaxyReady) {
    try {
      G = await import("./galaxy.js");
      G.initGalaxy(topics, { onSelect: openTopic });
      state.galaxyReady = true;
    } catch (err) {
      console.error("3D galaxy failed to load, falling back to grid:", err);
      renderTopicFallback(topics);
    }
  }
  applyUserState(user);
}

function wireEvents() {
  $("tab-login").addEventListener("click", () => setAuthMode("login"));
  $("tab-register").addEventListener("click", () => setAuthMode("register"));
  $("auth-form").addEventListener("submit", submitAuth);
  $("btn-logout").addEventListener("click", logout);
  $("btn-achievements").addEventListener("click", renderAchievements);
  $("btn-rewards").addEventListener("click", renderRewards);
  $("btn-leaderboard").addEventListener("click", renderLeaderboard);
  $("td-close").addEventListener("click", closeDrawers);
  $("ach-close").addEventListener("click", closeDrawers);
  $("rw-close").addEventListener("click", closeDrawers);
  $("lb-close").addEventListener("click", closeDrawers);
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeDrawers(); });
}

async function boot() {
  wireEvents();
  setAuthMode("login");
  if (state.token) {
    try {
      const { user } = await api("/api/auth/me");
      await enterApp(user);
      return;
    } catch { localStorage.removeItem(TOKEN_KEY); state.token = null; }
  }
}

boot();
