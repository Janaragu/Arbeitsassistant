// Gerüst: Das Menü schwebt links auf dem Wasser, der Inhalt rechts. Ein Tropfen zeigt, wo du gerade bist.
// Jede Person hat ihr Profil unten im Menü (Aussehen, Reihenfolge, Startseite); der Assistent öffnet rechts.
import { memo, useCallback, useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { Bot, Check, ChevronRight, ChevronsUpDown, LayoutList, Menu, Moon, MoreHorizontal, Palette, PanelLeftClose, PanelLeftOpen, Search, Sun, UserPlus, WifiOff, X } from 'lucide-react'
import { get, post } from './api'
import { Feld, Fenster, Knopf, useAktion, useDaten, useMeldung, useSeitenAblage } from './ui'
import { AussehenFenster, useThema } from './anzeige'
import { Person, profilAendern, profilWechseln, useProfil } from './profil'
import { Tropfen, gemeinsam } from './fluss'
import Wasser, { welle } from './wasser'
import Absturz from './Absturz'
import Chat from './Chat'
import Suche from './Suche'
import { EINSTELLUNGEN, menueFuer, vorladen } from './menue'

// Das Zeichen des Tools als Tropfen in der Farbe dieser Person
const Logo = memo(function Logo() {
  return (
    <svg className="logo-bild" viewBox="0 0 36 36" aria-hidden="true">
      <defs><linearGradient id="logo-f" x1="0" y1="0" x2="1" y2="1"><stop offset="0" style={{ stopColor: 'var(--fluss1)' }} /><stop offset=".42" style={{ stopColor: 'var(--fuell)' }} /><stop offset="1" style={{ stopColor: 'var(--fuell2)' }} /></linearGradient>
        <radialGradient id="logo-g" cx=".34" cy=".2" r=".5"><stop offset="0" stopColor="#fff" stopOpacity=".75" /><stop offset="1" stopColor="#fff" stopOpacity="0" /></radialGradient></defs>
      <path d="M18.300 1.700c9.500-.2 16.200 6.900 15.900 16.300-.3 9.600-7.100 16.500-16.500 16.200C8.500 33.900 1.500 27.300 1.800 17.800 2.100 8.600 8.900 1.900 18.300 1.700Z" fill="url(#logo-f)" /><path d="M18.300 1.700c9.500-.2 16.200 6.900 15.900 16.300-.3 9.600-7.100 16.500-16.500 16.200C8.500 33.900 1.500 27.300 1.800 17.800 2.100 8.600 8.900 1.900 18.300 1.700Z" fill="url(#logo-g)" />
      <path d="M12 25.500 18 10.500l6 15M14.400 20.500h7.200" fill="none" stroke="#fff" strokeWidth="2.700" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
})

function Punkt({ s, zahl, dringend, zu, farbe }) {
  return (
    <NavLink to={s.pfad} end className={({ isActive }) => `menue-punkt ${isActive ? 'aktiv' : ''}`} title={s.name} onClick={zu} onPointerEnter={() => vorladen(s.pfad)} onFocus={() => vorladen(s.pfad)}>
      <span className="menue-icon" style={{ '--f': farbe(s.farbe) }} aria-hidden="true"><s.icon size={20} /></span>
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

const KiZeile = memo(function KiZeile({ zu }) {
  const [ki, neu] = useDaten(() => get('/ki'), [], 'ki')
  useEffect(() => {                                    // nur nachfragen, solange das Tool sichtbar ist
    const t = setInterval(() => { if (!document.hidden) neu() }, 60000), da = () => { if (!document.hidden) neu() }
    document.addEventListener('visibilitychange', da)
    return () => { clearInterval(t); document.removeEventListener('visibilitychange', da) }
  }, [neu])
  if (!ki) return null
  const z = kiZustand(ki)
  return (
    <NavLink to="/einstellungen?bereich=ki" className={`menue-ki ${z.gut ? 'gut' : ''}`} title={z.text} onClick={zu}>
      <span className={`ampel ${z.gut ? '' : 'gelb'}`} aria-hidden="true" /><span className="txt">{z.kurz}</span>
    </NavLink>
  )
})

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

// ---------------------------------------------------------------------------
//  Person: wechseln, Aussehen, Menü und Startseite einrichten
// ---------------------------------------------------------------------------
function NeuePerson({ zu }) {
  const { rollen = {} } = useProfil()
  const [name, setName] = useState('')
  const [rolle, setRolle] = useState('pma')
  const [laeuft, los] = useAktion()
  const melden = useMeldung()
  const anlegen = async (e) => {
    e.preventDefault()
    const r = await los(() => post('/profile', { name, rolle }))
    if (r) { await profilWechseln(r.id); zu(); melden(`Hallo ${name.trim().split(' ')[0]}! Richte dir jetzt alles so ein, wie du es magst.`); window.dispatchEvent(new Event('aussehen-oeffnen')) }
  }
  return (
    <Fenster titel="Neue Person" icon={UserPlus} schmal zu={zu} unter="Bekommt ein eigenes Aussehen, Menü und eine eigene Startseite."
      fuss={<><Knopf onClick={zu}>Abbrechen</Knopf><Knopf art="haupt" type="submit" form="neue-person" laeuft={laeuft} disabled={!name.trim()}>Anlegen</Knopf></>}>
      <form id="neue-person" className="spalte" onSubmit={anlegen}>
        <Feld titel="Name"><input className="feld" data-fokus value={name} onChange={(e) => setName(e.target.value)} autoComplete="off" /></Feld>
        <Feld titel="Aufgabe"><select className="feld" value={rolle} onChange={(e) => setRolle(e.target.value)}>{Object.entries(rollen).map(([k, t]) => <option key={k} value={k}>{t}</option>)}</select></Feld>
        <p className="hilfe" style={{ margin: 0 }}>Ein Profil ist keine Anmeldung: Aufgaben, Mails und Preislisten sehen alle, die diesen Laptop benutzen.</p>
      </form>
    </Fenster>
  )
}

const PersonKnopf = memo(function PersonKnopf({ aussehen, zuMenue }) {
  const p = useProfil()
  const [offen, setOffen] = useState(false)
  const [neu, setNeu] = useState(false)
  const knopf = useRef(null), liste = useRef(null)
  const [platz, setPlatz] = useState(null)
  const navigate = useNavigate()
  const ich = p.profile.find((x) => x.id === p.id) || { name: p.name, akzent: p.einstellungen.aussehen.akzent }
  const auf = () => {
    const r = knopf.current.getBoundingClientRect(), rem = parseFloat(getComputedStyle(document.documentElement).fontSize)
    setPlatz({ left: r.left, bottom: window.innerHeight - r.top + 10, width: Math.min(Math.max(r.width, 18.5 * rem), window.innerWidth - r.left - 12), maxHeight: r.top - 22 })
    setOffen(!offen)
  }
  useEffect(() => {
    if (!offen) return undefined
    liste.current?.querySelector('button')?.focus()
    const weg = (e) => { if (!liste.current?.contains(e.target) && !knopf.current?.contains(e.target)) setOffen(false) }
    const taste = (e) => {
      if (e.key === 'Escape') { setOffen(false); knopf.current?.focus() }
      const s = { ArrowDown: 1, ArrowUp: -1 }[e.key]
      if (s) { e.preventDefault(); const l = [...liste.current.querySelectorAll('button')]; l[(l.indexOf(document.activeElement) + s + l.length) % l.length].focus() }
    }
    window.addEventListener('pointerdown', weg); window.addEventListener('keydown', taste)
    return () => { window.removeEventListener('pointerdown', weg); window.removeEventListener('keydown', taste) }
  }, [offen])
  const los = (f) => () => { setOffen(false); zuMenue(); f() }
  const name = p.name && p.name !== 'Mein Profil' ? p.name : 'Dein Profil'
  return (
    <>
      <button type="button" ref={knopf} className="menue-person" onClick={auf} aria-haspopup="menu" aria-expanded={offen} title={`${name}: Aussehen, Menü und Startseite einrichten`}>
        <Person p={{ ...ich, name, akzent: p.einstellungen.aussehen.akzent }} /><span className="txt">{name.length > 11 ? name.split(' ')[0] : name}</span><ChevronsUpDown className="txt" size={16} aria-hidden="true" />
      </button>
      {offen && createPortal(
        <div className="aufklapp" role="menu" ref={liste} style={platz} aria-label="Profil">
          {p.profile.length > 1 && <><h3>Wer arbeitet gerade?</h3>
            {p.profile.map((x) => (
              <button key={x.id} type="button" role="menuitemradio" aria-checked={x.id === p.id} onClick={los(() => { if (x.id !== p.id) { profilWechseln(x.id); welle(platz.left + 40, window.innerHeight - platz.bottom, 1.6) } })}>
                <Person p={x} /><span>{x.name}<small>{p.rollen?.[x.rolle]}</small></span>{x.id === p.id && <Check size={18} aria-hidden="true" />}</button>
            ))}<hr /></>}
          <button type="button" role="menuitem" onClick={los(aussehen)}><Palette size={20} aria-hidden="true" /><span>Aussehen anpassen<small>Farbe, Schrift, Hintergrund</small></span></button>
          <button type="button" role="menuitem" onClick={los(() => navigate('/einstellungen?bereich=menue'))}><LayoutList size={20} aria-hidden="true" /><span>Menü und Startseite<small>Reihenfolge, was angezeigt wird</small></span></button>
          <button type="button" role="menuitem" onClick={los(() => setNeu(true))}><UserPlus size={20} aria-hidden="true" /><span>Weitere Person<small>mit eigenen Einstellungen</small></span></button>
        </div>, document.body)}
      {neu && <NeuePerson zu={() => setNeu(false)} />}
    </>
  )
})

// Neue Seite: oben beginnen, und der gewählte Punkt im Menü ist sichtbar
let ersteSeite = true
const nachOben = {
  lesen() { const l = document.querySelector('.menue-liste'), a = l?.querySelector('.aktiv'); return [window.scrollY, l, a && l.scrollHeight > l.clientHeight ? [a.offsetTop, a.offsetHeight, l.scrollTop, l.clientHeight] : null] },
  schreiben([y, l, m]) {
    if (!ersteSeite && y > 0) window.scrollTo(0, 0)
    ersteSeite = false
    if (m) { const [oben, hoch, rolle, sicht] = m; if (oben < rolle + 12) l.scrollTop = oben - 12; else if (oben + hoch > rolle + sicht - 12) l.scrollTop = oben + hoch - sicht + 12 }
  },
}

export default function Layout() {
  const { thema, setzen, farbe } = useThema()
  const { einstellungen: { menue, start: startwahl } } = useProfil()
  const ort = useLocation(), navigate = useNavigate()
  const [suche, setSuche] = useState(false)
  const [aussehen, setAussehen] = useState(false)
  const [auf, setAuf] = useState(false)                       // Menü im schmalen Fenster aufgeklappt
  const [mehr, setMehr] = useState(false)                     // ausgeblendete Werkzeuge
  const [chat, setChat] = useState(false)
  const chatKnopf = useRef(null)
  const [app, neuApp] = useDaten(() => get('/app'), [], 'app')
  const erstes = useRef(true)
  useSeitenAblage()
  useEffect(() => {
    gemeinsam(nachOben)
    if (erstes.current) { erstes.current = false; return }
    setAuf(false); neuApp()
    welle(window.innerWidth * 0.62, 60, 0.7)                  // Seitenwechsel: eine ruhige Welle über das Wasser
  }, [ort.pathname]) // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    const person = () => navigate('/', { replace: true })
    window.addEventListener('aufgaben-geaendert', neuApp); window.addEventListener('person-gewechselt', person)
    return () => { window.removeEventListener('aufgaben-geaendert', neuApp); window.removeEventListener('person-gewechselt', person) }
  }, [neuApp, navigate])
  useEffect(() => {
    const taste = (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); setSuche((x) => !x) }
      if (e.key === 'Escape') setAuf(false)
    }
    window.addEventListener('keydown', taste)
    return () => window.removeEventListener('keydown', taste)
  }, [])
  useEffect(() => {                                    // frisch geöffnet: gleich zur Seite, die diese Person zuerst sehen will
    try { if (sessionStorage.getItem('offen')) return; sessionStorage.setItem('offen', '1') } catch (e) { return }
    if (ort.pathname === '/' && !ort.search && startwahl.seite !== '/') navigate(startwahl.seite, { replace: true })
  }, []) // eslint-disable-line react-hooks/exhaustive-deps
  const zu = useCallback(() => setAuf(false), [])
  const start = ort.pathname === '/'
  // Auf der Startseite ist das grosse Eingabefeld der Assistent, sonst öffnet er rechts
  const assistent = () => { zu(); setAussehen(false); if (start) window.dispatchEvent(new Event('assistent-fragen')); else setChat((x) => !x) }
  const chatZu = useCallback(() => { setChat(false); setTimeout(() => chatKnopf.current?.focus(), 0) }, [])
  const aussehenZeigen = useCallback(() => {
    setAussehen(true); setChat(false)
    try { localStorage.setItem('anzeige_gesehen', '1') } catch (e) { /* egal */ }
  }, [])
  useEffect(() => {
    window.addEventListener('aussehen-oeffnen', aussehenZeigen)
    return () => window.removeEventListener('aussehen-oeffnen', aussehenZeigen)
  }, [aussehenZeigen])
  const { liste, weitere } = menueFuer(menue)
  const versteckt = weitere.find((s) => s.pfad === ort.pathname)
  const punkt = (s) => <Punkt key={s.pfad} s={s} zu={zu} farbe={farbe} zahl={s.pfad === '/aufgaben' ? app?.dringend : 0} dringend />
  const schmal = menue.art === 'schmal'

  return (
    <>
      <Wasser />
      <a className="sprung" href="#inhalt" onClick={(e) => { e.preventDefault(); document.getElementById('inhalt')?.focus() }}>Direkt zum Inhalt</a>
      <Verbindung />
      <div className={`app ${chat && !start ? 'mit-chat' : ''} ${aussehen ? 'mit-chat' : ''}`}>
        {auf && <button type="button" className="menue-schleier" onClick={zu} aria-label="Menü schliessen" />}
        <nav className={`menue ${auf ? 'auf' : ''}`} aria-label="Menü">
          <Tropfen wo=".menue-punkt.aktiv" art="menue-tropfen" />
          <div className="menue-kopf">
            <div className="logo-zeile">
              <NavLink to="/" className="logo" title="Zur Startseite"><Logo /><span>Arbeits-Assistent</span></NavLink>
              <button type="button" className="menue-breite" onClick={() => (document.documentElement.dataset.platz === 'eng' ? setAuf(!auf) : profilAendern('menue', { art: schmal ? 'breit' : 'schmal' }))}
                title={auf ? 'Menü schliessen' : schmal ? 'Menü mit Namen zeigen' : 'Menü verkleinern'} aria-expanded={auf}>
                {auf ? <X size={20} /> : schmal ? <PanelLeftOpen size={20} /> : <><PanelLeftClose className="nur-breit" size={20} /><Menu className="nur-schmal" size={20} /></>}
              </button>
            </div>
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
            {liste.map((s) => (s.gruppe ? <div key={s.gruppe} className="menue-gruppe">{s.gruppe}</div> : punkt(s)))}
            {weitere.length > 0 && (
              <>
                <button type="button" className="menue-punkt menue-mehr" aria-expanded={mehr} onClick={() => setMehr(!mehr)} title="Ausgeblendete Werkzeuge">
                  <span className="menue-icon" style={{ '--f': 'var(--text3)' }} aria-hidden="true">{mehr ? <ChevronRight size={20} style={{ rotate: '90deg' }} /> : <MoreHorizontal size={20} />}</span><span className="txt">Weitere ({weitere.length})</span></button>
                {(mehr ? weitere : versteckt ? [versteckt] : []).map(punkt)}
              </>
            )}
          </div>
          <div className="menue-unten">
            <Punkt s={EINSTELLUNGEN} zu={zu} farbe={farbe} />
            <KiZeile zu={zu} />
            <div className="menue-zeile">
              <PersonKnopf aussehen={aussehenZeigen} zuMenue={zu} />
              <button type="button" className="lichtschalter" role="switch" aria-checked={thema === 'hell'} aria-label="Helles Design"
                title={thema === 'hell' ? 'Auf Dunkel wechseln' : 'Auf Hell wechseln'} onClick={(e) => setzen({ thema: thema === 'hell' ? 'dunkel' : 'hell' }, e)}>
                <Moon size={14} aria-hidden="true" /><Sun size={14} aria-hidden="true" /><i>{thema === 'hell' ? <Sun size={15} /> : <Moon size={14} />}</i>
              </button>
            </div>
          </div>
        </nav>
        {auf && <div className="menue-platz" />}
        <main className="inhalt" id="inhalt" tabIndex={-1}>
          <div className="inhalt-breite" key={ort.pathname}><Absturz ort={ort.pathname}><Outlet /></Absturz></div>
        </main>
      </div>
      {chat && !start && <Chat zu={chatZu} />}
      {aussehen && <AussehenFenster zu={() => setAussehen(false)} />}
      {suche && <Suche zu={() => setSuche(false)} anzeige={aussehenZeigen} />}
    </>
  )
}
