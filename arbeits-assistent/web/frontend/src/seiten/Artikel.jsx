// Artikel eröffnen: Datenblätter und/oder Preisliste -> technische Daten, Titel, Kurzbeschreibung im Zielformat.
// Unsichere Werte sind markiert, nichts wird erfunden.
import { useEffect, useRef, useState } from 'react'
import { AlertTriangle, Bot, Check, Download, FileText, ListChecks, Package, RotateCcw, Save, SlidersHorizontal, Table2, Trash2, X } from 'lucide-react'
import { aufWarten, del, get, herunterladen, hochladen, post } from '../api'
import {
  Ablage, Auswahl, Badge, Balken, Feld, Hinweis, Karte, Kennzahlen, Klapp, Knopf, Kopf, Laedt, Schalter, Schritte,
  useAktion, useDaten,
} from '../ui'
import Zuordnung from '../Zuordnung'
import { useThema } from '../Layout'

const SICHERHEIT_FARBE = { sicher: 'gruen', unsicher: 'gelb', manuell: 'blau' }

function Zielformat({ ziel, setZiel, neu }) {
  const [laeuft, los] = useAktion()
  if (!ziel) return null
  return (
    <Klapp titel={`Zielformat (Vorlagen-Excel) · ${ziel.gespeichert ? `gespeichert: ${ziel.spalten.length} Spalten` : 'Standardspalten'}`} icon={Table2}>
      <Ablage typen={['xlsx']} kompakt text="Vorlagen-Excel hierher ziehen" unter="Die Spalten der ersten Zeile werden übernommen"
        onDateien={async ([f]) => { const r = await los(() => hochladen('/artikel/vorlage', { datei: f })); if (r) setZiel({ ...ziel, ...r, neu: true }) }} />
      <div className="raster raster-4" style={{ marginTop: 14 }}>
        {ziel.spalten.map((s) => (
          <Feld key={s} titel={s}>
            <Auswahl wert={ziel.zuordnung[s] || ''} leer="— leer —" optionen={ziel.zielfelder}
              onChange={(v) => setZiel({ ...ziel, zuordnung: { ...ziel.zuordnung, [s]: v || null } })} />
          </Feld>
        ))}
      </div>
      <div className="zeile" style={{ marginTop: 14 }}>
        <Knopf icon={Save} laeuft={laeuft} onClick={async () => { if (await los(() => post('/artikel/zielformat', { spalten: ziel.spalten, zuordnung: ziel.zuordnung }), 'Zielformat gespeichert')) neu() }}>Als Zielformat speichern</Knopf>
        {ziel.gespeichert && <Knopf art="gefahr" icon={Trash2} onClick={async () => { if (await los(() => del('/artikel/zielformat'))) neu() }}>Gespeichertes Zielformat entfernen</Knopf>}
      </div>
    </Klapp>
  )
}

function Regeln({ ziel, setZiel, geaendert }) {
  const [titel, setTitel] = useState(ziel?.titel || '')
  const [beschr, setBeschr] = useState(ziel?.beschreibung || '')
  useEffect(() => { setTitel(ziel?.titel || ''); setBeschr(ziel?.beschreibung || '') }, [ziel?.titel, ziel?.beschreibung])
  const speichern = async (o) => { const r = await post('/artikel/regeln', o); setZiel((z) => ({ ...z, ...r })); geaendert() }
  return (
    <Klapp titel="Regeln für Titel und Kurzbeschreibung" icon={ListChecks}>
      <div className="sehr-leise">Platzhalter {'{Feld}'}, z.B. {'{Hersteller}'}, {'{Typ}'}, {'{Leistung}'}, {'{Lichtstrom}'}, {'{Farbtemperatur}'}, {'{CRI}'}, {'{Schutzart}'}, {'{Sockel}'}, {'{Dimmbar}'}, {'{Lebensdauer}'}, {'{Abmessungen}'}, {'{Gewicht}'}, {'{Energieeffizienzklasse}'}. Teile in [ ] fallen weg, wenn ein Wert darin fehlt.</div>
      <div className="spalte" style={{ marginTop: 12 }}>
        <Feld titel="Titel"><input className="feld" value={titel} onChange={(e) => setTitel(e.target.value)} onBlur={() => speichern({ titel, beschreibung: beschr })} /></Feld>
        <Feld titel="Kurzbeschreibung"><textarea className="feld" rows={3} value={beschr} onChange={(e) => setBeschr(e.target.value)} onBlur={() => speichern({ titel, beschreibung: beschr })} /></Feld>
        <div><Knopf className="klein" icon={RotateCcw} onClick={() => speichern({ zuruecksetzen: true })}>Standardregeln wiederherstellen</Knopf></div>
      </div>
    </Klapp>
  )
}

function ArtikelKarte({ a, korrektur, setKorrektur, text, setText }) {
  const unsicher = a.felder.filter((f) => f.sicherheit === 'unsicher').length
  const gefunden = a.felder.filter((f) => f.wert).length
  return (
    <Karte>
      <div className="badges">
        <Badge icon={FileText}>{a.name}</Badge>
        <Badge farbe="gruen" icon={Check}>{gefunden - unsicher} sicher</Badge>
        {unsicher > 0 && <Badge farbe="gelb" icon={AlertTriangle}>{unsicher} unsicher</Badge>}
      </div>
      <div className="tabelle-huelle" style={{ marginTop: 12, maxHeight: 420 }}>
        <table className="tabelle">
          <thead><tr><th>Feld</th><th style={{ width: '32%' }}>Wert</th><th>Sicherheit</th><th>Herkunft</th><th>Textstelle / Hinweis</th></tr></thead>
          <tbody>
            {a.felder.map((f) => (
              <tr key={f.feld} className={f.sicherheit === 'unsicher' ? 'gelb' : ''}>
                <td className="fett">{f.feld}</td>
                <td><input className="zelle" defaultValue={korrektur?.[f.feld] ?? f.wert} key={`${f.feld}-${f.wert}`}
                  onBlur={(e) => { if (e.target.value.trim() !== (f.wert || '')) setKorrektur(f.feld, e.target.value) }} /></td>
                <td>{f.sicherheit && <Badge farbe={SICHERHEIT_FARBE[f.sicherheit]}>{f.sicherheit}</Badge>}</td>
                <td className="sehr-leise">{f.herkunft}</td>
                <td className="sehr-leise">{f.hinweis}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="spalte" style={{ marginTop: 14 }}>
        <Feld titel="Titel"><input className="feld" value={text?.titel ?? a.titel} onChange={(e) => setText({ ...text, titel: e.target.value })} /></Feld>
        <Feld titel="Kurzbeschreibung"><textarea className="feld" rows={3} value={text?.beschreibung ?? a.beschreibung} onChange={(e) => setText({ ...text, beschreibung: e.target.value })} /></Feld>
        {(a.titel_unsicher || a.beschreibung_unsicher) && <div><Badge farbe="gelb" icon={AlertTriangle}>enthält unsichere Werte</Badge></div>}
      </div>
    </Karte>
  )
}

export default function Artikel() {
  const { farbe } = useThema()
  const [ziel, neuZiel, , setZiel] = useDaten(() => get('/artikel/zielformat'))
  const [blaetter, setBlaetter] = useState([])         // [{id, name, size}]
  const [preisDatei, setPreisDatei] = useState(null)
  const [preisInfo, setPreisInfo] = useState(null)
  const [preisAuswahl, setPreisAuswahl] = useState(null)
  const [ohne, setOhne] = useState(null)
  const [korrekturen, setKorrekturen] = useState({})
  const [texte, setTexte] = useState({})
  const [erg, setErg] = useState(null)
  const [kiStand, setKiStand] = useState(null)
  const [nr, setNr] = useState(0)
  const [heruntergeladen, setHeruntergeladen] = useState(false)
  const [laeuft, los] = useAktion()
  const t = useRef(null)

  const anfrage = () => ({ datenblaetter: blaetter.map((b) => b.id), preisliste: preisAuswahl,
    ohne_datenblatt: ohne ?? !blaetter.length, korrekturen, texte })

  useEffect(() => {
    if (!blaetter.length && !preisAuswahl) { setErg(null); return undefined }
    clearTimeout(t.current)
    t.current = setTimeout(async () => {
      try { setErg(await post('/artikel/zusammenstellen', anfrage())) } catch (e) { setErg({ fehler: e.message }) }
    }, 250)
    return () => clearTimeout(t.current)
  }, [JSON.stringify(blaetter), JSON.stringify(preisAuswahl), ohne, JSON.stringify(korrekturen), nr, ziel?.titel, ziel?.beschreibung]) // eslint-disable-line react-hooks/exhaustive-deps

  const kiSuchen = async () => {
    setKiStand({ anteil: 0, text: 'KI liest die Datenblätter …' })
    const r = await los(async () => aufWarten(await post('/artikel/ki', anfrage()), setKiStand))
    setKiStand(null)
    if (r) setNr((n) => n + 1)
  }

  const fehlend = erg?.artikel?.filter((a) => a.fehlend).length || 0
  const schritt = heruntergeladen ? 2 : erg?.artikel?.length ? 1 : 0
  return (
    <div>
      <Kopf titel="Artikeleröffnung" icon={Package} farbe={farbe('artikel')}
        text="Datenblätter und/oder Preisliste hineinziehen: technische Daten, Titel und Kurzbeschreibung im Zielformat. Unsichere Werte sind markiert, nichts wird erfunden." />
      <Schritte aktiv={schritt} erledigt={heruntergeladen ? 3 : schritt} />
      <div className="raster raster-2">
        <div>
          <div className="feld-titel" style={{ marginBottom: 8 }}>Datenblätter (PDF)</div>
          <Ablage typen={['pdf']} mehrere text="Datenblätter hierher ziehen" dateien={blaetter}
            entfernen={(i) => setBlaetter((b) => b.filter((_, j) => j !== i))}
            onDateien={async (liste) => {
              for (const f of liste) {
                const r = await los(() => hochladen('/artikel/datenblatt', { datei: f }))
                if (r) setBlaetter((b) => [...b, { id: r.id, name: r.name, size: f.size }])
              }
            }} />
        </div>
        <div>
          <div className="feld-titel" style={{ marginBottom: 8 }}>Preisliste (optional, PDF oder Excel)</div>
          {!preisDatei ? (
            <Ablage typen={['pdf', 'xlsx']} text="Preisliste hierher ziehen" onDateien={async ([f]) => {
              setPreisDatei(f)
              const r = await los(() => hochladen('/tabelle/lesen', { datei: f }))
              if (r) setPreisInfo(r); else setPreisDatei(null)
            }} />
          ) : (
            <div className="datei"><Table2 size={18} style={{ color: 'var(--akzent-text)' }} /><span className="name">{preisDatei.name}</span>
              <Knopf art="leise" className="klein rund" icon={X} onClick={() => { setPreisDatei(null); setPreisInfo(null); setPreisAuswahl(null) }} aria-label="Entfernen" /></div>
          )}
          {preisInfo?.leer && <Hinweis art="warnung">In der Preisliste wurde keine Tabelle erkannt.</Hinweis>}
          {preisInfo && !preisInfo.leer && preisInfo.hinweis && <Hinweis art="warnung">{preisInfo.hinweis}</Hinweis>}
        </div>
      </div>
      <div className="abstand" />
      {preisInfo && !preisInfo.leer && (
        <div style={{ marginBottom: 12 }}>
          <Klapp titel={`Preisliste: ${preisInfo.name} · Spaltenzuordnung`} icon={SlidersHorizontal}>
            <Zuordnung dateiId={preisInfo.id} titel="Spaltenzuordnung Preisliste" onChange={setPreisAuswahl} />
          </Klapp>
        </div>
      )}
      <Zielformat ziel={ziel} setZiel={setZiel} neu={neuZiel} />
      <div style={{ marginTop: 12 }}><Regeln ziel={ziel} setZiel={setZiel} geaendert={() => setNr((n) => n + 1)} /></div>
      {laeuft && !kiStand && <Laedt />}
      {erg?.fehler && <Hinweis art="fehler">{erg.fehler}</Hinweis>}
      {erg?.artikel && (
        <>
          <div className="abstand" />
          {erg.ohne_datenblatt > 0 && (
            <div style={{ marginBottom: 14 }}>
              <Schalter an={ohne ?? !blaetter.length} onChange={setOhne}>Auch {erg.ohne_datenblatt} Artikel der Preisliste ohne Datenblatt übernehmen</Schalter>
            </div>
          )}
          {fehlend > 0 && (kiStand
            ? <Karte><div className="leise" style={{ marginBottom: 8 }}>{kiStand.text}</div><Balken anteil={kiStand.anteil} /></Karte>
            : <Knopf icon={Bot} onClick={kiSuchen}>Fehlende Felder mit KI suchen ({fehlend} Datenblatt/Datenblätter, grosses Modell, ca. 1–2 Min. pro Datenblatt)</Knopf>)}
          {!erg.artikel.length ? <Hinweis>Keine Artikel gefunden.</Hinweis> : (
            <>
              <div className="abstand" />
              <Kennzahlen liste={[['Artikel', erg.artikel.length], ['Unsichere Werte', erg.unsicher, 'Gelb in der Excel, bitte prüfen'], ['Felder gefunden', erg.felder_gefunden]]} />
              <div className="spalte" style={{ gap: 18 }}>
                {erg.artikel.map((a) => (
                  <ArtikelKarte key={a.name} a={a} korrektur={korrekturen[a.name]}
                    setKorrektur={(feld, wert) => setKorrekturen((k) => ({ ...k, [a.name]: { ...(k[a.name] || {}), [feld]: wert } }))}
                    text={texte[a.name]} setText={(x) => setTexte((tx) => ({ ...tx, [a.name]: x }))} />
                ))}
              </div>
              <div className="abstand" />
              <Knopf art="haupt" className="gross" icon={Download} laeuft={laeuft}
                onClick={async () => { if (await los(() => herunterladen('/artikel/excel', { ...anfrage(), zielformat: ziel }, 'Artikeleroeffnung.xlsx').then(() => true))) setHeruntergeladen(true) }}>
                Excel im Zielformat herunterladen
              </Knopf>
            </>
          )}
        </>
      )}
    </div>
  )
}
