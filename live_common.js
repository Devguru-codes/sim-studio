// Shared by dashboard.html, map.html and live3d.html (a plain script: these names are globals).
const RUN = new URLSearchParams(location.search).get("run") || "runs/ep3";
const TPD = 43200;                                   // ticks per sim day (2 s ticks)
// One colour per sim state, the same as the video's HUD. State 4 (not in town yet) is never drawn.
const STATES = [
  { key: "human", name: "Alive", color: "#3ccf6e" },
  { key: "infected", name: "Bitten", color: "#f2a600" },
  { key: "zombie", name: "Zombie", color: "#ec4647" },
  { key: "dead", name: "Put down", color: "#8a8a8a" },
];
function simTime(t) {
  const d = Math.floor(t / TPD) + 1, s = (t % TPD) * 2;
  return `Day ${d}, ${String(Math.floor(s / 3600)).padStart(2, "0")}:${String(Math.floor(s / 60) % 60).padStart(2, "0")}`;
}
async function getText(path) {
  const r = await fetch(`${path}?_=${Date.now()}`, { cache: "no-store" });
  if (!r.ok) throw new Error(`${path}: ${r.status}`);
  return r.text();
}
const getJson = async path => JSON.parse(await getText(path));
