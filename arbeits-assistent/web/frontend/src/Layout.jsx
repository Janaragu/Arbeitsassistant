// Gerüst: Menü links (mit Zahlen, wo etwas offen ist) mit Suche, Assistent, Anzeige und KI-Zustand; Assistent öffnet rechts
import { useCallback, useEffect, useRef, useState } from 'react'
import { NavLink, Outlet, useLocation } from 'react-router-dom'
import { ALargeSmall, Bot, Menu, Moon, Search, Sun, WifiOff, X } from 'lucide-react'
import { get } from './api'
import { Fenster, Knopf, useDaten, useSeitenAblage } from './ui'
import { AnzeigeWahl, useThema } from './anzeige'
import Absturz from './Absturz'
import Chat from './Chat'
import Suche from './Suche'
import { EINSTELLUNGEN, SEITEN } from './menue'

function Punkt({ s, zahl, dringend, zu }) {
  const { farbe } = useThema()
  return (
    <NavLink to={s.pfad} end className={({ isActive }) => `menue-punkt ${isActive ? 'aktiv' : ''}`} title={s.name} onClick={zu}>
      <span className="menue-icon" style={{ '--f': farbe(s.farbe) }} aria-hidden="true"><s.icon size={19} /></span>
      <span className="txt">{s.name}</span>
      {zahl > 0 && <span className={`menue-zahl ${dringend ? 'dringend' : ''}`} title={dringend ? `${zahl} heute dringend` : undefined}>{zahl}</span>}
    </NavLink>
  )
}

// KI in einem Wort – die Einzelheiten stehen in den Einstellungen
export function kiZustand(ki) {
  const s = ki?.status || {}
  const da = Object.values(ki?.modelle || {}).filter((m) => s.installiert?.[m] !== undefined)
  if (!s.laeuft) return { gut: false, kurz: 'KI ist aus', text: 'Ollama läuft nicht. Alles geht weiter – einfach mit festen Regeln statt KI.' }
  if (!da.length) return { gut: false, kurz: 'KI-Modell fehlt', text: 'Ollama läuft, aber es ist kein Modell installiert.' }
  if (ki.frei_gb != null && ki.frei_gb < 1.5) return { gut: false, kurz: 'Wenig Speicher frei', text: `Nur noch ${ki.frei_gb.toFixed(1)} GB Arbeitsspeicher frei. Programme schliessen macht die KI schneller.` }
  return { gut: true, kurz: 'KI ist bereit', text: 'Die KI läuft auf diesem Laptop. Es geht nichts ins Internet.' }
}

function KiZeile({ zu }) {
  const [ki, neu] = useDaten(() => get('/ki'))
  useEffect(() => { const t = setInterval(neu, 20000); return () => clearInterval(t) }, [neu])
  if (!ki) return null
  const z = kiZustand(ki)
  return (
    <NavLink to="/einstellungen?bereich=ki" className="menue-punkt" title={z.text} onClick={zu}>
      <span className={`ampel ${z.gut ? '' : 'gelb'}`} aria-hidden="true" /><span className="txt">{z.kurz}</span>
    </NavLink>
  )
}

function Verbindung() {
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
  return <div className="verbindung" role="alert"><WifiOff size={21} aria-hidden="true" /><span>Das Tool läuft gerade nicht. Bitte das Desktop-Symbol (start.bat) nochmals starten – diese Seite verbindet sich dann von selbst.</span></div>
}

export default function Layout() {
  const { thema, anzeige, setzen } = useThema()
  const ort = useLocation()
  const [suche, setSuche] = useState(false)
  const [anzeigeOffen, setAnzeigeOffen] = useState(false)
  const [auf, setAuf] = useState(false)                       // Menü im schmalen Fenster aufgeklappt
  const [chat, setChat] = useState(false)
  const chatKnopf = useRef(null)
  const [app, neuApp] = useDaten(() => get('/app'))
  useSeitenAblage()
  useEffect(() => { window.scrollTo(0, 0); neuApp(); setAuf(false) }, [ort.pathname]) // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    window.addEventListener('aufgaben-geaendert', neuApp)
    return () => window.removeEventListener('aufgaben-geaendert', neuApp)
  }, [neuApp])
  useEffect(() => {
    const taste = (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); setSuche((x) => !x) }
      if (e.key === 'Escape') setAuf(false)
    }
    window.addEventListener('keydown', taste)
    return () => window.removeEventListener('keydown', taste)
  }, [])
  const zu = useCallback(() => setAuf(false), [])
  const start = ort.pathname === '/'
  // Auf der Startseite ist das grosse Eingabefeld der Assistent, sonst öffnet er rechts
  const assistent = () => { zu(); if (start) window.dispatchEvent(new Event('assistent-fragen')); else setChat((x) => !x) }
  const chatZu = useCallback(() => { setChat(false); setTimeout(() => chatKnopf.current?.focus(), 0) }, [])
  const anzeigeZeigen = useCallback(() => {
    setAnzeigeOffen(true)
    try { localStorage.setItem('anzeige_gesehen', '1') } catch (e) { /* egal */ }
  }, [])
  useEffect(() => {
    window.addEventListener('anzeige-oeffnen', anzeigeZeigen)
    return () => window.removeEventListener('anzeige-oeffnen', anzeigeZeigen)
  }, [anzeigeZeigen])

  return (
    <>
      <a className="sprung" href="#inhalt" onClick={(e) => { e.preventDefault(); document.getElementById('inhalt')?.focus() }}>Direkt zum Inhalt</a>
      <Verbindung />
      <div className={`app ${chat && !start ? 'mit-chat' : ''}`}>
        {auf && <button type="button" className="menue-schleier" onClick={zu} aria-label="Menü schliessen" />}
        <nav className={`menue ${auf ? 'auf' : ''}`} aria-label="Menü">
          <div className="menue-kopf">
            <NavLink to="/" className="logo" title="Zur Startseite"><img src="/logo.svg" alt="" /><span>Arbeits-Assistent</span></NavLink>
            <button type="button" className="menue-punkt menue-klapp" onClick={() => setAuf(!auf)} aria-expanded={auf} title="Menü mit Namen zeigen">
              <span className="menue-icon" style={{ '--f': 'var(--text)' }}>{auf ? <X size={20} /> : <Menu size={20} />}</span><span className="txt">Menü schliessen</span>
            </button>
            <div className="menue-paar">
              <button type="button" className="menue-suche" onClick={() => { setSuche(true); zu() }} title="Seiten, Aufgaben und Mails suchen (Strg + K)">
                <Search size={18} aria-hidden="true" /><span className="txt">Suchen</span>
              </button>
              <button type="button" ref={chatKnopf} className="menue-suche" onClick={assistent} aria-expanded={start ? undefined : chat} title="Den Assistenten etwas fragen">
                <Bot size={19} aria-hidden="true" /><span className="txt">Assistent</span>
              </button>
            </div>
          </div>
          <div className="menue-liste">
            {SEITEN.map((s) => (s.gruppe ? <div key={s.gruppe} className="menue-gruppe">{s.gruppe}</div>
              : <Punkt key={s.pfad} s={s} zu={zu} zahl={s.pfad === '/aufgaben' ? app?.dringend : 0} dringend />))}
          </div>
          <div className="menue-unten">
            <Punkt s={EINSTELLUNGEN} zu={zu} />
            <div className="menue-zeile">
              <button type="button" className="menue-punkt" onClick={() => { anzeigeZeigen(); zu() }} title="Schriftgrösse, Hell/Dunkel, Kontrast">
                <span className="menue-icon" style={{ '--f': 'var(--text2)' }} aria-hidden="true"><ALargeSmall size={21} /></span><span className="txt">Anzeige</span>
              </button>
              <button type="button" className="lichtschalter" role="switch" aria-checked={thema === 'hell'} aria-label="Helles Design"
                title={thema === 'hell' ? 'Auf Dunkel wechseln' : 'Auf Hell wechseln'} onClick={(e) => setzen({ thema: thema === 'hell' ? 'dunkel' : 'hell' }, e)}>
                <Moon size={14} aria-hidden="true" /><Sun size={14} aria-hidden="true" /><i>{thema === 'hell' ? <Sun size={15} /> : <Moon size={14} />}</i>
              </button>
            </div>
            <KiZeile zu={zu} />
          </div>
        </nav>
        {auf && <div className="menue-platz" />}
        <main className="inhalt" id="inhalt" tabIndex={-1}>
          <div className="inhalt-breite"><Absturz ort={ort.pathname}><Outlet /></Absturz></div>
        </main>
      </div>
      {chat && !start && <Chat zu={chatZu} />}
      {suche && <Suche zu={() => setSuche(false)} anzeige={anzeigeZeigen} />}
      {anzeigeOffen && (
        <Fenster titel="Anzeige" icon={ALargeSmall} unter="So, wie es für deine Augen am angenehmsten ist. Gilt nur auf diesem Laptop." zu={() => setAnzeigeOffen(false)}
          fuss={<>{anzeige.schrift !== 'normal' && <Knopf className="links" art="leise" onClick={() => setzen({ schrift: 'normal', kontrast: 'normal', bewegung: 'normal' })}>Zurück auf Standard</Knopf>}<Knopf art="haupt" onClick={() => setAnzeigeOffen(false)}>Fertig</Knopf></>}>
          <AnzeigeWahl />
        </Fenster>
      )}
    </>
  )
}
