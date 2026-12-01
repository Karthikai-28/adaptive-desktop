/* The muscle map: a front and a back figure with each region lit by how much it was worked
   (muscles.py decides the numbers; the region names are the same). It shows what the exercises
   are known to train, scaled by what was counted: not a measurement of muscle activity.

   K.muscleMap(heat, {small, label}) -> an SVG string; heat = {region: 0..1}. Colours are the
   tokens' (--fill-2 for the figure, --orange for the heat), never written here. */
"use strict";

(() => {
  // [region, view, shape]: e = ellipse cx cy rx ry, r = rounded rect x y w h
  const PARTS = [
    ["shoulders", "f", ["e", 29, 50, 8, 7]], ["shoulders", "f", ["e", 71, 50, 8, 7]],
    ["chest", "f", ["e", 41, 62, 9, 7]], ["chest", "f", ["e", 59, 62, 9, 7]],
    ["biceps", "f", ["e", 24, 74, 5, 10]], ["biceps", "f", ["e", 76, 74, 5, 10]],
    ["forearms", "f", ["e", 20, 98, 4.5, 11]], ["forearms", "f", ["e", 80, 98, 4.5, 11]],
    ["core", "f", ["r", 40, 71, 20, 38]],
    ["hip flexors", "f", ["e", 42, 116, 5, 5]], ["hip flexors", "f", ["e", 58, 116, 5, 5]],
    ["quads", "f", ["e", 41, 142, 8, 20]], ["quads", "f", ["e", 59, 142, 8, 20]],
    ["calves", "f", ["e", 41, 187, 5, 16]], ["calves", "f", ["e", 59, 187, 5, 16]],
    ["shoulders", "b", ["e", 29, 50, 8, 7]], ["shoulders", "b", ["e", 71, 50, 8, 7]],
    ["triceps", "b", ["e", 24, 74, 5, 10]], ["triceps", "b", ["e", 76, 74, 5, 10]],
    ["forearms", "b", ["e", 20, 98, 4.5, 11]], ["forearms", "b", ["e", 80, 98, 4.5, 11]],
    ["lower back", "b", ["r", 41, 88, 18, 20]],
    ["glutes", "b", ["e", 42, 120, 8.5, 8]], ["glutes", "b", ["e", 58, 120, 8.5, 8]],
    ["hamstrings", "b", ["e", 41, 148, 7.5, 17]], ["hamstrings", "b", ["e", 59, 148, 7.5, 17]],
    ["calves", "b", ["e", 41, 186, 6, 15]], ["calves", "b", ["e", 59, 186, 6, 15]],
  ];
  // the figure itself: head, torso, arms, legs
  const BODY = '<circle cx="50" cy="22" r="11"/><rect x="31" y="40" width="38" height="78" rx="14"/>' +
    '<rect x="17" y="44" width="12" height="70" rx="6"/><rect x="71" y="44" width="12" height="70" rx="6"/>' +
    '<rect x="32" y="110" width="17" height="98" rx="8"/><rect x="51" y="110" width="17" height="98" rx="8"/>';
  const NAMES = { shoulders: "Shoulders", chest: "Chest", biceps: "Biceps", triceps: "Triceps", forearms: "Forearms",
    core: "Core", "lower back": "Lower back", "hip flexors": "Hip flexors", glutes: "Glutes",
    quads: "Thighs (front)", hamstrings: "Thighs (back)", calves: "Calves" };

  function shape(s, attrs, inner = "") {
    return s[0] === "e" ? `<ellipse cx="${s[1]}" cy="${s[2]}" rx="${s[3]}" ry="${s[4]}" ${attrs}>${inner}</ellipse>`
      : `<rect x="${s[1]}" y="${s[2]}" width="${s[3]}" height="${s[4]}" rx="5" ${attrs}>${inner}</rect>`;
  }

  function figure(view, heat) {
    const parts = PARTS.filter((p) => p[1] === view).map(([region, , s]) => {
      const h = Math.max(0, Math.min(1, (heat || {})[region] || 0));
      const attrs = `class="mm-part${h > 0 ? " on" : ""}"${h > 0 ? ` style="fill-opacity:${(0.25 + 0.75 * h).toFixed(2)}"` : ""}`;
      return shape(s, attrs, `<title>${NAMES[region]}: ${Math.round(100 * h)}%</title>`);
    }).join("");
    return `<g class="mm-body">${BODY}</g>${parts}`;
  }

  function muscleMap(heat, opts = {}) {
    const top = Object.entries(heat || {}).filter(([, v]) => v > 0).sort((a, b) => b[1] - a[1]).slice(0, 3).map(([k]) => NAMES[k] || k);
    return `<div class="mm ${opts.small ? "small" : ""}" role="img" aria-label="Muscles worked${top.length ? `: ${top.join(", ")}` : ": none yet"}">
      <svg viewBox="0 0 100 214"><text x="50" y="212" class="mm-cap">Front</text>${figure("f", heat)}</svg>
      <svg viewBox="0 0 100 214"><text x="50" y="212" class="mm-cap">Back</text>${figure("b", heat)}</svg>
      ${opts.label === false ? "" : `<div class="mm-legend">${top.length ? `Worked most: <b>${top.map(K.esc).join(", ")}</b>` : "Nothing worked yet"}</div>`}</div>`;
  }

  K.muscleMap = muscleMap;
  K.muscleNames = NAMES;
})();
