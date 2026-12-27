// Trend-Radar: neue Produkte, Themen im Aufwind und neue Matter-Geräte – dem richtigen PM zugeordnet
import { useEffect, useMemo, useState } from 'react'
import { BadgeCheck, Bookmark, Building2, EyeOff, ExternalLink, Newspaper, Plus, Power, RefreshCw, RotateCcw, Rss, Save, TrendingUp, Trash2, Undo2 } from 'lucide-react'
import { Link } from 'react-router-dom'
import { get, post } from '../api'
import { Auswahl, Badge, Feld, Haken, Hinweis, Karte, KartenTitel, Klapp, Knopf, Kopf, Leer, Reiter, Schalter, Zustand, useAktion, useDaten, useMeldung } from '../ui'
import { geaendertMelden } from '../Aufgabe'
import { OHNE_PM, PmName, PmZeichen } from '../teile'
import { kurzDatum, n, zeitText } from '../texte'
import { useThema } from '../anzeige'

function TrendKarte({ x, d, neu }) {
  const [pm, setPm] = useState(x.pm || '')
  const [laeuft, los] = useAktion()
  const melden = useMeldung()
  const status = async (s, text) => { await los(() => post(`/trends/${x.id}/status`, { status: s }), text, s === 'verworfen' ? { text: 'Rückgängig', los: () => status('neu') } : undefined); neu() }
  return (
    <Karte als="article">
      <div className="badges">
        {x.thema && <Badge farbe="akzent" icon={TrendingUp}>{x.thema}</Badge>}
        {x.quelle === 'matter' ? <Badge farbe="violett" icon={BadgeCheck}>Neu zertifiziert{x.geraet ? `: ${x.geraet}` : ''}</Badge> : <Badge icon={Newspaper}>{x.feed}</Badge>}
        {x.hersteller && (x.bei_uns ? <Badge farbe="gruen" icon={Building2}>Hersteller schon bei uns</Badge> : <Badge farbe="gelb" icon={Building2}>Neuer Hersteller</Badge>)}
        {x.status === 'vorgemerkt' && <Badge farbe="blau" icon={Bookmark}>Vorgemerkt</Badge>}
      </div>
      <h3 className="trend-titel">{x.link ? <a href={x.link} target="_blank" rel="noreferrer" title="Artikel im Browser lesen">{x.titel}<ExternalLink size={16} aria-hidden="true" /></a> : x.titel}</h3>
      {x.kurz && <p className="leise" style={{ margin: '.35rem 0 0' }}>{x.kurz}{x.ki ? <span className="sehr-leise"> (Zusammenfassung der KI)</span> : ''}</p>}
      <div className="mail-fuss" style={{ marginTop: '.7rem' }}>
        <div className="a-meta">{x.pm && <PmName name={x.pm} farbe={d.pm_farben[x.pm]} />}<span>{kurzDatum(x.datum, { tag: false })}</span>{x.hersteller && <span>{x.hersteller}</span>}<span>{x.region}</span></div>
        <div className="zeile">
          {x.status !== 'vorgemerkt' && (
            <>
              {!x.pm && d.pms.length > 0 && <Auswahl className="klein" style={{ width: '11rem' }} wert={pm} leer="PM wählen …" optionen={d.pms} onChange={setPm} aria-label="PM wählen" />}
              <Knopf className="klein" icon={Bookmark} laeuft={laeuft} disabled={!pm && !x.pm} title={!pm && !x.pm ? 'Zuerst links einen PM wählen' : 'Legt beim PM die Aufgabe «Trend prüfen» an'} onClick={async () => {
                const r = await los(() => post(`/trends/${x.id}/vormerken`, { pm: pm || x.pm }))
                if (r) { melden(`Für ${r.pm || pm} vorgemerkt. Steht jetzt in «Was steht an».`); geaendertMelden(); neu() }
              }}>Vormerken</Knopf>
            </>
          )}
          {x.status === 'verworfen' ? <Knopf className="klein" icon={Undo2} onClick={() => status('neu', 'Wieder da')}>Wieder zeigen</Knopf>
            : x.status !== 'vorgemerkt' && <Knopf className="klein" art="leise" icon={EyeOff} title="Nicht interessant" onClick={() => status('verworfen', 'Ausgeblendet')}>Ausblenden</Knopf>}
        </div>
      </div>
    </Karte>
  )
}

function Quellen({ e, neu }) {
  const [feeds, setFeeds] = useState(e.feeds)
  const [laeuft, los] = useAktion()
  useEffect(() => setFeeds(e.feeds), [e.feeds])
  const setzen = async (aenderung, text) => { if (await los(() => post('/trends/einstellungen', aenderung), text)) neu() }
  const setze = (i, x) => setFeeds(feeds.map((y, j) => (j === i ? { ...y, ...x } : y)))
  return (
    <Klapp titel="Quellen und Einstellungen" unter="Welche Seiten gelesen werden" icon={Rss}>
      <div className="stapel">
        <div className="spalte" style={{ gap: '.2rem' }}>
          <Schalter an={e.matter} onChange={(v) => setzen({ matter: v })}>Neu zertifizierte Smart-Home-Geräte (Matter) anzeigen</Schalter>
          <Schalter an={e.ki} onChange={(v) => setzen({ ki: v })}>Meldungen von der KI kurz auf Deutsch zusammenfassen</Schalter>
        </div>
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

export default function Trends() {
  const { farbe } = useThema()
  const [d, neu, fehler] = useDaten(() => get('/trends'))
  const [region, setRegion] = useState('Alle')
  const [pm, setPm] = useState('Alle')
  const [quelle, setQuelle] = useState('alle')
  const [ansicht, setAnsicht] = useState('neu')
  const [laeuft, los] = useAktion()

  useEffect(() => {
    if (!d?.laeuft) return undefined
    const t = setInterval(neu, 2000)
    return () => clearInterval(t)
  }, [d?.laeuft, neu])

  const passt = (x) => (region === 'Alle' || x.region === region) && (pm === 'Alle' || (pm === OHNE_PM ? !x.pm : x.pm === pm)) && (quelle === 'alle' || x.quelle === quelle)
  const gefiltert = useMemo(() => (d ? d.eintraege.filter((x) => passt(x) && x.status === ansicht) : []), [d, region, pm, quelle, ansicht]) // eslint-disable-line react-hooks/exhaustive-deps
  const e = d?.einstellungen
  const kopf = (
    <Kopf titel="Trend-Radar" icon={TrendingUp} farbe={farbe('trends')} hilfe="trends" text="Was gerade läuft in Licht und Home Automation – gleich dem passenden PM zugeordnet.">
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
  const matter = d.eintraege.filter((x) => x.quelle === 'matter' && x.status !== 'verworfen').slice(0, 8)
  const zahl = (s) => d.eintraege.filter((x) => passt(x) && x.status === s).length
  const probleme = Object.entries(d.fehler || {})
  return (
    <div>
      {kopf}
      <div className="stapel">
        <p className="leise" style={{ margin: '-.5rem 0 0' }} role="status">{d.laeuft ? (d.stand_text || 'Wird aktualisiert …') : d.letzte ? `Stand ${zeitText(d.letzte)}. Aktualisiert sich täglich ab ${e.uhrzeit} Uhr von selbst.` : 'Noch nie aktualisiert.'}</p>
        {probleme.length > 0 && <Hinweis art="warnung" titel={probleme.length === 1 ? 'Eine Quelle war nicht erreichbar.' : `${probleme.length} Quellen waren nicht erreichbar.`}>{probleme.map(([q, f]) => `${q}: ${f}`).join(' ')}</Hinweis>}
        {!d.zustaendigkeiten && <Hinweis>Damit der richtige PM erkannt wird, hinterlege die Liste «Hersteller pro PM» unter <Link to="/einstellungen?bereich=pms">Einstellungen › PMs</Link>.</Hinweis>}
        <div className="raster raster-32">
          <div className="stapel">
            <Karte style={{ paddingBottom: '.9rem' }}>
              <Reiter name="Ansicht" aktiv={ansicht} onChange={setAnsicht} reiter={[['neu', 'Neu', TrendingUp, zahl('neu')], ['vorgemerkt', 'Vorgemerkt', Bookmark, zahl('vorgemerkt')], ['verworfen', 'Ausgeblendet', EyeOff, zahl('verworfen')]]} />
              <div className="raster raster-filter">
                <Feld titel="PM"><Auswahl wert={pm} optionen={[['Alle', 'Alle PMs'], ...d.pms.map((p) => [p, `${p}${d.pro_pm[p] ? ` (${d.pro_pm[p]})` : ''}`]), OHNE_PM]} onChange={setPm} /></Feld>
                <Feld titel="Region"><Auswahl wert={region} optionen={[['Alle', 'Überall'], 'Schweiz', 'Europa', 'Welt']} onChange={setRegion} /></Feld>
                <Feld titel="Quelle"><Auswahl wert={quelle} optionen={[['alle', 'Alle Quellen'], ['news', 'Fachseiten'], ['matter', 'Neue Geräte (Matter)']]} onChange={setQuelle} /></Feld>
              </div>
            </Karte>
            {!gefiltert.length && <Karte><Leer icon={TrendingUp} titel={d.eintraege.length ? 'Nichts mit dieser Auswahl' : 'Noch nichts da'}>{d.eintraege.length ? 'Wähle oben einen anderen PM oder eine andere Quelle.' : 'Klick oben auf «Aktualisieren», dann liest der Assistent die Fachseiten.'}</Leer></Karte>}
            {gefiltert.slice(0, 60).map((x) => <TrendKarte key={x.id} x={x} d={d} neu={neu} />)}
          </div>
          <div className="stapel">
            <Karte>
              <KartenTitel icon={TrendingUp} unter="Meldungen der letzten 30 Tage, verglichen mit den 30 Tagen davor">Themen im Aufwind</KartenTitel>
              {!d.themen.length && <p className="leise" style={{ margin: 0 }}>Dafür gibt es noch zu wenig Meldungen.</p>}
              <div className="spalte">
                {d.themen.slice(0, 8).map((t) => (
                  <div key={t.thema}>
                    <div className="zeile-zwischen"><span className="fett">{t.thema}</span><span className="leise">{n(t.jetzt, 'Meldung', 'Meldungen')}{t.prozent === null ? ', neu' : t.prozent ? `, ${t.prozent > 0 ? '+' : ''}${t.prozent} %` : ''}</span></div>
                    <div className="balken" style={{ marginTop: '.3rem' }} aria-hidden="true"><i style={{ width: `${(t.jetzt / maxThema) * 100}%` }} /></div>
                  </div>
                ))}
              </div>
            </Karte>
            {e.matter && (
              <Karte>
                <KartenTitel icon={BadgeCheck} farbe="var(--violett)" unter="Diese Geräte funktionieren herstellerübergreifend (Standard «Matter»)">Neu zertifiziert</KartenTitel>
                {!matter.length && <p className="leise" style={{ margin: 0 }}>Noch keine Geräte.</p>}
                {matter.map((x) => (
                  <div key={x.id} className="verlauf-eintrag zeile-zwischen" style={{ flexWrap: 'nowrap' }}>
                    <div><b>{x.hersteller && !x.titel.toLowerCase().startsWith(x.hersteller.split(' ')[0].toLowerCase()) ? `${x.hersteller} ` : ''}{x.titel}</b><div className="sehr-leise">{x.geraet}, {kurzDatum(x.datum, { tag: false })}</div></div>
                    {x.pm && <PmZeichen name={x.pm} farbe={d.pm_farben[x.pm]} />}
                  </div>
                ))}
              </Karte>
            )}
          </div>
        </div>
        <Quellen e={e} neu={neu} />
      </div>
    </div>
  )
}
