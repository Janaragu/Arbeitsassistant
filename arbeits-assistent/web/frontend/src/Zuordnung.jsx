// Spaltenzuordnung prüfen/korrigieren, mit Lieferanten-Profilen (Preisliste, Vergleich, Artikel)
import { useEffect, useState } from 'react'
import { GraduationCap } from 'lucide-react'
import { get, post } from './api'
import { Auswahl, Badge, Feld, Hinweis, Klapp, Knopf, Laedt, useAktion } from './ui'

const KEINE = ''

export default function Zuordnung({ dateiId, titel = 'Spaltenzuordnung prüfen', onChange, neuNr = 0 }) {
  const [v, setV] = useState(null)              // Vorschlag vom Server
  const [zuo, setZuo] = useState({})
  const [waehrung, setWaehrung] = useState('CHF')
  const [lieferant, setLieferant] = useState('')
  const [laeuft, los] = useAktion()

  useEffect(() => {
    let weg = false
    setV(null)
    get(`/tabelle/${dateiId}/zuordnung`).then((r) => {
      if (weg) return
      setV(r); setZuo(r.zuordnung); setWaehrung(r.waehrung || 'CHF'); setLieferant(r.lieferant || '')
    }).catch(() => {})
    return () => { weg = true }
  }, [dateiId, neuNr])

  const geaendert = !!v && (Object.keys(zuo).some((z) => (zuo[z] || null) !== (v.zuordnung[z] || null)) || waehrung !== v.waehrung)
  useEffect(() => {
    if (v) onChange({ id: dateiId, zuordnung: zuo, waehrung, lieferant, geaendert })
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [zuo, waehrung, lieferant, v])

  if (!v) return <Laedt text="Spalten werden zugeordnet (Regeln, bei Bedarf lokale KI) …" />
  const optionen = [[KEINE, '— keine —'], ...v.spalten.map((s) => [s, s])]
  const sichtbar = v.ziel.filter((z) => v.zuordnung[z.name] || z.grund)
  const weitere = v.ziel.filter((z) => !sichtbar.includes(z))
  const werte = Object.values(zuo).filter(Boolean)
  const doppelt = [...new Set(werte.filter((s, i) => werte.indexOf(s) !== i))]
  const auswahl = (z) => (
    <Feld key={z.name} titel={z.name}>
      <Auswahl wert={zuo[z.name] || KEINE} optionen={optionen} title={z.hilfe} onChange={(s) => setZuo({ ...zuo, [z.name]: s || null })} />
    </Feld>
  )
  return (
    <div>
      <div className="zeile-zwischen">
        <div className="fett">{titel}</div>
        {v.profil && <Badge farbe="gruen" icon={GraduationCap}>Profil «{v.profil}» angewendet</Badge>}
      </div>
      <div className="sehr-leise" style={{ margin: '4px 0 14px' }}>
        Vorschlag von: {v.quelle}. Falls etwas falsch ist, hier korrigieren. Einkaufspreis auf «— keine —» lassen, wenn es nur Bruttopreis + Rabatt oder einen Nettobetrag gibt: Er wird dann pro Stück berechnet.
      </div>
      <div className="raster raster-4">
        {sichtbar.map(auswahl)}
        <Feld titel="Währung"><Auswahl wert={waehrung} optionen={v.waehrungen} onChange={setWaehrung} /></Feld>
      </div>
      {weitere.length > 0 && (
        <div style={{ marginTop: 14 }}>
          <Klapp titel={`Weitere Zielspalten (${weitere.length}, zurzeit nicht zugeordnet)`}>
            <div className="raster raster-4">{weitere.map(auswahl)}</div>
          </Klapp>
        </div>
      )}
      {!v.textmodus && (
        <div className="raster" style={{ gridTemplateColumns: '3fr 2fr', alignItems: 'end', marginTop: 14 }}>
          <Feld titel="Lieferant (für das Profil)" hilfe="Unter diesem Namen merkt sich das Tool deine Zuordnung. Beim nächsten PDF dieses Lieferanten wird sie automatisch angewendet.">
            <input className="feld" value={lieferant} onChange={(e) => setLieferant(e.target.value)} />
          </Feld>
          <Knopf icon={GraduationCap} laeuft={laeuft} disabled={!lieferant.trim()} style={{ marginBottom: 22 }}
            onClick={async () => {
              const r = await los(() => post(`/tabelle/${dateiId}/profil`, { zuordnung: zuo, waehrung, lieferant }), `Zuordnung für «${lieferant.trim()}» gemerkt`)
              if (r) setV({ ...v, zuordnung: { ...zuo }, waehrung, profil: lieferant.trim() })
            }}>Zuordnung merken</Knopf>
        </div>
      )}
      {geaendert && !v.textmodus && (
        <div className="sehr-leise">{lieferant.trim() ? `Deine Korrektur wird beim Herunterladen für «${lieferant.trim()}» gemerkt.` : 'Lieferant eintragen, damit die Korrektur gemerkt wird.'}</div>
      )}
      {doppelt.length > 0 && <Hinweis art="warnung">Diese Spalte ist mehrfach zugeordnet: {doppelt.join(', ')}</Hinweis>}
    </div>
  )
}
