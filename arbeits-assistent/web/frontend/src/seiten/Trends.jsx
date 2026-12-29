// Trend-Radar: neue Produkte, Themen im Aufwind und neue Matter-Geräte – dem richtigen PM zugeordnet
import { useEffect, useMemo, useState } from 'react'
import { BadgeCheck, Bookmark, Building2, CircleHelp, EyeOff, ExternalLink, Newspaper, Plus, Power, RefreshCw, RotateCcw, Rss, Save, TrendingUp, Trash2, Undo2, Users } from 'lucide-react'
import { Link } from 'react-router-dom'
import { get, post } from '../api'
import { Auswahl, Badge, Feld, Haken, Hinweis, Karte, KartenTitel, Klapp, Knopf, Kopf, Leer, Reiter, Schalter, Zustand, useAktion, useDaten, useMeldung } from '../ui'
import { geaendertMelden } from '../Aufgabe'
import { PmZeichen } from '../teile'
import { kurzDatum, n, zeitText } from '../texte'
import { useThema } from '../anzeige'

function TrendKarte({ x, d, neu }) {
  const [laeuft, los] = useAktion()
  const melden = useMeldung()
  const status = async (s, text) => { await los(() => post(`/trends/${x.id}/status`, { status: s }), text, s === 'verworfen' ? { text: 'Rückgängig', los: () => status('neu') } : undefined); neu() }
  // Anderer PM: zuerst nur diese Meldung, auf Wunsch gleich das ganze Thema
  const pmAendern = async (pm) => {
    const r = await los(() => post(`/trends/${x.id}/pm`, { pm }))
    if (!r) return
    melden(pm ? `Zu ${pm} verschoben.` : 'Keinem PM zugeordnet.', 'ok', x.thema ? { text: `Immer so für «${x.thema}»`, icon: null, los: async () => { if (await los(() => post('/trends/thema', { thema: x.thema, pm: pm || '-' }), `«${x.thema}» gehört jetzt ${pm ? `zu ${pm}` : 'niemandem'}`)) neu() } } : undefined)
    neu()
  }
  return (
    <Karte als="article">
      <div className="badges">
        {x.thema && <Badge farbe="akzent" icon={TrendingUp}>{x.thema}</Badge>}
        {x.quelle === 'matter' ? <Badge farbe="violett" icon={BadgeCheck}>Neu zertifiziert{x.geraet ? `: ${x.geraet}` : ''}</Badge> : <Badge icon={Newspaper}>{x.feed}</Badge>}
        <span className="sehr-leise">{kurzDatum(x.datum, { tag: false })}</span>
        {x.bei_uns ? <Badge farbe="gruen" icon={Building2}>{x.hersteller ? `${x.hersteller}: führen wir` : 'Hersteller führen wir'}</Badge> : x.hersteller && <Badge farbe="gelb" icon={Building2}>{x.hersteller}: neuer Hersteller</Badge>}
        {x.status === 'vorgemerkt' && <Badge farbe="blau" icon={Bookmark}>Vorgemerkt</Badge>}
      </div>
      <h3 className="trend-titel">{x.link ? <a href={x.link} target="_blank" rel="noreferrer" title="Artikel im Browser lesen">{x.titel}<ExternalLink size={16} aria-hidden="true" /></a> : x.titel}</h3>
      {x.kurz && <p className="leise" style={{ margin: '.35rem 0 0' }}>{x.kurz}{x.ki ? <span className="sehr-leise"> (Zusammenfassung der KI)</span> : ''}</p>}
      <div className="mail-fuss" style={{ marginTop: '.8rem' }}>
        <div className="trend-pm">
          <PmZeichen name={x.pm} farbe={d.pm_farben[x.pm]} />
          <Auswahl className="klein" wert={x.pm || ''} leer="Kein PM" optionen={d.pms} onChange={pmAendern} aria-label="Zuständiger PM" />
          <span className="sehr-leise">{x.grund ? `Warum: ${x.grund}` : 'In deiner Liste betreut niemand dieses Thema'}{x.auch?.length > 0 && `, teils auch ${x.auch.join(' und ')}`}</span>
        </div>
        <div className="zeile">
          {x.status !== 'vorgemerkt' && (
            <Knopf className="klein" icon={Bookmark} laeuft={laeuft} disabled={!x.pm} title={!x.pm ? 'Zuerst links einen PM wählen' : 'Legt beim PM die Aufgabe «Trend prüfen» an'} onClick={async () => {
              const r = await los(() => post(`/trends/${x.id}/vormerken`, { pm: x.pm }))
              if (r) { melden(`Für ${r.pm || x.pm} vorgemerkt. Steht jetzt in «Was steht an».`); geaendertMelden(); neu() }
            }}>Vormerken</Knopf>
          )}
          {x.status === 'verworfen' ? <Knopf className="klein" icon={Undo2} onClick={() => status('neu', 'Wieder da')}>Wieder zeigen</Knopf>
            : x.status !== 'vorgemerkt' && <Knopf className="klein" art="leise" icon={EyeOff} title="Nicht interessant" onClick={() => status('verworfen', 'Ausgeblendet')}>Ausblenden</Knopf>}
        </div>
      </div>
    </Karte>
  )
}

// Welcher PM bekommt welches Thema? Automatisch aus der Zuständigkeitsliste, von Hand änderbar
function ThemenPms({ d, neu }) {
  const [laeuft, los] = useAktion()
  const setzen = async (t, pm) => { if (await los(() => post('/trends/thema', { thema: t.thema, pm }), pm === '-' ? `«${t.thema}» gehört niemandem` : pm ? `«${t.thema}» gehört zu ${pm}` : `«${t.thema}» wieder nach deiner Liste`)) neu() }
  return (
    <Karte>
      <KartenTitel icon={Users} unter={d.zustaendigkeiten ? 'Aus den Kategorien deiner Zuständigkeitsliste. Stimmt etwas nicht, ändere es hier.' : 'Mit der Zuständigkeitsliste geschieht das von selbst.'}>Wer bekommt welches Thema?</KartenTitel>
      <div className="themen-pms" aria-busy={laeuft || undefined}>
        {d.themen_pm.map((t) => (
          <div key={t.thema}>
            <span><b>{t.thema}</b>{(t.auch.length > 0 || (t.wie && t.wie !== 'liste')) && !t.wahl && <small>{t.wie !== 'liste' ? t.wie : `teils auch ${t.auch.join(', ')}`}</small>}</span>
            <Auswahl className="klein" wert={t.wahl} aria-label={`PM für ${t.thema}`} optionen={[['', t.automatisch ? `${t.automatisch}` : 'niemand in der Liste'], ...d.pms.filter((p) => p !== t.automatisch).map((p) => [p, `${p} (geändert)`]), ...(t.automatisch ? [['-', 'niemand (geändert)']] : [])]} onChange={(pm) => setzen(t, pm)} />
          </div>
        ))}
      </div>
    </Karte>
  )
}

function Quellen({ e, neu }) {
  const [feeds, setFeeds] = useState(e.feeds)
  const [worte, setWorte] = useState((e.ausblenden || []).join(', '))
  const [laeuft, los] = useAktion()
  useEffect(() => setFeeds(e.feeds), [e.feeds])
  useEffect(() => setWorte((e.ausblenden || []).join(', ')), [e.ausblenden])
  const setzen = async (aenderung, text) => { if (await los(() => post('/trends/einstellungen', aenderung), text)) neu() }
  const setze = (i, x) => setFeeds(feeds.map((y, j) => (j === i ? { ...y, ...x } : y)))
  return (
    <Klapp titel="Quellen und Einstellungen" unter="Welche Seiten gelesen werden" icon={Rss}>
      <div className="stapel">
        <div className="spalte" style={{ gap: '.2rem' }}>
          <Schalter an={e.matter} onChange={(v) => setzen({ matter: v })}>Neu zertifizierte Smart-Home-Geräte (Matter) anzeigen</Schalter>
          <Schalter an={e.ki} onChange={(v) => setzen({ ki: v })}>Meldungen von der KI kurz auf Deutsch zusammenfassen</Schalter>
        </div>
        {e.matter && <Schalter an={e.unbekannte} onChange={(unbekannte) => setzen({ unbekannte })}>Auch neue Geräte von Herstellern zeigen, die weder in deiner Liste stehen noch bekannt sind</Schalter>}
        <Feld titel="Meldungen ausblenden, wenn im Titel steht" hilfe="Mit Komma trennen. Staubsauger, Fernseher, Handys und Ähnliches fallen schon von selbst weg.">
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
          <Knopf art="haupt" icon={Save} laeuft={laeuft} onClick={() => setzen({ feeds }, 'Quellen gespeichert')}>Speichern</Knopf>
          <Knopf art="leise" icon={RotateCcw} onClick={async () => { if (await los(() => post('/trends/standard_feeds'), 'Standard-Quellen wiederhergestellt')) neu() }}>Standard-Quellen</Knopf>
        </div>
        <p className="sehr-leise" style={{ margin: 0 }}>Viele Fachseiten und Hersteller haben einen RSS-Feed, oft unter …/feed oder …/rss.xml.</p>
        <div><Knopf art="gefahr" icon={Power} onClick={() => setzen({ an: false }, 'Trend-Radar ausgeschaltet')}>Trend-Radar ausschalten</Knopf></div>
      </div>
    </Klapp>
  )
}

// Warum die Liste gerade leer ist, und was hilft
function KeineMeldung({ d, ansicht, andere, zeigen }) {
  if (!d.eintraege.length) return <Karte><Leer icon={TrendingUp} titel="Noch nichts da">Klick oben auf «Aktualisieren», dann liest der Assistent die Fachseiten.</Leer></Karte>
  if (ansicht === 'andere') return <Karte><Leer icon={TrendingUp} titel="Alles zugeordnet">Zu jeder Meldung gibt es einen PM.</Leer></Karte>
  if (ansicht === 'vorgemerkt') return <Karte><Leer icon={Bookmark} titel="Noch nichts vorgemerkt">Klick bei einer Meldung auf «Vormerken», dann wird daraus eine Aufgabe für den PM.</Leer></Karte>
  if (ansicht === 'verworfen') return <Karte><Leer icon={EyeOff} titel="Nichts ausgeblendet">Ausgeblendete Meldungen findest du hier wieder.</Leer></Karte>
  if (ansicht === 'neu' && !d.zustaendigkeiten && andere > 0) {
    return <Karte><Leer icon={TrendingUp} titel="Noch keinem PM zugeordnet">Dafür brauche ich deine Zuständigkeitsliste. Bis dahin stehen alle Meldungen unter «Andere Themen».
      <span style={{ display: 'block', marginTop: '1rem' }}><Knopf onClick={zeigen}>Andere Themen ansehen ({andere})</Knopf></span></Leer></Karte>
  }
  return <Karte><Leer icon={TrendingUp} titel="Nichts mit dieser Auswahl">Wähle oben einen anderen PM oder eine andere Quelle.</Leer></Karte>
}

export default function Trends() {
  const { farbe } = useThema()
  const [d, neu, fehler] = useDaten(() => get('/trends'))
  const [region, setRegion] = useState('Alle')
  const [pm, setPm] = useState('Alle')
  const [quelle, setQuelle] = useState('alle')
  const [ansicht, setAnsicht] = useState('neu')
  const [anzahl, setAnzahl] = useState(30)
  const [laeuft, los] = useAktion()
  useEffect(() => setAnzahl(30), [region, pm, quelle, ansicht])

  useEffect(() => {
    if (!d?.laeuft) return undefined
    const t = setInterval(neu, 2000)
    return () => clearInterval(t)
  }, [d?.laeuft, neu])

  const passt = (x, a) => (region === 'Alle' || x.region === region) && (a === 'andere' || pm === 'Alle' || x.pm === pm) && (quelle === 'alle' || x.quelle === quelle)
    && (a === 'andere' ? x.status === 'neu' && !x.pm : a === 'neu' ? x.status === 'neu' && x.pm : x.status === a)
  const gefiltert = useMemo(() => (d ? d.eintraege.filter((x) => passt(x, ansicht)) : []), [d, region, pm, quelle, ansicht]) // eslint-disable-line react-hooks/exhaustive-deps
  const e = d?.einstellungen
  const kopf = (
    <Kopf titel="Trend-Radar" icon={TrendingUp} farbe={farbe('trends')} hilfe="trends" text="Neue Produkte zu den Themen, die deine PMs betreuen.">
      {e?.an && <Knopf art="haupt" icon={RefreshCw} laeuft={d.laeuft || laeuft} onClick={async () => { await los(() => post('/trends/aktualisieren')); setTimeout(neu, 600) }}>Aktualisieren</Knopf>}
    </Kopf>
  )
  if (!d) return <>{kopf}<Zustand fehler={fehler} neu={neu} /></>

  if (!e.an) {
    return (
      <div>{kopf}
        <Karte>
          <KartenTitel>So funktioniert der Trend-Radar</KartenTitel>
          <div className="stapel">
            <p style={{ margin: 0 }}>Einmal am Tag liest das Tool diese öffentlichen Seiten und zeigt dir Neuheiten, die zu euren PMs passen:</p>
            <div className="badges">{e.feeds.map((f) => <Badge key={f.url} icon={Newspaper}>{f.name}</Badge>)}<Badge icon={BadgeCheck}>Neu zertifizierte Smart-Home-Geräte (Matter)</Badge></div>
            <Hinweis>Es wird nur gelesen. Aus der Firma wird nichts gesendet, keine Daten und keine Mails.</Hinweis>
            {!d.zustaendigkeiten && <Hinweis art="warnung">Damit der richtige PM erkannt wird, braucht es die Liste «Hersteller pro PM». Du findest sie unter <Link to="/einstellungen?bereich=pms">Einstellungen › PMs</Link>.</Hinweis>}
            <div><Knopf art="haupt" className="gross" icon={Power} laeuft={laeuft} onClick={async () => { if (await los(() => post('/trends/einstellungen', { an: true }))) neu() }}>Trend-Radar einschalten</Knopf></div>
          </div>
        </Karte>
      </div>
    )
  }

  const maxThema = Math.max(1, ...d.themen.map((t) => t.jetzt))
  const zahl = (a) => d.eintraege.filter((x) => passt(x, a)).length
  const probleme = Object.entries(d.fehler || {})
  return (
    <div>
      {kopf}
      <div className="stapel">
        <p className="leise" style={{ margin: '-.5rem 0 0' }} role="status">{d.laeuft ? (d.stand_text || 'Wird aktualisiert …') : d.letzte ? `Stand ${zeitText(d.letzte)}. Aktualisiert sich täglich ab ${e.uhrzeit} Uhr von selbst.` : 'Noch nie aktualisiert.'}</p>
        {probleme.length > 0 && <Hinweis art="warnung" titel={probleme.length === 1 ? 'Eine Quelle war nicht erreichbar.' : `${probleme.length} Quellen waren nicht erreichbar.`}>{probleme.map(([q, f]) => `${q}: ${f}`).join(' ')}</Hinweis>}
        {!d.zustaendigkeiten && <Hinweis art="warnung" titel="Es fehlt die Liste «Hersteller pro PM».">Ohne sie weiss ich nicht, wer welche Themen betreut. Lade sie als Excel oder PDF unter <Link to="/einstellungen?bereich=pms">Einstellungen › PMs</Link>.</Hinweis>}
        {d.unbekannte_kuerzel.length > 0 && <Hinweis art="warnung" titel={`Zu wem gehört ${d.unbekannte_kuerzel.slice(0, 5).join(', ')}?`}>Diese Kürzel aus deiner Liste kenne ich noch nicht, darum fehlt bei manchen Meldungen der PM. <Link to="/einstellungen?bereich=pms">Jetzt zuordnen</Link></Hinweis>}
        <Karte style={{ paddingBottom: '.9rem' }}>
          <Reiter name="Ansicht" aktiv={ansicht} onChange={setAnsicht} reiter={[['neu', 'Für deine PMs', TrendingUp, zahl('neu')], ['vorgemerkt', 'Vorgemerkt', Bookmark, zahl('vorgemerkt')], ['andere', 'Andere Themen', CircleHelp, zahl('andere')], ['verworfen', 'Ausgeblendet', EyeOff, zahl('verworfen')]]} />
          {ansicht === 'andere' && <p className="leise" style={{ margin: '0 0 .9rem' }}>Zu diesen Themen steht in deiner Liste kein PM. Wähle bei einer Meldung einen PM, dann kannst du das ganze Thema zuordnen.</p>}
          <div className="raster raster-filter">
            <Feld titel="PM"><Auswahl wert={pm} optionen={[['Alle', 'Alle PMs'], ...d.pms.map((p) => [p, `${p}${d.pro_pm[p] ? ` (${d.pro_pm[p]})` : ''}`])]} onChange={setPm} disabled={ansicht === 'andere'} /></Feld>
            <Feld titel="Region"><Auswahl wert={region} optionen={[['Alle', 'Überall'], 'Schweiz', 'Europa', 'Welt']} onChange={setRegion} /></Feld>
            <Feld titel="Quelle"><Auswahl wert={quelle} optionen={[['alle', 'Alle Quellen'], ['news', 'Fachseiten'], ['matter', 'Neue Geräte (Matter)']]} onChange={setQuelle} /></Feld>
          </div>
        </Karte>
        <div className="raster raster-32">
          <div className="stapel">
            {!gefiltert.length && <KeineMeldung d={d} ansicht={ansicht} andere={zahl('andere')} zeigen={() => setAnsicht('andere')} />}
            {gefiltert.slice(0, anzahl).map((x) => <TrendKarte key={x.id} x={x} d={d} neu={neu} />)}
            {gefiltert.length > anzahl && <div><Knopf onClick={() => setAnzahl(anzahl + 60)}>Mehr zeigen ({gefiltert.length - anzahl})</Knopf></div>}
          </div>
          <div className="stapel">
            <Karte>
              <KartenTitel icon={TrendingUp} unter="Meldungen der letzten 30 Tage, verglichen mit den 30 Tagen davor">Themen im Aufwind</KartenTitel>
              {!d.themen.length && <p className="leise" style={{ margin: 0 }}>Dafür gibt es noch zu wenig Meldungen.</p>}
              <div className="spalte">
                {d.themen.slice(0, 8).map((t) => (
                  <div key={t.thema}>
                    <div className="zeile-zwischen" style={{ flexWrap: 'nowrap' }}><span className="fett">{t.thema}</span><span className="leise" style={{ whiteSpace: 'nowrap' }}>{n(t.jetzt, 'Meldung', 'Meldungen')}{t.prozent === null ? ', neu' : t.prozent ? `, ${t.prozent > 0 ? '+' : ''}${t.prozent} %` : ''}</span></div>
                    <div className="balken" style={{ marginTop: '.3rem' }} aria-hidden="true"><i style={{ width: `${(t.jetzt / maxThema) * 100}%` }} /></div>
                  </div>
                ))}
              </div>
            </Karte>
            <ThemenPms d={d} neu={neu} />
          </div>
        </div>
        <Quellen e={e} neu={neu} />
      </div>
    </div>
  )
}
