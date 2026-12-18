// Präsentation erstellen: Jahresgespräch (Eingabe-Excel -> 17 Folien im Muster) oder aus beliebiger Excel
import { useEffect, useState } from 'react'
import { Check, CheckCircle2, Download, FileSpreadsheet, Info, Plus, Presentation, Sparkles, Table2, X } from 'lucide-react'
import { get, hochladen, tokenLaden } from '../api'
import { Ablage, Auswahl, Badge, Feld, Hinweis, Karte, Klapp, Knopf, Kopf, Laedt, Schalter, Schritte, useAktion, useDaten } from '../ui'
import { useThema } from '../Layout'

const ARTEN = {
  jg: ['Jahresgespräch', 'Eingabe-Excel ausfüllen, fertig sind 17 Folien im Brack-Muster – mit Umsatz, Lager, WEP und Marketing.', Presentation],
  tab: ['Aus beliebiger Excel', 'Jede Tabelle wird zu Folien in eurer Vorlage: Titel, eine Folie pro Tabellenblatt, übersichtlich formatiert.', Table2],
}
const VORSCHAU = {
  jg: ['Alltron × Lieferant', 'Agenda', 'Umsatz & Marge', 'Top-Artikel', 'Lagerwert & Reichweite', 'Slow- & Nonmover', 'WEP-Auswertung', 'Marketing', 'Ziele nächstes Jahr'],
  tab: ['Titel aus Dateiname', 'Tabellenblatt 1', 'Tabellenblatt 2', 'Tabellenblatt 3'],
}
const SCHLICHT = '__schlicht__'
const ANDERE = '__andere__'

function Folien({ titel, max = 9 }) {
  return (
    <>
      <div className="folien">
        {titel.slice(0, max).map((t, i) => (i === 0
          ? <div key={i} className="folie titel"><div className="t">{t}</div></div>
          : (
            <div key={i} className="folie"><div className="t">{t}</div>
              <div className="inh">{[0, 1, 2, 3].map((j) => <i key={j} style={{ height: `${35 + ((i * 17 + j * 23) % 60)}%` }} />)}</div>
              <span className="nr">{i + 1}</span></div>
          )))}
      </div>
      {titel.length > max && <div className="sehr-leise" style={{ marginTop: 10 }}>+ {titel.length - max} weitere Folien</div>}
    </>
  )
}

export default function Praesentation() {
  const { farbe } = useThema()
  const [art, setArt] = useState('jg')
  const [info, neuInfo] = useDaten(() => get('/praesentation/info'))
  const [excel, setExcel] = useState(null)
  const [pruefung, setPruefung] = useState(null)
  const [bilder, setBilder] = useState([])
  const [ohneBilder, setOhneBilder] = useState(false)
  const [vorlageWahl, setVorlageWahl] = useState(null)
  const [vorlageDatei, setVorlageDatei] = useState(null)
  const [merken, setMerken] = useState(false)
  const [erg, setErg] = useState(null)
  const [geladen, setGeladen] = useState(false)
  const [laeuft, los] = useAktion()

  useEffect(() => { if (info && vorlageWahl === null) setVorlageWahl(info.vorlagen[0] || SCHLICHT) }, [info, vorlageWahl])
  const neu = () => { setExcel(null); setPruefung(null); setBilder([]); setErg(null); setGeladen(false); setVorlageDatei(null) }
  const artWaehlen = (a) => { if (a !== art) { setArt(a); neu() } }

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
    if (r) { setErg(r); if (merken) neuInfo() }
  }

  const namen = new Set(bilder.map((b) => b.name.toLowerCase()))
  const bereit = pruefung && (art === 'jg' ? pruefung.ist_jg && info?.muster : (pruefung.tabellen?.length > 0))
  const schritt = erg ? 2 : excel ? 1 : 0
  return (
    <div>
      <Kopf titel="Präsentation erstellen" icon={Presentation} farbe={farbe('praesentation')} text="Excel auf die Fläche ziehen – die fertige PowerPoint in eurer Vorlage kommt zurück." />
      <div className="raster raster-2">
        {Object.entries(ARTEN).map(([k, [titel, text, Icon]]) => (
          <button key={k} type="button" className={`art-karte ${art === k ? 'an' : ''}`} onClick={() => artWaehlen(k)} aria-pressed={art === k}>
            <span className="ic"><Icon size={26} /></span>
            <span style={{ flex: 1 }}>
              <span className="zeile" style={{ fontSize: 20, fontWeight: 750 }}>{titel}{art === k && <Badge farbe="akzent">gewählt</Badge>}</span>
              <span style={{ display: 'block', color: 'var(--text2)', fontSize: 15, marginTop: 4 }}>{text}</span>
            </span>
          </button>
        ))}
      </div>
      <div className="abstand" />
      <Schritte aktiv={schritt} erledigt={geladen ? 3 : schritt} />
      <div className="raster" style={{ gridTemplateColumns: '3fr 2fr', alignItems: 'start', gap: 26 }}>
        <div className="spalte" style={{ gap: 18 }}>
          <Karte>
            <div className="abschnitt">1 · Datei</div>
            {!excel ? (
              <Ablage gross typen={art === 'jg' ? ['xlsx'] : ['xlsx', 'xls', 'csv']} onDateien={([f]) => pruefen(f)}
                text={art === 'jg' ? 'Eingabe-Excel hierher ziehen' : 'Excel oder CSV hierher ziehen'} />
            ) : (
              <div className="datei"><FileSpreadsheet size={18} style={{ color: 'var(--akzent-text)' }} /><span className="name">{excel.name}</span>
                <Knopf art="leise" className="klein rund" icon={X} onClick={neu} aria-label="Andere Datei" /></div>
            )}
            {art === 'jg' && info && (info.muster
              ? <div className="sehr-leise" style={{ marginTop: 10 }}><CheckCircle2 size={14} style={{ verticalAlign: -2, color: 'var(--gruen)' }} /> Muster: vorlagen/{info.muster}</div>
              : (
                <div style={{ marginTop: 18 }}>
                  <div className="abschnitt">Einmalig · Muster-Präsentation</div>
                  <div className="sehr-leise" style={{ marginBottom: 10 }}>Lade einmal die Steffen-Präsentation (17 Folien) hoch. Sie wird danach für alle Lieferanten verwendet.</div>
                  <Ablage kompakt typen={['pptx']} text="Muster-Präsentation (.pptx) hierher ziehen"
                    onDateien={async ([f]) => { if (await los(() => hochladen('/praesentation/muster', { datei: f }), 'Muster gespeichert')) neuInfo() }} />
                </div>
              ))}
            {art === 'tab' && info && (
              <div className="spalte" style={{ marginTop: 16 }}>
                <Feld titel="Vorlage" hilfe="Gespeicherte Vorlagen liegen im Ordner «vorlagen».">
                  <Auswahl wert={vorlageWahl || SCHLICHT} onChange={setVorlageWahl}
                    optionen={[...info.vorlagen.map((v) => [v, v]), [SCHLICHT, 'Schlichtes Design (ohne Vorlage)'], [ANDERE, 'Andere Vorlage hochladen …']]} />
                </Feld>
                {vorlageWahl === ANDERE && (
                  <>
                    <Ablage kompakt typen={['pptx', 'potx']} text="Eigene Vorlage (.pptx) hierher ziehen" dateien={vorlageDatei ? [vorlageDatei] : []}
                      onDateien={([f]) => setVorlageDatei(f)} entfernen={() => setVorlageDatei(null)} />
                    <Schalter an={merken} onChange={setMerken}>Für nächstes Mal merken</Schalter>
                  </>
                )}
              </div>
            )}
          </Karte>

          {excel && (
            <Karte>
              <div className="abschnitt">2 · Prüfen</div>
              {!pruefung && <Laedt text="Excel wird geprüft …" />}
              {pruefung && art === 'jg' && !pruefung.ist_jg && (
                <>
                  <Hinweis art="warnung">Das sieht nicht nach der Jahresgespräch-Eingabe-Excel aus (die Felder «Lieferant» und «Jahr» fehlen).</Hinweis>
                  <Knopf icon={Table2} onClick={() => { setArt('tab'); pruefen(excel, 'tab') }}>Stattdessen als normale Präsentation erstellen</Knopf>
                </>
              )}
              {pruefung?.ist_jg && (
                <>
                  <h3 style={{ fontSize: 20, marginBottom: 12 }}>Alltron × {pruefung.lieferant} · Jahresgespräch {pruefung.jahr}</h3>
                  <Ablage kompakt mehrere typen={['png', 'jpg', 'jpeg']} text="Logo und Screenshots hierher ziehen" unter="mehrere auf einmal möglich"
                    dateien={bilder} onDateien={(l) => setBilder((b) => [...b, ...l])} entfernen={(i) => setBilder((b) => b.filter((_, j) => j !== i))} />
                  {pruefung.bilder.length > 0 && (
                    <>
                      <div className="sehr-leise" style={{ marginTop: 12 }}>Bilder aus der Excel: {pruefung.bilder.filter((b) => namen.has(b.datei.toLowerCase())).length} von {pruefung.bilder.length} da – fehlende werden Platzhalter, die du später in PowerPoint ersetzt.</div>
                      <div className="badges" style={{ marginTop: 8 }}>
                        {pruefung.bilder.map((b) => (namen.has(b.datei.toLowerCase())
                          ? <Badge key={b.feld} farbe="gruen" icon={Check} title={b.datei}>{b.beschriftung}</Badge>
                          : <Badge key={b.feld} title={b.datei}>○ {b.beschriftung}</Badge>))}
                      </div>
                    </>
                  )}
                  <div style={{ marginTop: 14 }}><Schalter an={ohneBilder} onChange={setOhneBilder}>Ohne Bilder erstellen (überall Platzhalter)</Schalter></div>
                  {!info?.muster && <Hinweis>Zuerst oben die Muster-Präsentation hineinziehen.</Hinweis>}
                </>
              )}
              {pruefung && art === 'tab' && (pruefung.tabellen?.length ? (
                <>
                  <h3 style={{ fontSize: 20, marginBottom: 10 }}>{pruefung.name.replace(/\.[^.]+$/, '')}</h3>
                  <div className="badges">{pruefung.tabellen.map((t) => <Badge key={t.blatt} farbe="gruen">▦ {t.blatt} · {t.zeilen} Zeilen · {t.spalten} Spalten</Badge>)}</div>
                  <div className="sehr-leise" style={{ marginTop: 8 }}>Daraus werden etwa {pruefung.folien} Folien.</div>
                </>
              ) : <Hinweis art="fehler">In der Datei wurde keine Tabelle gefunden.</Hinweis>)}
              {bereit && !erg && (
                <div style={{ marginTop: 18 }}>
                  <Knopf art="haupt" className="gross breit" icon={Sparkles} laeuft={laeuft} onClick={erstellen}>Präsentation erstellen</Knopf>
                </div>
              )}
            </Karte>
          )}

          {erg && (
            <Karte>
              <div className="fertig">
                <span className="fertig-icon"><Check size={36} /></span>
                <div><div style={{ fontSize: 24, fontWeight: 800 }}>Fertig – {erg.titel.length} Folien</div><div className="leise">{erg.name}</div></div>
              </div>
              <div className="raster" style={{ gridTemplateColumns: '3fr 2fr', marginTop: 18 }}>
                <Knopf art="haupt" icon={Download} onClick={async () => { await tokenLaden(erg.token, erg.name); setGeladen(true) }}>PowerPoint herunterladen</Knopf>
                <Knopf icon={Plus} onClick={neu}>Neue Präsentation</Knopf>
              </div>
              {erg.hinweise?.length > 0 && (
                <div style={{ marginTop: 14 }}>
                  <Klapp titel={`${erg.hinweise.length} Hinweise – Felder, die leer waren oder nicht passten`} icon={Info}>
                    <ul style={{ margin: 0, paddingLeft: 20 }}>{erg.hinweise.map((h) => <li key={h}>{h}</li>)}</ul>
                  </Klapp>
                </div>
              )}
            </Karte>
          )}
        </div>
        <Karte>
          <div className="abschnitt">{erg ? 'Deine Folien' : 'So sieht das Ergebnis aus'}</div>
          <Folien titel={erg ? erg.titel : VORSCHAU[art]} />
          {!erg && <div className="sehr-leise" style={{ marginTop: 12 }}>Vorschau mit Beispieltiteln. Nach dem Erstellen siehst du hier die echten Folien.</div>}
        </Karte>
      </div>
    </div>
  )
}
