// Fenster für Aufgaben und Mails (Start, «Was steht an»): alles an einem Ort –
// worum es geht, abhaken, Text/Frist/PM/Bereich ändern, Screenshots, Mail in Outlook öffnen
import { useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { BellOff, Check, ExternalLink, ListChecks, Plus, Save, Sparkles, Trash2 } from 'lucide-react'
import { del, get, hochladen, post } from './api'
import { BilderSammeln, Screenshots } from './Bilder'
import { AufgabeTitel, Erinnerung, Frist, MailTitel, MptAngaben, OHNE_PM, PmZeichen, istMail, kachelName, mptVon } from './teile'
import { Auswahl, Feld, Fenster, Hinweis, Knopf, useAktion, useMeldung } from './ui'
import { absenderName, inTagen, istOutlookMail, kuerzen, kurzDatum, tageBis, zeitText } from './texte'

export const geaendertMelden = () => window.dispatchEvent(new Event('aufgaben-geaendert'))

// Kreis zum Abhaken – mit «Rückgängig» in der Meldung
export function AbhakKreis({ a, fertig, setWeg }) {
  const [an, setAn] = useState(false)
  const [laeuft, los] = useAktion()
  const melden = useMeldung()
  const klick = async () => {
    setAn(true); setWeg?.(true)
    if (!await los(() => post(`/aufgaben/${a.id}/erledigt`, {}))) { setAn(false); setWeg?.(false); fertig(); return }
    melden(`Erledigt: ${kuerzen(a.text)}`, 'ok', { text: 'Rückgängig',
      los: async () => { await los(() => post(`/aufgaben/${a.id}/wiederherstellen`)); fertig(); geaendertMelden() } })
    setTimeout(() => { fertig(); geaendertMelden() }, 420)                    // kurz zeigen, was passiert ist
  }
  return (
    <button type="button" className={`kreis-knopf ${an ? 'an' : ''}`} onClick={klick} disabled={laeuft || an} title="Erledigt? Klicken zum Abhaken" aria-label={`Erledigt: ${a.text}`}>
      <i><Check size={17} strokeWidth={3.2} aria-hidden="true" /></i>
    </button>
  )
}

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

// d: { pms: [Name], pm_farben, kacheln, outlook }
export function AufgabeFenster({ aufgabe, d, zu, geaendert, bilder }) {
  const nav = useNavigate()
  const [a, setA] = useState(aufgabe)
  const [andere, setAndere] = useState(null)               // weitere offene Aufgaben derselben Mail
  const start = useMemo(() => ({ text: a.text || '', frist: a.frist || '', pm: a.pm || '', kachel: a.kachel || '' }), [a])
  const [f, setF] = useState(start)
  const [laeuft, los] = useAktion()
  const melden = useMeldung()
  const bildRef = useRef(null)
  useEffect(() => setF(start), [start])
  useEffect(() => {
    if (!a.mail_id) { setAndere([]); return }
    get(`/aufgaben/der_mail?mail_id=${encodeURIComponent(a.mail_id)}`).then((l) => setAndere(l.filter((x) => x.id !== a.id && !x.erledigt))).catch(() => setAndere([]))
  }, [a])
  useEffect(() => { if (bilder) setTimeout(() => bildRef.current?.scrollIntoView({ block: 'center' }), 60) }, [bilder])

  const mail = istMail(a), mpt = mptVon(a)
  const kacheln = d.kacheln.includes(f.kachel) || !f.kachel ? d.kacheln : [...d.kacheln, f.kachel]
  const neu = Object.keys(f).filter((k) => f[k] !== start[k])
  const fertig = () => { geaendert(); geaendertMelden() }
  const speichern = async () => {
    const r = await los(() => post(`/aufgaben/${a.id}/aendern`, {
      ...Object.fromEntries(neu.map((k) => [k, k === 'frist' || k === 'pm' ? f[k] || null : f[k]])),
      lernen_von: neu.includes('pm') && a.quelle === 'mail' && f.pm ? a.absender : null }))
    if (!r) return
    melden(neu.includes('pm') && a.quelle === 'mail' && a.absender && f.pm ? `Gespeichert. Mails von ${absenderName(a.absender)} gehören ab jetzt zu ${f.pm}.` : 'Gespeichert')
    fertig(); zu()
  }
  const wieder = { text: 'Rückgängig', los: async () => { await los(() => post(`/aufgaben/${a.id}/wiederherstellen`)); fertig() } }
  const abhaken = async () => { if (await los(() => post(`/aufgaben/${a.id}/erledigt`, {}), 'Erledigt – gut gemacht!', wieder)) { fertig(); zu() } }
  const loeschen = async () => { if (await los(() => del(`/aufgaben/${a.id}`), 'Aufgabe gelöscht', wieder)) { fertig(); zu() } }

  return (
    <Fenster titel={<span><AufgabeTitel a={a} /></span>} zu={zu} ungespeichert={neu.length > 0}
      unter={mail ? <>Betreff: {a.betreff}{a.datum ? <span className="sehr-leise"> · {zeitText(a.datum)}</span> : ''}</> : mpt ? <MptAngaben m={mpt} /> : 'Eigene Aufgabe'}
      fuss={<>
        <Knopf art="gefahr" className="links" icon={Trash2} laeuft={laeuft} onClick={loeschen}>Löschen</Knopf>
        {neu.length > 0
          ? <Knopf art="haupt" icon={Save} laeuft={laeuft} disabled={!f.text.trim()} onClick={speichern}>Änderungen speichern</Knopf>
          : <Knopf art="haupt" icon={Check} laeuft={laeuft} onClick={abhaken}>Erledigt</Knopf>}
      </>}>
      <div className="stapel">
        {mail && (
          <div className="zeile">
            {d.outlook && istOutlookMail(a.mail_id) && (
              <Knopf icon={ExternalLink} laeuft={laeuft} onClick={() => los(() => post('/outlook/oeffnen', { mail_id: a.mail_id, store_id: a.store_id, betreff: a.betreff, datum: a.datum }), 'In Outlook geöffnet')}>In Outlook öffnen</Knopf>
            )}
            <Knopf icon={Sparkles} title="Mit ganzem Verlauf, Anhängen und Antwort-Vorschlägen" onClick={() => { zu(); nav(`/mails?fokus=${encodeURIComponent(a.mail_id)}`) }}>Mail ansehen und antworten</Knopf>
          </div>
        )}
        {a.erinnern && <div className="badges"><Erinnerung datum={a.erinnern} /></div>}
        {!mpt && <Feld titel="Was ist zu tun?"><textarea className="feld" rows={2} maxLength={300} value={f.text} onChange={(e) => setF({ ...f, text: e.target.value })} /></Feld>}
        <div className="raster raster-2">
          <FristFeld frist={f.frist} setFrist={(x) => setF({ ...f, frist: x })} titel={mpt ? 'Fällig' : 'Frist'} />
          <Feld titel="Bereich"><Auswahl wert={f.kachel} optionen={kacheln.map((k) => [k, kachelName(k)])} onChange={(k) => setF({ ...f, kachel: k })} /></Feld>
        </div>
        <PmFeld pms={d.pms} farben={d.pm_farben} pm={f.pm} setPm={(pm) => setF({ ...f, pm })} />
        {andere?.length > 0 && (
          <section>
            <h3 className="unter-titel">Noch in dieser Mail</h3>
            {andere.map((x) => (
              <div key={x.id} className="s-zeile">
                <AbhakKreis a={x} fertig={() => { setAndere((l) => l.filter((y) => y.id !== x.id)); geaendert() }} />
                <button type="button" onClick={() => setA({ ...a, ...x, kachel: a.kachel })}><span className="t">{x.text}</span></button>
                <Frist frist={x.frist} />
              </div>
            ))}
          </section>
        )}
        <section ref={bildRef}>
          <h3 className="unter-titel">Screenshots</h3>
          <Screenshots id={a.id} geaendert={geaendert} />
        </section>
      </div>
    </Fenster>
  )
}

// Mail, bei der jemand anderes am Zug ist («Wartet auf Antwort»)
export function WartenFenster({ m, d, zu, geaendert }) {
  const nav = useNavigate()
  const [laeuft, los] = useAktion()
  const tage = Math.max(0, -tageBis(m.datum))
  const beenden = async () => {
    const wieder = { text: 'Rückgängig', los: async () => { await los(() => post('/warten_beenden', { mail_id: m.id, beenden: false })); geaendert() } }
    if (await los(() => post('/warten_beenden', { mail_id: m.id }), 'Diese Mail wird nicht mehr verfolgt', wieder)) { geaendert(); zu() }
  }
  return (
    <Fenster titel={<span><MailTitel a={m} /></span>} unter={`Betreff: ${m.betreff || '(ohne Betreff)'}`} zu={zu}
      fuss={<>
        <Knopf className="links" icon={BellOff} laeuft={laeuft} onClick={beenden}>Nicht mehr verfolgen</Knopf>
        <Knopf art="haupt" icon={Sparkles} onClick={() => { zu(); nav(`/mails?fokus=${encodeURIComponent(m.id)}`) }}>Nachfassen</Knopf>
      </>}>
      <div className="stapel">
        <Hinweis art="info">Du wartest seit <b>{tage} Tagen</b> auf eine Antwort (letzte Mail vom {kurzDatum(m.datum)}). Mit «Nachfassen» schlägt dir der Assistent eine Erinnerung vor.</Hinweis>
        {d.outlook && istOutlookMail(m.id) && (
          <div><Knopf icon={ExternalLink} laeuft={laeuft} onClick={() => los(() => post('/outlook/oeffnen', { mail_id: m.id, store_id: m.store_id, betreff: m.betreff, datum: m.datum }), 'In Outlook geöffnet')}>In Outlook öffnen</Knopf></div>
        )}
      </div>
    </Fenster>
  )
}

// Neue Aufgabe: Frist und PM werden aus dem getippten Satz erkannt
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
