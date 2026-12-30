// Eine Nachricht im Gespräch: deine rechts, die Antwort links mit Knöpfen, Mails, Aufgaben oder einem kleinen Formular
import { memo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { BadgeCheck, CircleHelp, Eye, Paperclip, Table2 } from 'lucide-react'
import { post } from './api'
import { AbhakKreis } from './Aufgabe'
import { kopieren } from './Entwurf'
import { nochmals, senden, tafelZeigen } from './gespraech'
import { PmZeichen } from './teile'
import { fristSatz } from './texte'
import { seiteOeffnen } from './uebergabe'
import { Feld, Knopf, Md, useAktion, useMeldung } from './ui'
import { DateiChip, KiZeichen } from './Zeichen'

function Knoepfe({ liste, gesperrt }) {
  const navigate = useNavigate()
  const melden = useMeldung()
  const los = (k) => {
    if (k.aktion) senden({ name: k.name, aktion: k.aktion })
    else if (k.seite) seiteOeffnen(navigate, k.seite)
    else if (k.kopieren) kopieren(k.kopieren, melden)
    else if (k.nochmals) nochmals()
    else if (k.aussehen) window.dispatchEvent(new Event('aussehen-oeffnen'))
  }
  const dateien = liste.filter((k) => k.datei), rest = liste.filter((k) => !k.datei)
  const sperre = (k) => gesperrt && !!(k.aktion || k.nochmals)
  return (
    <>
      {dateien.length > 0 && <div className="knopf-dateien">{dateien.map((k) => <DateiChip key={k.name} name={k.datei} umfang={k.unter} title={`${k.datei} nehmen`} onClick={sperre(k) ? undefined : () => los(k)} />)}</div>}
      {rest.length > 0 && <div className="knopfreihe">{rest.map((k, i) => <Knopf key={`${k.name}${i}`} art={k.haupt ? 'haupt' : k.leise ? 'leise' : undefined} disabled={sperre(k)} title={k.unter || undefined} onClick={() => los(k)}>{k.name}</Knopf>)}</div>}
    </>
  )
}

function Mails({ mails, hinweis, gesperrt }) {
  const [laeuft, los] = useAktion()
  const oeffnen = (m) => los(() => post('/outlook/oeffnen', { mail_id: m.id, store_id: m.store_id, betreff: m.betreff, datum: m.datum }), 'In Outlook geöffnet')
  return (
    <ol className="nachricht-liste">
      {mails.map((m, i) => (
        <li key={m.id}>
          {mails.length > 1 && <span className="nr" aria-hidden="true">{i + 1}</span>}
          <button type="button" className="lz-text" disabled={laeuft || m.quelle !== 'outlook'} onClick={() => oeffnen(m)} title={m.quelle === 'outlook' ? 'In Outlook öffnen' : undefined}>
            <b>{m.von}{m.ungelesen && <span className="punkt-neu" aria-label="ungelesen" />}</b><small>{m.betreff}</small>
            <small className="wann">{m.wann}{m.anhaenge.length > 0 && <><Paperclip size={14} aria-hidden="true" />{m.anhaenge.length === 1 ? m.anhaenge[0] : `${m.anhaenge.length} Anhänge`}</>}</small>
          </button>
          <Knopf className="klein" disabled={gesperrt} onClick={() => senden({ name: `Antwort an ${m.von}`, aktion: { werkzeug: 'antwort', dateien: [], werte: { mail: m.id, text: hinweis || '' } } })}>Antworten</Knopf>
        </li>
      ))}
    </ol>
  )
}

function Aufgaben({ liste }) {
  const navigate = useNavigate()
  const [weg, setWeg] = useState([])
  return (
    <ul className="nachricht-liste">
      {liste.map((a) => (
        <li key={a.id} className={weg.includes(a.id) ? 'weg' : ''}>
          <AbhakKreis a={a} fertig={() => {}} setWeg={(w) => setWeg((l) => (w ? [...l, a.id] : l.filter((x) => x !== a.id)))} />
          <button type="button" className="lz-text" onClick={() => navigate(`/aufgaben?auf=${a.id}`)}><b>{a.titel}</b>{a.titel !== a.text && <small>{a.text}</small>}<small className={['Überfällig', 'Heute'].includes(a.gruppe) ? 'rot' : ''}>{fristSatz(a.frist)}</small></button>
          <PmZeichen name={a.pm} farbe={a.farbe} />
        </li>
      ))}
    </ul>
  )
}

// Was noch fehlt, gleich hier ausfüllen (z.B. Vorlage-Artikel und Kreditorennummer)
function Formular({ b, gesperrt }) {
  const [werte, setWerte] = useState(() => Object.fromEntries(b.felder.map((f) => [f.key, f.wert || ''])))
  return (
    <form className="nachricht-formular" onSubmit={(e) => { e.preventDefault(); senden({ name: b.knopf, aktion: { ...b.aktion, werte: { ...b.aktion.werte, felder: werte } } }) }}>
      {b.felder.map((f) => <Feld key={f.key} titel={f.name} hilfe={f.hilfe}><input className="feld" value={werte[f.key]} disabled={gesperrt} onChange={(e) => setWerte({ ...werte, [f.key]: e.target.value })} autoComplete="off" /></Feld>)}
      <Knopf art="haupt" type="submit" disabled={gesperrt || !Object.values(werte).some((x) => x.trim())}>{b.knopf}</Knopf>
    </form>
  )
}

export function Du({ m }) {
  return (
    <div className="von-dir">
      {m.dateien?.length > 0 && <div className="dateien-dabei">{m.dateien.map((d, i) => <DateiChip key={i} name={d.name} />)}</div>}
      {m.tabelle && <span className="chip"><span className="chip-inhalt"><em style={{ '--f': '#0F6A62' }}><Table2 size={18} aria-hidden="true" /></em><span className="chip-text">Eingefügte Tabelle</span></span></span>}
      {m.text && <div className="blase">{m.text}</div>}
    </div>
  )
}

/** offen: Das Ergebnis dieser Nachricht steht gerade rechts · letzte: Nur bei der letzten Nachricht ist das Formular noch offen */
export default memo(function Nachricht({ m, offen, letzte, arbeitet }) {
  const e = m.ergebnis
  const marke = m.marke && !(m.marke === 'ohne KI' && e) && m.marke        // dass Umwandeln ohne KI geht, muss nicht jedes Mal dastehen
  const pruefen = marke && /prüfen/.test(marke), MarkeIcon = pruefen ? CircleHelp : BadgeCheck
  return (
    <div className="von-ki">
      <KiZeichen />
      <div className="ki-text">
        {m.kopf && <h3>{m.kopf}</h3>}
        {m.text && <Md text={m.text} />}
        {marke && <span className={`marke-k ${pruefen ? 'gelb' : ''}`}><MarkeIcon size={17} aria-hidden="true" />{marke}</span>}
        {m.mails?.length > 0 && <Mails mails={m.mails} hinweis={m.hinweis_fuer_antwort} gesperrt={arbeitet} />}
        {m.aufgaben?.length > 0 && <Aufgaben liste={m.aufgaben} />}
        {m.braucht && letzte && <Formular b={m.braucht} gesperrt={arbeitet} />}
        {e && !offen && <button type="button" className="ergebnis-zeile" onClick={() => tafelZeigen(m.nr)}><Eye size={18} aria-hidden="true" /><span><b>{e.titel}</b>{e.unter && <small>{e.unter}</small>}</span><span className="was">ansehen</span></button>}
        {m.knoepfe?.length > 0 && <Knoepfe liste={m.knoepfe} gesperrt={arbeitet} />}
        {m.info && <p className="ki-info">{m.info}</p>}
      </div>
    </div>
  )
})
