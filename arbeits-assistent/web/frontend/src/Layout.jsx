// Gerüst: Menü links (Gruppen, farbige Symbole), KI-Zustand, Hell/Dunkel, Chat unten rechts
import { createContext, useContext, useEffect, useState } from 'react'
import { NavLink, Outlet, useLocation } from 'react-router-dom'
import {
  BookOpen, Brain, Cpu, FileDiff, Home, ListChecks, Lock, Mail, Moon, Package, Presentation, Sun, Table2,
  SlidersHorizontal, PowerOff, TrendingUp, ClipboardPaste,
} from 'lucide-react'
import { get, post } from './api'
import { Auswahl, Badge, Feld, Fenster, Knopf, Segmente, useAktion } from './ui'
import Chat from './Chat'

export const SEITEN = [
  { pfad: '/', name: 'Start', icon: Home, farbe: 'start' },
  { gruppe: 'Tagesgeschäft' },
  { pfad: '/mails', name: 'Mails', icon: Mail, farbe: 'mail' },
  { pfad: '/aufgaben', name: 'Was steht an', icon: ListChecks, farbe: 'aufgaben' },
  { gruppe: 'Werkzeuge' },
  { pfad: '/preisliste', name: 'Preisliste umwandeln', icon: Table2, farbe: 'preisliste' },
  { pfad: '/vergleich', name: 'Preislisten vergleichen', icon: FileDiff, farbe: 'vergleich' },
  { pfad: '/tabelle', name: 'Tabelle → Excel', icon: ClipboardPaste, farbe: 'tabelle' },
  { pfad: '/artikel', name: 'Artikel eröffnen', icon: Package, farbe: 'artikel' },
  { pfad: '/praesentation', name: 'Präsentation erstellen', icon: Presentation, farbe: 'praesentation' },
  { pfad: '/wissen', name: 'Dokumente fragen', icon: BookOpen, farbe: 'wissen' },
  { pfad: '/trends', name: 'Trend-Radar', icon: TrendingUp, farbe: 'trends' },
  { gruppe: 'Einstellungen' },
  { pfad: '/gelerntes', name: 'Gelerntes', icon: Brain, farbe: 'gelerntes' },
]

const FARBEN = {
  dunkel: { start: '#67E8F9', mail: '#7FA8FF', aufgaben: '#67E8F9', preisliste: '#F5B56B', vergleich: '#FBBF24',
    artikel: '#A8C1FF', praesentation: '#C4B5FD', wissen: '#4ADE80', trends: '#F472B6', gelerntes: '#B4BAC4', tabelle: '#5EEAD4' },
  hell: { start: '#0E7490', mail: '#1D4ED8', aufgaben: '#0E7490', preisliste: '#C2410C', vergleich: '#B45309',
    artikel: '#4338CA', praesentation: '#6D28D9', wissen: '#15803D', trends: '#BE185D', gelerntes: '#475569', tabelle: '#0F766E' },
}

const ThemaKontext = createContext({ thema: 'dunkel', farbe: (k) => FARBEN.dunkel[k] })
export const useThema = () => useContext(ThemaKontext)

function KiEinstellungen({ ki, zu, neu }) {
  const [e, setE] = useState(ki.einstellungen)
  const [laeuft, los] = useAktion()
  const speichern = async (neuE) => {
    setE(neuE)
    await los(() => post('/ki/einstellungen', neuE))
    neu()
  }
  const modelle = ki.modelle || {}
  return (
    <Fenster titel="KI-Einstellungen" zu={zu}>
      <div className="spalte" style={{ marginTop: 16 }}>
        <Feld titel="Modell" hilfe="Automatisch: einfache Aufgaben mit dem kleinen, anspruchsvolle mit dem grossen Modell. Bei wenig freiem Arbeitsspeicher wird auf das kleine ausgewichen.">
          <Auswahl wert={e.modellwahl} onChange={(v) => speichern({ ...e, modellwahl: v })}
            optionen={[['auto', 'Automatisch (je nach Aufgabe)'], ...Object.values(modelle).map((m) => [m, m])]} />
        </Feld>
        <div className="raster raster-2">
          <Feld titel="Modell entladen nach (Minuten)" hilfe="Danach gibt Ollama den Arbeitsspeicher frei. 0 = sofort nach jeder Anfrage.">
            <input className="feld" type="number" min={0} max={60} value={e.entladen_minuten}
              onChange={(x) => setE({ ...e, entladen_minuten: Number(x.target.value) })}
              onBlur={() => speichern(e)} />
          </Feld>
          <Feld titel={`Maximale CPU-Kerne: ${e.cpu_kerne}`} hilfe="Weniger Kerne = Teams/Outlook/Excel bleiben flüssiger, die KI braucht länger.">
            <input type="range" min={1} max={ki.cpu_kerne} value={Math.min(e.cpu_kerne, ki.cpu_kerne)}
              onChange={(x) => setE({ ...e, cpu_kerne: Number(x.target.value) })} onMouseUp={() => speichern(e)}
              onKeyUp={() => speichern(e)} style={{ width: '100%', accentColor: 'var(--akzent)' }} />
          </Feld>
        </div>
        <div className="abschnitt" style={{ marginTop: 8 }}>Aufgabe → Modell (bei «Automatisch»)</div>
        {Object.entries(ki.aufgaben || {}).map(([k, name]) => (
          <div key={k} className="zeile-zwischen">
            <span>{name}</span>
            <Segmente optionen={Object.entries(modelle).map(([g, m]) => [g, m])} wert={e.aufgaben?.[k]}
              onChange={(g) => speichern({ ...e, aufgaben: { ...e.aufgaben, [k]: g } })} />
          </div>
        ))}
        <div className="zeile" style={{ marginTop: 8 }}>
          <Knopf icon={PowerOff} laeuft={laeuft} disabled={!Object.keys(ki.status?.geladen || {}).length}
            onClick={async () => { const r = await los(() => post('/ki/entladen'), 'Modelle entladen'); if (r) neu() }}>
            Modelle jetzt entladen
          </Knopf>
        </div>
      </div>
    </Fenster>
  )
}

function KiKasten() {
  const [ki, setKi] = useState(null)
  const [offen, setOffen] = useState(false)
  const neu = async () => { try { setKi(await get('/ki')) } catch (e) { /* Server startet noch */ } }
  useEffect(() => { neu(); const t = setInterval(neu, 15000); return () => clearInterval(t) }, [])
  if (!ki) return null
  const s = ki.status || {}
  return (
    <div className="ki-kasten">
      <div className="titel">Lokale KI</div>
      <div className="badges">
        {!s.laeuft ? <Badge farbe="gelb">Ollama aus – Regeln statt KI</Badge>
          : Object.values(ki.modelle).map((m) => (
            s.geladen?.[m] !== undefined ? <Badge key={m} farbe="gruen" icon={Cpu}>{m} geladen</Badge>
              : s.installiert?.[m] !== undefined ? <Badge key={m}>{m}</Badge>
                : <Badge key={m} farbe="gelb">{m} fehlt</Badge>))}
      </div>
      {ki.frei_gb != null && (
        <div style={{ marginTop: 6, color: ki.frei_gb < 1.5 ? 'var(--rot)' : undefined }}>
          {ki.frei_gb.toFixed(1)} GB Arbeitsspeicher frei{ki.frei_gb < 1.5 ? ' – wenig! Programme schliessen hilft.' : ''}
        </div>
      )}
      {ki.letzter_text && <div style={{ marginTop: 4 }}>Zuletzt ({ki.letzter?.zeit}): {ki.letzter_text}</div>}
      <Knopf className="klein breit" icon={SlidersHorizontal} style={{ marginTop: 10 }} onClick={() => setOffen(true)}>KI-Einstellungen</Knopf>
      {offen && <KiEinstellungen ki={ki} zu={() => setOffen(false)} neu={neu} />}
    </div>
  )
}

export default function Layout() {
  const [thema, setThema] = useState(() => document.documentElement.dataset.thema || 'dunkel')
  const ort = useLocation()
  useEffect(() => {
    document.documentElement.dataset.thema = thema
    try { localStorage.setItem('thema', thema) } catch (e) { /* egal */ }
  }, [thema])
  useEffect(() => { window.scrollTo(0, 0) }, [ort.pathname])
  const farbe = (k) => FARBEN[thema][k]
  return (
    <ThemaKontext.Provider value={{ thema, farbe }}>
      <div className="hintergrund" aria-hidden="true"><i /><i /><i /></div>
      <div className="app">
        <nav className="menue" aria-label="Menü">
          <div className="logo"><img src="/logo.svg" alt="" /><span>Arbeits-Assistent</span></div>
          {SEITEN.map((s, i) => (s.gruppe ? <div key={i} className="menue-gruppe">{s.gruppe}</div> : (
            <NavLink key={s.pfad} to={s.pfad} end className={({ isActive }) => (isActive ? 'aktiv' : '')}>
              <span className="menue-icon" style={{ color: farbe(s.farbe), background: `color-mix(in srgb, ${farbe(s.farbe)} 15%, transparent)` }}>
                <s.icon size={20} />
              </span>
              <span className="txt">{s.name}</span>
            </NavLink>
          )))}
          <div className="menue-unten">
            <Segmente optionen={[['dunkel', <span key="d" className="zeile" style={{ gap: 6 }}><Moon size={15} />Dunkel</span>],
              ['hell', <span key="h" className="zeile" style={{ gap: 6 }}><Sun size={15} />Hell</span>]]} wert={thema} onChange={setThema} />
            <KiKasten />
            <div className="sehr-leise zeile" style={{ gap: 6, flexWrap: 'nowrap', alignItems: 'flex-start' }}>
              <Lock size={14} style={{ marginTop: 3, flex: 'none' }} /><span className="txt">Alles läuft lokal. Es werden keine Daten ins Internet gesendet.</span>
            </div>
          </div>
        </nav>
        <main className="inhalt">
          <div className="inhalt-breite"><Outlet /></div>
        </main>
      </div>
      {ort.pathname !== '/' && <Chat />}
    </ThemaKontext.Provider>
  )
}
