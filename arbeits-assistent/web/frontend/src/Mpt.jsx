// MPT einlesen: Screenshot(s) der MPT-Liste oder kopierte Zeilen -> prüfen -> Aufgaben mit Erinnerung
import { useEffect, useState } from 'react'
import { AlertTriangle, Bell, Check, CopyCheck, Megaphone, RotateCcw, ScanText, Sparkles } from 'lucide-react'
import { Link } from 'react-router-dom'
import { hochladen, post } from './api'
import { BilderSammeln } from './Bilder'
import { MptAngaben, OHNE_PM } from './teile'
import { Auswahl, Badge, Feld, Fenster, Haken, Hinweis, Knopf, Schritte, useAktion, useMeldung } from './ui'
import { istTabelle, kurzDatum, n } from './texte'

function Zeile({ z, pms, aendern }) {
  const neuBerechnen = z.faellig !== z.faellig_gelesen
  return (
    <div className={`mpt-zeile ${z.uebernehmen ? '' : 'aus'}`}>
      <Haken an={z.uebernehmen} onChange={(an) => aendern({ uebernehmen: an })} aria-label={`${z.name || 'Eintrag'} übernehmen`} />
      <div className="mpt-eintrag">
        <div className="fett">{z.name || z.gefaess || 'MPT-Eintrag'}{z.budget && <span className="stichworte"> – {z.budget}</span>}</div>
        <div style={{ marginTop: '.3rem' }}><MptAngaben m={z} /></div>
        <div className="badges" style={{ marginTop: '.45rem' }}>
          {z.anzahl > 1 && <Badge icon={CopyCheck} title="Gleiche Zeilen im MPT – als eine Aufgabe zusammengefasst">{z.anzahl} gleiche Einträge</Badge>}
          {z.ergaenzt?.length > 0 && <Badge farbe="akzent" icon={Sparkles} title={z.ergaenzt.join('\n')}>ergänzt: {z.ergaenzt.map((e) => e.split(' → ')[1]).join(', ')}</Badge>}
          {z.in_produktion && <Badge farbe="gruen" icon={Check} title="Marketing produziert schon – für den PM nichts mehr zu tun">{z.bekannt === 'offen' ? 'Aufgabe wird abgehakt' : 'Nichts mehr zu tun'}</Badge>}
          {z.vorbei && !z.in_produktion && <Badge farbe="rot" icon={AlertTriangle}>Frist vorbei</Badge>}
          {z.bekannt === 'offen' && !z.in_produktion && <Badge icon={RotateCcw} title="Diese Aufgabe gibt es schon – sie wird aktualisiert">schon da, wird aktualisiert</Badge>}
          {z.bekannt === 'erledigt' && <Badge farbe="gruen" icon={Check}>schon erledigt</Badge>}
        </div>
      </div>
      <Feld titel="Fällig" hilfe={<span title="3 Arbeitstage vor der Frist (ohne Wochenenden und Feiertage)"><Bell size={15} style={{ verticalAlign: '-.15em' }} aria-hidden="true" /> {neuBerechnen ? 'Erinnerung wird angepasst' : `Erinnerung ${kurzDatum(z.erinnern) || '–'}`}</span>}>
        <input className="feld" type="date" value={z.faellig || ''} onChange={(e) => aendern({ faellig: e.target.value || null })} />
      </Feld>
      <Feld titel="PM" hilfe={z.pm_mpt && z.pm_mpt !== z.pm ? `Im MPT steht: ${z.pm_mpt}` : undefined}>
        <Auswahl wert={z.pm || OHNE_PM} optionen={[...pms, OHNE_PM]} onChange={(pm) => aendern({ pm: pm === OHNE_PM ? null : pm })} />
      </Feld>
    </div>
  )
}

const vorbereiten = (erg) => erg.zeilen.map((z) => ({ ...z, faellig_gelesen: z.faellig }))
async function uebernehmenLassen(los, melden, zeilen) {
  const r = await los(() => post('/mpt/uebernehmen', { zeilen }))
  if (!r) return false
  const teile = [r.neu && `${r.neu} neu`, r.aktualisiert && `${r.aktualisiert} aktualisiert`, r.erledigt && `${r.erledigt} abgehakt (in Produktion)`, r.uebersprungen && `${r.uebersprungen} übersprungen`].filter(Boolean)
  melden(`MPT übernommen: ${teile.join(', ') || 'nichts geändert'}`)
  for (const e of ['aufgaben-geaendert', 'aufgaben-neu-laden']) window.dispatchEvent(new Event(e))
  return true
}

function Liste({ erg, zeilen, setZeilen, zu }) {
  return (
    <div className="stapel" style={{ gap: '.85rem' }}>
      {erg.hinweise.map((h) => <Hinweis key={h} art="warnung">{h}</Hinweis>)}
      {zeilen.some((z) => z.in_produktion) && <Hinweis>Was «In Produktion» ist, hat das Marketing schon übernommen. Dafür wird keine Aufgabe angelegt; eine offene wird abgehakt.</Hinweis>}
      {!erg.pms.length && zeilen.length > 0 && <Hinweis>Tipp: Erfasse deine PMs unter <Link to="/einstellungen?bereich=pms" onClick={zu}>Einstellungen › PMs</Link>, dann wird automatisch zugeordnet.</Hinweis>}
      <div className="mpt-liste">
        {zeilen.map((z, i) => <Zeile key={z.ref} z={z} pms={erg.pms} aendern={(neu) => setZeilen((l) => l.map((x, j) => (j === i ? { ...x, ...neu } : x)))} />)}
      </div>
      <p className="sehr-leise" style={{ margin: 0 }}>Gelesen aus: {erg.motor}{erg.kopf ? ', Kopfzeile erkannt' : ', ohne Kopfzeile'}. Erinnert wirst du 3 Arbeitstage vor der Frist.</p>
    </div>
  )
}

// Rechts im Chat: gelesene Einträge prüfen und übernehmen
export function MptErgebnis({ erg }) {
  const [zeilen, setZeilen] = useState(() => vorbereiten(erg))
  const [fertig, setFertig] = useState(false)
  const [laeuft, los] = useAktion()
  const melden = useMeldung()
  const gewaehlt = zeilen.filter((z) => z.uebernehmen)
  return (
    <div className="stapel mpt-ergebnis">
      {fertig ? <Hinweis art="ok" titel="Übernommen.">Du findest sie unter <Link to="/aufgaben">Was steht an</Link>.</Hinweis>
        : <div><Knopf art="haupt" icon={Check} laeuft={laeuft} disabled={!gewaehlt.length} onClick={async () => { if (await uebernehmenLassen(los, melden, gewaehlt)) setFertig(true) }}>{n(gewaehlt.length, 'Aufgabe', 'Aufgaben')} übernehmen</Knopf></div>}
      <Liste erg={erg} zeilen={zeilen} setZeilen={setZeilen} />
    </div>
  )
}

export default function MptEinlesen({ zu, fertig }) {
  const [bilder, setBilder] = useState([])
  const [text, setText] = useState('')
  const [erg, setErg] = useState(null)
  const [zeilen, setZeilen] = useState([])
  const [lesen, losLesen] = useAktion()
  const [speichern, losSpeichern] = useAktion()
  const melden = useMeldung()

  const auslesen = async (kopiert) => {
    const r = await losLesen(() => hochladen('/mpt/lesen', { dateien: bilder, text: kopiert ?? text }))
    if (r) { setErg(r); setZeilen(vorbereiten(r)) }
  }
  // Kopierte MPT-Zeilen: Strg+V irgendwo im Fenster genügt (Screenshots nimmt die Fläche selbst)
  useEffect(() => {
    if (erg) return undefined
    const einfuegen = (e) => {
      if (['INPUT', 'TEXTAREA'].includes(e.target?.tagName)) return
      const t = e.clipboardData?.getData('text/plain') || ''
      if (!istTabelle('', t) && !t.includes('\t')) return
      e.preventDefault(); setText(t); auslesen(t)
    }
    window.addEventListener('paste', einfuegen)
    return () => window.removeEventListener('paste', einfuegen)
  })
  const gewaehlt = zeilen.filter((z) => z.uebernehmen)
  const uebernehmen = async () => { if (await uebernehmenLassen(losSpeichern, melden, gewaehlt)) { fertig(); zu() } }

  return (
    <Fenster titel="MPT einlesen" icon={Megaphone} zu={zu} breit ungespeichert={!!erg && gewaehlt.length > 0}
      unter={erg ? `${n(erg.gelesen, 'Zeile', 'Zeilen')} gelesen, daraus werden ${n(zeilen.length, 'Aufgabe', 'Aufgaben')}. Kurz prüfen, dann übernehmen.` : 'Aus der MPT-Liste werden Aufgaben mit Fälligkeit und Erinnerung.'}
      fuss={!erg ? <><Knopf onClick={zu}>Abbrechen</Knopf><Knopf art="haupt" icon={ScanText} laeuft={lesen} disabled={!bilder.length && !text.trim()} onClick={() => auslesen()}>Auslesen</Knopf></> : <>
        <Knopf className="links" icon={RotateCcw} onClick={() => { setErg(null); setZeilen([]); setBilder([]); setText('') }}>Andere Liste</Knopf>
        <Knopf art="haupt" icon={Check} laeuft={speichern} disabled={!gewaehlt.length} onClick={uebernehmen}>{n(gewaehlt.length, 'Aufgabe', 'Aufgaben')} übernehmen</Knopf>
      </>}>
      <Schritte namen={['Liste einfügen', 'Prüfen und übernehmen']} aktiv={erg ? 1 : 0} erledigt={erg ? 1 : 0} />
      {!erg ? (
        <div className="stapel">
          <div className="raster raster-2">
            <section className="kasten-karte">
              <h3 className="unter-titel">Am genauesten: Zeilen kopieren</h3>
              <p style={{ margin: '0 0 .7rem' }}>Im MPT die Zeilen markieren, <span className="tasten"><kbd>Strg</kbd> + <kbd>C</kbd></span>, dann hier <span className="tasten"><kbd>Strg</kbd> + <kbd>V</kbd></span>.</p>
              <textarea className="feld" rows={4} value={text} aria-label="Kopierte MPT-Zeilen" onChange={(e) => setText(e.target.value)} placeholder="Kopierte Zeilen hier einfügen …" />
            </section>
            <section className="kasten-karte">
              <h3 className="unter-titel">Oder: Screenshot</h3>
              <p style={{ margin: '0 0 .7rem' }}>Am besten mit der Kopfzeile (Status, Startdatum, Fälligkeit …). Mehrere Bilder gehen auch.</p>
              <BilderSammeln bilder={bilder} setBilder={setBilder} text="Einfügen" />
            </section>
          </div>
          <p className="sehr-leise" style={{ margin: 0 }}>Alles wird nur auf diesem Laptop gelesen. Der Screenshot wird nicht gespeichert.</p>
        </div>
      ) : (
        <Liste erg={erg} zeilen={zeilen} setZeilen={setZeilen} zu={zu} />
      )}
    </Fenster>
  )
}
