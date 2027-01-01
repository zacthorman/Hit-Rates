"""The football match page dashboard (3 Dec 2026).

report.py puts DASH_CSS in each page's style and DASH_JS after its main script.
DASH_JS does nothing outside football. It turns the page into three tabs: Stats
(one interactive line chart with a stat or player list, the tested "What stands
out" cards from matchup_notes.py and the game state's "Lines to look at"),
Line-ups and Game state (the existing panels, unchanged). The old Stats and Bets
panels stay in the page, hidden, so the scripts that read them keep working.
"""

DASH_CSS = r"""
/* ---- Match dashboard (3 Dec 2026): football pages only, built by DASH_JS. ----
   White ground, fine rules, one typeface; colour only on the data: club colours
   for the sides, green for over the line, grey for under. */
body.hr-dash { --d-bg:#ffffff; --d-ink:#0d1117; --d-mu:#646b76; --d-fa:#9aa1ab; --d-line:#e6e8ec; --d-soft:#f6f7f9; --d-up:#0b7a3e; --d-dn:#c2342e; }
:root[data-theme="dark"] body.hr-dash { --d-bg:#0d1015; --d-ink:#eceef2; --d-mu:#98a0ab; --d-fa:#5f6772; --d-line:#232832; --d-soft:#151920; --d-up:#41c47c; --d-dn:#f0716b; }
@media (prefers-color-scheme: dark) { :root:not([data-theme="light"]) body.hr-dash { --d-bg:#0d1015; --d-ink:#eceef2; --d-mu:#98a0ab; --d-fa:#5f6772; --d-line:#232832; --d-soft:#151920; --d-up:#41c47c; --d-dn:#f0716b; } }
body.hr-dash #nav2, body.hr-dash .tabs, body.hr-dash .filter-bar, body.hr-dash #filter-panel,
body.hr-dash #reset, body.hr-dash #verdict, body.hr-dash #odds-strip, body.hr-dash #fixture,
body.hr-dash #fixture-group .combo, body.hr-dash #fixture-group > .control-label { display: none !important; }
body.hr-dash.hr-on-stats .panel { display: none !important; }
#hrtabs { display:flex; gap:24px; border-bottom:1px solid var(--d-line); margin:18px 0 0; }
#hrtabs button { border:0; background:none; padding:10px 0 12px; font:inherit; font-size:15px; font-weight:500; color:var(--d-mu); cursor:pointer; border-bottom:2px solid transparent; margin-bottom:-1px; }
#hrtabs button[aria-selected="true"] { color:var(--d-ink); border-bottom-color:var(--d-ink); }
#hrdash { color:var(--d-ink); font-size:15px; }
#hrdash *, .hr-pick * { box-sizing:border-box; min-width:0; }
#hrdash h2, #hrdash h3 { letter-spacing:-.02em; margin:0; line-height:1.15; font-weight:600; }
#hrdash .d-sec { padding:26px 0 4px; }
#hrdash .d-head { display:flex; align-items:baseline; justify-content:space-between; gap:16px; flex-wrap:wrap; margin-bottom:14px; padding-bottom:10px; border-bottom:1px solid var(--d-line); }
#hrdash .d-head h2 { font-size:20px; }
#hrdash .d-head p { margin:0; color:var(--d-mu); font-size:13.5px; }
#hrdash .d-seg { display:inline-flex; gap:2px; padding:3px; border-radius:10px; background:var(--d-soft); max-width:100%; overflow-x:auto; scrollbar-width:none; }
#hrdash .d-seg button { flex:none; white-space:nowrap; border:0; background:none; padding:7px 12px; min-height:36px; border-radius:7px; font:inherit; font-size:13.5px; font-weight:500; color:var(--d-mu); cursor:pointer; }
#hrdash .d-seg button[aria-pressed="true"] { background:var(--d-bg); color:var(--d-ink); box-shadow:0 1px 2px rgba(0,0,0,.08),0 0 0 1px var(--d-line); }
#hrdash button:focus-visible, .hr-pick button:focus-visible { outline:2px solid #3b6cf6; outline-offset:2px; }
#hrdash .d-num { font-variant-numeric:tabular-nums; white-space:nowrap; }
#hrdash .d-up { color:var(--d-up); } #hrdash .d-dn { color:var(--d-dn); }
#hrdash .d-sw { display:inline-block; width:10px; height:10px; border-radius:2px; flex:none; }
#hrdash .d-out { display:grid; grid-template-columns:minmax(0,1fr) minmax(0,420px); gap:28px; align-items:end; padding-top:18px; }
#hrdash .d-wdl { display:flex; height:6px; border-radius:3px; overflow:hidden; gap:2px; margin:6px 0 8px; }
#hrdash .d-wdl i { display:block; }
#hrdash .d-rep { grid-column:1/-1; display:block; font-weight:600; font-size:14px; color:inherit; text-decoration:underline; text-underline-offset:3px; }
#hrdash .d-wdl-l { display:flex; justify-content:space-between; font-size:13px; color:var(--d-mu); }
#hrdash .d-wdl-l b { color:var(--d-ink); font-size:18px; margin-right:4px; }
#hrdash .d-kv { display:grid; grid-template-columns:repeat(4,minmax(0,1fr)); border-top:1px solid var(--d-line); margin-top:12px; }
#hrdash .d-kv div { padding-top:10px; } #hrdash .d-kv span { display:block; font-size:12px; color:var(--d-mu); } #hrdash .d-kv b { font-size:17px; font-variant-numeric:tabular-nums; }
#hrdash .d-notes { display:grid; grid-template-columns:repeat(auto-fit,minmax(min(100%,250px),1fr)); gap:12px; }
#hrdash .d-note { border:1px solid var(--d-line); border-radius:12px; padding:16px; background:var(--d-bg); color:var(--d-ink); text-align:left; display:flex; flex-direction:column; gap:12px; font:inherit; cursor:pointer; transition:border-color .15s,box-shadow .15s; }
#hrdash .d-note:hover { border-color:var(--d-fa); box-shadow:0 4px 14px rgba(0,0,0,.05); }
#hrdash .d-note .mk { font-size:13px; color:var(--d-mu); display:flex; align-items:center; gap:7px; }
#hrdash .d-note h3 { font-size:18px; }
#hrdash .d-big { display:flex; align-items:baseline; gap:8px; }
#hrdash .d-big b { font-size:34px; font-weight:600; line-height:1; font-variant-numeric:tabular-nums; }
#hrdash .d-big span { color:var(--d-mu); font-size:13.5px; }
#hrdash .d-note p { margin:0; font-size:13.5px; color:var(--d-mu); } #hrdash .d-note p b { color:var(--d-ink); font-weight:600; }
#hrdash .d-odds { display:flex; flex-direction:column; gap:7px; }
#hrdash .d-oddsrow { display:flex; align-items:center; gap:10px; }
#hrdash .d-oddsrow b { font-size:34px; font-weight:600; line-height:1; font-variant-numeric:tabular-nums; }
#hrdash .d-badge { font-size:12px; font-weight:600; border:1px solid; border-radius:999px; padding:2px 8px; }
#hrdash .d-dots { display:flex; gap:5px; }
#hrdash .d-dots i { width:12px; height:12px; border-radius:50%; display:block; }
#hrdash .d-plain { font-size:13px; color:var(--d-mu); } #hrdash .d-plain b { color:var(--d-ink); font-weight:600; }
#hrdash .d-rank { position:relative; height:4px; background:var(--d-soft); border-radius:2px; }
#hrdash .d-rank i { position:absolute; top:-3px; width:10px; height:10px; border-radius:50%; border:2px solid var(--d-bg); transform:translateX(-50%); }
#hrdash .d-rank-l { display:flex; justify-content:space-between; font-size:11.5px; color:var(--d-fa); margin-top:6px; }
#hrdash .d-rk { font-size:12.5px; margin-top:2px; }
#hrdash .d-note small { font-size:12.5px; color:var(--d-fa); }
#hrdash .d-empty { color:var(--d-mu); border:1px dashed var(--d-line); border-radius:12px; padding:18px; font-size:14px; }
#hrdash .d-ctl { display:flex; gap:8px; flex-wrap:wrap; align-items:center; margin-bottom:14px; }
#hrdash .d-dash { display:grid; grid-template-columns:270px minmax(0,1fr); gap:20px; }
#hrdash .d-rail { border:1px solid var(--d-line); border-radius:12px; overflow:hidden auto; align-self:start; max-height:620px; }
#hrdash .d-rhead { display:grid; gap:6px; padding:9px 14px; font-size:11.5px; color:var(--d-mu); border-bottom:1px solid var(--d-line); position:sticky; top:0; background:var(--d-bg); z-index:1; }
#hrdash .d-rhead span { text-align:right; }
#hrdash .d-rail button { display:grid; gap:6px; align-items:center; width:100%; border:0; border-bottom:1px solid var(--d-line); background:none; padding:10px 14px; text-align:left; min-height:48px; font:inherit; color:var(--d-ink); cursor:pointer; }
#hrdash .d-rail button:hover { background:var(--d-soft); }
#hrdash .d-rail button[aria-current="true"] { background:var(--d-soft); box-shadow:inset 2px 0 0 var(--d-ink); }
#hrdash .d-rail button.d-more { display:block; color:var(--d-mu); font-size:13.5px; text-align:center; min-height:42px; border-bottom:0; }
#hrdash .d-rail .nm { font-weight:500; font-size:14px; }
#hrdash .d-rail .nm small { display:block; color:var(--d-fa); font-size:12px; font-weight:400; }
#hrdash .d-rail .r { text-align:right; font-weight:600; font-size:14px; font-variant-numeric:tabular-nums; }
#hrdash .d-panel { border:1px solid var(--d-line); border-radius:12px; padding:18px 18px 12px; }
#hrdash .d-phead { display:flex; align-items:center; gap:12px; flex-wrap:wrap; margin-bottom:14px; }
#hrdash .d-phead h3 { font-size:20px; margin-right:auto; }
#hrdash .d-step { display:inline-flex; align-items:center; border:1px solid var(--d-line); border-radius:9px; }
#hrdash .d-step button { border:0; background:none; width:38px; height:38px; font-size:17px; color:var(--d-mu); cursor:pointer; }
#hrdash .d-step b { min-width:5.5em; text-align:center; font-size:14px; font-weight:600; font-variant-numeric:tabular-nums; }
#hrdash .d-tiles { display:grid; grid-template-columns:repeat(auto-fit,minmax(10em,1fr)); border-top:1px solid var(--d-line); border-bottom:1px solid var(--d-line); margin-bottom:6px; }
#hrdash .d-tile { padding:10px 14px 10px 0; }
#hrdash .d-tile span { display:flex; align-items:center; gap:6px; font-size:12px; color:var(--d-mu); }
#hrdash .d-tile b { font-size:24px; font-weight:600; font-variant-numeric:tabular-nums; }
#hrdash .d-tile small { color:var(--d-mu); font-size:12.5px; margin-left:6px; }
#hrdash .d-fig { position:relative; height:340px; touch-action:pan-y; }
#hrdash .d-fig svg { position:absolute; inset:0; width:100%; height:100%; overflow:visible; }
#hrdash .d-fig svg text { font-size:12px; fill:var(--d-fa); }
#hrdash .d-tip { position:absolute; pointer-events:none; background:var(--d-bg); border:1px solid var(--d-line); border-radius:10px; box-shadow:0 8px 24px rgba(0,0,0,.12); padding:10px 12px; font-size:13px; min-width:190px; max-width:320px; z-index:2; opacity:0; transition:opacity .1s; }
#hrdash .d-tip.on { opacity:1; }
#hrdash .d-tip .tr { display:grid; grid-template-columns:auto minmax(0,1fr) auto; gap:4px 8px; align-items:center; padding:3px 0; }
#hrdash .d-tip .tr + .tr { border-top:1px solid var(--d-line); margin-top:4px; padding-top:7px; }
#hrdash .d-tip .o { color:var(--d-mu); font-size:12px; }
#hrdash .d-tip .val { font-weight:600; font-size:16px; text-align:right; }
#hrdash .d-cap { font-size:12.5px; color:var(--d-fa); margin:6px 0 0; }
#hrdash .d-bets { border:1px solid var(--d-line); border-radius:12px; overflow:hidden; }
#hrdash .d-brow { display:grid; grid-template-columns:minmax(0,1fr) 8em 4.5em 5.5em; gap:14px; align-items:center; padding:12px 16px; border-bottom:1px solid var(--d-line); }
#hrdash .d-brow:last-child { border-bottom:0; }
#hrdash .d-brow .nm { font-weight:500; } #hrdash .d-brow .nm small { display:block; color:var(--d-fa); font-size:12.5px; }
#hrdash .d-brow .sh { font-size:13px; color:var(--d-mu); }
#hrdash .d-brow .ch { font-weight:600; font-size:17px; text-align:right; }
#hrdash .d-brow .fair { text-align:right; font-weight:600; } #hrdash .d-brow .fair small { display:block; font-size:11.5px; color:var(--d-fa); font-weight:400; }
#hrdash .d-bhead { font-size:12px; color:var(--d-mu); padding:9px 16px; background:var(--d-soft); }
#hrdash .d-foot { font-size:12.5px; color:var(--d-fa); margin:12px 0 0; max-width:80ch; }
.hr-pick { position:relative; display:inline-block; max-width:100%; }
.hr-pick > button { display:inline-flex; align-items:center; gap:10px; border:1px solid var(--d-line); background:var(--d-bg); color:var(--d-ink); border-radius:10px; padding:9px 14px; font:inherit; font-size:14.5px; font-weight:500; cursor:pointer; max-width:100%; text-align:left; }
.hr-pick > button::after { content:""; width:7px; height:7px; border-right:1.5px solid var(--d-mu); border-bottom:1.5px solid var(--d-mu); transform:rotate(45deg) translateY(-2px); flex:none; }
.hr-pick > button small { color:var(--d-mu); font-weight:400; }
.hr-menu { position:absolute; left:0; top:calc(100% + 6px); z-index:50; width:min(420px,92vw); max-height:420px; overflow-y:auto; background:var(--d-bg); border:1px solid var(--d-line); border-radius:12px; box-shadow:0 14px 40px rgba(0,0,0,.14); padding:6px; }
.hr-menu .day { font-size:12px; color:var(--d-mu); padding:10px 10px 4px; font-weight:600; }
.hr-menu button { display:grid; grid-template-columns:3.4em minmax(0,1fr); gap:10px; width:100%; border:0; background:none; text-align:left; padding:9px 10px; border-radius:8px; font:inherit; font-size:14px; color:var(--d-ink); cursor:pointer; }
.hr-menu button:hover, .hr-menu button[aria-current="true"] { background:var(--d-soft); }
.hr-menu button span { color:var(--d-mu); font-variant-numeric:tabular-nums; }
@media (max-width:880px) { #hrdash .d-dash { grid-template-columns:minmax(0,1fr); } #hrdash .d-rail { display:flex; overflow-x:auto; max-height:none; } #hrdash .d-rhead { display:none; } #hrdash .d-rail button { flex:none; width:auto; min-width:180px; border-bottom:0; border-right:1px solid var(--d-line); } #hrdash .d-out { grid-template-columns:minmax(0,1fr); gap:12px; } }
@media (max-width:600px) { #hrdash .d-kv { grid-template-columns:repeat(2,minmax(0,1fr)); row-gap:6px; } #hrdash .d-brow { grid-template-columns:minmax(0,1fr) 3.4em 4.6em; } #hrdash .d-brow .sh { display:none; } #hrdash .d-fig { height:280px; } }
@media (prefers-reduced-motion: reduce) { #hrdash *, .hr-menu * { transition:none !important; } }

#hrdash [hidden], #hrtabs[hidden], .hr-pick[hidden] { display:none !important; }
"""

DASH_JS = r"""
/* ---- Match dashboard (3 Dec 2026) -------------------------------------------
   Football pages only. Three tabs replace the old nav: Stats (this dashboard),
   Line-ups and Game state (the existing panels, untouched). Stats is one line
   chart driven by a list of stats or players, with the bettable "What stands
   out" cards from matchup_notes.py above it and the game state's "Lines to look
   at" below. The old Stats and Bets panels stay in the page, hidden, so every
   other script that reads them keeps working. */
(function () {
  if (typeof SPORT === "undefined" || !["football", "basketball", "american-football"].includes(SPORT)) return;
  const root = document.getElementById("hrdash"), tabsEl = document.getElementById("hrtabs");
  if (!root || !tabsEl) return;
  document.body.classList.add("hr-dash", "hr-on-stats");

  const esc = s => String(s == null ? "" : s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  /* Per sport: the bettable team stats first, the rest behind "More stats". NBA
     and NFL player stats are the markets the page itself prices (playerLines). */
  const CFG = {
    "football": { bet: ["Goals", "Total shots", "Shots on target", "Corner kicks", "Yellow cards", "Fouls"],
                  more: ["Tackles", "Offsides", "Throw-ins", "Goal kicks", "Free kicks", "Big chances"],
                  pstats: ["Shots", "Shots on target", "Goals", "Assists", "Tackles", "Fouls", "Fouled", "Passes", "Saves"] },
    "basketball": { bet: ["Points", "3 pointers", "Rebounds", "Assists", "Turnovers", "Steals", "Blocks"],
                    more: ["Free throws", "Field goals", "Offensive rebounds", "Defensive rebounds", "Fouls"], pstats: null },
    "american-football": { bet: ["Points", "Touchdowns", "Net yards passing", "Rushing yards", "Rushing attempts", "Passing touchdowns", "Field goals"],
                           more: ["Total yards", "First downs", "Turnovers", "Punts", "Penalties", "Interceptions thrown"], pstats: null },
  }[SPORT];
  const BET = CFG.bet, MORE = CFG.more;
  const pstatList = () => {
    if (CFG.pstats) return CFG.pstats;
    const have = new Set();
    [0, 1].forEach(i => ((DATA.players || [])[i] || []).forEach(p => Object.keys(p.stats || {}).forEach(k => have.add(k))));
    return Object.keys(DATA.playerLines || {}).filter(k => have.has(k));
  };
  const POSN = { G: "GK", D: "DEF", M: "MID", F: "FWD" };
  const NOTE_STAT = { "Match corners": "Corner kicks", "Match cards": "Yellow cards", "Match goals": "Goals", "Match points": "Points", "Match shots": "Total shots", "Match shots on target": "Shots on target" };
  const KEY = "hr-dash-v1";
  const saved = (() => { try { return JSON.parse(localStorage.getItem(KEY) || "{}"); } catch (e) { return {}; } })();
  const S = { view: "stats", mode: "team", who: "both", last: saved.last || 10, venue: saved.venue || "a",
              period: saved.period || "ALL", stat: BET[1] || BET[0], line: null, player: null, pstat: null, more: false };
  const save = () => { try { localStorage.setItem(KEY, JSON.stringify({ last: S.last, venue: S.venue, period: S.period })); } catch (e) {} };
  let NOTES = null, TRAILS = null, WEATHER = null, DRIVERS = null, LAST = null, PCACHE = new Map();

  const dark = () => { const t = document.documentElement.getAttribute("data-theme"); return t ? t === "dark" : matchMedia("(prefers-color-scheme: dark)").matches; };
  /* Green means "cleared the line" on this page, so a green kit is drawn in slate. */
  const greenish = hex => { const m = /^#?([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})$/i.exec(hex || ""); if (!m) return false;
    const [r, g, b] = m.slice(1).map(x => parseInt(x, 16) / 255), mx = Math.max(r, g, b), mn = Math.min(r, g, b);
    if (mx - mn < 0.2 || mx !== g) return false; const h = 60 * (((b - r) / (mx - mn)) + 2); return h > 80 && h < 170; };
  /* The page's own team colours (--team-1, --team-2), so Stats matches Line-ups. */
  const kit = i => { const v = getComputedStyle(document.documentElement).getPropertyValue("--team-" + (i + 1)).trim() || (i ? "#7c4ddb" : "#2f6fdb");
    return greenish(v) ? (i ? "#8a94a6" : "#475569") : v; };
  const short = n => String(n || "").replace(/ (FC|Hotspur|& Hove Albion)$/, "").replace("Nottingham Forest", "Forest")
    .replace("Manchester City", "Man City").replace("Manchester United", "Man Utd").replace("Newcastle United", "Newcastle");
  const pct = p => Math.round(p * 100) + "%";
  const rc = p => p >= 0.6 ? "d-up" : p < 0.4 ? "d-dn" : "";
  const sides = () => S.who === "both" ? [0, 1] : [+S.who];
  const name = i => ((DATA.teams || [])[i] || {}).name || (i ? DATA.fixture.away : DATA.fixture.home);

  function recs(i) {
    return ((DATA.records || [])[i] || []).slice().sort((a, b) => String(a.date).localeCompare(String(b.date)));
  }
  function teamVals(i, stat) {
    let r = recs(i);
    if (S.venue !== "a") r = r.filter(x => (x.venue === "home") === (S.venue === "h"));
    return r.slice(-S.last).map(x => ({ d: x.date, o: x.opponent, v: x.venue, gf: x.goals_for, ga: x.goals_against, rec: x,
      y: ((x.stats || {})[S.period] || {})[stat || S.stat] })).filter(x => x.y != null);
  }
  function players(i) {
    const k = DATA.fixture.id + "|" + i;
    if (PCACHE.has(k)) return PCACHE.get(k);
    const by = new Map();
    ((DATA.players || [])[i] || []).forEach(p => {
      if (!by.has(p.player)) by.set(p.player, { n: p.player, pos: p.position, m: [] });
      by.get(p.player).m.push({ d: p.date, o: p.opponent, s: (SPORT === "american-football" || p.started) ? 1 : 0, min: p.minutes || 0, st: p.stats || {} });
    });
    const out = [...by.values()];
    out.forEach(p => p.m.sort((a, b) => String(a.d).localeCompare(String(b.d))));
    PCACHE.set(k, out);
    return out;
  }
  function playerVals(p) { return p.m.filter(x => SPORT !== "football" || x.min >= 1).filter(x => x.st[S.pstat] != null || SPORT === "football").slice(-S.last).map(x => ({ d: x.d, o: x.o, s: x.s, min: x.min, y: x.st[S.pstat] || 0 })); }
  function defLine() {
    if (S.mode === "team") return ((DATA.lines || {})[S.period] || {})[S.stat] ?? ((DATA.lines || {}).ALL || {})[S.stat] ?? 0.5;
    const l = (DATA.playerLines || {})[S.pstat];
    return typeof l === "number" ? l : 0.5;
  }
  function outs() {
    const inj = DATA.injuries || {};
    return new Set(["home", "away"].flatMap(k => (inj[k] || []).filter(x => /^Out/.test(x[2] || "")).map(x => x[0])));
  }
  const gsEv = () => (typeof GSTATE !== "undefined" && GSTATE && GSTATE.events) ? GSTATE.events[String(DATA.fixture.id)] : null;

  root.innerHTML = `
    <div class="d-out" id="d-out"></div>
    <section class="d-sec"><div class="d-head"><h2>What stands out in this game</h2><p>Bettable markets only, top or bottom 10% of league matchups, tested on unseen games</p></div><div class="d-notes" id="d-notes"></div></section>
    <section class="d-sec"><div class="d-head"><h2>Stats</h2><p>Hover or tap the chart to see each game</p></div>
      <div class="d-ctl">
        <div class="d-seg" id="d-mode"><button data-v="team">Team</button><button data-v="player">Players</button></div>
        <div class="d-seg" id="d-who"></div>
        <div class="d-seg" id="d-last"><button data-v="5">Last 5</button><button data-v="10">Last 10</button><button data-v="20">Last 20</button></div>
        <div class="d-seg" id="d-venue"><button data-v="a">All venues</button><button data-v="h">Home</button><button data-v="w">Away</button></div>
        <div class="d-seg" id="d-period"><button data-v="ALL">Full</button><button data-v="1ST">1st half</button><button data-v="2ND">2nd half</button></div>
        <div class="d-seg" id="d-pstat" hidden></div>
      </div>
      <div class="d-dash"><nav class="d-rail" id="d-rail" aria-label="Choose a stat or player"></nav>
        <div class="d-panel"><div class="d-phead"><h3 id="d-title"></h3><div class="d-step"><button id="d-minus" aria-label="Lower line">&minus;</button><b id="d-line"></b><button id="d-plus" aria-label="Raise line">+</button></div></div>
          <div class="d-tiles" id="d-tiles"></div>
          <div class="d-fig" id="d-fig"><svg id="d-chart" role="img" aria-label="Line chart of the selected stat"></svg><div class="d-tip" id="d-tip"></div></div>
          <p class="d-cap" id="d-cap"></p></div></div></section>
    <div style="height:40px"></div>`;
  const $ = id => document.getElementById(id);
  const press = (id, v) => [...$(id).children].forEach(x => x.setAttribute("aria-pressed", x.dataset.v === String(v)));

  const legacyTab = t => { const b = document.querySelector(`.tabs [data-tab="${t}"]`); return !!b && !b.hidden; };
  function tabs() {
    tabsEl.hidden = false;
    tabsEl.innerHTML = [["stats", "Stats"], ["value", "Value"], ["lineups", "Line-ups"], ["gamestate", "Game state"]].filter(([v]) => v === "stats" || legacyTab(v))
      .map(([v, l]) => `<button type="button" data-v="${v}" role="tab" aria-selected="${S.view === v}">${l}</button>`).join("");
  }
  function showView(v) {
    S.view = v; tabs();
    root.hidden = v !== "stats";
    document.body.classList.toggle("hr-on-stats", v === "stats");
    if (v !== "stats" && typeof switchTab === "function") switchTab(v);
    if (v === "stats") { if (LAST) requestAnimationFrame(() => draw(...LAST)); }
  }
  tabsEl.addEventListener("click", e => { const b = e.target.closest("button"); if (b) showView(b.dataset.v); });

  function outlook() {
    const ev = gsEv(), g = ev && ev.summary;
    if (!g) { $("d-out").innerHTML = ""; $("d-out").hidden = true; return; }
    $("d-out").hidden = false;
    const h = short(DATA.fixture.home), a = short(DATA.fixture.away), w = g.wdl.map(x => Math.round(x * 100));
    $("d-out").innerHTML = `<div class="d-kv" style="border:0;margin:0"><div><span>xG</span><b>${g.xg[0].toFixed(2)} – ${g.xg[1].toFixed(2)}</b></div>
      <div><span>Possession</span><b>${g.poss ? Math.round(g.poss[0]) + " – " + Math.round(g.poss[1]) : "–"}</b></div>
      <div><span>Over 2.5 goals</span><b>${pct(g.o25)}</b></div><div><span>Both score</span><b>${pct(g.btts)}</b></div></div>
      <div><div class="d-wdl-l"><span><b>${w[0]}%</b>${esc(h)}</span><span><b>${w[1]}%</b>Draw</span><span><b>${w[2]}%</b>${esc(a)}</span></div>
      <div class="d-wdl"><i style="width:${w[0]}%;background:${kit(0)}"></i><i style="width:${w[1]}%;background:var(--d-line)"></i><i style="width:${w[2]}%;background:${kit(1)}"></i></div></div>`
      + (SPORT === "football" ? `<a class="d-rep" href="preview/${DATA.fixture.id}.html">Read the full match report: line-ups, type of game, what stands out and prices against Pinnacle</a>` : "");
  }

  function notes() {
    const el = $("d-notes");
    if (!NOTES) { el.innerHTML = `<div class="d-empty">${location.protocol === "file:" ? "These need the published site, not a local file." : "Loading&hellip;"}</div>`; return; }
    const N = NOTES.events[String(DATA.fixture.id)];
    if (!N) { el.innerHTML = `<div class="d-empty">${SPORT === "football" ? "No league matchups to rank for this game." : "Not enough history in the reports to test " + (SPORT === "basketball" ? "NBA" : "NFL") + " matchups yet."}</div>`; return; }
    const T = trailCards() + weatherCard();
    if (!N.length && !T) { el.innerHTML = `<div class="d-empty">Nothing unusual in this game. Every bettable matchup sits inside the normal range for the league.</div>`; return; }
    const comp = esc(String(DATA.fixture.competition || "league").split(",")[0]);
    el.innerHTML = N.map((n, i) => {
      const hi = n.dir === "high", side = hi ? "Over" : "Under", rate = hi ? n.hit : 1 - n.hit, base = hi ? n.base : 1 - n.base;
      const col = n.kind === "match" ? "var(--d-ink)" : kit(n.side);
      const who = n.kind === "match" ? "Match" : esc(short(n.team));
      const mkt = n.kind === "match" ? `${side} ${n.line} ${esc(n.label)}` : `${esc(short(n.team))} ${side.toLowerCase()} ${n.line} ${esc(n.label)}`;
      const why = n.kind === "match"
        ? `Projected <b class="d-num">${n.proj.toFixed(1)}</b>: ${esc(short(DATA.fixture.home))} <b class="d-num">${n.a.toFixed(1)}</b>, ${esc(short(DATA.fixture.away))} <b class="d-num">${n.b.toFixed(1)}</b>.`
        : `${esc(short(n.team))} average <b class="d-num">${n.a.toFixed(1)}</b>, and teams facing ${esc(short(n.opp))} average <b class="d-num">${n.b.toFixed(1)}</b>.`;
      const rk = hi ? `Higher than ${Math.min(99, Math.round(n.pct * 100))}% of ${comp} matchups` : `Lower than ${Math.min(99, Math.round((1 - n.pct) * 100))}% of ${comp} matchups`;
      return `<button type="button" class="d-note" data-i="${i}"><span class="mk"><i class="d-sw" style="background:${col}"></i>${who} · ${esc(n.label)}</span>
        <h3>${mkt}</h3>${oddsBlock(rate, base)}<p>${why}</p>
        <div><div class="d-rank"><i style="left:${(n.pct * 100).toFixed(1)}%;background:${col}"></i></div><div class="d-rank-l"><span>Lowest</span><span>Highest</span></div><div class="d-rk">${rk}</div></div>
        <small>${n.n} similar past games, scored out of sample</small></button>`;
    }).join("") + T;
  }

  /* What a card's percentage means, in plain terms (7 Dec 2026): out of 10 games
     like this, how many the bet landed in, against normal; the colour says how
     likely the bet is (green 65%+, amber 50 to 64%, grey under 50%); the badge
     says how far this game sits from normal; the fair price is the smallest odds
     worth taking on this evidence alone. */
  function oddsBlock(rate, base) {
    const of10 = Math.round(rate * 10), norm = Math.round(base * 10), lift = Math.round((rate - base) * 100);
    const tone = rate >= 0.65 ? "var(--d-up)" : rate >= 0.5 ? "#c88a04" : "var(--d-fa)";
    const strength = Math.abs(lift) >= 20 ? "Strong signal" : Math.abs(lift) >= 12 ? "Clear signal" : "Slight signal";
    const dots = Array.from({ length: 10 }, (_, k) => `<i style="background:${k < of10 ? tone : "var(--d-line)"}${k === norm - 1 ? ";box-shadow:0 0 0 2px var(--d-bg),0 0 0 3px var(--d-mu)" : ""}"></i>`).join("");
    const fair = rate > 0.02 ? (1 / rate).toFixed(2) : "–";
    return `<div class="d-odds"><div class="d-oddsrow"><b style="color:${tone}">${pct(rate)}</b><span class="d-badge" style="color:${tone};border-color:${tone}">${strength}</span></div>
      <div class="d-dots" aria-hidden="true">${dots}</div>
      <div class="d-plain">Landed in about <b>${of10} of every 10</b> games like this, against <b>${norm} in 10</b> normally (ringed dot).${rate < 0.5 ? " Still less likely than not." : ""}</div>
      <div class="d-plain">Fair price <b class="d-num">${fair}</b>: worth backing only at these odds or bigger. Check the price in Value.</div></div>`;
  }

  /* NFL wind (nfl_wind.py forecast; nflverse 2017-24 test): in open-air games with
     15 mph+ wind, quarterbacks passed for about 10% less than in calm games and
     receivers 11% less; 10-15 mph, about 5% less for both. Totals went under 59%
     of the time at 10 mph+ (520 games). Nothing is claimed for indoor games. */
  function weatherCard() {
    if (SPORT !== "american-football" || !WEATHER || !WEATHER.events) return "";
    const w = WEATHER.events[String(DATA.fixture.id)];
    if (!w || !w.open || w.wind == null || w.wind < 15) return "";
    return `<div class="d-note" style="cursor:default"><span class="mk"><i class="d-sw" style="background:var(--d-ink)"></i>Weather · forecast for kick-off</span>
      <h3>Wind ${Math.round(w.wind)} mph${w.gust ? `, gusts ${Math.round(w.gust)}` : ""}</h3>
      <div class="d-big"><b>−10%</b><span>quarterback passing yards<br>v calm games, receivers −8 to −11%</span></div>
      <p>In open-air games with 15 mph or more, passing fell against each player's own average in both 2000 to 2016 and 2017 to 2024, rushing held up, and totals went under about 56% of the time in both periods. ${w.temp != null ? `Forecast ${Math.round(w.temp)}°F.` : ""}</p>
      <small>Measured with the actual wind at kick-off, not forecasts${w.hours ? `; this forecast is ${w.hours} hours out` : ""}. Updated every publish.</small></div>`;
  }

  /* The corner paper trail (corner_trail.py): where each side's play goes, and
     what that does to its expected corners. Shown when the drivers move the
     number or one of them sits in the league's top or bottom 10%. */
  function trailCards() {
    const ev = TRAILS && TRAILS.events ? TRAILS.events[String(DATA.fixture.id)] : null;
    const test = TRAILS && TRAILS.test;
    if (!ev || SPORT !== "football" || !test || !(test.lo > 0)) return "";
    const nm = i => esc(short(name(i)));
    const say = (d, me) => {
      const v = d.value.toFixed(1), T = nm(d.team);
      const base = { own_box: `${T} average <b class="d-num">${v}</b> touches in the opposition box`,
                     own_dribbles: `${T} average <b class="d-num">${v}</b> successful dribbles`,
                     opp_box_allowed: `${T} allow <b class="d-num">${v}</b> touches in their box`,
                     opp_clearances: `${T} make <b class="d-num">${v}</b> clearances` }[d.key];
      const p = Math.round(d.pct * 100), e = Math.round((d.effect || 0) * 100);
      return `${base} (${d.pct >= 0.5 ? "more than " + Math.min(99, p) : "fewer than " + Math.min(99, 100 - p)}% of the league): ${e >= 0 ? "+" : "−"}${Math.abs(e)}% on ${nm(me)}'s corners against a typical side.`;
    };
    return ev.map((s, i) => {
      const diff = s.mu_trail - s.mu_avg, ext = s.drivers.filter(d => d.pct >= 0.9 || d.pct <= 0.1);
      if (Math.abs(diff) < 0.4 && !ext.length) return "";
      const top = s.drivers.slice().sort((a, b) => Math.abs(b.effect || 0) - Math.abs(a.effect || 0)).slice(0, 2);
      return `<button type="button" class="d-note" data-trail="${i}"><span class="mk"><i class="d-sw" style="background:${kit(i)}"></i>${nm(i)} · corners paper trail</span>
        <h3>${nm(i)} corners: ${s.mu_trail.toFixed(1)} expected</h3>
        <div class="d-big"><b>${s.mu_trail.toFixed(1)}</b><span>expected with the paper trail<br>averages alone say ${s.mu_avg.toFixed(1)}</span></div>
        <p>${top.map(d => say(d, i)).join(" ")}</p>
        <small>Re-tested on every update: beat corner averages on ${(test.matches || Math.round(test.n / 2)).toLocaleString("en-GB")} unseen matches. Live trial in CORNER_TRAIL.md.</small></button>`;
    }).join("");
  }

  function who() {
    $("d-who").innerHTML = [["both", "Both"], ["0", short(name(0))], ["1", short(name(1))]]
      .map(([v, l]) => `<button data-v="${v}" aria-pressed="${S.who === v}">${esc(l)}</button>`).join("");
  }

  function rail() {
    const sd = sides(), el = $("d-rail");
    const cols = `grid-template-columns:minmax(0,1fr)${" 3.4em".repeat(S.mode === "team" ? sd.length : 1)}`;
    if (S.mode === "team") {
      const has = s => sd.some(i => teamVals(i, s).length);
      const list = BET.filter(has), extra = MORE.filter(has);
      const row = s => {
        const L = ((DATA.lines || {})[S.period] || {})[s] ?? ((DATA.lines || {}).ALL || {})[s] ?? 0.5;
        const r = sd.map(i => { const v = teamVals(i, s); return v.length ? v.filter(x => x.y > L).length / v.length : 0; });
        return `<button data-s="${esc(s)}" style="${cols}" aria-current="${s === S.stat}"><span class="nm">${esc(s)}<small>over ${L}</small></span>${r.map(x => `<span class="r ${rc(x)}">${pct(x)}</span>`).join("")}</button>`;
      };
      if (!S.more && MORE.includes(S.stat)) S.stat = list[0] || S.stat;
      el.innerHTML = `<div class="d-rhead" style="${cols}"><span style="text-align:left">Over the line, last ${S.last}</span>${sd.map(i => `<span style="color:${kit(i)}">${esc(short(name(i)).slice(0, 3).toUpperCase())}</span>`).join("")}</div>` +
        list.map(row).join("") + (extra.length ? (S.more ? extra.map(row).join("") : "") + `<button class="d-more" data-more="1">${S.more ? "Fewer stats" : "More stats"}</button>` : "");
    } else {
      const L = S.line ?? defLine(), o = outs(), rows = [];
      sd.forEach(i => players(i).forEach(p => { if (o.has(p.n)) return; const v = playerVals(p); if (v.length < 3) return; const k = v.filter(x => x.y > L).length; rows.push({ p, i, r: k / v.length, k, n: v.length }); }));
      rows.sort((a, b) => b.r - a.r || b.n - a.n);
      if (!S.player || !rows.some(r => r.p === S.player)) S.player = rows[0] ? rows[0].p : null;
      el.innerHTML = `<div class="d-rhead" style="${cols}"><span style="text-align:left">Over ${L}, last ${S.last}</span><span>Rate</span></div>` +
        rows.slice(0, 40).map(r => `<button data-p="${esc(r.p.n)}" style="${cols}" aria-current="${r.p === S.player}"><span class="nm"><i class="d-sw" style="background:${kit(r.i)};width:8px;height:8px;margin-right:6px"></i>${esc(r.p.n)}<small>${SPORT === "football" ? (POSN[r.p.pos] || "") : esc(r.p.pos || "")}${r.p.pos ? " · " : ""}${r.k} of ${r.n}</small></span><span class="r ${rc(r.r)}">${pct(r.r)}</span></button>`).join("");
    }
  }

  function panel() {
    const L = S.line ?? defLine();
    $("d-line").textContent = "Over " + L;
    let series = [];
    if (S.mode === "team") {
      $("d-title").textContent = S.stat + (S.period === "1ST" ? ", 1st half" : S.period === "2ND" ? ", 2nd half" : "");
      series = sides().map(i => ({ i, name: name(i), c: kit(i), v: teamVals(i) }));
      const pj = (((DATA.projection || {}).ALL) || {})[S.stat];
      $("d-tiles").innerHTML = series.map(s => { const k = s.v.filter(x => x.y > L).length, n = s.v.length, a = n ? s.v.reduce((t, x) => t + x.y, 0) / n : 0;
        return `<div class="d-tile"><span><i class="d-sw" style="background:${s.c}"></i>${esc(short(s.name))} over ${L}</span><b>${k}/${n}</b><small>avg ${a.toFixed(1)}</small></div>`; }).join("") +
        (pj && S.period === "ALL" ? `<div class="d-tile"><span>Expected in this game</span><b>${sides().map(i => Number(pj[i]).toFixed(1)).join(" – ")}</b></div>` : "");
      $("d-cap").textContent = "Green points cleared the line. Grey points, in the shaded area, did not.";
    } else {
      const p = S.player;
      if (!p) { $("d-title").textContent = "No player data for this game yet"; $("d-tiles").innerHTML = ""; draw([], L); return; }
      const i = players(0).includes(p) ? 0 : 1;
      $("d-title").textContent = `${p.n} · ${S.pstat.toLowerCase()}`;
      series = [{ i, name: p.n, c: kit(i), v: playerVals(p) }];
      const v = series[0].v, k = v.filter(x => x.y > L).length, a = v.length ? v.reduce((t, x) => t + x.y, 0) / v.length : 0, st = v.filter(x => x.s).length;
      $("d-tiles").innerHTML = `<div class="d-tile"><span>Over ${L}</span><b>${k}/${v.length}</b><small>${v.length ? pct(k / v.length) : ""}</small></div><div class="d-tile"><span>Average</span><b>${a.toFixed(1)}</b></div>${SPORT === "american-football" ? "" : `<div class="d-tile"><span>Started</span><b>${st}/${v.length}</b></div>`}`;
      $("d-cap").textContent = "Every appearance. Green cleared the line, grey did not; small points are games off the bench.";
    }
    draw(series, L);
  }

  function draw(series, L) {
    LAST = [series, L];
    const s = $("d-chart"), W = s.clientWidth, H = s.clientHeight;
    if (!W) return;
    const m = { l: 36, r: 22, t: 18, b: 30 }, n = Math.max(1, ...series.map(x => x.v.length));
    const ymax = Math.max(1, L, ...series.flatMap(x => x.v.map(p => p.y))) * 1.15;
    const X = i => m.l + (n <= 1 ? 0.5 : i / (n - 1)) * (W - m.l - m.r), Y = v => H - m.b - v / ymax * (H - m.t - m.b);
    const step = ymax > 60 ? 20 : ymax > 30 ? 10 : ymax > 14 ? 5 : ymax > 7 ? 2 : 1;
    let g = "";
    for (let v = 0; v <= ymax; v += step) g += `<line x1="${m.l}" x2="${W - m.r}" y1="${Y(v)}" y2="${Y(v)}" stroke="var(--d-line)"/><text x="${m.l - 10}" y="${Y(v) + 4}" text-anchor="end">${v}</text>`;
    const yl = Y(L);
    g += `<rect x="${m.l}" y="${yl}" width="${W - m.l - m.r}" height="${Math.max(0, Y(0) - yl)}" fill="var(--d-ink)" opacity=".045"/>`;
    g += `<line x1="${m.l}" x2="${W - m.r}" y1="${yl}" y2="${yl}" stroke="var(--d-ink)" stroke-width="1.25"/><text x="${W - m.r}" y="${yl - 7}" text-anchor="end" style="fill:var(--d-ink);font-weight:600">${L}</text>`;
    series.forEach(sr => { const off = n - sr.v.length;
      g += `<polyline fill="none" stroke="${sr.c}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" opacity="${series.length > 1 ? 0.75 : 0.9}" points="${sr.v.map((p, j) => X(j + off).toFixed(1) + "," + Y(p.y).toFixed(1)).join(" ")}"/>`; });
    series.forEach(sr => { const off = n - sr.v.length;
      sr.v.forEach((p, j) => { const x = X(j + off), y = Y(p.y), r = p.s === 0 ? 3.5 : 5;
        g += p.y > L ? `<circle cx="${x}" cy="${y}" r="${r}" fill="var(--d-up)" stroke="var(--d-bg)" stroke-width="2"/>` : `<circle cx="${x}" cy="${y}" r="${r - 1}" fill="var(--d-fa)" opacity=".35"/>`; }); });
    const every = Math.ceil(n / (W < 520 ? 5 : 10));
    for (let j = 0; j < n; j++) { if ((n - 1 - j) % every) continue; g += `<text x="${X(j)}" y="${H - 8}" text-anchor="middle">${j === n - 1 ? "Latest" : (j - n + 1)}</text>`; }
    if (!series.some(x => x.v.length)) g += `<text x="${W / 2}" y="${H / 2}" text-anchor="middle">No games to show with these filters</text>`;
    g += `<line id="d-xh" x1="0" x2="0" y1="${m.t}" y2="${H - m.b}" stroke="var(--d-ink)" opacity="0"/><g id="d-hl"></g>`;
    s.innerHTML = g;
    s.__geo = { X, Y, n, m, W, series, L };
  }
  const ro = new ResizeObserver(() => { if (LAST && !root.hidden) draw(...LAST); });
  ro.observe($("d-chart"));

  function hover(ev) {
    const s = $("d-chart"), G = s.__geo;
    if (!G || !G.series.some(x => x.v.length)) return;
    const r = s.getBoundingClientRect();
    let j = Math.round((ev.clientX - r.left - G.m.l) / ((G.W - G.m.l - G.m.r) / Math.max(1, G.n - 1)));
    j = Math.max(0, Math.min(G.n - 1, j));
    const px = G.X(j), xh = $("d-xh");
    xh.setAttribute("x1", px); xh.setAttribute("x2", px); xh.setAttribute("opacity", ".25");
    let hl = "", rows = "";
    const spec = S.mode === "team" && S.period === "ALL" && DRIVERS && DRIVERS.sports && (DRIVERS.sports[SPORT] || {})[S.stat];
    G.series.forEach(sr => { const p = sr.v[j - (G.n - sr.v.length)]; if (!p) return;
      hl += `<circle cx="${px}" cy="${G.Y(p.y)}" r="7" fill="${p.y > G.L ? "var(--d-up)" : "var(--d-fa)"}" stroke="${sr.c}" stroke-width="2.5"/>`;
      const dd = new Date(p.d + "T12:00:00").toLocaleDateString("en-GB", { day: "numeric", month: "short" });
      const res = S.mode === "team" ? `${p.v === "home" ? "Home" : "Away"} v ${esc(short(p.o))} · ${p.gf}–${p.ga}` : `v ${esc(short(p.o))}${SPORT === "american-football" ? "" : ` · ${Math.round(p.min)} min${p.s ? "" : ", sub"}`}`;
      rows += `<div class="tr"><i class="d-sw" style="background:${sr.c}"></i><span><b>${esc(short(sr.name))}</b><br><span class="o">${dd} · ${res}</span></span><span class="val ${p.y > G.L ? "d-up" : "d-dn"}">${p.y}</span></div>`;
      if (spec && p.rec) rows += whyLine(spec, p, sr.i); });
    if (spec) rows += `<div class="o" style="margin-top:6px;max-width:300px">Usual = the 10 games before. These moved with the swing and account for ${Math.round(spec.r2 * 100)}% of it across ${spec.n.toLocaleString("en-GB")} unseen team-games. Arrow: the driver against its usual; green pushed the number up, red down.</div>`;
    $("d-hl").innerHTML = hl;
    const tip = $("d-tip"); tip.innerHTML = rows; tip.classList.add("on");
    const tw = tip.offsetWidth, left = G.W < 520 ? (px > G.W / 2 ? 0 : G.W - tw) : (px + 16 + tw > G.W ? px - 16 - tw : px + 16);
    tip.style.left = Math.max(0, left) + "px"; tip.style.top = G.m.t + "px";
  }
  /* Why this game's number was different (game_drivers.py): the drivers whose swing
     from the team's usual, times their tested effect, moved the number most. */
  function whyLine(spec, p, side) {
    const all = recs(side), at = all.indexOf(p.rec);
    const prior = at > 0 ? all.slice(Math.max(0, at - 10), at) : [];
    if (prior.length < 4) return "";
    const num = v => { const n = typeof v === "number" ? v : parseFloat(String(v == null ? "" : v)); return isNaN(n) ? null : n; };
    const val = (rec, d) => num(((d.side === "a" ? rec.against : rec.stats) || {}).ALL ? ((d.side === "a" ? rec.against : rec.stats).ALL || {})[d.stat] : null);
    const mean = xs => xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : null;
    const usualY = mean(prior.map(r => num(((r.stats || {}).ALL || {})[S.stat])).filter(v => v != null));
    if (usualY == null) return "";
    const swing = p.y - usualY;
    const parts = spec.drivers.map(d => {
      const v = val(p.rec, d), avg = mean(prior.map(r => val(r, d)).filter(x => x != null));
      return v == null || avg == null ? null : { d, v, avg, push: d.coef * (v - avg) };
    }).filter(Boolean);
    const net = parts.reduce((a, x) => a + x.push, 0), floor = 0.2 * (spec.sd || 1);
    // Only explain when the drivers point the same way as the actual swing and move it by a real amount.
    if (Math.abs(swing) < floor || Math.sign(net) !== Math.sign(swing) || Math.abs(net) < floor) return "";
    const top = parts.filter(x => Math.sign(x.push) === Math.sign(swing)).sort((a, b) => Math.abs(b.push) - Math.abs(a.push)).slice(0, 2);
    const f = v => Math.abs(v) >= 100 ? Math.round(v) : (Math.round(v * 10) / 10);
    return `<div class="o" style="padding-left:18px;margin-top:2px">${f(p.y)} v usual ${f(usualY)}: ${top.map(x => `${esc(x.d.label)} ${f(x.v)} <span style="color:${x.push > 0 ? "var(--d-up)" : "var(--d-dn)"}">${x.v > x.avg ? "▲" : "▼"}</span> usual ${f(x.avg)}`).join(" · ")}</div>`;
  }

  function unhover() { $("d-tip").classList.remove("on"); const xh = $("d-xh"); if (xh) xh.setAttribute("opacity", "0"); const h = $("d-hl"); if (h) h.innerHTML = ""; }
  $("d-fig").addEventListener("pointermove", hover);
  $("d-fig").addEventListener("pointerdown", hover);
  $("d-fig").addEventListener("pointerleave", unhover);

  const hasHalves = () => [0, 1].some(i => recs(i).some(r => (r.stats || {})["1ST"]));
  function modeUI() {
    const ps = pstatList();
    if (!S.pstat || !ps.includes(S.pstat)) S.pstat = ps[0] || null;
    if ($("d-pstat").dataset.k !== ps.join("|")) { $("d-pstat").dataset.k = ps.join("|"); $("d-pstat").innerHTML = ps.map(s => `<button data-v="${esc(s)}">${esc(s)}</button>`).join(""); }
    if (!hasHalves() && S.period !== "ALL") S.period = "ALL";
    $("d-period").hidden = S.mode !== "team" || !hasHalves(); $("d-venue").hidden = S.mode !== "team"; $("d-pstat").hidden = S.mode !== "player";
    press("d-mode", S.mode); press("d-last", S.last); press("d-venue", S.venue); press("d-period", S.period); press("d-pstat", S.pstat); }
  function all() { modeUI(); outlook(); notes(); who(); rail(); panel(); modeUI(); picker(); }
  function onFixture() { S.line = null; S.player = null; S.who = "both"; tabs(); all(); }

  const seg = (id, cb) => $(id).addEventListener("click", e => { const b = e.target.closest("button"); if (!b) return; cb(b.dataset.v); modeUI(); });
  seg("d-mode", v => { S.mode = v; S.line = null; rail(); panel(); });
  $("d-who").addEventListener("click", e => { const b = e.target.closest("button"); if (!b) return; S.who = b.dataset.v; press("d-who", S.who); rail(); panel(); });
  seg("d-last", v => { S.last = +v; save(); rail(); panel(); });
  seg("d-venue", v => { S.venue = v; save(); rail(); panel(); });
  seg("d-period", v => { S.period = v; S.line = null; save(); rail(); panel(); });
  seg("d-pstat", v => { S.pstat = v; S.line = null; rail(); panel(); });
  $("d-rail").addEventListener("click", e => { const b = e.target.closest("button"); if (!b) return;
    if (b.dataset.more) { S.more = !S.more; rail(); return; }
    if (b.dataset.s) { S.stat = b.dataset.s; S.line = null; } else { S.player = [0, 1].flatMap(players).find(p => p.n === b.dataset.p) || S.player; }
    $("d-rail").querySelectorAll("button[data-s],button[data-p]").forEach(x => x.setAttribute("aria-current", x === b)); panel(); });
  $("d-minus").addEventListener("click", () => { const L = S.line ?? defLine(); if (L > 0.5) { S.line = L - 1; if (S.mode === "player") rail(); panel(); } });
  $("d-plus").addEventListener("click", () => { S.line = (S.line ?? defLine()) + 1; if (S.mode === "player") rail(); panel(); });
  $("d-notes").addEventListener("click", e => { const b = e.target.closest(".d-note"); if (!b) return;
    if (b.dataset.trail != null) {
      S.mode = "team"; S.stat = "Corner kicks"; S.period = "ALL"; S.last = 10; S.venue = "a"; S.who = String(b.dataset.trail); S.line = null;
      who(); modeUI(); rail(); panel(); $("d-fig").scrollIntoView({ behavior: "smooth", block: "center" }); return;
    }
    const n = NOTES.events[String(DATA.fixture.id)][+b.dataset.i];
    const half = / 1H$/.test(n.stat), ns = n.stat.replace(/ 1H$/, "");
    S.mode = "team"; S.stat = NOTE_STAT[ns] || ns; S.period = half ? "1ST" : "ALL"; S.last = 10; S.venue = "a"; S.who = n.kind === "match" ? "both" : String(n.side);
    S.line = n.kind === "match" ? null : n.line; who(); modeUI(); rail(); panel();
    $("d-fig").scrollIntoView({ behavior: "smooth", block: "center" }); });

  /* The fixture picker: the old <select> stays in the page (other scripts and
     deep links drive it), hidden; this button and list set it and fire change. */
  const sel = document.getElementById("fixture");
  let pick = null;
  function picker() {
    if (!sel) return;
    const grp = document.getElementById("fixture-group");
    if (!pick) { pick = document.createElement("div"); pick.className = "hr-pick"; (sel.closest(".combo") || sel).insertAdjacentElement("afterend", pick); }
    if (grp && grp.hidden) { pick.hidden = true; return; }
    const cur = DATA.fixture, ko = new Date((cur.kickoff || 0) * 1000);
    pick.innerHTML = `<button type="button" aria-haspopup="listbox" aria-expanded="false">${esc(cur.home)} v ${esc(cur.away)} <small>${ko.toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short" })} ${ko.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" })}</small></button>`;
  }
  function openMenu() {
    const opts = [...sel.options].map(o => ({ v: o.value, f: ALL.fixtures[+o.value] })).filter(x => x.f);
    let day = "", html = "";
    opts.forEach(({ v, f }) => { const d = new Date((f.fixture.kickoff || 0) * 1000);
      const dl = d.toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long" });
      if (dl !== day) { day = dl; html += `<div class="day">${esc(dl)}</div>`; }
      html += `<button type="button" role="option" data-v="${esc(v)}" aria-current="${f === DATA}"><span>${d.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" })}</span>${esc(f.fixture.home)} v ${esc(f.fixture.away)}</button>`; });
    const m = document.createElement("div"); m.className = "hr-menu"; m.setAttribute("role", "listbox"); m.innerHTML = html;
    pick.appendChild(m); pick.firstElementChild.setAttribute("aria-expanded", "true");
    const cur = m.querySelector('[aria-current="true"]'); if (cur) cur.scrollIntoView({ block: "nearest" });
  }
  const closeMenu = () => { const m = pick && pick.querySelector(".hr-menu"); if (m) { m.remove(); pick.firstElementChild.setAttribute("aria-expanded", "false"); } };
  document.addEventListener("click", e => {
    if (!pick) return;
    const opt = e.target.closest(".hr-menu button");
    if (opt) { closeMenu(); if (sel.value !== opt.dataset.v) { sel.value = opt.dataset.v; sel.dispatchEvent(new Event("change")); } return; }
    if (e.target.closest(".hr-pick > button")) { pick.querySelector(".hr-menu") ? closeMenu() : openMenu(); return; }
    if (!e.target.closest(".hr-menu")) closeMenu();
  });
  document.addEventListener("keydown", e => { if (e.key === "Escape") closeMenu(); });

  if (typeof applyFixture === "function") {
    const orig = applyFixture;
    applyFixture = function () { const r = orig.apply(this, arguments); PCACHE = new Map(); onFixture(); return r; };
  }
  matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => all());
  new MutationObserver(() => all()).observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });

  if (typeof fetch === "function" && location.protocol !== "file:") {
    fetch("matchup_notes.json", { cache: "no-cache" }).then(r => (r.ok ? r.json() : null))
      .then(j => { NOTES = j && j.events ? j : { events: {} }; notes(); }).catch(() => { NOTES = { events: {} }; notes(); });
    fetch("drivers.json", { cache: "no-cache" }).then(r => (r.ok ? r.json() : null)).then(j => { DRIVERS = j; }).catch(() => {});
    if (SPORT === "american-football") fetch("nfl_weather.json", { cache: "no-cache" }).then(r => (r.ok ? r.json() : null))
      .then(j => { WEATHER = j; if (NOTES) notes(); }).catch(() => {});
    if (SPORT === "football") fetch("corner_trail.json", { cache: "no-cache" }).then(r => (r.ok ? r.json() : null))
      .then(j => { TRAILS = j; if (NOTES) notes(); }).catch(() => {});
  }
  let tries = 0;
  const wait = setInterval(() => { tries++; if (gsEv() || tries > 40) { clearInterval(wait); outlook(); } }, 500);

  tabs(); showView("stats"); all();
})();
"""
