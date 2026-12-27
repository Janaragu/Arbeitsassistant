// Einstellungen: alles an einem Ort – Anzeige, über mich, PMs und Zuständigkeiten, KI, Gelerntes
import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { ALargeSmall, Brain, Check, Cpu, FileSpreadsheet, FlaskConical, Mail, Network, PenLine, PowerOff, RotateCcw, Save, Settings, Trash2, User, Users } from 'lucide-react'
import { del, get, hochladen, post } from '../api'
import {
  Ablage, Auswahl, Badge, Feld, Haken, Hinweis, Karte, KartenTitel, Klapp, Knopf, Kopf, Leer, Regler, Reiter, Segmente, Tabelle, Zustand,
  useAktion, useDaten, useFrage,
} from '../ui'
import { AnzeigeWahl, useThema } from '../anzeige'
import { kiZustand } from '../Layout'
import PmFormular from '../PmFormular'
import { PmName } from '../teile'
import { n, zeitText } from '../texte'

// ---------------------------------------------------------------------------
function Ich() {
  const [d, neu, fehler] = useDaten(() => get('/gelerntes'))
  const [w, setW] = useState(null)
  const [laeuft, los] = useAktion()
  useEffect(() => { if (d) setW({ name: d.name || '', eigene_firma: d.eigene_firma || '' }) }, [d])
  if (!w) return <Zustand fehler={fehler} neu={neu} />
  const geaendert = w.name !== (d.name || '') || w.eigene_firma !== (d.eigene_firma || '')
  return (
    <form className="stapel" onSubmit={async (e) => {
      e.preventDefault()
      const r = await los(async () => { for (const k of Object.keys(w)) if (w[k] !== (d[k] || '')) await post('/einstellung', { schluessel: k, wert: w[k] }); return true }, 'Gespeichert')
      if (r) neu()
    }}>
      <div className="raster raster-2">
        <Feld titel="Dein Name" hilfe="Für die Begrüssung auf der Startseite."><input className="feld" value={w.name} onChange={(e) => setW({ ...w, name: e.target.value })} autoComplete="given-name" /></Feld>
        <Feld titel="Deine Firma" hilfe="Wird nie als Lieferant vorgeschlagen, wenn sie in einem Angebot steht."><input className="feld" value={w.eigene_firma} onChange={(e) => setW({ ...w, eigene_firma: e.target.value })} /></Feld>
      </div>
      <div><Knopf art="haupt" type="submit" icon={Save} laeuft={laeuft} disabled={!geaendert}>Speichern</Knopf></div>
    </form>
  )
}

// ---------------------------------------------------------------------------
function Zustaendigkeiten({ pms, farben }) {
  const [z, neu, fehler] = useDaten(() => get('/zustaendigkeiten'))
  const [probe, setProbe] = useState('')
  const [ergebnis, setErgebnis] = useState(null)
  const [geprueft, setGeprueft] = useState(null)
  const [laeuft, los] = useAktion()
  const fragen = useFrage()
  if (!z) return <Zustand fehler={fehler} neu={neu} />
  const unbekannt = Object.keys(z.unbekannt || {}), neuUnbekannt = Object.keys(geprueft?.unbekannt || {})      // {Kürzel: Anzahl Artikel}
  return (
    <div className="stapel">
      <p className="leise" style={{ margin: 0 }}>Eine Excel- oder CSV-Liste mit den Spalten Code, PM (Kürzel), HerstellerID, Artikel, Hersteller, Shop Bezeichnung und Kategorie. Damit kommen Mails eines Herstellers automatisch zum richtigen PM.</p>
      {unbekannt.length > 0 && (
        <Hinweis art="warnung" titel={unbekannt.length === 1 ? 'Ein Kürzel kenne ich noch nicht.' : `${unbekannt.length} Kürzel kenne ich noch nicht.`}>Zu welchem PM gehören sie?
          <div className="stapel" style={{ gap: '.5rem', marginTop: '.7rem' }}>
            {unbekannt.map((k) => (
              <div key={k} className="zeile"><b style={{ minWidth: '4rem' }}>{k}</b>
                <Auswahl wert="" leer="PM wählen …" optionen={pms} style={{ maxWidth: '18rem' }} aria-label={`PM für ${k}`} onChange={async (pm) => { if (pm && await los(() => post('/zustaendigkeiten/kuerzel', { kuerzel: k, pm }), `${k} gehört zu ${pm}`)) neu() }} /></div>
            ))}
          </div>
        </Hinweis>
      )}
      {z.anzahl > 0 && (
        <>
          <Tabelle name="Zuständigkeiten" zellen={{ PM: (x) => (x ? <PmName name={x} farbe={farben[x]} /> : <span className="zell-hinweis">noch offen</span>) }}
            daten={{ spalten: ['Kürzel', 'PM', 'Hersteller', 'Artikel', 'Kategorien'], zeilen: z.uebersicht.map((u) => [u.kuerzel, u.pm || '', u.hersteller, u.artikel, (u.kategorien || []).slice(0, 5).join(', ')]), gesamt: z.uebersicht.length }} />
          <form className="zeile" style={{ alignItems: 'flex-end' }} onSubmit={async (e) => { e.preventDefault(); if (probe.trim()) setErgebnis(await los(() => get(`/zustaendigkeiten/test?text=${encodeURIComponent(probe)}`))) }}>
            <div className="waechst" style={{ maxWidth: '28rem', flexBasis: '16rem' }}><Feld titel="Ausprobieren"><input className="feld" value={probe} onChange={(e) => { setProbe(e.target.value); setErgebnis(null) }} placeholder="Absender, Mail-Adresse oder Betreff" /></Feld></div>
            <Knopf icon={FlaskConical} type="submit" disabled={!probe.trim()}>Wer ist zuständig?</Knopf>
          </form>
          {ergebnis && <Hinweis art={ergebnis.pm ? 'ok' : 'info'} titel={ergebnis.pm ? `Zuständig: ${ergebnis.pm}.` : 'Kein Hersteller erkannt.'}>{ergebnis.pm ? `Erkannt am Hersteller «${ergebnis.hersteller}».` : 'Dazu steht nichts in deiner Liste.'}</Hinweis>}
        </>
      )}
      <Ablage typen={['xlsx', 'xls', 'csv']} kompakt text={z.anzahl ? 'Neue Liste hierher ziehen (ersetzt die bisherige)' : 'Zuständigkeitsliste hierher ziehen'} onDateien={async ([f]) => { const r = await los(() => hochladen('/zustaendigkeiten/pruefen', { datei: f })); if (r) setGeprueft(r) }} />
      {geprueft && (geprueft.fehlende_spalten.length
        ? <Hinweis art="fehler" titel="In der Liste fehlen Spalten:">{geprueft.fehlende_spalten.join(', ')}. Erkannt habe ich: {geprueft.erkannte_spalten.join(', ') || 'keine'}.</Hinweis>
        : <Hinweis art="ok" titel={`${n(geprueft.zeilen, 'Zeile', 'Zeilen')} erkannt.`} rechts={<Knopf art="haupt" icon={Check} laeuft={laeuft} onClick={async () => { if (await los(() => post('/zustaendigkeiten/uebernehmen', { token: geprueft.token }), 'Zuständigkeiten gespeichert')) { setGeprueft(null); neu() } }}>Liste übernehmen</Knopf>}>
          {neuUnbekannt.length ? `${neuUnbekannt.length} Kürzel musst du danach noch einem PM zuordnen (${neuUnbekannt.slice(0, 5).join(', ')}${neuUnbekannt.length > 5 ? ' …' : ''}).` : 'Alle Kürzel sind bekannt.'}</Hinweis>)}
      {z.anzahl > 0 && <div><Knopf art="gefahr" icon={Trash2} onClick={async () => { if (await fragen({ titel: 'Zuständigkeitsliste löschen?', text: 'Mails werden dann nur noch über die Namen und Kurzformen der PMs zugeordnet.', ja: 'Löschen', gefahr: true }) && await los(() => del('/zustaendigkeiten'), 'Liste gelöscht')) neu() }}>Liste löschen</Knopf></div>}
    </div>
  )
}

function Pms() {
  const [app, neu, fehler] = useDaten(() => get('/app'))
  const [nr, setNr] = useState(0)
  if (!app) return <Zustand fehler={fehler} neu={neu} />
  return (
    <div className="stapel">
      <Karte><KartenTitel icon={Users} unter="Für wen arbeitest du? Der Assistent ordnet Mails und Aufgaben dann von selbst zu.">Deine PMs</KartenTitel>
        <PmFormular bisher={app.pms} gespeichert={() => { neu(); setNr((x) => x + 1) }} /></Karte>
      <Karte><KartenTitel icon={Network} unter="Welcher Hersteller gehört zu welchem PM?">Zuständigkeitsliste</KartenTitel>
        <Zustaendigkeiten key={nr} pms={app.pms.map((p) => p.name)} farben={app.pm_farben} /></Karte>
    </div>
  )
}

// ---------------------------------------------------------------------------
function Ki() {
  const [ki, neu, fehler] = useDaten(() => get('/ki'))
  const [e, setE] = useState(null)
  const [laeuft, los] = useAktion()
  useEffect(() => { const t = setInterval(neu, 10000); return () => clearInterval(t) }, [neu])
  useEffect(() => { if (ki && !e) setE(ki.einstellungen) }, [ki, e])
  if (!ki || !e) return <Zustand fehler={fehler} neu={neu} />
  const z = kiZustand(ki), s = ki.status || {}, modelle = ki.modelle || {}
  const NAME = { klein: 'Schnell', gross: 'Gründlich' }
  const speichern = async (x) => { setE(x); if (await los(() => post('/ki/einstellungen', x))) neu() }
  return (
    <div className="stapel">
      <Karte>
        <KartenTitel icon={Cpu} unter={z.text}>{z.kurz}</KartenTitel>
        <div className="raster raster-3">
          {Object.entries(modelle).map(([g, m]) => (
            <div key={m} className="kasten-karte"><b>{NAME[g]}</b><div className="leise">{m}</div>
              <div style={{ marginTop: '.5rem' }}>{!s.laeuft ? <Badge farbe="gelb">nicht erreichbar</Badge> : s.geladen?.[m] !== undefined ? <Badge farbe="gruen" icon={Check}>gerade im Speicher</Badge> : s.installiert?.[m] !== undefined ? <Badge icon={Check}>installiert</Badge> : <Badge farbe="gelb">fehlt</Badge>}</div></div>
          ))}
          {ki.frei_gb != null && <div className="kasten-karte"><b>Freier Arbeitsspeicher</b><div style={{ fontSize: '1.5rem', fontWeight: 800 }}>{ki.frei_gb.toFixed(1)} GB</div><div className="leise">{ki.frei_gb < 1.5 ? 'knapp – Programme schliessen hilft' : 'genug'}</div></div>}
        </div>
        {ki.letzter_text && <p className="sehr-leise" style={{ margin: '.9rem 0 0' }}>Zuletzt gebraucht ({ki.letzter?.zeit}): {ki.letzter_text}</p>}
      </Karte>
      <Karte>
        <div className="stapel">
          <Feld titel="Welches Modell?" hilfe="Automatisch heisst: Einfaches macht das schnelle, Anspruchsvolles das gründliche Modell. Bei wenig Speicher wird auf das schnelle ausgewichen.">
            <Auswahl wert={e.modellwahl} onChange={(v) => speichern({ ...e, modellwahl: v })} optionen={[['auto', 'Automatisch (empfohlen)'], ...Object.entries(modelle).map(([g, m]) => [m, `Immer «${NAME[g]}» (${m})`])]} />
          </Feld>
          <div className="raster raster-2">
            <Feld titel="Speicher freigeben nach (Minuten)" hilfe="0 = sofort nach jeder Anfrage. Mehr = die nächste Antwort kommt schneller.">
              <input className="feld" type="number" min={0} max={60} value={e.entladen_minuten} onChange={(x) => setE({ ...e, entladen_minuten: Number(x.target.value) })} onBlur={() => speichern(e)} />
            </Feld>
            <Feld titel={`Rechenkerne für die KI: ${e.cpu_kerne} von ${ki.cpu_kerne}`} hilfe="Weniger Kerne: Outlook und Excel bleiben flüssig, die KI braucht etwas länger.">
              <Regler min={1} max={ki.cpu_kerne} wert={Math.min(e.cpu_kerne, ki.cpu_kerne)} onChange={(v) => setE({ ...e, cpu_kerne: v })} onPointerUp={() => speichern(e)} onKeyUp={() => speichern(e)} />
            </Feld>
          </div>
          {e.modellwahl === 'auto' && (
            <Klapp titel="Pro Aufgabe festlegen" unter="Für Fortgeschrittene">
              {Object.entries(ki.aufgaben || {}).map(([k, name]) => (
                <div key={k} className="zeile-zwischen" style={{ padding: '.35rem 0' }}><span>{name}</span>
                  <Segmente name={name} optionen={Object.keys(modelle).map((g) => [g, NAME[g]])} wert={e.aufgaben?.[k]} onChange={(g) => speichern({ ...e, aufgaben: { ...e.aufgaben, [k]: g } })} /></div>
              ))}
            </Klapp>
          )}
          <div><Knopf icon={PowerOff} laeuft={laeuft} disabled={!Object.keys(s.geladen || {}).length} onClick={async () => { if (await los(() => post('/ki/entladen'), 'Speicher freigegeben')) neu() }}>Speicher jetzt freigeben</Knopf></div>
        </div>
      </Karte>
    </div>
  )
}

// ---------------------------------------------------------------------------
function Liste({ art, zeilen, spalten, leer, neu }) {
  const [gewaehlt, setGewaehlt] = useState([])
  const [laeuft, los] = useAktion()
  if (!zeilen.length) return <Leer icon={Brain}>{leer}</Leer>
  const alle = gewaehlt.length === zeilen.length
  return (
    <div className="stapel">
      <div className="tabelle-huelle" tabIndex={0} role="region" aria-label="Gelernte Einträge">
        <table className="tabelle">
          <thead><tr><th scope="col" style={{ width: '3.5rem' }}><span><Haken an={alle} onChange={() => setGewaehlt(alle ? [] : zeilen.map((z) => z.id))} aria-label="Alle wählen" /></span></th>{spalten.map(([s]) => <th key={s} scope="col"><span>{s}</span></th>)}</tr></thead>
          <tbody>
            {zeilen.map((z) => (
              <tr key={z.id} className={gewaehlt.includes(z.id) ? 'gewaehlt' : ''}>
                <td><Haken an={gewaehlt.includes(z.id)} onChange={(an) => setGewaehlt((g) => (an ? [...g, z.id] : g.filter((x) => x !== z.id)))} aria-label="Eintrag wählen" /></td>
                {spalten.map(([s, f]) => <td key={s}>{f(z)}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div><Knopf art="gefahr" icon={Trash2} disabled={!gewaehlt.length} laeuft={laeuft} onClick={async () => { if (await los(() => post('/gelerntes/loeschen', { art, ids: gewaehlt }), `${n(gewaehlt.length, 'Eintrag', 'Einträge')} vergessen`)) { setGewaehlt([]); neu() } }}>{gewaehlt.length ? `${n(gewaehlt.length, 'Eintrag', 'Einträge')} vergessen` : 'Zum Vergessen links ankreuzen'}</Knopf></div>
    </div>
  )
}

function Gelerntes() {
  const [d, neu, fehler] = useDaten(() => get('/gelerntes'))
  const [reiter, setReiter] = useState('profile')
  const [, los] = useAktion()
  const fragen = useFrage()
  if (!d) return <Zustand fehler={fehler} neu={neu} />
  const zuordnung = (z) => Object.entries(z || {}).filter(([, v]) => v)
  const alles = async () => {
    if (await fragen({ titel: 'Alles Gelernte vergessen?', text: 'Lieferanten-Spalten, Mail-Korrekturen und Antwort-Beispiele werden gelöscht. Das lässt sich nicht rückgängig machen.', ja: 'Alles vergessen', gefahr: true })
      && await los(() => post('/gelerntes/zuruecksetzen'), 'Alles Gelernte wurde gelöscht')) neu()
  }
  return (
    <div className="stapel">
      <Karte>
        <KartenTitel icon={Brain} unter="Was sich das Tool aus deinen Korrekturen gemerkt hat. Alles bleibt auf diesem Laptop." rechts={<Knopf art="leise" icon={RotateCcw} onClick={alles}>Alles vergessen</Knopf>}>Gelerntes</KartenTitel>
        <Reiter name="Gelerntes" aktiv={reiter} onChange={setReiter} reiter={[['profile', 'Lieferanten', FileSpreadsheet, d.anzahl.profile], ['mail', 'Mails', Mail, d.anzahl.mail], ['antwort', 'Antwort-Stil', PenLine, d.anzahl.antwort]]} />
        {reiter === 'profile' && <><p className="leise" style={{ margin: '0 0 .9rem' }}>So sind die Spalten in den Preislisten dieser Lieferanten. Wird beim nächsten Mal automatisch angewendet.</p>
          <Liste art="profile" zeilen={d.profile} neu={neu} leer="Noch nichts gelernt. Korrigierst du bei einer Preisliste die Spalten, erscheint der Lieferant hier." spalten={[
            ['Lieferant', (z) => <b>{z.Lieferant ?? z.name}</b>], ['Spalten', (z) => (typeof z.Zuordnung === 'string' ? z.Zuordnung.split(', ').map((x) => <div key={x}>{x.replace(' ← ', ' aus «')}{x.includes(' ← ') ? '»' : ''}</div>) : zuordnung(z.Zuordnung).map(([k, v]) => <div key={k}>{k} aus «{v}»</div>))],
            ['Währung', (z) => z['Währung']], ['Benutzt', (z) => (z.Genutzt ? `${z.Genutzt}-mal` : 'noch nie')], ['Zuletzt geändert', (z) => zeitText(z['Geändert'])]]} /></>}
        {reiter === 'mail' && <><p className="leise" style={{ margin: '0 0 .9rem' }}>Deine Korrekturen helfen, ähnliche Mails besser einzuordnen. Mailtexte werden nicht gespeichert.</p>
          <Liste art="mail" zeilen={d.mail} neu={neu} leer="Noch nichts gelernt. Änderst du bei einer Mail die Kategorie oder löschst eine Aufgabe, erscheint es hier." spalten={[
            ['Betreff', (z) => <b>{z.Betreff}</b>], ['Absender', (z) => z.Absender], ['Was du geändert hast', (z) => (z.Art === 'Keine Aufgabe' ? `Keine Aufgabe: «${z['Änderung']}»` : z['Änderung'])], ['Wann', (z) => zeitText(z.Zeit)]]} /></>}
        {reiter === 'antwort' && <><p className="leise" style={{ margin: '0 0 .9rem' }}>Von dir überarbeitete Antworten. Die neusten dienen als Vorbild, damit neue Vorschläge nach dir klingen.</p>
          <Liste art="antwort" zeilen={d.antwort} neu={neu} leer="Noch nichts gelernt. Überarbeitest du einen Antwort-Vorschlag, erscheint er hier." spalten={[
            ['Betreff', (z) => <b>{z.Betreff}</b>], ['Kategorie', (z) => z.Kategorie], ['Deine Fassung', (z) => z['Deine Fassung']], ['Wann', (z) => zeitText(z.Zeit)]]} /></>}
      </Karte>
    </div>
  )
}

const BEREICHE = [['anzeige', 'Anzeige', ALargeSmall], ['ich', 'Über mich', User], ['pms', 'PMs', Users], ['ki', 'KI', Cpu], ['gelerntes', 'Gelerntes', Brain]]
export default function Einstellungen() {
  const { farbe } = useThema()
  const [params, setParams] = useSearchParams()
  const bereich = BEREICHE.some(([k]) => k === params.get('bereich')) ? params.get('bereich') : 'anzeige'
  return (
    <div>
      <Kopf titel="Einstellungen" icon={Settings} farbe={farbe('einstellungen')} text="Alles gilt nur auf diesem Laptop." />
      <Reiter name="Bereiche" aktiv={bereich} onChange={(k) => setParams({ bereich: k }, { replace: true })} reiter={BEREICHE} />
      {bereich === 'anzeige' && <Karte><AnzeigeWahl /></Karte>}
      {bereich === 'ich' && <Karte><Ich /></Karte>}
      {bereich === 'pms' && <Pms />}
      {bereich === 'ki' && <Ki />}
      {bereich === 'gelerntes' && <Gelerntes />}
    </div>
  )
}
