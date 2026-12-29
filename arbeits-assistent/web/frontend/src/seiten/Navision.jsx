// Excel für das Artikelerfassungsjournal in Navision: gemeinsame Angaben, Tabelle zum Prüfen und Ändern, Download
import { useEffect, useMemo, useRef, useState } from 'react'
import { AlertTriangle, Check, Download, GraduationCap, Maximize2, RotateCcw, Save, Table2, Trash2, X } from 'lucide-react'
import { del, get, hochladen, herunterladen, post } from '../api'
import {
  Ablage, Badge, Feld, Fenster, Haken, Hinweis, Karte, KartenTitel, Klapp, Knopf, Laedt, Reiter, Schalter, Segmente, Suchfeld, useAktion, useBleibt,
} from '../ui'
import { Anleitung } from './Preisliste'
import { n } from '../texte'

const SCHRITTE = [
  ['Excel importieren', 'In Navision: Artikel & Lager › Artikel erfassen/anlegen › Excel-Import, dann die Datei aus «Downloads» wählen.'],
  ['Prüfen lassen', 'Navision kontrolliert jede Zeile: Ein grünes Häkchen in Spalte 2 heisst in Ordnung, Fehlendes wird markiert.'],
  ['Artikel anlegen', 'Mit F11 werden die Artikel angelegt. Nummer und Nummer 2 vergibt Navision selbst, darum bleiben sie leer.'],
]
const IMMER = ['vorlage', 'mpn', 'bez1', 'bez2', 'ean', 'einheit', 'ek', 'kreditor']       // diese Spalten sieht man immer
const SEITE = 50

function Zelle({ z, s, setzen, breite }) {
  const wert = z.werte[s.feld] || ''
  const fehlt = z.fehlt.includes(s.name)
  if (s.feld === 'einheit') {
    return (
      <td className={fehlt ? 'fehlt' : ''}>
        <select className="zelle" aria-label={`${s.name}, ${z.name}`} value={['Stk', 'Pack'].includes(wert) ? wert : ''} onChange={(e) => setzen(z.id, 'einheit', e.target.value)}>
          {!['Stk', 'Pack'].includes(wert) && <option value="">wählen …</option>}<option>Stk</option><option>Pack</option>
        </select>
      </td>
    )
  }
  if (s.feld === 'menge' && z.werte.einheit !== 'Pack') return <td className="sehr-leise">nur bei Pack</td>
  return (
    <td className={fehlt ? 'fehlt' : ''}>
      <input className={`zelle ${['bez1', 'bez2'].includes(s.feld) ? 'weit' : ''} ${['ek', 'menge'].includes(s.feld) ? 'zahl' : ''}`} aria-label={`${s.name}, ${z.name}`} key={wert} defaultValue={wert}
        style={breite ? { minWidth: `${breite}rem` } : undefined} placeholder={fehlt ? 'fehlt' : ''} inputMode={['ek', 'menge'].includes(s.feld) ? 'decimal' : undefined}
        onKeyDown={(e) => { if (e.key === 'Enter') e.currentTarget.blur() }}
        onBlur={(e) => { if (e.target.value.trim() !== wert) setzen(z.id, s.feld, e.target.value.trim()) }} />
    </td>
  )
}

function Zeilen({ d, setzen, abgewaehlt, setAbgewaehlt }) {
  const [filter, setFilter] = useState('alle')
  const [suche, setSuche] = useState('')
  const [anzahl, setAnzahl] = useState(SEITE)
  const [mehr, setMehr] = useState(false)
  const [gross, setGross] = useState(false)
  const weg = useMemo(() => new Set(abgewaehlt), [abgewaehlt])
  const luecken = d.zeilen.filter((z) => z.fehlt.length), hinweise = d.zeilen.filter((z) => z.hinweise.length)
  const f = (filter === 'luecken' && !luecken.length) || (filter === 'hinweise' && !hinweise.length) ? 'alle' : filter
  const q = suche.trim().toLowerCase()
  const liste = { alle: d.zeilen, luecken, hinweise }[f].filter((z) => !q || Object.values(z.werte).some((w) => String(w).toLowerCase().includes(q)))
  const spalten = d.format.spalten.filter((s) => mehr || IMMER.includes(s.feld) || d.zeilen.some((z) => (s.feld === 'menge' ? z.werte.einheit === 'Pack' : z.werte[s.feld])))
  // So breit, dass der längste Wert der Spalte ganz zu sehen ist (EAN, lange Artikelnummern); die Bezeichnungen haben ihre feste Breite
  const breiten = useMemo(() => Object.fromEntries(d.format.spalten.filter((s) => !['bez1', 'bez2', 'einheit'].includes(s.feld)).map((s) => {
    const l = Math.max(0, ...d.zeilen.map((z) => String(z.werte[s.feld] || '').length))
    return [s.feld, l > 8 ? Math.min(22, l * 0.62 + 1.8) : 0]
  })), [d])
  const alleAn = liste.every((z) => !weg.has(z.id))
  const umschalten = () => setAbgewaehlt(alleAn ? [...new Set([...abgewaehlt, ...liste.map((z) => z.id)])] : abgewaehlt.filter((id) => !liste.some((z) => z.id === id)))
  const block = (
    <div className="tabelle-block">
      <Reiter name="Artikel anzeigen" aktiv={f} onChange={(x) => { setFilter(x); setAnzahl(SEITE) }} reiter={[['alle', 'Alle Artikel', null, d.zeilen.length],
        ...(luecken.length ? [['luecken', 'Mit Lücken', AlertTriangle, luecken.length]] : []), ...(hinweise.length ? [['hinweise', 'Mit Hinweis', null, hinweise.length]] : [])]} />
      <div className="tabelle-kopf">
        <Suchfeld wert={suche} onChange={(x) => { setSuche(x); setAnzahl(SEITE) }} placeholder="Artikel suchen …" name="Artikel suchen" />
        <div className="zeile"><Schalter an={mehr} onChange={setMehr}>Alle Spalten</Schalter>
          {!gross && <Knopf className="klein" icon={Maximize2} title="Tabelle im ganzen Fenster bearbeiten" onClick={() => setGross(true)}>Gross ansehen</Knopf>}</div>
      </div>
      <div className="tabelle-huelle" tabIndex={0} role="region" aria-label="Artikel für Navision">
        <table className="tabelle navision">
          <thead><tr>
            <th scope="col"><span><Haken an={alleAn && liste.length > 0} onChange={umschalten} aria-label="Alle angezeigten Artikel auswählen" /></span></th>
            <th scope="col"><span>Bereit</span></th>
            {spalten.map((s) => <th key={s.feld} scope="col" title={s.hilfe}><span>{s.name}{s.pflicht && <span className="pflicht" aria-label="Pflicht"> *</span>}</span></th>)}
            <th scope="col"><span>Hinweis</span></th>
          </tr></thead>
          <tbody>
            {liste.slice(0, anzahl).map((z) => (
              <tr key={z.id} className={weg.has(z.id) ? 'aus' : ''}>
                <td><Haken an={!weg.has(z.id)} onChange={(an) => setAbgewaehlt(an ? abgewaehlt.filter((x) => x !== z.id) : [...abgewaehlt, z.id])} aria-label={`${z.name} auswählen`} /></td>
                <td>{z.fehlt.length ? <Badge farbe="gelb" icon={AlertTriangle}>{z.fehlt.length} fehlt</Badge> : <Badge farbe="gruen" icon={Check}>ja</Badge>}</td>
                {spalten.map((s) => <Zelle key={s.feld} z={z} s={s} setzen={setzen} breite={breiten[s.feld]} />)}
                <td className="lang leise">{[z.fehlt.length ? `Es fehlt: ${z.fehlt.join(', ')}.` : '', ...z.hinweise.map((h) => `${h}.`)].filter(Boolean).join(' ')}</td>
              </tr>
            ))}
            {!liste.length && <tr><td colSpan={spalten.length + 3} className="leise">Nichts gefunden zu «{suche}».</td></tr>}
          </tbody>
        </table>
      </div>
      <div className="tabelle-fuss"><span>{n(liste.length, 'Artikel', 'Artikel')}. Jedes Feld kannst du direkt ändern.</span>
        {liste.length > anzahl && <Knopf className="klein" onClick={() => setAnzahl(anzahl + 2 * SEITE)}>Mehr zeigen ({liste.length - anzahl})</Knopf>}</div>
    </div>
  )
  return gross ? <Fenster titel="Artikel für Navision" voll zu={() => setGross(false)}>{block}</Fenster> : <Karte>{block}</Karte>
}

function FuerAlle({ d, alle, setAlle }) {
  const v = d.vorschlag
  const wert = (f) => alle[f] ?? v[f] ?? ''
  const setze = (x) => setAlle({ ...alle, ...x })
  const gruppen = d.gruppen || []
  return (
    <Karte>
      <KartenTitel icon={Save} unter="Einmal ausfüllen, gilt für jede Zeile. In der Tabelle kannst du einzelne Artikel ändern."
        rechts={v.gemerkt && <Badge farbe="gruen" icon={GraduationCap}>gemerkt für {v.lieferant}</Badge>}>Angaben für alle Artikel</KartenTitel>
      <div className="stapel">
        <div className="raster raster-3">
          <Feld titel="Lieferant" hilfe="Unter diesem Namen merke ich mir die Nummern."><input className="feld" value={wert('lieferant')} onChange={(e) => setze({ lieferant: e.target.value })} placeholder="Name des Lieferanten" /></Feld>
          <Feld titel="Kreditorennr. *" hilfe="Lieferantennummer in Navision, zum Beispiel A1234."><input className="feld" value={wert('kreditor')} onChange={(e) => setze({ kreditor: e.target.value })} /></Feld>
          <Feld titel="Vorlage-Artikel *" hilfe="Nummer eines aktiven, ähnlichen Artikels. Er gibt Warengruppe und Klassifizierung vor."><input className="feld" value={wert('vorlage')} onChange={(e) => setze({ vorlage: e.target.value })} /></Feld>
        </div>
        <Hinweis>Nicht als Vorlage erlaubt: gesperrte Artikel, Börsen-, Besorgungs- und Projektartikel sowie Artikel mit «Kein Verkauf = Ja». Das kann ich nicht prüfen, bitte kurz in Navision nachsehen.</Hinweis>
        {gruppen.length > 1 && (
          <Klapp titel="Eigener Vorlage-Artikel pro Gruppe" unter={`Die Preisliste hat ${gruppen.length} Gruppen, zum Beispiel «${gruppen[0].name}»`} offen={gruppen.some((g) => g.vorlage)}>
            <div className="raster raster-3">
              {gruppen.map((g) => (
                <Feld key={g.name} titel={g.name} rechts={<span className="sehr-leise">{g.anzahl}</span>}>
                  <input className="feld" value={alle.gruppen?.[g.name] ?? g.vorlage} placeholder={wert('vorlage') ? `wie oben (${wert('vorlage')})` : 'wie oben'} onChange={(e) => setze({ gruppen: { ...alle.gruppen, [g.name]: e.target.value } })} />
                </Feld>
              ))}
            </div>
          </Klapp>
        )}
        <div className="raster raster-3">
          <Feld titel="Einheit"><Segmente name="Einheit" optionen={[['', 'Wie in der Liste'], ['Stk', 'Stk'], ['Pack', 'Pack']]} wert={alle.einheit || ''} onChange={(x) => setze({ einheit: x })} /></Feld>
          {alle.einheit === 'Pack' && <Feld titel="Menge pro Pack *"><input className="feld" inputMode="numeric" value={alle.menge || ''} onChange={(e) => setze({ menge: e.target.value.replace(/\D/g, '') })} /></Feld>}
          <Feld titel="Die Artikelnummer in der Liste ist vom"><Segmente name="Von wem ist die Artikelnummer?" optionen={[['Hersteller', 'Hersteller'], ['Lieferant', 'Lieferant']]} wert={wert('nummer_art')} onChange={(x) => setze({ nummer_art: x })} /></Feld>
        </div>
        <Klapp titel="Weitere Angaben" unter="Marke, Herstellercode und Aufteilung der Bezeichnung">
          <div className="stapel">
            <div className="raster raster-2">
              <Feld titel="Marke" hilfe={v.ohne_marke ? `Kommt vor die Bezeichnung 1. ${n(v.ohne_marke, 'Artikel hat', 'Artikel haben')} in der Liste keine Marke.` : 'Die Marken stehen schon in der Liste.'}><input className="feld" value={wert('marke')} onChange={(e) => setze({ marke: e.target.value })} /></Feld>
              <Feld titel="Herstellercode" hilfe={<>Nur ausfüllen, wenn der Hersteller ein anderer ist als beim Vorlage-Artikel.{v.liste_code && <> In deiner Liste: <button type="button" className="link-knopf" onClick={() => setze({ herstellercode: v.liste_code })}>{v.liste_code}</button>{v.liste_pm && ` (${v.liste_pm})`}.</>}</>}>
                <input className="feld" value={wert('herstellercode')} onChange={(e) => setze({ herstellercode: e.target.value })} /></Feld>
            </div>
            <Schalter an={alle.teilen ?? true} onChange={(x) => setze({ teilen: x })}>Farbe, Grösse und Ausführung in Bezeichnung 2 schreiben</Schalter>
          </div>
        </Klapp>
      </div>
    </Karte>
  )
}

function Vorlage({ format, setFormat }) {
  const [laeuft, los] = useAktion()
  const [namen, setNamen] = useState(null)
  const v = format.vorlage
  const eigene = namen || Object.fromEntries(format.spalten.map((s) => [s.feld, s.name]))
  const speichern = async () => { const r = await los(() => post('/navision/format/namen', { namen: eigene }), 'Spaltennamen gespeichert'); if (r) { setFormat(r); setNamen(null) } }
  return (
    <Klapp titel="Spaltennamen wie in Navision" unter={v ? `Aus deiner Vorlage «${v.name}»` : 'Die Überschriften müssen genau stimmen – am sichersten mit der leeren Vorlage aus Navision'} icon={Table2}>
      <div className="stapel">
        <Ablage typen={['xlsx', 'xlsm']} kompakt text={v ? 'Andere Vorlage hierher ziehen' : 'Leere Excel-Vorlage aus dem Erfassungsjournal hierher ziehen'} unter="Ich übernehme Spaltennamen und Reihenfolge und fülle deine Vorlage aus. Einmal genügt."
          onDateien={async ([f]) => { const r = await los(() => hochladen('/navision/format/vorlage', { datei: f }), 'Vorlage gemerkt'); if (r) { setFormat(r); setNamen(null) } }} />
        {v ? (
          <>
            {!v.spalte_a_ok && <Hinweis art="warnung" titel="In Spalte A steht nicht der Vorlage-Artikel.">Dort steht «{v.spalten[0] || 'nichts'}». Navision verlangt den Vorlage-Artikel in Spalte A.</Hinweis>}
            {v.fehlt.length > 0 && <Hinweis art="warnung" titel="Diese Pflichtspalten habe ich in der Vorlage nicht gefunden:">{v.fehlt.join(', ')}.</Hinweis>}
            {v.fremd.length > 0 && <Hinweis>Diese Spalten der Vorlage bleiben leer: {v.fremd.join(', ')}.</Hinweis>}
            <div className="badges">{v.spalten.filter(Boolean).map((s) => <Badge key={s}>{s}</Badge>)}</div>
            <div><Knopf art="gefahr" icon={Trash2} onClick={async () => { const r = await los(() => del('/navision/format/vorlage'), 'Wieder Standardspalten'); if (r) setFormat(r) }}>Vorlage entfernen</Knopf></div>
          </>
        ) : (
          <>
            <p className="leise" style={{ margin: 0 }}>Ohne Vorlage gelten diese Namen. Heisst eine Spalte bei euch anders, ändere sie hier.</p>
            <div className="raster raster-4">{format.spalten.map((s) => <Feld key={s.feld} titel={s.standard}><input className="feld" value={eigene[s.feld]} onChange={(e) => setNamen({ ...eigene, [s.feld]: e.target.value })} /></Feld>)}</div>
            <div className="zeile"><Knopf icon={Save} laeuft={laeuft} disabled={!namen} onClick={speichern}>Namen speichern</Knopf>
              <Knopf art="leise" icon={RotateCcw} onClick={async () => { const r = await los(() => post('/navision/format/namen', { namen: {} }), 'Wieder Standardnamen'); if (r) { setFormat(r); setNamen(null) } }}>Standard</Knopf></div>
          </>
        )}
      </div>
    </Klapp>
  )
}

export default function Navision({ blaetter, preisAuswahl, nur, setNur, geladen, setGeladen }) {
  const [alle, setAlle] = useBleibt('artikel-alle', {})
  const [aenderungen, setAenderungen] = useBleibt('artikel-aenderungen', {})
  const [abgewaehlt, setAbgewaehlt] = useBleibt('artikel-abgewaehlt', [])
  const [ohne, setOhne] = useBleibt('artikel-ohne', null)                 // auch Artikel der Preisliste ohne Datenblatt
  const [d, setD] = useBleibt('artikel-zeilen', null)
  const [format, setFormat] = useState(null)
  const [fehler, setFehler] = useState(null)
  const [nr, setNr] = useState(0)
  const [laeuft, los] = useAktion()
  const t = useRef(null)
  useEffect(() => { if (!d) get('/navision/format').then(setFormat).catch(() => {}) }, []) // eslint-disable-line react-hooks/exhaustive-deps

  const bereit = blaetter.length > 0 || !!preisAuswahl
  const anfrage = { preisliste: preisAuswahl, datenblaetter: blaetter.map((b) => b.id), ohne_datenblatt: ohne ?? !blaetter.length, nur, alle, aenderungen }
  useEffect(() => {
    if (!bereit) { setD(null); return undefined }
    let weg = false
    clearTimeout(t.current)
    t.current = setTimeout(async () => {
      try { const r = await post('/navision/zeilen', anfrage); if (!weg) { setD(r); setFormat(r.format); setFehler(null) } } catch (e) { if (!weg) setFehler(e.message) }
    }, d ? 350 : 60)
    return () => { weg = true; clearTimeout(t.current) }
  }, [bereit, JSON.stringify(anfrage), nr]) // eslint-disable-line react-hooks/exhaustive-deps

  const setzen = (id, feld, wert) => setAenderungen((a) => ({ ...a, [id]: { ...(a[id] || {}), [feld]: wert } }))
  const neuesFormat = (f) => { setFormat(f); setNr((x) => x + 1) }
  if (!bereit) return format ? <Vorlage format={format} setFormat={setFormat} /> : null
  if (fehler && !d) return <Hinweis art="fehler">{fehler}</Hinweis>
  if (!d) return <Laedt text="Die Artikel werden vorbereitet …" />
  const weg = new Set(abgewaehlt)
  const gewaehlt = d.zeilen.filter((z) => !weg.has(z.id)), fertig = gewaehlt.filter((z) => !z.fehlt.length).length
  const fehlt = {}
  gewaehlt.forEach((z) => z.fehlt.forEach((f) => { fehlt[f] = (fehlt[f] || 0) + 1 }))
  const laden = async () => {
    if (await los(() => herunterladen('/navision/excel', { ...anfrage, auswahl: gewaehlt.map((z) => z.id) }, 'Artikelerfassung_Navision.xlsx'), 'Excel gespeichert – im Ordner «Downloads»')) setGeladen(true)
  }
  return (
    <>
      {fehler && <Hinweis art="fehler">{fehler}</Hinweis>}
      {nur && <Hinweis titel={`Nur die ${nur.length} neuen Artikel aus dem Vergleich.`} rechts={<Knopf className="klein" icon={X} onClick={() => setNur(null)}>Ganze Preisliste zeigen</Knopf>} />}
      {blaetter.length > 0 && d.vorschlag.ohne_datenblatt > 0 && !nur && <Schalter an={ohne ?? false} onChange={setOhne}>Auch die {n(d.vorschlag.ohne_datenblatt, 'Artikel', 'Artikel')} der Preisliste ohne Datenblatt</Schalter>}
      {!d.zeilen.length ? <Hinweis>Noch keine Artikel gefunden. Stimmen die Spalten der Preisliste?</Hinweis> : (
        <>
          <FuerAlle d={d} alle={alle} setAlle={setAlle} />
          <Karte className="ergebnis">
            <div className="ergebnis-text">
              <span className={`ergebnis-icon ${fertig < gewaehlt.length || !fertig ? 'gelb' : ''}`} aria-hidden="true">{fertig < gewaehlt.length || !fertig ? <AlertTriangle size={28} /> : <Check size={30} strokeWidth={3} />}</span>
              <div>
                <h2>{fertig} von {n(gewaehlt.length, 'Artikel ist', 'Artikeln sind')} bereit</h2>
                <p>{fertig < gewaehlt.length ? <>Es fehlt: {Object.entries(fehlt).sort((a, b) => b[1] - a[1]).map(([f, x]) => `${f} (${x})`).join(', ')}.</> : gewaehlt.length ? 'Alle Pflichtangaben sind da.' : 'Wähle unten in der Tabelle mindestens einen Artikel.'}</p>
              </div>
            </div>
            <Knopf art="haupt" className="gross" icon={Download} laeuft={laeuft} disabled={!gewaehlt.length} onClick={laden}>Excel für Navision</Knopf>
          </Karte>
          {geladen && fertig < gewaehlt.length && <Hinweis art="warnung">Die Lücken sind auch in der Excel leer. Navision markiert sie beim Import.</Hinweis>}
          <Anleitung key={geladen ? 'da' : 'zu'} offen={geladen} titel="So geht es in Navision weiter" schritte={SCHRITTE} />
          {d.vorschlag.abgeschnitten > 0 && <Hinweis art="warnung" titel="Die Liste ist sehr lang.">Die letzten {n(d.vorschlag.abgeschnitten, 'Artikel ist', 'Artikel sind')} hier nicht dabei. Teile die Preisliste auf, wenn du sie brauchst.</Hinweis>}
          <Zeilen d={d} setzen={setzen} abgewaehlt={abgewaehlt} setAbgewaehlt={setAbgewaehlt} />
          {Object.keys(aenderungen).length > 0 && <div><Knopf art="leise" icon={RotateCcw} onClick={() => setAenderungen({})}>Meine Änderungen in der Tabelle verwerfen</Knopf></div>}
        </>
      )}
      {format && <Vorlage format={format} setFormat={neuesFormat} />}
    </>
  )
}
