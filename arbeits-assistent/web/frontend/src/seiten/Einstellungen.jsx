// Einstellungen: Persönliches (Aussehen, Menü, Startseite, PowerPoint/PDF, Assistent) und Gemeinsames (PMs, KI, Gedächtnis)
import { useEffect, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import {
  Bot, Brain, Building2, Check, Cpu, FileSpreadsheet, FileText, FlaskConical, Home, ImagePlus, LayoutList, Mail, Network, NotebookPen, Palette, Pencil, PenLine, Plus, PowerOff, Presentation,
  RotateCcw, Save, Settings, Trash2, User, UserCheck, Users,
} from 'lucide-react'
import { aufWarten, del, get, hochladen, post } from '../api'
import {
  Ablage, Auswahl, Badge, Feld, Fortschritt, Haken, Hinweis, Karte, KartenTitel, Klapp, Knopf, Kopf, Leer, Ordnen, Pillen, Regler, Reiter, Schalter, Segmente, Tabelle, Zustand,
  useAktion, useDaten, useFrage, verschoben,
} from '../ui'
import { SEITEN } from '../menue'
import { Person, profilLaden, profilUebernehmen, profilWechseln, useEinstellung, useProfil } from '../profil'
import { VorlageWahl } from './Praesentation'
import { BLOECKE } from './Start'
import { AnzeigeWahl, useThema } from '../anzeige'
import { kiZustand } from '../Layout'
import PmFormular from '../PmFormular'
import { PmZeichen } from '../teile'
import { n, zeitText } from '../texte'

// ---------------------------------------------------------------------------
//  Über mich: Name, Aufgabe, Logo, Firma – und die anderen Personen auf diesem Laptop
// ---------------------------------------------------------------------------
function Ich() {
  const p = useProfil()
  const [d, neu, fehler] = useDaten(() => get('/gelerntes'))
  const [name, setName] = useState(null)
  const [firma, setFirma] = useState(null)
  const [laeuft, los] = useAktion()
  const fragen = useFrage()
  if (!d) return <Zustand fehler={fehler} neu={neu} />
  const w = { name: name ?? (p.name === 'Mein Profil' ? '' : p.name), firma: firma ?? (d.eigene_firma || '') }
  const speichern = async (e) => {
    e.preventDefault()
    const r = await los(async () => { if (w.name.trim()) profilUebernehmen(await post(`/profile/${p.id}`, { name: w.name })); if (firma !== null) await post('/einstellung', { schluessel: 'eigene_firma', wert: w.firma }); return true }, 'Gespeichert')
    if (r) { setName(null); setFirma(null); neu(); window.dispatchEvent(new Event('aufgaben-geaendert')) }
  }
  return (
    <div className="stapel">
      <Karte>
        <form className="stapel" onSubmit={speichern}>
          <div className="raster raster-2">
            <Feld titel="Dein Name" hilfe="Für die Begrüssung, und als Absender in PowerPoint und PDF."><input className="feld" value={w.name} onChange={(e) => setName(e.target.value)} autoComplete="given-name" /></Feld>
            <Feld titel="Deine Aufgabe" hilfe="Damit Antwort-Vorschläge zu dir passen."><Auswahl wert={p.rolle} optionen={Object.entries(p.rollen || {})} onChange={async (rolle) => { const r = await los(() => post(`/profile/${p.id}`, { rolle }), 'Gespeichert'); if (r) profilUebernehmen(r) }} /></Feld>
            <Feld titel="Eure Firma" hilfe="Wird nie als Lieferant vorgeschlagen, wenn sie in einem Angebot steht. Gilt für alle Personen."><input className="feld" value={w.firma} onChange={(e) => setFirma(e.target.value)} /></Feld>
          </div>
          <div><Knopf art="haupt" type="submit" icon={Save} laeuft={laeuft} disabled={name === null && firma === null}>Speichern</Knopf></div>
        </form>
      </Karte>
      <Karte>
        <KartenTitel icon={Users} unter="Jede Person hat ihr eigenes Aussehen, Menü und ihre eigene Startseite. Aufgaben, Mails und Preislisten sind für alle gleich.">Personen auf diesem Laptop</KartenTitel>
        <ul className="ordnen">
          {p.profile.map((x) => (
            <li key={x.id}><Person p={x} /><span className="name">{x.name === 'Mein Profil' ? 'Du' : x.name}<small>{p.rollen?.[x.rolle]}{x.id === p.id ? ', gerade aktiv' : ''}</small></span>
              {x.id !== p.id && <><Knopf className="klein" onClick={() => profilWechseln(x.id)}>Wechseln</Knopf>
                <Knopf className="klein" art="leise" icon={Trash2} title={`${x.name} entfernen`} onClick={async () => { if (await fragen({ titel: `${x.name} entfernen?`, text: 'Nur die persönlichen Einstellungen werden gelöscht. Aufgaben, Mails und Gelerntes bleiben.', ja: 'Entfernen', gefahr: true }) && await los(() => del(`/profile/${x.id}`), 'Entfernt')) profilLaden() }} /></>}
            </li>
          ))}
        </ul>
        <p className="hilfe" style={{ margin: '.9rem 0 0' }}>Eine weitere Person legst du unten links im Menü an, mit Klick auf deinen Namen.</p>
      </Karte>
    </div>
  )
}

// ---------------------------------------------------------------------------
//  Menü und Startseite: Reihenfolge und was angezeigt wird
// ---------------------------------------------------------------------------
function MenueUndStart() {
  const { farbe } = useThema()
  const [menue, setMenue] = useEinstellung('menue')
  const [start, setStart] = useEinstellung('start')
  const [arbeit, setArbeit] = useEinstellung('arbeit')
  const [frage, setFrage] = useState({ name: '', frage: '' })
  const gruppe = (g) => {
    const platz = (s) => { const i = menue.folge.indexOf(s.pfad); return i < 0 ? 100 + SEITEN.indexOf(s) : i }
    return SEITEN.filter((s) => s.gruppeVon === g).sort((a, b) => platz(a) - platz(b))
  }
  const alle = [...gruppe('tag'), ...gruppe('werk')]
  const ordnen = (g) => (von, nach) => { const l = verschoben(gruppe(g), von, nach); setMenue({ folge: (g === 'tag' ? [...l, ...gruppe('werk')] : [...gruppe('tag'), ...l]).map((s) => s.pfad) }) }
  const liste = (g) => gruppe(g).map((s) => ({ key: s.pfad, name: s.name, icon: s.icon, farbe: farbe(s.farbe), an: !menue.aus.includes(s.pfad) }))
  const an = (g) => (i, x) => { const s = gruppe(g)[i].pfad; setMenue({ aus: x ? menue.aus.filter((q) => q !== s) : [...menue.aus, s] }) }
  const da = start.folge.filter((k) => BLOECKE[k]), weg = Object.keys(BLOECKE).filter((k) => !da.includes(k)), bloecke = [...da, ...weg]
  return (
    <div className="stapel">
      <Karte>
        <KartenTitel icon={LayoutList} unter="Zieh die Werkzeuge in deine Reihenfolge. Ausgeblendete findest du im Menü unter «Weitere».">Menü</KartenTitel>
        <div className="raster raster-2">
          {[['tag', 'Tagesgeschäft'], ['werk', 'Werkzeuge']].map(([g, name]) => (
            <div key={g}><h3 className="unter-titel">{name}</h3><Ordnen name={name} eintraege={liste(g)} onOrdnen={ordnen(g)} onAn={an(g)} />
              {g === 'tag' && <><h3 className="unter-titel" style={{ marginTop: '1.6rem' }}>Breite des Menüs</h3><Segmente name="Menübreite" wert={menue.art} onChange={(art) => setMenue({ art })} optionen={[['breit', 'Mit Namen'], ['schmal', 'Nur Symbole']]} />
                <div style={{ marginTop: '1.6rem' }}><Feld titel="Aus Preislisten machst du meistens" hilfe="Das steht nach dem Einlesen zuvorderst."><Auswahl wert={arbeit.liste || 'importtool'} onChange={(liste) => setArbeit({ liste })}
                  optionen={[['importtool', 'CSV für das ImportTool'], ['navision', 'Neue Artikel für Navision'], ['excel', 'Excel oder PDF']]} /></Feld></div></>}</div>
          ))}
        </div>
      </Karte>
      <Karte>
        <KartenTitel icon={Home} unter="Was du nach dem Öffnen siehst, von oben nach unten.">Startseite</KartenTitel>
        <div className="raster raster-2">
          <div><h3 className="unter-titel">Bereiche</h3>
            <Ordnen name="Bereiche der Startseite" eintraege={bloecke.map((k) => ({ key: k, name: BLOECKE[k][0], unter: BLOECKE[k][1], an: da.includes(k) }))}
              onOrdnen={(von, nach) => setStart({ folge: verschoben(bloecke, von, nach).filter((k) => da.includes(k)) })} onAn={(i, x) => setStart({ folge: x ? [...da, bloecke[i]] : da.filter((k) => k !== bloecke[i]) })} /></div>
          <div className="spalte" style={{ gap: '1.3rem' }}>
            <Feld titel="Beim Öffnen zuerst zeigen"><Auswahl wert={start.seite} optionen={[['/', 'Startseite'], ...alle.map((s) => [s.pfad, s.name])]} onChange={(seite) => setStart({ seite })} /></Feld>
            <div><h3 className="unter-titel">Eigene Schnellfragen</h3>
              <p className="hilfe" style={{ margin: '0 0 .7rem' }}>Erscheinen unter «Frag mich etwas» als Knopf.</p>
              {start.chips.length > 0 && <ul className="ordnen" style={{ marginBottom: '.7rem' }}>{start.chips.map((c, i) => <li key={`${c.name}${i}`}><span className="name">{c.name}<small>{c.frage}</small></span><Knopf className="klein" art="leise" icon={Trash2} title={`${c.name} entfernen`} onClick={() => setStart({ chips: start.chips.filter((_, k) => k !== i) })} /></li>)}</ul>}
              <form className="spalte" style={{ gap: '.6rem' }} onSubmit={(e) => { e.preventDefault(); if (frage.frage.trim()) { setStart({ chips: [...start.chips, { name: frage.name.trim() || frage.frage.trim().slice(0, 28), frage: frage.frage.trim() }] }); setFrage({ name: '', frage: '' }) } }}>
                <input className="feld" value={frage.frage} onChange={(e) => setFrage({ ...frage, frage: e.target.value })} placeholder="Was steht diese Woche für Anna an?" aria-label="Frage" />
                <div className="zeile" style={{ flexWrap: 'nowrap' }}><input className="feld" value={frage.name} onChange={(e) => setFrage({ ...frage, name: e.target.value })} placeholder="Kurzer Name für den Knopf" aria-label="Name" /><Knopf type="submit" icon={Plus} disabled={!frage.frage.trim() || start.chips.length > 7}>Hinzufügen</Knopf></div>
              </form></div>
          </div>
        </div>
      </Karte>
    </div>
  )
}

// ---------------------------------------------------------------------------
//  PowerPoint und PDF: Vorgaben, die für alle Werkzeuge gelten
// ---------------------------------------------------------------------------
function Ausgabe() {
  const p = useProfil()
  const [a, setzen] = useEinstellung('ausgabe')
  const [info, neuInfo] = useDaten(() => get('/praesentation/info'), [], 'praesentation-info')
  const [schriften] = useDaten(() => get('/profile/schriften'), [], 'schriften')
  const [stand, setStand] = useState(1)
  const [laeuft, los] = useAktion()
  const logo = useRef(null)
  return (
    <div className="stapel">
      <Karte>
        <KartenTitel icon={Presentation} unter="Gilt für jede neue Präsentation. Auf der Seite selbst kannst du es im Einzelfall ändern.">PowerPoint</KartenTitel>
        <div className="raster raster-2">
          <VorlageWahl info={info} neuInfo={neuInfo} wert={(info?.vorlagen || []).includes(a.vorlage) ? a.vorlage : ''} setWert={(vorlage) => setzen({ vorlage })} />
          <Feld titel="Schrift ohne Vorlage" hilfe="Nur Schriften, die auf diesem Computer installiert sind. Vorlagen bringen ihre eigene mit."><Auswahl wert={a.schrift} optionen={[['', 'Automatisch'], ...(schriften || []).map((s) => [s, s])]} onChange={(schrift) => setzen({ schrift })} /></Feld>
          <div><div className="feld-titel" style={{ marginBottom: '.4rem' }}>Zahlen in Diagrammen</div><Segmente name="Zahlen" wert={a.zahlen} onChange={(zahlen) => setzen({ zahlen })} optionen={[['genau', '1’234’560'], ['kurz', '1.23 Mio.']]} /></div>
          <div><div className="feld-titel" style={{ marginBottom: '.4rem' }}>Diagramme im Jahresgespräch</div><Segmente name="Diagramme" wert={a.diagramme} onChange={(diagramme) => setzen({ diagramme })} optionen={[['genau', 'Mit Zahlen'], ['muster', 'Wie im Muster']]} /></div>
        </div>
      </Karte>
      <Karte>
        <KartenTitel icon={FileText} unter="Für alle PDFs: Berichte, Preisvergleiche, Aufgabenlisten und eigene Dokumente.">PDF</KartenTitel>
        <div className="raster raster-2">
          <div><div className="feld-titel" style={{ marginBottom: '.4rem' }}>Schriftgrösse</div><Segmente name="Schriftgrösse" wert={a.groesse} onChange={(groesse) => setzen({ groesse })} optionen={[['klein', 'Klein'], ['normal', 'Normal'], ['gross', 'Gross']]} /></div>
          <Schalter an={!a.sofort} onChange={(x) => setzen({ sofort: !x })}>Vor dem Speichern zuerst zeigen</Schalter>
        </div>
      </Karte>
      <Karte>
        <KartenTitel icon={Palette} unter="Kommt auf die Titelfolie und auf die erste PDF-Seite.">Farbe, Logo und Fusszeile</KartenTitel>
        <div className="raster raster-2">
          <div><div className="feld-titel" style={{ marginBottom: '.4rem' }}>Farbe der Dokumente</div>
            <div className="zeile"><label className="farbe" style={{ '--f': a.farbe || p.einstellungen.aussehen.akzent }} title="Farbe wählen"><input type="color" value={a.farbe || p.einstellungen.aussehen.akzent} aria-label="Farbe der Dokumente" onChange={(e) => setzen({ farbe: e.target.value })} /></label>
              {a.farbe ? <Knopf className="klein" art="leise" onClick={() => setzen({ farbe: '' })}>Wie das Tool</Knopf> : <span className="leise">dieselbe wie das Tool</span>}</div></div>
          <div><div className="feld-titel" style={{ marginBottom: '.4rem' }}>Logo</div>
            <div className="logo-feld">{p.logo && <img src={`/api/profile/${p.id}/bild/logo?v=${stand}`} alt="Dein Logo" />}
              <Knopf className="klein" icon={ImagePlus} laeuft={laeuft} onClick={() => logo.current.click()}>{p.logo ? 'Ändern' : 'Logo wählen'}</Knopf>
              {p.logo && <Knopf className="klein" art="leise" icon={Trash2} title="Logo entfernen" onClick={async () => { if (await los(() => del(`/profile/${p.id}/bild/logo`))) profilLaden() }} />}
              <input ref={logo} type="file" hidden accept=".png,.jpg,.jpeg,.webp" onChange={async (e) => { const datei = e.target.files[0]; e.target.value = ''; if (datei && await los(() => hochladen(`/profile/${p.id}/bild/logo`, { datei }), 'Logo gespeichert')) { setStand(Date.now()); profilLaden() } }} /></div></div>
          <Feld titel="Fusszeile" hilfe="Leer: dein Name und das Datum"><input className="feld" value={a.fusszeile} onChange={(e) => setzen({ fusszeile: e.target.value })} /></Feld>
          <Schalter an={a.seitenzahl} onChange={(seitenzahl) => setzen({ seitenzahl })}>Seitenzahlen</Schalter>
        </div>
      </Karte>
    </div>
  )
}

function AssistentKarte() {
  const [a, setzen] = useEinstellung('assistent')
  return (
    <Karte>
      <KartenTitel icon={Bot} unter="Gilt nur für dich: So antwortet dir der Assistent, und so enden seine Antwort-Vorschläge für Mails.">Dein Assistent</KartenTitel>
      <div className="raster raster-2">
        <div><div className="feld-titel" style={{ marginBottom: '.4rem' }}>Antworten</div><Segmente name="Länge der Antworten" wert={a.antwort} onChange={(antwort) => setzen({ antwort })} optionen={[['kurz', 'Kurz'], ['normal', 'Normal'], ['ausfuehrlich', 'Ausführlich']]} /></div>
        <Feld titel="Grussformel in Mails" hilfe="Leer: «Freundliche Grüsse» oder wie in deinen bisherigen Mails"><input className="feld" value={a.gruss} placeholder="Freundliche Grüsse" onChange={(e) => setzen({ gruss: e.target.value })} /></Feld>
      </div>
    </Karte>
  )
}

function MeinePms({ pms, farben }) {
  const [a, setzen] = useEinstellung('arbeit')
  if (pms.length < 2) return null
  return (
    <Karte>
      <KartenTitel icon={UserCheck} unter="Gilt nur für dich: Startseite und Zahlen im Menü zeigen dann nur diese PMs und was noch niemandem gehört. Nichts gewählt heisst: alle.">Welche davon sind deine?</KartenTitel>
      <Pillen name="Deine PMs" gewaehlt={a.pms} onChange={(x) => { setzen({ pms: x }); setTimeout(() => window.dispatchEvent(new Event('aufgaben-geaendert')), 700) }} optionen={pms.map((n) => [n, <span key={n} className="zeile" style={{ gap: '.45rem' }}><PmZeichen name={n} farbe={farben[n]} />{n}</span>])} />
    </Karte>
  )
}

// ---------------------------------------------------------------------------
function Zustaendigkeiten({ pms, farben }) {
  const [z, neu, fehler] = useDaten(() => get('/zustaendigkeiten'))
  const [probe, setProbe] = useState('')
  const [ergebnis, setErgebnis] = useState(null)
  const [geprueft, setGeprueft] = useState(null)
  const [stand, setStand] = useState(null)              // Fortschritt beim Lesen
  const [laeuft, los] = useAktion()
  const fragen = useFrage()
  if (!z) return <Zustand fehler={fehler} neu={neu} />
  const unbekannt = Object.keys(z.unbekannt || {}), neuUnbekannt = Object.keys(geprueft?.unbekannt || {})      // {Kürzel: Anzahl Artikel}
  return (
    <div className="stapel">
      <p className="leise" style={{ margin: 0 }}>Deine Liste «Herstellercode» als Excel, CSV oder PDF, mit PM (Kürzel), Hersteller, Shop Bezeichnung, Kategorie und Anzahl Artikel. Damit kommen Mails eines Herstellers und Neuheiten im Trend-Radar zum richtigen PM.</p>
      {unbekannt.length > 0 && (
        <Hinweis art="warnung" titel={unbekannt.length === 1 ? `Zu wem gehört ${unbekannt[0]}?` : `Zu wem gehören ${unbekannt.slice(0, -1).join(', ')} und ${unbekannt.at(-1)}?`}>
          {unbekannt.length === 1 ? 'Dieses Kürzel kenne ich noch nicht. Wähle den PM in der obersten Zeile der Tabelle.' : 'Diese Kürzel kenne ich noch nicht. Wähle den PM in den obersten Zeilen der Tabelle.'}
        </Hinweis>
      )}
      {z.anzahl > 0 && (
        <>
          <Tabelle name="Zuständigkeiten" zellen={{ PM: (x, r) => (
            <span className="zeile" style={{ flexWrap: 'nowrap' }}>{x && <PmZeichen name={x} farbe={farben[x]} />}
              <Auswahl className="klein" wert={x} leer="PM wählen …" optionen={pms} style={{ minWidth: '11rem' }} aria-label={`PM für ${r[0]}`} onChange={async (pm) => { if (pm && await los(() => post('/zustaendigkeiten/kuerzel', { kuerzel: r[0], pm }), `${r[0]} gehört zu ${pm}`)) neu() }} /></span>) }}
            daten={{ spalten: ['Kürzel', 'PM', 'Hersteller', 'Artikel', 'Kategorien'], zeilen: [...z.uebersicht].sort((a, b) => !!a.pm - !!b.pm).map((u) => [u.kuerzel, u.pm || '', u.hersteller, u.artikel, (u.kategorien || []).slice(0, 5).join(', ')]), gesamt: z.uebersicht.length }} />
          <form className="zeile" style={{ alignItems: 'flex-end' }} onSubmit={async (e) => { e.preventDefault(); if (probe.trim()) setErgebnis(await los(() => get(`/zustaendigkeiten/test?text=${encodeURIComponent(probe)}`))) }}>
            <div className="waechst" style={{ maxWidth: '28rem', flexBasis: '16rem' }}><Feld titel="Ausprobieren"><input className="feld" value={probe} onChange={(e) => { setProbe(e.target.value); setErgebnis(null) }} placeholder="Absender, Mail-Adresse oder Betreff" /></Feld></div>
            <Knopf icon={FlaskConical} type="submit" disabled={!probe.trim()}>Wer ist zuständig?</Knopf>
          </form>
          {ergebnis && <Hinweis art={ergebnis.pm ? 'ok' : 'info'} titel={ergebnis.pm ? `Zuständig: ${ergebnis.pm}.` : 'Kein Hersteller erkannt.'}>{ergebnis.pm ? `Erkannt am Hersteller «${ergebnis.hersteller}».` : 'Dazu steht nichts in deiner Liste.'}</Hinweis>}
        </>
      )}
      {stand ? <Fortschritt stand={stand} text="Die Liste wird gelesen" /> : (
        <Ablage typen={['xlsx', 'xls', 'csv', 'pdf']} kompakt text={z.anzahl ? 'Neue Liste hierher ziehen (ersetzt die bisherige)' : 'Zuständigkeitsliste hierher ziehen'} onDateien={async ([f]) => {
          setGeprueft(null); setStand({ anteil: 0 })
          const r = await los(async () => aufWarten(await hochladen('/zustaendigkeiten/pruefen', { datei: f }), setStand))
          setStand(null)
          if (r) setGeprueft(r)
        }} />
      )}
      {geprueft && (geprueft.fehlende_spalten.length
        ? <Hinweis art="fehler" titel="In der Liste fehlen Spalten:">{geprueft.fehlende_spalten.join(', ')}. Erkannt habe ich: {geprueft.erkannte_spalten.join(', ') || 'keine'}.</Hinweis>
        : <Hinweis art="ok" titel={`${n(geprueft.zeilen, 'Hersteller-Zeile', 'Hersteller-Zeilen')} erkannt.`} rechts={<Knopf art="haupt" icon={Check} laeuft={laeuft} onClick={async () => { if (await los(() => post('/zustaendigkeiten/uebernehmen', { token: geprueft.token }), 'Zuständigkeiten gespeichert')) { setGeprueft(null); neu() } }}>Liste übernehmen</Knopf>}>
          {neuUnbekannt.length ? `${neuUnbekannt.length} Kürzel musst du danach noch einem PM zuordnen (${neuUnbekannt.slice(0, 5).join(', ')}${neuUnbekannt.length > 5 ? ' …' : ''}).` : 'Alle Kürzel sind bekannt.'}{geprueft.hinweis ? ` ${geprueft.hinweis}` : ''}</Hinweis>)}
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
      <Karte><KartenTitel icon={Users} unter="Für wen wird hier gearbeitet? Der Assistent ordnet Mails und Aufgaben dann von selbst zu.">PMs</KartenTitel>
        <PmFormular bisher={app.pms} gespeichert={() => { neu(); setNr((x) => x + 1) }} /></Karte>
      <MeinePms pms={app.pms.map((p) => p.name)} farben={app.pm_farben} />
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
      <AssistentKarte />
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

// ---------------------------------------------------------------------------
//  Gedächtnis: Notizen («Merk dir …») und Angaben zu Lieferanten – ändern, ergänzen, löschen
// ---------------------------------------------------------------------------
function Notiz({ e, titel, neu }) {
  const [text, setText] = useState(null)                // null = nicht am Bearbeiten
  const [laeuft, los] = useAktion()
  const speichern = async (x, meldung) => { if (await los(() => post(`/gedaechtnis/${e.id}`, x), meldung)) { setText(null); neu() } }
  const weg = async () => {
    const r = await los(() => post('/gedaechtnis/loeschen', { ids: [e.id] }))
    if (r) { await los(async () => r, 'Vergessen', { text: 'Rückgängig', los: async () => { await los(() => post('/gedaechtnis/wiederherstellen', { eintraege: r.geloescht })); neu() } }); neu() }
  }
  if (text !== null) {
    return (
      <form className="notiz" onSubmit={(x) => { x.preventDefault(); if (text.trim()) speichern({ text }, 'Gespeichert') }}>
        <div className="waechst">{titel && <label className="fett" htmlFor={`n${e.id}`}>{titel}</label>}<input id={`n${e.id}`} className="feld" value={text} autoFocus onChange={(x) => setText(x.target.value)} aria-label={titel || 'Notiz'} /></div>
        <div className="zeile"><Knopf className="klein" type="submit" icon={Check} laeuft={laeuft} disabled={!text.trim()}>Speichern</Knopf><Knopf className="klein" art="leise" onClick={() => setText(null)}>Abbrechen</Knopf></div>
      </form>
    )
  }
  return (
    <div className="notiz">
      <div className="waechst">{titel ? <><span className="leise">{titel}: </span><b>{e.text}</b></> : e.text}
        {!titel && <div style={{ marginTop: '.15rem' }}><Haken an={e.immer} onChange={(immer) => speichern({ immer })}><span className="leise" style={{ fontWeight: 500 }}>bei jedem Antwort-Vorschlag beachten</span></Haken></div>}</div>
      <div className="zeile" style={{ flexWrap: 'nowrap' }}><Knopf className="klein" art="leise" icon={Pencil} title="Ändern" onClick={() => setText(e.text)} /><Knopf className="klein" art="leise" icon={Trash2} title="Vergessen" onClick={weg} /></div>
    </div>
  )
}

function Gedaechtnis() {
  const [d, neu, fehler] = useDaten(() => get('/gedaechtnis'))
  const [text, setText] = useState('')
  const [angabe, setAngabe] = useState({ name: '', feld: 'Kreditorennr.', text: '' })
  const [laeuft, los] = useAktion()
  if (!d) return <Zustand fehler={fehler} neu={neu} />
  const lieferanten = {}
  d.lieferanten.forEach((e) => { (lieferanten[e.name] ||= []).push(e) })
  return (
    <>
      <Karte>
        <KartenTitel icon={NotebookPen} unter="Du kannst es auch einfach sagen: «Merk dir, Lumina gibt 2 % Skonto», «Was weisst du über Lumina?» oder «Vergiss das mit Lumina».">Das soll ich mir merken</KartenTitel>
        <div className="stapel">
          <form className="zeile" onSubmit={async (e) => { e.preventDefault(); if (text.trim() && await los(() => post('/gedaechtnis', { text }), 'Gemerkt')) { setText(''); neu() } }}>
            <input className="feld waechst" style={{ flexBasis: '18rem' }} value={text} onChange={(e) => setText(e.target.value)} placeholder="Ein Satz, zum Beispiel: Petra Muster ist bei Lumina für Rabatte zuständig" aria-label="Was soll ich mir merken?" />
            <Knopf art="haupt" type="submit" icon={Plus} laeuft={laeuft} disabled={!text.trim()}>Merken</Knopf>
          </form>
          {!d.notizen.length ? <p className="leise" style={{ margin: 0 }}>Noch keine Notizen. Ich nutze sie, wenn du mich etwas fragst oder ich dir eine Antwort auf eine Mail vorschlage.</p>
            : <div className="notizen">{d.notizen.map((e) => <Notiz key={e.id} e={e} neu={neu} />)}</div>}
        </div>
      </Karte>
      <Karte>
        <KartenTitel icon={Building2} unter="Füllt «Artikel eröffnen» und «Preisliste umwandeln» vor. Beim Herunterladen merke ich mir diese Angaben von selbst.">Angaben zu Lieferanten</KartenTitel>
        <div className="stapel">
          {Object.entries(lieferanten).map(([name, l]) => (
            <div key={name}><h3 className="unter-titel" style={{ marginBottom: '.2rem' }}>{name}</h3>
              <div className="notizen">{l.map((e) => <Notiz key={e.id} e={e} titel={`${e.feld}${e.zusatz ? ` (${e.zusatz})` : ''}`} neu={neu} />)}</div></div>
          ))}
          <Klapp titel="Angabe hinzufügen" icon={Plus} offen={!d.lieferanten.length}>
            <form className="raster raster-4" style={{ alignItems: 'end' }} onSubmit={async (e) => { e.preventDefault(); if (await los(() => post('/gedaechtnis', angabe), 'Gemerkt')) { setAngabe({ ...angabe, text: '' }); neu() } }}>
              <Feld titel="Lieferant"><input className="feld" value={angabe.name} onChange={(e) => setAngabe({ ...angabe, name: e.target.value })} /></Feld>
              <Feld titel="Angabe"><Auswahl wert={angabe.feld} optionen={d.felder.filter((f) => !f.startsWith('Nummer'))} onChange={(feld) => setAngabe({ ...angabe, feld })} /></Feld>
              <Feld titel="Wert"><input className="feld" value={angabe.text} onChange={(e) => setAngabe({ ...angabe, text: e.target.value })} /></Feld>
              <Knopf type="submit" icon={Plus} laeuft={laeuft} disabled={!angabe.name.trim() || !angabe.text.trim()}>Merken</Knopf>
            </form>
          </Klapp>
        </div>
      </Karte>
    </>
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
    if (await fragen({ titel: 'Alle Beispiele aus deinen Korrekturen vergessen?', text: 'Lieferanten-Spalten, Mail-Korrekturen und Antwort-Beispiele werden gelöscht. Deine Notizen oben bleiben. Das lässt sich nicht rückgängig machen.', ja: 'Beispiele vergessen', gefahr: true })
      && await los(() => post('/gelerntes/zuruecksetzen'), 'Die Beispiele sind gelöscht')) neu()
  }
  return (
    <div className="stapel">
      <Gedaechtnis />
      <Karte>
        <KartenTitel icon={Brain} unter="Was ich mir aus deinen Änderungen gemerkt habe. Alles bleibt auf diesem Laptop." rechts={<Knopf art="leise" icon={RotateCcw} onClick={alles}>Diese Beispiele vergessen</Knopf>}>Aus deinen Korrekturen gelernt</KartenTitel>
        <Reiter name="Gelerntes" aktiv={reiter} onChange={setReiter} reiter={[['profile', 'Spalten der Preislisten', FileSpreadsheet, d.anzahl.profile], ['mail', 'Mails', Mail, d.anzahl.mail], ['antwort', 'Antwort-Stil', PenLine, d.anzahl.antwort]]} />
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

const BEREICHE = [['aussehen', 'Aussehen', Palette], ['menue', 'Menü, Start', LayoutList], ['ausgabe', 'PowerPoint, PDF', Presentation], ['ich', 'Über mich', User], ['pms', 'PMs', Users], ['ki', 'Assistent', Bot], ['gelerntes', 'Gedächtnis', Brain]]
const PERSOENLICH = ['aussehen', 'menue', 'ausgabe', 'ich']
export default function Einstellungen() {
  const { farbe } = useThema()
  const p = useProfil()
  const [params, setParams] = useSearchParams()
  const wunsch = params.get('bereich') === 'anzeige' ? 'aussehen' : params.get('bereich')
  const bereich = BEREICHE.some(([k]) => k === wunsch) ? wunsch : 'aussehen'
  return (
    <div>
      <Kopf titel="Einstellungen" icon={Settings} farbe={farbe('einstellungen')} text={PERSOENLICH.includes(bereich) ? `Gilt nur für ${p.name && p.name !== 'Mein Profil' ? p.name : 'dich'}. Jede Änderung wird sofort gespeichert.` : 'Gilt für alle Personen auf diesem Laptop.'} />
      <Reiter name="Bereiche" aktiv={bereich} onChange={(k) => setParams({ bereich: k }, { replace: true })} reiter={BEREICHE} />
      {bereich === 'aussehen' && <Karte className="aussehen-karte"><AnzeigeWahl /></Karte>}
      {bereich === 'menue' && <MenueUndStart />}
      {bereich === 'ausgabe' && <Ausgabe />}
      {bereich === 'ich' && <Ich />}
      {bereich === 'pms' && <Pms />}
      {bereich === 'ki' && <Ki />}
      {bereich === 'gelerntes' && <Gelerntes />}
    </div>
  )
}
