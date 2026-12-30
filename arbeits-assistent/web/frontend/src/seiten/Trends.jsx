// Trends: Neuheiten aus Fachseiten und neu zertifizierte Geräte, dem richtigen PM zugeordnet. Links die Liste, rechts die gewählte Meldung.
import { useEffect, useMemo, useRef, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import {
  BadgeCheck, Bookmark, Building2, CircleHelp, EyeOff, ExternalLink, MoreHorizontal, Newspaper, Plus, Power, RefreshCw, RotateCcw, Rss, Save, Sparkles, Trash2, TrendingUp, Undo2, Users,
} from 'lucide-react'
import { get, post } from '../api'
import { geaendertMelden } from '../Aufgabe'
import Aufklapp from '../Aufklapp'
import Bildchen from '../Bildchen'
import { useBleibt } from '../bleibt'
import { useNachruecken } from '../fluss'
import { auftragGeben } from '../gespraech'
import { useProfil } from '../profil'
import { PmZeichen } from '../teile'
import { kurzDatum, n, tageBis, zeitText } from '../texte'
import { ALLE, MEINE, PmFilter, mitZahl, pfeilTasten, vorname } from '../Zweiteilig'
import { Auswahl, Badge, Balken, Feld, Fenster, Haken, Hilfe, Hinweis, Karte, KartenTitel, Knopf, Pillen, Schalter, Zustand, useAktion, useDaten, useMeldung, usePlatz } from '../ui'

const ZEIGEN = { neu: 'Für deine PMs', vorgemerkt: 'Vorgemerkt', andere: 'Andere Themen', verworfen: 'Ausgeblendet' }
const wann = (iso) => { const t = tageBis(iso); return t === 0 ? 'heute' : t === -1 ? 'gestern' : t > -7 ? `vor ${-t} Tagen` : `am ${kurzDatum(iso, { tag: false })}` }

// ---------------------------------------------------------------------------
//  Rechts: eine Meldung
// ---------------------------------------------------------------------------
function Meldung({ x, d, neu, weg }) {
  const navigate = useNavigate()
  const [laeuft, los] = useAktion()
  const melden = useMeldung()
  const status = async (s, text, nachher) => { if (await los(() => post(`/trends/${x.id}/status`, { status: s }), text, s === 'verworfen' ? { text: 'Rückgängig', los: () => status('neu') } : undefined)) nachher?.(); neu() }
  // Anderer PM: zuerst nur diese Meldung, auf Wunsch gleich das ganze Thema
  const pmAendern = async (pm) => {
    const r = await los(() => post(`/trends/${x.id}/pm`, { pm }))
    if (!r) return
    melden(pm ? `Gehört jetzt zu ${pm}.` : 'Gehört jetzt zu keinem PM.', 'ok', x.thema ? { text: `Immer so für «${x.thema}»`, icon: null, los: async () => { if (await los(() => post('/trends/thema', { thema: x.thema, pm: pm || '-' }), `«${x.thema}» gehört jetzt ${pm ? `zu ${pm}` : 'niemandem'}`)) neu() } } : undefined)
    neu()
  }
  const vormerken = async () => {
    const r = await los(() => post(`/trends/${x.id}/vormerken`, { pm: x.pm }))
    if (r) { melden(`Für ${r.pm || x.pm} vorgemerkt. Steht jetzt in «Was steht an».`); geaendertMelden(); neu() }
  }
  const schreiben = () => auftragGeben(navigate, { name: `${vorname(x.pm)} davon schreiben`, werkzeug: 'frei', werte: {
    text: `Schreib ${vorname(x.pm)} (Product Manager in meinem Team, per Du) eine kurze Nachricht zu dieser Neuheit und frag, ob das etwas für unser Sortiment ist: «${x.titel}». ${x.kurz || ''}${x.thema ? ` Thema: ${x.thema}.` : ''} Quelle: ${x.feed || 'Liste der neu zertifizierten Matter-Geräte'}${x.link ? `, ${x.link}` : ''}` } })
  return (
    <div className="detail">
      <div className="mit-bild"><div>
        <Bildchen x={x} gross />
        <div>
          <h2>{x.titel}</h2>
          <p className="von">{x.quelle === 'matter' ? `Neu zertifiziert für Matter${x.geraet ? `, ${x.geraet}` : ''}` : `${x.feed}${x.region ? `, ${x.region}` : ''}`}, <span className="wann">{wann(x.datum)}</span></p>
          <div className="badges">
            {x.thema && <Badge farbe="akzent" icon={TrendingUp}>{x.thema}</Badge>}
            {x.bei_uns ? <Badge farbe="gruen" icon={Building2}>{x.hersteller || 'Hersteller'} führt ihr schon</Badge> : x.hersteller && <Badge farbe="gelb" icon={Building2}>{x.hersteller}: neuer Hersteller</Badge>}
            {x.status === 'vorgemerkt' && <Badge farbe="blau" icon={Bookmark}>Vorgemerkt</Badge>}
            {x.ki ? <Badge icon={Sparkles}>Von der KI zusammengefasst</Badge> : null}
          </div>
        </div>
      </div></div>
      {x.kurz && <p className="lang">{x.kurz}</p>}
      <section className="abnehmen">
        <h3><PmZeichen name={x.pm} farbe={d.pm_farben[x.pm]} gross />{x.pm ? `Passt zu ${x.pm}` : 'Für wen ist das?'}</h3>
        <p className="leise abnehmen-grund">{x.pm ? `${x.grund || 'Von dir zugeordnet'}${x.auch?.length ? `, teils auch ${x.auch.join(' und ')}` : ''}` : 'In deiner Liste betreut niemand dieses Thema.'}</p>
        <div className="knopfreihe">
          {x.pm && <Knopf art="haupt" onClick={schreiben}>{vorname(x.pm)} davon schreiben</Knopf>}
          {x.pm && x.status !== 'vorgemerkt' && <Knopf icon={Bookmark} laeuft={laeuft} title="Legt in «Was steht an» die Aufgabe «Trend prüfen» an" onClick={vormerken}>Vormerken</Knopf>}
          <Auswahl className="pm-wechseln" wert={x.pm || ''} leer="Kein PM" optionen={d.pms} onChange={pmAendern} aria-label="Zuständiger PM" />
        </div>
      </section>
      <div className="detail-fuss">
        {x.link && <a className="still" href={x.link} target="_blank" rel="noreferrer"><ExternalLink size={19} aria-hidden="true" />Artikel lesen</a>}
        {x.status === 'verworfen' ? <button type="button" className="still" onClick={() => status('neu', 'Wieder da')}><Undo2 size={19} aria-hidden="true" />Wieder zeigen</button>
          : x.status !== 'vorgemerkt' && <button type="button" className="still" onClick={() => status('verworfen', 'Ausgeblendet', weg)}><EyeOff size={19} aria-hidden="true" />Nicht interessant</button>}
      </div>
    </div>
  )
}

// ---------------------------------------------------------------------------
//  Fenster: Wer bekommt welches Thema, Quellen
// ---------------------------------------------------------------------------
function ThemenPms({ d, neu, zu }) {
  const [laeuft, los] = useAktion()
  const setzen = async (t, pm) => { if (await los(() => post('/trends/thema', { thema: t.thema, pm }), pm === '-' ? `«${t.thema}» gehört niemandem` : pm ? `«${t.thema}» gehört zu ${pm}` : `«${t.thema}» wieder nach deiner Liste`)) neu() }
  return (
    <Fenster titel="Wer bekommt welches Thema?" icon={Users} zu={zu} unter={d.zustaendigkeiten ? 'Aus den Kategorien deiner Zuständigkeitsliste. Stimmt etwas nicht, ändere es hier.' : 'Mit der Zuständigkeitsliste geschieht das von selbst.'}>
      <div className="themen-pms" aria-busy={laeuft || undefined}>
        {d.themen_pm.map((t) => (
          <div key={t.thema}>
            <span><b>{t.thema}</b>{(t.auch.length > 0 || (t.wie && t.wie !== 'liste')) && !t.wahl && <small>{t.wie !== 'liste' ? t.wie : `teils auch ${t.auch.join(', ')}`}</small>}</span>
            <Auswahl className="klein" wert={t.wahl} aria-label={`PM für ${t.thema}`} optionen={[['', t.automatisch || 'noch niemand'], ...d.pms.filter((p) => p !== t.automatisch).map((p) => [p, `${p} (geändert)`]), ...(t.automatisch ? [['-', 'niemand (geändert)']] : [])]} onChange={(pm) => setzen(t, pm)} />
          </div>
        ))}
      </div>
    </Fenster>
  )
}

function Quellen({ e, neu, zu }) {
  const [feeds, setFeeds] = useState(e.feeds)
  const [worte, setWorte] = useState((e.ausblenden || []).join(', '))
  const [laeuft, los] = useAktion()
  useEffect(() => setFeeds(e.feeds), [e.feeds])
  useEffect(() => setWorte((e.ausblenden || []).join(', ')), [e.ausblenden])
  const setzen = async (aenderung, text) => { if (await los(() => post('/trends/einstellungen', aenderung), text)) { neu(); return true } return false }
  const setze = (i, x) => setFeeds(feeds.map((y, j) => (j === i ? { ...y, ...x } : y)))
  return (
    <Fenster titel="Quellen und Einstellungen" icon={Rss} breit zu={zu} unter="Welche Seiten gelesen werden und was ausgeblendet bleibt" ungespeichert={JSON.stringify(feeds) !== JSON.stringify(e.feeds)}
      fuss={<><Knopf art="gefahr" className="links" icon={Power} onClick={async () => { if (await setzen({ an: false }, 'Trends ausgeschaltet')) zu() }}>Trends ausschalten</Knopf>
        <Knopf art="haupt" icon={Save} laeuft={laeuft} onClick={async () => { if (await setzen({ feeds }, 'Gespeichert')) zu() }}>Speichern</Knopf></>}>
      <div className="stapel">
        <div className="spalte" style={{ gap: '.2rem' }}>
          <Schalter an={e.matter} onChange={(v) => setzen({ matter: v })}>Neu zertifizierte Smart-Home-Geräte (Matter) anzeigen</Schalter>
          {e.matter && <Schalter an={e.unbekannte} onChange={(unbekannte) => setzen({ unbekannte })}>Auch Geräte von Herstellern, die weder in deiner Liste stehen noch bekannt sind</Schalter>}
          <Schalter an={e.ki} onChange={(v) => setzen({ ki: v })}>Meldungen von der KI kurz auf Deutsch zusammenfassen</Schalter>
          <Schalter an={e.bilder} onChange={(bilder) => setzen({ bilder })}>Das Bild aus dem Artikel zeigen</Schalter>
        </div>
        <Feld titel="Ausblenden, wenn im Titel steht" hilfe="Mit Komma trennen. Staubsauger, Fernseher, Handys und Ähnliches fallen schon von selbst weg.">
          <textarea className="feld" rows={2} value={worte} placeholder="zum Beispiel: Weihnachtsbeleuchtung, Kinderzimmer" onChange={(x) => setWorte(x.target.value)}
            onBlur={() => { const neueWorte = worte.split(/[,;\n]/).map((w) => w.trim()).filter(Boolean); if (neueWorte.join() !== (e.ausblenden || []).join()) setzen({ ausblenden: neueWorte }, 'Gespeichert') }} />
        </Feld>
        <h3 className="unter-titel" style={{ margin: 0 }}>Fachseiten</h3>
        {feeds.map((f, i) => (
          <div key={i} className="kasten-karte stapel" style={{ gap: '.6rem' }}>
            <div className="zeile-zwischen"><Haken an={f.an !== false} onChange={(an) => setze(i, { an })}>{f.name || 'Neue Quelle'}</Haken>
              <Knopf art="leise" className="klein" icon={Trash2} onClick={() => setFeeds(feeds.filter((_, j) => j !== i))}>Entfernen</Knopf></div>
            <div className="raster raster-3">
              <Feld titel="Name"><input className="feld" value={f.name} onChange={(x) => setze(i, { name: x.target.value })} /></Feld>
              <Feld titel="Adresse (RSS)"><input className="feld" value={f.url} placeholder="https://…/feed" onChange={(x) => setze(i, { url: x.target.value })} /></Feld>
              <Feld titel="Region"><Auswahl wert={f.region} optionen={['Schweiz', 'Europa', 'Welt']} onChange={(v) => setze(i, { region: v })} /></Feld>
            </div>
          </div>
        ))}
        <div className="zeile">
          <Knopf icon={Plus} onClick={() => setFeeds([...feeds, { name: '', url: '', region: 'Schweiz', an: true }])}>Quelle hinzufügen</Knopf>
          <Knopf art="leise" icon={RotateCcw} onClick={async () => { if (await los(() => post('/trends/standard_feeds'), 'Standard-Quellen wiederhergestellt')) neu() }}>Standard-Quellen</Knopf>
        </div>
        <p className="sehr-leise" style={{ margin: 0 }}>Viele Fachseiten und Hersteller haben einen RSS-Feed, oft unter …/feed oder …/rss.xml.</p>
      </div>
    </Fenster>
  )
}

// ---------------------------------------------------------------------------
//  Links: Liste, Filter, Themen im Aufwind
// ---------------------------------------------------------------------------
function Zeile({ x, d, an, waehlen }) {
  return (
    <li className={`lz lz-bild ${an ? 'an' : ''}`} data-k={x.id}>
      <Bildchen x={x} />
      <button type="button" className="lz-text" aria-current={an || undefined} onClick={() => waehlen(x.id, true)}><b>{x.titel}</b><small className="eine-zeile">{[x.hersteller, x.thema || x.feed].filter(Boolean).join(', ')}</small></button>
      {x.status === 'vorgemerkt' && <span className="lz-zeichen"><Bookmark size={17} aria-label="Vorgemerkt" /></span>}
      <PmZeichen name={x.pm} farbe={d.pm_farben[x.pm]} />
    </li>
  )
}

function Aufwind({ themen }) {
  if (!themen.length) return null
  const max = Math.max(1, ...themen.map((t) => t.jetzt))
  return (
    <section className="aufwind" aria-label="Themen im Aufwind">
      <h2>Themen im Aufwind</h2>
      <p className="sehr-leise">Meldungen der letzten 30 Tage, verglichen mit den 30 Tagen davor</p>
      {themen.slice(0, 5).map((t) => (
        <div key={t.thema}><div className="zeile-zwischen"><b>{t.thema}</b><span className="leise">{t.jetzt}{t.prozent === null ? ', neu' : t.prozent ? `, ${t.prozent > 0 ? '+' : ''}${t.prozent} %` : ''}</span></div><Balken anteil={t.jetzt / max} name={t.thema} /></div>
      ))}
    </section>
  )
}

// Warum die Liste gerade leer ist, und was hilft
function Leer({ d, zeigen, andere, setZeigen, leeren }) {
  if (!d.eintraege.length) return <p className="leise liste-leer">Noch nichts da. Klick oben auf «Aktualisieren», dann liest der Assistent die Fachseiten.</p>
  if (zeigen === 'andere') return <p className="leise liste-leer">Zu jeder Meldung gibt es einen PM.</p>
  if (zeigen === 'vorgemerkt') return <p className="leise liste-leer">Noch nichts vorgemerkt. Mit «Vormerken» wird aus einer Meldung eine Aufgabe für den PM.</p>
  if (zeigen === 'verworfen') return <p className="leise liste-leer">Was du ausblendest, findest du hier wieder.</p>
  if (!d.zustaendigkeiten && andere > 0) return <p className="leise liste-leer">Ohne deine Zuständigkeitsliste weiss ich nicht, welcher PM welches Thema betreut. <button type="button" className="text-knopf" onClick={() => setZeigen('andere')}>Alle {andere} Meldungen ansehen</button></p>
  return <p className="leise liste-leer">Dazu gibt es gerade nichts Neues. <button type="button" className="text-knopf" onClick={leeren}>Alle anzeigen</button></p>
}

function Einschalten({ d, neu }) {
  const [laeuft, los] = useAktion()
  return (
    <div className="buehne einzeln">
      <Karte>
        <KartenTitel icon={TrendingUp}>Trends</KartenTitel>
        <div className="stapel">
          <p style={{ margin: 0 }}>Einmal am Tag liest das Tool diese öffentlichen Seiten und zeigt dir Neuheiten mit Bild, die zu euren PMs passen:</p>
          <div className="badges">{d.einstellungen.feeds.map((f) => <Badge key={f.url} icon={Newspaper}>{f.name}</Badge>)}<Badge icon={BadgeCheck}>Neu zertifizierte Smart-Home-Geräte (Matter)</Badge></div>
          <Hinweis>Es wird nur gelesen. Aus der Firma wird nichts gesendet, keine Daten und keine Mails.</Hinweis>
          {!d.zustaendigkeiten && <Hinweis art="warnung">Damit der richtige PM erkannt wird, braucht es die Liste «Hersteller pro PM». Du lädst sie unter <Link to="/einstellungen?bereich=pms">Einstellungen, PMs</Link>.</Hinweis>}
          <div><Knopf art="haupt" className="gross" icon={Power} laeuft={laeuft} onClick={async () => { if (await los(() => post('/trends/einstellungen', { an: true }))) neu() }}>Trends einschalten</Knopf></div>
        </div>
      </Karte>
    </div>
  )
}

export default function Trends() {
  const [d, neu, fehler] = useDaten(() => get('/trends'))
  const { einstellungen: { arbeit } } = useProfil()
  const [pmWahl, setPm] = useBleibt('trends-pm', '')
  const [f, setF] = useBleibt('trends-filter', { zeigen: 'neu', region: 'Alle', quelle: 'alle' })
  const [wahl, setWahl] = useBleibt('trend-gewaehlt', null)
  const [anzahl, setAnzahl] = useState(40)
  const [offen, setOffen] = useState('')                          // '', 'filter', 'mehr', 'themen', 'quellen'
  const [hilfe, setHilfe] = useState(false)
  const [fenster, setFenster] = useState(false)
  const [seit, setSeit] = useState(null)                          // letzter Besuch: Was danach kam, steht unter «Neu»
  const [params, setParams] = useSearchParams()
  const [laeuft, los] = useAktion()
  const filterKnopf = useRef(null), mehrKnopf = useRef(null), liste = useRef(null)
  const eng = usePlatz() === 'eng', e = d?.einstellungen
  useNachruecken(liste)

  useEffect(() => { document.title = 'Trends – Arbeits-Assistent' }, [])
  useEffect(() => {                                               // gesehen: Die Zahl oben zählt ab jetzt neu
    if (!e?.an || seit !== null) return
    setSeit(d.gesehen)
    post('/trends/gesehen').then(() => window.dispatchEvent(new Event('trends-gesehen'))).catch(() => {})
  }, [e?.an, seit, d])
  const takt = d?.laeuft ? 2000 : d?.bilder_offen ? 3000 : 0      // solange Meldungen oder Bilder dazukommen
  useEffect(() => {
    if (!takt) return undefined
    const t = setInterval(neu, takt)
    return () => clearInterval(t)
  }, [takt, neu])
  useEffect(() => setAnzahl(40), [f, pmWahl])

  const eigene = useMemo(() => (d ? arbeit.pms.filter((x) => d.pms.includes(x)) : []), [arbeit.pms, d])
  const pm = !d || d.pms.includes(pmWahl) || pmWahl === ALLE ? pmWahl || (eigene.length ? MEINE : ALLE) : eigene.length ? MEINE : ALLE
  const passt = (x, y) => (y.region === 'Alle' || x.region === y.region) && (y.quelle === 'alle' || x.quelle === y.quelle)
    && (y.zeigen === 'andere' ? x.status === 'neu' && !x.pm : (y.pm === ALLE || (y.pm === MEINE ? eigene.includes(x.pm) : x.pm === y.pm)) && (y.zeigen === 'neu' ? x.status === 'neu' && x.pm : x.status === y.zeigen))
  const da = d ? d.eintraege.filter((x) => passt(x, { ...f, pm })) : []
  const zaehlen = (y) => d.eintraege.filter((x) => passt(x, { ...f, pm, ...y })).length
  const istNeu = (x) => f.zeigen === 'neu' && seit && (x.gefunden || '') > seit
  const folge = [...da.filter(istNeu), ...da.filter((x) => !istNeu(x))], sichtbar = folge.slice(0, anzahl), neue = sichtbar.filter(istNeu)
  const gewaehlt = folge.find((x) => x.id === wahl) || (fenster && d?.eintraege.find((x) => x.id === wahl)) || folge[0] || null
  const waehlen = (id, klick) => { setWahl(id); if (klick && eng) setFenster(true) }
  const weiter = () => { const i = folge.indexOf(gewaehlt), x = folge[i + 1] || folge[i - 1]; setWahl(x?.id ?? null); setFenster(false) }

  useEffect(() => {                                               // von der Startseite: eine bestimmte Meldung
    const id = params.get('auf'), x = d?.eintraege.find((y) => y.id === id)
    if (!d || !id) return
    if (x) {
      setWahl(id); setFenster(eng); setF({ zeigen: x.status === 'neu' ? (x.pm ? 'neu' : 'andere') : x.status, region: 'Alle', quelle: 'alle' }); setPm('')
      setTimeout(() => document.querySelector('.seitenliste .lz.an')?.scrollIntoView({ block: 'center' }), 60)
    }
    setParams({}, { replace: true })
  }, [d, params]) // eslint-disable-line react-hooks/exhaustive-deps

  if (!d) return <div className="inhalt-breite"><Zustand fehler={fehler} neu={neu} /></div>
  if (!e.an) return <Einschalten d={d} neu={neu} />
  const probleme = Object.entries(d.fehler || {})
  const leeren = () => { setF({ zeigen: 'neu', region: 'Alle', quelle: 'alle' }); setPm(ALLE) }
  const aktiv = [f.zeigen !== 'neu' && [ZEIGEN[f.zeigen], { zeigen: 'neu' }], f.region !== 'Alle' && [f.region, { region: 'Alle' }], f.quelle !== 'alle' && [f.quelle === 'news' ? 'Fachseiten' : 'Neue Geräte', { quelle: 'alle' }]].filter(Boolean).map(([name, x]) => [name, () => setF({ ...f, ...x })])
  const gruppen = [[neue.length < sichtbar.length ? 'Neu seit deinem letzten Besuch' : 'Neu', neue], [neue.length ? 'Schon gesehen' : ZEIGEN[f.zeigen], sichtbar.filter((x) => !istNeu(x))]].filter(([, l]) => l.length)
  const detail = gewaehlt && <Meldung key={gewaehlt.id} x={gewaehlt} d={d} neu={neu} weg={weiter} />
  const gruppe = (feld, titel, optionen) => <><h3>{titel}</h3><Pillen name={titel} mehrfach={false} optionen={optionen.map(([k, name]) => [k, mitZahl(name, zaehlen({ [feld]: k }))])} gewaehlt={f[feld]} onChange={(k) => setF({ ...f, [feld]: k })} /></>
  return (
    <div className="buehne zwei">
      <section className="links" aria-label="Neuheiten">
        <header className="seitenkopf">
          <h1>Trends</h1>
          <div className="zeile">
            <Knopf icon={RefreshCw} laeuft={d.laeuft || laeuft} title={d.letzte ? `Stand ${zeitText(d.letzte)}. Aktualisiert sich täglich ab ${e.uhrzeit} Uhr von selbst.` : 'Fachseiten jetzt lesen'} onClick={async () => { await los(() => post('/trends/aktualisieren')); setTimeout(neu, 600) }}>Aktualisieren</Knopf>
            <button type="button" ref={mehrKnopf} className="still nur-icon" aria-haspopup="menu" aria-expanded={offen === 'mehr'} title="Themen, Quellen" aria-label="Mehr" onClick={() => setOffen(offen === 'mehr' ? '' : 'mehr')}><MoreHorizontal size={22} aria-hidden="true" /></button>
          </div>
          <p role="status">{d.laeuft ? d.stand_text || 'Wird aktualisiert …' : d.bilder_offen > 3 ? 'Die Bilder aus den Artikeln kommen gerade dazu.' : 'Neue Produkte zu den Themen, die deine PMs betreuen.'}</p>
        </header>
        {hilfe && <Hilfe name="trends" zu={() => setHilfe(false)} />}
        <PmFilter pms={d.pms} farben={d.pm_farben} eigene={eigene.length > 0} pm={pm} setPm={setPm} aktiv={aktiv} filter={{ ref: filterKnopf, offen: offen === 'filter', onClick: () => setOffen(offen === 'filter' ? '' : 'filter') }} />
        <div className="seitenliste" ref={liste} onKeyDown={pfeilTasten(liste, waehlen)}>
          {!d.zustaendigkeiten && <Hinweis art="warnung" titel="Es fehlt die Liste «Hersteller pro PM».">Ohne sie weiss ich nicht, wer welche Themen betreut. <Link to="/einstellungen?bereich=pms">Liste laden</Link></Hinweis>}
          {d.unbekannte_kuerzel.length > 0 && <Hinweis art="warnung" titel={`Zu wem gehört ${d.unbekannte_kuerzel.slice(0, 5).join(', ')}?`}>Dieses Kürzel aus deiner Liste kenne ich noch nicht. <Link to="/einstellungen?bereich=pms">Zuordnen</Link></Hinweis>}
          {probleme.length > 0 && <Hinweis art="warnung" titel={probleme.length === 1 ? 'Eine Quelle war nicht erreichbar.' : `${probleme.length} Quellen waren nicht erreichbar.`}>{probleme.map(([q, t]) => `${q}: ${t}`).join(' ')}</Hinweis>}
          {gruppen.map(([name, l]) => <section key={name} aria-label={name}><h2>{name}<span>{l.length}</span></h2><ul>{l.map((x) => <Zeile key={x.id} x={x} d={d} an={!eng && x.id === gewaehlt?.id} waehlen={waehlen} />)}</ul></section>)}
          {!folge.length && <Leer d={d} zeigen={f.zeigen} andere={d.eintraege.filter((x) => x.status === 'neu' && !x.pm).length} setZeigen={(zeigen) => setF({ ...f, zeigen })} leeren={leeren} />}
          {folge.length > anzahl && <div style={{ padding: '.6rem 0' }}><Knopf onClick={() => setAnzahl(anzahl + 60)}>Mehr zeigen ({folge.length - anzahl})</Knopf></div>}
          <Aufwind themen={d.themen} />
        </div>
      </section>
      <section className="rechts" aria-label="Meldung">{detail || <div className="detail-leer"><div><TrendingUp size={34} aria-hidden="true" /><p>Hier steht, was es Neues gibt.</p></div></div>}</section>
      {eng && fenster && gewaehlt && <Fenster titel="Neuheit" zu={() => setFenster(false)}>{detail}</Fenster>}
      {offen === 'filter' && (
        <Aufklapp an={filterKnopf} zu={() => setOffen('')} breite={25} seite="links" name="Filter" klasse="filter-fenster">
          {gruppe('zeigen', 'Zeigen', Object.entries(ZEIGEN))}
          {gruppe('region', 'Region', [['Alle', 'Überall'], ['Schweiz', 'Schweiz'], ['Europa', 'Europa'], ['Welt', 'Welt']])}
          {gruppe('quelle', 'Quelle', [['alle', 'Alle'], ['news', 'Fachseiten'], ['matter', 'Neue Geräte (Matter)']])}
        </Aufklapp>
      )}
      {offen === 'mehr' && (
        <Aufklapp an={mehrKnopf} zu={() => setOffen('')} breite={21} name="Mehr" menue>
          <button type="button" role="menuitem" onClick={() => setOffen('themen')}><Users size={20} aria-hidden="true" /><span>Wer bekommt welches Thema?<small>{n(d.themen_pm.length, 'Thema', 'Themen')}</small></span></button>
          <button type="button" role="menuitem" onClick={() => setOffen('quellen')}><Rss size={20} aria-hidden="true" /><span>Quellen und Einstellungen<small>{n(e.feeds.filter((x) => x.an !== false).length, 'Fachseite', 'Fachseiten')}</small></span></button>
          <hr />
          <button type="button" role="menuitem" onClick={() => { setOffen(''); setHilfe(true) }}><CircleHelp size={20} aria-hidden="true" /><span>So geht’s</span></button>
        </Aufklapp>
      )}
      {offen === 'themen' && <ThemenPms d={d} neu={neu} zu={() => setOffen('')} />}
      {offen === 'quellen' && <Quellen e={e} neu={neu} zu={() => setOffen('')} />}
    </div>
  )
}
