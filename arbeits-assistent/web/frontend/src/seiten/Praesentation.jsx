// Präsentation erstellen: Jahresgespräch (Eingabe-Excel -> 17 Folien im Muster) oder aus beliebiger Excel
import { useEffect, useState } from 'react'
import { Check, CheckCircle2, Circle, Download, FileSpreadsheet, Info, Plus, Presentation, Sparkles, Table2 } from 'lucide-react'
import { get, hochladen, tokenLaden } from '../api'
import { Ablage, Auswahl, Badge, DateiZeile, Feld, Hinweis, Karte, KartenTitel, Klapp, Knopf, Kopf, Laedt, Schalter, Schritte, useAktion, useBleibt, useDaten } from '../ui'
import { n } from '../texte'
import { useThema } from '../anzeige'

const ARTEN = {
  jg: ['Jahresgespräch', 'Eingabe-Excel ausfüllen, fertig sind 17 Folien: Umsatz, Lager, WEP, Marketing und Ziele.', Presentation],
  tab: ['Aus beliebiger Excel', 'Jedes Tabellenblatt wird zu einer Folie in eurer Vorlage.', Table2],
}
const VORSCHAU = {
  jg: ['Jahresgespräch mit Lieferant', 'Agenda', 'Umsatz und Marge', 'Top-Artikel', 'Lagerwert und Reichweite', 'Slow- und Nonmover', 'WEP-Auswertung', 'Marketing', 'Ziele nächstes Jahr'],
  tab: ['Titel aus dem Dateinamen', 'Tabellenblatt 1', 'Tabellenblatt 2', 'Tabellenblatt 3'],
}
const SCHLICHT = '__schlicht__', ANDERE = '__andere__'

function Folien({ titel, max = 12 }) {
  return (
    <>
      <div className="folien">
        {titel.slice(0, max).map((t, i) => (i === 0 ? <div key={i} className="folie titel"><div className="t">{t}</div></div> : (
          <div key={i} className="folie"><div className="t">{t}</div><div className="inh" aria-hidden="true">{[0, 1, 2, 3].map((j) => <i key={j} style={{ height: `${35 + ((i * 17 + j * 23) % 60)}%` }} />)}</div></div>
        )))}
      </div>
      {titel.length > max && <p className="sehr-leise" style={{ margin: '.75rem 0 0' }}>und {titel.length - max} weitere Folien</p>}
    </>
  )
}

export default function Praesentation() {
  const { farbe } = useThema()
  const [art, setArt] = useBleibt('praes-art', 'jg')
  const [info, neuInfo] = useDaten(() => get('/praesentation/info'))
  const [excel, setExcel] = useBleibt('praes-excel', null)
  const [pruefung, setPruefung] = useBleibt('praes-pruefung', null)
  const [bilder, setBilder] = useBleibt('praes-bilder', [])
  const [ohneBilder, setOhneBilder] = useState(false)
  const [vorlageWahl, setVorlageWahl] = useBleibt('praes-vorlage', null)
  const [vorlageDatei, setVorlageDatei] = useBleibt('praes-vorlagedatei', null)
  const [merken, setMerken] = useState(false)
  const [erg, setErg] = useBleibt('praes-erg', null)
  const [geladen, setGeladen] = useBleibt('praes-geladen', false)
  const [laeuft, los] = useAktion()

  useEffect(() => { if (info && vorlageWahl === null) setVorlageWahl(info.vorlagen[0] || SCHLICHT) }, [info, vorlageWahl]) // eslint-disable-line react-hooks/exhaustive-deps
  const neu = () => { setExcel(null); setPruefung(null); setBilder([]); setErg(null); setGeladen(false); setVorlageDatei(null) }
  const pruefen = async (f, a = art) => {
    setExcel(f); setPruefung(null); setErg(null); setGeladen(false)
    const r = await los(() => hochladen('/praesentation/pruefen', { datei: f, art: a }))
    if (r) setPruefung(r); else setExcel(null)
  }
  const erstellen = async () => {
    const felder = { excel_id: pruefung.id, art, ohne_bilder: ohneBilder ? 'true' : 'false' }
    if (art === 'jg') felder.bilder = bilder
    else if (vorlageWahl === ANDERE && vorlageDatei) { felder.vorlage = vorlageDatei; felder.vorlage_merken = merken ? 'true' : 'false' }
    else if (vorlageWahl !== SCHLICHT && vorlageWahl !== ANDERE) felder.vorlage_name = vorlageWahl
    const r = await los(() => hochladen('/praesentation/erstellen', felder))
    if (r) { setErg(r); setGeladen(false); if (merken) neuInfo() }
  }
  const namen = new Set(bilder.map((b) => b.name.toLowerCase()))
  const bereit = pruefung && (art === 'jg' ? pruefung.ist_jg && info?.muster : pruefung.tabellen?.length > 0)
  const schritt = erg ? 2 : excel ? 1 : 0
  const kurzName = (excel?.name || '').replace(/\.[^.]+$/, '').replace(/[_-]+/g, ' ')
  const vorschau = art === 'tab' && pruefung?.tabellen?.length ? [kurzName, ...pruefung.tabellen.map((t) => t.blatt)]
    : art === 'jg' && pruefung?.ist_jg ? [`Jahresgespräch ${pruefung.jahr} mit ${pruefung.lieferant}`, ...VORSCHAU.jg.slice(1)] : VORSCHAU[art]
  return (
    <div>
      <Kopf titel="Präsentation erstellen" icon={Presentation} farbe={farbe('praesentation')} hilfe="praesentation" text="Aus einer Excel-Datei wird eine fertige PowerPoint in eurer Vorlage." />
      <div className="stapel">
        <div className="raster raster-2" role="group" aria-label="Art der Präsentation">
          {Object.entries(ARTEN).map(([k, [titel, text, Icon]]) => (
            <button key={k} type="button" className={`art-karte ${art === k ? 'an' : ''}`} onClick={() => { if (k !== art) { setArt(k); neu() } }} aria-pressed={art === k}>
              <span className="ic" aria-hidden="true"><Icon size={25} /></span>
              <span><b>{titel}{art === k && <Check size={19} aria-hidden="true" style={{ color: 'var(--akzent-text)' }} />}</b><small>{text}</small></span>
            </button>
          ))}
        </div>
        <Schritte aktiv={schritt} erledigt={geladen ? 3 : schritt} namen={['Excel wählen', 'Prüfen', 'PowerPoint herunterladen']} />
        {erg && (
          <Karte className="ergebnis">
            <div className="ergebnis-text"><span className="ergebnis-icon" aria-hidden="true"><Check size={30} strokeWidth={3} /></span><div><h2>Fertig – {n(erg.titel.length, 'Folie', 'Folien')}</h2><p>{erg.name}</p></div></div>
            <div className="zeile"><Knopf icon={Plus} onClick={neu}>Neue Präsentation</Knopf>
              <Knopf art="haupt" className="gross" icon={Download} onClick={async () => { if (await los(() => tokenLaden(erg.token, erg.name), 'PowerPoint gespeichert – im Ordner «Downloads»')) setGeladen(true) }}>PowerPoint herunterladen</Knopf></div>
          </Karte>
        )}
        <div className="raster raster-32">
          <div className="stapel">
            {!excel ? <Ablage gross typen={art === 'jg' ? ['xlsx'] : ['xlsx', 'xls', 'csv']} onDateien={([f]) => pruefen(f)} text={art === 'jg' ? 'Eingabe-Excel hierher ziehen' : 'Excel hierher ziehen'} />
              : <DateiZeile name={excel.name} icon={FileSpreadsheet} laeuft={!pruefung} entfernen={neu} entfernenText="Andere Datei" />}

            {art === 'jg' && info && (info.muster ? !erg && <div className="leise"><CheckCircle2 size={17} style={{ verticalAlign: '-.15em', color: 'var(--gruen)' }} aria-hidden="true" /> Muster-Präsentation ist hinterlegt.</div> : (
              <Karte>
                <KartenTitel unter="Nur einmal nötig: die fertige Jahresgespräch-Präsentation mit 17 Folien. Sie dient danach als Vorlage für alle Lieferanten.">Muster-Präsentation hinterlegen</KartenTitel>
                <Ablage kompakt typen={['pptx']} text="Muster-Präsentation hierher ziehen" onDateien={async ([f]) => { if (await los(() => hochladen('/praesentation/muster', { datei: f }), 'Muster gespeichert')) neuInfo() }} />
              </Karte>
            ))}
            {art === 'tab' && info && !erg && (
              <Karte>
                <Feld titel="Vorlage"><Auswahl wert={vorlageWahl || SCHLICHT} onChange={setVorlageWahl} optionen={[...info.vorlagen.map((v) => [v, v]), [SCHLICHT, 'Schlichtes Design (ohne Vorlage)'], [ANDERE, 'Andere Vorlage wählen …']]} /></Feld>
                {vorlageWahl === ANDERE && (
                  <div className="stapel" style={{ marginTop: '.85rem' }}>
                    <Ablage kompakt typen={['pptx', 'potx']} text="Eure PowerPoint-Vorlage hierher ziehen" dateien={vorlageDatei ? [vorlageDatei] : []} onDateien={([f]) => setVorlageDatei(f)} entfernen={() => setVorlageDatei(null)} />
                    <Schalter an={merken} onChange={setMerken}>Für nächstes Mal merken</Schalter>
                  </div>
                )}
              </Karte>
            )}
            {excel && !pruefung && <Laedt text="Die Excel wird geprüft …" />}
            {pruefung && art === 'jg' && !pruefung.ist_jg && (
              <Hinweis art="warnung" titel="Das ist nicht die Eingabe-Excel für das Jahresgespräch." rechts={<Knopf icon={Table2} onClick={() => { setArt('tab'); pruefen(excel, 'tab') }}>Als normale Präsentation</Knopf>}>Die Felder «Lieferant» und «Jahr» fehlen.</Hinweis>
            )}
            {pruefung && !erg && (pruefung.ist_jg || (art === 'tab' && pruefung.tabellen)) && (
              <Karte>
                {pruefung.ist_jg ? (
                  <div className="stapel">
                    <h2 className="karte-titel">Jahresgespräch {pruefung.jahr} mit {pruefung.lieferant}</h2>
                    <Ablage kompakt mehrere typen={['png', 'jpg', 'jpeg']} text="Logo und Screenshots hierher ziehen (freiwillig)" dateien={bilder} onDateien={(l) => setBilder((b) => [...b, ...l])} entfernen={(i) => setBilder((b) => b.filter((_, j) => j !== i))} />
                    {pruefung.bilder.length > 0 && (
                      <div>
                        <p style={{ margin: '0 0 .6rem' }}>In der Excel sind {n(pruefung.bilder.length, 'Bild', 'Bilder')} eingetragen, {pruefung.bilder.filter((b) => namen.has(b.datei.toLowerCase())).length} davon hast du dazugelegt. Für fehlende gibt es einen Platzhalter.</p>
                        <div className="badges">{pruefung.bilder.map((b) => { const da = namen.has(b.datei.toLowerCase()); return <Badge key={b.feld} farbe={da ? 'gruen' : ''} icon={da ? Check : Circle} title={b.datei}>{b.beschriftung}</Badge> })}</div>
                      </div>
                    )}
                    <Schalter an={ohneBilder} onChange={setOhneBilder}>Ohne Bilder erstellen (überall Platzhalter)</Schalter>
                    {!info?.muster && <Hinweis>Hinterlege zuerst oben die Muster-Präsentation.</Hinweis>}
                  </div>
                ) : pruefung.tabellen?.length ? (
                  <>
                    <h2 className="karte-titel" style={{ marginBottom: '.7rem' }}>Daraus werden etwa {n(pruefung.folien, 'Folie', 'Folien')}</h2>
                    <div className="badges">{pruefung.tabellen.map((t) => <Badge key={t.blatt} icon={Table2}>{t.blatt}: {n(t.zeilen, 'Zeile', 'Zeilen')}, {n(t.spalten, 'Spalte', 'Spalten')}</Badge>)}</div>
                  </>
                ) : <Hinweis art="fehler">In der Datei habe ich keine Tabelle gefunden.</Hinweis>}
                {bereit && <Knopf art="haupt" className="gross breit" icon={Sparkles} laeuft={laeuft} onClick={erstellen} style={{ marginTop: '1.1rem' }}>Präsentation erstellen</Knopf>}
              </Karte>
            )}
            {erg?.hinweise?.length > 0 && <Klapp titel={`${n(erg.hinweise.length, 'Hinweis', 'Hinweise')} zu leeren oder unpassenden Feldern`} icon={Info}><ul style={{ margin: 0, paddingLeft: '1.25rem' }}>{erg.hinweise.map((h) => <li key={h}>{h}</li>)}</ul></Klapp>}
          </div>
          <Karte>
            <h2 className="karte-titel" style={{ marginBottom: '.9rem' }}>{erg ? 'Deine Folien' : 'So wird es aufgebaut'}</h2>
            <Folien titel={erg ? erg.titel : vorschau} />
            {!erg && <p className="sehr-leise" style={{ margin: '.85rem 0 0' }}>{(art === 'tab' ? pruefung : pruefung?.ist_jg) ? 'Vorschau. Die Folien selbst siehst du in PowerPoint.' : 'Beispiel. Sobald du eine Excel wählst, stehen hier deine Folien.'}</p>}
          </Karte>
        </div>
      </div>
    </div>
  )
}
