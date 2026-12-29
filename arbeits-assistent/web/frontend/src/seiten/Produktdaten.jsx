// Produktdaten aus Datenblättern (und Preisliste): Titel, Kurzbeschreibung und technische Daten als Excel in eurem Format.
// Zuerst das, was zu prüfen ist; jeder Wert mit seiner Textstelle. Nichts wird erfunden.
import { useEffect, useRef, useState } from 'react'
import { AlertTriangle, Bot, Check, Download, FileText, ListChecks, RotateCcw, Save, Table2, Trash2 } from 'lucide-react'
import { aufWarten, del, get, herunterladen, hochladen, post } from '../api'
import {
  Ablage, Auswahl, Badge, Balken, Feld, Hinweis, Karte, KartenTitel, Klapp, Knopf, Leer, Schalter, useAktion, useBleibt, useDaten,
} from '../ui'
import { n } from '../texte'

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

export default function Produktdaten({ blaetter, preisAuswahl, setGeladen }) {
  const [ziel, neuZiel, , setZiel] = useDaten(() => get('/artikel/zielformat'))
  const [ohne, setOhne] = useBleibt('artikel-ohne-daten', false)
  const [korrekturen, setKorrekturen] = useBleibt('artikel-korrekturen', {})
  const [texte, setTexte] = useBleibt('artikel-texte', {})
  const [erg, setErg] = useBleibt('artikel-erg', null)
  const [kiStand, setKiStand] = useState(null)
  const [nr, setNr] = useState(0)
  const [laeuft, los] = useAktion()
  const t = useRef(null)

  const anfrage = () => ({ datenblaetter: blaetter.map((b) => b.id), preisliste: preisAuswahl, ohne_datenblatt: ohne, korrekturen, texte })
  useEffect(() => {
    if (!blaetter.length) { setErg(null); return undefined }
    clearTimeout(t.current)
    t.current = setTimeout(async () => {
      try { setErg(await post('/artikel/zusammenstellen', anfrage())) } catch (e) { setErg({ fehler: e.message }) }
    }, 250)
    return () => clearTimeout(t.current)
  }, [JSON.stringify(blaetter), JSON.stringify(preisAuswahl), ohne, JSON.stringify(korrekturen), nr, ziel?.titel, ziel?.beschreibung]) // eslint-disable-line react-hooks/exhaustive-deps

  const kiSuchen = async () => {
    setKiStand({ anteil: 0, text: 'Die KI liest die Datenblätter …' })
    const r = await los(async () => aufWarten(await post('/artikel/ki', anfrage()), setKiStand), 'Die KI ist fertig. Ihre Werte sind gelb markiert.')
    setKiStand(null)
    if (r) setNr((x) => x + 1)
  }
  const fehlend = erg?.artikel?.filter((a) => a.fehlend).length || 0
  if (!blaetter.length) return <Karte><Leer icon={FileText} titel="Dafür braucht es Datenblätter">Zieh oben rechts ein oder mehrere Datenblätter (PDF) hinein. Daraus werden Titel, Kurzbeschreibung und technische Daten.</Leer></Karte>
  return (
    <>
      {erg?.fehler && <Hinweis art="fehler">{erg.fehler}</Hinweis>}
      {erg?.artikel && !erg.artikel.length && <Hinweis>Noch keine Artikel gefunden.</Hinweis>}
      {erg?.artikel?.length > 0 && (
        <>
          <Karte className="ergebnis">
            <div className="ergebnis-text">
              <span className={`ergebnis-icon ${erg.unsicher ? 'gelb' : ''}`} aria-hidden="true">{erg.unsicher ? <AlertTriangle size={28} /> : <Check size={30} strokeWidth={3} />}</span>
              <div><h2>{n(erg.artikel.length, 'Artikel', 'Artikel')} mit Produktdaten</h2>
                <p>{n(erg.felder_gefunden, 'Wert', 'Werte')} gefunden{erg.unsicher ? <>, davon <b>{erg.unsicher} bitte prüfen</b> (gelb, auch in der Excel).</> : ', alle eindeutig.'}</p></div>
            </div>
            <Knopf art="haupt" className="gross" icon={Download} laeuft={laeuft} onClick={async () => { if (await los(() => herunterladen('/artikel/excel', { ...anfrage(), zielformat: ziel }, 'Produktdaten.xlsx'), 'Excel gespeichert – im Ordner «Downloads»')) setGeladen(true) }}>Produktdaten herunterladen</Knopf>
          </Karte>
          {erg.ohne_datenblatt > 0 && <Schalter an={ohne} onChange={setOhne}>Auch {n(erg.ohne_datenblatt, 'Artikel', 'Artikel')} aus der Preisliste ohne Datenblatt übernehmen</Schalter>}
          {fehlend > 0 && (kiStand
            ? <Karte><div className="leise" style={{ marginBottom: '.6rem' }}>{kiStand.text}</div><Balken anteil={kiStand.anteil} name="KI liest Datenblätter" /></Karte>
            : <div className="zeile"><Knopf icon={Bot} onClick={kiSuchen}>Fehlende Angaben mit der KI suchen</Knopf><span className="leise">dauert etwa 1–2 Minuten pro Datenblatt</span></div>)}
          {erg.artikel.slice(0, 40).map((a) => (
            <ArtikelKarte key={a.name} a={a} korrektur={korrekturen[a.name]} setKorrektur={(feld, wert) => setKorrekturen((k) => ({ ...k, [a.name]: { ...(k[a.name] || {}), [feld]: wert } }))}
              text={texte[a.name]} setText={(x) => setTexte((tx) => ({ ...tx, [a.name]: x }))} />
          ))}
          {erg.artikel.length > 40 && <Hinweis>Hier siehst du die ersten 40. In der Excel sind alle {erg.artikel.length}.</Hinweis>}
        </>
      )}
      <section className="stapel" style={{ gap: '.7rem' }} aria-label="Einstellungen für die Produktdaten">
        <Zielformat ziel={ziel} setZiel={setZiel} neu={neuZiel} />
        <Regeln ziel={ziel} setZiel={setZiel} geaendert={() => setNr((x) => x + 1)} />
      </section>
    </>
  )
}
