// Assistent am rechten Rand (auf allen Seiten ausser Start): Fragen zu Mails, Aufgaben und Dokumenten, Tabellen einfügen
import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { ArrowRight, Bot, Download, Inbox, Maximize2, Minimize2, RotateCcw, Save, Send, Table2, X } from 'lucide-react'
import { get, herunterladen, post } from './api'
import { aufteilen } from './seiten/TabelleExcel'
import { Knopf, Laedt, Md, Pillen, useAktion } from './ui'
import { PdfKnopf } from './pdf'
import { istTabelle, n } from './texte'

// Eingefügte Tabelle (aus Mail oder Excel kopiert) – Antwort mit Vorschau und Excel-Knopf
function TabellenAntwort({ erg, los }) {
  const navigate = useNavigate()
  const tabellen = erg.tabellen.map((t) => ({ titel: t.titel, ...aufteilen(t, t.kopf) }))
  const t = tabellen[0]
  return (
    <div className="stapel" style={{ gap: '.6rem', marginTop: '.6rem' }}>
      <div className="chat-tabelle">
        <table>
          <thead><tr>{t.spalten.map((s, i) => <th key={i}>{s}</th>)}</tr></thead>
          <tbody>{t.zeilen.slice(0, 5).map((z, i) => <tr key={i}>{t.spalten.map((_, j) => <td key={j}>{z[j]}</td>)}</tr>)}</tbody>
        </table>
      </div>
      {t.zeilen.length > 5 && <div className="sehr-leise">und {n(t.zeilen.length - 5, 'weitere Zeile', 'weitere Zeilen')}</div>}
      {erg.pruefung?.length > 0 && <div style={{ color: 'var(--gelb)', fontWeight: 620 }}>Bitte prüfen: {erg.pruefung.join(', ')}</div>}
      <div className="zeile">
        <Knopf className="klein" art="haupt" icon={Download} onClick={() => los(() => herunterladen('/einfuegen/excel', { dateiname: 'Tabelle aus Mail', tabellen }, 'Tabelle aus Mail.xlsx'), 'Excel gespeichert – im Ordner «Downloads»')}>Excel herunterladen</Knopf>
        <Knopf className="klein" icon={Table2} onClick={() => { sessionStorage.setItem('tabelle_uebergabe', JSON.stringify(erg)); navigate('/tabelle') }}>Genauer ansehen</Knopf>
      </div>
    </div>
  )
}

const VORSCHLAEGE = ['Was ist heute dringend?', 'Bei welchen Mails wird eine Antwort erwartet?', 'Welche Mails habe ich übersehen?', 'Was hast du dir gemerkt?', 'Was kann ich dich fragen?']

export default function Chat({ zu }) {
  const [gross, setGross] = useState(false)
  const [verlauf, setVerlauf] = useState(() => { try { return JSON.parse(sessionStorage.getItem('chat') || '[]') } catch (e) { return [] } })
  const [frage, setFrage] = useState('')
  const [laeuft, los] = useAktion()
  const [postfach, setPostfach] = useState(null)
  const navigate = useNavigate()
  const kasten = useRef(null)
  useEffect(() => {
    try {
      // grosse Tabellen nicht im Verlauf speichern (Speicher im Browser ist begrenzt)
      const klein = verlauf.slice(-30).map((x) => (x.tabelle && JSON.stringify(x.tabelle).length > 300000 ? { ...x, tabelle: null } : x))
      sessionStorage.setItem('chat', JSON.stringify(klein))
    } catch (e) { /* egal */ }
    // Die letzte Frage kommt nach oben, damit man eine lange Antwort von Anfang an liest
    const box = kasten.current, letzte = [...(box?.querySelectorAll('.nachricht.du') || [])].pop()
    if (letzte) box.scrollTop = letzte.offsetTop - box.offsetTop - 4
  }, [verlauf, laeuft])

  const fragen = async (text) => {
    const f = (text || frage).trim()
    if (!f) return
    setFrage('')
    setVerlauf((v) => [...v, { rolle: 'du', text: f }])
    const r = await los(() => post('/assistent/frage', { frage: f, ort: 'chat' }))
    setVerlauf((v) => [...v, { rolle: 'ki', text: r?.text || 'Das hat nicht geklappt. Versuch es bitte nochmals.', info: r?.info, entwurf: r?.entwurf, seite: r?.seite }])
    if (r?.geaendert) { window.dispatchEvent(new Event('aufgaben-geaendert')); window.dispatchEvent(new Event('aufgaben-neu-laden')) }
  }
  const tabelleEinfuegen = async (e) => {
    const html = e.clipboardData?.getData('text/html') || '', text = e.clipboardData?.getData('text/plain') || ''
    if (!istTabelle(html, text)) return            // normaler Text: ganz normal ins Eingabefeld
    e.preventDefault()
    setVerlauf((v) => [...v, { rolle: 'du', text: 'Tabelle eingefügt' }])
    const r = await los(() => post('/einfuegen/lesen', { html, text }))
    if (!r) { setVerlauf((v) => [...v, { rolle: 'ki', text: 'Ich konnte darin keine Tabelle erkennen.' }]); return }
    const t = aufteilen(r.tabellen[0], r.tabellen[0].kopf)
    const pruefung = await post('/einfuegen/pruefen', t).catch(() => [])
    const mehr = r.tabellen.length > 1 ? ` Dazu ${n(r.tabellen.length - 1, 'weitere Tabelle', 'weitere Tabellen')} – jede kommt auf ein eigenes Blatt.` : ''
    setVerlauf((v) => [...v, { rolle: 'ki', text: `Tabelle erkannt: **${n(t.zeilen.length, 'Zeile', 'Zeilen')}, ${n(t.spalten.length, 'Spalte', 'Spalten')}**.${mehr}`, tabelle: { ...r, pruefung } }])
  }

  return (
    <section className={`chat-fenster ${gross ? 'gross' : ''}`} aria-label="Assistent" onKeyDown={(e) => { if (e.key === 'Escape') { e.stopPropagation(); zu() } }}>
      <div className="chat-kopf">
        <h2><Bot size={22} aria-hidden="true" />Assistent</h2>
        {verlauf.length > 0 && <Knopf art="leise" className="klein" icon={RotateCcw} title="Neu beginnen" onClick={() => { setVerlauf([]); post('/chat/leeren').catch(() => {}) }} />}
        <Knopf art="leise" className="klein" icon={Inbox} title="Welche Postfächer durchsuchen?" onClick={async () => setPostfach(postfach ? null : await los(() => get('/chat/postfaecher')) || null)} />
        <Knopf art="leise" className="klein" icon={gross ? Minimize2 : Maximize2} onClick={() => setGross(!gross)} title={gross ? 'Kleiner' : 'Grösser'} />
        <Knopf art="leise" className="klein" icon={X} onClick={zu} title="Schliessen (Esc)" />
      </div>
      <div className="chat-verlauf" ref={kasten}>
        {postfach && (
          <div className="kasten-karte stapel" style={{ gap: '.7rem', margin: '.6rem 0' }}>
            <b>In welchen Postfächern soll ich suchen?</b>
            {postfach.alle.length ? <Pillen name="Postfächer" optionen={postfach.alle} gewaehlt={postfach.gewaehlt} onChange={(g) => { setPostfach({ ...postfach, gewaehlt: g }); los(() => post('/chat/postfaecher', g)) }} /> : <span className="leise">Outlook ist nicht verfügbar.</span>}
            <span className="sehr-leise">Nichts gewählt heisst: in allen.</span>
            <div><Knopf className="klein" onClick={() => setPostfach(null)}>Fertig</Knopf></div>
          </div>
        )}
        {!verlauf.length && (
          <div className="stapel" style={{ gap: '.6rem', padding: '.9rem 0' }}>
            <p className="leise" style={{ margin: 0 }}>Frag mich etwas oder gib mir einen Auftrag:</p>
            {VORSCHLAEGE.map((v) => <button key={v} type="button" className="chat-vorschlag" onClick={() => fragen(v)}>{v}<ArrowRight size={18} aria-hidden="true" /></button>)}
            <p className="sehr-leise" style={{ margin: '.3rem 0 0' }}>Tipp: Eine kopierte Tabelle mit <span className="tasten"><kbd>Strg</kbd> + <kbd>V</kbd></span> einfügen, dann mache ich eine Excel daraus.</p>
          </div>
        )}
        <div aria-live="polite">
          {verlauf.map((x, i) => (
            <div key={i} className={`nachricht ${x.rolle}`}>
              <span className="av" aria-hidden="true">{x.rolle === 'ki' ? <Bot size={19} /> : 'Du'}</span>
              <div className="waechst">
                <Md text={x.text} />
                {x.info && <div className="sehr-leise" style={{ marginTop: '.3rem' }}>{x.info}</div>}
                {x.rolle === 'ki' && x.text.length > 350 && <PdfKnopf className="klein" art="leise" holen={() => post('/pdf/text', { text: x.text, titel: 'Antwort des Assistenten' })} />}
                {x.tabelle && <TabellenAntwort erg={x.tabelle} los={los} />}
                {x.seite && <Knopf className="klein" art="haupt" icon={ArrowRight} style={{ marginTop: '.6rem' }} onClick={() => navigate(x.seite.pfad)}>{x.seite.name} öffnen</Knopf>}
                {x.entwurf?.quelle === 'outlook' && <Knopf className="klein" icon={Save} style={{ marginTop: '.6rem' }} onClick={() => los(() => post('/chat/entwurf', x.entwurf), 'Entwurf in Outlook gespeichert (nicht gesendet)')}>Als Entwurf in Outlook speichern</Knopf>}
              </div>
            </div>
          ))}
        </div>
        {laeuft && <Laedt text="Einen Moment …" />}
      </div>
      <form className="chat-eingabe" onSubmit={(e) => { e.preventDefault(); fragen() }}>
        <input className="feld" value={frage} onChange={(e) => setFrage(e.target.value)} placeholder="Deine Frage …" aria-label="Deine Frage" autoFocus onPaste={tabelleEinfuegen} />
        <Knopf art="haupt" icon={Send} type="submit" disabled={laeuft || !frage.trim()} title="Senden" />
      </form>
    </section>
  )
}
