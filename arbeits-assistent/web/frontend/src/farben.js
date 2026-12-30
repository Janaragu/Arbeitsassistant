// Aus einer gewählten Farbe alle Töne für Hell und Dunkel. Kontraste werden gerechnet, nicht geschätzt:
// Text auf Flächen mindestens 4.6:1, weisse Schrift auf gefüllten Knöpfen mindestens 4.7:1.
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

/** Alle Farben für ein Aussehen. glas: 0 (deckend) bis 100 (sehr durchsichtig). Rückgabe: CSS-Variablen und Farben für die Wasserflächen. */
export function toene({ akzent = '#0E7490', thema = 'hell', glas = 55, kontrast: stark = false, ohneGlas = false, bild = false }) {
  const [L0, C0, h] = zuOklch(akzent), bunt = Math.min(C0, 0.2), h2 = (h + (h > 60 && h < 130 ? -28 : 34)) % 360
  const hell = thema === 'hell', c = (x) => Math.min(bunt, x)
  const g = ohneGlas || stark ? 0 : Math.max(0, Math.min(100, glas)) / 100
  const v = {}
  if (hell) {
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
  const deck = bild ? 0.97 - g * 0.24 : hell ? 0.97 - g * 0.46 : 0.96 - g * 0.5
  const css = {
    '--bg': v.bg, '--karte-voll': v.voll, '--text': v.text, '--text2': v.text2, '--text3': v.text3,
    '--akzent': v.akzent, '--akzent-text': v.akzentText, '--akzent-weich': mitDeckung(v.akzent, hell ? 0.13 : 0.17), '--fuell': v.fuell, '--fuell2': v.fuell2,
    '--verlauf': `linear-gradient(135deg, ${v.fuell}, ${v.fuell2})`, '--feld-rand': v.feldRand, '--fokus': hell ? v.fuell : v.akzentText,
    '--glas': mitDeckung(v.voll, deck.toFixed(3)), '--glas-menue': mitDeckung(v.voll, (hell ? deck - 0.06 : deck - 0.04).toFixed(3)), '--glas-fest': mitDeckung(v.voll, hell ? 0.93 : 0.95),
    '--mulde': hell ? mitDeckung(v.akzent, 0.075) : 'rgba(255,255,255,.05)', '--hover': hell ? mitDeckung(v.akzent, 0.12) : 'rgba(255,255,255,.085)',
    '--linie': mitDeckung(v.text, stark ? 0.55 : hell ? 0.11 : 0.12), '--karte-rand': stark ? v.feldRand : mitDeckung(hell ? ausOklch(0.62, c(0.04), h) : '#ffffff', hell ? 0.26 : 0.13),
    '--feld': stark ? v.voll : hell ? 'rgba(255,255,255,.86)' : 'rgba(255,255,255,.06)', '--tabelle-kopf': hell ? ausOklch(0.955, c(0.016), h) : ausOklch(0.275, c(0.026), h), '--tabelle-fest': v.voll,
    '--schatten-farbe': hell ? mitDeckung(ausOklch(0.36, c(0.06), h), 1).replace(/,1\)$/, ',') : 'rgba(0,0,0,',
    '--fluss1': v.fluss1, '--fluss2': v.fluss2, '--tief': v.tief, '--flach': v.flach, '--licht': v.licht,
  }
  delete css['--schatten-farbe']
  const s = hell ? ausOklch(0.36, c(0.06), h) : '#000000'
  css['--schatten'] = stark ? '0 0 0 0 transparent' : hell ? `0 1px 2px ${mitDeckung(s, 0.06)}, 0 14px 34px -18px ${mitDeckung(s, 0.28)}` : `0 1px 2px ${mitDeckung(s, 0.3)}, 0 18px 40px -20px ${mitDeckung(s, 0.75)}`
  css['--schatten-gross'] = hell ? `0 2px 6px ${mitDeckung(s, 0.08)}, 0 34px 80px -24px ${mitDeckung(s, 0.42)}` : `0 2px 8px ${mitDeckung(s, 0.4)}, 0 40px 90px -20px ${mitDeckung(s, 0.85)}`
  css['--schatten-tropfen'] = `0 6px 18px -6px ${mitDeckung(v.fuell, hell ? 0.55 : 0.8)}`
  return { css, farben: v }
}
