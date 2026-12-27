// Die KI-Kugel auf der Startseite: Sie zeigt deinen Tag.
// Der Ring hat für jede heute fällige Aufgabe ein Stück. Jede erledigte Aufgabe schaltet ein Stück Ring und einen
// Teil der Lichtpunkte auf Warmweiss. Gezeichnet auf einer Fläche (canvas) statt mit hunderten Elementen – läuft
// flüssig und steht still, wenn sie nicht sichtbar ist oder «Weniger Bewegung» gewählt ist.
import { useEffect, useRef } from 'react'
import { useThema, wenigBewegung } from './anzeige'

const ANZAHL = 420, WARM = [255, 206, 138], TAU = Math.PI * 2

const PUNKTE = Array.from({ length: ANZAHL }, (_, i) => {
  const y = 1 - (2 * (i + 0.5)) / ANZAHL, r = Math.sqrt(1 - y * y), phi = i * Math.PI * (3 - Math.sqrt(5)), t = (y + 1) / 2
  return { x: Math.cos(phi) * r, y, z: Math.sin(phi) * r, kalt: [120 - 82 * (1 - t), 238 - 118 * (1 - t), 255], schwelle: ((i * 0.6180339887) % 1) }
})

// Weicher Lichtpunkt als kleines Bild (viel schneller als Schatten bei jedem Punkt)
function lichtBild([r, g, b]) {
  const c = document.createElement('canvas'); c.width = c.height = 32
  const x = c.getContext('2d'), v = x.createRadialGradient(16, 16, 0, 16, 16, 16)
  v.addColorStop(0, `rgba(${r | 0},${g | 0},${b | 0},1)`); v.addColorStop(0.22, `rgba(${r | 0},${g | 0},${b | 0},.9)`)
  v.addColorStop(0.42, `rgba(${r | 0},${g | 0},${b | 0},.22)`); v.addColorStop(1, `rgba(${r | 0},${g | 0},${b | 0},0)`)
  x.fillStyle = v; x.fillRect(0, 0, 32, 32)
  return c
}

export default function Kugel({ gesamt = 0, fertig = 0, denkt = false, groesse = 188 }) {
  const ref = useRef(null)
  const { thema } = useThema()
  const ziel = useRef({}); ziel.current = { gesamt, fertig, denkt }

  useEffect(() => {
    const c = ref.current, x = c.getContext('2d')
    const dpr = Math.min(2, window.devicePixelRatio || 1), S = groesse * dpr
    c.width = c.height = S
    const kalt = Array.from({ length: 8 }, (_, i) => lichtBild(PUNKTE[Math.floor((i + 0.5) / 8 * ANZAHL)].kalt)), warm = lichtBild(WARM)
    const m = S / 2, rk = S * 0.35, rr = S * 0.438, dick = Math.max(3 * dpr, S * 0.021), neig = -0.28
    const ruhig = wenigBewegung()
    const anteilVon = (z) => (z.gesamt ? z.fertig / z.gesamt : 0)
    let anteil = ruhig ? anteilVon(ziel.current) : 0, winkel = 0.6, tempo = 0.45, letzte = 0, id = 0, sichtbar = true, puls = 0, alt = ziel.current.fertig

    const zeichnen = (jetzt) => {
      const z = ziel.current, dt = Math.min(0.1, (jetzt - letzte) / 1000 || 0); letzte = jetzt
      if (z.fertig > alt) puls = 1
      alt = z.fertig
      anteil += (anteilVon(z) - anteil) * Math.min(1, dt * 2.6)
      puls = Math.max(0, puls - dt * 1.1)
      tempo += ((z.denkt ? 2.6 : 0.45) - tempo) * Math.min(1, dt * 3)
      winkel += tempo * dt
      x.clearRect(0, 0, S, S)
      // Kern: dunkles Glas, damit die Lichter in Hell und Dunkel leuchten
      const kern = x.createRadialGradient(m, m * 0.86, 0, m, m, S * 0.415)
      kern.addColorStop(0, '#0F3A57'); kern.addColorStop(0.72, '#081A2C'); kern.addColorStop(1, '#061322')
      x.fillStyle = kern; x.beginPath(); x.arc(m, m, S * 0.412, 0, TAU); x.fill()
      if (puls > 0) {
        x.globalAlpha = puls * 0.5
        const g = x.createRadialGradient(m, m, 0, m, m, S * 0.41); g.addColorStop(0, 'rgba(255,214,150,.9)'); g.addColorStop(1, 'rgba(255,190,110,0)')
        x.fillStyle = g; x.beginPath(); x.arc(m, m, S * 0.41, 0, TAU); x.fill(); x.globalAlpha = 1
      }
      // Punkte
      const sw = Math.sin(winkel), cw = Math.cos(winkel), sn = Math.sin(neig), cn = Math.cos(neig)
      x.globalCompositeOperation = 'lighter'
      for (let i = 0; i < ANZAHL; i++) {
        const p = PUNKTE[i], px = p.x * cw + p.z * sw, pz = -p.x * sw + p.z * cw, py = p.y * cn - pz * sn, pt = p.y * sn + pz * cn
        const tiefe = (pt + 1) / 2, an = p.schwelle < anteil, g = (an ? 5.6 : 4.3) * dpr * (0.72 + 0.5 * tiefe) * (groesse / 188)
        x.globalAlpha = (0.24 + 0.76 * tiefe) * (z.denkt ? 0.75 + 0.25 * Math.sin(jetzt / 160 + i) : 1)
        x.drawImage(an ? warm : kalt[Math.floor(i / ANZAHL * 8)], m + px * rk - g, m - py * rk - g, g * 2, g * 2)
      }
      x.globalCompositeOperation = 'source-over'; x.globalAlpha = 1
      // Ring: ein Stück pro Aufgabe (viele Aufgaben: durchgehend)
      const n = z.gesamt, stueck = n > 0 && n <= 24
      x.lineCap = 'round'; x.lineWidth = dick
      const farbe = x.createLinearGradient(0, 0, S, S); farbe.addColorStop(0, '#67E8F9'); farbe.addColorStop(0.55, '#38BDF8'); farbe.addColorStop(1, '#2563EB')
      const bogen = (a, b, licht, stark) => {
        x.beginPath(); x.arc(m, m, rr, a - Math.PI / 2, b - Math.PI / 2)
        x.strokeStyle = licht ? '#FFC877' : farbe; x.globalAlpha = stark
        x.shadowColor = licht ? 'rgba(255,184,92,.95)' : 'rgba(34,211,238,.75)'; x.shadowBlur = (licht ? 12 : 8) * dpr
        x.stroke(); x.shadowBlur = 0; x.globalAlpha = 1
      }
      if (!n) bogen(0, TAU - 0.0001, false, 1)
      else if (stueck) {
        const luecke = n === 1 ? 0 : Math.min(0.17, 1.4 / n) + dick / rr
        for (let i = 0; i < n; i++) bogen((i / n) * TAU + luecke / 2, ((i + 1) / n) * TAU - luecke / 2 - (n === 1 ? 0.0001 : 0), i < z.fertig, i < z.fertig ? 1 : 0.62)
      } else { bogen(0, TAU - 0.0001, false, 0.4); if (anteil > 0.004) bogen(0, TAU * anteil, true, 1) }
    }
    const lauf = (jetzt) => { id = requestAnimationFrame(lauf); if (!sichtbar || document.hidden || jetzt - letzte < 30) return; zeichnen(jetzt) }
    if (ruhig) { zeichnen(performance.now()); return undefined }
    const io = new IntersectionObserver(([e]) => { sichtbar = e.isIntersecting }); io.observe(c)
    id = requestAnimationFrame(lauf)
    return () => { cancelAnimationFrame(id); io.disconnect() }
  }, [groesse, thema, denkt && wenigBewegung(), wenigBewegung() && `${gesamt}/${fertig}`]) // eslint-disable-line react-hooks/exhaustive-deps

  return <canvas ref={ref} className="kugel" style={{ width: groesse, height: groesse }} aria-hidden="true" />
}
