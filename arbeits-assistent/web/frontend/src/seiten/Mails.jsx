// Mails: im Zusammenhang einordnen, zeigen, wo du dran bist, Anhänge auswerten, Antworten vorschlagen und das
// Antwort-/Weiterleiten-Fenster in Outlook öffnen. Gesendet wird nie etwas.
import { useCallback, useEffect, useRef, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import {
  ArrowRight, BookOpen, Bot, Check, CheckCheck, ChevronDown, ChevronUp, Download, ExternalLink, FileText, Flag, Forward, Hand, Hourglass, Inbox, Link2, Mail,
  MessagesSquare, Package, Paperclip, RefreshCw, Reply, ReplyAll, Save, Sparkles, StopCircle, Table2, Tag, Trash2, X,
} from 'lucide-react'
import { aufWarten, get, hochladen, post, tokenLaden } from '../api'
import {
  Ablage, Auswahl, Badge, Balken, Feld, Hinweis, Karte, Klapp, Knopf, Kopf, Laedt, Leer, Md, Reiter, Schalter, Segmente, Suchfeld, Zustand,
  useAktion, useDaten, useMeldung,
} from '../ui'
import { geaendertMelden } from '../Aufgabe'
import { MailTitel, PmZeichen } from '../teile'
import { absenderName, fristSatz, kuerzen, n, zeitText } from '../texte'
import { useThema } from '../anzeige'
import { artikelEroeffnen, preislisteOeffnen } from './Preisliste'

// ---------------------------------------------------------------------------
//  Automatisch im Hintergrund
// ---------------------------------------------------------------------------
const TAKT = [[60, 'jede Stunde'], [120, 'alle 2 Stunden'], [180, 'alle 3 Stunden'], [240, 'alle 4 Stunden']]

function Automatik() {
  const [hg, neu, , setHg] = useDaten(() => get('/hintergrund'))
  const [laeuft, los] = useAktion()
  useEffect(() => { const t = setInterval(neu, 10000); return () => clearInterval(t) }, [neu])
  if (!hg || !hg.outlook) return null
  const e = hg.einstellungen
  const setzen = async (aenderung, text) => { const r = await los(() => post('/hintergrund', aenderung), text); if (r) setHg(r) }
  const stunden = Array.from({ length: 15 }, (_, i) => String(i + 6))
  return (
    <Klapp titel="Automatisch prüfen" unter={e.an ? `Eingeschaltet: ${TAKT.find(([m]) => m === e.minuten)?.[1] || `alle ${e.minuten} Minuten`} von ${e.von} bis ${e.bis} Uhr` : 'Ausgeschaltet – du holst die Mails selbst'} icon={RefreshCw}
      rechts={<Badge farbe={e.an ? 'gruen' : ''}>{e.an ? 'an' : 'aus'}</Badge>}>
      <div className="stapel">
        <Schalter an={e.an} onChange={(an) => setzen({ an }, an ? 'Mails werden jetzt automatisch geprüft' : 'Automatische Prüfung ausgeschaltet')}>Mails automatisch prüfen, solange das Tool läuft</Schalter>
        {e.an && (
          <>
            <div className="raster raster-3">
              <Feld titel="Wie oft"><Auswahl wert={String(e.minuten)} optionen={TAKT.map(([m, t]) => [String(m), t])} onChange={(v) => setzen({ minuten: Number(v) })} /></Feld>
              <Feld titel="Von (Uhr)"><Auswahl wert={String(e.von)} optionen={stunden} onChange={(v) => setzen({ von: Number(v) })} /></Feld>
              <Feld titel="Bis (Uhr)"><Auswahl wert={String(e.bis)} optionen={stunden} onChange={(v) => setzen({ bis: Number(v) })} /></Feld>
            </div>
            <Schalter an={e.meldungen} onChange={(m) => setzen({ meldungen: m })}>Windows-Meldung bei dringenden Mails</Schalter>
            <div className="zeile"><Knopf icon={RefreshCw} laeuft={hg.laeuft || laeuft} onClick={async () => { await los(() => post('/hintergrund/jetzt'), 'Ich schaue jetzt nach. Das läuft im Hintergrund.'); setTimeout(neu, 1500) }}>Jetzt prüfen</Knopf><span className="leise">{hg.status}</span></div>
            {hg.fehler && <Hinweis art="warnung" titel="Die letzte Prüfung hat nicht geklappt.">{hg.fehler}</Hinweis>}
            {hg.neu?.length > 0 && (
              <div><h3 className="unter-titel">Zuletzt automatisch eingeordnet</h3>
                {hg.neu.map((x) => <div key={x.id} className="verlauf-eintrag"><b>{x.betreff || '(ohne Betreff)'}</b><div className="leise">{absenderName(x.absender)} · {x.kategorie} · {zeitText(x.zeit)}{x.anhaenge?.length > 0 && ` · Anhang: ${x.anhaenge.join(', ')}`}</div></div>)}</div>
            )}
          </>
        )}
        <p className="sehr-leise" style={{ margin: 0 }}>Der Assistent ordnet neue Mails ein, liest Anhänge und legt Aufgaben an. Gesendet wird nie etwas.</p>
      </div>
    </Klapp>
  )
}

// ---------------------------------------------------------------------------
//  Quelle wählen und laden
// ---------------------------------------------------------------------------
const KEIN_TEAM = '__kein__', ANDERES = '__anderes__'
const ZEITRAUM = [[1, 'Heute und gestern'], [3, 'Letzte 3 Tage'], [7, 'Letzte Woche'], [14, 'Letzte 2 Wochen'], [30, 'Letzter Monat']]

function Quelle({ info, setInfo, stand, laden, laeuft }) {
  const [quelle, setQuelle] = useState(info.outlook ? 'outlook' : 'dateien')
  const [tage, setTage] = useState(stand?.tage || 3)
  const [anzahl, setAnzahl] = useState(stand?.anzahl || 30)
  const [unterordner, setUnterordner] = useState(!!stand?.unterordner)
  const [neuEinordnen, setNeuEinordnen] = useState(false)
  const [dateien, setDateien] = useState([])
  const [verbindet, los] = useAktion()
  const team = info.team || {}
  const pf = info.postfaecher
  const eigenes = pf ? (pf.find((p) => p.standard)?.name || pf[0]?.name || '') : ''
  const andere = pf ? pf.map((p) => p.name).filter((x) => x !== eigenes) : []
  const teamWahl = andere.includes(team.name) ? team.name : team.adresse ? ANDERES : KEIN_TEAM
  const teamSetzen = async (t) => { if (await los(() => post('/mail/team', t))) setInfo({ ...info, team: t }) }
  const verbinden = async () => { const r = await los(() => post('/mail/verbinden')); if (r) setInfo({ ...info, postfaecher: r }); return r }
  const zeiten = ZEITRAUM.some(([t]) => t === tage) ? ZEITRAUM : [...ZEITRAUM, [tage, `Letzte ${tage} Tage`]].sort((a, b) => a[0] - b[0])
  // Ein Knopf genügt: verbinden und gleich laden
  const holen = async () => {
    if (quelle === 'outlook' && !pf && !await verbinden()) return
    laden(quelle === 'outlook' ? { quelle, tage, anzahl, unterordner, neu_einordnen: neuEinordnen } : { quelle, dateien, neu_einordnen: neuEinordnen })
  }
  return (
    <div className="stapel">
      {info.outlook ? <Segmente name="Woher" optionen={[['outlook', 'Aus Outlook'], ['dateien', 'Aus Dateien']]} wert={quelle} onChange={setQuelle} /> : <Hinweis>Outlook ist auf diesem Rechner nicht installiert. Du kannst gespeicherte Mails als Datei hineinziehen.</Hinweis>}
      {quelle === 'outlook' ? (
        <>
          <div className="raster raster-3">
            <Feld titel="Zeitraum"><Auswahl wert={String(tage)} optionen={zeiten.map(([t, x]) => [String(t), x])} onChange={(v) => setTage(Number(v))} /></Feld>
            <Feld titel="Höchstens"><Auswahl wert={String(anzahl)} optionen={[...new Set([15, 30, 60, 100, 200, anzahl])].sort((a, b) => a - b).map((x) => [String(x), `${x} Mails`])} onChange={(v) => setAnzahl(Number(v))} /></Feld>
            {pf ? (
              <Feld titel="Team-Postfach" hilfe={teamWahl === ANDERES ? 'Du brauchst Leserechte auf dieses Postfach.' : undefined}>
                <Auswahl wert={teamWahl} onChange={(v) => teamSetzen(v === KEIN_TEAM ? { name: '', adresse: '' } : v === ANDERES ? { name: '', adresse: team.adresse || '' } : { name: v, adresse: '' })}
                  optionen={[[KEIN_TEAM, 'Nur mein Postfach'], ...andere.map((a) => [a, a]), [ANDERES, 'Anderes Postfach …']]} />
                {teamWahl === ANDERES && <input className="feld" aria-label="Adresse des Team-Postfachs" placeholder="z.B. licht@firma.ch" defaultValue={team.adresse} onBlur={(e) => teamSetzen({ name: '', adresse: e.target.value.trim() })} />}
              </Feld>
            ) : <Feld titel="Team-Postfach"><Knopf icon={Link2} laeuft={verbindet} onClick={verbinden}>Postfächer anzeigen</Knopf></Feld>}
          </div>
          <div className="spalte" style={{ gap: 0 }}>
            <Schalter an={unterordner} onChange={setUnterordner}>Auch Unterordner durchsuchen</Schalter>
            <Schalter an={neuEinordnen} onChange={setNeuEinordnen}>Bekannte Mails nochmals neu einordnen</Schalter>
          </div>
        </>
      ) : <Ablage typen={['eml', 'msg', 'txt']} mehrere dateien={dateien} text="Gespeicherte Mails hierher ziehen" onDateien={(x) => setDateien((d) => [...d, ...x])} entfernen={(i) => setDateien((d) => d.filter((_, j) => j !== i))} />}
      <div><Knopf art="haupt" className="gross" icon={Download} laeuft={laeuft || verbindet} disabled={quelle === 'dateien' && !dateien.length} onClick={holen}>Mails holen</Knopf></div>
    </div>
  )
}

// ---------------------------------------------------------------------------
//  Anhänge
// ---------------------------------------------------------------------------
const istDatenblatt = (a) => !a.fehler && !a.preisliste && a.art === 'Datenblatt' && /\.pdf$/i.test(a.name)

function AnhangKarte({ mailId, nr, a }) {
  const navigate = useNavigate()
  const [frage, setFrage] = useState('')
  const [antworten, setAntworten] = useState(a.antworten || [])
  const [excel, setExcel] = useState(null)
  const [laeuft, los] = useAktion()
  if (a.fehler) return <div className="kasten-karte"><b>{a.name}</b><div className="leise">{a.fehler}</div></div>
  const umfang = a.tabellen?.length ? a.tabellen.slice(0, 3).map((b) => `${b.blatt}: ${n(b.zeilen, 'Zeile', 'Zeilen')}`).join(', ') : n(a.seiten, 'Seite', 'Seiten')
  const p = a.preisliste
  const listeOeffnen = async () => { const r = await los(async () => aufWarten(await post('/mail/anhang/oeffnen', { id: mailId, nr, als: 'liste' }))); if (r) preislisteOeffnen(navigate, r) }
  const blattOeffnen = async () => { const r = await los(() => post('/mail/anhang/oeffnen', { id: mailId, nr, als: 'datenblatt' })); if (r) artikelEroeffnen(navigate, null, null, null, [r]) }
  const alsExcel = async () => { const r = excel || await los(() => post('/mail/anhang/excel', { id: mailId, nr })); if (r) { setExcel(r); los(() => tokenLaden(r.token, r.name), 'Excel gespeichert – im Ordner «Downloads»') } }
  return (
    <div className="kasten-karte stapel" style={{ gap: '.75rem' }}>
      <div className="zeile"><FileText size={20} style={{ color: 'var(--akzent-text)' }} aria-hidden="true" /><b style={{ overflowWrap: 'anywhere' }}>{a.name}</b><Badge farbe="blau">{a.art}</Badge><span className="sehr-leise">{umfang}</span></div>
      <Md text={a.zusammenfassung} />
      {a.wichtig?.length > 0 && <ul style={{ margin: 0, paddingLeft: '1.25rem' }}>{a.wichtig.map((w) => <li key={w}>{w}</li>)}</ul>}
      {p && <Hinweis art={p.hinweise || p.lesehinweis ? 'warnung' : 'ok'} titel={`Preisliste mit ${p.artikel} Artikeln erkannt.`} rechts={<div className="zeile"><Knopf art="haupt" icon={ArrowRight} laeuft={laeuft} onClick={listeOeffnen}>Liste öffnen</Knopf><Knopf icon={Table2} laeuft={laeuft} onClick={alsExcel}>Als Excel herunterladen</Knopf></div>}>Öffnen, um die CSV für das ImportTool zu holen oder Artikel zu eröffnen. {p.hinweise ? `${n(p.hinweise, 'Zeile', 'Zeilen')} zum Prüfen (in der Excel gelb). ` : ''}{p.lesehinweis || ''}</Hinweis>}
      {istDatenblatt(a) && <div><Knopf icon={Package} laeuft={laeuft} onClick={blattOeffnen}>Artikel aus diesem Datenblatt eröffnen</Knopf></div>}
      <form className="zeile" style={{ flexWrap: 'nowrap' }} onSubmit={async (e) => {
        e.preventDefault()
        if (!frage.trim()) return
        const r = await los(() => post('/mail/anhang/frage', { id: mailId, nr, frage }))
        if (r) { setAntworten((x) => [...x, [frage, r.antwort]]); setFrage('') }
      }}>
        <input className="feld" value={frage} onChange={(e) => setFrage(e.target.value)} aria-label={`Frage zu ${a.name}`} placeholder="Frage dazu, z.B. Bis wann gilt das Angebot?" />
        <Knopf icon={Sparkles} type="submit" laeuft={laeuft} disabled={!frage.trim()}>Fragen</Knopf>
      </form>
      {antworten.slice(-3).map(([f, an], i) => <div key={i}><b>{f}</b><Md text={an} /></div>)}
      <div><Knopf art="leise" className="klein" icon={BookOpen} title="Danach kannst du überall Fragen dazu stellen, auch auf der Startseite" onClick={() => los(() => post('/mail/anhang/wissen', { id: mailId, nr }), 'Wird in «Dokumente fragen» aufgenommen')}>In «Dokumente fragen» aufnehmen</Knopf></div>
    </div>
  )
}

function Anhaenge({ mailId }) {
  const navigate = useNavigate()
  const [liste, setListe] = useState(undefined)
  const [laeuft, los] = useAktion()
  useEffect(() => { post('/mail/anhaenge', { id: mailId }).then(setListe).catch(() => setListe(null)) }, [mailId])
  if (liste === undefined) return <Laedt />
  if (liste === null) return <div><p className="leise" style={{ margin: '0 0 .8rem' }}>Der Assistent liest die Anhänge und fasst sie zusammen.</p><Knopf icon={Paperclip} laeuft={laeuft} onClick={async () => { const r = await los(() => post('/mail/anhaenge', { id: mailId, lesen: true })); if (r !== undefined) setListe(r || []) }}>Anhänge lesen</Knopf></div>
  if (!liste.length) return <p className="leise" style={{ margin: 0 }}>Diese Mail hat keine Anhänge.</p>
  // Preisliste und Datenblätter in derselben Mail: zusammen zur Artikeleröffnung
  const nrListe = liste.findIndex((a) => a.preisliste), nrBlaetter = liste.flatMap((a, i) => (istDatenblatt(a) ? [i] : []))
  const oeffnen = (nr, als) => post('/mail/anhang/oeffnen', { id: mailId, nr, als })
  const alleOeffnen = async () => {
    const r = await los(async () => {
      const blaetter = []
      for (const i of nrBlaetter) blaetter.push(await oeffnen(i, 'datenblatt'))
      return { blaetter, info: nrListe >= 0 ? await aufWarten(await oeffnen(nrListe, 'liste')) : null }
    })
    if (r) artikelEroeffnen(navigate, r.info, null, null, r.blaetter)
  }
  const zusammen = nrBlaetter.length + (nrListe >= 0 ? 1 : 0) > 1 && nrBlaetter.length > 0
  return <div className="stapel">
    {zusammen && <div><Knopf icon={Package} laeuft={laeuft} onClick={alleOeffnen}>Artikel eröffnen mit {[nrListe >= 0 && 'Preisliste', nrBlaetter.length && n(nrBlaetter.length, 'Datenblatt', 'Datenblättern')].filter(Boolean).join(' und ')}</Knopf></div>}
    {liste.map((a, i) => <AnhangKarte key={`${a.name}-${i}`} mailId={mailId} nr={i} a={a} />)}
  </div>
}

// ---------------------------------------------------------------------------
//  Antwort-Vorschläge
// ---------------------------------------------------------------------------
const ART = { antworten: ['Antworten', Reply], allen_antworten: ['Allen antworten', ReplyAll], weiterleiten: ['Weiterleiten', Forward] }

function Vorschlag({ m, v, nr }) {
  const [text, setText] = useState(v.text)
  const [an, setAn] = useState(v.an || '')
  const [laeuft, los] = useAktion()
  const melden = useMeldung()
  const oeffnen = async (art) => {
    const r = await los(() => post('/mail/fenster', { id: m.id, text, art, an: art === 'weiterleiten' ? an : '', original: v.text }))
    if (r) melden(`In Outlook geöffnet. Bitte prüfen und dort selbst senden.${r.gelernt ? ' Deinen Stil habe ich mir gemerkt.' : ''}`)
  }
  const [name, Icon] = ART[v.art]
  return (
    <div className="kasten-karte stapel" style={{ gap: '.75rem' }}>
      <h4 style={{ fontSize: '1.0625rem', fontWeight: 740 }}>Vorschlag {nr + 1}: {v.titel}</h4>
      {v.art === 'weiterleiten' && m.quelle === 'outlook' && <Feld titel="Weiterleiten an"><input className="feld" value={an} onChange={(e) => setAn(e.target.value)} placeholder="Name oder Mail-Adresse" /></Feld>}
      <textarea className="feld" rows={Math.min(14, Math.max(6, text.split('\n').length + 1))} value={text} aria-label={`Text von Vorschlag ${nr + 1}`} onChange={(e) => setText(e.target.value)} />
      {m.quelle !== 'outlook' ? <span className="leise">Diese Mail stammt aus einer Datei. Kopiere den Text von Hand.</span> : (
        <div className="zeile">
          <Knopf art="haupt" icon={Icon} laeuft={laeuft} onClick={() => oeffnen(v.art)}>In Outlook öffnen: {name}</Knopf>
          {Object.entries(ART).filter(([k]) => k !== v.art && (k !== 'weiterleiten' || an)).map(([k, [nm, I]]) => <Knopf key={k} icon={I} disabled={laeuft} onClick={() => oeffnen(k)}>{nm}</Knopf>)}
          <Knopf art="leise" icon={Save} title="Still im Ordner «Entwürfe» ablegen, ohne Fenster" disabled={laeuft} onClick={() => los(() => post('/mail/entwurf', { id: m.id, text, original: v.text }), 'Entwurf in Outlook gespeichert (nicht gesendet)')}>Als Entwurf</Knopf>
        </div>
      )}
    </div>
  )
}

function Vorschlaege({ m, info, sofort, vorgabe = '' }) {
  const [stil, setStil] = useState(info.stil_wahl)
  const [hinweis, setHinweis] = useState(vorgabe)
  const [erg, setErg] = useState(null)
  const [laeuft, los] = useAktion()
  const gestartet = useRef(false)
  const vorschlagen = async () => { const r = await los(() => post('/mail/vorschlaege', { id: m.id, stil, hinweis })); if (r) setErg(r) }
  useEffect(() => { if (sofort && !gestartet.current) { gestartet.current = true; vorschlagen() } }, [sofort]) // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <div className="stapel">
      <form className="raster" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 14rem), 1fr))', alignItems: 'end' }} onSubmit={(e) => { e.preventDefault(); vorschlagen() }}>
        <Feld titel="Schreiben wie"><Auswahl wert={stil} optionen={info.stil_optionen} onChange={setStil} /></Feld>
        <Feld titel="Was soll drinstehen? (freiwillig)"><input className="feld" value={hinweis} onChange={(e) => setHinweis(e.target.value)} placeholder="z.B. Teillieferung ja, Rest im Januar" /></Feld>
        <Knopf art={erg ? undefined : 'haupt'} type="submit" icon={Sparkles} laeuft={laeuft}>{erg ? 'Nochmals vorschlagen' : 'Antwort vorschlagen'}</Knopf>
      </form>
      {laeuft && <div><Laedt text="Die KI liest den Verlauf und schreibt Vorschläge. Das kann eine Minute dauern …" /><Balken unbestimmt name="Antwort wird geschrieben" /></div>}
      {!laeuft && erg && !erg.liste?.length && <Hinweis>Dazu hatte die KI keinen brauchbaren Vorschlag. Schreib oben kurz, was drinstehen soll, und versuch es nochmals.</Hinweis>}
      {!laeuft && erg?.liste?.map((v, i) => <Vorschlag key={`${i}-${v.text.slice(0, 20)}`} m={m} v={v} nr={i} />)}
      <p className="sehr-leise" style={{ margin: 0 }}>Gesendet wird erst, wenn du in Outlook selbst auf «Senden» drückst.{erg?.info ? ` (${erg.info})` : ''}</p>
    </div>
  )
}

// ---------------------------------------------------------------------------
//  Eine Mail
// ---------------------------------------------------------------------------
function Verlauf({ m }) {
  const [verlauf, neu, fehler] = useDaten(() => post('/mail/verlauf', { id: m.id }), [m.id])
  if (!verlauf) return <Zustand fehler={fehler} neu={neu} text="Verlauf wird gelesen …" />
  return <div>{[...verlauf].reverse().map((v, i) => <div key={i} className="verlauf-eintrag"><div className="wann">{v.titel} <span className="sehr-leise">{zeitText(v.zeit)}</span></div><div>{v.text}</div></div>)}</div>
}

function Einordnung({ m, info, geaendert }) {
  const [laeuft, los] = useAktion()
  const aendern = async (x) => { await los(() => post('/mail/einordnung', { id: m.id, ...x }), 'Geändert und für nächstes Mal gemerkt'); geaendert() }
  return (
    <div className="stapel">
      <div className="raster raster-2">
        <Feld titel="Worum geht es?"><Auswahl wert={m.kategorie} optionen={info.kategorien} onChange={(kategorie) => aendern({ kategorie })} /></Feld>
        <Feld titel="Wie wichtig?"><Auswahl wert={m.prio} optionen={info.prios} onChange={(prio) => aendern({ prio })} /></Feld>
      </div>
      <div className="zeile">
        {m.nur_regeln && <Knopf icon={Bot} laeuft={laeuft} onClick={async () => { if (await los(() => post('/mail/ki_einordnen', { id: m.id }), 'Von der KI neu eingeordnet')) geaendert() }}>Von der KI einordnen lassen</Knopf>}
        <span className="sehr-leise">Eingeordnet mit: {m.eingeordnet_mit}</span>
      </div>
    </div>
  )
}

function MailKarte({ m, info, geaendert, fokus }) {
  const [offen, setOffen] = useState(fokus ? 'antwort' : null)
  const [sofort, setSofort] = useState(false)
  const [laeuft, los] = useAktion()
  const ref = useRef(null)
  useEffect(() => { if (fokus) ref.current?.scrollIntoView({ block: 'start' }) }, [fokus])
  const offene = m.aufgaben.filter((a) => !a.erledigt)
  // Nicht zweimal dasselbe: Die Aufgabe sagt schon alles, oder der Betreff steht schon im Titel
  const glatt = (x) => (x || '').toLowerCase().replace(/^((aw|re|wg|fwd?):\s*)+/, '').replace(/[^a-z0-9äöü]/g, '')
  const doppelt = m.zusammenfassung ? offene.some((a) => a.text.includes(m.zusammenfassung)) : glatt(m.betreff) === glatt((m.stichworte || []).join(''))
  const nachfassen = !m.dran && (m.wer === 'andere' || m.status !== 'offen') && m.kategorie !== 'Info'       // andere sind am Zug
  const fertig = () => { geaendert(); geaendertMelden() }
  const erledigt = async (a) => { if (!await los(() => post(`/aufgaben/${a.id}/erledigt`, {}), `Erledigt: ${kuerzen(a.text)}`, { text: 'Rückgängig', los: async () => { await los(() => post(`/aufgaben/${a.id}/wiederherstellen`)); fertig() } })) { geaendert(); return } fertig() }
  const loeschen = async (a) => { if (!await los(() => post('/mail/aufgabe_loeschen', { id: m.id, aufgabe_id: a.id }), 'Entfernt und gemerkt: Das ist keine Aufgabe', { text: 'Rückgängig', los: async () => { await los(() => post(`/aufgaben/${a.id}/wiederherstellen`)); fertig() } })) { geaendert(); return } fertig() }
  return (
    <article className={`karte mail ${fokus ? 'fokus' : ''}`} ref={ref} style={{ scrollMarginTop: '1rem' }}>
      <span style={{ paddingTop: '.1rem' }}><PmZeichen name={absenderName(m.absender)} gross /></span>
      <div className="mail-inhalt">
        <div className="mail-kopf">
          <h2 className="mail-titel"><MailTitel a={m} icon={false} /></h2>
          <span className="sehr-leise">{!m.gelesen && <><b style={{ color: 'var(--akzent-text)' }}>ungelesen</b> · </>}{zeitText(m.datum)}</span>
        </div>
        {!doppelt && <p>{m.zusammenfassung || `Betreff: ${m.betreff}`}</p>}
        {offene.length > 0 && (
          <div className="kasten-karte" style={{ padding: '.35rem .9rem' }}>
            {offene.map((a) => (
              <div key={a.id} className="s-zeile" style={{ borderTop: 0, padding: '.4rem .5rem' }}>
                <button type="button" className="kreis-knopf" disabled={laeuft} onClick={() => erledigt(a)} title="Erledigt? Klicken zum Abhaken" aria-label={`Erledigt: ${a.text}`}><i><Check size={17} strokeWidth={3.2} /></i></button>
                <div><span style={{ fontWeight: 640 }}>{a.text}</span>{a.frist && <span className="leise"> · {fristSatz(a.frist)}</span>}</div>
                <Knopf art="leise" className="klein" icon={Trash2} title="Das ist keine Aufgabe (wird gelernt)" onClick={() => loeschen(a)} />
              </div>
            ))}
          </div>
        )}
        {m.status !== 'offen' && offene.length > 0 && (
          <div className="zeile"><span className="leise">Die Mail ist beantwortet. Sind die Aufgaben auch erledigt?</span>
            <Knopf className="klein" icon={CheckCheck} laeuft={laeuft} onClick={async () => { await los(() => post('/mail/aufgaben_erledigt', { id: m.id }), 'Aufgaben abgehakt'); fertig() }}>Ja, alle abhaken</Knopf></div>
        )}
        <div className="mail-fuss">
          <div className="badges">
            {m.dran ? <Badge farbe="rot" icon={Hand}>Du bist dran</Badge> : m.status_text ? <Badge farbe={m.status === 'beantwortet' ? 'gruen' : ''} icon={m.status === 'beantwortet' ? Check : Forward}>{m.status_text}</Badge> : m.wer === 'andere' && <Badge icon={Hourglass}>Andere sind dran</Badge>}
            {m.prio === 'hoch' && <Badge farbe="rot" icon={Flag}>Wichtig</Badge>}
            <Badge icon={Tag}>{m.kategorie}</Badge>
            {m.verlauf_anzahl > 1 && <Badge icon={MessagesSquare}>{m.verlauf_anzahl} Nachrichten</Badge>}
            {m.postfach && <Badge icon={Inbox}>{m.postfach}</Badge>}
            {m.wartet && <Badge icon={Hourglass}>KI schaut noch drüber</Badge>}
          </div>
          <div className="zeile">
            {(m.dran || nachfassen) && !offen && <Knopf className="klein" art={m.dran ? 'haupt' : undefined} icon={Sparkles} onClick={() => { setOffen('antwort'); setSofort(true) }}>{m.dran ? 'Antwort vorschlagen' : 'Nachfassen'}</Knopf>}
            {m.quelle === 'outlook' && <Knopf className="klein" icon={ExternalLink} laeuft={laeuft} onClick={() => los(() => post('/mail/oeffnen', { id: m.id }), 'In Outlook geöffnet')}>In Outlook</Knopf>}
            <Knopf className="klein" art="leise" icon={offen ? ChevronUp : ChevronDown} aria-expanded={!!offen} onClick={() => setOffen(offen ? null : m.dran ? 'antwort' : 'verlauf')}>{offen ? 'Weniger' : 'Mehr'}</Knopf>
          </div>
        </div>
        {offen && (
          <div className="mail-details">
            <Reiter name="Einzelheiten" aktiv={offen} onChange={setOffen} reiter={[['antwort', 'Antwort', Reply], ['verlauf', 'Verlauf', MessagesSquare, m.verlauf_anzahl > 1 ? m.verlauf_anzahl : undefined], ...(m.quelle === 'outlook' ? [['anhang', 'Anhänge', Paperclip]] : []), ['einordnung', 'Einordnung', Tag]]} />
            {/* Antwort bleibt geladen, damit ein Vorschlag beim Wechseln nicht verloren geht */}
            <div hidden={offen !== 'antwort'}><Vorschlaege m={m} info={info} sofort={sofort} vorgabe={nachfassen ? 'Freundlich nachfragen, wie der Stand ist' : ''} /></div>
            {offen === 'verlauf' && <Verlauf m={m} />}
            {offen === 'anhang' && <Anhaenge mailId={m.id} />}
            {offen === 'einordnung' && <Einordnung m={m} info={info} geaendert={fertig} />}
          </div>
        )}
      </div>
    </article>
  )
}

// ---------------------------------------------------------------------------
//  Seite
// ---------------------------------------------------------------------------
export default function Mails() {
  const { farbe } = useThema()
  const [info, neuInfo, infoFehler, setInfo] = useDaten(() => get('/mail/info'))
  const [liste, setListe] = useState(null)
  const [holt, los] = useAktion()
  const [params, setParams] = useSearchParams()
  const [bereich, setBereich] = useState(null)
  const [zeigen, setZeigen] = useState(params.get('zeigen'))
  const [kat, setKat] = useState('')
  const [suche, setSuche] = useState('')
  const fokus = params.get('fokus')
  const autoGeladen = useRef(false)

  const listeLaden = useCallback(async () => { try { setListe(await get('/mail/liste')) } catch (e) { /* die Verbindungs-Anzeige meldet es */ } }, [])
  useEffect(() => { listeLaden() }, [listeLaden])
  useEffect(() => {
    if (!liste?.ki?.laeuft) return undefined
    const t = setInterval(listeLaden, 2000)
    return () => clearInterval(t)
  }, [liste?.ki?.laeuft, listeLaden])

  const uebernehmen = (r) => { if (r) { setListe(r); geaendertMelden() } }
  const laden = async (o) => {
    const r = await los(() => (o.quelle === 'outlook' ? post('/mail/laden', o) : hochladen('/mail/laden_dateien', { dateien: o.dateien, neu_einordnen: o.neu_einordnen ? 'true' : 'false' })))
    uebernehmen(r)
    if (r) setBereich(r.bereiche[0]?.key || null)
  }
  const aktualisieren = async () => uebernehmen(await los(() => post('/mail/aktualisieren'), 'Mails sind auf dem neusten Stand'))

  // Von Start oder «Was steht an» angeklickt: Mail zeigen, bei Bedarf Outlook verbinden und laden
  useEffect(() => {
    if (!fokus || !info || !liste || autoGeladen.current) return
    if (liste.bereiche.some((b) => b.mails.some((m) => m.id === fokus)) || !info.outlook) return
    autoGeladen.current = true
    ;(async () => {
      let pf = info.postfaecher
      if (!pf) { pf = await los(() => post('/mail/verbinden')); if (pf) setInfo((i) => ({ ...i, postfaecher: pf })) }
      if (pf) await laden({ quelle: 'outlook', tage: 14, anzahl: 60, unterordner: false, neu_einordnen: false })
    })()
  }, [fokus, info, liste]) // eslint-disable-line react-hooks/exhaustive-deps

  const kopf = (
    <Kopf titel="Mails" icon={Mail} farbe={farbe('mail')} hilfe="mails" text="Der Assistent liest mit, zeigt dir, wo du dran bist, und schlägt Antworten vor. Gesendet wird nie etwas von selbst.">
      {liste?.geladen && info?.outlook && <>{liste.stand && <span className="sehr-leise">Stand {zeitText(liste.stand.zeit)}</span>}<Knopf art="haupt" icon={RefreshCw} laeuft={holt} onClick={aktualisieren}>Aktualisieren</Knopf></>}
    </Kopf>
  )
  if (!info || !liste) return <>{kopf}<Zustand fehler={infoFehler} neu={() => { neuInfo(); listeLaden() }} /></>

  const fokusMail = fokus ? liste.bereiche.flatMap((b) => b.mails).find((m) => m.id === fokus) : null
  const aktiv = liste.bereiche.find((b) => b.key === bereich) || liste.bereiche[0]
  const mails = aktiv?.mails || []
  const istAndere = (m) => !m.dran && (m.wer === 'andere' || m.status !== 'offen')
  const zahlen = { dran: mails.filter((m) => m.dran).length, andere: mails.filter(istAndere).length, alle: mails.length }
  const ansicht = ['dran', 'andere', 'alle'].includes(zeigen) ? zeigen : zahlen.dran ? 'dran' : 'alle'
  const kategorien = [...new Set(mails.map((m) => m.kategorie))]
  const q = suche.trim().toLowerCase()
  const gezeigt = mails.filter((m) => m.id !== fokusMail?.id && (ansicht === 'alle' || (ansicht === 'dran' ? m.dran : istAndere(m))) && (!kat || m.kategorie === kat)
    && (!q || [m.betreff, m.absender, m.zusammenfassung, m.kategorie, ...(m.stichworte || []), ...m.aufgaben.map((a) => a.text)].some((x) => (x || '').toLowerCase().includes(q))))
  const s = liste.stand
  return (
    <div>
      {kopf}
      <div className="stapel">
        {holt && <Karte><Laedt text="Mails werden aus Outlook geholt und eingeordnet …" /><Balken unbestimmt name="Mails werden geholt" /></Karte>}
        {fokus && (
          <section className="stapel" style={{ gap: '.7rem' }} aria-label="Ausgewählte Mail">
            <div className="zeile-zwischen"><b>Ausgewählte Mail</b><Knopf className="klein" icon={X} onClick={() => { params.delete('fokus'); setParams(params, { replace: true }) }}>Alle Mails zeigen</Knopf></div>
            {fokusMail ? <MailKarte key={fokusMail.id} m={fokusMail} info={info} geaendert={listeLaden} fokus /> : !holt && <Hinweis titel="Diese Mail ist gerade nicht geladen.">Sie ist älter oder liegt in einem anderen Ordner. Wähle unten einen längeren Zeitraum oder öffne sie direkt in Outlook.</Hinweis>}
          </section>
        )}
        {!liste.geladen && !holt && <Karte><div className="stapel"><Leer icon={Inbox} titel="Hol zuerst deine Mails">Der Assistent liest sie, sortiert sie nach Wichtigkeit und erkennt, was du tun musst. Das bleibt alles auf diesem Laptop.</Leer><Quelle info={info} setInfo={setInfo} laden={laden} laeuft={holt} /></div></Karte>}
        {liste.ki?.laeuft && (
          <Karte>
            <div className="zeile-zwischen"><span>Die KI schaut sich die Mails genauer an: <b>{liste.ki.erledigt} von {liste.ki.gesamt}</b>. Du kannst schon weiterarbeiten.</span><Knopf art="leise" className="klein" icon={StopCircle} onClick={() => los(() => post('/mail/ki_anhalten')).then(listeLaden)}>Anhalten</Knopf></div>
            <div style={{ marginTop: '.6rem' }}><Balken anteil={liste.ki.erledigt / Math.max(1, liste.ki.gesamt)} name="KI ordnet Mails ein" /></div>
          </Karte>
        )}
        {liste.warnung && <Hinweis art="warnung">{liste.warnung}</Hinweis>}
        {liste.ki?.fehler && <Hinweis art="warnung" titel="Die KI hat unterbrochen.">{liste.ki.fehler}</Hinweis>}
        {liste.ki_fehler && <Hinweis>Einige Mails wurden mit festen Regeln statt mit der KI eingeordnet ({liste.ki_fehler}).</Hinweis>}
        {liste.neu_seit_stand > 0 && <Hinweis titel={`${n(liste.neu_seit_stand, 'neue Mail', 'neue Mails')} seit dem letzten Mal.`} rechts={<Knopf className="klein" icon={RefreshCw} laeuft={holt} onClick={aktualisieren}>Anzeigen</Knopf>}>Im Hintergrund schon eingeordnet.</Hinweis>}

        {liste.geladen && (
          <>
            {liste.bereiche.length > 1 && <Reiter name="Postfach" aktiv={aktiv?.key} onChange={(k) => { setBereich(k); setKat('') }} reiter={liste.bereiche.map((b) => [b.key, b.name, Inbox, b.mails.filter((m) => m.dran).length])} />}
            <div className="mail-filter">
              <Segmente name="Welche Mails" optionen={[['dran', `Du bist dran (${zahlen.dran})`], ['andere', `Andere sind dran (${zahlen.andere})`], ['alle', `Alle (${zahlen.alle})`]]} wert={ansicht} onChange={setZeigen} />
              {kategorien.length > 1 ? <Auswahl wert={kat} leer="Alle Themen" optionen={kategorien} onChange={setKat} aria-label="Thema" /> : <span />}
              <Suchfeld wert={suche} onChange={setSuche} placeholder="In den Mails suchen …" name="In den Mails suchen" />
            </div>
            {!gezeigt.length && !fokusMail && <Karte><Leer icon={Mail} titel={q || kat ? 'Nichts gefunden' : ansicht === 'dran' ? 'Du bist nirgends dran' : 'Keine Mails'}>{q || kat ? 'Ändere die Suche oder das Thema.' : ansicht === 'dran' ? 'Alles beantwortet. Schön!' : 'In diesem Zeitraum gibt es keine.'}</Leer></Karte>}
            {gezeigt.map((m) => <MailKarte key={m.id} m={m} info={info} geaendert={listeLaden} />)}
            <section className="stapel" style={{ gap: '.7rem', marginTop: '.75rem' }} aria-label="Einstellungen für Mails">
              <Klapp titel="Postfach und Zeitraum" unter={s ? `Stand ${zeitText(s.zeit)}${s.tage ? `, letzte ${n(s.tage, 'Tag', 'Tage')}, höchstens ${s.anzahl} Mails` : ''}` : undefined} icon={Inbox}><Quelle info={info} setInfo={setInfo} stand={s} laden={laden} laeuft={holt} /></Klapp>
              <Automatik />
            </section>
          </>
        )}
        {!liste.geladen && <Automatik />}
      </div>
    </div>
  )
}
