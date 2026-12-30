// Startseite: Die Kugel zeigt deinen Tag, daneben «Frag mich etwas» für alle Werkzeuge;
// darunter heute dran, Mails, wartet auf Antwort und die nächsten 5 Arbeitstage – alles anklickbar.
import { useEffect, useRef, useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import {
  ALargeSmall, ArrowRight, Bot, CalendarDays, Check, Clock, Download, ListChecks, Mail, Package, PartyPopper, Presentation, RotateCcw, Square, Volume2, X,
} from 'lucide-react'
import { get, hochladen, post, tokenLaden } from '../api'
import { Ablage, Hinweis, Karte, KartenTitel, Knopf, Laedt, Md, Zustand, bleibtSetzen, useAktion, useBleibt, useDaten, useMerken } from '../ui'
import { AbhakKreis, AufgabeFenster, WartenFenster, geaendertMelden } from '../Aufgabe'
import { AufgabeTitel, MailTitel, PmZeichen, istMail } from '../teile'
import { absenderName, fristSatz, istTabelle, kurzDatum, mailTitelText, n, tageBis } from '../texte'
import Kugel from '../Kugel'
import { useVorlesen } from '../vorlesen'
import { useProfil } from '../profil'
import { useThema } from '../anzeige'
import { useNachruecken } from '../fluss'
import { menueFuer, vorladen } from '../menue'
import { PdfKnopf } from '../pdf'
import { artikelEroeffnen, preislisteOeffnen } from './Preisliste'

// [Name, Frage] oder [Name, null, Anfang des Satzes zum Weiterschreiben]
const CHIPS = [['Was ist dringend?', 'Was ist heute dringend?'], ['Termine heute', 'Was habe ich heute im Kalender?'], ['Aufgabe notieren', null, 'Notiere: '],
  ['Etwas merken', null, 'Merk dir, '], ['PowerPoint', 'Erstelle eine PowerPoint']]

// Bereiche der Startseite: Reihenfolge und Auswahl stellt jede Person in den Einstellungen ein
export const BLOECKE = {
  heute: ['Heute dran', 'überfällig und heute fällig'], woche: ['Die nächsten Tage', 'was bis in 5 Arbeitstagen fällig wird'], mails: ['Weitere Mails', 'wo du noch etwas tun musst'],
  warten: ['Wartet auf Antwort', 'andere sind dran'], werkzeuge: ['Deine Werkzeuge', 'grosse Knöpfe zu allen Seiten'],
}
const HIERHER = { excel: 'Excel hierher ziehen', alt: 'Alte Preisliste hierher ziehen', neu: 'Neue Preisliste hierher ziehen' }

// Fertige Präsentation aus dem Gespräch auf ihrer Seite öffnen, um die Folien anzuschauen und zu ändern
function folienOeffnen(navigate, p) {
  if (p.art === 'jg') bleibtSetzen('jg-daten', { daten: p.daten, dateien: {} })
  else bleibtSetzen('folien-stand', { id: p.id, name: p.name, plan: p.plan, teile: p.teile, hinweise: p.hinweise, vorlage: p.vorlage || '', stil: null, erg: null })
  bleibtSetzen('folien-weg', p.art)
  navigate('/praesentation')
}

function Gespraech({ verlauf, ablauf, weiter, abbrechen, neu, laeuft }) {
  const navigate = useNavigate()
  const unten = useRef(null)
  useEffect(() => {                                    // so weit rollen, dass die Antwort sichtbar wird – die Frage bleibt oben stehen
    const fragen = unten.current?.parentElement.querySelectorAll('.nachricht.du')
    const letzte = fragen?.[fragen.length - 1]
    if (!letzte) return
    const fehlt = unten.current.getBoundingClientRect().bottom + 24 - window.innerHeight
    if (fehlt > 0) window.scrollBy({ top: Math.min(fehlt, letzte.getBoundingClientRect().top - 16), behavior: 'smooth' })
  }, [verlauf.length, ablauf?.schritt, laeuft])
  const schritt = ablauf && !laeuft ? ablauf.schritte[ablauf.schritt] : null
  return (
    <Karte als="section" aria-label="Gespräch mit dem Assistenten">
      <KartenTitel icon={Bot} rechts={<Knopf className="klein" icon={RotateCcw} onClick={neu}>Neu beginnen</Knopf>}>Gespräch mit dem Assistenten</KartenTitel>
      <div aria-live="polite">
        {verlauf.slice(-12).map((x, i) => (
          <div key={i} className={`nachricht ${x.rolle}`}>
            <span className="av" aria-hidden="true">{x.rolle === 'ki' ? <Bot size={19} /> : 'Du'}</span>
            <div className="waechst">
              <Md text={x.text} />
              {x.download && <div className="zeile" style={{ marginTop: '.75rem' }}><Knopf art="haupt" icon={Download} title={x.download.name} onClick={() => tokenLaden(x.download.token, x.download.name)}>{x.download.name.endsWith('.pptx') ? 'PowerPoint' : 'Excel'} herunterladen</Knopf>
                {(x.weitere || []).map((w) => <Knopf key={w.token} icon={Download} title={w.name} onClick={() => tokenLaden(w.token, w.name)}>{w.name.split('.').pop().toUpperCase()}</Knopf>)}
                {x.praesentation && <Knopf icon={Presentation} onClick={() => folienOeffnen(navigate, x.praesentation)}>Folien ansehen</Knopf>}</div>}
              {x.praesentation && !x.download && <div className="zeile" style={{ marginTop: '.75rem' }}><Knopf art="haupt" icon={Presentation} onClick={() => folienOeffnen(navigate, x.praesentation)}>Folien ansehen</Knopf></div>}
              {x.rolle === 'ki' && x.text.length > 350 && !x.download && <PdfKnopf className="klein" art="leise" style={{ marginTop: '.5rem' }} holen={() => post('/pdf/text', { text: x.text, titel: 'Antwort des Assistenten' })} />}
              {(x.liste || x.blaetter) && (
                <div className="zeile" style={{ marginTop: '.75rem' }}>
                  {(x.downloads || []).map((w, j) => <Knopf key={w.token} art={j ? '' : 'haupt'} icon={Download} title={w.name} onClick={() => tokenLaden(w.token, w.name)}>{w.titel}</Knopf>)}
                  {(x.blaetter || !x.liste.leer) && <Knopf art={x.downloads ? '' : 'haupt'} icon={Package} onClick={() => artikelEroeffnen(navigate, x.liste || null, null, null, x.blaetter)}>Artikel eröffnen</Knopf>}
                  {x.liste && !x.nur_artikel && <Knopf art={x.liste.leer ? 'haupt' : 'leise'} icon={ArrowRight} onClick={() => preislisteOeffnen(navigate, x.liste)}>Genauer ansehen</Knopf>}
                </div>
              )}
            </div>
          </div>
        ))}
      </div>
      {laeuft && <Laedt text="Einen Moment, ich arbeite daran …" />}
      {schritt && (
        <div className="stapel" style={{ marginTop: '.5rem' }}>
          <Ablage typen={schritt.typen} onDateien={([f]) => weiter(schritt.key, f)} text={HIERHER[schritt.key] || 'Datei hierher ziehen'} />
          <div className="zeile" style={{ justifyContent: 'flex-end' }}><Knopf art="leise" icon={X} onClick={abbrechen}>Abbrechen</Knopf></div>
        </div>
      )}
      <div ref={unten} />
    </Karte>
  )
}

// Beim ersten Mal: was noch einzurichten ist
function ErsteSchritte({ e, weg }) {
  const [gesehen, setGesehen] = useMerken('anzeige_gesehen', '')
  const nav = useNavigate()
  const schritte = [
    [e.name, 'Deinen Namen eintragen', 'Damit dich der Assistent mit Namen begrüsst.', 'Eintragen', () => nav('/einstellungen?bereich=ich')],
    [e.pms, 'Deine PMs erfassen', 'Dann ordnet der Assistent Mails und Aufgaben von selbst zu.', 'Erfassen', () => nav('/einstellungen?bereich=pms')],
    ...(e.outlook ? [[e.mails, 'Mails aus Outlook holen', 'Der Assistent zeigt danach, wo du dran bist.', 'Zu den Mails', () => nav('/mails')]] : []),
    [!!gesehen, 'Schriftgrösse und Helligkeit wählen', 'So, wie es für deine Augen angenehm ist.', 'Anzeige öffnen', () => { setGesehen('1'); window.dispatchEvent(new Event('aussehen-oeffnen')) }],
  ]
  if (schritte.slice(0, -1).every(([fertig]) => fertig)) {
    return gesehen ? null : <Hinweis titel="Für deine Augen:" rechts={<div className="zeile"><Knopf className="klein" icon={ALargeSmall} onClick={schritte.at(-1)[4]}>Anzeige öffnen</Knopf><Knopf className="klein" art="leise" onClick={weg}>Ausblenden</Knopf></div>}>Schriftgrösse, Helligkeit und Kontrast lassen sich jetzt einstellen.</Hinweis>
  }
  return (
    <Karte als="section">
      <KartenTitel unter="Dauert zwei Minuten. Du kannst alles später noch ändern." rechts={<Knopf art="leise" onClick={weg}>Ausblenden</Knopf>}>Willkommen! So richtest du dich ein</KartenTitel>
      <ol className="erste-schritte">
        {schritte.map(([fertig, titel, text, knopf, los], i) => (
          <li key={titel} className={fertig ? 'fertig' : ''}>
            <span className="stand" aria-hidden="true">{fertig ? <Check size={17} strokeWidth={3} /> : i + 1}</span>
            <div><b>{titel}</b><small>{text}</small></div>
            {fertig ? <span className="sehr-leise">Erledigt</span> : <Knopf className="klein" onClick={los}>{knopf}</Knopf>}
          </li>
        ))}
      </ol>
    </Karte>
  )
}

function HeuteZeile({ a, d, offen, neu }) {
  const [weg, setWeg] = useState(false)
  const mail = istMail(a)
  return (
    <div className={`s-zeile ${weg ? 'weg' : ''}`}>
      <AbhakKreis a={a} fertig={neu} setWeg={setWeg} />
      <button type="button" onClick={offen}>
        <span className="t"><AufgabeTitel a={a} /></span>
        <span className="u">{a.gruppe === 'Überfällig' ? <b>Überfällig seit {kurzDatum(a.frist)}</b> : 'Heute fällig'}{mail ? ` · ${a.text}` : a.auftraggeber && a.quelle !== 'mpt' ? ` · ${a.auftraggeber}` : ''}</span>
      </button>
      <PmZeichen name={a.pm} farbe={d.pm_farben[a.pm]} />
    </div>
  )
}

function StartKarte({ icon: Icon, farbe, titel, zahl, unter, children, link, linkText, leer }) {
  return (
    <Karte als="section" className="start-karte">
      <div className="start-kopf">
        <div><h2 className="karte-titel"><Icon size={21} style={{ color: farbe }} aria-hidden="true" />{titel}</h2><p className="karte-unter">{unter}</p></div>
        <span className="gross-zahl" style={{ color: zahl ? farbe : 'var(--text3)' }}>{zahl}</span>
      </div>
      {zahl ? children : <p className="leise" style={{ margin: '.4rem 0 .8rem' }}>{leer}</p>}
      <Link to={link} className="mehr">{linkText}<ArrowRight size={18} aria-hidden="true" /></Link>
    </Karte>
  )
}

// Was in den nächsten 5 Arbeitstagen fällig wird, Tag für Tag
function Agenda({ tage, d, oeffnen }) {
  return (
    <Karte als="section" className="start-karte">
      <div className="start-kopf"><div><h2 className="karte-titel"><CalendarDays size={21} style={{ color: 'var(--akzent-text)' }} aria-hidden="true" />Die nächsten Tage</h2><p className="karte-unter">Was bis in 5 Arbeitstagen fällig wird</p></div></div>
      {!tage.some((t) => t.eintraege.length) ? <p className="leise" style={{ margin: 0 }}>In den nächsten 5 Arbeitstagen ist nichts fällig.</p> : <ul className="agenda">
        {tage.map((t) => (
          <li key={t.datum} className={t.heute ? 'heute' : ''}>
            <h3>{t.heute ? 'Heute' : tageBis(t.datum) === 1 ? 'Morgen' : kurzDatum(t.datum, { lang: true }).split(' ')[0]}<small>{kurzDatum(t.datum, { tag: false })}</small></h3>
            <div>
              {t.eintraege.slice(0, 4).map((a) => (
                <button key={a.id} type="button" className="agenda-punkt" onClick={() => oeffnen(a)} title={a.text}>
                  <PmZeichen name={a.pm} farbe={d.pm_farben[a.pm]} />
                  <span><b>{istMail(a) ? `Mail von ${absenderName(a.absender)}` : a.details?.name || a.text}</b>
                    {(istMail(a) ? (a.stichworte || []).join(' · ') : a.details?.budget) && <span className="leise"> – {istMail(a) ? a.stichworte.join(' · ') : a.details.budget}</span>}{a.anzahl > 1 && <span className="leise"> ({a.anzahl} Aufgaben)</span>}</span>
                </button>
              ))}
              {t.eintraege.length > 4 && <Link to="/aufgaben" className="klein" style={{ padding: '.35rem .5rem' }}>und {t.eintraege.length - 4} weitere</Link>}
              {!t.eintraege.length && <span className="sehr-leise" style={{ padding: '.35rem .5rem' }}>Nichts fällig</span>}
            </div>
          </li>
        ))}
      </ul>}
    </Karte>
  )
}

function Werkzeuge({ menue }) {
  const { farbe } = useThema()
  return (
    <nav className="werkzeug-raster" aria-label="Deine Werkzeuge">
      {menueFuer(menue).liste.filter((s) => s.pfad && s.pfad !== '/').map((s) => (
        <Link key={s.pfad} to={s.pfad} className="karte werkzeug glanz" onPointerEnter={() => vorladen(s.pfad)}><span className="kopf-icon" style={{ '--f': farbe(s.farbe) }} aria-hidden="true"><s.icon size={24} /></span><b>{s.name}</b></Link>
      ))}
    </nav>
  )
}

export default function Start() {
  const { einstellungen: { start, menue } } = useProfil()
  const [d, neu, fehler] = useDaten(() => get('/start'), [], 'start')
  const [frage, setFrage] = useState('')
  const eingabe = useRef(null)
  const navigate = useNavigate()
  const ort = useLocation()
  const vorlesen = useVorlesen()
  const [verlauf, setVerlauf] = useBleibt('start-verlauf', () => { try { return JSON.parse(sessionStorage.getItem('assistent') || '[]') } catch (e) { return [] } })
  const [ablauf, setAblauf] = useBleibt('start-ablauf', null)       // {werkzeug, name, schritte, schritt, dateien: {key: File}}
  const [laeuft, los] = useAktion()
  const [aufgabe, setAufgabe] = useState(null)
  const [warten, setWarten] = useState(null)
  const [ausgeblendet, setAusgeblendet] = useMerken('erste_schritte_weg', '')
  const raster = useRef(null)
  useNachruecken(raster)
  useEffect(() => { document.title = 'Arbeits-Assistent' }, [])
  useEffect(() => { try { sessionStorage.setItem('assistent', JSON.stringify(verlauf.slice(-20))) } catch (e) { /* egal */ } }, [verlauf])

  // Tabelle (aus Mail oder Excel kopiert) ins Fragefeld eingefügt: direkt zu «Tabelle → Excel»
  const tabelleEinfuegen = async (e) => {
    const html = e.clipboardData?.getData('text/html') || '', text = e.clipboardData?.getData('text/plain') || ''
    if (!istTabelle(html, text)) return
    e.preventDefault()
    const r = await los(() => post('/einfuegen/lesen', { html, text }))
    if (r) { sessionStorage.setItem('tabelle_uebergabe', JSON.stringify(r)); navigate('/tabelle') }
  }

  const sagen = (rolle, text, extra = {}) => setVerlauf((v) => [...v, { rolle, text, ...extra }])
  const fragen = async (text) => {
    const f = (text ?? frage).trim()
    if (!f) return
    setFrage('')
    sagen('du', f)
    const r = await los(() => post('/assistent/frage', { frage: f }))
    if (!r) { sagen('ki', 'Das hat gerade nicht geklappt. Versuch es bitte nochmals.'); return }
    sagen('ki', r.text)
    setAblauf(r.werkzeug ? { ...r.werkzeug, schritt: 0, dateien: {} } : null)
    if (/^notiert/i.test(r.text)) { neu(); geaendertMelden() }
  }
  // Frage aus der Suche (Strg+K) übernommen
  const uebergeben = useRef(false)
  useEffect(() => {                                    // «Assistent» im Menü angeklickt
    const hin = () => { window.scrollTo({ top: 0, behavior: 'smooth' }); eingabe.current?.focus({ preventScroll: true }) }
    window.addEventListener('assistent-fragen', hin)
    return () => window.removeEventListener('assistent-fragen', hin)
  }, [])
  useEffect(() => {
    if (!ort.state?.frage || uebergeben.current) return
    uebergeben.current = true
    fragen(ort.state.frage)
    navigate('/', { replace: true, state: null })
  }, [ort.state]) // eslint-disable-line react-hooks/exhaustive-deps

  const ausfuehren = async (a) => {
    const keys = Object.keys(a.dateien)
    const r = await los(() => hochladen('/assistent/ausfuehren', {
      werkzeug: a.key, dateien: keys.map((k) => a.dateien[k]), schluessel: keys,
    }))
    setAblauf(null)
    sagen('ki', r ? r.text : 'Das hat nicht geklappt. Du kannst es mit einer anderen Datei nochmals versuchen.', r || {})
  }
  const weiter = (key, datei) => {
    const a = { ...ablauf, dateien: { ...ablauf.dateien, [key]: datei } }
    sagen('du', `Datei: ${datei.name}`)
    a.schritt += 1
    setAblauf(a)
    if (a.schritt < a.schritte.length) sagen('ki', a.schritte[a.schritt].frage)
    else ausfuehren(a)
  }

  const stunde = new Date().getHours()
  const gruss = `${stunde < 11 ? 'Guten Morgen' : stunde < 17 ? 'Guten Tag' : 'Guten Abend'}${d?.name ? `, ${d.name.split(' ')[0]}` : ''}`
  const heute = d?.heute_faellig || []
  const erledigt = d?.erledigt_heute || 0, gesamt = heute.length + erledigt
  const heuteMails = new Set(heute.map((a) => a.mail_id).filter(Boolean))
  const mails = (d?.mails_dran || []).filter((a) => !heuteMails.has(a.mail_id))       // was schon links steht, nicht doppelt zeigen
  const e = d?.einrichten
  const einrichten = e && !ausgeblendet

  const ueberblick = () => (vorlesen.spricht ? vorlesen.stop() : vorlesen.los([
    `${gruss}.`,
    heute.length ? `Heute ${heute.length === 1 ? 'ist eine Sache' : `sind ${heute.length} Dinge`} dringend${d.ueberfaellig ? `, ${d.ueberfaellig} davon überfällig` : ''}.` : 'Heute ist nichts dringend.',
    ...heute.slice(0, 5).map((a, i) => `${i + 1}. ${istMail(a) ? `${mailTitelText(a).replace(/\s*[–·]\s*/g, ', ')}: ` : ''}${a.text}, ${fristSatz(a.frist).replace(/^(überfällig) seit.*/, '$1')}.`),
    mails.length ? `Dazu ${mails.length === 1 ? 'wartet eine weitere Mail' : `warten ${mails.length} weitere Mails`} auf dich.` : '',
    d.warten.length ? `Bei ${n(d.warten.length, 'Mail', 'Mails')} wartest du auf eine Antwort.` : '',
  ]))

  // Bereiche in der gewählten Reihenfolge auf zwei Spalten verteilt (links die ersten, rechts der Rest)
  const folge = start.folge.filter((k) => BLOECKE[k] && k !== 'werkzeuge'), halb = Math.ceil(folge.length / 2), spalten = [folge.slice(0, halb), folge.slice(halb)]
  const block = d && {
    heute: (
      <StartKarte icon={ListChecks} farbe={heute.length ? 'var(--rot)' : 'var(--gruen)'} titel="Heute dran" zahl={heute.length} unter={d.ueberfaellig ? `${d.ueberfaellig} davon überfällig` : 'Muss heute erledigt sein'}
        link="/aufgaben" linkText={`Alle Aufgaben ansehen (${d.offen})`} leer="Nichts Dringendes. Schön!">
        {heute.slice(0, 7).map((a) => <HeuteZeile key={a.id} a={a} d={d} neu={neu} offen={() => setAufgabe(a)} />)}
        {heute.length > 7 && <p className="sehr-leise" style={{ margin: '.4rem 0 0' }}>und {heute.length - 7} weitere</p>}
      </StartKarte>
    ),
    woche: <Agenda tage={d.woche} d={d} oeffnen={setAufgabe} />,
    mails: (
      <StartKarte icon={Mail} farbe="var(--blau)" titel="Weitere Mails" zahl={mails.length} unter="Hier musst du auch noch etwas tun" link="/mails" linkText="Zu den Mails" leer="Keine weiteren Mails offen.">
        {mails.slice(0, 3).map((a) => (
          <div key={a.id} className="s-zeile">
            <AbhakKreis a={a} fertig={neu} />
            <button type="button" onClick={() => setAufgabe(a)}><span className="t"><MailTitel a={a} icon={false} /></span>
              <span className="u">{a.anzahl > 1 ? `${a.anzahl} Aufgaben · ` : ''}{a.text}{a.frist ? ` · ${fristSatz(a.frist)}` : ''}</span></button>
            <PmZeichen name={a.pm} farbe={d.pm_farben[a.pm]} />
          </div>
        ))}
        {mails.length > 3 && <p className="sehr-leise" style={{ margin: '.4rem 0 0' }}>und {mails.length - 3} weitere</p>}
      </StartKarte>
    ),
    warten: (
      <StartKarte icon={Clock} farbe="var(--gelb)" titel="Wartet auf Antwort" zahl={d.warten.length} unter="Andere sind dran – vielleicht nachfassen?" link="/mails?zeigen=andere" linkText="Alle ansehen" leer="Niemand lässt dich warten.">
        {d.warten.slice(0, 3).map((m) => (
          <div key={m.id} className="s-zeile" style={{ gridTemplateColumns: 'minmax(0,1fr)' }}>
            <button type="button" onClick={() => setWarten(m)}><span className="t"><MailTitel a={m} icon={false} /></span>
              <span className="u">seit {n(Math.max(0, -tageBis(m.datum)), 'Tag', 'Tagen')}</span></button>
          </div>
        ))}
        {d.warten.length > 3 && <p className="sehr-leise" style={{ margin: '.4rem 0 0' }}>und {d.warten.length - 3} weitere</p>}
      </StartKarte>
    ),
  }

  return (
    <div className="stapel">
      <section className="held" aria-label="Dein Tag" style={{ marginBottom: 0 }}>
        <div className="kugel-block">
          <Kugel gesamt={gesamt} fertig={erledigt} denkt={laeuft} />
          <div className="kugel-text" role="status">
            {!d ? ' ' : !gesamt ? 'Heute nichts fällig' : !heute.length ? <><PartyPopper size={17} style={{ verticalAlign: '-.15em' }} aria-hidden="true" /> <b>Alles erledigt!</b></> : <><b>{erledigt}</b> von {gesamt} heute erledigt</>}
          </div>
        </div>
        <div>
          <div className="gruss-zeile">
            <h1 className="gruss">{gruss}</h1>
            {vorlesen.da && d && <Knopf className="klein" art="leise" icon={vorlesen.spricht ? Square : Volume2} onClick={ueberblick}>{vorlesen.spricht ? 'Stopp' : 'Vorlesen'}</Knopf>}
          </div>
          <p className="gruss-satz">
            {d && (heute.length ? <><b>{heute.length === 1 ? 'Eine Sache ist' : `${heute.length} Dinge sind`} heute dringend</b>{d.ueberfaellig ? `, ${d.ueberfaellig} davon überfällig` : ''}.</>
              : erledigt ? 'Alles Dringende ist erledigt. Gut gemacht!' : 'Heute ist nichts dringend.')}
          </p>
          <form className="frage-leiste" onSubmit={(x) => { x.preventDefault(); fragen() }}>
            <input ref={eingabe} value={frage} onChange={(x) => setFrage(x.target.value)} onPaste={tabelleEinfuegen} aria-label="Frag mich etwas" placeholder="Frag mich etwas oder gib mir einen Auftrag …" />
            <Knopf art="haupt" type="submit" disabled={laeuft || !frage.trim()}>Fragen</Knopf>
          </form>
          <div className="chips">
            {[...start.chips.map((c) => [c.name, c.frage]), ...CHIPS].map(([name, f, anfang], i) => <button key={`${name}${i}`} type="button" className="pille" disabled={laeuft} onClick={() => (f ? fragen(f) : (setFrage(anfang), eingabe.current?.focus()))}>{name}</button>)}
          </div>
        </div>
      </section>

      {(verlauf.length > 0 || ablauf) && (
        <Gespraech verlauf={verlauf} ablauf={ablauf} weiter={weiter} laeuft={laeuft}
          abbrechen={() => { setAblauf(null); sagen('ki', 'In Ordnung, abgebrochen.') }} neu={() => { setVerlauf([]); setAblauf(null) }} />
      )}
      {einrichten && <ErsteSchritte e={e} weg={() => setAusgeblendet('1')} />}
      {!d ? <Zustand fehler={fehler} neu={neu} text="Dein Tag wird geladen …" /> : (
        <>
          {folge.length > 0 && <div className={`start-raster ${folge.length < 2 ? 'eine' : ''}`} ref={raster}>
            {spalten.map((s, i) => s.length > 0 && <div key={i} className="stapel">{s.map((k) => <div key={k} data-k={k}>{block[k]}</div>)}</div>)}
          </div>}
          {start.folge.includes('werkzeuge') && <Werkzeuge menue={menue} />}

          {d.hintergrund && <p className="sehr-leise" style={{ margin: 0 }}>Mails automatisch prüfen: {d.hintergrund}</p>}
        </>
      )}
      {aufgabe && d && <AufgabeFenster aufgabe={aufgabe} d={d} zu={() => setAufgabe(null)} geaendert={neu} />}
      {warten && d && <WartenFenster m={warten} d={d} zu={() => setWarten(null)} geaendert={neu} />}
    </div>
  )
}
