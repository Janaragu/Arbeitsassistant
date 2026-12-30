// Suche (Strg+K): Seiten, Aufgaben, Dokumente und Aktionen an einem Ort – oder die Frage dem Assistenten geben
import { useEffect, useMemo, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { useNavigate } from 'react-router-dom'
import { ALargeSmall, Bot, FileText, Lightbulb, Megaphone, Palette, Plus, Search } from 'lucide-react'
import { get } from './api'
import { useThema } from './anzeige'
import { Tropfen } from './fluss'
import { AufgabeTitel, kachelIcon } from './teile'
import { fristSatz, mailTitelText } from './texte'
import { ALLE_SEITEN } from './menue'
import { aussehenWaehlen } from './profil'
import { STILE } from './stile'

const klein = (x) => (x || '').toLowerCase()
const passt = (q, ...teile) => { const t = klein(teile.join(' ')); return q.split(/\s+/).every((w) => t.includes(w)) }

export default function Suche({ zu, anzeige }) {
  const { farbe, thema, setzen } = useThema()
  const navigate = useNavigate()
  const [text, setText] = useState('')
  const [an, setAn] = useState(0)
  const [aufgaben, setAufgaben] = useState([])
  const [dokumente, setDokumente] = useState([])
  const liste = useRef(null)
  const eingabe = useRef(null)
  useEffect(() => {
    const vorher = document.activeElement
    eingabe.current?.focus()
    get('/aufgaben').then((d) => setAufgaben(d.aufgaben)).catch(() => {})
    get('/wissen').then((d) => setDokumente(d.dokumente)).catch(() => {})
    document.documentElement.classList.add('fenster-offen')
    // Esc schliesst auch, wenn der Zeiger gerade woanders steht als im Eingabefeld
    const esc = (e) => { if (e.key === 'Escape' && !e.defaultPrevented) { e.preventDefault(); zu() } else if (!e.ctrlKey && !e.metaKey && !e.altKey && e.key.length === 1 && document.activeElement !== eingabe.current) eingabe.current?.focus() }
    window.addEventListener('keydown', esc)
    return () => { window.removeEventListener('keydown', esc); document.documentElement.classList.remove('fenster-offen'); vorher?.focus?.({ preventScroll: true }) }
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  const q = klein(text).trim()
  const gruppen = useMemo(() => {
    const seiten = ALLE_SEITEN.filter((s) => !q || passt(q, s.name, s.worte))
      .map((s) => ({ key: s.pfad, titel: s.name, icon: s.icon, farbe: farbe(s.farbe), los: () => navigate(s.pfad) }))
    const aktionen = [
      { key: 'neu', titel: 'Neue Aufgabe', unter: 'Selbst etwas notieren', icon: Plus, farbe: farbe('aufgaben'), worte: 'todo notieren erinnern', los: () => navigate('/aufgaben?neu=1') },
      { key: 'mpt', titel: 'MPT einlesen', unter: 'Screenshot oder kopierte Zeilen', icon: Megaphone, farbe: farbe('trends'), worte: 'marketing screenshot', los: () => navigate('/aufgaben?mpt=1') },
      { key: 'schrift', titel: 'Aussehen anpassen', unter: 'Design, Farbe, Schrift, Kontrast', icon: ALargeSmall, farbe: farbe('einstellungen'), worte: 'gross klein lesen brille schriftgrösse design thema', los: anzeige },
      { key: 'licht', titel: thema === 'hell' ? 'Auf Dunkel wechseln' : 'Auf Hell wechseln', icon: Lightbulb, farbe: farbe('vergleich'), worte: 'dunkel hell licht design', los: () => setzen({ thema: thema === 'hell' ? 'dunkel' : 'hell' }) },
    ].filter((x) => !q || passt(q, x.titel, x.worte, x.unter))
    if (!q) return [['Aktionen', aktionen], ['Seiten', seiten]]
    const a = aufgaben.filter((x) => passt(q, x.text, x.betreff, x.absender, x.auftraggeber, x.pm, x.kachel, (x.stichworte || []).join(' '), x.details?.name, x.details?.budget))
      .slice(0, 7).map((x) => ({ key: `a${x.id}`, titel: <AufgabeTitel a={x} />, name: x.mail_id ? mailTitelText(x) : x.text,
        unter: [x.mail_id && x.betreff ? x.text : null, fristSatz(x.frist), x.pm].filter(Boolean).join(', '), icon: kachelIcon(x.kachel), farbe: farbe('aufgaben'), los: () => navigate(`/aufgaben?auf=${x.id}`) }))
    const d = dokumente.filter((x) => passt(q, x.name)).slice(0, 4)
      .map((x) => ({ key: `d${x.id}`, titel: x.name, unter: 'In «Dokumente fragen» dazu etwas fragen', icon: FileText, farbe: farbe('wissen'), los: () => navigate(`/wissen?frage=${encodeURIComponent(`${x.name.replace(/\.[^.]+$/, '').replace(/_/g, ' ')}: `)}`) }))
    const designs = q.length > 2 ? STILE.filter((x) => passt(q, 'design stil', x.name) && (passt(q, x.name) || /design|stil/.test(q))).slice(0, 11)
      .map((x) => ({ key: `s-${x.key}`, titel: `Design «${x.name}»`, unter: x.text, icon: Palette, farbe: farbe('einstellungen'), los: () => aussehenWaehlen({ stil: x.key }) })) : []
    const frage = [
      { key: 'frage', titel: 'Den Assistenten fragen', unter: `«${text.trim()}»`, icon: Bot, farbe: farbe('start'), los: () => navigate('/', { state: { frage: text.trim() } }) },
      ...(q.length > 3 ? [{ key: 'notieren', titel: 'Als Aufgabe notieren', unter: `«${text.trim()}»`, icon: Plus, farbe: farbe('aufgaben'), los: () => navigate(`/aufgaben?neu=1&text=${encodeURIComponent(text.trim())}`) }] : []),
    ]
    return [['Aufgaben', a], ['Seiten', seiten], ['Aktionen', [...aktionen, ...designs]], ['Dokumente', d], ['Mit diesem Text', frage]].filter(([, l]) => l.length)
  }, [q, text, aufgaben, dokumente, farbe, thema, navigate, setzen, anzeige])

  const flach = gruppen.flatMap(([, l]) => l)
  useEffect(() => setAn(0), [q])
  useEffect(() => { liste.current?.querySelector('.an')?.scrollIntoView({ block: 'nearest' }) }, [an])
  const los = (x) => { zu(); x?.los() }
  const taste = (e) => {
    if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); zu() }
    if (e.key === 'ArrowDown') { e.preventDefault(); setAn((i) => (i + 1) % flach.length) }
    if (e.key === 'ArrowUp') { e.preventDefault(); setAn((i) => (i - 1 + flach.length) % flach.length) }
    if (e.key === 'Enter') { e.preventDefault(); los(flach[an]) }
    if (e.key === 'Tab') e.preventDefault()
  }
  let nr = -1
  return createPortal(
    <div className="overlay" onMouseDown={(e) => { if (e.target === e.currentTarget) zu() }}>
      <div className="suche-fenster" role="dialog" aria-modal="true" aria-label="Suchen" onKeyDown={taste}>
        <div className="suche-eingabe">
          <Search size={24} aria-hidden="true" />
          <input ref={eingabe} value={text} onChange={(e) => setText(e.target.value)} placeholder="Wonach suchst du?" aria-label="Wonach suchst du?"
            role="combobox" aria-expanded="true" aria-controls="suche-liste" aria-activedescendant={flach[an] ? `s-${flach[an].key}` : undefined} />
        </div>
        <div className="suche-liste" id="suche-liste" role="listbox" ref={liste}>
          <Tropfen />
          {gruppen.map(([name, l]) => (
            <div key={name} role="group" aria-label={name}>
              <h3>{name}</h3>
              {l.map((x) => {
                nr += 1
                const i = nr
                return (
                  <button key={x.key} id={`s-${x.key}`} type="button" role="option" aria-selected={i === an} tabIndex={-1} className={`suche-treffer ${i === an ? 'an' : ''}`}
                    onMouseMove={() => { if (an !== i) setAn(i) }} onClick={() => los(x)}>
                    <span className="suche-zeichen" style={{ '--f': x.farbe }} aria-hidden="true"><x.icon size={19} /></span>
                    <div><b>{x.titel}</b>{x.unter && <small>{x.unter}</small>}</div>
                  </button>
                )
              })}
            </div>
          ))}
        </div>
        <div className="suche-fuss"><span><kbd>↑</kbd> <kbd>↓</kbd> wählen</span><span><kbd>Enter</kbd> öffnen</span><span><kbd>Esc</kbd> schliessen</span></div>
      </div>
    </div>, document.body)
}
