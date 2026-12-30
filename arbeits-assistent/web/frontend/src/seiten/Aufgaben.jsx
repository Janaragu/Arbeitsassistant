// «Was steht an»: links alle offenen Aufgaben (Mails, MPT, eigene) nach Dringlichkeit, rechts die gewählte mit ihren Anhängen
// und dem, was der Chat dafür tun kann. Oben nach PM filtern, unter «Filter» nach Zeit, Bereich und Herkunft.
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import {
  ArchiveRestore, ArrowLeft, CircleHelp, Download, FileText, ImageIcon, ListChecks, Megaphone, MoreHorizontal, Paperclip, Plus, Printer,
} from 'lucide-react'
import { get, linkHerunterladen, post } from '../api'
import AufgabeDetail, { NeueAufgabe } from '../AufgabeDetail'
import { AbhakKreis, geaendertMelden } from '../Aufgabe'
import Aufklapp from '../Aufklapp'
import { useBleibt } from '../bleibt'
import { useNachruecken } from '../fluss'
import MptEinlesen from '../Mpt'
import { usePdf } from '../pdf'
import PmFormular from '../PmFormular'
import { useProfil } from '../profil'
import { AufgabeTitel, OHNE_PM, PmZeichen, istMail, kachelName, mptVon } from '../teile'
import { fristKurz, inTagen, kurzDatum, n, tageBis, tagesSatz, zeitText } from '../texte'
import { ALLE, MEINE, PmFilter, mitZahl, pfeilTasten } from '../Zweiteilig'
import { Fenster, Hilfe, Karte, KartenTitel, Knopf, Pillen, Suchfeld, Zustand, useAktion, useDaten, useMerken, usePlatz } from '../ui'

const GRUPPE_ART = { 'Überfällig': 'rot', Heute: 'rot', Morgen: 'gelb' }
const ZEITEN = { ueberfaellig: ['Überfällig', (a) => a.gruppe === 'Überfällig'], heute: ['Heute', (a) => a.gruppe === 'Heute'], bald: ['Nächste 7 Tage', (a) => a.frist && tageBis(a.frist) >= 1 && tageBis(a.frist) <= 7] }
const PRIO = { hoch: 0, mittel: 1, niedrig: 2 }
const sortiert = (l) => [...l].sort((a, b) => (a.frist || '9999').localeCompare(b.frist || '9999') || (PRIO[a.prio] ?? 1) - (PRIO[b.prio] ?? 1))
const gefunden = (a, q) => [a.text, a.betreff, a.absender, a.auftraggeber, a.pm, a.kachel, a.details?.name, a.details?.budget, ...(a.stichworte || []), ...(a.anhaenge || []).map((x) => x.name)].some((x) => (x || '').toLowerCase().includes(q))

// ---------------------------------------------------------------------------
//  Liste
// ---------------------------------------------------------------------------
function zweiteZeile(a) {
  const m = mptVon(a)
  if (istMail(a)) return a.text
  if (m) return ['MPT', m.status, m.start && `läuft ab ${kurzDatum(m.start, { tag: false })}`].filter(Boolean).join(', ')
  return a.trend ? 'Aus den Trends' : a.auftraggeber ? `Auftrag von ${a.auftraggeber}` : kachelName(a.kachel)
}

function Zeile({ a, d, an, neu, waehlen }) {
  const [weg, setWeg] = useState(false)
  const frist = fristKurz(a.frist)
  return (
    <li className={`lz ${an ? 'an' : ''} ${weg ? 'weg' : ''}`} data-k={a.id} data-g={a.gruppe}>
      <AbhakKreis a={a} fertig={neu} setWeg={setWeg} />
      <button type="button" className="lz-text" aria-current={an || undefined} onClick={() => waehlen(a, true)}>
        <b><AufgabeTitel a={a} icon={false} /></b><small className="eine-zeile">{frist && <span className={`wann ${a.gruppe === 'Überfällig' ? 'rot' : ''}`}>{frist}</span>}{zweiteZeile(a)}</small>
      </button>
      {(a.anhaenge?.length > 0 || a.bilder?.length > 0) && <span className="lz-zeichen">{a.anhaenge?.length > 0 && <Paperclip size={16} aria-label="Mit Anhang" />}{a.bilder?.length > 0 && <ImageIcon size={16} aria-label="Mit Screenshot" />}</span>}
      <PmZeichen name={a.pm} farbe={d.pm_farben[a.pm]} />
    </li>
  )
}

function Liste({ d, gruppen, gewaehlt, neu, waehlen, leer }) {
  const ref = useRef(null)
  useNachruecken(ref)
  return (
    <div className="seitenliste" ref={ref} onKeyDown={pfeilTasten(ref, (k) => waehlen({ id: Number(k) }))}>
      {gruppen.map(([g, l]) => (
        <section key={g} aria-label={g}>
          <h2 className={GRUPPE_ART[g] || ''} data-k={`g-${g}`}>{g}<span>{l.length}</span></h2>
          <ul>{l.map((a) => <Zeile key={a.id} a={a} d={d} an={a.id === gewaehlt?.id} neu={neu} waehlen={waehlen} />)}</ul>
        </section>
      ))}
      {!gruppen.length && leer}
    </div>
  )
}

function Erledigte({ d, neu, zu }) {
  const [liste, laden, fehler] = useDaten(() => get('/aufgaben/erledigte'))
  const [, los] = useAktion()
  return (
    <div className="seitenliste">
      <div><button type="button" className="still zurueck" onClick={zu}><ArrowLeft size={19} aria-hidden="true" />Zurück zu den offenen</button></div>
      {!liste ? <Zustand fehler={fehler} neu={laden} /> : (
        <section aria-label="Erledigt">
          <h2>Zuletzt erledigt<span>{liste.length}</span></h2>
          {!liste.length && <p className="leise">Abgehakte Aufgaben erscheinen hier und lassen sich wieder öffnen.</p>}
          <ul>
            {liste.map((a) => (
              <li key={a.id} className="lz erledigt">
                <div className="lz-text"><b><AufgabeTitel a={a} icon={false} /></b><small className="eine-zeile">{[istMail(a) && a.text, a.erledigt_am ? `erledigt ${zeitText(a.erledigt_am)}` : 'früher erledigt'].filter(Boolean).join(', ')}</small></div>
                <PmZeichen name={a.pm} farbe={d.pm_farben[a.pm]} />
                <Knopf className="klein" icon={ArchiveRestore} title="Wieder öffnen" onClick={async () => { if (await los(() => post(`/aufgaben/${a.id}/wiederherstellen`), 'Wieder offen')) { laden(); neu(); geaendertMelden() } }} />
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  )
}

// ---------------------------------------------------------------------------
//  Filter
// ---------------------------------------------------------------------------
function FilterFenster({ an, zu, d, f, setF, suche, setSuche, zaehlen }) {
  const bereiche = d.kacheln.filter((k) => d.aufgaben.some((a) => a.kachel === k))
  const gruppe = (feld, titel, optionen) => <><h3>{titel}</h3><Pillen name={titel} mehrfach={false} optionen={optionen} gewaehlt={f[feld]} onChange={(k) => setF({ ...f, [feld]: f[feld] === k ? ALLE : k })} /></>
  return (
    <Aufklapp an={an} zu={zu} breite={25} seite="links" name="Filter" klasse="filter-fenster">
      <Suchfeld wert={suche} onChange={setSuche} placeholder="Suchen, z.B. Lumina" name="Aufgaben suchen" data-fokus />
      {gruppe('zeit', 'Zeit', Object.entries(ZEITEN).map(([k, [name]]) => [k, mitZahl(name, zaehlen({ zeit: k }))]))}
      {gruppe('bereich', 'Bereich', bereiche.map((k) => [k, mitZahl(kachelName(k), zaehlen({ bereich: k }))]))}
      {gruppe('quelle', 'Woher', Object.entries(d.quellen).map(([k, name]) => [k, mitZahl(name, zaehlen({ quelle: k }))]))}
    </Aufklapp>
  )
}

// ---------------------------------------------------------------------------
//  Als PDF, Excel, drucken
// ---------------------------------------------------------------------------
function Mehr({ an, zu, d, erledigte, hilfe, pdf }) {
  const quellen = Object.keys(d.quellen).join(',')
  const los = (f) => () => { zu(); f() }
  return (
    <Aufklapp an={an} zu={zu} breite={21} name="Mehr" menue>
      <button type="button" role="menuitem" onClick={los(erledigte)}><ArchiveRestore size={20} aria-hidden="true" /><span>Erledigte ansehen<small>und wieder öffnen</small></span></button>
      <hr />
      <button type="button" role="menuitem" onClick={los(() => pdf(null))}><FileText size={20} aria-hidden="true" /><span>Briefing als PDF</span></button>
      {d.pms.length > 1 && d.pms.map((p) => <button key={p} type="button" role="menuitem" className="eingerueckt" onClick={los(() => pdf(p))}><PmZeichen name={p} farbe={d.pm_farben[p]} /><span>nur für {p}</span></button>)}
      <hr />
      <button type="button" role="menuitem" onClick={los(() => linkHerunterladen(`/aufgaben/export?format=xlsx&quellen=${quellen}`))}><Download size={20} aria-hidden="true" /><span>Als Excel-Liste</span></button>
      <button type="button" role="menuitem" onClick={los(() => linkHerunterladen(`/aufgaben/export?format=json&quellen=${quellen}`))}><Download size={20} aria-hidden="true" /><span>Für die Pendenzen-App<small>JSON</small></span></button>
      <button type="button" role="menuitem" onClick={los(() => setTimeout(() => window.print(), 80))}><Printer size={20} aria-hidden="true" /><span>Liste drucken</span></button>
      <hr />
      <button type="button" role="menuitem" onClick={los(hilfe)}><CircleHelp size={20} aria-hidden="true" /><span>So geht’s</span></button>
    </Aufklapp>
  )
}

export default function Aufgaben() {
  const [roh, neu, fehler] = useDaten(() => get('/aufgaben'), [], 'aufgaben')
  const d = useMemo(() => roh && { ...roh, pms: roh.pms.map((p) => p.name) }, [roh])
  const { einstellungen: { arbeit } } = useProfil()
  const [pmWahl, setPm] = useMerken('aufgaben_filter_pm', '')
  const [f, setF] = useBleibt('aufgaben-filter', { zeit: ALLE, bereich: ALLE, quelle: ALLE })
  const [suche, setSuche] = useBleibt('aufgaben-suche', '')
  const [wahl, setWahl] = useBleibt('aufgabe-gewaehlt', null)
  const [ansicht, setAnsicht] = useState('offen')
  const [offen, setOffen] = useState('')                         // '', 'filter' oder 'mehr'
  const [neueOffen, setNeueOffen] = useState(false)              // true oder schon getippter Text (aus der Suche)
  const [mptOffen, setMptOffen] = useState(false)
  const [hilfe, setHilfe] = useState(false)
  const [pdf, pdfFenster] = usePdf()
  const [fenster, setFenster] = useState(false)                  // schmaler Bildschirm: Einzelheiten im Fenster
  const [params, setParams] = useSearchParams()
  const filterKnopf = useRef(null), mehrKnopf = useRef(null)
  const eng = usePlatz() === 'eng'

  useEffect(() => { document.title = 'Was steht an – Arbeits-Assistent' }, [])
  useEffect(() => {                                              // im Chat etwas notiert oder erledigt
    window.addEventListener('aufgaben-neu-laden', neu)
    return () => window.removeEventListener('aufgaben-neu-laden', neu)
  }, [neu])
  const liest = d?.anhaenge_stand?.laeuft || d?.anhaenge_stand?.ki
  useEffect(() => {                                              // solange Anhänge gelesen werden: nachschauen
    if (!liest) return undefined
    const t = setInterval(neu, 3000)
    return () => clearInterval(t)
  }, [liest, neu])

  const eigene = useMemo(() => (d ? arbeit.pms.filter((x) => d.pms.includes(x)) : []), [arbeit.pms, d])
  // Gemerkter Filter, den es nicht mehr gibt (PM entfernt): so tun, als wäre «Alle» gewählt
  const pm = !d ? ALLE : pmWahl === OHNE_PM && d.aufgaben.some((a) => !a.pm) || d.pms.includes(pmWahl) || pmWahl === ALLE || pmWahl === MEINE && eigene.length ? pmWahl : eigene.length ? MEINE : ALLE
  const q = suche.trim().toLowerCase()
  const passt = useCallback((a, x) => (x.pm === ALLE || (x.pm === OHNE_PM ? !a.pm : x.pm === MEINE ? !a.pm || eigene.includes(a.pm) : a.pm === x.pm))
    && (x.zeit === ALLE || ZEITEN[x.zeit][1](a)) && (x.bereich === ALLE || a.kachel === x.bereich) && (x.quelle === ALLE || a.quelle === x.quelle) && (!q || gefunden(a, q)), [eigene, q])
  const zaehlen = (x) => d.aufgaben.filter((a) => passt(a, { ...f, pm, ...x })).length
  const gruppen = useMemo(() => {
    if (!d) return []
    const da = d.aufgaben.filter((a) => passt(a, { ...f, pm }))
    return d.gruppen.map((g) => [g, sortiert(da.filter((a) => a.gruppe === g))]).filter(([, l]) => l.length)
  }, [d, f, pm, passt])
  const folge = gruppen.flatMap(([, l]) => l)
  const gewaehlt = folge.find((a) => a.id === wahl) || d?.aufgaben.find((a) => a.id === wahl && fenster) || folge[0] || null
  const waehlen = (a, klick) => { setWahl(a.id); if (klick && eng) setFenster(true) }
  const weiter = () => { const i = folge.indexOf(gewaehlt), a = folge[i + 1] || folge[i - 1]; setWahl(a?.id ?? null); setFenster(false) }

  // Aus der Suche oder dem Chat: «Neue Aufgabe», «MPT einlesen», nur ein PM oder eine bestimmte Aufgabe
  useEffect(() => {
    if (!d || ![...params.keys()].length) return
    if (params.get('neu')) setNeueOffen(params.get('text') || true)
    if (params.get('mpt')) setMptOffen(true)
    const nurPm = params.get('pm')
    if (nurPm) { setPm(nurPm === 'ohne' ? OHNE_PM : d.pms.find((x) => x.toLowerCase().includes(nurPm.toLowerCase())) || ALLE) }
    const a = d.aufgaben.find((x) => String(x.id) === (params.get('auf') || params.get('offen')))
    if (a) {
      setWahl(a.id); setFenster(eng); setF({ zeit: ALLE, bereich: ALLE, quelle: ALLE }); setSuche('')
      if (!passt(a, { pm, zeit: ALLE, bereich: ALLE, quelle: ALLE })) setPm(ALLE)
      setTimeout(() => document.querySelector('.seitenliste .lz.an')?.scrollIntoView({ block: 'center' }), 60)
    }
    setParams({}, { replace: true })
  }, [d, params]) // eslint-disable-line react-hooks/exhaustive-deps

  if (!d) return <div className="inhalt-breite"><Zustand fehler={fehler} neu={neu} /></div>
  if (!d.pms.length) {
    return (
      <div className="buehne einzeln"><Karte>
        <KartenTitel unter="Dann ordnet der Assistent Mails und Aufgaben von selbst dem richtigen PM zu.">Für welche PMs arbeitest du?</KartenTitel><PmFormular bisher={[]} gespeichert={neu} />
      </Karte></div>
    )
  }
  const alle = d.aufgaben.filter((a) => passt(a, { pm, zeit: ALLE, bereich: ALLE, quelle: ALLE }))
  const satz = tagesSatz({ dringend: alle.filter((a) => GRUPPE_ART[a.gruppe] === 'rot').length, ueberfaellig: alle.filter((a) => a.gruppe === 'Überfällig').length, erledigt: d.erledigt_heute })
  const aktiv = [f.zeit !== ALLE && [ZEITEN[f.zeit][0], { zeit: ALLE }], f.bereich !== ALLE && [kachelName(f.bereich), { bereich: ALLE }], f.quelle !== ALLE && [d.quellen[f.quelle], { quelle: ALLE }]].filter(Boolean)
    .map(([name, x]) => [name, () => setF({ ...f, ...x })]).concat(q ? [[`«${suche.trim()}»`, () => setSuche('')]] : [])
  const leeren = () => { setF({ zeit: ALLE, bereich: ALLE, quelle: ALLE }); setSuche(''); setPm(ALLE) }
  const alsPdf = (p) => pdf(() => post('/aufgaben/pdf', { pm: p, quellen: Object.keys(d.quellen) }))
  const detail = gewaehlt && <AufgabeDetail key={gewaehlt.id} a={gewaehlt} alle={d.aufgaben} d={d} neu={neu} waehlen={waehlen} weg={weiter} />

  return (
    <div className="buehne zwei">
      <section className="links" aria-label="Aufgaben">
        <header className="seitenkopf">
          <h1>Was steht an</h1>
          <div className="zeile">
            <Knopf icon={Megaphone} title="MPT einlesen: Screenshot oder kopierte Zeilen" onClick={() => setMptOffen(true)}>MPT</Knopf>
            <Knopf art="haupt" icon={Plus} title="Neue Aufgabe notieren" onClick={() => setNeueOffen(true)}>Aufgabe</Knopf>
            <button type="button" ref={mehrKnopf} className="still nur-icon" aria-haspopup="menu" aria-expanded={offen === 'mehr'} title="Erledigte, PDF, Excel, drucken" aria-label="Mehr" onClick={() => setOffen(offen === 'mehr' ? '' : 'mehr')}><MoreHorizontal size={22} aria-hidden="true" /></button>
          </div>
          <p>{satz}</p>
        </header>
        {hilfe && <Hilfe name="aufgaben" zu={() => setHilfe(false)} />}
        {ansicht === 'offen' ? (
          <>
            <PmFilter pms={d.pms} farben={d.pm_farben} eigene={eigene.length > 0} ohne={d.aufgaben.some((a) => !a.pm)} pm={pm} setPm={setPm} aktiv={aktiv}
              filter={{ ref: filterKnopf, offen: offen === 'filter', onClick: () => setOffen(offen === 'filter' ? '' : 'filter') }} />
            <p className="nur-druck">Stand {kurzDatum(inTagen(0), { lang: true })}, {n(folge.length, 'offene Aufgabe', 'offene Aufgaben')}</p>
            <Liste d={d} gruppen={gruppen} gewaehlt={eng ? null : gewaehlt} neu={neu} waehlen={waehlen} leer={d.aufgaben.length
              ? <p className="leise liste-leer">Mit diesem Filter ist nichts offen. <button type="button" className="text-knopf" onClick={leeren}>Alle anzeigen</button></p>
              : <p className="leise liste-leer">Nichts offen. Neue Aufgaben kommen aus deinen Mails und aus dem MPT, oder du notierst selbst eine.</p>} />
          </>
        ) : <Erledigte d={d} neu={neu} zu={() => setAnsicht('offen')} />}
      </section>
      <section className="rechts" aria-label="Einzelheiten">{detail || <div className="detail-leer"><div><ListChecks size={34} aria-hidden="true" /><p>{d.aufgaben.length ? 'Wähl links eine Aufgabe.' : 'Alles erledigt. Schön!'}</p></div></div>}</section>
      {eng && fenster && gewaehlt && <Fenster titel="Aufgabe" zu={() => setFenster(false)}>{detail}</Fenster>}
      {offen === 'filter' && <FilterFenster an={filterKnopf} zu={() => setOffen('')} d={d} f={f} setF={setF} suche={suche} setSuche={setSuche} zaehlen={zaehlen} />}
      {offen === 'mehr' && <Mehr an={mehrKnopf} zu={() => setOffen('')} d={d} erledigte={() => setAnsicht('erledigt')} hilfe={() => setHilfe(true)} pdf={alsPdf} />}
      {neueOffen && <NeueAufgabe d={d} vorgabe={typeof neueOffen === 'string' ? neueOffen : ''} zu={() => setNeueOffen(false)} geaendert={neu} />}
      {mptOffen && <MptEinlesen zu={() => setMptOffen(false)} fertig={() => { neu(); geaendertMelden() }} />}
      {pdfFenster}
    </div>
  )
}
