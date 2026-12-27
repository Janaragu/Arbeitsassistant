// Spalten zuordnen: Welche Spalte der Liste ist was? Alles erkannt -> nur eine kurze Zeile zum Bestätigen,
// sonst (oder auf Wunsch) die Auswahl mit Beispielwerten. Korrekturen merkt sich das Tool pro Lieferant.
import { useEffect, useMemo, useRef, useState } from 'react'
import { Check, GraduationCap, Pencil } from 'lucide-react'
import { get, post } from './api'
import { Auswahl, Badge, Feld, Hinweis, Klapp, Knopf, Laedt, Zustand, useAktion } from './ui'

const KEINE = ''
const MUSS = ['Bezeichnung', 'Einkaufspreis']           // ohne diese ist eine Preisliste meist unbrauchbar

export default function Zuordnung({ dateiId, onChange, neuNr = 0, roh, bisher, offen: immerOffen = false }) {
  const erster = useRef(true)                   // zurück auf die Seite: eigene Korrekturen behalten
  const [v, setV] = useState(null)              // Vorschlag vom Server
  const [fehler, setFehler] = useState(null)
  const [versuch, setVersuch] = useState(0)
  const [zuo, setZuo] = useState({})
  const [waehrung, setWaehrung] = useState('CHF')
  const [lieferant, setLieferant] = useState('')
  const [offen, setOffen] = useState(immerOffen)
  const [laeuft, los] = useAktion()

  useEffect(() => {
    let weg = false
    setV(null); setFehler(null)
    get(`/tabelle/${dateiId}/zuordnung`).then((r) => {
      if (weg) return
      const b = erster.current && bisher?.id === dateiId ? bisher : r
      erster.current = false
      setV(r); setZuo(b.zuordnung); setWaehrung(b.waehrung || 'CHF'); setLieferant(b.lieferant || '')
      setOffen(immerOffen || MUSS.some((z) => !r.zuordnung[z]) || (!r.zuordnung.Artikelnummer && !r.zuordnung.EAN))
    }).catch((e) => { if (!weg) setFehler(e.message) })
    return () => { weg = true }
  }, [dateiId, neuNr, versuch]) // eslint-disable-line react-hooks/exhaustive-deps

  const geaendert = !!v && (Object.keys(zuo).some((z) => (zuo[z] || null) !== (v.zuordnung[z] || null)) || waehrung !== v.waehrung)
  useEffect(() => {
    if (v) onChange({ id: dateiId, zuordnung: zuo, waehrung, lieferant, geaendert })
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [zuo, waehrung, lieferant, v])

  // Beispielwerte je Spalte, damit man ohne Rätseln sieht, was drinsteht
  const beispiele = useMemo(() => Object.fromEntries((roh?.spalten || []).map((s, i) => [s,
    [...new Set((roh.zeilen || []).map((z) => z[i]).filter((x) => x !== null && String(x).trim()))].slice(0, 2).join(', ')])), [roh])

  if (!v) return <Zustand fehler={fehler} neu={() => setVersuch((x) => x + 1)} text="Die Spalten werden erkannt …" />
  const optionen = [[KEINE, '– keine –'], ...v.spalten.map((s) => [s, s])]
  const sichtbar = v.ziel.filter((z) => v.zuordnung[z.name] || z.grund)
  const weitere = v.ziel.filter((z) => !sichtbar.includes(z))
  const werte = Object.values(zuo).filter(Boolean)
  const doppelt = [...new Set(werte.filter((s, i) => werte.indexOf(s) !== i))]
  const zugeordnet = v.ziel.filter((z) => zuo[z.name])
  const auswahl = (z) => (
    <Feld key={z.name} titel={z.name} hilfe={zuo[z.name] && beispiele[zuo[z.name]] ? <span className="beispielwert" style={{ display: 'block' }} title={beispiele[zuo[z.name]]}>z.B. {beispiele[zuo[z.name]]}</span> : undefined}>
      <Auswahl wert={zuo[z.name] || KEINE} optionen={optionen} title={z.hilfe} onChange={(s) => setZuo({ ...zuo, [z.name]: s || null })} />
    </Feld>
  )
  const merken = async () => {
    const r = await los(() => post(`/tabelle/${dateiId}/profil`, { zuordnung: zuo, waehrung, lieferant }), `Gemerkt für «${lieferant.trim()}»`)
    if (r) setV({ ...v, zuordnung: { ...zuo }, waehrung, profil: lieferant.trim() })
  }
  if (!offen) {
    return (
      <div className="zeile-zwischen" style={{ alignItems: 'flex-start' }}>
        <div className="waechst" style={{ flexBasis: '20rem' }}>
          <div className="zeile" style={{ marginBottom: '.6rem' }}><Check size={20} style={{ color: 'var(--gruen)' }} aria-hidden="true" /><b>Spalten erkannt</b>
            {v.profil && <Badge farbe="gruen" icon={GraduationCap}>gelernt für {v.profil}</Badge>}</div>
          <div className="zuordnung-kurz">{zugeordnet.map((z) => <span key={z.name}><b>{z.name}</b> aus «{zuo[z.name]}»</span>)}<span><b>Währung</b> {waehrung}</span></div>
        </div>
        <Knopf icon={Pencil} onClick={() => setOffen(true)}>Ändern</Knopf>
      </div>
    )
  }
  return (
    <div className="stapel">
      <div className="zeile-zwischen">
        <div><b className="unter-titel" style={{ margin: 0 }}>Welche Spalte ist was?</b><div className="leise">Links steht, was wir brauchen. Wähle die passende Spalte aus der Liste.</div></div>
        {!immerOffen && <Knopf icon={Check} onClick={() => setOffen(false)}>Fertig</Knopf>}
      </div>
      <div className="raster raster-4">
        {sichtbar.map(auswahl)}
        <Feld titel="Währung"><Auswahl wert={waehrung} optionen={v.waehrungen} onChange={setWaehrung} /></Feld>
      </div>
      {!zuo.Einkaufspreis && <Hinweis>Kein Einkaufspreis in der Liste? Mit Bruttopreis und Rabatt (oder einem Nettobetrag) rechnet das Tool ihn pro Stück aus.</Hinweis>}
      {doppelt.length > 0 && <Hinweis art="warnung">Mehrfach gewählt: {doppelt.join(', ')}. Ist das so gewollt?</Hinweis>}
      {weitere.length > 0 && <Klapp titel={`Weitere Angaben (${weitere.length})`} unter="Zum Beispiel Rabatt, Menge oder Gewicht"><div className="raster raster-4">{weitere.map(auswahl)}</div></Klapp>}
      {!v.textmodus && (
        <div className="zeile" style={{ alignItems: 'flex-end' }}>
          <div className="waechst" style={{ flexBasis: '16rem', maxWidth: '26rem' }}>
            <Feld titel="Für welchen Lieferanten merken?"><input className="feld" value={lieferant} onChange={(e) => setLieferant(e.target.value)} placeholder="Name des Lieferanten" /></Feld>
          </div>
          <Knopf icon={GraduationCap} laeuft={laeuft} disabled={!lieferant.trim()} onClick={merken}>Für nächstes Mal merken</Knopf>
          {geaendert && lieferant.trim() && <span className="leise">Wird beim Herunterladen automatisch gemerkt.</span>}
        </div>
      )}
      <p className="sehr-leise" style={{ margin: 0 }}>Vorschlag von: {v.quelle}</p>
      {laeuft && <Laedt text="Wird gemerkt …" />}
    </div>
  )
}
