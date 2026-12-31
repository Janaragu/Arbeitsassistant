// Tabelle aus einer Mail oder ein Screenshot davon: Strg+C, hier Strg+V -> Vorschau mit Prüfung -> Excel herunterladen
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { AlertTriangle, Check, ClipboardPaste, Download, ImagePlus, RotateCcw } from 'lucide-react'
import { herunterladen, hochladen, post } from '../api'
import { Feld, Hinweis, Karte, Knopf, Kopf, Laedt, Reiter, Schalter, Schritte, useAblage, useAktion, useBleibt, useMeldung } from '../ui'
import { n } from '../texte'
import { useThema } from '../anzeige'
import { Becken } from '../fluss'
import { PdfKnopf } from '../pdf'

const VORSCHAU = 100

// Spalte mit lauter Zahlen/Preisen (keine Artikelnummer, EAN, Jahr)? Dann rechtsbündig, wie später in der Excel
const ZAHL = /^(CHF|EUR|USD|Fr\.?|€|\$)?\s*[-−]?[\d'’., ]*\d[\d'’., ]*(\s*(CHF|EUR|USD|%|€|\$))?$/i
const NUMMER = /nr\b|nummer|ean|gtin|code|art\.|jahr|telefon|plz/i
function zahlenSpalten({ spalten, zeilen }) {
  return spalten.map((s, j) => {
    const werte = zeilen.slice(0, 200).map((z) => (z[j] || '').trim()).filter(Boolean)
    return werte.length > 0 && !NUMMER.test(s) && werte.every((w) => ZAHL.test(w))
  })
}

export function aufteilen(t, kopf) {
  const breite = t.zeilen[0]?.length || 0
  const spalten = kopf ? t.zeilen[0].map((s, i) => s || `Spalte ${i + 1}`) : Array.from({ length: breite }, (_, i) => `Spalte ${i + 1}`)
  return { spalten, zeilen: kopf ? t.zeilen.slice(1) : t.zeilen, gelb: (t.gelb || []).map(([i, j]) => [i - (kopf ? 1 : 0), j]).filter(([i]) => i >= 0) }
}

const BEISPIEL = 'Artikelnr.\tEAN\tBezeichnung\tEK CHF\tMenge\nLED-4711\t7612345678900\tLED Spot GU10 5W warmweiss\t12.50\t40\nLED-4712\t7612345678917\tLED Spot GU10 7W neutralweiss\t14.90\t25\nLED-4713\t7612345678924\tLED Panel 60x60 36W\t1\'089.00\t\nLED-4714\t7612345678931\tAussenleuchte Wand anthrazit\t79.90\t12'

export default function TabelleExcel() {
  const { farbe } = useThema()
  const [erg, setErg] = useBleibt('tabelle-erg', null)
  const [kopf, setKopf] = useBleibt('tabelle-kopf', {})
  const [name, setName] = useBleibt('tabelle-name', 'Tabelle aus Mail')
  const [geladen, setGeladen] = useBleibt('tabelle-geladen', false)
  const [aktiv, setAktiv] = useState(0)
  const [pruefung, setPruefung] = useState(null)
  const [text, setText] = useState('')
  const [laeuft, los] = useAktion()
  const eingabe = useRef(null)
  const melden = useMeldung()
  const [ladeExcel, losExcel] = useAktion()

  const uebernehmen = (r) => { setErg(r); setAktiv(0); setGeladen(false); setKopf(Object.fromEntries(r.tabellen.map((t, i) => [i, t.kopf]))) }
  const lesen = async (inhalt) => { const r = await los(() => post('/einfuegen/lesen', inhalt)); if (r) uebernehmen(r) }
  const lesenRef = useRef(lesen); lesenRef.current = lesen
  const bilderLesen = async (dateien) => {
    const bilder = [...dateien].filter((f) => f?.type?.startsWith('image/'))
    if (!bilder.length) { melden('Hier gehen Screenshots (PNG oder JPG) und kopierte Tabellen.', 'fehler'); return }
    const r = await los(() => hochladen('/einfuegen/bild', { dateien: bilder }))
    if (r) { uebernehmen(r); if (name === 'Tabelle aus Mail') setName('Tabelle aus Screenshot') }
  }
  const bilderRef = useRef(bilderLesen); bilderRef.current = bilderLesen
  useAblage(useCallback((dateien) => bilderRef.current(dateien), []))

  // Tabelle aus dem Chat oder von der Startseite übernommen?
  useEffect(() => {
    try {
      const u = JSON.parse(sessionStorage.getItem('tabelle_uebergabe') || 'null')
      sessionStorage.removeItem('tabelle_uebergabe')
      if (u?.tabellen?.length) uebernehmen(u)
    } catch (e) { /* nichts übergeben */ }
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  // Strg+V irgendwo auf der Seite (ausser in Eingabefeldern)
  useEffect(() => {
    const einfuegen = (e) => {
      if (['INPUT', 'TEXTAREA'].includes(e.target?.tagName) || e.defaultPrevented) return
      const html = e.clipboardData?.getData('text/html') || '', t = e.clipboardData?.getData('text/plain') || ''
      const bilder = t.trim() ? [] : [...(e.clipboardData?.items || [])].filter((i) => i.kind === 'file' && i.type.startsWith('image/')).map((i) => i.getAsFile()).filter(Boolean)
      if (bilder.length) { e.preventDefault(); bilderRef.current(bilder); return }
      if (!html && !t) return
      e.preventDefault(); lesenRef.current({ html, text: t })
    }
    window.addEventListener('paste', einfuegen)
    return () => window.removeEventListener('paste', einfuegen)
  }, [])

  const tabellen = useMemo(() => (erg ? erg.tabellen.map((t, i) => ({ titel: t.titel, ...aufteilen(t, kopf[i]) })) : []), [erg, kopf])
  const t = tabellen[aktiv]
  const zahlen = useMemo(() => (t ? zahlenSpalten(t) : []), [t])
  const gelb = useMemo(() => new Set((t?.gelb || []).map(([i, j]) => `${i}|${j}`)), [t])
  useEffect(() => {
    if (!t) return
    setPruefung(null)
    post('/einfuegen/pruefen', { spalten: t.spalten, zeilen: t.zeilen }).then(setPruefung).catch(() => setPruefung([]))
  }, [t])

  const laden = async () => { if (await losExcel(() => herunterladen('/einfuegen/excel', { dateiname: name, tabellen }, `${name}.xlsx`), 'Excel gespeichert – im Ordner «Downloads»')) setGeladen(true) }
  return (
    <div>
      <Kopf titel="Tabelle → Excel" icon={ClipboardPaste} farbe={farbe('tabelle')} hilfe="tabelle" text="Eine Tabelle oder einen Screenshot davon einfügen, fertig ist die Excel-Datei." />
      <Schritte aktiv={geladen ? 2 : t ? 1 : 0} erledigt={geladen ? 3 : t ? 1 : 0} namen={['Einfügen', 'Prüfen', 'Herunterladen']} />
      {!t ? (
        <div className="stapel">
          <div className="einfuegen gross" tabIndex={0} role="group" aria-label="Tabelle mit Strg und V einfügen">
            <Becken pegel={laeuft ? 0.6 : 0.14} unruhig={laeuft} />
            <span className="ic" aria-hidden="true">{laeuft ? <span className="dreher" /> : <ClipboardPaste size={30} />}</span>
            <div>
              <div className="haupt-text">Tabelle einfügen mit <span className="tasten"><kbd>Strg</kbd> + <kbd>V</kbd></span></div>
              <p className="leise" style={{ margin: '.6rem auto 0', maxWidth: '34rem' }}>Vorher in der Mail die ganze Tabelle markieren (mit den Überschriften) und <span className="tasten"><kbd>Strg</kbd> + <kbd>C</kbd></span> drücken. Lässt sie sich nicht markieren, geht auch ein Screenshot: <span className="tasten"><kbd>Win</kbd> + <kbd>Shift</kbd> + <kbd>S</kbd></span>.</p>
            </div>
            <div className="knopfreihe" style={{ justifyContent: 'center' }}>
              <Knopf icon={ImagePlus} laeuft={laeuft} onClick={() => eingabe.current?.click()}>Screenshot auswählen</Knopf>
              <Knopf art="leise" disabled={laeuft} onClick={() => lesen({ html: '', text: BEISPIEL })}>Mit Beispiel ausprobieren</Knopf>
            </div>
            <input ref={eingabe} type="file" accept="image/png,image/jpeg,image/webp,image/gif,image/bmp" multiple hidden onChange={(e) => { const f = [...e.target.files]; e.target.value = ''; if (f.length) bilderLesen(f) }} />
          </div>
          <details>
            <summary>Oder den Text von Hand einfügen</summary>
            <textarea className="feld" rows={5} value={text} onChange={(e) => setText(e.target.value)} aria-label="Text der Tabelle" placeholder="Pro Zeile ein Artikel, Spalten mit Tabulator, Semikolon oder mehreren Leerzeichen getrennt …" />
            <div style={{ marginTop: '.6rem' }}><Knopf laeuft={laeuft} disabled={!text.trim()} onClick={() => lesen({ html: '', text })}>In Tabelle umwandeln</Knopf></div>
          </details>
          <p className="sehr-leise" style={{ margin: 0 }}>Die Tabelle wird nur auf diesem Laptop verarbeitet und nicht gespeichert.</p>
        </div>
      ) : (
        <div className="stapel">
          <Karte className="ergebnis" style={{ alignItems: 'flex-end' }}>
            <div className="ergebnis-text">
              <span className={`ergebnis-icon ${pruefung?.length ? 'gelb' : ''}`} aria-hidden="true">{pruefung?.length ? <AlertTriangle size={28} /> : <Check size={30} strokeWidth={3} />}</span>
              <div><h2>{n(t.zeilen.length, 'Zeile', 'Zeilen')}, {n(t.spalten.length, 'Spalte', 'Spalten')}</h2>
                <p>{tabellen.length > 1 ? `${tabellen.length} Tabellen – jede kommt auf ein eigenes Blatt.` : pruefung?.length ? 'Bitte kurz prüfen, dann herunterladen.' : 'Sieht gut aus.'}</p></div>
            </div>
            <div className="zeile" style={{ alignItems: 'flex-end' }}>
              <div style={{ width: '12rem' }}><Feld titel="Name der Datei"><input className="feld" value={name} onChange={(e) => setName(e.target.value)} /></Feld></div>
              <PdfKnopf disabled={!name.trim()} holen={() => post('/einfuegen/pdf', { dateiname: name, tabellen })}>PDF</PdfKnopf>
              <Knopf art="haupt" icon={Download} laeuft={ladeExcel} disabled={!name.trim()} onClick={laden}>Excel herunterladen</Knopf>
            </div>
          </Karte>
          {erg.bild && <Hinweis art="info">Aus einem Bild gelesen. Vergleich die Zahlen kurz mit dem Original{gelb.size ? ', gelbe Zellen waren nicht sicher lesbar' : ''}.</Hinweis>}
          {pruefung?.length > 0 && <Hinweis art="warnung" titel="Bitte prüfen:">{pruefung.join('. ')}.</Hinweis>}
          <Karte>
            {tabellen.length > 1 && <Reiter name="Tabellen" reiter={tabellen.map((x, i) => [i, x.titel, null, x.zeilen.length])} aktiv={aktiv} onChange={setAktiv} />}
            <div className="tabelle-kopf">
              <Schalter an={!!kopf[aktiv]} onChange={(an) => setKopf({ ...kopf, [aktiv]: an })}>Die erste Zeile ist die Überschrift</Schalter>
              <Knopf icon={RotateCcw} onClick={() => { setErg(null); setPruefung(null); setGeladen(false) }}>Andere Tabelle</Knopf>
            </div>
            {pruefung === null && <Laedt text="Wird geprüft …" />}
            <div className="tabelle-huelle" tabIndex={0} role="region" aria-label="Vorschau der Tabelle">
              <table className="tabelle">
                <thead><tr><th scope="col"><span>#</span></th>{t.spalten.map((s, i) => <th key={i} scope="col" className={zahlen[i] ? 'zahl' : ''}><span>{s}</span></th>)}</tr></thead>
                <tbody>
                  {t.zeilen.slice(0, VORSCHAU).map((z, i) => <tr key={i}><td className="nr">{i + 1}</td>{t.spalten.map((_, j) => <td key={j} className={`${zahlen[j] ? 'zahl' : ''} ${z[j] ? '' : 'fehlt'} ${gelb.has(`${i}|${j}`) ? 'gelb' : ''}`}>{z[j] || <span className="nur-vorlesen">leer</span>}</td>)}</tr>)}
                </tbody>
              </table>
            </div>
            <div className="tabelle-fuss">{t.zeilen.length > VORSCHAU ? `Hier siehst du die ersten ${VORSCHAU} Zeilen. In der Excel sind alle ${t.zeilen.length}.` : 'Preise und Mengen werden in Excel zu Zahlen. Artikelnummern und EAN bleiben genau so stehen.'}</div>
          </Karte>
        </div>
      )}
    </div>
  )
}
