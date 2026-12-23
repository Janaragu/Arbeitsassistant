// Tabelle aus einer Mail: in Outlook markieren, Strg+C, hier Strg+V -> Vorschau, Prüfung, Excel herunterladen
import { useEffect, useMemo, useState } from 'react'
import { AlertTriangle, CheckCircle2, ClipboardPaste, Download, RotateCcw } from 'lucide-react'
import { herunterladen, post } from '../api'
import { Hinweis, Karte, Knopf, Kopf, Reiter, Schalter, useAktion, useMeldung } from '../ui'
import { useThema } from '../Layout'

const VORSCHAU = 100

export function aufteilen(t, kopf) {
  const breite = t.zeilen[0]?.length || 0
  const spalten = kopf ? t.zeilen[0].map((s, i) => s || `Spalte ${i + 1}`) : Array.from({ length: breite }, (_, i) => `Spalte ${i + 1}`)
  return { spalten, zeilen: kopf ? t.zeilen.slice(1) : t.zeilen }
}

function Einfuegeflaeche({ onEinfuegen, laeuft }) {
  const [text, setText] = useState('')
  return (
    <Karte>
      <div className="einfuegen gross-einfuegen" tabIndex={0}>
        <span className="ic"><ClipboardPaste size={26} /></span>
        <div>
          <div className="fett" style={{ fontSize: 18 }}>Tabelle einfügen: <kbd>Strg</kbd> + <kbd>V</kbd></div>
          <div className="sehr-leise">In der Mail die ganze Tabelle markieren (mit den Überschriften), <kbd>Strg</kbd> + <kbd>C</kbd>, dann hier einfach <kbd>Strg</kbd> + <kbd>V</kbd> drücken.</div>
        </div>
      </div>
      <details className="mpt-text" style={{ marginTop: 12 }}>
        <summary className="sehr-leise">Oder Text von Hand einfügen</summary>
        <textarea className="feld" rows={5} value={text} onChange={(e) => setText(e.target.value)} placeholder="Zeilen mit Tabulator, Semikolon oder mehreren Leerzeichen zwischen den Spalten …" />
        <div style={{ marginTop: 8 }}><Knopf laeuft={laeuft} disabled={!text.trim()} onClick={() => onEinfuegen({ html: '', text })}>Auslesen</Knopf></div>
      </details>
      <div className="sehr-leise" style={{ marginTop: 10 }}>Die Tabelle wird nur auf diesem Laptop verarbeitet und nicht gespeichert.</div>
    </Karte>
  )
}

export default function TabelleExcel() {
  const { farbe } = useThema()
  const [erg, setErg] = useState(null)
  const [kopf, setKopf] = useState({})
  const [aktiv, setAktiv] = useState(0)
  const [pruefung, setPruefung] = useState([])
  const [name, setName] = useState('Tabelle aus Mail')
  const [laeuft, los] = useAktion()
  const [ladeExcel, losExcel] = useAktion()
  const melden = useMeldung()

  const lesen = async (inhalt) => {
    const r = await los(() => post('/einfuegen/lesen', inhalt))
    if (r) {
      setErg(r); setAktiv(0)
      setKopf(Object.fromEntries(r.tabellen.map((t, i) => [i, t.kopf])))
      melden(r.tabellen.length === 1 ? 'Tabelle erkannt' : `${r.tabellen.length} Tabellen erkannt`)
    }
  }

  // Tabelle aus dem Chat übernommen?
  useEffect(() => {
    try {
      const u = JSON.parse(sessionStorage.getItem('tabelle_uebergabe') || 'null')
      sessionStorage.removeItem('tabelle_uebergabe')
      if (u?.tabellen?.length) { setErg(u); setAktiv(0); setKopf(Object.fromEntries(u.tabellen.map((x, i) => [i, x.kopf]))) }
    } catch (e) { /* nichts übergeben */ }
  }, [])

  // Strg+V irgendwo auf der Seite (ausser in Eingabefeldern)
  useEffect(() => {
    const einfuegen = (e) => {
      const ziel = e.target
      if (ziel && (ziel.tagName === 'INPUT' || ziel.tagName === 'TEXTAREA')) return
      const html = e.clipboardData?.getData('text/html') || ''
      const text = e.clipboardData?.getData('text/plain') || ''
      if (!html && !text) return
      e.preventDefault()
      lesen({ html, text })
    }
    window.addEventListener('paste', einfuegen)
    return () => window.removeEventListener('paste', einfuegen)
  })

  const tabellen = useMemo(() => (erg ? erg.tabellen.map((t, i) => ({ titel: t.titel, ...aufteilen(t, kopf[i]) })) : []), [erg, kopf])
  const t = tabellen[aktiv]
  useEffect(() => {
    if (t) post('/einfuegen/pruefen', { spalten: t.spalten, zeilen: t.zeilen }).then(setPruefung).catch(() => setPruefung([]))
  }, [t])

  return (
    <div>
      <Kopf titel="Tabelle → Excel" icon={ClipboardPaste} farbe={farbe('tabelle')} text="Eine Tabelle aus einer Mail kopieren und als saubere Excel-Datei speichern – mit kurzer Prüfung." />
      {!erg ? <Einfuegeflaeche onEinfuegen={lesen} laeuft={laeuft} /> : (
        <>
          <Karte>
            <div className="zeile-zwischen" style={{ flexWrap: 'wrap', gap: 12 }}>
              <div>
                <div className="karte-titel" style={{ marginBottom: 2 }}>{t.zeilen.length} Zeilen · {t.spalten.length} Spalten</div>
                <div className="sehr-leise">{erg.quelle}{tabellen.length > 1 ? ` · ${tabellen.length} Tabellen – jede kommt auf ein eigenes Blatt` : ''}</div>
              </div>
              <div className="zeile" style={{ gap: 14 }}>
                <Schalter an={!!kopf[aktiv]} onChange={(an) => setKopf({ ...kopf, [aktiv]: an })}>Erste Zeile ist Überschrift</Schalter>
              </div>
            </div>
            {tabellen.length > 1 && (
              <div style={{ marginTop: 14 }}>
                <Reiter reiter={tabellen.map((x, i) => [i, `${x.titel} (${x.zeilen.length})`])} aktiv={aktiv} onChange={setAktiv} />
              </div>
            )}
            <div style={{ marginTop: 14 }}>
              {pruefung.length ? (
                <Hinweis art="warnung"><b>Bitte prüfen:</b> {pruefung.join(' · ')}</Hinweis>
              ) : <Hinweis art="ok">Keine Auffälligkeiten: keine leeren Zellen, keine doppelten Zeilen.</Hinweis>}
            </div>
            <div className="einfuegen-tabelle">
              <table>
                <thead><tr><th className="nr">#</th>{t.spalten.map((s, i) => <th key={i}>{s}</th>)}</tr></thead>
                <tbody>
                  {t.zeilen.slice(0, VORSCHAU).map((z, i) => (
                    <tr key={i}><td className="nr">{i + 1}</td>{t.spalten.map((_, j) => <td key={j} className={z[j] ? '' : 'leer'}>{z[j]}</td>)}</tr>
                  ))}
                </tbody>
              </table>
            </div>
            {t.zeilen.length > VORSCHAU && <div className="sehr-leise" style={{ marginTop: 8 }}>Vorschau zeigt die ersten {VORSCHAU} Zeilen – in der Excel-Datei sind alle {t.zeilen.length}.</div>}
          </Karte>
          <Karte>
            <div className="zeile-zwischen" style={{ flexWrap: 'wrap', gap: 12 }}>
              <div className="zeile" style={{ gap: 10, flex: 1, minWidth: 260 }}>
                <input className="feld" style={{ maxWidth: 360 }} value={name} onChange={(e) => setName(e.target.value)} aria-label="Dateiname" />
                <span className="sehr-leise">.xlsx</span>
              </div>
              <div className="zeile">
                <Knopf icon={RotateCcw} onClick={() => { setErg(null); setPruefung([]) }}>Neue Tabelle</Knopf>
                <Knopf art="haupt" icon={Download} laeuft={ladeExcel}
                  onClick={() => losExcel(() => herunterladen('/einfuegen/excel', { dateiname: name, tabellen }, `${name}.xlsx`), 'Excel gespeichert')}>
                  Als Excel herunterladen
                </Knopf>
              </div>
            </div>
            <div className="sehr-leise" style={{ marginTop: 10 }}>
              {pruefung.length ? <AlertTriangle size={13} style={{ verticalAlign: -2 }} /> : <CheckCircle2 size={13} style={{ verticalAlign: -2 }} />}{' '}
              Zahlen werden in Excel als Zahlen gespeichert (z.B. «1'234.50», «CHF 12.50»). Artikelnummern, EAN und Werte mit führender Null bleiben, wie sie sind.
            </div>
          </Karte>
        </>
      )}
    </div>
  )
}
