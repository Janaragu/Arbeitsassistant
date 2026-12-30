// Eine Aufgabe im Detail («Was steht an» rechts, auf schmalen Bildschirmen im Fenster): worum es geht, Anhänge, was der Chat abnehmen kann,
// ändern, Screenshots. Dazu das Formular für eine neue Aufgabe.
import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Bell, Check, ExternalLink, Flag, ImagePlus, ListChecks, MessagesSquare, Pencil, Plus, Save, Trash2 } from 'lucide-react'
import { del, hochladen, post } from './api'
import { AktionsKnoepfe, Anhaenge } from './Anhaenge'
import { AbhakKreis, geaendertMelden } from './Aufgabe'
import { BilderSammeln, Screenshots } from './Bilder'
import Bildchen from './Bildchen'
import { MailTitel, OHNE_PM, PmName, PmZeichen, istMail, kachelIcon, kachelName, mptVon } from './teile'
import { absenderName, fristWort, inTagen, istOutlookMail, kuerzen, kurzDatum, tageBis, zeitText } from './texte'
import { Auswahl, Badge, Feld, Fenster, Knopf, useAktion, useMeldung } from './ui'
import { KiZeichen } from './Zeichen'

// ---------------------------------------------------------------------------
//  Felder
// ---------------------------------------------------------------------------
const FRISTEN = [['Heute', 0], ['Morgen', 1], ['1 Woche', 7]]
function FristFeld({ frist, setFrist, titel = 'Frist' }) {
  return (
    <Feld titel={titel}>
      <input className="feld" type="date" value={frist || ''} onChange={(e) => setFrist(e.target.value)} />
      <div className="pillen eng" role="group" aria-label="Frist schnell wählen">
        {FRISTEN.map(([n, t]) => <button key={n} type="button" className={`pille ${frist === inTagen(t) ? 'an' : ''}`} aria-pressed={frist === inTagen(t)} onClick={() => setFrist(inTagen(t))}>{n}</button>)}
        <button type="button" className={`pille ${!frist ? 'an' : ''}`} aria-pressed={!frist} onClick={() => setFrist('')}>Keine</button>
      </div>
    </Feld>
  )
}

function PmFeld({ pms, farben, pm, setPm }) {
  if (pms.length > 7) return <Feld titel="PM"><Auswahl wert={pm || OHNE_PM} optionen={[...pms, OHNE_PM]} onChange={(x) => setPm(x === OHNE_PM ? '' : x)} /></Feld>
  return (
    <div className="feld-gruppe" role="group" aria-label="PM">
      <span className="feld-titel">PM</span>
      <div className="pillen">
        {pms.map((p) => <button key={p} type="button" className={`pille ${pm === p ? 'an' : ''}`} aria-pressed={pm === p} onClick={() => setPm(p)}><PmZeichen name={p} farbe={farben[p]} />{p}</button>)}
        <button type="button" className={`pille ${!pm ? 'an' : ''}`} aria-pressed={!pm} onClick={() => setPm('')}>{OHNE_PM}</button>
      </div>
    </div>
  )
}

// ---------------------------------------------------------------------------
//  Einzelheiten
// ---------------------------------------------------------------------------
function Marke({ a, onClick }) {
  const t = a.frist ? tageBis(a.frist) : null, art = t === null ? '' : t <= 0 ? 'rot' : t === 1 ? 'gelb' : ''
  return <button type="button" className={`fristmarke ${art}`} onClick={onClick} title="Frist ändern">{fristWort(a.frist)}</button>
}

// Wem gehört sie? Ohne PM gleich hier zuordnen; der Assistent merkt sich den Absender
function Pm({ a, d, neu }) {
  const [, los] = useAktion()
  const melden = useMeldung()
  if (a.pm) return <PmName name={a.pm} farbe={d.pm_farben[a.pm]} />
  const setzen = async (pm) => {
    if (!pm || !await los(() => post(`/aufgaben/${a.id}/pm`, { pm, lernen_von: a.quelle === 'mail' ? a.absender : null }))) return
    melden(a.quelle === 'mail' && a.absender ? `Mails von ${absenderName(a.absender)} gehören ab jetzt zu ${pm}` : `${pm} zugeordnet`)
    neu()
  }
  return <span className="pm-name"><PmZeichen /><Auswahl className="a-pm-wahl" wert="" leer="PM zuordnen …" optionen={d.pms} onChange={setzen} aria-label="PM zuordnen" /></span>
}

const MPT_FELDER = [['status', 'Status'], ['start', 'Start'], ['ende', 'Ende'], ['kanal', 'Kanal'], ['gefaess', 'Gefäss']]
function MptDaten({ m }) {
  return <dl className="daten">{MPT_FELDER.filter(([k]) => m[k]).map(([k, name]) => <div key={k}><dt>{name}</dt><dd>{k === 'start' || k === 'ende' ? kurzDatum(m[k]) : m[k]}</dd></div>)}{m.anzahl > 1 && <div><dt>Einträge</dt><dd>{m.anzahl}</dd></div>}</dl>
}

function Aendern({ a, d, fertig, zu }) {
  const start = { text: a.text || '', frist: a.frist || '', pm: a.pm || '', kachel: a.kachel || '' }
  const [f, setF] = useState(start)
  const [laeuft, los] = useAktion()
  const melden = useMeldung()
  const neu = Object.keys(f).filter((k) => f[k] !== start[k]), kacheln = d.kacheln.includes(f.kachel) || !f.kachel ? d.kacheln : [...d.kacheln, f.kachel]
  const speichern = async (e) => {
    e.preventDefault()
    if (!neu.length) { zu(); return }
    const lernen = neu.includes('pm') && a.quelle === 'mail' && f.pm
    const r = await los(() => post(`/aufgaben/${a.id}/aendern`, { ...Object.fromEntries(neu.map((k) => [k, k === 'frist' || k === 'pm' ? f[k] || null : f[k]])), lernen_von: lernen ? a.absender : null }))
    if (!r) return
    melden(lernen && a.absender ? `Gespeichert. Mails von ${absenderName(a.absender)} gehören ab jetzt zu ${f.pm}.` : 'Gespeichert')
    fertig(); zu()
  }
  return (
    <form className="aendern" onSubmit={speichern}>
      {!mptVon(a) && <Feld titel="Was ist zu tun?"><textarea className="feld" rows={2} maxLength={300} autoFocus value={f.text} onChange={(e) => setF({ ...f, text: e.target.value })} onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); e.currentTarget.form.requestSubmit() } }} /></Feld>}
      <div className="raster raster-2">
        <FristFeld frist={f.frist} setFrist={(x) => setF({ ...f, frist: x })} titel={mptVon(a) ? 'Fällig' : 'Frist'} />
        <Feld titel="Bereich"><Auswahl wert={f.kachel} optionen={kacheln.map((k) => [k, kachelName(k)])} onChange={(k) => setF({ ...f, kachel: k })} /></Feld>
      </div>
      <PmFeld pms={d.pms} farben={d.pm_farben} pm={f.pm} setPm={(pm) => setF({ ...f, pm })} />
      <div className="zeile"><Knopf art="haupt" type="submit" icon={Save} laeuft={laeuft} disabled={!f.text.trim()}>Speichern</Knopf><Knopf onClick={zu}>Abbrechen</Knopf></div>
    </form>
  )
}

/** a: Aufgabe · alle: alle offenen (für «Noch in dieser Mail») · d: { pms: [Name], pm_farben, kacheln, outlook, anhaenge_stand }
 *  neu(): Liste neu laden · waehlen(a): andere Aufgabe zeigen · weg(): nach dem Erledigen oder Löschen */
export default function AufgabeDetail({ a, alle, d, neu, waehlen, weg, bilder }) {
  const nav = useNavigate()
  const [aendern, setAendern] = useState(false)
  const [mitBild, setMitBild] = useState(!!(bilder || a.bilder?.length))
  const [laeuft, los] = useAktion()
  const oben = useRef(null)
  const mail = istMail(a), mpt = mptVon(a), Icon = kachelIcon(a.kachel)
  const andere = a.mail_id ? alle.filter((x) => x.mail_id === a.mail_id && x.id !== a.id) : []
  const jetzt = mpt && a.erinnern && a.erinnern <= inTagen(0)
  const fertig = () => { neu(); geaendertMelden() }
  const wieder = { text: 'Rückgängig', los: async () => { await los(() => post(`/aufgaben/${a.id}/wiederherstellen`)); fertig() } }
  const erledigen = async () => { if (await los(() => post(`/aufgaben/${a.id}/erledigt`, {}), `Erledigt: ${kuerzen(a.text)}`, wieder)) { weg(); fertig() } }
  const loeschen = async () => { if (await los(() => del(`/aufgaben/${a.id}`), 'Aufgabe gelöscht', wieder)) { weg(); fertig() } }
  useEffect(() => {                                    // Screenshot mit Strg + V direkt an diese Aufgabe hängen
    if (mitBild) return undefined
    const einfuegen = async (e) => {
      if (document.documentElement.classList.contains('fenster-offen') && !oben.current?.closest('.fenster')) return
      const bild = [...(e.clipboardData?.items || [])].filter((i) => i.kind === 'file' && i.type.startsWith('image/')).map((i) => i.getAsFile())
      if (!bild.length || e.clipboardData.getData('text/plain').trim()) return
      e.preventDefault()
      if (await los(() => hochladen(`/aufgaben/${a.id}/bilder`, { dateien: bild }), 'Screenshot angehängt')) { setMitBild(true); neu() }
    }
    window.addEventListener('paste', einfuegen)
    return () => window.removeEventListener('paste', einfuegen)
  }, [mitBild, a.id]) // eslint-disable-line react-hooks/exhaustive-deps
  const auf = () => { setAendern(true); oben.current?.scrollTo({ top: 0, behavior: 'smooth' }) }
  const trend = a.trend                                // «Trend prüfen»: Bild, Kurztext und Link der Meldung
  const titel = (
    <div>
      <h2>{mpt ? mpt.name || mpt.gefaess || a.text : a.text}</h2>
      <p className="von">{mail ? <><MailTitel a={a} icon={false} />{a.datum && <span className="wann">, {zeitText(a.datum)}</span>}</> : mpt ? `Marketing-Tool${mpt.budget ? `, ${mpt.budget}` : ''}` : trend ? `Aus den Trends, ${trend.feed}` : a.auftraggeber ? `Auftrag von ${a.auftraggeber}` : 'Von dir notiert'}</p>
    </div>
  )
  return (
    <div className="detail" ref={oben}>
      <div className="detail-kopf">
        <Marke a={a} onClick={auf} />
        <Pm a={a} d={d} neu={fertig} />
        <span className="a-teil"><Icon size={17} aria-hidden="true" />{kachelName(a.kachel)}</span>
        {a.prio === 'hoch' && <Badge farbe="rot" icon={Flag}>Wichtig</Badge>}
        {mpt && a.erinnern && <Badge farbe={jetzt ? 'gelb' : ''} icon={Bell} title="3 Arbeitstage vor der Frist">{jetzt ? 'PM jetzt erinnern' : `Erinnerung ${kurzDatum(a.erinnern)}`}</Badge>}
      </div>
      {aendern ? <Aendern a={a} d={d} fertig={fertig} zu={() => setAendern(false)} /> : trend ? <div className="mit-bild"><div><Bildchen x={trend} gross />{titel}</div></div> : titel}
      {trend?.kurz && <p className="lang">{trend.kurz}</p>}
      {a.inhalt && a.inhalt !== a.text && <p className="lang">{a.inhalt}</p>}
      {mpt && <MptDaten m={mpt} />}
      {a.mail_id && <Anhaenge mailId={a.mail_id} liste={a.anhaenge} hat={a.anhaenge ? undefined : mail && !istOutlookMail(a.mail_id) ? false : undefined} neu={neu} laeuft={d.anhaenge_stand?.laeuft} />}
      {a.aktionen?.length > 0 && (
        <section className="abnehmen">
          <h3><KiZeichen gross />Das kann ich dir abnehmen</h3>
          <AktionsKnoepfe mailId={a.mail_id} liste={a.anhaenge} aktionen={a.aktionen} />
        </section>
      )}
      {andere.length > 0 && (
        <section className="abschnitt">
          <h3>Noch in dieser Mail</h3>
          {andere.map((x) => (
            <div key={x.id} className="lz">
              <AbhakKreis a={x} fertig={neu} />
              <button type="button" className="lz-text" onClick={() => waehlen(x)}><b>{x.text}</b><small className={x.frist && tageBis(x.frist) <= 0 ? 'rot' : ''}>{fristWort(x.frist)}</small></button>
            </div>
          ))}
        </section>
      )}
      {mitBild && <section className="abschnitt"><h3>Screenshots</h3><Screenshots id={a.id} geaendert={neu} /></section>}
      <div className="detail-fuss">
        <Knopf icon={Check} laeuft={laeuft} onClick={erledigen}>Erledigt</Knopf>
        {mail && d.outlook && istOutlookMail(a.mail_id) && <button type="button" className="still" onClick={() => los(() => post('/outlook/oeffnen', { mail_id: a.mail_id, store_id: a.store_id, betreff: a.betreff, datum: a.datum }), 'In Outlook geöffnet')}><ExternalLink size={19} aria-hidden="true" />In Outlook öffnen</button>}
        {mail && <button type="button" className="still" title="Alle Mails dazu, mit Antwort-Vorschlägen" onClick={() => nav(`/mails?fokus=${encodeURIComponent(a.mail_id)}`)}><MessagesSquare size={19} aria-hidden="true" />Ganze Mail</button>}
        {trend?.link && <a className="still" href={trend.link} target="_blank" rel="noreferrer"><ExternalLink size={19} aria-hidden="true" />Artikel lesen</a>}
        {!aendern && <button type="button" className="still" onClick={auf}><Pencil size={18} aria-hidden="true" />Ändern</button>}
        {!mitBild && <button type="button" className="still" title="Oder einfach mit Strg + V einfügen" onClick={() => setMitBild(true)}><ImagePlus size={19} aria-hidden="true" />Screenshot</button>}
        <button type="button" className="still nur-icon" onClick={loeschen} title="Löschen" aria-label="Aufgabe löschen"><Trash2 size={18} aria-hidden="true" /></button>
      </div>
    </div>
  )
}

// ---------------------------------------------------------------------------
//  Neue Aufgabe: Frist und PM werden aus dem getippten Satz erkannt
export function NeueAufgabe({ d, zu, geaendert, vorgabe = '' }) {
  const [text, setText] = useState(vorgabe)
  const [pm, setPm] = useState('')
  const [frist, setFrist] = useState('')
  const [kachel, setKachel] = useState('')
  const [bilder, setBilder] = useState([])
  const [selbst, setSelbst] = useState({ pm: false, frist: false })      // von Hand gewählt: nicht mehr überschreiben
  const [erkannt, setErkannt] = useState(null)
  const [laeuft, los] = useAktion()
  useEffect(() => {
    if (text.trim().length < 4) { setErkannt(null); return undefined }
    const t = setTimeout(async () => {
      try { setErkannt({ von: text, ...await post('/aufgaben/verstehen', { text }) }) } catch (e) { /* ohne Erkennung geht es auch */ }
    }, 250)
    return () => clearTimeout(t)
  }, [text])
  const zeigFrist = selbst.frist ? frist : erkannt?.frist || ''
  const zeigPm = selbst.pm ? pm : erkannt?.pm || ''
  const speichern = async (e) => {
    e.preventDefault()
    if (!text.trim()) return
    const r = await los(async () => {
      const v = await post('/aufgaben/verstehen', { text })
      const neu = await post('/aufgaben', { text: v.text || text.trim(), pm: (selbst.pm ? pm : v.pm) || null, frist: (selbst.frist ? frist : v.frist) || null, kachel: kachel || null })
      if (bilder.length && neu.id) await hochladen(`/aufgaben/${neu.id}/bilder`, { dateien: bilder })
      return neu
    }, bilder.length ? 'Aufgabe mit Screenshot notiert' : 'Aufgabe notiert')
    if (r) { geaendert(); geaendertMelden(); zu() }
  }
  const gekuerzt = erkannt && erkannt.von === text && erkannt.text && erkannt.text.toLowerCase() !== text.trim().toLowerCase()
  return (
    <Fenster titel="Neue Aufgabe" icon={ListChecks} zu={zu} ungespeichert={!!(text.trim() || bilder.length)}
      fuss={<><Knopf onClick={zu}>Abbrechen</Knopf><Knopf art="haupt" icon={Plus} laeuft={laeuft} disabled={!text.trim()} type="submit" form="neue-aufgabe">Aufgabe notieren</Knopf></>}>
      <form id="neue-aufgabe" className="stapel" onSubmit={speichern}>
        <Feld titel="Was ist zu tun?" hilfe={gekuerzt ? <>Wird notiert als: <b>{erkannt.text}</b></> : 'Frist und PM kannst du gleich dazuschreiben: «Muster an Meier senden bis Freitag für Ben».'}>
          <input className="feld" autoFocus value={text} maxLength={300} onChange={(e) => setText(e.target.value)} placeholder="z.B. Muster an Kunde senden bis Freitag" />
        </Feld>
        <div className="raster raster-2">
          <FristFeld frist={zeigFrist} setFrist={(x) => { setFrist(x); setSelbst((s) => ({ ...s, frist: true })) }} />
          <Feld titel="Bereich" hilfe="Automatisch: aus den Stichwörtern im Text"><Auswahl wert={kachel} leer="Automatisch" optionen={d.kacheln.map((k) => [k, kachelName(k)])} onChange={setKachel} /></Feld>
        </div>
        <PmFeld pms={d.pms} farben={d.pm_farben} pm={zeigPm} setPm={(x) => { setPm(x); setSelbst((s) => ({ ...s, pm: true })) }} />
        <BilderSammeln bilder={bilder} setBilder={setBilder} />
      </form>
    </Fenster>
  )
}
