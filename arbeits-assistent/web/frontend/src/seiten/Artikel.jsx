// Artikel eröffnen: Datenblätter und/oder Preisliste -> technische Daten, Titel, Kurzbeschreibung in eurem Format.
// Zuerst das, was zu prüfen ist; jeder Wert mit seiner Textstelle. Nichts wird erfunden.
import { useEffect, useRef, useState } from 'react'
import { AlertTriangle, Bot, Check, Download, FileText, ListChecks, Package, RotateCcw, Save, Table2, Trash2 } from 'lucide-react'
import { aufWarten, beispielDatei, del, get, herunterladen, hochladen, post } from '../api'
import {
  Ablage, Auswahl, Badge, Balken, DateiZeile, Feld, Hinweis, Karte, KartenTitel, Klapp, Knopf, Kopf, Laedt, Schalter, Schritte,
  useAktion, useBleibt, useDaten,
} from '../ui'
import Zuordnung from '../Zuordnung'
import { LISTEN_TYPEN } from './Preisliste'
import { n } from '../texte'
import { useThema } from '../anzeige'

const PLATZHALTER = ['Hersteller', 'Typ', 'Leistung', 'Lichtstrom', 'Farbtemperatur', 'CRI', 'Schutzart', 'Sockel', 'Dimmbar', 'Lebensdauer', 'Abmessungen', 'Gewicht', 'Energieeffizienzklasse']

function Zielformat({ ziel, setZiel, neu }) {
  const [laeuft, los] = useAktion()
  if (!ziel) return null
  return (
    <Klapp titel="Euer Excel-Format" unter={ziel.gespeichert ? `Gespeichert, ${ziel.spalten.length} Spalten` : 'Zurzeit Standardspalten – ihr könnt eure Vorlage hinterlegen'} icon={Table2}>
      <div className="stapel">
        <Ablage typen={['xlsx']} kompakt text="Eure Vorlagen-Excel hierher ziehen" unter="Die Überschriften der ersten Zeile werden übernommen."
          onDateien={async ([f]) => { const r = await los(() => hochladen('/artikel/vorlage', { datei: f })); if (r) setZiel({ ...ziel, ...r, neu: true }) }} />
        <div className="raster raster-4">
          {ziel.spalten.map((s) => <Feld key={s} titel={s}><Auswahl wert={ziel.zuordnung[s] || ''} leer="– leer –" optionen={ziel.zielfelder} onChange={(v) => setZiel({ ...ziel, zuordnung: { ...ziel.zuordnung, [s]: v || null } })} /></Feld>)}
        </div>
        <div className="zeile">
          <Knopf icon={Save} laeuft={laeuft} onClick={async () => { if (await los(() => post('/artikel/zielformat', { spalten: ziel.spalten, zuordnung: ziel.zuordnung }), 'Format gespeichert')) neu() }}>Format speichern</Knopf>
          {ziel.gespeichert && <Knopf art="gefahr" icon={Trash2} onClick={async () => { if (await los(() => del('/artikel/zielformat'), 'Wieder Standardspalten')) neu() }}>Zurück auf Standardspalten</Knopf>}
        </div>
      </div>
    </Klapp>
  )
}

function Regeln({ ziel, setZiel, geaendert }) {
  const [titel, setTitel] = useState(ziel?.titel || '')
  const [beschr, setBeschr] = useState(ziel?.beschreibung || '')
  useEffect(() => { setTitel(ziel?.titel || ''); setBeschr(ziel?.beschreibung || '') }, [ziel?.titel, ziel?.beschreibung])
  const [, los] = useAktion()
  const speichern = async (o, text) => { const r = await los(() => post('/artikel/regeln', o), text); if (r) { setZiel((z) => ({ ...z, ...r })); geaendert() } }
  const wennNeu = () => { if (titel !== ziel?.titel || beschr !== ziel?.beschreibung) speichern({ titel, beschreibung: beschr }, 'Regeln gespeichert') }
  return (
    <Klapp titel="Aufbau von Titel und Kurzbeschreibung" unter="Aus welchen Angaben sie zusammengesetzt werden" icon={ListChecks}>
      <div className="stapel">
        <p className="leise" style={{ margin: 0 }}>Wörter in geschweiften Klammern werden durch den Wert ersetzt, z.B. <code>{'{Leistung}'}</code> durch «36 W». Was in <code>[ ]</code> steht, fällt weg, wenn der Wert fehlt.</p>
        <div className="badges">{PLATZHALTER.map((p) => <code key={p}>{`{${p}}`}</code>)}</div>
        <Feld titel="Titel"><input className="feld" value={titel} onChange={(e) => setTitel(e.target.value)} onBlur={wennNeu} /></Feld>
        <Feld titel="Kurzbeschreibung"><textarea className="feld" rows={3} value={beschr} onChange={(e) => setBeschr(e.target.value)} onBlur={wennNeu} /></Feld>
        <div><Knopf icon={RotateCcw} onClick={() => speichern({ zuruecksetzen: true }, 'Standard wiederhergestellt')}>Standard wiederherstellen</Knopf></div>
      </div>
    </Klapp>
  )
}

function Werte({ felder, korrektur, setKorrektur, name }) {
  return (
    <div className="tabelle-huelle" style={{ maxHeight: 'none' }}>
      <table className="tabelle" aria-label={name}>
        <thead><tr><th scope="col"><span>Angabe</span></th><th scope="col" style={{ width: '34%' }}><span>Wert (änderbar)</span></th><th scope="col"><span>Gefunden in</span></th></tr></thead>
        <tbody>
          {felder.map((f) => (
            <tr key={f.feld} className={f.sicherheit === 'unsicher' ? 'gelb' : ''}>
              <td className="fett">{f.feld}</td>
              <td><input className="zelle" aria-label={f.feld} defaultValue={korrektur?.[f.feld] ?? f.wert} key={`${f.feld}-${f.wert}`} placeholder="nicht gefunden"
                onBlur={(e) => { if (e.target.value.trim() !== (f.wert || '')) setKorrektur(f.feld, e.target.value) }} /></td>
              <td>{f.herkunft === 'manuell' ? <span className="leise">von dir eingetragen</span> : f.herkunft ? <>{f.herkunft}{f.hinweis && <span className="leise">: {f.hinweis}</span>}</> : <span className="leise">–</span>}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function ArtikelKarte({ a, korrektur, setKorrektur, text, setText }) {
  const unsicher = a.felder.filter((f) => f.sicherheit === 'unsicher')
  const fehlt = a.felder.filter((f) => !f.wert)
  const gut = a.felder.filter((f) => f.wert && f.sicherheit !== 'unsicher')
  return (
    <Karte als="section" aria-label={a.name}>
      <KartenTitel icon={FileText} rechts={<div className="badges">
        <Badge farbe="gruen" icon={Check}>{n(gut.length, 'Wert', 'Werte')} sicher</Badge>
        {unsicher.length > 0 && <Badge farbe="gelb" icon={AlertTriangle}>{unsicher.length} zu prüfen</Badge>}
        {fehlt.length > 0 && <Badge>{fehlt.length} nicht gefunden</Badge>}
      </div>}>{a.name.replace(/\.pdf$/i, '').replace(/_/g, ' ')}</KartenTitel>
      <div className="stapel">
        {unsicher.length > 0 && <div><h3 className="unter-titel">Bitte prüfen</h3><Werte felder={unsicher} korrektur={korrektur} setKorrektur={setKorrektur} name="Unsichere Werte" /></div>}
        <Feld titel="Titel" rechts={a.titel_unsicher && <Badge farbe="gelb" icon={AlertTriangle}>enthält unsichere Werte</Badge>}><input className="feld" value={text?.titel ?? a.titel} onChange={(e) => setText({ ...text, titel: e.target.value })} /></Feld>
        <Feld titel="Kurzbeschreibung" rechts={a.beschreibung_unsicher && <Badge farbe="gelb" icon={AlertTriangle}>enthält unsichere Werte</Badge>}><textarea className="feld" rows={3} value={text?.beschreibung ?? a.beschreibung} onChange={(e) => setText({ ...text, beschreibung: e.target.value })} /></Feld>
        <Klapp titel={`Alle Angaben ansehen (${gut.length + fehlt.length})`} unter="Mit der Textstelle aus dem Datenblatt" icon={ListChecks}><Werte felder={[...gut, ...fehlt]} korrektur={korrektur} setKorrektur={setKorrektur} name="Alle Angaben" /></Klapp>
      </div>
    </Karte>
  )
}

export default function Artikel() {
  const { farbe } = useThema()
  const [ziel, neuZiel, , setZiel] = useDaten(() => get('/artikel/zielformat'))
  const [blaetter, setBlaetter] = useBleibt('artikel-blaetter', [])         // [{id, name, size}]
  const [preisDatei, setPreisDatei] = useBleibt('artikel-preisdatei', null)
  const [preisInfo, setPreisInfo] = useBleibt('artikel-preisinfo', null)
  const [preisAuswahl, setPreisAuswahl] = useBleibt('artikel-preisauswahl', null)
  const [ohne, setOhne] = useBleibt('artikel-ohne', null)
  const [korrekturen, setKorrekturen] = useBleibt('artikel-korrekturen', {})
  const [texte, setTexte] = useBleibt('artikel-texte', {})
  const [erg, setErg] = useBleibt('artikel-erg', null)
  const [geladen, setGeladen] = useBleibt('artikel-geladen', false)
  const [kiStand, setKiStand] = useState(null)
  const [nr, setNr] = useState(0)
  const [laeuft, los] = useAktion()
  const t = useRef(null)

  const anfrage = () => ({ datenblaetter: blaetter.map((b) => b.id), preisliste: preisAuswahl, ohne_datenblatt: ohne ?? !blaetter.length, korrekturen, texte })
  useEffect(() => {
    if (!blaetter.length && !preisAuswahl) { setErg(null); return undefined }
    clearTimeout(t.current)
    t.current = setTimeout(async () => {
      try { setErg(await post('/artikel/zusammenstellen', anfrage())) } catch (e) { setErg({ fehler: e.message }) }
    }, 250)
    return () => clearTimeout(t.current)
  }, [JSON.stringify(blaetter), JSON.stringify(preisAuswahl), ohne, JSON.stringify(korrekturen), nr, ziel?.titel, ziel?.beschreibung]) // eslint-disable-line react-hooks/exhaustive-deps

  const blattLesen = async (liste) => {
    setGeladen(false)
    for (const f of liste) {
      const r = await los(() => hochladen('/artikel/datenblatt', { datei: f }))
      if (r) setBlaetter((b) => [...b, { id: r.id, name: r.name, size: f.size }])
    }
  }
  const preisLesen = async (f) => {
    setPreisDatei({ name: f.name })
    const r = await los(() => hochladen('/tabelle/lesen', { datei: f }))
    if (r) setPreisInfo(r); else setPreisDatei(null)
  }
  const beispiel = async () => {
    const d = await Promise.all(['datenblatt', 'datenblatt2', 'preisliste_artikel'].map((k) => los(() => beispielDatei(k))))
    if (d.every(Boolean)) { preisLesen(d[2]); blattLesen(d.slice(0, 2)) }
  }
  const kiSuchen = async () => {
    setKiStand({ anteil: 0, text: 'Die KI liest die Datenblätter …' })
    const r = await los(async () => aufWarten(await post('/artikel/ki', anfrage()), setKiStand), 'Die KI ist fertig. Ihre Werte sind gelb markiert.')
    setKiStand(null)
    if (r) setNr((x) => x + 1)
  }
  const alles = () => { setBlaetter([]); setPreisDatei(null); setPreisInfo(null); setPreisAuswahl(null); setKorrekturen({}); setTexte({}); setErg(null); setGeladen(false); setOhne(null) }

  const fehlend = erg?.artikel?.filter((a) => a.fehlend).length || 0
  const schritt = geladen ? 2 : erg?.artikel?.length ? 1 : 0
  return (
    <div>
      <Kopf titel="Artikel eröffnen" icon={Package} farbe={farbe('artikel')} hilfe="artikel" text="Aus Datenblättern werden technische Daten, Titel und Kurzbeschreibung – fertig ausgefüllt in eurem Format.">
        {(blaetter.length > 0 || preisDatei) && <Knopf icon={RotateCcw} onClick={alles}>Neu beginnen</Knopf>}
      </Kopf>
      <Schritte aktiv={schritt} erledigt={geladen ? 3 : schritt} />
      <div className="stapel">
        <div className="raster raster-2">
          <section aria-label="Datenblätter">
            <h2 className="unter-titel">Datenblätter</h2>
            <Ablage typen={['pdf']} mehrere kompakt={blaetter.length > 0} text={blaetter.length ? 'Weitere Datenblätter' : 'Datenblätter hierher ziehen'} dateien={blaetter} beispiel={!blaetter.length && !preisDatei ? beispiel : undefined}
              entfernen={(i) => setBlaetter((b) => b.filter((_, j) => j !== i))} onDateien={blattLesen} />
          </section>
          <section aria-label="Preisliste">
            <h2 className="unter-titel">Preisliste dazu <span className="sehr-leise">(freiwillig – für Artikelnummer, EAN und Preis)</span></h2>
            {!preisDatei ? <Ablage typen={LISTEN_TYPEN} kompakt={blaetter.length > 0} text="Preisliste hierher ziehen" onDateien={([f]) => preisLesen(f)} />
              : <DateiZeile name={preisDatei.name} laeuft={!preisInfo} info={preisInfo ? n(preisInfo.zeilen, 'Zeile', 'Zeilen') : 'wird gelesen …'} entfernen={() => { setPreisDatei(null); setPreisInfo(null); setPreisAuswahl(null) }} />}
            {preisInfo?.leer && <Hinweis art="warnung">In der Preisliste habe ich keine Tabelle erkannt.</Hinweis>}
            {preisInfo && !preisInfo.leer && preisInfo.hinweis && <Hinweis art="warnung">{preisInfo.hinweis}</Hinweis>}
          </section>
        </div>
        {laeuft && !kiStand && <Laedt text="Wird gelesen …" />}
        {erg?.fehler && <Hinweis art="fehler">{erg.fehler}</Hinweis>}
        {erg?.artikel && !erg.artikel.length && <Hinweis>Noch keine Artikel gefunden.</Hinweis>}
        {erg?.artikel?.length > 0 && (
          <>
            <Karte className="ergebnis">
              <div className="ergebnis-text">
                <span className={`ergebnis-icon ${erg.unsicher ? 'gelb' : ''}`} aria-hidden="true">{erg.unsicher ? <AlertTriangle size={28} /> : <Check size={30} strokeWidth={3} />}</span>
                <div><h2>{n(erg.artikel.length, 'Artikel', 'Artikel')} vorbereitet</h2>
                  <p>{n(erg.felder_gefunden, 'Wert', 'Werte')} gefunden{erg.unsicher ? <>, davon <b>{erg.unsicher} bitte prüfen</b> (gelb, auch in der Excel).</> : ', alle eindeutig.'}</p></div>
              </div>
              <Knopf art="haupt" className="gross" icon={Download} laeuft={laeuft} onClick={async () => { if (await los(() => herunterladen('/artikel/excel', { ...anfrage(), zielformat: ziel }, 'Artikeleroeffnung.xlsx'), 'Excel gespeichert – im Ordner «Downloads»')) setGeladen(true) }}>Excel herunterladen</Knopf>
            </Karte>
            {erg.ohne_datenblatt > 0 && <Schalter an={ohne ?? !blaetter.length} onChange={setOhne}>Auch {n(erg.ohne_datenblatt, 'Artikel', 'Artikel')} aus der Preisliste ohne Datenblatt übernehmen</Schalter>}
            {fehlend > 0 && (kiStand
              ? <Karte><div className="leise" style={{ marginBottom: '.6rem' }}>{kiStand.text}</div><Balken anteil={kiStand.anteil} name="KI liest Datenblätter" /></Karte>
              : <div className="zeile"><Knopf icon={Bot} onClick={kiSuchen}>Fehlende Angaben mit der KI suchen</Knopf><span className="leise">dauert etwa 1–2 Minuten pro Datenblatt</span></div>)}
            {erg.artikel.map((a) => (
              <ArtikelKarte key={a.name} a={a} korrektur={korrekturen[a.name]} setKorrektur={(feld, wert) => setKorrekturen((k) => ({ ...k, [a.name]: { ...(k[a.name] || {}), [feld]: wert } }))}
                text={texte[a.name]} setText={(x) => setTexte((tx) => ({ ...tx, [a.name]: x }))} />
            ))}
          </>
        )}
        <section className="stapel" style={{ gap: '.7rem' }} aria-label="Einstellungen für die Artikeleröffnung">
          {preisInfo && !preisInfo.leer && <Klapp titel="Spalten der Preisliste" unter={preisInfo.name} icon={Table2}><Zuordnung dateiId={preisInfo.id} roh={preisInfo.roh} bisher={preisAuswahl} onChange={setPreisAuswahl} /></Klapp>}
          <Zielformat ziel={ziel} setZiel={setZiel} neu={neuZiel} />
          <Regeln ziel={ziel} setZiel={setZiel} geaendert={() => setNr((x) => x + 1)} />
        </section>
      </div>
    </div>
  )
}
