// Gemeinsame Bausteine der Oberfläche
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import {
  AlertTriangle, CheckCircle2, ChevronDown, CircleAlert, FileText, Info, Upload, X,
} from 'lucide-react'

// ---------------------------------------------------------------------------
//  Meldungen unten rechts
// ---------------------------------------------------------------------------
const MeldungKontext = createContext(() => {})
export const useMeldung = () => useContext(MeldungKontext)

export function MeldungAnbieter({ children }) {
  const [liste, setListe] = useState([])
  const melden = useCallback((text, art = 'ok') => {
    const id = Math.random()
    setListe((l) => [...l, { id, text, art }])
    setTimeout(() => setListe((l) => l.filter((x) => x.id !== id)), art === 'fehler' ? 6500 : 3500)
  }, [])
  return (
    <MeldungKontext.Provider value={melden}>
      {children}
      <div className="meldungen" role="status" aria-live="polite">
        {liste.map((m) => (
          <div key={m.id} className={`meldung ${m.art}`}>
            {m.art === 'fehler' ? <CircleAlert size={20} /> : <CheckCircle2 size={20} />}
            <span>{m.text}</span>
          </div>
        ))}
      </div>
    </MeldungKontext.Provider>
  )
}

// Aktion mit Lade-Zustand und Fehlermeldung
export function useAktion() {
  const melden = useMeldung()
  const [laeuft, setLaeuft] = useState(false)
  const los = useCallback(async (fn, okText) => {
    setLaeuft(true)
    try {
      const r = await fn()
      if (okText) melden(okText)
      return r
    } catch (e) {
      melden(e.message || String(e), 'fehler')
      return undefined
    } finally {
      setLaeuft(false)
    }
  }, [melden])
  return [laeuft, los]
}

// Daten laden (mit neu laden)
export function useDaten(laden, abh = []) {
  const [daten, setDaten] = useState(null)
  const [fehler, setFehler] = useState(null)
  const nr = useRef(0)
  const neu = useCallback(async () => {
    const meine = ++nr.current
    try {
      const d = await laden()
      if (meine === nr.current) { setDaten(d); setFehler(null) }
      return d
    } catch (e) {
      if (meine === nr.current) setFehler(e.message)
      return null
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, abh)
  useEffect(() => { neu() }, [neu])
  return [daten, neu, fehler, setDaten]
}

// ---------------------------------------------------------------------------
//  Kleine Bausteine
// ---------------------------------------------------------------------------
export function Kopf({ titel, text, icon: Icon, farbe = 'var(--akzent-text)' }) {
  return (
    <div className="kopf">
      <h1>
        {Icon && <span className="kopf-icon" style={{ color: farbe, background: `color-mix(in srgb, ${farbe} 14%, transparent)` }}><Icon size={26} /></span>}
        {titel}
      </h1>
      {text && <p>{text}</p>}
    </div>
  )
}

export function Karte({ children, className = '', style, ...rest }) {
  return <div className={`karte ${className}`} style={style} {...rest}>{children}</div>
}

export function Knopf({ children, art, icon: Icon, laeuft, className = '', ...rest }) {
  const klassen = ['knopf', art === 'haupt' && 'haupt', art === 'leise' && 'leise-knopf', art === 'gefahr' && 'gefahr', className]
    .filter(Boolean).join(' ')
  return (
    <button type="button" className={klassen} disabled={laeuft || rest.disabled} {...rest}>
      {laeuft ? <span className="dreher" /> : Icon && <Icon size={18} />}
      {children}
    </button>
  )
}

export function Badge({ children, farbe = '', icon: Icon, title }) {
  return <span className={`badge ${farbe}`} title={title}>{Icon && <Icon />}{children}</span>
}

export function Hinweis({ art = 'info', children }) {
  const Icon = { info: Info, warnung: AlertTriangle, fehler: CircleAlert, ok: CheckCircle2 }[art]
  return <div className={`hinweis ${art}`}><Icon size={19} /><div>{children}</div></div>
}

export function Laedt({ text = 'Wird geladen …' }) {
  return <div className="laedt"><span className="dreher" />{text}</div>
}

export function Balken({ anteil, unbestimmt }) {
  return <div className={`balken ${unbestimmt ? 'unbestimmt' : ''}`}><i style={{ width: `${Math.round((anteil || 0) * 100)}%` }} /></div>
}

export function Leer({ icon: Icon = Info, children }) {
  return <div className="leer"><Icon size={34} /><div>{children}</div></div>
}

export function Kennzahlen({ liste }) {
  return (
    <div className="kennzahlen">
      {liste.map(([name, wert, unter]) => (
        <Karte key={name} className="kennzahl">
          <div className="name">{name}</div>
          <div className="wert">{wert}</div>
          {unter && <div className="unter">{unter}</div>}
        </Karte>
      ))}
    </div>
  )
}

export function Schalter({ an, onChange, children, title }) {
  return (
    <label className="schalter" title={title}>
      <input type="checkbox" checked={!!an} onChange={(e) => onChange(e.target.checked)} />
      <span className="bahn" />
      {children}
    </label>
  )
}

export function Segmente({ optionen, wert, onChange }) {
  return (
    <div className="segmente" role="tablist">
      {optionen.map((o) => {
        const [k, t] = Array.isArray(o) ? o : [o, o]
        return <button key={k} type="button" className={k === wert ? 'an' : ''} onClick={() => onChange(k)}>{t}</button>
      })}
    </div>
  )
}

export function Pillen({ optionen, gewaehlt, onChange, mehrfach = true }) {
  return (
    <div className="pillen">
      {optionen.map((o) => {
        const [k, t] = Array.isArray(o) ? o : [o, o]
        const an = mehrfach ? gewaehlt.includes(k) : gewaehlt === k
        return (
          <button key={k} type="button" className={`pille ${an ? 'an' : ''}`}
            onClick={() => onChange(mehrfach ? (an ? gewaehlt.filter((x) => x !== k) : [...gewaehlt, k]) : k)}>
            {t}
          </button>
        )
      })}
    </div>
  )
}

export function Feld({ titel, hilfe, children }) {
  return (
    <div className="feld-gruppe">
      {titel && <label>{titel}</label>}
      {children}
      {hilfe && <div className="hilfe">{hilfe}</div>}
    </div>
  )
}

export function Auswahl({ wert, optionen, onChange, leer, ...rest }) {
  return (
    <select className="feld" value={wert ?? ''} onChange={(e) => onChange(e.target.value)} {...rest}>
      {leer !== undefined && <option value="">{leer}</option>}
      {optionen.map((o) => {
        const [k, t] = Array.isArray(o) ? o : [o, o]
        return <option key={k} value={k}>{t}</option>
      })}
    </select>
  )
}

export function Klapp({ titel, icon: Icon, offen: anfangOffen = false, children, rechts }) {
  const [offen, setOffen] = useState(anfangOffen)
  useEffect(() => { if (anfangOffen) setOffen(true) }, [anfangOffen])
  return (
    <div className={`klapp ${offen ? 'offen' : ''}`}>
      <button type="button" onClick={() => setOffen(!offen)} aria-expanded={offen}>
        {Icon && <Icon size={18} />}<span>{titel}</span>{rechts}<ChevronDown className="pfeil" size={18} />
      </button>
      {/* Inhalt bleibt geladen (z.B. Spaltenzuordnung), ist nur ausgeblendet */}
      <div className="klapp-inhalt" hidden={!offen}>{children}</div>
    </div>
  )
}

export function Reiter({ reiter, aktiv, onChange }) {
  return (
    <div className="reiter" role="tablist">
      {reiter.map(([k, t, Icon]) => (
        <button key={k} type="button" className={k === aktiv ? 'an' : ''} onClick={() => onChange(k)}>
          {Icon && <Icon size={16} />}{t}
        </button>
      ))}
    </div>
  )
}

export function Schritte({ aktiv, erledigt, namen = ['Datei hineinziehen', 'Prüfen', 'Herunterladen'] }) {
  return (
    <div className="schritte">
      {namen.map((n, i) => (
        <div key={n} style={{ display: 'contents' }}>
          {i > 0 && <span className={`linie ${i <= erledigt ? 'fertig' : ''}`} />}
          <span className={`schritt ${i < erledigt ? 'fertig' : i === aktiv ? 'aktiv' : ''}`}>
            <span className="kreis">{i < erledigt ? '✓' : i + 1}</span>{n}
          </span>
        </div>
      ))}
    </div>
  )
}

// ---------------------------------------------------------------------------
//  Fenster
// ---------------------------------------------------------------------------
export function Fenster({ titel, children, zu, schmal, breit }) {
  useEffect(() => {
    const taste = (e) => { if (e.key === 'Escape') zu() }
    window.addEventListener('keydown', taste)
    return () => window.removeEventListener('keydown', taste)
  }, [zu])
  return (
    <div className="overlay" onMouseDown={(e) => { if (e.target === e.currentTarget) zu() }}>
      <div className={`fenster ${schmal ? 'schmal' : ''} ${breit ? 'breit' : ''}`} role="dialog" aria-modal="true" aria-label={titel}>
        <Knopf art="leise" className="rund fenster-zu" icon={X} onClick={zu} aria-label="Schliessen" />
        {titel && <h2>{titel}</h2>}
        {children}
      </div>
    </div>
  )
}

// ---------------------------------------------------------------------------
//  Ablage-Fläche (Drag & Drop)
// ---------------------------------------------------------------------------
export function Ablage({ typen = [], mehrere = false, onDateien, text, unter, gross, kompakt, dateien = [], entfernen }) {
  const [drueber, setDrueber] = useState(false)
  const eingabe = useRef(null)
  const passend = (f) => !typen.length || typen.some((t) => f.name.toLowerCase().endsWith(`.${t}`))
  const nehmen = (liste) => {
    const ok = [...liste].filter(passend)
    if (ok.length) onDateien(mehrere ? ok : [ok[0]])
  }
  return (
    <div>
      <div
        className={`ablage ${gross ? 'gross' : ''} ${kompakt ? 'kompakt' : ''} ${drueber ? 'drueber' : ''}`}
        onClick={() => eingabe.current?.click()}
        onDragOver={(e) => { e.preventDefault(); setDrueber(true) }}
        onDragLeave={() => setDrueber(false)}
        onDrop={(e) => { e.preventDefault(); setDrueber(false); nehmen(e.dataTransfer.files) }}
        role="button" tabIndex={0}
        onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') eingabe.current?.click() }}
      >
        <span className="ablage-icon"><Upload size={gross ? 36 : 28} /></span>
        <div className="ablage-text">{text || (mehrere ? 'Dateien hierher ziehen' : 'Datei hierher ziehen')}<br />
          <span style={{ fontWeight: 600, fontSize: '0.8em', color: 'var(--text2)' }}>oder klicken und auswählen</span></div>
        <div className="ablage-unter">{unter || (typen.length ? typen.map((t) => `.${t}`).join(' · ') : '')}</div>
        <input ref={eingabe} type="file" multiple={mehrere} accept={typen.map((t) => `.${t}`).join(',')}
          onChange={(e) => { nehmen(e.target.files); e.target.value = '' }} />
      </div>
      {dateien.length > 0 && (
        <div className="dateien">
          {dateien.map((f, i) => (
            <div key={`${f.name}-${i}`} className="datei">
              <FileText size={18} style={{ color: 'var(--akzent-text)' }} />
              <span className="name">{f.name}</span>
              {f.size !== undefined && <span className="sehr-leise">{Math.max(1, Math.round(f.size / 1024))} KB</span>}
              {entfernen && <Knopf art="leise" className="klein rund" icon={X} onClick={() => entfernen(i)} aria-label="Entfernen" />}
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

// ---------------------------------------------------------------------------
//  Markdown (Antworten der KI, Chat)
// ---------------------------------------------------------------------------
function vorbereiten(text) {
  return (text || '')
    .replace(/:material\/[a-z_]+:/g, '')
    .replace(/:(gray|grey)\[([^\]]*)\]/g, (_, __, t) => `[${t}](#grau)`)
    .replace(/:(orange|red|green|blue)-badge\[([^\]]*)\]/g, (_, __, t) => `**${t}**`)
    .replace(/:(orange|red|green|blue)\[([^\]]*)\]/g, (_, __, t) => `**${t}**`)
}

export function Md({ text, className = '' }) {
  const t = useMemo(() => vorbereiten(text), [text])
  return (
    <div className={`md ${className}`}>
      <ReactMarkdown remarkPlugins={[remarkGfm]} components={{
        a: ({ href, children }) => (href === '#grau' ? <span className="grau">{children}</span>
          : <a href={href} target="_blank" rel="noreferrer">{children}</a>),
      }}>{t}</ReactMarkdown>
    </div>
  )
}

// ---------------------------------------------------------------------------
//  Tabelle (sortieren, suchen, Seiten)
// ---------------------------------------------------------------------------
export function zahlFormat(wert, art) {
  if (wert === null || wert === undefined || wert === '') return ''
  if (typeof wert !== 'number') return String(wert)
  if (art === 'prozent') return `${(wert * 100).toFixed(1)} %`
  if (art === 'preis') return wert.toLocaleString('de-CH', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
  return wert.toLocaleString('de-CH', { maximumFractionDigits: 4 })
}

export function Tabelle({ daten, spalten, formate = {}, zeileKlasse, suchen = true, seite = 150, hoehe }) {
  const [sort, setSort] = useState(null)
  const [suche, setSuche] = useState('')
  const [anzahl, setAnzahl] = useState(seite)
  const alle = daten?.spalten || []
  const zeigen = spalten ? spalten.filter((s) => alle.includes(s)) : alle
  const idx = Object.fromEntries(alle.map((s, i) => [s, i]))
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
        const r = typeof x === 'number' && typeof y === 'number' ? x - y : String(x).localeCompare(String(y), 'de')
        return sort.ab ? -r : r
      })
    }
    return z
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [daten, suche, sort])
  if (!daten) return null
  const art = (s) => (formate.preis?.includes(s) || s === 'Alt' || s === 'Neu' || s === 'Differenz' ? 'preis'
    : formate.prozent?.includes(s) || s === 'Differenz %' ? 'prozent' : formate.zahl?.includes(s) ? 'zahl' : null)
  return (
    <div>
      {suchen && (daten.zeilen.length > 8) && (
        <input className="feld" style={{ maxWidth: 360, marginBottom: 10 }} placeholder="In der Tabelle suchen …"
          value={suche} onChange={(e) => { setSuche(e.target.value); setAnzahl(seite) }} />
      )}
      <div className="tabelle-huelle" style={hoehe ? { maxHeight: hoehe } : undefined}>
        <table className="tabelle">
          <thead>
            <tr>
              {zeigen.map((s) => (
                <th key={s} className={art(s) ? 'zahl' : ''}
                  onClick={() => setSort(sort?.spalte === s ? { spalte: s, ab: !sort.ab } : { spalte: s, ab: false })}>
                  {s}{sort?.spalte === s ? (sort.ab ? ' ↓' : ' ↑') : ''}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {zeilen.slice(0, anzahl).map((r, n) => (
              <tr key={n} className={zeileKlasse ? zeileKlasse(r, idx) : ''}>
                {zeigen.map((s) => {
                  const a = art(s)
                  return <td key={s} className={a ? 'zahl' : ''}>{zahlFormat(r[idx[s]], a)}</td>
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="tabelle-fuss">
        <span>{zeilen.length === daten.zeilen.length ? `${zeilen.length} Zeilen` : `${zeilen.length} von ${daten.zeilen.length} Zeilen`}
          {daten.gesamt > daten.zeilen.length && ` (Vorschau, insgesamt ${daten.gesamt})`}</span>
        {zeilen.length > anzahl && <Knopf className="klein" onClick={() => setAnzahl(anzahl + seite * 2)}>Mehr zeigen</Knopf>}
      </div>
    </div>
  )
}

export function datumText(iso, mitZeit = true) {
  if (!iso) return ''
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return ''
  const t = d.toLocaleDateString('de-CH', { day: '2-digit', month: '2-digit' })
  return mitZeit ? `${t} ${d.toLocaleTimeString('de-CH', { hour: '2-digit', minute: '2-digit' })}` : t
}
