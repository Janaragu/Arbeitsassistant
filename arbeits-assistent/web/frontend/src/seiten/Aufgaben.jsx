// «Was steht an»: alle offenen Aufgaben (Mails, MPT, eigene) in einer Liste nach Dringlichkeit.
// Oben nach Zeit, links nach PM, Bereich und Quelle filtern; abhaken mit «Rückgängig»; Erledigtes nachschauen.
import { useEffect, useMemo, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import {
  ArchiveRestore, Download, Flag, ImagePlus, ListChecks, Mail, Megaphone, Pencil, Plus, Printer, Settings, X,
} from 'lucide-react'
import { get, linkHerunterladen, post } from '../api'
import {
  Auswahl, Badge, Balken, Feld, Karte, KartenTitel, Klapp, Knopf, Kopf, Leer, Segmente, Suchfeld, Zustand,
  useAktion, useDaten, useMeldung, useMerken,
} from '../ui'
import { AbhakKreis, AufgabeFenster, NeueAufgabe, geaendertMelden } from '../Aufgabe'
import { AufgabeTitel, Erinnerung, Frist, MptAngaben, OHNE_PM, PmName, PmZeichen, istMail, kachelIcon, kachelName, mptVon } from '../teile'
import { absenderName, inTagen, kurzDatum, n, tageBis, zeitText } from '../texte'
import { useThema } from '../anzeige'
import { useNachruecken } from '../fluss'
import { PdfKnopf } from '../pdf'
import { useProfil } from '../profil'
import MptEinlesen from '../Mpt'
import PmFormular from '../PmFormular'

const ALLE = '__alle__', MEINE = '__meine__'
const QUELLE_ICON = { mail: Mail, mpt: Megaphone, manuell: Pencil }
const GRUPPE_ART = { 'Überfällig': 'rot', Heute: 'rot', Morgen: 'gelb', 'Diese Woche': 'gelb' }

function sortiert(liste) {
  const prio = { hoch: 0, mittel: 1, niedrig: 2 }
  return [...liste].sort((a, b) => (a.frist || '9999').localeCompare(b.frist || '9999') || (prio[a.prio] ?? 1) - (prio[b.prio] ?? 1))
}

function Zeile({ a, d, neu, oeffnen }) {
  const [weg, setWeg] = useState(false)
  const [, los] = useAktion()
  const melden = useMeldung()
  const mail = istMail(a), mpt = mptVon(a)
  const Icon = kachelIcon(a.kachel)
  const pmSetzen = async (pm) => {
    if (!pm || !await los(() => post(`/aufgaben/${a.id}/pm`, { pm, lernen_von: a.quelle === 'mail' ? a.absender : null }))) return
    melden(a.quelle === 'mail' && a.absender ? `Mails von ${absenderName(a.absender)} gehören ab jetzt zu ${pm}` : `${pm} zugeordnet`)
    neu()
  }
  return (
    <li className={`a-zeile ${weg ? 'weg' : ''}`} data-k={a.id}>
      <AbhakKreis a={a} fertig={neu} setWeg={setWeg} />
      <div className="a-inhalt-block">
        <button type="button" className="a-inhalt" onClick={() => oeffnen(a)} title="Öffnen und bearbeiten">
          <span className="a-titel"><AufgabeTitel a={a} /></span>
          {mail && <span className="a-text">{a.text}</span>}
          {mpt && <MptAngaben m={mpt} />}
        </button>
        <div className="a-meta">
          {a.pm ? <PmName name={a.pm} farbe={d.pm_farben[a.pm]} /> : (
            <span className="a-teil"><PmZeichen /><Auswahl className="a-pm-wahl" wert="" leer="PM zuordnen …" optionen={d.pms} onChange={pmSetzen} aria-label="PM zuordnen" /></span>
          )}
          <span className="a-teil"><Icon size={16} aria-hidden="true" />{kachelName(a.kachel)}</span>
          {!mail && !mpt && a.auftraggeber && <span>{a.auftraggeber}</span>}
          {a.prio === 'hoch' && <Badge farbe="rot" icon={Flag}>Wichtig</Badge>}
          {a.erinnern && <Erinnerung datum={a.erinnern} />}
        </div>
      </div>
      <div className="a-rechts">
        <Frist frist={a.frist} mpt={!!mpt} />
        <div className="a-knoepfe">
          <Knopf className={`klein ${a.bilder?.length ? '' : 'nur-icon'}`} icon={ImagePlus} title={a.bilder?.length ? 'Screenshots ansehen' : 'Screenshot anhängen'} aria-label="Screenshots" onClick={() => oeffnen(a, true)}>{a.bilder?.length || null}</Knopf>
          <Knopf className="klein nur-icon" icon={Pencil} title="Bearbeiten: Text, Frist, PM, Bereich" onClick={() => oeffnen(a)} />
        </div>
      </div>
    </li>
  )
}

function FilterGruppe({ titel, optionen, wert, setWert }) {
  return (
    <section className="karte filter" aria-label={`Filter: ${titel}`}>
      <h3>{titel}</h3>
      {optionen.map(([k, name, zahl, vorne]) => (
        <button key={k} type="button" aria-pressed={wert === k} className={`${wert === k ? 'an' : ''} ${zahl ? '' : 'nichts'}`} onClick={() => setWert(k)}>
          {vorne}<span className="nm">{name}</span><span className="zahl">{zahl}</span>
        </button>
      ))}
    </section>
  )
}

// Zeit-Filter oben: passt eine Aufgabe in die gewählte Zeit?
const ZEITEN = {
  [ALLE]: () => true,
  ueberfaellig: (a) => a.gruppe === 'Überfällig',
  heute: (a) => a.gruppe === 'Heute',
  bald: (a) => a.frist && tageBis(a.frist) >= 1 && tageBis(a.frist) <= 7,
}
const ZEIT_NAME = { ueberfaellig: 'Überfällig', heute: 'Heute', bald: 'Nächste 7 Tage' }

function Offene({ d, neu, oeffnen, suche, setSuche }) {
  const eigene = useProfil().einstellungen.arbeit.pms.filter((x) => d.pms.includes(x))      // im Profil gewählt: dann zuerst nur diese
  const [pmWahl, setPm] = useMerken('aufgaben_filter_pm', eigene.length ? MEINE : ALLE)
  const huelle = useRef(null)
  useNachruecken(huelle)
  const [bereichWahl, setBereich] = useMerken('aufgaben_filter_bereich', ALLE)
  const [quelleWahl, setQuelle] = useMerken('aufgaben_filter_quelle', ALLE)
  const [zeit, setZeit] = useState(ALLE)
  const alle = d.aufgaben
  const bereiche = d.kacheln.filter((k) => alle.some((a) => a.kachel === k))
  // Gemerkte Filter, die es nicht mehr gibt (PM entfernt, Bereich leer): so tun, als wäre «Alle» gewählt
  const pm = pmWahl === OHNE_PM ? (alle.some((a) => !a.pm) ? OHNE_PM : ALLE) : pmWahl === MEINE ? (eigene.length ? MEINE : ALLE) : d.pms.includes(pmWahl) ? pmWahl : ALLE
  const bereich = bereiche.includes(bereichWahl) ? bereichWahl : ALLE
  const quelle = d.quellen[quelleWahl] ? quelleWahl : ALLE
  const pPm = (a, k = pm) => k === ALLE || (k === OHNE_PM ? !a.pm : k === MEINE ? !a.pm || eigene.includes(a.pm) : a.pm === k)
  const pBereich = (a, k = bereich) => k === ALLE || a.kachel === k
  const pQuelle = (a, k = quelle) => k === ALLE || a.quelle === k
  const q = suche.trim().toLowerCase()
  const pSuche = (a) => !q || [a.text, a.betreff, a.absender, a.auftraggeber, a.pm, a.kachel, a.details?.name, a.details?.budget, ...(a.stichworte || [])]
    .some((x) => (x || '').toLowerCase().includes(q))
  const zaehlen = (p) => alle.filter(p).length
  const ohneZeit = alle.filter((a) => pPm(a) && pBereich(a) && pQuelle(a) && pSuche(a))
  const sichtbar = ohneZeit.filter(ZEITEN[zeit])
  // Zahlen je Filter: zusammen mit den anderen Filtern, damit man sieht, was übrig bleibt
  const rest = (a) => ZEITEN[zeit](a) && pSuche(a)
  const pmOpt = [...(eigene.length ? [[MEINE, 'Deine PMs', zaehlen((a) => rest(a) && pPm(a, MEINE) && pBereich(a) && pQuelle(a))]] : []), [ALLE, 'Alle PMs', zaehlen((a) => rest(a) && pBereich(a) && pQuelle(a))],
    ...d.pms.map((p) => [p, p, zaehlen((a) => rest(a) && pPm(a, p) && pBereich(a) && pQuelle(a)), <PmZeichen key="z" name={p} farbe={d.pm_farben[p]} />]),
    ...(alle.some((a) => !a.pm) ? [[OHNE_PM, OHNE_PM, zaehlen((a) => rest(a) && pPm(a, OHNE_PM) && pBereich(a) && pQuelle(a)), <PmZeichen key="z" />]] : [])]
  const bOpt = [[ALLE, 'Alle Bereiche', zaehlen((a) => rest(a) && pPm(a) && pQuelle(a))], ...bereiche.map((k) => {
    const I = kachelIcon(k)
    return [k, kachelName(k), zaehlen((a) => rest(a) && pPm(a) && pBereich(a, k) && pQuelle(a)), <I key="i" size={17} aria-hidden="true" />]
  })]
  const qOpt = [[ALLE, 'Alle Quellen', zaehlen((a) => rest(a) && pPm(a) && pBereich(a))], ...Object.entries(d.quellen).map(([k, name]) => {
    const I = QUELLE_ICON[k] || Mail
    return [k, name, zaehlen((a) => rest(a) && pPm(a) && pBereich(a) && pQuelle(a, k)), <I key="i" size={17} aria-hidden="true" />]
  })]
  const gewaehlt = [zeit !== ALLE && [ZEIT_NAME[zeit], () => setZeit(ALLE)], pm !== ALLE && pm !== MEINE && [pm, () => setPm(eigene.length ? MEINE : ALLE)], bereich !== ALLE && [kachelName(bereich), () => setBereich(ALLE)],
    quelle !== ALLE && [d.quellen[quelle], () => setQuelle(ALLE)], q && [`«${suche.trim()}»`, () => setSuche('')]].filter(Boolean)
  const zurueck = () => { setPm(ALLE); setBereich(ALLE); setQuelle(ALLE); setZeit(ALLE); setSuche('') }
  const zahl = (k) => ohneZeit.filter(ZEITEN[k]).length
  const dringend = zaehlen((a) => a.gruppe === 'Überfällig' || a.gruppe === 'Heute'), erledigt = d.erledigt_heute

  return (
    <div className="stapel">
      <div className="kennzahlen mit-fortschritt" role="group" aria-label="Nach Zeit filtern">
        {[[ALLE, 'Alle offenen'], ['ueberfaellig', 'Überfällig', 'var(--rot)'], ['heute', 'Heute', 'var(--rot)'], ['bald', 'Nächste 7 Tage']].map(([k, name, farbe]) => (
          <button key={k} type="button" className={`kennzahl ${zeit === k ? 'an' : ''}`} aria-pressed={zeit === k} onClick={() => setZeit(k)}>
            <span className="wert" style={farbe && zahl(k) ? { color: farbe } : undefined}>{zahl(k)}</span><span className="name">{name}</span>
          </button>
        ))}
        <div className="fortschritt">
          <div><span>Heute geschafft</span><span className="warm">{erledigt} von {erledigt + dringend}</span></div>
          <Balken warm anteil={erledigt + dringend ? erledigt / (erledigt + dringend) : 0} name="Heute geschafft" />
        </div>
      </div>
      <div className="zwei-spalten">
        <aside className="filter-seite" aria-label="Filter">
          <FilterGruppe titel="PM" optionen={pmOpt} wert={pm} setWert={setPm} />
          <FilterGruppe titel="Bereich" optionen={bOpt} wert={bereich} setWert={setBereich} />
          <FilterGruppe titel="Woher" optionen={qOpt} wert={quelle} setWert={setQuelle} />
        </aside>
        <div className="stapel" ref={huelle}>
          <div className="filter-kompakt">
            {[['PM', pmOpt, pm, setPm], ['Bereich', bOpt, bereich, setBereich], ['Woher', qOpt, quelle, setQuelle]].map(([t, o, w, s]) => (
              <Feld key={t} titel={t}><Auswahl wert={w} optionen={o.map(([k, name, z]) => [k, `${name} (${z})`])} onChange={s} /></Feld>
            ))}
          </div>
          {gewaehlt.length > 0 && (
            <div className="filter-an" role="status">
              <span>{n(sichtbar.length, 'Aufgabe', 'Aufgaben')} mit Filter:</span>
              {gewaehlt.map(([name, weg]) => <button key={name} type="button" onClick={weg} title="Diesen Filter entfernen">{name}<X size={15} aria-hidden="true" /></button>)}
              <button type="button" className="alle" onClick={zurueck}>Alle anzeigen</button>
            </div>
          )}
          <p className="nur-druck">Stand {kurzDatum(inTagen(0), { lang: true })}, {n(sichtbar.length, 'offene Aufgabe', 'offene Aufgaben')}{gewaehlt.length > 0 && ` (Filter: ${gewaehlt.map(([x]) => x).join(', ')})`}</p>
          {!sichtbar.length && (
            <Karte><Leer icon={ListChecks} titel={alle.length ? 'Mit diesem Filter ist nichts offen' : 'Alles erledigt'}>
              {alle.length ? <div style={{ marginTop: '.75rem' }}><Knopf onClick={zurueck}>Alle Aufgaben anzeigen</Knopf></div>
                : 'Neue Aufgaben kommen aus deinen Mails und aus dem MPT. Oder du notierst oben selbst eine.'}
            </Leer></Karte>
          )}
          {d.gruppen.map((g) => {
            const l = sortiert(sichtbar.filter((a) => a.gruppe === g))
            return l.length > 0 && (
              <section key={g} className="karte a-gruppe" aria-label={g}>
                <h2 className={`a-gruppe-titel ${GRUPPE_ART[g] || ''}`}>{g}<span className="zahl">{l.length}</span></h2>
                <ul style={{ listStyle: 'none', margin: 0, padding: 0 }}>{l.map((a) => <Zeile key={a.id} a={a} d={d} neu={neu} oeffnen={oeffnen} />)}</ul>
              </section>
            )
          })}
        </div>
      </div>
    </div>
  )
}

function Erledigte({ d, neu, suche }) {
  const [liste, laden, fehler] = useDaten(() => get('/aufgaben/erledigte'))
  const [, los] = useAktion()
  if (!liste) return <Zustand fehler={fehler} neu={laden} />
  const q = suche.trim().toLowerCase()
  const l = liste.filter((a) => !q || [a.text, a.betreff, a.absender, a.pm, a.details?.name].some((x) => (x || '').toLowerCase().includes(q)))
  if (!l.length) return <Karte><Leer icon={ListChecks} titel={q ? 'Nichts gefunden' : 'Noch nichts abgehakt'}>{q ? `Keine erledigte Aufgabe passt zu «${suche.trim()}».` : 'Abgehakte Aufgaben erscheinen hier und lassen sich wieder öffnen.'}</Leer></Karte>
  return (
    <section className="karte a-gruppe" aria-label="Erledigte Aufgaben">
      <h2 className="a-gruppe-titel">Zuletzt erledigt<span className="zahl">{l.length}</span></h2>
      <ul style={{ listStyle: 'none', margin: 0, padding: 0 }}>
        {l.map((a) => (
          <li key={a.id} className="a-zeile" style={{ gridTemplateColumns: 'minmax(0,1fr) auto' }}>
            <div className="a-inhalt"><span className="a-titel"><AufgabeTitel a={a} /></span>{istMail(a) && <span className="a-text">{a.text}</span>}
              <div className="a-meta">{a.pm && <PmName name={a.pm} farbe={d.pm_farben[a.pm]} />}<span>{a.erledigt_am ? `Erledigt ${zeitText(a.erledigt_am)}` : 'Früher erledigt'}</span></div></div>
            <Knopf className="klein" style={{ alignSelf: 'center' }} icon={ArchiveRestore} onClick={async () => { if (await los(() => post(`/aufgaben/${a.id}/wiederherstellen`), 'Wieder offen')) { laden(); neu(); geaendertMelden() } }}>Wieder öffnen</Knopf>
          </li>
        ))}
      </ul>
    </section>
  )
}

export default function Aufgaben() {
  const { farbe } = useThema()
  const [roh, neu, fehler] = useDaten(() => get('/aufgaben'), [], 'aufgaben')
  const [ansicht, setAnsicht] = useState('offen')
  const [suche, setSuche] = useState('')
  const [neuOffen, setNeuOffen] = useState(false)                // true oder schon getippter Text (aus der Suche)
  const [mptOffen, setMptOffen] = useState(false)
  const [offen, setOffen] = useState(null)                       // { a, bilder }
  const [pdfPm, setPdfPm] = useState('')
  const [params, setParams] = useSearchParams()
  const d = useMemo(() => roh && { ...roh, pms: roh.pms.map((p) => p.name) }, [roh])

  useEffect(() => {                                              // im Assistenten rechts etwas notiert
    window.addEventListener('aufgaben-neu-laden', neu)
    return () => window.removeEventListener('aufgaben-neu-laden', neu)
  }, [neu])

  // Aus der Suche: «Neue Aufgabe», «MPT einlesen» oder eine bestimmte Aufgabe öffnen
  useEffect(() => {
    if (!d || ![...params.keys()].length) return
    if (params.get('neu')) setNeuOffen(params.get('text') || true)
    if (params.get('mpt')) setMptOffen(true)
    const a = d.aufgaben.find((x) => String(x.id) === params.get('offen'))
    if (a) setOffen({ a })
    setParams({}, { replace: true })
  }, [d, params, setParams])

  const kopf = (
    <Kopf titel="Was steht an" icon={ListChecks} farbe={farbe('aufgaben')} hilfe="aufgaben" text="Alles, was offen ist – aus Mails, MPT und eigenen Notizen. Das Dringendste zuoberst.">
      {d?.pms.length > 0 && <>
        <Knopf icon={Megaphone} onClick={() => setMptOffen(true)}>MPT einlesen</Knopf>
        <Knopf art="haupt" icon={Plus} onClick={() => setNeuOffen(true)}>Neue Aufgabe</Knopf>
      </>}
    </Kopf>
  )
  if (!d) return <>{kopf}<Zustand fehler={fehler} neu={neu} /></>
  if (!d.pms.length) {
    return <>{kopf}<Karte><KartenTitel unter="Dann ordnet der Assistent Mails und Aufgaben von selbst dem richtigen PM zu.">Zuerst: Für welche PMs arbeitest du?</KartenTitel><PmFormular bisher={[]} gespeichert={neu} /></Karte></>
  }
  const quellen = Object.keys(d.quellen).join(',')
  return (
    <div>
      {kopf}
      <div className="zeile-zwischen nicht-drucken" style={{ marginBottom: '1.1rem' }}>
        <Suchfeld wert={suche} onChange={setSuche} placeholder="Suchen, z.B. Lumina oder WEP 4711" name="Aufgaben suchen" />
        <Segmente name="Ansicht" optionen={[['offen', `Offen (${d.aufgaben.length})`], ['erledigt', 'Erledigt']]} wert={ansicht} onChange={setAnsicht} />
      </div>
      {ansicht === 'offen' ? <Offene d={d} neu={neu} oeffnen={(a, bilder) => setOffen({ a, bilder })} suche={suche} setSuche={setSuche} /> : <Erledigte d={d} neu={neu} suche={suche} />}
      <div className="nicht-drucken" style={{ marginTop: '1.75rem' }}>
        <Klapp titel="Als PDF, drucken, exportieren" icon={Settings}>
          <div className="zeile" style={{ marginBottom: '.8rem' }}>
            <Auswahl style={{ width: 'auto' }} wert={pdfPm} leer="Alle Aufgaben" optionen={d.pms.map((p) => [p, `Briefing für ${p}`])} onChange={setPdfPm} aria-label="Für wen ist das PDF?" />
            <PdfKnopf art="haupt" holen={() => post('/aufgaben/pdf', { pm: pdfPm || null, quellen: Object.keys(d.quellen) })} />
          </div>
          <div className="zeile">
            <Knopf icon={Printer} onClick={() => window.print()}>Liste drucken</Knopf>
            <Knopf icon={Download} onClick={() => linkHerunterladen(`/aufgaben/export?format=xlsx&quellen=${quellen}`)}>Als Excel-Liste</Knopf>
            <Knopf icon={Download} onClick={() => linkHerunterladen(`/aufgaben/export?format=json&quellen=${quellen}`)}>Für die Pendenzen-App (JSON)</Knopf>
          </div>
          <p className="leise" style={{ margin: '.9rem 0 0' }}>PMs, Kürzel und die Zuständigkeitsliste (Hersteller pro PM) findest du unter <Link to="/einstellungen?bereich=pms">Einstellungen › PMs</Link>.</p>
        </Klapp>
      </div>
      {neuOffen && <NeueAufgabe d={d} vorgabe={typeof neuOffen === 'string' ? neuOffen : ''} zu={() => setNeuOffen(false)} geaendert={neu} />}
      {mptOffen && <MptEinlesen zu={() => setMptOffen(false)} fertig={() => { neu(); geaendertMelden() }} />}
      {offen && <AufgabeFenster aufgabe={offen.a} bilder={offen.bilder} d={d} zu={() => setOffen(null)} geaendert={neu} />}
    </div>
  )
}
