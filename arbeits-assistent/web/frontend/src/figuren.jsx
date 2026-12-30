// Das Bild deines Tages in den anderen Designs: Mit jeder erledigten Aufgabe ändert es sich (die Wasserkugel von «Flüssiges Glas» steht in Kugel.jsx).
// Alles ist SVG oder CSS (stile/<key>.css); --anteil sagt, wie viel vom Heutigen erledigt ist: 0 bis 1.
import { useEffect, useMemo, useState } from 'react'
import { createPortal } from 'react-dom'
import { ausOklch, zuOklch } from './farben'
import { useProfil } from './profil'
import { useThema } from './anzeige'
import { usePlatz } from './ui'

const breitGenug = (platz) => platz === 'weit' || platz === 'sehr-weit'
// Grosse Bilder reichen über die ganze Seite: Sie hängen am Gerüst, nicht in der Spalte
const AmGeruest = ({ children }) => { const ort = document.querySelector('.app'); return ort ? createPortal(children, ort) : null }

// --- Lichtraum: Ein Dimmer dreht auf ------------------------------------------------------------
const Dimmer = () => <div className="dimmer"><i /></div>

// --- Abfahrtstafel: die Bahnhofsuhr zeigt die echte Zeit ----------------------------------------
function Uhr() {
  const [jetzt, setJetzt] = useState(() => new Date())
  useEffect(() => { const t = setInterval(() => setJetzt(new Date()), 10000); return () => clearInterval(t) }, [])
  const m = jetzt.getMinutes(), h = jetzt.getHours() % 12
  return (
    <svg viewBox="-50 -50 100 100" style={{ filter: 'drop-shadow(0 .5rem .5rem rgba(12,40,44,.4))' }}>
      <circle r="49" fill="var(--email)" /><circle r="42.5" fill="#FBFDFC" />
      <g fill="#14302F">{Array.from({ length: 12 }, (_, i) => { const w = (i * Math.PI) / 6; return <circle key={i} cx={(35 * Math.sin(w)).toFixed(1)} cy={(-35 * Math.cos(w)).toFixed(1)} r={i % 3 ? 1.6 : 3} /> })}</g>
      <g stroke="#14302F" strokeLinecap="round"><line y1="5" y2="-19" strokeWidth="5.5" transform={`rotate(${h * 30 + m / 2})`} /><line y1="6" y2="-31" strokeWidth="3.6" transform={`rotate(${m * 6})`} /></g>
      <circle r="4" fill="#E0A100" />
    </svg>
  )
}

// --- Schaltplan: Die Lampe wird mit jedem geschlossenen Schalter heller --------------------------
const Lampe = ({ anteil }) => (
  <svg viewBox="0 0 118 118" fill="none" stroke="var(--strich)" strokeWidth="3.2">
    <circle cx="59" cy="59" r="86" fill="url(#lampenlicht)" stroke="none" style={{ opacity: anteil, transition: 'opacity .8s' }} />
    <defs><radialGradient id="lampenlicht"><stop offset="0" stopColor="#FFBE3C" stopOpacity=".95" /><stop offset=".5" stopColor="#FFC450" stopOpacity=".4" /><stop offset="1" stopColor="#FFCD6E" stopOpacity="0" /></radialGradient></defs>
    <path d="M-10 59H18M100 59h28" />
    <circle cx="59" cy="59" r="41" style={{ fill: `color-mix(in srgb, #FFC861 ${Math.round(anteil * 100)}%, var(--karte-voll))`, transition: 'fill .6s' }} />
    <path d="M30 30l58 58M88 30L30 88" />
  </svg>
)

// --- Papier und Stempel: das heutige Datum als Stempel --------------------------------------------
const Stempel = ({ fertig }) => {
  const d = new Date()
  return <div className="datumsstempel"><span key={fertig}><small>{d.toLocaleDateString('de-CH', { weekday: 'long' })}</small><b>{d.toLocaleDateString('de-CH', { day: 'numeric', month: 'short', year: 'numeric' }).replace(/\.(?=\s\d{4})/, '')}</b><small>{fertig ? `${fertig} erledigt` : 'Eingang'}</small></span></div>
}

// --- Plakat: Eine riesige Zahl zählt herunter -----------------------------------------------------
function Flaeche({ gesamt, fertig }) {
  const offen = gesamt - fertig, gezeigt = Math.min(offen, 99)
  return (
    <div className="plakat-flaeche" aria-hidden="true">
      <p>{offen ? (offen === 1 ? 'Eine Sache für heute' : 'Sachen für heute') : fertig ? 'Alles erledigt' : 'Heute ist nichts dringend'}</p>
      <div className={`ziffer ${gezeigt > 9 ? 'zweistellig' : ''}`}><span style={{ transform: `translateY(${-gezeigt}em)` }}>{Array.from({ length: Math.max(gesamt, gezeigt, 9) + 1 }, (_, i) => <i key={i}>{i}</i>)}</span></div>
    </div>
  )
}

// --- Futuristisch: Rahmen im Raum, mit jedem Erledigten öffnet sich der Blick -----------------------
const Tunnel = ({ anteil, denkt }) => (
  <div className={`tunnel figur-voll ${denkt ? 'denkt' : ''}`}>
    <svg viewBox="-100 -100 200 200">
      <defs><linearGradient id="schiller-kante" x1="0" y1="0" x2="1" y2="1">{['--s1', '--s2', '--s3', '--s4'].map((s, i) => <stop key={s} offset={i / 3} style={{ stopColor: `var(${s})` }} />)}</linearGradient></defs>
      {Array.from({ length: 8 }, (_, i) => {
        const z = i + 0.55, s = 1 / (0.42 + z * (0.5 - 0.3 * anteil)) / 1.42
        return <rect key={i} x="-100" y="-74" width="200" height="148" rx="38" vectorEffect="non-scaling-stroke" strokeWidth={2.6 - i * 0.2} style={{ transform: `scale(${s.toFixed(3)}) rotate(${(i * 3.2 * (1 - anteil)).toFixed(1)}deg)`, opacity: Math.max(0.12, 1 - i * 0.115), transitionDelay: `${i * 40}ms` }} />
      })}
      <circle r={6 + 20 * anteil} fill="url(#schiller-kante)" style={{ transition: 'r .9s cubic-bezier(.2,.85,.25,1)' }} />
    </svg>
  </div>
)

// --- Ästhetisch: Eine Blüte geht auf ----------------------------------------------------------------
const KREISE = [
  { n: 12, gross: [1, 1.08, 1.1, 1.12], breit: [0.82, 1, 1, 1], weit: [196, 360, 360, 360], deck: 0.88 },
  { n: 10, gross: [0.8, 0.82, 0.82, 0.84], breit: [0.6, 0.72, 1, 1], weit: [92, 170, 360, 360], deck: 0.78 },
  { n: 8, gross: [0.6, 0.6, 0.58, 0.56], breit: [0.46, 0.52, 0.66, 1], weit: [40, 76, 170, 360], deck: 0.84 }]
// Farben der drei Blattkreise [Helligkeit, Buntheit, Farbton neben der eigenen Farbe], von der Mitte nach aussen
const BLATTFARBEN = [[[0.51, 0.19, 0], [0.69, 0.16, -2], [0.88, 0.055, 2]], [[0.54, 0.18, 14], [0.74, 0.135, 27], [0.9, 0.055, 48]], [[0.63, 0.165, 38], [0.83, 0.125, 63], [0.92, 0.08, 80]]]
function Bluete({ anteil, gross }) {
  const { thema, anzeige: { akzent } } = useThema()
  const farben = useMemo(() => {
    const [, C, h] = zuOklch(akzent), k = Math.min(1.05, C / 0.17), hell = thema === 'hell'
    return BLATTFARBEN.map((kreis) => kreis.map(([l, c, d]) => ausOklch(hell ? l : l * 0.8 - 0.03, c * k, (h + d + 360) % 360)))
  }, [akzent, thema])
  const s = anteil * 3, i0 = Math.min(2, Math.floor(s)), t = s - i0, wert = (l) => l[i0] + (l[i0 + 1] - l[i0]) * t
  const blaetter = KREISE.flatMap((k, e) => Array.from({ length: k.n }, (_, i) => {
    const w = wert(k.weit), g = wert(k.gross)
    return <use key={`${e}${i}`} className="bl-blatt" href="#bl-p" fill={`url(#bl-${e})`} opacity={k.deck} style={{ transform: `rotate(${(-w / 2 + ((i + 0.5) * w) / k.n + e * 9).toFixed(1)}deg) scale(${(g * wert(k.breit) * 0.98).toFixed(3)}, ${g.toFixed(3)})`, transitionDelay: `${i * 30 + e * 70}ms` }} />
  }))
  return (
    <svg viewBox={gross ? '0 0 660 820' : '-300 -300 600 600'} preserveAspectRatio={gross ? 'xMaxYMax meet' : 'xMidYMid meet'}>
      <defs>
        {farben.map((f, e) => <linearGradient key={e} id={`bl-${e}`} x1="0" y1="1" x2="0" y2="0">{f.map((x, i) => <stop key={i} offset={[0, 0.47, 1][i]} stopColor={x} />)}</linearGradient>)}
        <linearGradient id="bl-g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stopColor={thema === 'hell' ? '#8FB7A6' : '#4C7C6E'} /><stop offset="1" stopColor={thema === 'hell' ? '#3F6F66' : '#1F4640'} /></linearGradient>
        <path id="bl-p" d="M0 0C-26 -34 -66 -112 -52 -188C-46 -226 -20 -250 0 -262C20 -250 46 -226 52 -188C66 -112 26 -34 0 0Z" />
      </defs>
      <g className={gross ? 'pflanze' : undefined}>
        {gross && <g className="stiel">
          <path d="M352 372C372 520 318 640 330 840" fill="none" stroke={thema === 'hell' ? '#5E8F80' : '#3B6A5E'} strokeWidth="9" strokeLinecap="round" />
          <path d="M334 742C250 720 168 640 138 524C236 548 322 620 334 742Z" fill="url(#bl-g)" opacity=".92" /><path d="M334 742C286 650 220 582 138 524" fill="none" stroke="#DDEBE4" strokeWidth="1.6" opacity=".6" />
          <path d="M330 690C392 640 486 612 588 640C530 716 424 748 330 690Z" fill="url(#bl-g)" opacity=".86" /><path d="M330 690C420 668 500 650 588 640" fill="none" stroke="#DDEBE4" strokeWidth="1.6" opacity=".6" />
        </g>}
        <g transform={gross ? 'translate(352 366) scale(1 .94)' : undefined} style={{ isolation: 'isolate' }}>
          {blaetter}
          <g className="faden" style={{ transform: `scale(${wert([0.2, 0.3, 0.55, 1]).toFixed(2)})`, opacity: anteil > 0.6 ? 1 : 0 }}>
            <circle r="25" fill={farben[2][0]} />
            {Array.from({ length: 22 }, (_, i) => { const y = -(38 + ((i * 7) % 5) * 5); return <g key={i} transform={`rotate(${((i * 360) / 22).toFixed(1)})`}><path d={`M0 -18V${y}`} stroke={farben[2][0]} strokeWidth="1.6" /><circle cy={y} r="4" fill="#FFC23D" /></g> })}
          </g>
        </g>
      </g>
    </svg>
  )
}

// --- Effizient: Für jede Aufgabe von heute eine Taste, gedrückt heisst erledigt ------------------------
function Tastenblock({ gesamt, fertig }) {
  const tasten = Math.max(3, Math.min(9, gesamt)), zu = gesamt > 9 ? Math.floor((fertig / gesamt) * 9) : fertig
  return <div className="tastenblock">{Array.from({ length: tasten }, (_, i) => <i key={i} className={i < zu ? 'zu' : i < gesamt ? '' : 'frei'} />)}</div>
}

export default function Figur({ stil, gesamt = 0, fertig = 0, denkt }) {
  const { einstellungen: { aussehen: { bewegung } } } = useProfil()
  const platz = usePlatz()
  const ziel = gesamt ? fertig / gesamt : 1                              // nichts dringend: ein schöner Tag, das Bild ist fertig
  const [anteil, setAnteil] = useState(bewegung === 'wenig' ? ziel : 0)     // beim Öffnen läuft das Bild einmal bis zum Stand von heute
  useEffect(() => { const t = requestAnimationFrame(() => setAnteil(ziel)); return () => cancelAnimationFrame(t) }, [ziel])
  const mass = { '--anteil': anteil }
  if (stil === 'plakat') return platz === 'eng' ? <Flaeche {...{ gesamt, fertig }} /> : <AmGeruest><Flaeche {...{ gesamt, fertig }} /></AmGeruest>
  if (stil === 'bluete') return breitGenug(platz) ? <AmGeruest><div className="blume" aria-hidden="true"><Bluete anteil={anteil} gross /></div></AmGeruest> : <span className="blume" aria-hidden="true"><Bluete anteil={anteil} /></span>
  if (stil === 'effizient') return <Tastenblock gesamt={gesamt} fertig={fertig} />
  return (
    <div className="figur" style={mass} aria-hidden="true">
      {stil === 'lichtraum' ? <Dimmer /> : stil === 'tafel' ? <Uhr /> : stil === 'schaltplan' ? <Lampe anteil={anteil} /> : stil === 'papier' ? <Stempel fertig={fertig} /> : stil === 'futur' ? <Tunnel anteil={anteil} denkt={denkt} /> : null}
    </div>
  )
}
