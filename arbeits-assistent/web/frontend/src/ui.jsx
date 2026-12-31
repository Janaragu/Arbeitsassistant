// Gemeinsame Bausteine der Oberfläche – gross genug, mit der Tastatur bedienbar, überall gleich
import {
  Children, Suspense, cloneElement, createContext, isValidElement, lazy, useCallback, useContext, useEffect, useId, useMemo, useRef, useState, useSyncExternalStore,
} from 'react'
import { createPortal } from 'react-dom'
import { Becken, Tropfen, platsch, useNachruecken } from './fluss'
import { preisText, zahlText } from './texte'
import { welle } from './wasser'
import {
  AlertTriangle, ArrowDown, ArrowUp, Check, CheckCircle2, ChevronDown, ChevronsUpDown, CircleAlert, CircleHelp, FileText,
  GripVertical, Info, Maximize2, RotateCw, Search, Undo2, Upload, X,
} from 'lucide-react'
import HILFE from './hilfe'

export { bleibtSetzen, useBleibt } from './bleibt'

const klassen = (...k) => k.filter(Boolean).join(' ')

// ---------------------------------------------------------------------------
//  Meldungen unten (mit «Rückgängig») und Rückfragen («Wirklich löschen?»)
// ---------------------------------------------------------------------------
const MeldungKontext = createContext(() => {})
export const useMeldung = () => useContext(MeldungKontext)
const FrageKontext = createContext(async () => true)
export const useFrage = () => useContext(FrageKontext)

function Meldung({ m, weg }) {
  const [halt, setHalt] = useState(false)
  useEffect(() => {
    if (halt) return undefined
    const t = setTimeout(weg, m.art === 'fehler' ? 10000 : m.aktion ? 8000 : 5000)
    return () => clearTimeout(t)
  }, [halt, m, weg])
  const Icon = { fehler: CircleAlert, info: Info }[m.art] || CheckCircle2
  return (
    <div className={`meldung ${m.art}`} role={m.art === 'fehler' ? 'alert' : undefined} onMouseEnter={() => setHalt(true)} onMouseLeave={() => setHalt(false)}
      onFocus={() => setHalt(true)} onBlur={() => setHalt(false)}>
      <Icon size={22} aria-hidden="true" />
      <span>{m.text}</span>
      {m.aktion && (
        <button type="button" className="meldung-aktion" onClick={() => { m.aktion.los(); weg() }}>{m.aktion.icon !== null && <Undo2 size={16} aria-hidden="true" />}{m.aktion.text}</button>
      )}
      <button type="button" className="meldung-zu" onClick={weg} aria-label="Meldung schliessen"><X size={18} /></button>
    </div>
  )
}

export function MeldungAnbieter({ children }) {
  const [liste, setListe] = useState([])
  const [frage, setFrage] = useState(null)
  const melden = useCallback((text, art = 'ok', aktion = null) => {
    setListe((l) => [...l.filter((x) => x.text !== text).slice(-1), { id: Math.random(), text, art, aktion }])
  }, [])
  const fragen = useCallback((f) => new Promise((ok) => setFrage({ ...f, ok })), [])
  // Geht ein Fenster auf, verschwinden erledigte Meldungen (nur Fehler und «Rückgängig» bleiben) – sonst stehen sie im Weg
  useEffect(() => {
    const auf = () => setListe((l) => l.filter((x) => x.aktion || x.art === 'fehler'))
    const ohneFehler = () => setListe((l) => l.filter((x) => x.art !== 'fehler'))              // z.B. nach der richtigen Datei
    window.addEventListener('fenster-auf', auf); window.addEventListener('fehler-weg', ohneFehler)
    return () => { window.removeEventListener('fenster-auf', auf); window.removeEventListener('fehler-weg', ohneFehler) }
  }, [])
  const antwort = (a) => { frage.ok(a); setFrage(null) }
  return (
    <MeldungKontext.Provider value={melden}>
      <FrageKontext.Provider value={fragen}>
        {children}
        {createPortal(
          <div className="meldungen" role="status" aria-live="polite">
            {liste.map((m) => <Meldung key={m.id} m={m} weg={() => setListe((l) => l.filter((x) => x.id !== m.id))} />)}
          </div>, document.body)}
        {frage && (
          <Fenster titel={frage.titel} schmal zu={() => antwort(false)} fuss={<>
            <Knopf onClick={() => antwort(false)}>{frage.nein || 'Abbrechen'}</Knopf>
            <Knopf art={frage.gefahr ? 'gefahr' : 'haupt'} data-fokus onClick={() => antwort(true)}>{frage.ja || 'Ja'}</Knopf>
          </>}>
            {frage.text && <p style={{ margin: 0 }}>{frage.text}</p>}
          </Fenster>
        )}
      </FrageKontext.Provider>
    </MeldungKontext.Provider>
  )
}

// ---------------------------------------------------------------------------
//  Aktionen, Daten laden, Zustand behalten
// ---------------------------------------------------------------------------
// Aktion mit Lade-Zustand und Fehlermeldung (mehrere gleichzeitig möglich, z.B. zwei Dateien)
export function useAktion() {
  const melden = useMeldung()
  const [laufend, setLaufend] = useState(0)
  const los = useCallback(async (fn, okText, aktion) => {
    setLaufend((x) => x + 1)
    try {
      const r = await fn()
      if (okText) melden(okText, 'ok', aktion)
      return r
    } catch (e) {
      melden(e.message || String(e), 'fehler')
      return undefined
    } finally {
      setLaufend((x) => x - 1)
    }
  }, [melden])
  return [laufend > 0, los]
}

// Daten laden (mit neu laden); nach einem Verbindungsunterbruch automatisch nochmals.
// Mit einem Namen bleibt der letzte Stand gemerkt: Beim nächsten Besuch ist die Seite sofort da und frischt sich dahinter auf.
const zuletztGeladen = new Map()
window.addEventListener('person-gewechselt', () => zuletztGeladen.clear())
export function useDaten(laden, abh = [], name = null) {
  const merker = name && `${name}|${abh.join('|')}`
  const [daten, setDaten] = useState(() => (merker && zuletztGeladen.get(merker)) || null)
  const [fehler, setFehler] = useState(null)
  const nr = useRef(0)
  const neu = useCallback(async () => {
    const meine = ++nr.current
    try {
      const d = await laden()
      if (meine === nr.current) { setDaten((alt) => (JSON.stringify(alt) === JSON.stringify(d) ? alt : d)); setFehler(null); if (merker) zuletztGeladen.set(merker, d) }      // nichts Neues: nichts neu zeichnen
      return d
    } catch (e) {
      if (meine === nr.current) setFehler(e.message)
      return null
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, abh)
  useEffect(() => { neu() }, [neu])
  useEffect(() => {
    window.addEventListener('verbindung-da', neu); window.addEventListener('person-gewechselt', neu)
    return () => { window.removeEventListener('verbindung-da', neu); window.removeEventListener('person-gewechselt', neu) }
  }, [neu])
  return [daten, neu, fehler, setDaten]
}

// Im Browser gemerkt (Filter, Ansichten)
// Wie viel Platz das Fenster hat (index.html setzt es): 'eng', 'normal', 'weit' oder 'sehr-weit'
const platzJetzt = () => document.documentElement.dataset.platz || 'normal'
const platzHoeren = (f) => { const o = new MutationObserver(f); o.observe(document.documentElement, { attributes: true, attributeFilter: ['data-platz'] }); return () => o.disconnect() }
export const usePlatz = () => useSyncExternalStore(platzHoeren, platzJetzt)

export function useMerken(schluessel, start) {
  const [w, setW] = useState(() => { try { return localStorage.getItem(schluessel) || start } catch (e) { return start } })
  return [w, (x) => { setW(x); try { localStorage.setItem(schluessel, x) } catch (e) { /* egal */ } }]
}

// Solange nichts geladen ist: Lade-Anzeige oder – bei einem Fehler – was los ist und «Nochmals versuchen»
export function Zustand({ fehler, neu, text }) {
  if (!fehler) return <Laedt text={text} />
  return (
    <Karte>
      <Leer icon={CircleAlert} titel="Das konnte nicht geladen werden">
        {fehler}
        {neu && <div style={{ marginTop: '1rem' }}><Knopf art="haupt" icon={RotateCw} onClick={neu}>Nochmals versuchen</Knopf></div>}
      </Leer>
    </Karte>
  )
}

// ---------------------------------------------------------------------------
//  Kopf einer Seite: Titel (= Name im Kästchen), ein Satz, Aktionen, «So geht's»
// ---------------------------------------------------------------------------
export function Hilfe({ name, zu, id }) {
  const h = HILFE[name]
  return (
    <section className="hilfe-karte" id={id} aria-label="So geht’s">
      <ol>{h.schritte.map(([t, x], i) => <li key={t}><span className="kreis" aria-hidden="true">{i + 1}</span><div><b>{t}</b><span>{x}</span></div></li>)}</ol>
      {h.tipp && <p className="hilfe-tipp"><Info size={18} aria-hidden="true" /><span>{h.tipp}</span></p>}
      <Knopf className="klein" onClick={zu}>Alles klar</Knopf>
    </section>
  )
}

export function Kopf({ titel, text, icon: Icon, farbe = 'var(--akzent-text)', hilfe, children }) {
  const [offen, setOffen] = useState(false)
  const id = useId()
  const h = hilfe && HILFE[hilfe]
  useEffect(() => { document.title = `${titel} – Arbeits-Assistent` }, [titel])
  return (
    <header className="kopf">
      <div className="kopf-zeile">
        <h1>
          {Icon && <span className="kopf-icon" style={{ '--f': farbe }} aria-hidden="true"><Icon size={26} /></span>}
          {titel}
        </h1>
        <div className="kopf-aktionen">
          {h && (
            <Knopf art="leise" icon={CircleHelp} aria-expanded={offen} aria-controls={id} onClick={() => setOffen(!offen)}>So geht’s</Knopf>
          )}
          {children}
        </div>
      </div>
      {text && <p>{text}</p>}
      {h && offen && <Hilfe name={hilfe} id={id} zu={() => setOffen(false)} />}
    </header>
  )
}

export function Karte({ children, className = '', als: Als = 'div', ...rest }) {
  return <Als className={klassen('karte', className)} {...rest}>{children}</Als>
}

export function KartenTitel({ children, icon: Icon, farbe, unter, rechts }) {
  return (
    <div className="karten-kopf">
      <div>
        <h2 className="karte-titel">{Icon && <Icon size={21} style={{ color: farbe || 'var(--akzent-text)' }} aria-hidden="true" />}{children}</h2>
        {unter && <p className="karte-unter">{unter}</p>}
      </div>
      {rechts && <div className="zeile">{rechts}</div>}
    </div>
  )
}

export function Knopf({ children, art, icon: Icon, laeuft, className = '', disabled, ...rest }) {
  const k = klassen('knopf', art === 'haupt' && 'haupt', art === 'leise' && 'leise-knopf', art === 'gefahr' && 'gefahr', !children && 'nur-icon', className)
  return (
    <button type="button" className={k} disabled={!!(laeuft || disabled)} aria-busy={laeuft || undefined}
      aria-label={!children && rest.title ? rest.title : undefined} {...rest}>
      {laeuft ? <span className="dreher" aria-hidden="true" /> : Icon && <Icon size={className.includes('klein') ? 17 : 19} aria-hidden="true" />}
      {children}
    </button>
  )
}

export function Badge({ children, farbe = '', icon: Icon, title }) {
  return <span className={klassen('badge', farbe)} title={title}>{Icon && <Icon size={15} aria-hidden="true" />}{children}</span>
}

export function Hinweis({ art = 'info', titel, children, rechts }) {
  const Icon = { info: Info, warnung: AlertTriangle, fehler: CircleAlert, ok: CheckCircle2 }[art]
  return (
    <div className={`hinweis ${art}`} role={art === 'fehler' ? 'alert' : undefined}>
      <Icon size={21} aria-hidden="true" />
      <div>{titel && <b>{titel}{children ? ' ' : ''}</b>}{children}</div>
      {rechts && <div className="hinweis-rechts">{rechts}</div>}
    </div>
  )
}

export function Laedt({ text = 'Wird geladen …' }) {
  return <div className="laedt" role="status"><span className="dreher" aria-hidden="true" />{text}</div>
}

export function Balken({ anteil, unbestimmt, warm, name }) {
  const p = Math.round((anteil || 0) * 100)
  return (
    <div className={klassen('balken', unbestimmt && 'unbestimmt', warm && 'warm')} role="progressbar" aria-label={name || 'Fortschritt'}
      aria-valuemin={0} aria-valuemax={100} aria-valuenow={unbestimmt ? undefined : p}><i style={{ width: `${p}%` }} /></div>
  )
}

// Fortschritt eines Hintergrund-Auftrags («Seite 12 von 80»)
export function Fortschritt({ stand, text }) {
  return (
    <Karte>
      <div className="zeile-zwischen" style={{ marginBottom: '.6rem' }} role="status"><span className="fett">{text}</span><span className="leise">{stand?.text}</span></div>
      <Balken anteil={stand?.anteil} unbestimmt={!stand?.anteil} name={text} />
    </Karte>
  )
}

export function Leer({ icon: Icon = Info, titel, children }) {
  return <div className="leer"><span className="leer-icon" aria-hidden="true"><Icon size={30} /></span>{titel && <b>{titel}</b>}<div>{children}</div></div>
}

// Kennzahlen als ruhige Leiste. Eintrag: [Name, Wert, Erklärung] oder {name, wert, unter, farbe, an, onClick}
export function Kennzahlen({ liste, name }) {
  return (
    <div className="kennzahlen" role="group" aria-label={name || 'Übersicht'}>
      {liste.filter(Boolean).map((e) => {
        const k = Array.isArray(e) ? { name: e[0], wert: e[1], unter: e[2] } : e
        const inhalt = <><span className="wert" style={k.farbe ? { color: k.farbe } : undefined}>{k.wert}</span><span className="name">{k.name}</span>{k.unter && <span className="unter">{k.unter}</span>}</>
        return k.onClick
          ? <button key={k.name} type="button" className={klassen('kennzahl', k.an && 'an')} aria-pressed={!!k.an} onClick={k.onClick}>{inhalt}</button>
          : <div key={k.name} className="kennzahl">{inhalt}</div>
      })}
    </div>
  )
}

export function Schalter({ an, onChange, children, title, disabled }) {
  return (
    <label className={klassen('schalter', disabled && 'aus')} title={title}>
      <input type="checkbox" role="switch" checked={!!an} disabled={disabled} onChange={(e) => onChange(e.target.checked)} />
      <span className="bahn" aria-hidden="true" />
      <span>{children}</span>
    </label>
  )
}

export function Haken({ an, onChange, children, disabled, ...rest }) {
  return (
    <label className={klassen('haken', disabled && 'aus')}>
      <input type="checkbox" checked={!!an} disabled={disabled} onChange={(e) => onChange(e.target.checked)} {...rest} />
      <span className="kasten" aria-hidden="true"><Check size={16} strokeWidth={3} /></span>
      {children && <span>{children}</span>}
    </label>
  )
}

export function Segmente({ optionen, wert, onChange, name }) {
  return (
    <div className="segmente" role="group" aria-label={name}>
      <Tropfen />
      {optionen.map((o) => {
        const [k, t] = Array.isArray(o) ? o : [o, o]
        return <button key={k} type="button" className={k === wert ? 'an' : ''} aria-pressed={k === wert} onClick={() => onChange(k)}>{t}</button>
      })}
    </div>
  )
}

export function Pillen({ optionen, gewaehlt, onChange, mehrfach = true, name }) {
  return (
    <div className="pillen" role="group" aria-label={name}>
      {optionen.map((o) => {
        const [k, t] = Array.isArray(o) ? o : [o, o]
        const an = mehrfach ? gewaehlt.includes(k) : gewaehlt === k
        return (
          <button key={k} type="button" className={klassen('pille', an && 'an')} aria-pressed={an}
            onClick={() => onChange(mehrfach ? (an ? gewaehlt.filter((x) => x !== k) : [...gewaehlt, k]) : k)}>
            {an && <Check size={15} strokeWidth={3} aria-hidden="true" />}{t}
          </button>
        )
      })}
    </div>
  )
}

// Feld mit Beschriftung: ein Klick auf den Titel springt ins Feld
export function Feld({ titel, hilfe, children, rechts }) {
  const id = useId()
  const teile = Children.toArray(children)
  const eines = teile.length >= 1 && isValidElement(teile[0]) && typeof teile[0].type !== 'symbol'
  const erstes = eines ? cloneElement(teile[0], { id: teile[0].props.id || id, 'aria-describedby': hilfe ? `${id}h` : undefined }) : teile[0]
  return (
    <div className="feld-gruppe">
      {titel && <div className="feld-kopf"><label htmlFor={eines ? (teile[0].props.id || id) : undefined}>{titel}</label>{rechts}</div>}
      {erstes}{teile.slice(1)}
      {hilfe && <div className="hilfe" id={`${id}h`}>{hilfe}</div>}
    </div>
  )
}

export function Auswahl({ wert, optionen, onChange, leer, className, ...rest }) {
  return (
    <select className={klassen('feld', className)} value={wert ?? ''} onChange={(e) => onChange(e.target.value)} {...rest}>
      {leer !== undefined && <option value="">{leer}</option>}
      {optionen.map((o) => {
        const [k, t] = Array.isArray(o) ? o : [o, o]
        return <option key={k} value={k}>{t}</option>
      })}
    </select>
  )
}

export function Regler({ wert, onChange, min, max, ...rest }) {
  return <input type="range" className="regler" min={min} max={max} value={wert} onChange={(e) => onChange(Number(e.target.value))} {...rest} />
}

export function Suchfeld({ wert, onChange, placeholder, name = 'Suchen', ...rest }) {
  return (
    <label className="suchfeld">
      <Search size={19} aria-hidden="true" />
      <span className="nur-vorlesen">{name}</span>
      <input type="search" value={wert} onChange={(e) => onChange(e.target.value)} placeholder={placeholder} {...rest} />
      {wert && <button type="button" onClick={() => onChange('')} aria-label="Suche leeren"><X size={17} /></button>}
    </label>
  )
}

export function Klapp({ titel, icon: Icon, offen: anfangOffen = false, children, rechts, unter }) {
  const [offen, setOffen] = useState(anfangOffen)
  const id = useId()
  useEffect(() => { if (anfangOffen) setOffen(true) }, [anfangOffen])
  return (
    <div className={klassen('klapp', offen && 'offen')}>
      <button type="button" onClick={() => setOffen(!offen)} aria-expanded={offen} aria-controls={id}>
        {Icon && <Icon size={20} aria-hidden="true" />}
        <span className="klapp-titel">{titel}{unter && <small>{unter}</small>}</span>
        {rechts}<ChevronDown className="pfeil" size={20} aria-hidden="true" />
      </button>
      {/* Inhalt bleibt geladen (z.B. Spaltenzuordnung), ist nur ausgeblendet */}
      <div className="klapp-inhalt" id={id} hidden={!offen}>{children}</div>
    </div>
  )
}

// Reiter: [Schlüssel, Name, Icon, Zahl]; mit Pfeiltasten wechselbar
export function Reiter({ reiter, aktiv, onChange, name }) {
  const ref = useRef(null)
  const taste = (e) => {
    const s = { ArrowRight: 1, ArrowLeft: -1 }[e.key]
    if (!s) return
    const i = reiter.findIndex(([k]) => k === aktiv)
    const neu = (i + s + reiter.length) % reiter.length
    e.preventDefault(); onChange(reiter[neu][0]); ref.current?.querySelectorAll('[role=tab]')[neu]?.focus()
  }
  return (
    <div className="reiter" role="tablist" aria-label={name} ref={ref} onKeyDown={taste}>
      <Tropfen />
      {reiter.map(([k, t, Icon, zahl]) => (
        <button key={k} type="button" role="tab" aria-selected={k === aktiv} tabIndex={k === aktiv ? 0 : -1} className={k === aktiv ? 'an' : ''} onClick={() => onChange(k)}>
          {Icon && <Icon size={18} aria-hidden="true" />}{t}{zahl !== undefined && <span className="zahl">{zahl}</span>}
        </button>
      ))}
    </div>
  )
}

export function Schritte({ aktiv, erledigt, namen = ['Datei wählen', 'Prüfen', 'Herunterladen'] }) {
  return (
    <ol className="schritte" aria-label="Schritte">
      {namen.map((x, i) => {
        const fertig = i < erledigt
        return (
          <li key={x} className={klassen(fertig ? 'fertig' : i === aktiv && 'aktiv')} aria-current={i === aktiv && !fertig ? 'step' : undefined}>
            <span className="kreis" aria-hidden="true">{fertig ? <Check size={18} strokeWidth={3} /> : i + 1}</span>
            <span>{x}{fertig && <span className="nur-vorlesen"> (erledigt)</span>}</span>
          </li>
        )
      })}
    </ol>
  )
}

// ---------------------------------------------------------------------------
//  Reihenfolge ändern: ziehen mit der Maus oder mit den Pfeil-Knöpfen (Tastatur)
// ---------------------------------------------------------------------------
export const verschoben = (liste, von, nach) => { const l = [...liste]; const [x] = l.splice(von, 1); l.splice(nach, 0, x); return l }
export function useZiehen(verschieben) {
  const [von, setVon] = useState(null)
  const [ueber, setUeber] = useState(null)
  const fertig = () => { setVon(null); setUeber(null) }
  return (i) => ({
    draggable: true,
    onDragStart: (e) => { if (e.target.closest('input, textarea, select')) { e.preventDefault(); return } e.stopPropagation(); e.dataTransfer.effectAllowed = 'move'; e.dataTransfer.setData('text/plain', ''); setVon(i) },
    onDragOver: (e) => { if (von !== null) { e.preventDefault(); if (ueber !== i) setUeber(i) } },
    onDrop: (e) => { if (von !== null) { e.preventDefault(); e.stopPropagation(); if (von !== i) verschieben(von, i); fertig() } },
    onDragEnd: fertig,
    zustand: von === i ? 'gezogen' : von !== null && ueber === i && von !== i ? 'ziel-davor' : '',
  })
}
// Liste zum Ordnen mit Ein/Aus: eintraege [{ key, name, unter, icon, an }]
export function Ordnen({ eintraege, onOrdnen, onAn, name }) {
  const ref = useRef(null)
  const ziehen = useZiehen(onOrdnen)
  useNachruecken(ref)
  return (
    <ul className="ordnen" aria-label={name} ref={ref}>
      {eintraege.map((e, i) => {
        const { zustand, ...z } = ziehen(i)
        return (
          <li key={e.key} data-k={e.key} className={klassen(zustand, !e.an && 'aus')} {...z}>
            <GripVertical className="griff" size={19} aria-hidden="true" />
            {e.icon && <e.icon size={20} style={{ color: e.farbe, flex: 'none' }} aria-hidden="true" />}
            <span className="name">{e.name}{e.unter && <small>{e.unter}</small>}</span>
            <Knopf className="klein" art="leise" icon={ArrowUp} title={`${e.name} nach oben`} disabled={!i} onClick={() => onOrdnen(i, i - 1)} />
            <Knopf className="klein" art="leise" icon={ArrowDown} title={`${e.name} nach unten`} disabled={i === eintraege.length - 1} onClick={() => onOrdnen(i, i + 1)} />
            {onAn && <label className="schalter" title={e.an ? 'Wird angezeigt' : 'Ausgeblendet'}><input type="checkbox" role="switch" aria-label={`${e.name} anzeigen`} checked={e.an} disabled={e.fest} onChange={(x) => onAn(i, x.target.checked)} /><span className="bahn" aria-hidden="true" /></label>}
          </li>
        )
      })}
    </ul>
  )
}

// ---------------------------------------------------------------------------
//  Fenster (Dialog): immer zuoberst, Tastatur bleibt drin, Esc schliesst nur das oberste
// ---------------------------------------------------------------------------
const stapel = []
export function Fenster({ titel, unter, icon: Icon, children, zu, schmal, breit, voll, fuss, ungespeichert }) {
  const ref = useRef(null)
  const id = useId()
  const [nachfragen, setNachfragen] = useState(false)
  const schliessen = () => { if (ungespeichert && !nachfragen) setNachfragen(true); else zu() }
  const aktuell = useRef(schliessen)
  aktuell.current = schliessen
  useEffect(() => { if (!ungespeichert) setNachfragen(false) }, [ungespeichert])
  useEffect(() => {
    const vorher = document.activeElement
    const ich = {}
    stapel.push(ich)
    document.documentElement.classList.add('fenster-offen')
    window.dispatchEvent(new Event('fenster-auf'))
    if (!ref.current.contains(document.activeElement)) (ref.current.querySelector('[data-fokus]') || ref.current).focus({ preventScroll: true })
    const taste = (e) => {
      if (stapel[stapel.length - 1] !== ich) return
      if (e.key === 'Escape') { e.preventDefault(); aktuell.current(); return }
      if (e.key !== 'Tab') return
      const f = [...ref.current.querySelectorAll('a[href], button:not(:disabled), input:not(:disabled), select:not(:disabled), textarea:not(:disabled), [tabindex="0"]')]
        .filter((x) => x.offsetParent !== null)
      if (!f.length) return
      const [erstes, letztes] = [f[0], f[f.length - 1]]
      if (e.shiftKey && (document.activeElement === erstes || document.activeElement === ref.current)) { e.preventDefault(); letztes.focus() }
      else if (!e.shiftKey && document.activeElement === letztes) { e.preventDefault(); erstes.focus() }
    }
    window.addEventListener('keydown', taste)
    return () => {
      window.removeEventListener('keydown', taste)
      stapel.splice(stapel.indexOf(ich), 1)
      if (!stapel.length) document.documentElement.classList.remove('fenster-offen')
      vorher?.focus?.({ preventScroll: true })
    }
  }, [])
  return createPortal(
    <div className="overlay" onMouseDown={(e) => { if (e.target === e.currentTarget) schliessen() }}>
      <div className={klassen('fenster', schmal && 'schmal', breit && 'breit', voll && 'voll')} role="dialog" aria-modal="true" aria-labelledby={titel ? id : undefined} tabIndex={-1} ref={ref}>
        <div className="fenster-kopf">
          <div>
            {titel && <h2 id={id}>{Icon && <Icon size={24} aria-hidden="true" />}{titel}</h2>}
            {unter && <div className="fenster-unter">{unter}</div>}
          </div>
          <Knopf art="leise" icon={X} onClick={schliessen} title="Schliessen (Esc)" />
        </div>
        <div className="fenster-inhalt">{children}</div>
        {nachfragen ? (
          <div className="fenster-fuss frage" role="alert">
            <b>Deine Eingaben sind noch nicht gespeichert.</b>
            <div className="zeile"><Knopf onClick={() => setNachfragen(false)} data-fokus>Weiter bearbeiten</Knopf><Knopf art="gefahr" onClick={zu}>Verwerfen</Knopf></div>
          </div>
        ) : fuss && <div className="fenster-fuss">{fuss}</div>}
      </div>
    </div>, document.body)
}

// ---------------------------------------------------------------------------
//  Datei ablegen: hineinziehen (auch daneben auf die Seite) oder auswählen
// ---------------------------------------------------------------------------
const TYP_NAME = { pdf: 'PDF', xlsx: 'Excel', xlsm: 'Excel', xls: 'Excel', csv: 'CSV', pptx: 'PowerPoint', potx: 'PowerPoint-Vorlage',
  png: 'PNG', jpg: 'JPG', jpeg: 'JPG', eml: 'Mail (.eml)', msg: 'Mail (.msg)', txt: 'Text' }
export const typenText = (typen) => {
  const l = [...new Set(typen.map((t) => TYP_NAME[t] || `.${t}`))]
  return l.length > 1 ? `${l.slice(0, -1).join(', ')} oder ${l[l.length - 1]}` : l[0] || ''
}
const ablagen = new Set()

// Diese Seite nimmt Dateien, egal wo sie fallen: fn(Dateien, dataTransfer)
export function useAblage(fn) {
  const aktuell = useRef(fn); aktuell.current = fn
  useEffect(() => { ablagen.add(aktuell); return () => { ablagen.delete(aktuell) } }, [])
}

// Einmal im Gerüst: Datei irgendwo auf die Seite fallen gelassen (der Browser würde sie sonst öffnen und das Tool verlassen).
// sonst(dataTransfer): Die offene Seite nimmt selbst keine Dateien.
export function useSeitenAblage(sonst) {
  const melden = useMeldung()
  useEffect(() => {
    let uhr
    const mitDatei = (e) => [...(e.dataTransfer?.types || [])].includes('Files')
    const ueber = (e) => {
      if (!mitDatei(e)) return
      e.preventDefault()
      const k = document.documentElement.classList
      if (!k.contains('datei-schwebt')) { k.add('datei-schwebt'); window.dispatchEvent(new Event('datei-schwebt')) }
      clearTimeout(uhr); uhr = setTimeout(() => { k.remove('datei-schwebt'); window.dispatchEvent(new Event('datei-schwebt')) }, 250)
    }
    const fallen = (e) => {
      if (!mitDatei(e)) return
      const erledigt = e.defaultPrevented
      e.preventDefault()
      if (erledigt) return
      if (ablagen.size === 1) [...ablagen][0].current(e.dataTransfer.files, e.dataTransfer)
      else if (ablagen.size) melden('Bitte die Datei genau auf eine der Flächen ziehen.', 'info')
      else if (!document.documentElement.classList.contains('fenster-offen')) sonst(e.dataTransfer)
    }
    window.addEventListener('dragover', ueber); window.addEventListener('drop', fallen)
    return () => { window.removeEventListener('dragover', ueber); window.removeEventListener('drop', fallen); clearTimeout(uhr) }
  }, [melden, sonst])
}

export function DateiZeile({ name, info, icon: Icon = FileText, entfernen, entfernenText = 'Entfernen', laeuft }) {
  return (
    <div className="datei">
      {laeuft ? <span className="dreher" aria-hidden="true" /> : <Icon size={20} style={{ color: 'var(--akzent-text)', flex: 'none' }} aria-hidden="true" />}
      <span className="name" title={name}>{name}</span>
      {info && <span className="sehr-leise">{info}</span>}
      {entfernen && <Knopf art="leise" className="klein" icon={X} onClick={entfernen}>{entfernenText}</Knopf>}
    </div>
  )
}

export function Ablage({ typen = [], mehrere = false, onDateien, text, unter, gross, kompakt, dateien = [], entfernen, beispiel, laeuft, einfuegbar }) {
  const [drueber, setDrueber] = useState(false)
  const [schwebt, setSchwebt] = useState(false)          // eine Datei wird irgendwo über die Seite gezogen
  const [dran, setDran] = useState(false)                // der Zeiger ist über der Fläche
  const eingabe = useRef(null), flaeche = useRef(null)
  const melden = useMeldung()
  useEffect(() => {
    const f = () => setSchwebt(document.documentElement.classList.contains('datei-schwebt'))
    window.addEventListener('datei-schwebt', f)
    return () => window.removeEventListener('datei-schwebt', f)
  }, [])
  // Das Wasser steigt der Datei entgegen; beim Fallenlassen spritzt es, beim Lesen wogt es
  const ruhe = kompakt ? 0.1 : 0.15, pegel = laeuft ? 0.62 : drueber ? 0.58 : schwebt ? 0.4 : dran ? ruhe + 0.06 : ruhe
  const passend = (f) => !typen.length || typen.some((t) => f.name.toLowerCase().endsWith(`.${t}`))
  const nehmen = (liste) => {
    const alle = [...liste]
    const ok = alle.filter(passend)
    const falsch = alle.filter((f) => !passend(f))
    if (falsch.length) melden(`«${falsch[0].name}» geht hier nicht. Möglich: ${typenText(typen)}.`, 'fehler')
    if (ok.length > 1 && !mehrere) melden(`Hier geht nur eine Datei – ich nehme «${ok[0].name}».`, 'info')
    if (ok.length) { if (!falsch.length) window.dispatchEvent(new Event('fehler-weg')); onDateien(mehrere ? ok : [ok[0]]) }
  }
  useAblage(nehmen)
  // Screenshot mit Strg + V (nur wo Bilder gelesen werden). Stehen zwei Flächen auf der Seite, nimmt ihn die erste.
  const nehmenRef = useRef(nehmen); nehmenRef.current = nehmen
  useEffect(() => {
    if (!einfuegbar) return undefined
    const f = (e) => {
      if (e.defaultPrevented || ['INPUT', 'TEXTAREA'].includes(e.target?.tagName) || e.clipboardData?.getData('text/plain')) return
      const bild = [...(e.clipboardData?.items || [])].find((x) => x.kind === 'file' && x.type.startsWith('image/'))?.getAsFile()
      if (bild) { e.preventDefault(); nehmenRef.current([new File([bild], `Screenshot.${bild.type === 'image/jpeg' ? 'jpg' : 'png'}`, { type: bild.type })]) }
    }
    window.addEventListener('paste', f)
    return () => window.removeEventListener('paste', f)
  }, [einfuegbar])
  return (
    <div>
      <div className={klassen('ablage', gross && 'gross', kompakt && 'kompakt', drueber && 'drueber')} ref={flaeche} onPointerEnter={() => setDran(true)} onPointerLeave={() => setDran(false)}
        onDragOver={(e) => { e.preventDefault(); setDrueber(true) }} onDragLeave={(e) => { if (!e.currentTarget.contains(e.relatedTarget)) setDrueber(false) }}
        onDrop={(e) => { e.preventDefault(); setDrueber(false); platsch(flaeche.current, e.clientX); welle(e.clientX, e.clientY, 2); nehmen(e.dataTransfer.files) }}
        onClick={(e) => { if (!e.target.closest('button, input')) eingabe.current?.click() }}>
        <Becken pegel={pegel} unruhig={!!laeuft} />
        <span className="ablage-icon" aria-hidden="true">{laeuft ? <span className="dreher" /> : <Upload size={gross ? 32 : 24} />}</span>
        <div className="ablage-text">{text || (mehrere ? 'Dateien hierher ziehen' : 'Datei hierher ziehen')}</div>
        <div className="ablage-knoepfe">
          <Knopf art={gross ? 'haupt' : undefined} laeuft={laeuft} onClick={() => eingabe.current?.click()}>{mehrere ? 'Dateien auswählen' : 'Datei auswählen'}</Knopf>
          {beispiel && <Knopf art="leise" onClick={() => { window.dispatchEvent(new Event('fehler-weg')); beispiel() }}>Mit Beispiel ausprobieren</Knopf>}
        </div>
        <div className="ablage-unter">{unter || typenText(typen)}</div>
        <input ref={eingabe} type="file" multiple={mehrere} accept={typen.map((t) => `.${t}`).join(',')} tabIndex={-1} aria-hidden="true"
          onChange={(e) => { nehmen(e.target.files); e.target.value = '' }} />
      </div>
      {dateien.length > 0 && (
        <div className="dateien">
          {dateien.map((f, i) => (
            <DateiZeile key={`${f.name}-${i}`} name={f.name} info={f.size !== undefined ? `${Math.max(1, Math.round(f.size / 1024))} KB` : ''}
              entfernen={entfernen ? () => entfernen(i) : undefined} />
          ))}
        </div>
      )}
    </div>
  )
}

// ---------------------------------------------------------------------------
//  Markdown (Antworten der KI, Chat) – das Paket dafür kommt erst, wenn es gebraucht wird
// ---------------------------------------------------------------------------
const Markdown = lazy(() => import('./Markdown'))
function vorbereiten(text) {
  return (text || '')
    .replace(/:material\/[a-z_]+:/g, '')
    .replace(/:(gray|grey)\[([^\]]*)\]/g, (_, __, t) => `[${t.replace(/\[|\]/g, '')}](#grau)`)
    .replace(/:(orange|red|green|blue)-badge\[([^\]]*)\]/g, (_, __, t) => `**${t}**`)
    .replace(/:(orange|red|green|blue)\[([^\]]*)\]/g, (_, __, t) => `**${t}**`)
}

export function Md({ text, className = '' }) {
  const t = useMemo(() => vorbereiten(text), [text])
  return (
    <div className={`md ${className}`}>
      <Suspense fallback={<p style={{ whiteSpace: 'pre-line' }}>{t.replace(/\*\*/g, '')}</p>}><Markdown text={t} /></Suspense>
    </div>
  )
}

// ---------------------------------------------------------------------------
//  Tabelle: sortieren (Klick oder Tastatur), suchen, erste Spalte bleibt beim Schieben stehen
// ---------------------------------------------------------------------------
export function zahlFormat(wert, art) {
  if (wert === null || wert === undefined || wert === '') return ''
  if (typeof wert !== 'number') return String(wert)
  if (art === 'prozent') return `${(wert * 100).toFixed(1)} %`
  return art === 'preis' ? preisText(wert) : zahlText(wert)
}

export function Tabelle({ daten, spalten, formate = {}, zeileKlasse, zellen = {}, suchen = true, seite = 150, hoehe, rechts, name = 'Tabelle', leer = 'Keine Einträge.' }) {
  const [sort, setSort] = useState(null)
  const [suche, setSuche] = useState('')
  const [anzahl, setAnzahl] = useState(seite)
  const [gross, setGross] = useState(false)
  const [mehrRechts, setMehrRechts] = useState(false)
  const huelle = useRef(null)
  const alle = useMemo(() => daten?.spalten || [], [daten])
  const zeigen = spalten ? spalten.filter((s) => alle.includes(s)) : alle
  const idx = useMemo(() => Object.fromEntries(alle.map((s, i) => [s, i])), [alle])
  // Art jeder Spalte: vorgegeben oder aus dem Inhalt (nur Zahlen -> rechtsbündig)
  const arten = useMemo(() => Object.fromEntries(alle.map((s, i) => {
    const werte = (daten?.zeilen || []).slice(0, 300).map((z) => z[i]).filter((x) => x !== null && x !== '')
    if (!werte.length || !werte.every((x) => typeof x === 'number')) return [s, null]
    if (formate.prozent?.includes(s) || s.endsWith('%')) return [s, 'prozent']
    if (formate.preis?.includes(s) || ['Alt', 'Neu', 'Differenz'].includes(s)) return [s, 'preis']
    return [s, 'zahl']
  })), [alle, daten, formate])
  // Kurze Werte (Nummern, EAN, Einheiten) nie umbrechen; lange Texte bekommen genug Platz
  const breiten = useMemo(() => Object.fromEntries(alle.map((s, i) => {
    const l = Math.max(0, ...(daten?.zeilen || []).slice(0, 300).map((z) => (z[i] === null || z[i] === undefined ? 0 : String(z[i]).length)))
    return [s, l <= 24 ? 'kurz' : 'lang']
  })), [alle, daten])
  const zeilen = useMemo(() => {
    let z = daten?.zeilen || []
    if (suche.trim()) {
      const q = suche.trim().toLowerCase()
      z = z.filter((r) => r.some((x) => x !== null && String(x).toLowerCase().includes(q)))
    }
    if (sort) {
      const i = idx[sort.spalte]
      z = [...z].sort((a, b) => {
        const x = a[i], y = b[i]
        if (x === null || x === '') return 1
        if (y === null || y === '') return -1
        const r = typeof x === 'number' && typeof y === 'number' ? x - y : String(x).localeCompare(String(y), 'de', { numeric: true })
        return sort.ab ? -r : r
      })
    }
    return z
  }, [daten, suche, sort, idx])
  useEffect(() => {
    const h = huelle.current
    if (!h) return undefined
    const messen = () => setMehrRechts(h.scrollWidth > h.clientWidth + 4)
    messen()
    const o = new ResizeObserver(messen)
    o.observe(h); o.observe(h.firstElementChild)
    return () => o.disconnect()
  }, [daten, gross])
  if (!daten) return null
  const mitSuche = suchen && daten.zeilen.length > 8
  const sortieren = (s) => setSort(sort?.spalte !== s ? { spalte: s, ab: false } : sort.ab ? null : { spalte: s, ab: true })
  const block = (
    <div className="tabelle-block">
      {(mitSuche || rechts || mehrRechts) && (
        <div className="tabelle-kopf">
          {mitSuche ? <Suchfeld wert={suche} onChange={(x) => { setSuche(x); setAnzahl(seite) }} placeholder="In der Tabelle suchen …" name="In der Tabelle suchen" /> : <span />}
          <div className="zeile">{rechts}{!gross && (mehrRechts || daten.zeilen.length > 12) && <Knopf className="klein" icon={Maximize2} title="Tabelle im ganzen Fenster zeigen" onClick={() => setGross(true)}>Gross ansehen</Knopf>}</div>
        </div>
      )}
      <div ref={huelle} className="tabelle-huelle" style={hoehe ? { maxHeight: hoehe } : undefined} tabIndex={0} role="region" aria-label={name}>
        <table className={klassen('tabelle', zeigen.length > 5 && 'breit')}>
          <thead>
            <tr>
              {zeigen.map((s) => {
                const an = sort?.spalte === s
                const Icon = an ? (sort.ab ? ArrowDown : ArrowUp) : ChevronsUpDown
                return (
                  <th key={s} scope="col" className={arten[s] ? 'zahl' : ''} aria-sort={an ? (sort.ab ? 'descending' : 'ascending') : undefined}>
                    <button type="button" onClick={() => sortieren(s)} title={`Nach «${s}» sortieren`}>{s}<Icon size={15} className={an ? 'an' : ''} aria-hidden="true" /></button>
                  </th>
                )
              })}
            </tr>
          </thead>
          <tbody>
            {zeilen.slice(0, anzahl).map((r, i) => (
              <tr key={i} className={zeileKlasse ? zeileKlasse(r, idx) : ''}>
                {zeigen.map((s) => <td key={s} className={arten[s] ? 'zahl' : breiten[s]}>{zellen[s] ? zellen[s](r[idx[s]], r, idx) : zahlFormat(r[idx[s]], arten[s])}</td>)}
              </tr>
            ))}
            {!zeilen.length && <tr><td colSpan={zeigen.length} className="leise">{suche ? `Nichts gefunden zu «${suche}».` : leer}</td></tr>}
          </tbody>
        </table>
      </div>
      <div className="tabelle-fuss">
        <span>{zeilen.length === daten.zeilen.length ? `${zeilen.length} ${zeilen.length === 1 ? 'Zeile' : 'Zeilen'}` : `${zeilen.length} von ${daten.zeilen.length} Zeilen`}
          {daten.gesamt > daten.zeilen.length && !daten.gefiltert && ` (Vorschau, in der Datei sind es ${daten.gesamt})`}
          {mehrRechts && '. Rechts sind noch mehr Spalten – zum Schieben die Leiste unten an der Tabelle ziehen.'}</span>
        {zeilen.length > anzahl && <Knopf className="klein" onClick={() => setAnzahl(anzahl + seite * 2)}>Mehr zeigen</Knopf>}
      </div>
    </div>
  )
  return gross ? <Fenster titel={name} voll zu={() => setGross(false)}>{block}</Fenster> : block
}
