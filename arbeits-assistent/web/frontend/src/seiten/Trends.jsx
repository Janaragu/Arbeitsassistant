// Trend-Radar: neue Produkte, Themen im Aufwind und neue Matter-Geräte – dem richtigen PM zugeordnet
import { useEffect, useMemo, useState } from 'react'
import {
  BadgeCheck, Bookmark, Building2, Cpu, EyeOff, ExternalLink, Globe, Newspaper, Plus, Power, RefreshCw, RotateCcw,
  Rss, Save, Sparkles, TrendingUp, Trash2, Undo2,
} from 'lucide-react'
import { Link } from 'react-router-dom'
import { get, post } from '../api'
import {
  Auswahl, Badge, Feld, Hinweis, Karte, Kennzahlen, Klapp, Knopf, Kopf, Laedt, Leer, Schalter, Segmente,
  datumText, useAktion, useDaten, useMeldung,
} from '../ui'
import { useThema } from '../Layout'

function TrendKarte({ x, d, neu }) {
  const [pm, setPm] = useState(x.pm || '')
  const [laeuft, los] = useAktion()
  const melden = useMeldung()
  const farbe = d.pm_farben[x.pm] || 'var(--text3)'
  return (
    <Karte className="trend" style={{ opacity: x.status === 'verworfen' ? 0.55 : 1 }}>
      <div className="badges">
        {x.thema && <Badge farbe="akzent" icon={TrendingUp}>{x.thema}</Badge>}
        <Badge icon={Globe}>{x.region}</Badge>
        {x.quelle === 'matter' ? <Badge farbe="violett" icon={BadgeCheck}>Neu Matter-zertifiziert{x.geraet ? ` · ${x.geraet}` : ''}</Badge>
          : <Badge icon={Newspaper}>{x.feed}</Badge>}
        {x.hersteller && (x.bei_uns ? <Badge farbe="gruen" icon={Building2}>Hersteller schon bei uns</Badge>
          : <Badge farbe="gelb" icon={Building2}>Neuer Hersteller</Badge>)}
        {x.status === 'vorgemerkt' && <Badge farbe="blau" icon={Bookmark}>vorgemerkt</Badge>}
      </div>
      <div style={{ fontSize: 18, fontWeight: 750, marginTop: 10, lineHeight: 1.35 }}>{x.titel}</div>
      {x.kurz && <div className="leise" style={{ marginTop: 6 }}>{x.kurz}{x.ki ? <span className="sehr-leise"> · KI-Zusammenfassung</span> : ''}</div>}
      <div className="sehr-leise" style={{ marginTop: 8 }}>
        {x.hersteller ? `${x.hersteller} · ` : ''}{datumText(x.datum, false)}
        {x.pm && <> · passt zu <span style={{ color: farbe, fontWeight: 700 }}>{x.pm}</span></>}
      </div>
      <div className="zeile" style={{ marginTop: 12 }}>
        {x.link && <Knopf className="klein" icon={ExternalLink} onClick={() => window.open(x.link, '_blank', 'noopener')}>Öffnen</Knopf>}
        {x.status !== 'vorgemerkt' && (
          <>
            {!x.pm && d.pms.length > 0 && (
              <div style={{ minWidth: 170 }}><Auswahl wert={pm} leer="PM wählen …" optionen={d.pms} onChange={setPm} /></div>
            )}
            <Knopf art="haupt" className="klein" icon={Bookmark} laeuft={laeuft} disabled={!pm && !x.pm}
              title="Legt beim PM die Aufgabe «Trend prüfen: …» in «Was steht an» an"
              onClick={async () => {
                const r = await los(() => post(`/trends/${x.id}/vormerken`, { pm: pm || x.pm }))
                if (r) { melden(`Für ${r.pm || pm} vorgemerkt – steht jetzt in «Was steht an».`); neu() }
              }}>Für {x.pm || pm || 'PM'} vormerken</Knopf>
          </>
        )}
        {x.status === 'verworfen'
          ? <Knopf art="leise" className="klein" icon={Undo2} onClick={async () => { await los(() => post(`/trends/${x.id}/status`, { status: 'neu' })); neu() }}>Wieder zeigen</Knopf>
          : x.status !== 'vorgemerkt' && <Knopf art="leise" className="klein" icon={EyeOff} title="Nicht interessant"
            onClick={async () => { await los(() => post(`/trends/${x.id}/status`, { status: 'verworfen' })); neu() }}>Ausblenden</Knopf>}
      </div>
    </Karte>
  )
}

function Quellen({ e, neu }) {
  const [feeds, setFeeds] = useState(e.feeds)
  const [laeuft, los] = useAktion()
  useEffect(() => setFeeds(e.feeds), [e.feeds])
  const setzen = async (aenderung, text) => { if (await los(() => post('/trends/einstellungen', aenderung), text)) neu() }
  return (
    <Klapp titel="Quellen und Einstellungen" icon={Rss}>
      <div className="sehr-leise" style={{ marginBottom: 12 }}>Das Tool liest nur öffentliche Seiten. Es wird nichts gesendet – keine Firmendaten, keine Suchbegriffe.</div>
      <div className="spalte" style={{ gap: 10 }}>
        <Schalter an={e.matter} onChange={(v) => setzen({ matter: v })}>Matter-Datenbank (neu zertifizierte Smart-Home-Geräte)</Schalter>
        <Schalter an={e.ki} onChange={(v) => setzen({ ki: v })}>Meldungen mit der lokalen KI kurz auf Deutsch zusammenfassen</Schalter>
      </div>
      <div className="abschnitt" style={{ marginTop: 18 }}>Fach-News (RSS-Feeds)</div>
      {feeds.map((f, i) => (
        <div key={i} className="raster" style={{ gridTemplateColumns: 'auto 1.2fr 2.5fr 1fr auto', alignItems: 'center', marginBottom: 8, gap: 8 }}>
          <input type="checkbox" checked={f.an !== false} onChange={(x) => setFeeds(feeds.map((y, j) => (j === i ? { ...y, an: x.target.checked } : y)))}
            style={{ width: 18, height: 18, accentColor: 'var(--akzent)' }} aria-label="Quelle verwenden" />
          <input className="feld" value={f.name} placeholder="Name" onChange={(x) => setFeeds(feeds.map((y, j) => (j === i ? { ...y, name: x.target.value } : y)))} />
          <input className="feld" value={f.url} placeholder="https://…/feed" onChange={(x) => setFeeds(feeds.map((y, j) => (j === i ? { ...y, url: x.target.value } : y)))} />
          <Auswahl wert={f.region} optionen={['Schweiz', 'Europa', 'Welt']} onChange={(v) => setFeeds(feeds.map((y, j) => (j === i ? { ...y, region: v } : y)))} />
          <Knopf art="leise" className="klein rund" icon={Trash2} aria-label="Entfernen" onClick={() => setFeeds(feeds.filter((_, j) => j !== i))} />
        </div>
      ))}
      <div className="zeile" style={{ marginTop: 10 }}>
        <Knopf className="klein" icon={Plus} onClick={() => setFeeds([...feeds, { name: '', url: '', region: 'Schweiz', an: true }])}>Quelle hinzufügen</Knopf>
        <Knopf className="klein" art="haupt" icon={Save} laeuft={laeuft} onClick={() => setzen({ feeds }, 'Quellen gespeichert')}>Speichern</Knopf>
        <Knopf className="klein" art="leise" icon={RotateCcw} onClick={async () => { if (await los(() => post('/trends/standard_feeds'))) neu() }}>Standard-Quellen</Knopf>
      </div>
      <div className="sehr-leise" style={{ marginTop: 10 }}>Tipp: Viele Fachseiten und Hersteller haben einen RSS-Feed (oft …/feed oder …/rss.xml). Schweizer Quellen mit «Schweiz» markieren.</div>
      <div style={{ marginTop: 16 }}>
        <Knopf art="gefahr" className="klein" icon={Power} onClick={() => setzen({ an: false }, 'Trend-Radar ausgeschaltet')}>Trend-Radar ausschalten</Knopf>
      </div>
    </Klapp>
  )
}

export default function Trends() {
  const { farbe } = useThema()
  const [d, neu] = useDaten(() => get('/trends'))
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

  const gefiltert = useMemo(() => (d ? d.eintraege.filter((x) => (region === 'Alle' || x.region === region)
    && (pm === 'Alle' || (pm === 'Ohne PM' ? !x.pm : x.pm === pm)) && (quelle === 'alle' || x.quelle === quelle)
    && (ansicht === 'neu' ? x.status === 'neu' : x.status === ansicht)) : []), [d, region, pm, quelle, ansicht])

  if (!d) return <Laedt />
  const e = d.einstellungen
  const kopf = <Kopf titel="Trend-Radar" icon={TrendingUp} farbe={farbe('trends')} text="Was gerade läuft in Licht & Home Automation: neue Produkte, Themen im Aufwind und neu zertifizierte Matter-Geräte – dem richtigen PM zugeordnet." />

  if (!e.an) {
    return (
      <div>
        {kopf}
        <Karte>
          <div className="karte-titel"><Sparkles size={22} style={{ color: 'var(--akzent-text)' }} />So funktioniert der Trend-Radar</div>
          <div className="spalte" style={{ gap: 8, marginTop: 12 }}>
            <div>Einmal am Tag (und wenn du «Aktualisieren» drückst) liest das Tool öffentliche Quellen:</div>
            <ul style={{ margin: 0, paddingLeft: 22 }}>
              {e.feeds.map((f) => <li key={f.url}><b>{f.name}</b> <span className="sehr-leise">({f.region})</span></li>)}
              <li><b>Matter-Datenbank</b> <span className="sehr-leise">– neu zertifizierte Lampen, Schalter, Sensoren, Thermostate …</span></li>
            </ul>
            <div>Daraus macht es lokal auf deinem Laptop: Themen im Aufwind, neue Produkte und neue Hersteller – zugeordnet zum PM über deine Zuständigkeitsliste. Ein Klick legt beim PM die Aufgabe «Trend prüfen» an.</div>
            <Hinweis>Es werden nur öffentliche Seiten <b>gelesen</b>. Es wird nichts gesendet – keine Firmendaten, keine Mails. Die Quellen kannst du danach ändern oder ergänzen.</Hinweis>
            {!d.zustaendigkeiten && <Hinweis art="warnung">Für die Zuordnung zum PM fehlt noch die Zuständigkeitsliste – unter <Link to="/aufgaben">«Was steht an» › Zuständigkeiten</Link> hochladen.</Hinweis>}
          </div>
          <Knopf art="haupt" className="gross" icon={Power} style={{ marginTop: 16 }} laeuft={laeuft}
            onClick={async () => { if (await los(() => post('/trends/einstellungen', { an: true }))) neu() }}>Trend-Radar einschalten</Knopf>
        </Karte>
      </div>
    )
  }

  const k = d.kennzahlen
  const maxThema = Math.max(1, ...d.themen.map((t) => t.jetzt))
  const matter = d.eintraege.filter((x) => x.quelle === 'matter' && x.status !== 'verworfen').slice(0, 8)
  return (
    <div>
      {kopf}
      <Karte style={{ marginBottom: 18 }}>
        <div className="zeile-zwischen">
          <div>
            <div className="fett">{d.laeuft ? (d.stand_text || 'Wird aktualisiert …') : d.letzte ? `Aktualisiert ${datumText(d.letzte)}` : 'Noch nie aktualisiert'}</div>
            <div className="sehr-leise">Automatisch einmal am Tag ab {e.uhrzeit} Uhr, solange das Tool läuft.</div>
          </div>
          <Knopf art="haupt" icon={RefreshCw} laeuft={d.laeuft || laeuft}
            onClick={async () => { await los(() => post('/trends/aktualisieren')); setTimeout(neu, 600) }}>Aktualisieren</Knopf>
        </div>
        {Object.entries(d.fehler || {}).map(([q, f]) => <Hinweis key={q} art="warnung"><b>{q}:</b> {f}</Hinweis>)}
        {!d.zustaendigkeiten && <Hinweis>Für die Zuordnung zum PM die Zuständigkeitsliste unter <Link to="/aufgaben">«Was steht an»</Link> hochladen.</Hinweis>}
      </Karte>

      <Kennzahlen liste={[['Neu diese Woche', k.neu_woche], ['Neue Matter-Geräte', k.matter, 'Letzte 60 Tage'],
        ['Neue Hersteller', k.neue_hersteller, 'Noch nicht in eurer Zuständigkeitsliste'], ['Vorgemerkt', k.vorgemerkt, 'Als Aufgabe beim PM']]} />

      {Object.keys(d.pro_pm).length > 0 && (
        <div className="zeile" style={{ marginBottom: 18 }}>
          <span className="fett">Chancen pro PM:</span>
          {Object.entries(d.pro_pm).map(([p, n]) => (
            <button key={p} type="button" className={`pille ${pm === p ? 'an' : ''}`} onClick={() => setPm(pm === p ? 'Alle' : p)}>
              <span className="punkt" style={{ background: d.pm_farben[p], width: 9, height: 9, marginRight: 6 }} />{p} · {n}
            </button>
          ))}
        </div>
      )}

      <div className="zeile" style={{ gap: 14, marginBottom: 18 }}>
        <Segmente optionen={['Alle', 'Schweiz', 'Europa', 'Welt']} wert={region} onChange={setRegion} />
        <Segmente optionen={[['alle', 'Alle Quellen'], ['news', 'Fach-News'], ['matter', 'Matter']]} wert={quelle} onChange={setQuelle} />
        <div style={{ minWidth: 180 }}><Auswahl wert={pm} optionen={['Alle', ...d.pms, 'Ohne PM']} onChange={setPm} /></div>
        <Segmente optionen={[['neu', 'Neu'], ['vorgemerkt', 'Vorgemerkt'], ['verworfen', 'Ausgeblendet']]} wert={ansicht} onChange={setAnsicht} />
      </div>

      <div className="raster" style={{ gridTemplateColumns: '3fr 2fr', alignItems: 'start', gap: 22 }}>
        <div className="spalte" style={{ gap: 14 }}>
          {!gefiltert.length && <Karte><Leer icon={TrendingUp}>{d.eintraege.length ? 'Nichts mit diesem Filter.' : 'Noch keine Einträge – «Aktualisieren» drücken.'}</Leer></Karte>}
          {gefiltert.slice(0, 60).map((x) => <TrendKarte key={x.id} x={x} d={d} neu={neu} />)}
        </div>
        <div className="spalte" style={{ gap: 18 }}>
          <Karte>
            <div className="karte-titel"><TrendingUp size={20} style={{ color: 'var(--akzent-text)' }} />Themen im Aufwind</div>
            <div className="karte-unter" style={{ marginBottom: 12 }}>Meldungen der letzten 30 Tage, verglichen mit den 30 Tagen davor</div>
            {!d.themen.length && <div className="sehr-leise">Noch zu wenig Daten.</div>}
            {d.themen.slice(0, 8).map((t) => (
              <div key={t.thema} style={{ marginBottom: 10 }}>
                <div className="zeile-zwischen klein"><span className="fett">{t.thema}</span>
                  <span style={{ color: t.prozent === null || t.prozent > 0 ? 'var(--gruen)' : t.prozent < 0 ? 'var(--rot)' : 'var(--text3)', fontWeight: 700 }}>
                    {t.jetzt} {t.prozent === null ? '· neu' : `· ${t.prozent > 0 ? '+' : ''}${t.prozent} %`}</span></div>
                <div className="balken" style={{ marginTop: 4 }}><i style={{ width: `${(t.jetzt / maxThema) * 100}%` }} /></div>
              </div>
            ))}
          </Karte>
          <Karte>
            <div className="karte-titel"><BadgeCheck size={20} style={{ color: 'var(--violett)' }} />Neu Matter-zertifiziert</div>
            {!e.matter && <div className="sehr-leise" style={{ marginTop: 8 }}>Ausgeschaltet (unter «Quellen»).</div>}
            {e.matter && !matter.length && <div className="sehr-leise" style={{ marginTop: 8 }}>Noch keine Geräte – nach dem nächsten Aktualisieren.</div>}
            {matter.map((x) => (
              <div key={x.id} className="verlauf-eintrag">
                <div className="fett">{x.hersteller && !x.titel.toLowerCase().startsWith(x.hersteller.toLowerCase()) ? `${x.hersteller} ` : ''}{x.titel}</div>
                <div className="sehr-leise">{x.geraet} · zertifiziert {datumText(x.datum, false)}{x.pm ? ` · ${x.pm}` : ''}</div>
              </div>
            ))}
          </Karte>
          <Quellen e={e} neu={neu} />
        </div>
      </div>
    </div>
  )
}
