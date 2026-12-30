// Aus einer gewählten Farbe alle Töne für Hell und Dunkel. Kontraste werden gerechnet, nicht geschätzt:
// Text auf Flächen mindestens 4.6:1, Schrift auf gefüllten Knöpfen mindestens 4.7:1 – in jedem Design und mit jeder Farbe.
// Gerechnet wird in OKLCH (gleiche Helligkeit = gleich hell fürs Auge).

const zuLinear = (v) => (v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4)
const vonLinear = (v) => (v <= 0.0031308 ? v * 12.92 : 1.055 * v ** (1 / 2.4) - 0.055)
export const rgb = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255)
const zuHex = (c) => `#${c.map((v) => Math.round(Math.min(1, Math.max(0, v)) * 255).toString(16).padStart(2, '0')).join('')}`

export function zuOklch(hex) {
  const [r, g, b] = rgb(hex).map(zuLinear)
  const l = Math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b)
  const m = Math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b)
  const s = Math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b)
  const L = 0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s
  const a = 1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s
  const B = 0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s
  return [L, Math.hypot(a, B), ((Math.atan2(B, a) * 180) / Math.PI + 360) % 360]
}

function linearAus(L, C, h) {
  const a = C * Math.cos((h * Math.PI) / 180), b = C * Math.sin((h * Math.PI) / 180)
  const l = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3, m = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3, s = (L - 0.0894841775 * a - 1.291485548 * b) ** 3
  return [4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s, -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s, -0.0041960863 * l - 0.7034186147 * m + 1.707614701 * s]
}
// Ausserhalb des darstellbaren Bereichs: weniger bunt, aber gleich hell und gleicher Farbton
export function ausOklch(L, C, h) {
  let von = 0, bis = C
  const geht = (c) => linearAus(L, c, h).every((v) => v >= -0.0005 && v <= 1.0005)
  if (!geht(C)) { for (let i = 0; i < 12; i++) { const m = (von + bis) / 2; if (geht(m)) von = m; else bis = m } } else von = C
  return zuHex(linearAus(L, von, h).map((v) => vonLinear(Math.max(0, v))))
}

export const leuchtdichte = (hex) => { const [r, g, b] = rgb(hex).map(zuLinear); return 0.2126 * r + 0.7152 * g + 0.0722 * b }
export function kontrast(a, b) {
  const x = leuchtdichte(a), y = leuchtdichte(b)
  return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05)
}

// Helligkeit so wählen, dass der Kontrast zu «gegen» reicht – so nah wie möglich an der Wunsch-Helligkeit
function mitKontrast(L, C, h, gegen, ziel, dunkler) {
  let l = L
  for (let i = 0; i < 60; i++) {
    const f = ausOklch(l, C, h)
    if (kontrast(f, gegen) >= ziel) return f
    l += dunkler ? -0.012 : 0.012
    if (l < 0 || l > 1) break
  }
  return dunkler ? '#000000' : '#ffffff'
}

const mitDeckung = (hex, a) => { const [r, g, b] = rgb(hex).map((v) => Math.round(v * 255)); return `rgba(${r},${g},${b},${a})` }

// Material der Designs (stile.js): Grund, Kartenfläche, Tinte und Füllung aus der Farbe der Person [L, C, h].
//   grund    die ungünstigste Farbe, auf der Text steht (danach richten sich alle Kontraste)
//   tinte    [L, C, h] der Schrift · fuell/auf  gefüllte Knöpfe und ihre Schrift, wenn das Design es anders will als der Standard
//   mehr     weitere CSS-Variablen für dieses Design
const HELLE_TINTE = [0.965, 0.008], leuchtend = (L, C, h, von = 0.93, bis = 0.83) => [ausOklch(von, Math.min(C, 0.07), h), ausOklch(bis, Math.min(C, 0.13), h)]
const MATERIAL = {
  lichtraum: ({ hell, C, h, c }) => (hell
    ? { bg: ausOklch(0.905, c(0.024), h), grund: ausOklch(0.865, c(0.032), h), voll: ausOklch(0.978, c(0.01), h), tinte: [0.26, c(0.04), h], fuell: leuchtend(0, C, h, 0.91, 0.81), auf: ausOklch(0.24, c(0.05), h) }
    : { bg: ausOklch(0.232, c(0.026), h), grund: ausOklch(0.365, c(0.034), h), voll: ausOklch(0.302, c(0.03), h), tinte: [0.955, c(0.022), h], fuell: leuchtend(0, C, h), auf: ausOklch(0.24, c(0.05), h) }),
  tafel: ({ hell, L, C, h, c }) => { const email = mitKontrast(Math.min(L, 0.42), Math.min(C, 0.13), h, '#ffffff', 7.4, true); return { ...(hell
    ? { bg: ausOklch(0.965, c(0.006), h), grund: ausOklch(0.92, c(0.012), h), voll: '#ffffff', tinte: [0.29, c(0.045), h] }
    : { bg: ausOklch(0.27, c(0.03), h), grund: ausOklch(0.315, c(0.034), h), voll: ausOklch(0.235, c(0.026), h), tinte: [...HELLE_TINTE, h] }), fuell: [email, email], auf: '#FBF9F0', mehr: { '--email': email, '--signal': '#FFD23F' } } },
  schaltplan: ({ hell, L, C, h, c }) => (hell
    ? { bg: ausOklch(0.976, c(0.004), h), grund: ausOklch(0.955, c(0.008), h), voll: '#ffffff', tinte: [0.27, c(0.06), h], fuell: Array(2).fill(mitKontrast(Math.min(L, 0.34), Math.min(C, 0.11), h, '#ffffff', 8, true)) }
    : { bg: ausOklch(0.262, c(0.062), h), grund: ausOklch(0.315, c(0.068), h), voll: ausOklch(0.298, c(0.066), h), tinte: [0.965, c(0.014), h], fuell: Array(2).fill(ausOklch(0.925, c(0.035), h)), auf: ausOklch(0.24, c(0.06), h) }),
  papier: ({ hell, h, c }) => (hell
    ? { bg: ausOklch(0.395, c(0.036), h), grund: '#F6F4EC', voll: '#FFFFFF', tinte: [0.255, c(0.025), h], mehr: { '--blatt': '#FDFCF8', '--auf-grund': '#F6F4EA' } }
    : { bg: ausOklch(0.185, c(0.02), h), grund: ausOklch(0.36, 0.012, 95), voll: ausOklch(0.322, 0.012, 95), tinte: [0.945, 0.012, 95], mehr: { '--blatt': ausOklch(0.29, 0.011, 95), '--auf-grund': '#EDEADF' } }),
  plakat: ({ hell, L, C, h }) => ({ ...(hell ? { bg: '#ffffff', grund: '#ffffff', voll: '#ffffff', tinte: [0.155, 0, 0], fuell: ['#0B0B0C', '#0B0B0C'] }
    : { bg: '#0B0B0C', grund: '#1A1A1C', voll: '#151517', tinte: [0.985, 0, 0], fuell: ['#ffffff', '#ffffff'], auf: '#0B0B0C' }), mehr: { '--plakat': mitKontrast(Math.min(L, 0.6), C, h, '#ffffff', 4.8, true) } }),
  futur: ({ hell, C, h }) => {
    const k = Math.min(1, C / 0.09), s = [[0.9, 0.105, 0], [0.76, 0.115, 97], [0.86, 0.1, 166], [0.9, 0.085, 250]].map(([l, x, d]) => ausOklch(l, x * k, (h + d) % 360)), g = (h + 100) % 360
    return { ...(hell ? { bg: ausOklch(0.968, 0.01 * k, g), grund: ausOklch(0.925, 0.022 * k, g), voll: '#ffffff', tinte: [0.235, 0.035 * k, g] } : { bg: '#06070B', grund: '#191B27', voll: '#10121B', tinte: [0.965, 0.012 * k, g] }),
      fuell: [s[0], s[1]], verlauf: `linear-gradient(100deg, ${s[0]}, ${s[1]} 48%, ${s[2]} 78%, ${s[3]})`, auf: '#07080D', mehr: { '--s1': s[0], '--s2': s[1], '--s3': s[2], '--s4': s[3], '--schiller': `linear-gradient(105deg, ${s[0]}, ${s[1]} 40%, ${s[2]} 70%, ${s[3]})` } } },
  bluete: ({ hell, L, C, h }) => {
    const g = (h + 305) % 360, k = Math.min(1, C / 0.1)
    return hell ? { bg: ausOklch(0.945, 0.018 * k, g), grund: ausOklch(0.905, 0.03 * k, g), voll: ausOklch(0.985, 0.008 * k, h), tinte: [0.275, 0.062 * k, g], fuell: [mitKontrast(Math.min(L, 0.48), C, h, '#ffffff', 6, true), mitKontrast(Math.min(L, 0.46), C, (h + 340) % 360, '#ffffff', 6, true)], deck: 0.5, mehr: { '--h1': ausOklch(0.93, 0.024 * k, g), '--h2': ausOklch(0.965, 0.018 * k, h), '--h3': ausOklch(0.93, 0.02 * k, (h + 255) % 360) } }
      : { bg: ausOklch(0.2, 0.042 * k, g), grund: ausOklch(0.29, 0.055 * k, g), voll: ausOklch(0.262, 0.05 * k, g), tinte: [0.955, 0.018 * k, h], deck: 0.55, mehr: { '--h1': ausOklch(0.215, 0.05 * k, g), '--h2': ausOklch(0.26, 0.055 * k, h), '--h3': ausOklch(0.2, 0.045 * k, (h + 255) % 360) } } },
  effizient: ({ hell, h, c }) => (hell ? { bg: ausOklch(0.935, c(0.008), h), grund: ausOklch(0.905, c(0.011), h), voll: '#ffffff', tinte: [0.25, c(0.028), h] } : { bg: ausOklch(0.215, c(0.014), h), grund: ausOklch(0.29, c(0.017), h), voll: ausOklch(0.272, c(0.016), h), tinte: [...HELLE_TINTE, h] }),
  einfach: ({ hell, L, C, h, c }) => { const g = ausOklch(Math.max(L, 0.86), C, h), d = ausOklch(0.205, c(0.045), h); return hell ? { bg: g, grund: ausOklch(Math.max(L, 0.86) - 0.02, C, h), voll: ausOklch(0.99, c(0.014), h), tinte: [0.205, c(0.045), h], fuell: [d, d], auf: g } : { bg: ausOklch(0.165, c(0.025), h), grund: ausOklch(0.25, c(0.032), h), voll: ausOklch(0.232, c(0.03), h), tinte: [0.955, c(0.035), h], fuell: [g, g], auf: d } },
  produktiv: ({ hell, h, c }) => (hell ? { bg: ausOklch(0.957, c(0.007), h), grund: ausOklch(0.925, c(0.013), h), voll: '#ffffff', tinte: [0.2, c(0.018), h] } : { bg: ausOklch(0.198, c(0.015), h), grund: ausOklch(0.28, c(0.02), h), voll: ausOklch(0.255, c(0.018), h), tinte: [...HELLE_TINTE, h] }),
}

/** Alle Farben für ein Aussehen. glas: 0 (deckend) bis 100 (sehr durchsichtig). Rückgabe: CSS-Variablen und Farben für die Wasserflächen. */
export function toene({ stil = 'fluessig', akzent = '#0E7490', thema = 'hell', glas = 55, kontrast: stark = false, ohneGlas = false, bild = false }) {
  const [L0, C0, h] = zuOklch(akzent), bunt = Math.min(C0, 0.2), h2 = (h + (h > 60 && h < 130 ? -28 : 34)) % 360
  const hell = thema === 'hell', c = (x) => Math.min(bunt, x)
  const g = ohneGlas || stark ? 0 : Math.max(0, Math.min(100, glas)) / 100
  const eigen = MATERIAL[stil]?.({ hell, L: L0, C: bunt, h, c }), m = !stark && eigen, v = {}
  if (m) {                                               // Design mit eigenem Material: alles gegen den ungünstigsten Grund gerechnet
    const [tL, tC, th] = m.tinte
    Object.assign(v, { bg: m.bg, tief: m.bg, flach: m.bg, licht: '#ffffff', voll: m.voll, text: ausOklch(tL, tC, th) })
    v.text2 = mitKontrast(hell ? 0.41 : 0.86, tC, th, m.grund, 6, hell); v.text3 = mitKontrast(hell ? 0.52 : 0.73, tC, th, m.grund, 4.9, hell)
    const [f1, f2] = m.fuell || [mitKontrast(hell ? Math.min(L0, 0.56) : Math.min(Math.max(L0, 0.5), 0.57), bunt, h, '#ffffff', 4.8, true), mitKontrast(0.54, bunt, h2, '#ffffff', 4.8, true)]
    v.fuell = f1; v.fuell2 = f2; v.auf = m.auf || '#ffffff'
    v.akzentText = mitKontrast(hell ? Math.min(L0, 0.5) : 0.86, hell ? bunt : Math.min(bunt, 0.11), h, m.grund, 5.7, hell); v.akzent = mitKontrast(hell ? Math.min(L0, 0.6) : 0.78, Math.min(bunt, hell ? 0.2 : 0.13), h, m.grund, 3.3, hell)
    v.feldRand = mitKontrast(hell ? 0.66 : 0.55, tC, th, m.voll, hell ? 2.6 : 2.4, hell)
    v.fluss1 = ausOklch(hell ? 0.72 : 0.78, c(0.13), h); v.fluss2 = ausOklch(hell ? 0.66 : 0.6, c(0.15), h2)
  } else if (hell) {
    v.bg = stark ? '#ffffff' : ausOklch(0.935, c(0.028), h)
    v.tief = stark ? '#ffffff' : ausOklch(0.888, c(0.05), h); v.flach = stark ? '#ffffff' : ausOklch(0.955, c(0.023), h2); v.licht = '#ffffff'
    const dunkelste = v.tief                                                // dunkelste Stelle des Hintergrunds
    v.voll = '#ffffff'
    v.text = stark ? '#000000' : ausOklch(0.215, c(0.028), h)
    v.text2 = stark ? '#000000' : mitKontrast(0.4, c(0.03), h, dunkelste, 6, true)
    v.text3 = stark ? '#26303f' : mitKontrast(0.52, c(0.028), h, dunkelste, 5, true)
    v.fuell = mitKontrast(Math.min(L0, 0.56), bunt, h, '#ffffff', stark ? 7 : 4.8, true)
    v.fuell2 = mitKontrast(Math.min(L0, 0.55), Math.min(bunt * 1.05, 0.2), h2, '#ffffff', stark ? 7 : 4.8, true)
    v.akzentText = mitKontrast(Math.min(L0, 0.5), bunt, h, dunkelste, stark ? 7 : 5, true)
    v.akzent = mitKontrast(Math.min(L0, 0.6), bunt, h, '#ffffff', 3.4, true)
    v.feldRand = stark ? '#4a5568' : ausOklch(0.665, c(0.03), h)
    v.fluss1 = ausOklch(0.72, c(0.13), h); v.fluss2 = ausOklch(0.66, c(0.15), h2)
  } else {
    v.bg = stark ? '#000000' : ausOklch(0.155, c(0.03), h)
    v.voll = stark ? '#0b0f16' : ausOklch(0.232, c(0.022), h)
    v.text = stark ? '#ffffff' : ausOklch(0.968, c(0.006), h)
    v.text2 = stark ? '#ffffff' : ausOklch(0.852, c(0.014), h)
    v.text3 = stark ? '#dbe1ea' : mitKontrast(0.71, c(0.02), h, ausOklch(0.29, c(0.03), h), 4.7, false)
    v.fuell = mitKontrast(Math.min(Math.max(L0, 0.5), 0.57), bunt, h, '#ffffff', stark ? 7 : 4.8, true)
    v.fuell2 = mitKontrast(0.54, Math.min(bunt * 1.05, 0.2), h2, '#ffffff', stark ? 7 : 4.8, true)
    v.akzentText = ausOklch(0.865, c(0.105), h)
    v.akzent = ausOklch(0.79, c(0.125), h)
    v.feldRand = stark ? '#aab4c4' : ausOklch(0.52, c(0.03), h)
    v.tief = ausOklch(0.135, c(0.035), h); v.flach = ausOklch(0.215, c(0.055), h2); v.licht = ausOklch(0.62, c(0.13), h)
    v.fluss1 = ausOklch(0.78, c(0.13), h); v.fluss2 = ausOklch(0.6, c(0.16), h2)
  }
  if (stark && eigen) { [v.fuell, v.fuell2] = eigen.fuell || [v.fuell, v.fuell2]; v.auf = eigen.auf }          // starker Kontrast: Schwarz auf Weiss, aber Knöpfe und Zeichen des Designs bleiben
  const deck = m ? (bild ? 0.95 : m.deck || 1) : bild ? 0.97 - g * 0.24 : hell ? 0.97 - g * 0.46 : 0.96 - g * 0.5
  const css = {
    '--bg': v.bg, '--karte-voll': v.voll, '--text': v.text, '--text2': v.text2, '--text3': v.text3,
    '--akzent': v.akzent, '--akzent-text': v.akzentText, '--akzent-weich': mitDeckung(v.akzent, hell ? 0.13 : 0.17), '--fuell': v.fuell, '--fuell2': v.fuell2,
    '--verlauf': (eigen && eigen.verlauf) || `linear-gradient(${eigen ? 180 : 135}deg, ${v.fuell}, ${v.fuell2})`, '--feld-rand': v.feldRand, '--fokus': hell ? v.fuell : v.akzentText,
    '--glas': mitDeckung(v.voll, deck.toFixed(3)), '--glas-menue': mitDeckung(v.voll, (hell ? deck - 0.06 : deck - 0.04).toFixed(3)), '--glas-fest': m ? v.voll : mitDeckung(v.voll, hell ? 0.93 : 0.95),
    '--mulde': hell ? mitDeckung(v.akzent, 0.075) : 'rgba(255,255,255,.05)', '--hover': hell ? mitDeckung(v.akzent, 0.12) : 'rgba(255,255,255,.085)',
    '--linie': mitDeckung(v.text, stark ? 0.55 : hell ? 0.11 : 0.12), '--karte-rand': stark ? v.feldRand : mitDeckung(hell ? ausOklch(0.62, c(0.04), h) : '#ffffff', hell ? 0.26 : 0.13),
    '--feld': stark ? v.voll : hell ? 'rgba(255,255,255,.86)' : 'rgba(255,255,255,.06)', '--tabelle-kopf': hell ? ausOklch(0.955, c(0.016), h) : ausOklch(0.275, c(0.026), h), '--tabelle-fest': v.voll,
    '--fluss1': v.fluss1, '--fluss2': v.fluss2, '--tief': v.tief, '--flach': v.flach, '--licht': v.licht,
    '--auf-fuell': v.auf || '#FFFFFF', '--auf-grund': v.text, '--gelb-flaeche': hell ? '#FFE6AC' : '#5A4312', '--auf-gelb': hell ? '#5F3600' : '#FFE7B0',
    // Zeichnungen bei den Trends: Grund (Verlauf), Linie, dunkle und helle Fläche, Schatten, warmes Licht
    '--bild-1': hell ? ausOklch(0.975, c(0.012), h) : ausOklch(0.36, c(0.035), h), '--bild-2': hell ? ausOklch(0.915, c(0.03), h) : ausOklch(0.29, c(0.04), h), '--bild-3': hell ? ausOklch(0.935, c(0.035), h2) : ausOklch(0.33, c(0.05), h2),
    '--bl': hell ? ausOklch(0.52, c(0.04), h) : ausOklch(0.7, c(0.03), h), '--bd': hell ? ausOklch(0.4, c(0.045), h) : ausOklch(0.5, c(0.05), h), '--bf': hell ? '#FBFCFE' : ausOklch(0.93, c(0.012), h), '--bg2': hell ? ausOklch(0.92, c(0.02), h) : ausOklch(0.83, c(0.02), h), '--bw': '#FFC45C',
  }
  if (eigen) Object.assign(css, eigen.mehr, stark ? { '--auf-grund': v.text, '--blatt': v.voll } : {})
  const s = hell ? ausOklch(0.36, c(0.06), h) : '#000000'
  css['--schatten'] = stark ? '0 0 0 0 transparent' : hell ? `0 1px 2px ${mitDeckung(s, 0.06)}, 0 14px 34px -18px ${mitDeckung(s, 0.28)}` : `0 1px 2px ${mitDeckung(s, 0.3)}, 0 18px 40px -20px ${mitDeckung(s, 0.75)}`
  css['--schatten-gross'] = hell ? `0 2px 6px ${mitDeckung(s, 0.08)}, 0 34px 80px -24px ${mitDeckung(s, 0.42)}` : `0 2px 8px ${mitDeckung(s, 0.4)}, 0 40px 90px -20px ${mitDeckung(s, 0.85)}`
  css['--schatten-tropfen'] = `0 6px 18px -6px ${mitDeckung(v.fuell, hell ? 0.55 : 0.8)}`
  return { css, farben: v }
}
