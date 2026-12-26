const marks = {
  unpin: "M3 3l18 18M9 9l-3 3-3 1 8 8 1-4 2-2M12 6l3-3 6 6-3 1-1 1M7 17l-5 5",
  pin: "m14 3 7 7-3 1-4 4-1 5-9-9 5-1 4-4zM8 16l-6 6",
  star: "m12 2.5 3 6.1 6.8 1-4.9 4.8 1.15 6.75L12 18l-6.05 3.15L7.1 14.4 2.2 9.6l6.8-1Z",
  import: "M19 5 5 19M18 19H5V6",
  list: "M4 5h.2M4 12h.2M4 19h.2M9 5h12M9 12h12M9 19h12",
  ordered: "M3 4l1.5-1v6M3 9h3M2.5 15a2 2 0 1 1 3.5 1.3L2.5 20H7M10 6h11M10 12h11M10 18h11",
  close: "M5 5l14 14M19 5 5 19",
  down: "m6 9 6 6 6-6",
  asc: "m6 15 6-6 6 6",
  filters: "M3 7h3m4 0h11M3 17h11m4 0h3M10 7a2 2 0 1 1-4 0 2 2 0 1 1 4 0Zm8 10a2 2 0 1 1-4 0 2 2 0 1 1 4 0Z",
  settings:
    "M10 2h4l.6 2.4 2 .9 2.2-1.2 2.8 3-1.3 2.2.7 1.7 2 .6v2.8l-2.4.7-.8 1.8 1 2.1-2.8 2.5-2.1-1.2-1.8.6-.6 2h-3l-.7-2.2-1.8-.8-2.1 1.1-2.6-2.7 1.2-2.1-.8-2L1.5 14v-3.5l2.4-.7.8-1.9-1.1-2L6.4 3l2.1 1.4 1-.4ZM16 12a4 4 0 1 1-8 0 4 4 0 1 1 8 0Z",
  heart: "M20 5c-2-2-5-2-8 1C9 3 6 3 4 5c-3 3-2 7 0 9l8 7 8-7c2-2 3-6 0-9Z",
  pencil: "M4 16 16.5 3.5a2.83 2.83 0 0 1 4 4L8 20l-5 1zM14 6l4 4",
  check: "m5 12 4 4L19 6",
  copy: "M9 9h11v12H9z M15 6V3H4v12h2",
  right: "m9 6 6 6-6 6",
  left: "m15 6-6 6 6 6",
  arrow: "M3 12h17m-7-7 7 7-7 7",
  expand: "M4 10V4h6m4 0h6m0 0v6m0 4v6h-6m-4 0H4v-6",
  grid: "M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z",
  stack: "m2 8 10-5 10 5-10 5zM2 12l10 5 10-5M2 16l10 5 10-5",
  math: "m3 7 9-5 9 5v10l-9 5-9-5ZM3 7l9 5 9-5m-9 5v10M8 4.5l9 5",
  econ: "M3 4v16h18M6 15l5-6 4 3 6-8m-5 0h5v5",
  lang: "M3 5h12M9 2v3m3 0c0 6-4 10-9 12m2-9c1 3 3 5 6 7m1 6 5-13 5 13m-8-4h6",
  stats: "M4 20v-6h3v6zm7 0V4h3v16zm7 0V9h3v11z",
  plus: "M12 4v16M4 12h16",
  book: "M12 6C8 3 4 4 2 4v15c4-1 7-1 10 1 3-2 6-2 10-1V4c-4-1-7-1-10 2v14",
  refresh: "M20 10a8 8 0 1 0-.5 6M20 4v6h-6",
  sync: "M3 10a9 9 0 0 1 16-4l2 3m0-6v6h-6M21 14a9 9 0 0 1-16 4l-2-3m0 6v-6h6",
  code: "m7 6-6 6 6 6m10-12 6 6-6 6M14 3l-4 18",
  search: "M18 10a8 8 0 1 0-16 0 8 8 0 1 0 16 0Zm-2 6 6 6",
  school: "m2 9 10-5 10 5-10 5zM6 11v6q6 5 12 0v-6m4-2v8",
  up: "M5 19 19 5M6 5h13v13",
  back: "M21 12H3m8-8-8 8 8 8"
};

const ic = k =>
  '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="' +
  marks[k] +
  '"/></svg>';
const flame =
  '<svg viewBox="0 0 32 38" aria-hidden="true"><path fill="currentColor" d="M12 1C13 12 1 14 2 24a14 14 0 0 0 28-1c0-5-3-10-6-12 0 4-2 6-4 7 3-7-2-14-8-17Z"/><path fill="#fff5c7" d="M15 19c0 5-6 7-5 12 1 6 11 6 12 0 1-4-3-8-7-12Z"/></svg>';
const pad = n => String(n).padStart(2, "0");
const repeat = (n, fn) => Array.from({ length: n }, (_, i) => fn(i)).join("");
const vector = (v, body, cls = "graphic") =>
  '<svg aria-hidden="true" class="' +
  cls +
  '" viewBox="0 0 ' +
  v +
  '" preserveAspectRatio="xMidYMid meet">' +
  body +
  "</svg>";
function geometric(j) {
  const black = "var(--art)",
    paper = "var(--paper)",
    red = "var(--paint)";
  const rc = (x, y, w, h, c) =>
    '<rect x="' + x + '" y="' + y + '" width="' + w + '" height="' + h + '" fill="' + c + '"/>';
  const cir = (x, y, r, c) => '<circle cx="' + x + '" cy="' + y + '" r="' + r + '" fill="' + c + '"/>';
  const arc = (x, y, r, c) =>
    '<path d="M' +
    x +
    " " +
    y +
    "h" +
    r +
    "a" +
    r +
    " " +
    r +
    " 0 0 1 -" +
    r +
    " " +
    r +
    'Z" fill="' +
    c +
    '"/>';
  const path = (d, c) => '<path d="' + d + '" fill="' + c + '"/>';
  const grid = (w, h, fn) => repeat(h, y => repeat(w, x => fn(x, y)));
  const art = [
    () => repeat(5, i => arc(1 + i * 23, 7, 72, i % 2 ? red : black)),
    () => repeat(4, i => rc(5 + 28 * i, 63 - i * 18, 22, 18 + i * 18, i === 3 ? red : black)),
    () => repeat(5, i => cir(57, 43, 42 - i * 8, [red, paper, black, paper, black][i])),
    () => repeat(3, i => path("M" + (3 + i * 31) + " 77l29-69h24l-29 69Z", i === 0 ? red : black)),
    () => grid(4, 3, (x, y) => cir(x * 28 + 18, y * 28 + 15, 12, x === y || x === y + 1 ? black : red)),
    () => path("M4 79V8H74L4 79", black) + cir(79, 45, 36, red),
    () => repeat(3, i => path("M" + (3 + i * 37) + " 6v74a37 37 0 0 0 0-74Z", i === 1 ? black : red)),
    () =>
      repeat(7, i =>
        rc(
          4 + i * 16,
          43 - [16, 24, 36, 28, 12, 22, 17][i],
          11,
          [32, 48, 72, 56, 24, 44, 34][i],
          i === 2 ? red : black
        )
      ),
    () => cir(60, 43, 41, black) + cir(60, 43, 29, paper) + rc(55, 2, 10, 82, red) + rc(19, 38, 82, 10, red),
    () => cir(42, 43, 39, black) + cir(78, 43, 39, red) + cir(60, 43, 14, paper),
    () => grid(5, 3, (x, y) => rc(x * 23 + 4, 10 + y * 23, 19, 19, (x + y) % 3 ? black : red)),
    () =>
      path("M0 26L60 2L120 26Z", red) +
      repeat(4, i => rc(10 + i * 27, 31, 18, 42, black)) +
      rc(4, 76, 112, 7, black),
    () => path("M0 80L40 6H68L28 80ZM51 80L91 6H119L79 80Z", black) + cir(59, 43, 19, red),
    () => arc(18, 3, 80, black) + cir(74, 54, 29, red),
    () => repeat(3, i => rc(6, 5 + 27 * i, 108 - i * 14, 21, i === 0 ? red : black)),
    () => cir(49, 45, 38, black) + cir(88, 19, 15, red),
    () => repeat(5, i => rc(i * 23 + 3, 7, 23, 72, i % 2 ? red : black)),
    () => path("M3 79L112 4V79Z", black) + cir(27, 22, 18, red),
    () => grid(4, 3, (x, y) => cir(20 + x * 27, 16 + y * 27, 6 + 2 * y, x === y ? red : black)),
    () => path("M3 42L38 4H60L25 42L60 80H38Z", black) + path("M117 42L82 4H60L95 42L60 80H82Z", red),
    () =>
      grid(3, 2, (x, y) =>
        path("M" + (5 + x * 38) + " " + (6 + y * 38) + "h35v35Z", (x + y) % 2 ? red : black)
      ),
    () => repeat(3, i => path("M" + (5 + i * 37) + " 80V22a17 17 0 0 1 34 0V80Z", i === 0 ? red : black)),
    () => repeat(4, i => rc(3 + 29 * i, 7 + i * 3, 24, 72 - i * 3, i === 1 ? red : black)),
    () => cir(26, 62, 20, black) + cir(84, 62, 20, red) + path("M36 62V14L94 2V62H83V23L47 30V62Z", black),
    () => path("M3 18L40 3V70L3 84ZM77 18L114 3V70L77 84Z", black) + path("M40 3L77 18V84L40 70Z", red),
    () => path("M60 2L118 82H2Z", red) + cir(60, 55, 18, black),
    () => repeat(3, i => cir(24 + 36 * i, 43, 21, i === 1 ? red : black)) + cir(60, 43, 9, paper),
    () =>
      path("M53 4H67V69H97V81H23V69H53Z", black) +
      rc(6, 16, 108, 8, black) +
      arc(3, 30, 31, red) +
      arc(86, 30, 31, red),
    () => repeat(3, i => path("M" + (4 + i * 36) + " 4h21l24 39-24 39h-21l24-39Z", i === 1 ? red : black)),
    () => cir(40, 43, 38, red) + rc(40, 5, 39, 76, black) + arc(79, 5, 37, red),
    () =>
      repeat(3, i =>
        path(
          "M5 " +
            (13 + i * 26) +
            "L60 " +
            (2 + i * 26) +
            "L115 " +
            (13 + i * 26) +
            "L60 " +
            (27 + i * 26) +
            "Z",
          i === 1 ? red : black
        )
      ),
    () => cir(60, 43, 39, red) + path("M0 56L118 17V30L0 69Z", black)
  ];
  return vector("120 86", art[j % art.length]());
}

Object.assign(marks, {
  pin: "m14 3 7 7-3 1-4 5-1 4-9-9 4-1 5-4zM8 16l-6 6",
  clock: "M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0M12 7v5l4 2",
  folder: "M3 19V5h7l2 3h9v11Z",
  moon: "M20 15a9 9 0 0 1-11-11 9 9 0 1 0 11 11Z",
  sun: "M17 12a5 5 0 1 0-10 0 5 5 0 0 0 10 0M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1 1m12 12 1 1M5 19l1-1M18 6l1-1",
  flag: "M5 21V4h12l-2.5 5L17 14H5",
  flagOff: "M5 21V4h12l-2.5 5L17 14H5M3 3l18 18",
  tag: "M20.6 13.4 13.4 20.6a2 2 0 0 1-2.8 0L3 13V3h10l7.6 7.6a2 2 0 0 1 0 2.8ZM7.5 7.5h.01",
  tagOff: "M3 3l18 18M7 3h6l7.6 7.6a2 2 0 0 1 0 2.8l-1.9 1.9M14.3 19.7l-.9.9a2 2 0 0 1-2.8 0L3 13V7",
  noteType: "M4 5h16v14H4zM4 10h16M9 10v9",
  trash: "M3 6h18M8 6V4h8v2M19 6l-1 14H6L5 6M10 11v6M14 11v6"
});
const flagIcon = id =>
  id === "0" ? ic("flagOff") :
  id === "any" ? ic("flag") :
  `<svg class="flagSolid" data-flag-color="${id}" viewBox="0 0 24 24" aria-hidden="true"><path fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" d="M5 21V4"/><path fill="currentColor" stroke="currentColor" stroke-width="1.2" stroke-linejoin="round" d="M5 4h13l-2.8 5L18 14H5z"/></svg>`;
