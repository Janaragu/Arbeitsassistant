// Anzeige nach Wunsch: Hell/Dunkel/wie Windows, Schriftgrösse, starker Kontrast, weniger Bewegung.
// Gespeichert nur in diesem Browser. index.html setzt alles schon vor dem ersten Zeichnen (kein Aufblitzen).
import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import { flushSync } from 'react-dom'
import { Check, Monitor, Moon, Sun } from 'lucide-react'

const FARBEN = {
  dunkel: { start: '#6FE3F5', mail: '#9DBBFF', aufgaben: '#6FE3F5', preisliste: '#FFB86B', vergleich: '#FBC75A', tabelle: '#5EEAD4',
    artikel: '#A8C1FF', praesentation: '#C9BBFF', wissen: '#62E08F', trends: '#F7A3CF', einstellungen: '#C6CDD9' },
  hell: { start: '#0B6478', mail: '#1D4ED8', aufgaben: '#0B6478', preisliste: '#B23C0C', vergleich: '#8F4700', tabelle: '#0F6A62',
    artikel: '#3F37C2', praesentation: '#5B21B6', wissen: '#116530', trends: '#A8145A', einstellungen: '#3D485A' },
}
export const SCHRIFTEN = [['normal', 'Normal'], ['gross', 'Gross'], ['sehr-gross', 'Sehr gross']]
const START = { thema: 'auto', schrift: 'normal', kontrast: 'normal', bewegung: 'normal' }

const lesen = () => Object.fromEntries(Object.entries(START).map(([k, v]) => {
  try { return [k, localStorage.getItem(k) || v] } catch (e) { return [k, v] }
}))
const windowsHell = () => window.matchMedia?.('(prefers-color-scheme: light)').matches
const aufloesen = (thema) => (thema === 'auto' ? (windowsHell() ? 'hell' : 'dunkel') : thema)
export const wenigBewegung = () => document.documentElement.dataset.bewegung === 'wenig'
  || window.matchMedia?.('(prefers-reduced-motion: reduce)').matches

const AnzeigeKontext = createContext({ thema: 'dunkel', farbe: (k) => FARBEN.dunkel[k], anzeige: START, setzen: () => {} })
export const useThema = () => useContext(AnzeigeKontext)

export function AnzeigeAnbieter({ children }) {
  const [anzeige, setAnzeige] = useState(lesen)
  const [thema, setThema] = useState(() => aufloesen(lesen().thema))

  const anwenden = useCallback((neu) => {
    const d = document.documentElement.dataset
    d.thema = aufloesen(neu.thema); d.schrift = neu.schrift; d.kontrast = neu.kontrast; d.bewegung = neu.bewegung
    setAnzeige(neu); setThema(d.thema)
    try { Object.entries(neu).forEach(([k, v]) => localStorage.setItem(k, v)) } catch (e) { /* egal */ }
  }, [])

  // Lichtschalter: das neue Licht breitet sich vom Schalter her aus
  const setzen = useCallback((aenderung, ereignis) => {
    const neu = { ...anzeige, ...aenderung }
    const wechsel = aenderung.thema && aufloesen(neu.thema) !== thema
    if (!wechsel || !document.startViewTransition || wenigBewegung()) { anwenden(neu); return }
    const r = ereignis?.currentTarget?.getBoundingClientRect?.()
    const x = r ? r.left + r.width / 2 : window.innerWidth / 2, y = r ? r.top + r.height / 2 : window.innerHeight / 2
    const radius = Math.hypot(Math.max(x, window.innerWidth - x), Math.max(y, window.innerHeight - y))
    const uebergang = document.startViewTransition(() => flushSync(() => anwenden(neu)))
    uebergang.ready.then(() => document.documentElement.animate(
      { clipPath: [`circle(0px at ${x}px ${y}px)`, `circle(${radius}px at ${x}px ${y}px)`] },
      { duration: 550, easing: 'cubic-bezier(.3,.7,.2,1)', pseudoElement: '::view-transition-new(root)' })).catch(() => {})
  }, [anzeige, thema, anwenden])

  // «Wie Windows»: mitgehen, wenn Windows umschaltet
  useEffect(() => {
    const m = window.matchMedia?.('(prefers-color-scheme: light)')
    if (!m || anzeige.thema !== 'auto') return undefined
    const wechsel = () => anwenden(anzeige)
    m.addEventListener('change', wechsel)
    return () => m.removeEventListener('change', wechsel)
  }, [anzeige, anwenden])

  const wert = useMemo(() => ({ thema, farbe: (k) => FARBEN[thema][k], anzeige, setzen }), [thema, anzeige, setzen])
  return <AnzeigeKontext.Provider value={wert}>{children}</AnzeigeKontext.Provider>
}

function Wahl({ an, onClick, icon: Icon, titel, text, probe }) {
  return (
    <button type="button" className={`wahl ${an ? 'an' : ''}`} aria-pressed={an} onClick={onClick}>
      {Icon && <Icon size={22} aria-hidden="true" />}
      {probe && <span className="wahl-probe" style={{ fontSize: probe }} aria-hidden="true">Aa</span>}
      <span><b>{titel}</b>{text && <small>{text}</small>}</span>
      {an && <Check className="wahl-haken" size={18} aria-hidden="true" />}
    </button>
  )
}

// Die Auswahl selbst – im Fenster «Anzeige» und auf der Seite «Einstellungen»
export function AnzeigeWahl() {
  const { anzeige, setzen } = useThema()
  return (
    <div className="spalte" style={{ gap: '1.5rem' }}>
      <section>
        <h3 className="unter-titel">Schriftgrösse</h3>
        <div className="wahl-reihe">
          {SCHRIFTEN.map(([k, name], i) => (
            <Wahl key={k} an={anzeige.schrift === k} onClick={() => setzen({ schrift: k })} titel={name} probe={['18px', '23px', '28px'][i]} />
          ))}
        </div>
        <p className="leise" style={{ margin: '.75rem 0 0' }}>So gross wird der Text im ganzen Tool angezeigt.</p>
      </section>
      <section>
        <h3 className="unter-titel">Helligkeit</h3>
        <div className="wahl-reihe">
          <Wahl an={anzeige.thema === 'hell'} onClick={(e) => setzen({ thema: 'hell' }, e)} icon={Sun} titel="Hell" text="für helle Räume" />
          <Wahl an={anzeige.thema === 'dunkel'} onClick={(e) => setzen({ thema: 'dunkel' }, e)} icon={Moon} titel="Dunkel" text="schont die Augen am Abend" />
          <Wahl an={anzeige.thema === 'auto'} onClick={(e) => setzen({ thema: 'auto' }, e)} icon={Monitor} titel="Wie Windows" text="wechselt automatisch mit" />
        </div>
      </section>
      <section>
        <h3 className="unter-titel">Noch besser lesbar</h3>
        <div className="spalte" style={{ gap: '.25rem' }}>
          <label className="schalter"><input type="checkbox" role="switch" checked={anzeige.kontrast === 'stark'} onChange={(e) => setzen({ kontrast: e.target.checked ? 'stark' : 'normal' })} />
            <span className="bahn" /><span>Starker Kontrast <span className="sehr-leise">– kräftigere Schrift und Ränder</span></span></label>
          <label className="schalter"><input type="checkbox" role="switch" checked={anzeige.bewegung === 'wenig'} onChange={(e) => setzen({ bewegung: e.target.checked ? 'wenig' : 'normal' })} />
            <span className="bahn" /><span>Weniger Bewegung <span className="sehr-leise">– keine Animationen</span></span></label>
        </div>
      </section>
    </div>
  )
}
