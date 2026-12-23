// Chatbot unten rechts (auf allen Seiten ausser Start): Fragen zu Mails, Aufgaben und Dokumenten
import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Bot, Maximize2, Minimize2, Send, Trash2, X, Inbox, Download, Table2 } from 'lucide-react'
import { get, herunterladen, post } from './api'
import { aufteilen } from './seiten/TabelleExcel'
import { Knopf, Md, Pillen, useAktion } from './ui'

// Eingefügte Tabelle (aus Mail oder Excel kopiert) – Antwort mit Vorschau und Excel-Knopf
function TabellenAntwort({ erg, los }) {
  const navigate = useNavigate()
  const tabellen = erg.tabellen.map((t) => ({ titel: t.titel, ...aufteilen(t, t.kopf) }))
  const t = tabellen[0]
  return (
    <div style={{ marginTop: 8 }}>
      <div className="chat-tabelle">
        <table>
          <thead><tr>{t.spalten.map((s, i) => <th key={i}>{s}</th>)}</tr></thead>
          <tbody>{t.zeilen.slice(0, 5).map((z, i) => <tr key={i}>{t.spalten.map((_, j) => <td key={j}>{z[j]}</td>)}</tr>)}</tbody>
        </table>
      </div>
      {t.zeilen.length > 5 && <div className="sehr-leise">… und {t.zeilen.length - 5} weitere Zeilen</div>}
      {erg.pruefung?.length > 0 && <div className="sehr-leise" style={{ color: 'var(--gelb)', marginTop: 4 }}>Bitte prüfen: {erg.pruefung.join(' · ')}</div>}
      <div className="zeile" style={{ marginTop: 8, flexWrap: 'wrap', gap: 8 }}>
        <Knopf className="klein" art="haupt" icon={Download}
          onClick={() => los(() => herunterladen('/einfuegen/excel', { dateiname: 'Tabelle aus Mail', tabellen }, 'Tabelle aus Mail.xlsx'), 'Excel gespeichert')}>Als Excel herunterladen</Knopf>
        <Knopf className="klein" icon={Table2} onClick={() => { sessionStorage.setItem('tabelle_uebergabe', JSON.stringify(erg)); navigate('/tabelle') }}>Genauer ansehen</Knopf>
      </div>
    </div>
  )
}

function istTabelle(html, text) {
  if (/<table[\s>]/i.test(html || '')) return true
  const zeilen = (text || '').split(/\r?\n/).filter((z) => z.trim())
  return zeilen.length >= 2 && zeilen.filter((z) => z.includes('\t')).length >= 2
}

const VORSCHLAEGE = ['Welche Aufgaben habe ich heute?', 'Bei welchen Mails wird eine Antwort erwartet?',
  'Welche Mails habe ich übersehen?', 'Hilfe']

export default function Chat() {
  const [offen, setOffen] = useState(false)
  const [gross, setGross] = useState(false)
  const [verlauf, setVerlauf] = useState(() => {
    try { return JSON.parse(sessionStorage.getItem('chat') || '[]') } catch (e) { return [] }
  })
  const [frage, setFrage] = useState('')
  const [laeuft, los] = useAktion()
  const [postfach, setPostfach] = useState(null)
  const unten = useRef(null)
  useEffect(() => {
    try {
      // grosse Tabellen nicht im Verlauf speichern (Speicher im Browser ist begrenzt)
      const klein = verlauf.slice(-30).map((n) => (n.tabelle && JSON.stringify(n.tabelle).length > 300000 ? { ...n, tabelle: null } : n))
      sessionStorage.setItem('chat', JSON.stringify(klein))
    } catch (e) { /* egal */ }
    unten.current?.scrollIntoView({ behavior: 'smooth' })
  }, [verlauf, offen])

  const fragen = async (text) => {
    const f = (text || frage).trim()
    if (!f) return
    setFrage('')
    setVerlauf((v) => [...v, { rolle: 'du', text: f }])
    const r = await los(() => post('/chat', { frage: f }))
    setVerlauf((v) => [...v, { rolle: 'ki', text: r?.text || 'Das hat nicht geklappt.', info: r?.info, entwurf: r?.entwurf }])
  }

  const tabelleEinfuegen = async (e) => {
    const html = e.clipboardData?.getData('text/html') || ''
    const text = e.clipboardData?.getData('text/plain') || ''
    if (!istTabelle(html, text)) return            // normaler Text: ganz normal ins Eingabefeld
    e.preventDefault()
    setVerlauf((v) => [...v, { rolle: 'du', text: '📋 Tabelle eingefügt' }])
    const r = await los(() => post('/einfuegen/lesen', { html, text }))
    if (!r) { setVerlauf((v) => [...v, { rolle: 'ki', text: 'Ich konnte darin keine Tabelle erkennen.' }]); return }
    const t = aufteilen(r.tabellen[0], r.tabellen[0].kopf)
    const pruefung = await post('/einfuegen/pruefen', t).catch(() => [])
    const mehr = r.tabellen.length > 1 ? ` (dazu ${r.tabellen.length - 1} weitere – jede kommt auf ein eigenes Blatt)` : ''
    setVerlauf((v) => [...v, { rolle: 'ki', text: `Tabelle erkannt: **${t.zeilen.length} Zeilen, ${t.spalten.length} Spalten**${mehr}.`, tabelle: { ...r, pruefung } }])
  }

  if (!offen) {
    return <button type="button" className="chat-knopf" onClick={() => setOffen(true)} aria-label="Assistent öffnen"><Bot size={28} /></button>
  }
  return (
    <>
      <div className={`chat-fenster ${gross ? 'gross' : ''}`} role="dialog" aria-label="Assistent">
        <div className="chat-kopf">
          <Bot size={20} style={{ color: 'var(--akzent-text)' }} /> Assistent
          <span style={{ flex: 1 }} />
          <Knopf art="leise" className="klein rund" icon={Inbox} title="Postfächer für Mail-Fragen"
            onClick={async () => setPostfach(await get('/chat/postfaecher'))} />
          <Knopf art="leise" className="klein rund" icon={gross ? Minimize2 : Maximize2} onClick={() => setGross(!gross)} title="Grösse" />
          <Knopf art="leise" className="klein rund" icon={Trash2} title="Verlauf leeren"
            onClick={() => { setVerlauf([]); post('/chat/leeren') }} />
          <Knopf art="leise" className="klein rund" icon={X} onClick={() => setOffen(false)} title="Schliessen" />
        </div>
        <div className="chat-verlauf">
          {postfach && (
            <div className="vorschlag">
              <div className="fett klein">Mail-Fragen durchsuchen in:</div>
              {postfach.alle.length ? (
                <Pillen optionen={postfach.alle} gewaehlt={postfach.gewaehlt}
                  onChange={(g) => { setPostfach({ ...postfach, gewaehlt: g }); post('/chat/postfaecher', g) }} />
              ) : <div className="sehr-leise">Outlook ist nicht verfügbar.</div>}
              <div className="sehr-leise" style={{ marginTop: 6 }}>Nichts gewählt = alle Postfächer.</div>
              <Knopf className="klein" style={{ marginTop: 8 }} onClick={() => setPostfach(null)}>Fertig</Knopf>
            </div>
          )}
          {!verlauf.length && (
            <div style={{ padding: '14px 0' }}>
              <div className="leise" style={{ marginBottom: 10 }}>Frag mich zu Mails, Aufgaben oder deinen Dokumenten:</div>
              <div className="spalte" style={{ gap: 8 }}>
                {VORSCHLAEGE.map((v) => <Knopf key={v} className="breit" style={{ justifyContent: 'flex-start' }} onClick={() => fragen(v)}>{v}</Knopf>)}
              </div>
            </div>
          )}
          {verlauf.map((n, i) => (
            <div key={i} className={`nachricht ${n.rolle}`}>
              <span className="av">{n.rolle === 'ki' ? <Bot size={18} /> : 'Du'}</span>
              <div style={{ flex: 1, minWidth: 0 }}>
                <Md text={n.text} />
                {n.info && <div className="sehr-leise">{n.info}</div>}
                {n.tabelle && <TabellenAntwort erg={n.tabelle} los={los} />}
                {n.entwurf && n.entwurf.quelle === 'outlook' && (
                  <Knopf className="klein" style={{ marginTop: 8 }}
                    onClick={() => los(() => post('/chat/entwurf', n.entwurf), 'Entwurf in Outlook gespeichert (nicht gesendet).')}>
                    Als Entwurf in Outlook speichern
                  </Knopf>
                )}
              </div>
            </div>
          ))}
          {laeuft && <div className="laedt"><span className="dreher" />Assistent sucht …</div>}
          <div ref={unten} />
        </div>
        <form className="chat-eingabe" onSubmit={(e) => { e.preventDefault(); fragen() }}>
          <input className="feld" value={frage} onChange={(e) => setFrage(e.target.value)} placeholder="Frage stellen – oder Tabelle einfügen (Strg+V) …" autoFocus onPaste={tabelleEinfuegen} />
          <Knopf art="haupt" className="rund" icon={Send} type="submit" disabled={laeuft || !frage.trim()} aria-label="Senden" />
        </form>
      </div>
      <button type="button" className="chat-knopf" onClick={() => setOffen(false)} aria-label="Assistent schliessen"><X size={26} /></button>
    </>
  )
}
