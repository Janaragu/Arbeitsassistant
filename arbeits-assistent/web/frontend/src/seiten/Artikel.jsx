// Artikel eröffnen: aus Preisliste und/oder Datenblättern
//  1. Excel für das Artikelerfassungsjournal in Navision (Navision.jsx)
//  2. Produktdaten: Titel, Kurzbeschreibung und technische Daten aus den Datenblättern (Produktdaten.jsx)
import { useState } from 'react'
import { FileText, Package, RotateCcw, Table2 } from 'lucide-react'
import { beispielDatei, hochladen, listeLesen } from '../api'
import { Ablage, DateiZeile, Fortschritt, Hinweis, Klapp, Knopf, Kopf, Laedt, Reiter, Schritte, useAktion, useBleibt } from '../ui'
import Zuordnung from '../Zuordnung'
import { LISTEN_TYPEN, LeereListe } from './Preisliste'
import Navision from './Navision'
import Produktdaten from './Produktdaten'
import { n } from '../texte'
import { useThema } from '../anzeige'

export default function Artikel() {
  const { farbe } = useThema()
  const [blaetter, setBlaetter] = useBleibt('artikel-blaetter', [])         // [{id, name, size}]
  const [preisDatei, setPreisDatei] = useBleibt('artikel-preisdatei', null)
  const [preisInfo, setPreisInfo] = useBleibt('artikel-preisinfo', null)
  const [preisAuswahl, setPreisAuswahl] = useBleibt('artikel-preisauswahl', null)
  const [nur, setNur] = useBleibt('artikel-nur', null)                      // nur diese Zeilen der Preisliste (aus dem Vergleich)
  const [geladen, setGeladen] = useBleibt('artikel-geladen', false)
  const [sicht, setSicht] = useBleibt('artikel-sicht', 'navision')
  const [, setAlle] = useBleibt('artikel-alle', {})
  const [, setAenderungen] = useBleibt('artikel-aenderungen', {})
  const [, setAbgewaehlt] = useBleibt('artikel-abgewaehlt', [])
  const [, setZeilen] = useBleibt('artikel-zeilen', null)
  const [, setKorrekturen] = useBleibt('artikel-korrekturen', {})
  const [, setTexte] = useBleibt('artikel-texte', {})
  const [, setErg] = useBleibt('artikel-erg', null)
  const [, setOhne] = useBleibt('artikel-ohne', null)
  const [stand, setStand] = useState(null)
  const [laeuft, los] = useAktion()

  const blattLesen = async (liste) => {
    setGeladen(false)
    for (const f of liste) {
      const r = await los(() => hochladen('/artikel/datenblatt', { datei: f }))
      if (r) setBlaetter((b) => [...b, { id: r.id, name: r.name, size: f.size }])
    }
  }
  const preisWeg = () => { setPreisDatei(null); setPreisInfo(null); setPreisAuswahl(null); setNur(null); setAenderungen({}); setAbgewaehlt([]) }
  const preisLesen = async (f) => {
    setGeladen(false); setPreisDatei({ name: f.name })
    const r = await los(() => listeLesen(f, setStand))
    setStand(null)
    if (r) setPreisInfo(r); else setPreisDatei(null)
  }
  const beispiel = async () => {
    const d = await Promise.all(['datenblatt', 'datenblatt2', 'preisliste_artikel'].map((k) => los(() => beispielDatei(k))))
    if (d.every(Boolean)) { preisLesen(d[2]); blattLesen(d.slice(0, 2)) }
  }
  const leer = () => { setBlaetter([]); preisWeg(); setAlle({}); setZeilen(null); setKorrekturen({}); setTexte({}); setErg(null); setGeladen(false); setOhne(null) }

  const da = blaetter.length > 0 || (preisInfo && !preisInfo.leer)
  return (
    <div>
      <Kopf titel="Artikel eröffnen" icon={Package} farbe={farbe('artikel')} hilfe="artikel" text="Aus Preisliste und Datenblättern wird die Excel für das Artikelerfassungsjournal in Navision.">
        {(blaetter.length > 0 || preisDatei) && <Knopf icon={RotateCcw} onClick={leer}>Neu beginnen</Knopf>}
      </Kopf>
      <Schritte aktiv={geladen ? 2 : da ? 1 : 0} erledigt={geladen ? 3 : da ? 1 : 0} namen={['Dateien wählen', 'Angaben ergänzen', 'Herunterladen']} />
      <div className="stapel">
        <div className="raster raster-2">
          <section aria-label="Preisliste">
            <h2 className="unter-titel">Preisliste <span className="sehr-leise">(Nummern, EAN, Bezeichnung und Preis)</span></h2>
            {!preisDatei ? <Ablage typen={LISTEN_TYPEN} einfuegbar kompakt={blaetter.length > 0} text="Preisliste hierher ziehen" onDateien={([f]) => preisLesen(f)} beispiel={!blaetter.length ? beispiel : undefined} />
              : <DateiZeile name={preisDatei.name} laeuft={!preisInfo} info={preisInfo ? `${n(preisInfo.artikel ?? preisInfo.zeilen, 'Artikel', 'Artikel')} auf ${n(preisInfo.seiten, 'Seite', 'Seiten')}` : ''} entfernen={preisWeg} />}
            {preisDatei && !preisInfo && <div style={{ marginTop: '.75rem' }}><Fortschritt stand={stand} text="Die Preisliste wird gelesen" /></div>}
          </section>
          <section aria-label="Datenblätter">
            <h2 className="unter-titel">Datenblätter <span className="sehr-leise">(freiwillig)</span></h2>
            <Ablage typen={['pdf']} mehrere kompakt={blaetter.length > 0 || !!preisDatei} text={blaetter.length ? 'Weitere Datenblätter' : 'Datenblätter hierher ziehen'} dateien={blaetter}
              entfernen={(i) => setBlaetter((b) => b.filter((_, j) => j !== i))} onDateien={blattLesen} />
          </section>
        </div>
        {preisInfo?.leer && <LeereListe info={{ ...preisInfo, ki_bereit: false }} />}
        {preisInfo && !preisInfo.leer && preisInfo.hinweis && <Hinweis art="warnung" titel="Bitte prüfen.">{preisInfo.hinweis}</Hinweis>}
        {laeuft && !preisDatei && <Laedt text="Wird gelesen …" />}
        {da && (
          <Reiter name="Was soll daraus werden?" aktiv={sicht} onChange={setSicht} reiter={[['navision', 'Excel für Navision', Table2], ['daten', 'Titel, Beschreibung, Technik', FileText, blaetter.length || undefined]]} />
        )}
        {sicht === 'navision' && <Navision blaetter={blaetter} preisAuswahl={preisInfo && !preisInfo.leer ? preisAuswahl : null} nur={nur} setNur={setNur} geladen={geladen} setGeladen={setGeladen} />}
        {sicht === 'daten' && <Produktdaten blaetter={blaetter} preisAuswahl={preisInfo && !preisInfo.leer ? preisAuswahl : null} setGeladen={setGeladen} />}
        {/* Die Spaltenzuordnung muss geladen sein, damit aus der Liste Artikel werden */}
        {preisInfo && !preisInfo.leer && <Klapp titel="Spalten der Preisliste" unter="Welche Spalte ist was? Meist schon richtig erkannt" icon={Table2}><Zuordnung dateiId={preisInfo.id} roh={preisInfo.roh} bisher={preisAuswahl} onChange={setPreisAuswahl} /></Klapp>}
      </div>
    </div>
  )
}
