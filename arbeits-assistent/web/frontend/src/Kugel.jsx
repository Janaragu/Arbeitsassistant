// Die Kugel auf der Startseite zeigt deinen Tag: Mit jeder erledigten Aufgabe steigt das Wasser, und in ihm geht ein warmes Licht
// auf. Ist alles erledigt, leuchtet die ganze Kugel wie eine Lampe. Der Ring hat für jede heute fällige Aufgabe ein Stück.
// Beim Abhaken schwappt es, beim Nachdenken des Assistenten wogt es.
// Gezeichnet auf einer kleinen Fläche (canvas); steht still, wenn sie nicht sichtbar ist oder eine Minute nichts passiert.
import { useEffect, useRef } from 'react'
import { useThema, wenigBewegung } from './anzeige'
import { rgb } from './farben'
import { Wellen } from './fluss'
import { farbenJetzt } from './profil'

const TAU = Math.PI * 2, NACH = 60000
const BLASEN = Array.from({ length: 9 }, (_, i) => ({ x: ((i * 0.618) % 1) * 1.3 - 0.65, tempo: 0.05 + ((i * 0.37) % 1) * 0.07, r: 0.008 + ((i * 0.71) % 1) * 0.013, start: (i * 0.29) % 1 }))
const f = ([r, g, b], a = 1) => `rgba(${r | 0},${g | 0},${b | 0},${a})`
const misch = (a, b, t) => a.map((x, i) => x + (b[i] - x) * t)

export default function Kugel({ gesamt = 0, fertig = 0, denkt = false, groesse = 204 }) {
  const ref = useRef(null)
  const { thema, anzeige } = useThema()
  const ziel = useRef({}); ziel.current = { gesamt, fertig, denkt }
  const wecken = useRef(() => {})

  useEffect(() => {
    const c = ref.current, x = c.getContext('2d'), dpr = Math.min(2, window.devicePixelRatio || 1), S = groesse
    c.width = c.height = Math.round(S * dpr)
    const hell = thema === 'hell', ton = farbenJetzt()
    const kalt1 = rgb(ton?.fluss1 || '#5bb2cf').map((v) => v * 255), kalt2 = rgb(ton?.fuell || '#0e7490').map((v) => v * 255), ring = ton?.akzent || '#0e7490'
    const m = S / 2, R = S * 0.352, RR = S * 0.445, dick = S * 0.026
    const ruhig = wenigBewegung(), w = new Wellen(44)
    const alles = (z) => z.gesamt > 0 && z.fertig >= z.gesamt
    const pegelVon = (z) => (alles(z) ? 1.04 : z.gesamt ? 0.12 + 0.72 * (z.fertig / z.gesamt) : 0.5), waermeVon = (z) => (z.gesamt ? z.fertig / z.gesamt : 0)
    let pegel = ruhig ? pegelVon(ziel.current) : 0.04, tempo = 0, waerme = ruhig ? waermeVon(ziel.current) : 0, glut = ruhig && alles(ziel.current) ? 1 : 0, schwung = 0, zeit = 0, id = 0, pause = 0, letzte = 0, sichtbar = true, alt = ziel.current.fertig, zuletzt = performance.now(), blitz = 0

    const zeichnen = (dt) => {
      const z = ziel.current
      zeit += dt
      if (z.fertig > alt) { w.stoss(0.5, -520, 0.12); blitz = 1 }
      alt = z.fertig
      if (ruhig) { pegel = pegelVon(z); waerme = waermeVon(z); glut = alles(z) ? 1 : 0 } else {
        tempo += ((pegelVon(z) - pegel) * 26 - tempo * 6.2) * dt; pegel += tempo * dt
        waerme += (waermeVon(z) - waerme) * Math.min(1, dt * 2); glut += ((alles(z) ? 1 : 0) - glut) * Math.min(1, dt * 3.2)
        schwung += ((z.denkt ? 1 : 0.16) - schwung) * Math.min(1, dt * 2.5)
        blitz = Math.max(0, blitz - dt * 1.2)
        w.schritt(dt, 1.5)
      }
      const a = kalt1, b = kalt2, grund = glut > 0.5 ? [255, 190, 96] : a
      x.setTransform(dpr, 0, 0, dpr, 0, 0); x.clearRect(0, 0, S, S)

      // Licht, das durch die Kugel auf den Grund fällt
      let v = x.createRadialGradient(m, m + R * 1.02, 0, m, m + R * 1.02, R * 0.95)
      v.addColorStop(0, f(grund, hell ? 0.55 : 0.4)); v.addColorStop(1, f(grund, 0))
      x.save(); x.translate(0, (m + R * 1.02) * 0.74); x.scale(1, 0.26); x.fillStyle = v; x.fillRect(0, 0, S, S * 4); x.restore()

      // Glas hinten
      v = x.createRadialGradient(m - R * 0.3, m - R * 0.42, R * 0.1, m, m, R)
      v.addColorStop(0, hell ? 'rgba(255,255,255,.96)' : 'rgba(255,255,255,.14)'); v.addColorStop(0.7, hell ? 'rgba(255,255,255,.6)' : 'rgba(255,255,255,.05)'); v.addColorStop(1, f(a, hell ? 0.42 : 0.3))
      x.fillStyle = v; x.beginPath(); x.arc(m, m, R, 0, TAU); x.fill()

      // Flüssigkeit
      x.save(); x.beginPath(); x.arc(m, m, R - 1, 0, TAU); x.clip()
      const y0 = m + R - 2 * R * Math.min(1, Math.max(0, pegel)), halb = Math.sqrt(Math.max(0, R * R - (y0 - m) ** 2)), links = m - R, breit = 2 * R
      const hub = (i, versatz) => { const p = i / (w.n - 1); return w.h[i] * 0.13 + (Math.sin(p * 7 + zeit * 1.9 + versatz) + 0.5 * Math.sin(p * 13 - zeit * 2.6 + versatz * 2)) * R * 0.028 * (0.35 + schwung * 2.4) }
      const flaeche = (versatz, dy) => {
        x.beginPath()
        for (let i = 0; i < w.n; i++) { const px = links + (i / (w.n - 1)) * breit, py = y0 + dy - hub(i, versatz); if (i) x.lineTo(px, py); else x.moveTo(px, py) }
        x.lineTo(m + R, m + R + 2); x.lineTo(m - R, m + R + 2); x.closePath()
      }
      const kipp = Math.sin(zeit * 0.9) * R * 0.02 * (0.4 + schwung)
      x.fillStyle = f(misch(a, [255, 255, 255], hell ? 0.35 : 0.1), 0.62); flaeche(2.1, -R * 0.075 + kipp); x.fill()
      // die Oberfläche selbst, von schräg oben gesehen
      v = x.createLinearGradient(0, y0 - R * 0.12, 0, y0 + R * 0.1); v.addColorStop(0, f(misch(a, [255, 255, 255], 0.55), 0.95)); v.addColorStop(1, f(a, 0.9))
      x.fillStyle = v; x.beginPath(); x.ellipse(m, y0 - R * 0.02, halb, R * 0.1 * (halb / R), kipp / R * 0.4, 0, TAU); x.fill()
      v = x.createLinearGradient(0, y0 - R * 0.05, 0, m + R); v.addColorStop(0, f(a, 0.94)); v.addColorStop(0.45, f(misch(a, b, 0.6), 0.96)); v.addColorStop(1, f(b, 1))
      x.fillStyle = v; flaeche(0, R * 0.045); x.fill()
      // Warmes Licht geht im Wasser auf (addiert, damit es leuchtet statt sich braun zu mischen)
      const lx = m + R * 0.18, ly = m + R * (0.95 - 0.35 * waerme), lr = R * (0.55 + 0.75 * waerme)
      x.save(); flaeche(0, R * 0.045); x.clip(); x.globalCompositeOperation = 'screen'
      v = x.createRadialGradient(lx, ly, 0, lx, ly, lr); v.addColorStop(0, waerme > 0.02 ? 'rgba(255,226,160,.95)' : 'rgba(255,255,255,.5)'); v.addColorStop(0.35, waerme > 0.02 ? 'rgba(255,170,70,.6)' : 'rgba(255,255,255,.13)'); v.addColorStop(1, 'rgba(255,150,50,0)')
      x.fillStyle = v; x.fillRect(links, m - R, breit, breit); x.restore()
      if (glut > 0.01) {                                          // alles erledigt: die Kugel ist eine Lampe
        v = x.createRadialGradient(m, m + R * 0.08, 0, m, m, R); v.addColorStop(0, '#FFF9E8'); v.addColorStop(0.42, '#FFE3A3'); v.addColorStop(0.8, '#FFC062'); v.addColorStop(1, '#F3993A')
        x.globalAlpha = glut; x.fillStyle = v; x.fillRect(links, m - R, breit, breit); x.globalAlpha = 1
      }
      if (blitz > 0) { x.globalAlpha = blitz * 0.45; x.fillStyle = '#FFE9BF'; x.fillRect(links, m - R, breit, breit); x.globalAlpha = 1 }
      // Luftblasen steigen auf
      if (!ruhig && glut < 0.3) for (const q of BLASEN) {
        const p = (q.start + zeit * q.tempo * (0.7 + schwung * 1.6)) % 1, py = m + R - p * (m + R - y0) , px = m + (q.x + Math.sin(zeit * 1.3 + q.start * 20) * 0.05) * R
        if (py > y0 + R * 0.09) { x.fillStyle = `rgba(255,255,255,${0.5 * Math.sin(p * Math.PI)})`; x.beginPath(); x.arc(px, py, q.r * S, 0, TAU); x.fill() }
      }
      x.restore()

      // Glas vorn: heller Rand, Glanzlicht oben links, Gegenlicht unten rechts
      v = x.createLinearGradient(m - R, m - R, m + R, m + R); v.addColorStop(0, 'rgba(255,255,255,.95)'); v.addColorStop(0.42, 'rgba(255,255,255,.12)'); v.addColorStop(0.62, 'rgba(255,255,255,.08)'); v.addColorStop(1, 'rgba(255,255,255,.7)')
      x.strokeStyle = v; x.lineWidth = 1.6; x.beginPath(); x.arc(m, m, R - 0.8, 0, TAU); x.stroke()
      x.strokeStyle = f(b, hell ? 0.3 : 0.45); x.lineWidth = 0.8; x.beginPath(); x.arc(m, m, R + 0.2, 0, TAU); x.stroke()
      x.save(); x.translate(m - R * 0.42, m - R * 0.56); x.rotate(-0.72)
      v = x.createRadialGradient(0, 0, 0, 0, 0, R * 0.34); v.addColorStop(0, `rgba(255,255,255,${hell ? 1 : 0.8})`); v.addColorStop(1, 'rgba(255,255,255,0)')
      x.scale(1, 0.48); x.fillStyle = v; x.beginPath(); x.arc(0, 0, R * 0.34, 0, TAU); x.fill(); x.restore()
      x.lineCap = 'round'; x.strokeStyle = 'rgba(255,255,255,.75)'; x.lineWidth = S * 0.012; x.beginPath(); x.arc(m, m, R * 0.86, 0.22 * Math.PI, 0.36 * Math.PI); x.stroke()

      // Ring: ein Stück pro Aufgabe (viele Aufgaben: durchgehend)
      if (glut > 0.01) { v = x.createRadialGradient(m, m, R * 0.96, m, m, S / 2); v.addColorStop(0, `rgba(255,190,90,${0.5 * glut})`); v.addColorStop(1, 'rgba(255,190,90,0)'); x.fillStyle = v; x.beginPath(); x.arc(m, m, S / 2, 0, TAU); x.arc(m, m, R, 0, TAU, true); x.fill() }
      const n = z.gesamt, voll = (von, bis, fertigTeil) => {
        x.beginPath(); x.arc(m, m, RR, von - Math.PI / 2, bis - Math.PI / 2); x.lineWidth = dick
        x.strokeStyle = fertigTeil ? '#F2A43A' : ring; x.globalAlpha = fertigTeil ? 1 : hell ? 0.34 : 0.42; x.stroke(); x.globalAlpha = 1
      }
      if (n > 0 && n <= 24) {
        const luecke = n === 1 ? 0 : Math.min(0.17, 1.4 / n) + dick / RR
        for (let i = 0; i < n; i++) voll((i / n) * TAU + luecke / 2, ((i + 1) / n) * TAU - luecke / 2 - (n === 1 ? 0.0001 : 0), i < z.fertig)
      } else { voll(0, TAU - 0.0001, false); if (n && z.fertig) voll(0, TAU * (z.fertig / n), true) }
    }
    const lauf = (jetzt) => {
      id = 0
      if (!sichtbar || document.hidden || (jetzt - zuletzt > NACH && !ziel.current.denkt)) return
      const dt = (jetzt - letzte) / 1000
      const lebhaft = Math.abs(tempo) > 0.01 || blitz > 0 || w.energie > 3 || ziel.current.denkt        // ruhiges Wasser braucht nur 30 Bilder pro Sekunde
      letzte = jetzt; zeichnen(Math.min(0.05, dt))
      if (lebhaft) id = requestAnimationFrame(lauf); else pause = setTimeout(() => { pause = 0; id = requestAnimationFrame(lauf) }, 22)
    }
    const los = () => { zuletzt = performance.now(); if (ruhig) zeichnen(0); else if (!id && !pause) { letzte = zuletzt; id = requestAnimationFrame(lauf) } }
    wecken.current = los
    const zeiger = (e) => { const r = c.getBoundingClientRect(); w.stoss((e.clientX - r.left - S * 0.148) / (S * 0.704), Math.max(-90, Math.min(90, (e.movementY || 0) * -6 - Math.abs(e.movementX || 0) * 3)), 0.08); los() }
    const io = new IntersectionObserver(([e]) => { sichtbar = e.isIntersecting; if (sichtbar) los() }); io.observe(c)
    zeichnen(0); los()
    if (!ruhig) c.addEventListener('pointermove', zeiger, { passive: true })
    window.addEventListener('pointermove', los, { passive: true }); document.addEventListener('visibilitychange', los)
    return () => { cancelAnimationFrame(id); clearTimeout(pause); io.disconnect(); c.removeEventListener('pointermove', zeiger); window.removeEventListener('pointermove', los); document.removeEventListener('visibilitychange', los) }
  }, [groesse, thema, anzeige.akzent, anzeige.effekte, anzeige.bewegung])
  useEffect(() => { wecken.current() }, [gesamt, fertig, denkt])

  return <canvas ref={ref} className="kugel" style={{ width: groesse, height: groesse }} aria-hidden="true" />
}
