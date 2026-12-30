// PDF erstellen: Texte, Tabellen, Bilder und fertige Dateien in der gewünschten Reihenfolge zu einem sauberen Dokument
import { useEffect, useRef, useState } from 'react'
import { AlignLeft, ArrowDown, ArrowUp, Download, FileText, Image as BildIcon, Presentation, RotateCcw, Table2, X } from 'lucide-react'
import { hochladen, pdfLaden, post } from '../api'
import { useThema } from '../anzeige'
import { useNachruecken } from '../fluss'
import { Geprueft, Lichtbild, Seite } from '../pdf'
import { useEinstellung } from '../profil'
import { istTabelle, n } from '../texte'
import { Ablage, Auswahl, Feld, Hinweis, Karte, KartenTitel, Knopf, Kopf, Laedt, Schalter, Segmente, useAktion, useBleibt, useMeldung, useZiehen, verschoben } from '../ui'

const TYPEN = ['pdf', 'xlsx', 'xlsm', 'csv', 'docx', 'pptx', 'png', 'jpg', 'jpeg', 'webp', 'txt', 'md']
const ART = { pdf: ['PDF', FileText], tabelle: ['Tabelle', Table2], bild: ['Bild', BildIcon], text: ['Text', AlignLeft], office: ['Office', Presentation] }
const LEER = { titel: '', unter: '', bausteine: [], format: 'auto' }
let nr = 0
const neu = (x) => ({ k: `b${Date.now().toString(36)}${(nr += 1)}`, ...x })
const alsCsv = (text) => text.replace(/\r/g, '').split('\n').filter((z) => z.trim()).map((z) => z.split('\t').map((c) => `"${c.replace(/"/g, '""')}"`).join(';')).join('\n')

function Baustein({ b, i, anzahl, aendern, weg, schieben, ziehen, art }) {
  const { zustand, ...z } = ziehen(i), [name, Icon] = ART[art] || ART.text
  const x = (w) => aendern(b.k, w)
  return (
    <div className={`baustein ${zustand}`} data-k={b.k} {...z}>
      <span className="ic" aria-hidden="true"><Icon size={21} /></span>
      <div style={{ minWidth: 0 }}><div className="name" title={b.name}>{b.name || name}</div><small>{b.info}</small></div>
      <div className="zeile" style={{ gap: '.1rem', flexWrap: 'nowrap' }}>
        <Knopf className="klein" art="leise" icon={ArrowUp} title="Nach oben" disabled={!i} onClick={() => schieben(i, i - 1)} /><Knopf className="klein" art="leise" icon={ArrowDown} title="Nach unten" disabled={i === anzahl - 1} onClick={() => schieben(i, i + 1)} />
        <Knopf className="klein" art="leise" icon={X} title="Entfernen" onClick={() => weg(b.k)} /></div>
      <div className="baustein-mehr">
        {art === 'text' && <textarea className="feld" value={b.text || ''} autoFocus={!b.text} aria-label="Text" placeholder={'# Überschrift\nEin Absatz mit **fetten** Wörtern.\n- Punkt\n- noch ein Punkt'} onChange={(e) => x({ text: e.target.value })} />}
        {(art === 'pdf' || art === 'office') && <Feld titel="Welche Seiten"><input className="feld" style={{ maxWidth: '14rem' }} value={b.seitenwahl || ''} placeholder={b.seiten ? `alle ${b.seiten}, oder z.B. 1-3, 5` : 'alle, oder z.B. 1-3, 5'} onChange={(e) => x({ seitenwahl: e.target.value })} /></Feld>}
        {art === 'tabelle' && (
          <div className="zeile" style={{ gap: '.4rem 1.4rem' }}>
            {b.genau && <Segmente name="Darstellung" wert={b.wie_excel ? 'excel' : 'sauber'} onChange={(v) => x({ wie_excel: v === 'excel' })} optionen={[['sauber', 'Sauber gesetzt'], ['excel', 'Genau wie in Excel']]} />}
            {!b.wie_excel && <Schalter an={b.diagramm} onChange={(diagramm) => x({ diagramm })}>Diagramm dazu</Schalter>}
          </div>
        )}
        {art === 'bild' && <Feld titel="Text unter dem Bild"><input className="feld" value={b.text || ''} onChange={(e) => x({ text: e.target.value })} /></Feld>}
        {(b.hinweise || []).slice(0, 3).map((h) => <span key={h} className="sehr-leise">{h}</span>)}
      </div>
    </div>
  )
}

export default function Pdf() {
  const { farbe } = useThema()
  const [s, setS] = useBleibt('pdf-stand', LEER)
  const [erg, setErg] = useBleibt('pdf-ergebnis', null)
  const [ausgabe, merken] = useEinstellung('ausgabe')
  const [baut, setBaut] = useState(false)
  const [fehler, setFehler] = useState(null)
  const [gross, setGross] = useState(null)
  const [laeuft, los] = useAktion()
  const melden = useMeldung()
  const liste = useRef(null), lauf = useRef(0), gebaut = useRef(erg?.sig)
  useNachruecken(liste)
  const setzen = (x) => setS((a) => ({ ...a, ...x }))
  const setB = (f) => setS((a) => ({ ...a, bausteine: f(a.bausteine) }))
  const schieben = (von, nach) => setB((l) => verschoben(l, von, nach))
  const ziehen = useZiehen(schieben)
  const inhalt = s.bausteine.filter((b) => b.art !== 'text' || (b.text || '').trim())
  const sig = JSON.stringify([s.titel, s.unter, s.format, inhalt, ausgabe.groesse, ausgabe.fusszeile, ausgabe.seitenzahl])

  const laden = async (dateien) => {
    for (const datei of dateien) {
      const r = await los(() => hochladen('/pdf/baustein', { datei }))
      if (r) setB((l) => [...l, neu(r.art === 'text' ? { art: 'text', name: r.name, info: r.info, text: r.text } : { id: r.id, art: r.art, name: r.name, info: r.info, seiten: r.seiten, genau: r.genau, hinweise: r.hinweise })])
    }
  }
  const ladenRef = useRef(laden); ladenRef.current = laden
  useEffect(() => {                                            // Bild, Tabelle oder Text mit Strg+V irgendwo auf der Seite
    const f = (e) => {
      if (['INPUT', 'TEXTAREA'].includes(e.target?.tagName) || e.defaultPrevented) return
      const bild = [...(e.clipboardData?.items || [])].find((x) => x.type.startsWith('image/')), text = e.clipboardData?.getData('text/plain') || ''
      if (istTabelle('', text)) { e.preventDefault(); ladenRef.current([new File([`\uFEFF${alsCsv(text)}`], 'Eingefügte Tabelle.csv')]) }
      else if (bild) { e.preventDefault(); ladenRef.current([new File([bild.getAsFile()], 'Zwischenablage.png', { type: 'image/png' })]) }
      else if (text.trim()) { e.preventDefault(); setS((a) => ({ ...a, bausteine: [...a.bausteine, neu({ art: 'text', name: 'Text', text })] })) }
    }
    window.addEventListener('paste', f)
    return () => window.removeEventListener('paste', f)
  }, [setS])

  useEffect(() => {
    if (gebaut.current === sig) return undefined
    if (!inhalt.length) { gebaut.current = sig; setErg(null); setFehler(null); return undefined }
    const t = setTimeout(async () => {
      const meine = ++lauf.current
      setBaut(true)
      try {
        const r = await post('/pdf/bauen', { titel: s.titel, unter: s.unter, bausteine: inhalt, optionen: { format: s.format, groesse: ausgabe.groesse, fusszeile: ausgabe.fusszeile, seitenzahl: ausgabe.seitenzahl } })
        if (meine === lauf.current) { gebaut.current = sig; setErg({ ...r, sig }); setFehler(null) }
      } catch (e) { if (meine === lauf.current) { gebaut.current = sig; setFehler(e.message) } } finally { if (meine === lauf.current) setBaut(false) }
    }, erg ? 600 : 60)
    return () => clearTimeout(t)
  }, [sig]) // eslint-disable-line react-hooks/exhaustive-deps
  const weg = (k) => { const i = s.bausteine.findIndex((b) => b.k === k), b = s.bausteine[i]; setB((l) => l.filter((x) => x.k !== k)); melden(`«${b.name}» entfernt`, 'ok', { text: 'Rückgängig', los: () => setB((l) => { const q = [...l]; q.splice(i, 0, b); return q }) }) }
  const leer = !s.bausteine.length

  return (
    <div>
      <Kopf titel="PDF erstellen" icon={FileText} farbe={farbe('pdf')} hilfe="pdf" text="Texte, Tabellen, Bilder und fertige Dateien werden ein sauberes PDF, in deiner Reihenfolge." />
      <div className={leer ? 'stapel' : 'werkbank jg'}>
        <div className="stapel">
          <Ablage typen={TYPEN} mehrere gross={leer} kompakt={!leer} laeuft={laeuft} onDateien={laden} text={leer ? 'Dateien hierher ziehen' : 'Weitere Dateien hierher ziehen'}
            unter={leer ? <>PDF, Excel, Word, PowerPoint, Bilder oder Text. Kopiertes geht auch: <span className="tasten"><kbd>Strg</kbd> + <kbd>V</kbd></span></> : 'PDF, Excel, Word, PowerPoint, Bild oder Text'} />
          <div className="zeile"><Knopf icon={AlignLeft} onClick={() => setB((l) => [...l, neu({ art: 'text', name: 'Text', text: '' })])}>{leer ? 'Mit einem Text beginnen' : 'Text hinzufügen'}</Knopf>
            {!leer && <Knopf art="leise" icon={RotateCcw} onClick={() => { const alt = s; setS(LEER); melden('Alles entfernt', 'ok', { text: 'Rückgängig', los: () => setS(alt) }) }}>Neu beginnen</Knopf>}</div>
          {!leer && (
            <>
              <div className="stapel" style={{ gap: '.6rem' }} ref={liste}>{s.bausteine.map((b, i) => <Baustein key={b.k} b={b} i={i} art={b.art} anzahl={s.bausteine.length} ziehen={ziehen} schieben={schieben} weg={weg} aendern={(k, x) => setB((l) => l.map((q) => (q.k === k ? { ...q, ...x } : q)))} />)}</div>
              <Karte>
                <KartenTitel unter="Gilt für die Seiten, die der Assistent setzt. Fertige PDFs bleiben, wie sie sind.">Titel und Seiten</KartenTitel>
                <div className="stapel">
                  <div className="raster raster-2"><Feld titel="Titel" hilfe="Leer: ohne Titelblock"><input className="feld" value={s.titel} onChange={(e) => setzen({ titel: e.target.value })} /></Feld><Feld titel="Untertitel"><input className="feld" value={s.unter} disabled={!s.titel.trim()} onChange={(e) => setzen({ unter: e.target.value })} /></Feld></div>
                  <div className="raster raster-2"><Feld titel="Format"><Auswahl wert={s.format} onChange={(format) => setzen({ format })} optionen={[['auto', 'Automatisch (quer bei breiten Tabellen)'], ['hoch', 'Hochformat'], ['quer', 'Querformat']]} /></Feld><Feld titel="Schriftgrösse"><Auswahl wert={ausgabe.groesse} onChange={(groesse) => merken({ groesse })} optionen={[['klein', 'Klein'], ['normal', 'Normal'], ['gross', 'Gross']]} /></Feld></div>
                  <div className="raster raster-2" style={{ alignItems: 'end' }}><Feld titel="Fusszeile"><input className="feld" value={ausgabe.fusszeile} placeholder="Dein Name und Datum" onChange={(e) => merken({ fusszeile: e.target.value })} /></Feld><Schalter an={ausgabe.seitenzahl} onChange={(seitenzahl) => merken({ seitenzahl })}>Seitenzahlen</Schalter></div>
                </div>
              </Karte>
            </>
          )}
        </div>
        {!leer && (
          <aside className="jg-vorschau"><Karte>
            <div className="zeile-zwischen" style={{ marginBottom: '.9rem' }}><h2 className="karte-titel">Vorschau{baut && <span className="dreher" style={{ color: 'var(--akzent-text)' }} aria-label="wird angepasst" />}</h2>{erg && <span className="leise">{n(erg.seiten, 'Seite', 'Seiten')}</span>}</div>
            {fehler ? <Hinweis art="fehler">{fehler}</Hinweis> : !inhalt.length ? <p className="leise" style={{ margin: 0 }}>Schreib links etwas, dann erscheint hier die erste Seite.</p> : !erg ? <Laedt text="Die Seiten entstehen …" />
              : <div className="jg-folien pdf">{Array.from({ length: erg.seiten }, (_, i) => <Seite key={i} nr={i + 1} mass={erg.masse?.[i] || '210 / 297'} bild={`/api/pdf/bild/${erg.token}/${i}?b=560`} onClick={() => setGross(i)} />)}</div>}
          </Karte></aside>
        )}
      </div>
      {erg && !fehler && !leer && (
        <div className="insel" role="group" aria-label="Herunterladen" style={{ marginTop: 'var(--abstand)' }}>
          <div className="insel-text"><b title={erg.name}>{erg.name}</b><span>{baut ? 'wird angepasst …' : erg.hinweise?.[0] || n(erg.seiten, 'Seite', 'Seiten')}</span></div>
          <Geprueft zahlen={erg.pruefung?.zellen} falsch={erg.pruefung?.fehlen?.length} was="Angaben" text="nachgeprüft" />
          <Knopf art="haupt" icon={Download} disabled={baut} laeuft={laeuft} onClick={() => los(() => pdfLaden(erg.token, erg.name), 'PDF gespeichert – im Ordner «Downloads»')}>PDF herunterladen</Knopf>
        </div>
      )}
      {gross !== null && erg && <Lichtbild src={`/api/pdf/bild/${erg.token}/${gross}?b=1500`} titel={`Seite ${gross + 1}`} zu={() => setGross(null)} />}
    </div>
  )
}
