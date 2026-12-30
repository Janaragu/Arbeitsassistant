// Gerüst: oben links das Kästchen mit den Tools, in der Mitte die drei Wege (Chat, Was steht an, Trends), rechts die KI und die Person.
// Darunter die Seite. Chat, «Was steht an» und Trends füllen das ganze Fenster, die Tools sind normale Seiten zum Scrollen.
import { memo, useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react'
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { WifiOff } from 'lucide-react'
import { get } from './api'
import { useDaten, useSeitenAblage } from './ui'
import { AussehenFenster } from './anzeige'
import { useProfil } from './profil'
import { Tropfen } from './fluss'
import { dateienAus, dateienNehmen, useArbeitet } from './gespraech'
import Wasser, { welle } from './wasser'
import Absturz from './Absturz'
import Kaestchen, { Punkte } from './Kaestchen'
import KiStand from './KiStand'
import PersonMenue from './PersonMenue'
import Suche from './Suche'
import { useTasten } from './tasten'
import { WEGE, vorladen } from './menue'

function Weg({ s, zahl, ruhig, titel }) {
  const chat = s.pfad === '/', arbeitet = useArbeitet()
  return (
    <NavLink to={s.pfad} end className={({ isActive }) => `weg ${isActive ? 'an' : ''}`} title={titel} onPointerEnter={() => vorladen(s.pfad)} onFocus={() => vorladen(s.pfad)}>
      <s.icon size={20} aria-hidden="true" /><span className="txt">{s.name}</span><kbd className="taste" aria-hidden="true">{s.taste}</kbd>
      {zahl > 0 && <span className={`zahl-m ${ruhig ? 'ruhig' : ''}`}>{zahl}</span>}
      {chat && arbeitet === 'arbeitet' && <span className="dreher" aria-label="Der Assistent arbeitet" />}
      {chat && arbeitet === 'neu' && <span className="punkt-neu" aria-label="Neue Antwort" />}
    </NavLink>
  )
}

const Verbindung = memo(function Verbindung() {
  const [weg, setWeg] = useState(false)
  useEffect(() => {
    const aus = () => setWeg(true), an = () => setWeg(false)
    window.addEventListener('verbindung-weg', aus); window.addEventListener('verbindung-da', an)
    return () => { window.removeEventListener('verbindung-weg', aus); window.removeEventListener('verbindung-da', an) }
  }, [])
  useEffect(() => {
    if (!weg) return undefined
    const t = setInterval(async () => {
      try { if ((await fetch('/api/app')).ok) window.dispatchEvent(new Event('verbindung-da')) } catch (e) { /* noch weg */ }
    }, 3000)
    return () => clearInterval(t)
  }, [weg])
  if (!weg) return null
  return <div className="verbindung" role="alert"><WifiOff size={21} aria-hidden="true" /><span>Das Tool läuft gerade nicht. Bitte das Desktop-Symbol (start.bat) nochmals starten. Diese Seite verbindet sich dann von selbst.</span></div>
})

export default function Layout() {
  const { einstellungen: { start: startwahl, aussehen: { stil } } } = useProfil()
  useTasten(stil === 'effizient')
  const ort = useLocation(), navigate = useNavigate()
  const [suche, setSuche] = useState(false)
  const [kiste, setKiste] = useState(false)
  const [aussehen, setAussehen] = useState(false)
  const waffel = useRef(null)
  const [app, neuApp] = useDaten(() => get('/app'), [], 'app')
  const erstes = useRef(true)
  // Datei auf eine Seite gezogen, die selbst keine Dateien nimmt: Sie geht in den Chat
  useSeitenAblage(useCallback((uebertragung) => { dateienAus(uebertragung).then(dateienNehmen); navigate('/') }, [navigate]))
  useEffect(() => {
    if (erstes.current) { erstes.current = false; return }
    window.scrollTo(0, 0); neuApp()
    welle(window.innerWidth * 0.5, 40, 0.7)                    // Seitenwechsel: eine ruhige Welle über das Wasser
  }, [ort.pathname]) // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    const person = () => navigate('/', { replace: true })
    window.addEventListener('aufgaben-geaendert', neuApp); window.addEventListener('trends-gesehen', neuApp); window.addEventListener('person-gewechselt', person)
    return () => { window.removeEventListener('aufgaben-geaendert', neuApp); window.removeEventListener('trends-gesehen', neuApp); window.removeEventListener('person-gewechselt', person) }
  }, [neuApp, navigate])
  useEffect(() => {
    const taste = (e) => { if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); setKiste(false); setSuche((x) => !x) } }
    window.addEventListener('keydown', taste)
    return () => window.removeEventListener('keydown', taste)
  }, [])
  useEffect(() => {                                    // frisch geöffnet: gleich zur Seite, die diese Person zuerst sehen will
    try { if (sessionStorage.getItem('offen')) return; sessionStorage.setItem('offen', '1') } catch (e) { return }
    if (ort.pathname === '/' && !ort.search && startwahl.seite !== '/') navigate(startwahl.seite, { replace: true })
  }, []) // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {                                    // rollt etwas unter der Kopfzeile durch, wird es dort weich
    const w = document.documentElement, rollen = () => w.classList.toggle('gerollt', window.scrollY > 8)
    rollen()
    window.addEventListener('scroll', rollen, { passive: true })
    return () => window.removeEventListener('scroll', rollen)
  }, [ort.pathname])
  const suchen = useCallback(() => setSuche(true), [])
  const aussehenZeigen = useCallback(() => {
    setAussehen(true); setKiste(false)
    try { localStorage.setItem('anzeige_gesehen', '1') } catch (e) { /* egal */ }
  }, [])
  useEffect(() => {
    window.addEventListener('aussehen-oeffnen', aussehenZeigen)
    return () => window.removeEventListener('aussehen-oeffnen', aussehenZeigen)
  }, [aussehenZeigen])
  const ganz = WEGE.some((w) => w.pfad === ort.pathname), neues = app?.trends?.neu
  useLayoutEffect(() => { document.documentElement.dataset.ort = ort.pathname === '/' ? 'chat' : ganz ? 'zwei' : 'tool' }, [ort.pathname, ganz])          // damit ein Design auf Arbeitsseiten ruhiger sein kann

  return (
    <>
      <Wasser />
      <a className="sprung" href="#inhalt" onClick={(e) => { e.preventDefault(); document.getElementById('inhalt')?.focus() }}>Direkt zum Inhalt</a>
      <Verbindung />
      <div className={`app ${aussehen ? 'mit-fenster' : ''} ${ganz ? 'ganz' : ''}`}>
        <header className="oben">
          <div className="oben-links">
            <button type="button" ref={waffel} className={`waffel ${kiste ? 'offen' : ''}`} aria-label="Deine Tools" title="Deine Tools" aria-expanded={kiste} onClick={() => setKiste(!kiste)}><Punkte /></button>
            <NavLink to="/" className="marke" title="Zum Chat">Arbeits-Assistent</NavLink>
          </div>
          <nav className="wege" aria-label="Hauptbereiche">
            <Tropfen wo=".weg.an" art="weg-tropfen" />
            <Weg s={WEGE[0]} />
            <Weg s={WEGE[1]} zahl={app?.dringend} titel={app?.dringend ? `${app.dringend} überfällig oder heute fällig` : undefined} />
            <Weg s={WEGE[2]} zahl={neues} ruhig titel={neues ? `${neues} ${neues === 1 ? 'Neuheit' : 'Neuheiten'} seit dem letzten Mal` : undefined} />
          </nav>
          <div className="oben-rechts">
            <KiStand />
            <PersonMenue aussehen={aussehenZeigen} suchen={suchen} />
          </div>
        </header>
        <main className="inhalt" id="inhalt" tabIndex={-1}>
          <div className={ganz ? 'inhalt-ganz' : 'inhalt-breite'} key={ort.pathname}><Absturz ort={ort.pathname}><Outlet /></Absturz></div>
        </main>
      </div>
      {kiste && <Kaestchen knopf={waffel} zu={() => setKiste(false)} suchen={suchen} />}
      {aussehen && <AussehenFenster zu={() => setAussehen(false)} />}
      {suche && <Suche zu={() => setSuche(false)} anzeige={aussehenZeigen} />}
    </>
  )
}
