// Flüssige Bewegung für die Bedienung:
// – Tropfen: markiert, was gewählt ist (Menü, Reiter, Auswahl). Er zieht sich beim Wechsel in die Länge und federt nach.
// – Becken: eine Wasseroberfläche mit echter Wellenrechnung (Ablageflächen, Fortschritt, Startkugel).
// – Glanz: das Licht auf Knöpfen folgt dem Zeiger.
import { useEffect, useLayoutEffect, useRef } from 'react'
import { useProfil, wenigBewegung } from './profil'

// ---------------------------------------------------------------------------
//  Messen und Setzen getrennt: Erst lesen alle, dann schreiben alle. So rechnet der Browser die Anordnung nur einmal,
//  auch wenn auf einer Seite zehn Tropfen liegen. Läuft nach dem Zeichnen von React und noch vor dem Bild.
// ---------------------------------------------------------------------------
const wartend = new Set()
export function gemeinsam(auftrag) {
  if (!wartend.size) {
    queueMicrotask(() => {
      const l = [...wartend]; wartend.clear()
      const werte = l.map((x) => x.lesen())
      l.forEach((x, i) => x.schreiben(werte[i]))
    })
  }
  wartend.add(auftrag)
}
const beobachtet = new Map()                             // ein Beobachter für alle Grössen
const groessen = new ResizeObserver((e) => { for (const x of e) beobachtet.get(x.target)?.forEach((f) => f()) })
function beobachten(el, f) {
  if (!beobachtet.has(el)) { beobachtet.set(el, new Set()); groessen.observe(el) }
  beobachtet.get(el).add(f)
  return () => { const s = beobachtet.get(el); s?.delete(f); if (s && !s.size) { beobachtet.delete(el); groessen.unobserve(el) } }
}

// ---------------------------------------------------------------------------
//  Tropfen
// ---------------------------------------------------------------------------
const ZEIT = 440, ZUG = 96
function tropfenAuftrag(ref, wo) {
  let kasten = null, lauf = null
  const setzen = (k) => {
    const s = ref.current.style
    s.opacity = k ? 1 : 0
    if (k) { s.transform = `translate(${k.x}px, ${k.y}px)`; s.width = `${k.b}px`; s.height = `${k.h}px` }
    kasten = k
  }
  return {
    still: false,                                       // nur die Grösse hat sich geändert: ohne Bewegung nachrücken
    lesen() {
      const el = ref.current
      if (!el) return undefined
      const eltern = el.offsetParent || el.parentElement, z = el.parentElement.querySelector(wo)
      if (!z || !z.offsetWidth) return null
      const a = z.getBoundingClientRect(), b = eltern.getBoundingClientRect(), zoom = b.width / (eltern.offsetWidth || 1) || 1
      return { x: (a.left - b.left) / zoom - eltern.clientLeft + eltern.scrollLeft, y: (a.top - b.top) / zoom - eltern.clientTop + eltern.scrollTop, b: a.width / zoom, h: a.height / zoom }
    },
    schreiben(neu) {
      const alt = kasten, still = this.still
      this.still = false
      if (neu === undefined || !ref.current) return
      if (!neu) { if (alt) setzen(null); return }
      const versatz = alt ? Math.abs(alt.x - neu.x) + Math.abs(alt.y - neu.y) + Math.abs(alt.b - neu.b) + Math.abs(alt.h - neu.h) : 0
      if (alt && versatz < 0.6) return
      setzen(neu)
      if (still) { if (versatz > 8) lauf?.cancel(); return }       // kleine Verschiebung: die laufende Bewegung zu Ende führen
      if (!alt || wenigBewegung() || !ref.current.animate) return
      // Von alt nach neu: Der Tropfen löst sich, zieht sich in Bewegungsrichtung in die Länge (höchstens um ZUG), wird dabei
      // schmaler, staucht sich beim Ankommen und federt nach. Gerechnet mit Mitte (mx, my), Breite und Höhe.
      const quer = Math.abs(neu.x - alt.x) > Math.abs(neu.y - alt.y), weit = Math.hypot(neu.x - alt.x, neu.y - alt.y)
      const m = (k) => ({ mx: k.x + k.b / 2, my: k.y + k.h / 2, b: k.b, h: k.h }), von = m(alt), nach = m(neu)
      const auf = (p, laenger, schmaler) => {                     // p: Anteil des Wegs
        const k = { mx: von.mx + (nach.mx - von.mx) * p, my: von.my + (nach.my - von.my) * p, b: von.b + (nach.b - von.b) * p, h: von.h + (nach.h - von.h) * p }
        if (quer) { k.b += laenger; k.h *= schmaler } else { k.h += laenger; k.b *= schmaler }
        return `translate(${k.mx - k.b / 2}px, ${k.my - k.h / 2}px) scale(${k.b / neu.b}, ${k.h / neu.h})`
      }
      const zug = Math.min(ZUG, weit * 0.8), duenn = 1 - Math.min(0.2, weit / 1100)
      lauf?.cancel()
      lauf = ref.current.animate([
        { transform: auf(0, 0, 1), easing: 'cubic-bezier(.4,0,.9,.6)' },
        { transform: auf(0.42, zug, duenn), offset: 0.34, easing: 'cubic-bezier(.2,.5,.5,1)' },
        { transform: auf(1, zug * 0.16, 1 - (1 - duenn) * 0.4), offset: 0.62, easing: 'ease-out' },
        { transform: auf(1, quer ? -neu.b * 0.05 : -neu.h * 0.09, 1.03), offset: 0.79, easing: 'ease-in-out' },
        { transform: auf(1, 0, 1) },
      ], { duration: ZEIT + Math.min(140, weit / 4) })
      lauf.onfinish = () => { lauf = null }
    },
  }
}

// Schrift fertig geladen: Die Breiten haben sich geändert, alle Tropfen rücken einmal nach
const alleTropfen = new Set()
document.fonts?.addEventListener?.('loadingdone', () => alleTropfen.forEach((f) => f()))

export function Tropfen({ wo = '.an', art = '' }) {
  const ref = useRef(null), auftrag = useRef(null)
  if (!auftrag.current) auftrag.current = tropfenAuftrag(ref, wo)
  useLayoutEffect(() => { gemeinsam(auftrag.current) })     // nach jedem Zeichnen: steht der Tropfen noch am richtigen Ort?
  useEffect(() => {                                    // Grösse geändert (Schrift, Fenster, Scrollen)
    const nach = () => { auftrag.current.still = true; gemeinsam(auftrag.current) }
    const eltern = ref.current.parentElement, weg = beobachten(eltern, nach)
    eltern.addEventListener('scroll', nach, { capture: true, passive: true }); alleTropfen.add(nach)
    return () => { weg(); alleTropfen.delete(nach); eltern.removeEventListener('scroll', nach, { capture: true }) }
  }, [])
  return <span ref={ref} className={`tropfen ${art}`} aria-hidden="true" />
}

// ---------------------------------------------------------------------------
//  Wellenrechnung: eine Reihe Wassersäulen, jede zieht an ihren Nachbarn
// ---------------------------------------------------------------------------
export class Wellen {
  constructor(n = 64) { this.n = n; this.h = new Float32Array(n); this.v = new Float32Array(n) }

  stoss(ort, kraft, breite = 0.07) {                    // ort und breite als Anteil der Breite
    for (let i = 0; i < this.n; i++) { const d = (i / (this.n - 1) - ort) / breite; this.v[i] += kraft * Math.exp(-d * d) }
  }

  schritt(dt, daempfung = 1.9) {
    const { h, v, n } = this, teile = Math.max(1, Math.round(dt / 0.006)), s = dt / teile
    for (let k = 0; k < teile; k++) {
      for (let i = 0; i < n; i++) {
        const l = h[i ? i - 1 : 0], r = h[i < n - 1 ? i + 1 : n - 1]
        v[i] += ((l + r - 2 * h[i]) * 1500 - h[i] * 26 - v[i] * daempfung) * s
      }
      for (let i = 0; i < n; i++) h[i] += v[i] * s
    }
  }

  get energie() { let e = 0; for (let i = 0; i < this.n; i++) e += this.h[i] * this.h[i] * 26 + this.v[i] * this.v[i]; return e / this.n }

  // Oberfläche als weicher Pfad: y(i) = pegel - Höhe - ruhige Grunddünung
  pfad(x, breite, pegel, mass = 1, versatz = 0, duenung = () => 0) {
    const { h, n } = this, px = (i) => (i / (n - 1)) * breite, py = (i) => pegel - h[Math.min(n - 1, Math.max(0, i + versatz))] * mass - duenung(px(i))
    x.moveTo(px(0), py(0))
    for (let i = 1; i < n; i++) x.quadraticCurveTo(px(i - 1), py(i - 1), (px(i - 1) + px(i)) / 2, (py(i - 1) + py(i)) / 2)
    x.lineTo(px(n - 1), py(n - 1))
  }
}

// Wasserbecken in einer Fläche. pegel 0…1; bewegt sich nur, solange etwas passiert.
export function Becken(props) {
  const { einstellungen: { aussehen: { stil } } } = useProfil()
  return stil === 'fluessig' ? <Wasserbecken {...props} /> : null          // Wasser gibt es nur im Design «Flüssiges Glas»
}
function Wasserbecken({ pegel = 0.2, unruhig = false, stoss }) {
  const ref = useRef(null), ziel = useRef({}); ziel.current = { pegel, unruhig }
  const wecken = useRef(() => {})
  const { einstellungen: { aussehen: a } } = useProfil()
  useEffect(() => {
    const c = ref.current, x = c.getContext('2d'), w = new Wellen(72)
    let id = 0, letzte = 0, stand = ziel.current.pegel, tempo = 0, B = 0, H = 0, f1 = '', f2 = '', dpr = 1, phase = 1.2
    const ruhig = wenigBewegung()
    const groesse = {
      lesen() { const s = getComputedStyle(document.documentElement); return [c.parentElement?.clientWidth, c.parentElement?.clientHeight, s.getPropertyValue('--fluss1').trim() || '#5bb2cf', s.getPropertyValue('--fluss2').trim() || '#6d94cb'] },
      schreiben([b, h, eins, zwei]) {
        if (!b || !h) return
        dpr = Math.min(2, window.devicePixelRatio || 1); B = b; H = h; f1 = eins; f2 = zwei
        const cb = Math.round(B * dpr), ch = Math.round(H * dpr)
        if (c.width !== cb || c.height !== ch) { c.width = cb; c.height = ch }
        zeichnen()
      },
    }
    const zeichnen = () => {
      if (!B) return
      x.setTransform(dpr, 0, 0, dpr, 0, 0); x.clearRect(0, 0, B, H)
      const y = H - stand * H, hub = Math.min(5, H * 0.035)
      const duenung = (v) => (px) => (Math.sin(px / 74 + phase + v) + 0.6 * Math.sin(px / 41 - phase * 1.4 + v * 2)) * hub * 0.62
      const v = x.createLinearGradient(0, y - 12, B * 0.4, H); v.addColorStop(0, f1); v.addColorStop(1, f2)
      for (const [versatz, mass, deckung, tiefer] of [[9, 0.75, 0.16, -5], [0, 1, 0.26, 0]]) {
        x.globalAlpha = deckung; x.fillStyle = v; x.beginPath(); w.pfad(x, B, y + tiefer, mass, versatz, duenung(versatz)); x.lineTo(B, H); x.lineTo(0, H); x.closePath(); x.fill()
      }
      x.globalAlpha = 0.75; x.strokeStyle = f1; x.lineWidth = 1.5; x.beginPath(); w.pfad(x, B, y, 1, 0, duenung(0)); x.stroke(); x.globalAlpha = 1
    }
    const lauf = (jetzt) => {
      id = 0
      const dt = Math.min(0.05, (jetzt - letzte) / 1000 || 0.016); letzte = jetzt
      const z = ziel.current
      tempo += ((z.pegel - stand) * 46 - tempo * 9) * dt; stand += tempo * dt
      if (z.unruhig) w.stoss(0.5 + 0.42 * Math.sin(jetzt / 640), 34 * dt * Math.sin(jetzt / 210) * 6, 0.09)
      phase += dt * 1.1
      w.schritt(dt); zeichnen()
      if (document.hidden) return
      if (z.unruhig || w.energie > 0.6 || Math.abs(z.pegel - stand) > 0.002 || Math.abs(tempo) > 0.004) id = requestAnimationFrame(lauf)
    }
    const los = () => { if (ruhig) { stand = ziel.current.pegel; zeichnen() } else if (!id) { letzte = performance.now(); id = requestAnimationFrame(lauf) } }
    wecken.current = los
    const neu = () => gemeinsam(groesse)
    const zeiger = (e) => {                                       // der Zeiger berührt das Wasser
      const r = c.getBoundingClientRect(), nah = Math.exp(-(((e.clientY - r.top) / r.height - (1 - stand)) ** 2) * 10)
      if (!ruhig) { w.stoss((e.clientX - r.left) / r.width, Math.max(-60, Math.min(60, (e.movementY || 0) * -3 - Math.abs(e.movementX || 0) * 1.4)) * (0.25 + nah), 0.045); los() }
    }
    const treffen = (e) => { const r = c.getBoundingClientRect(); w.stoss((e.detail.x - r.left) / r.width, -420, 0.06); los() }
    const eltern = c.parentElement, weg = beobachten(eltern, neu)
    neu(); eltern.addEventListener('pointermove', zeiger, { passive: true }); eltern.addEventListener('platsch', treffen); window.addEventListener('aussehen', neu)
    return () => { cancelAnimationFrame(id); weg(); eltern.removeEventListener('pointermove', zeiger); eltern.removeEventListener('platsch', treffen); window.removeEventListener('aussehen', neu) }
  }, [a.bewegung, a.effekte])
  useEffect(() => { wecken.current() }, [pegel, unruhig, stoss])
  return <canvas ref={ref} className="becken" aria-hidden="true" />
}
export const platsch = (el, x) => el?.dispatchEvent(new CustomEvent('platsch', { detail: { x } }))

// ---------------------------------------------------------------------------
//  Glanz: Licht auf Knöpfen folgt dem Zeiger (ein Zuhörer für das ganze Tool)
// ---------------------------------------------------------------------------
let glanzAn = false
export function glanzStarten() {
  if (glanzAn) return
  glanzAn = true
  let ziel = null, x = 0, y = 0, geplant = false
  window.addEventListener('pointermove', (e) => {
    const t = e.target.closest?.('.knopf, .glanz')
    if (!t) { ziel = null; return }
    ziel = t; x = e.clientX; y = e.clientY
    if (geplant) return
    geplant = true
    requestAnimationFrame(() => {
      geplant = false
      if (!ziel) return
      const r = ziel.getBoundingClientRect()
      ziel.style.setProperty('--mx', `${x - r.left}px`); ziel.style.setProperty('--my', `${y - r.top}px`)
    })
  }, { passive: true })
}

// ---------------------------------------------------------------------------
//  Listen: Was die Reihenfolge ändert, fliesst an den neuen Platz (Kinder mit data-k)
// ---------------------------------------------------------------------------
const SANFT = 'linear(0, .067, .212, .381, .542, .68, .79, .871, .929, .968, .991, 1.005, 1.011, 1.013, 1.011, 1.007, 1.003, 1)'
export function useNachruecken(ref) {
  const auftrag = useRef(null)
  if (!auftrag.current) {
    let alt = new Map()
    auftrag.current = {
      lesen() { return ref.current && [...ref.current.querySelectorAll('[data-k]')].map((el) => [el, el.dataset.k, el.offsetLeft, el.offsetTop]) },
      schreiben(neu) {
        if (!neu) return
        const ruhig = wenigBewegung()
        for (const [el, k, x, y] of neu) {
          const a = alt.get(k)
          if (a && !ruhig && Math.abs(a[0] - x) + Math.abs(a[1] - y) > 2) el.animate([{ transform: `translate(${a[0] - x}px, ${a[1] - y}px)` }, { transform: 'none' }], { duration: 480, easing: SANFT })
        }
        alt = new Map(neu.map(([, k, x, y]) => [k, [x, y]]))
      },
    }
  }
  useLayoutEffect(() => {
    if (ref.current && !ref.current.style.position) ref.current.style.position = 'relative'      // Bezugspunkt für offsetLeft/offsetTop
    gemeinsam(auftrag.current)
  })
}
