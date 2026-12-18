// Dokumente fragen: eigene Dokumente lokal durchsuchen und fragen (mit Quellen), Dokumente hinzufügen und einlesen
import { useEffect, useState } from 'react'
import { BookOpen, CheckCircle2, Cpu, ExternalLink, FileText, Folder, FolderOpen, HelpCircle, Lightbulb, RefreshCw, Search, Sparkles, StopCircle, Trash2 } from 'lucide-react'
import { del, get, hochladen, post } from '../api'
import { Ablage, Auswahl, Badge, Balken, Feld, Hinweis, Karte, Kennzahlen, Klapp, Knopf, Kopf, Laedt, Md, Tabelle, useAktion, useDaten } from '../ui'
import { useThema } from '../Layout'

const BEISPIELE = ['Welche Zahlungsbedingungen hat Lumina?', 'Was kostet PL-6060-40 netto?', 'Wie läuft eine Artikeleröffnung ab?']
const ART = { beide: 'Wort + Bedeutung', wort: 'Wortsuche', bedeutung: 'Bedeutung' }

function Quellen({ liste, titel }) {
  const [laeuft, los] = useAktion()
  return (
    <div style={{ marginTop: 14 }}>
      <div className="fett" style={{ marginBottom: 8 }}>{titel}</div>
      {liste.map((t, i) => (
        <div key={`${t.id}-${i}`} style={{ marginBottom: 10 }}>
          <Klapp titel={`[${i + 1}] ${t.quelle}`} icon={FileText} offen={i === 0}>
            <Md text={t.ausschnitt} />
            <div className="zeile-zwischen" style={{ marginTop: 8 }}>
              <span className="sehr-leise">Gefunden über: {ART[t.art] || ''}</span>
              <Knopf className="klein" icon={ExternalLink} laeuft={laeuft} onClick={() => los(() => post('/wissen/datei_oeffnen', { pfad: t.pfad }))}>Datei öffnen</Knopf>
            </div>
          </Klapp>
        </div>
      ))}
    </div>
  )
}

export default function Wissen() {
  const { farbe } = useThema()
  const [w, neu] = useDaten(() => get('/wissen'))
  const [frage, setFrage] = useState('')
  const [erg, setErg] = useState(null)
  const [dateien, setDateien] = useState([])
  const [ordner, setOrdner] = useState(null)
  const [weg, setWeg] = useState('')
  const [laeuft, los] = useAktion()
  const [sucht, losSuchen] = useAktion()
  const auftrag = w?.auftrag

  useEffect(() => {
    if (!auftrag?.laeuft) return undefined
    const t = setInterval(neu, 1200)
    return () => clearInterval(t)
  }, [auftrag?.laeuft, neu])

  const fragen = async (nurSuchen) => {
    if (!frage.trim()) return
    const r = await losSuchen(() => post('/wissen/fragen', { frage, nur_suchen: nurSuchen }))
    if (r) setErg(r)
  }
  if (!w) return <Laedt />
  const e = auftrag?.ergebnis
  return (
    <div>
      <Kopf titel="Dokumente fragen" icon={BookOpen} farbe={farbe('wissen')} text="Frag deine eigenen Dokumente – Datenblätter, Preislisten, Konditionen, Prozesse. Alles bleibt auf diesem Laptop." />
      <Kennzahlen liste={[['Dokumente', w.kennzahlen.dokumente], ['Abschnitte', w.kennzahlen.abschnitte],
        ['Suche', w.suche, `Wort + Sinn: findet auch Stellen mit anderen Worten (Modell ${w.modell}). Wortsuche: nur gleiche Wörter.`]]} />
      <Karte>
        <form className="frage-leiste" style={{ margin: 0, maxWidth: 'none' }} onSubmit={(x) => { x.preventDefault(); fragen(false) }}>
          <input value={frage} onChange={(x) => setFrage(x.target.value)} placeholder={`z.B. ${BEISPIELE[0]}`} aria-label="Deine Frage" />
          <Knopf type="button" icon={Search} disabled={sucht || !frage.trim()} onClick={() => fragen(true)} title="Sofort die passenden Stellen zeigen, ohne KI">Nur suchen</Knopf>
          <Knopf art="haupt" type="submit" icon={Sparkles} disabled={sucht || !frage.trim()}>Fragen</Knopf>
        </form>
        <div className="chips" style={{ justifyContent: 'flex-start', margin: '12px 0 0' }}>
          {w.kennzahlen.dokumente ? BEISPIELE.map((b) => <button key={b} type="button" className="pille" onClick={() => setFrage(b)}>{b}</button>)
            : <span className="sehr-leise">Noch keine Dokumente – unten unter «Dokumente» hinzufügen.</span>}
        </div>
        {sucht && <Laedt text="Suche in deinen Dokumenten und frage die lokale KI … (ohne Grafikkarte 10–40 s)" />}
        {erg && !sucht && (
          <div style={{ marginTop: 18, borderTop: '1px solid var(--linie)', paddingTop: 16 }}>
            {erg.nur_suchen ? (erg.treffer.length ? <Quellen liste={erg.treffer} titel={`${erg.treffer.length} passende Stellen`} />
              : <div className="sehr-leise">Nichts gefunden. Andere Wörter versuchen (z.B. Lieferantenname, Artikelnummer).</div>) : (
              <>
                <div className="badges" style={{ marginBottom: 10 }}>
                  {erg.ki ? <>
                    {erg.gefunden ? <Badge farbe="gruen" icon={CheckCircle2}>in deinen Dokumenten gefunden</Badge> : <Badge farbe="gelb" icon={HelpCircle}>nicht in deinen Dokumenten</Badge>}
                    <Badge icon={Cpu}>{erg.ki.modell} · {erg.ki.sekunden} s</Badge>
                  </> : erg.hinweis && <Badge farbe="gelb">KI nicht verfügbar</Badge>}
                </div>
                <Md text={erg.antwort} />
                {erg.quellen.length > 0 && <Quellen liste={erg.quellen} titel="Quellen" />}
                {erg.ki && erg.weitere.length > 0 && (
                  <Klapp titel={`Weitere ${erg.weitere.length} gefundene Stellen`} icon={Search}>
                    {erg.weitere.map((t, i) => <div key={i} className="verlauf-eintrag"><b>{t.quelle}</b><Md text={t.ausschnitt} className="leise" /></div>)}
                  </Klapp>
                )}
                <div className="sehr-leise" style={{ marginTop: 10 }}>Die Antwort stammt nur aus deinen Dokumenten. Bei Wichtigem kurz an der Quelle prüfen.</div>
              </>
            )}
          </div>
        )}
      </Karte>

      <h2 style={{ fontSize: 24, margin: '30px 0 16px' }}>Dokumente</h2>
      <div className="raster" style={{ gridTemplateColumns: '3fr 2fr', alignItems: 'start' }}>
        <Karte>
          <div className="fett" style={{ marginBottom: 10 }}>Hinzufügen</div>
          <Ablage mehrere typen={w.endungen.map((x) => x.replace('.', ''))} dateien={dateien} text="Dokumente hierher ziehen"
            unter="PDF, Word, Excel/CSV, PowerPoint, Text und HTML (z.B. Confluence-Export). Gescannte PDFs ohne Text gehen nicht."
            onDateien={(l) => setDateien((d) => [...d, ...l])} entfernen={(i) => setDateien((d) => d.filter((_, j) => j !== i))} />
          {dateien.length > 0 && (
            <Knopf art="haupt" style={{ marginTop: 14 }} laeuft={laeuft} disabled={auftrag?.laeuft}
              onClick={async () => { if (await los(() => hochladen('/wissen/hochladen', { dateien }))) { setDateien([]); neu() } }}>
              {dateien.length} Datei(en) übernehmen und einlesen
            </Knopf>
          )}
          {auftrag?.laeuft && (
            <div style={{ marginTop: 16 }}>
              <div className="leise klein" style={{ marginBottom: 6 }}>{auftrag.text}</div>
              <Balken anteil={auftrag.anteil} />
              <Knopf art="leise" className="klein" icon={StopCircle} style={{ marginTop: 8 }} onClick={() => post('/wissen/abbrechen').then(neu)}>Abbrechen</Knopf>
            </div>
          )}
          {auftrag && !auftrag.laeuft && (
            <div style={{ marginTop: 12 }}>
              {auftrag.fehler ? <Hinweis art="fehler">Einlesen abgebrochen: {auftrag.fehler}</Hinweis> : e && (
                <Hinweis art="ok">{e.neu || e.entfernt ? `${e.neu} Datei(en) neu/aktualisiert (${e.abschnitte} Abschnitte)${e.entfernt ? ` · ${e.entfernt} entfernt (nicht mehr im Ordner)` : ''}` : 'Alles aktuell – nichts Neues im Ordner.'}</Hinweis>
              )}
              {(e?.fehler || []).map((f) => <Hinweis key={f} art="warnung">{f}</Hinweis>)}
              {e?.ohne_vektor > 0 && <Hinweis>Ohne Bedeutungssuche eingelesen (Modell {w.modell} fehlt). Die Wortsuche funktioniert. Für bessere Treffer im Terminal: <code>ollama pull {w.modell}</code>, dann nochmals «Einlesen».</Hinweis>}
            </div>
          )}
        </Karte>
        <Karte>
          <div className="fett" style={{ marginBottom: 10 }}>Wissens-Ordner</div>
          <code style={{ display: 'block', padding: '10px 12px', borderRadius: 10, background: 'var(--hover)', fontSize: 13, wordBreak: 'break-all' }}>{w.ordner}</code>
          <div className="sehr-leise" style={{ margin: '10px 0' }}>Dateien einfach hier hineinkopieren (auch Unterordner) und «Einlesen» drücken. Geänderte Dateien werden neu gelesen, gelöschte entfernt.</div>
          <div className="raster raster-2">
            <Knopf art="haupt" icon={RefreshCw} disabled={auftrag?.laeuft} onClick={async () => { await los(() => post('/wissen/einlesen')); neu() }}>Einlesen</Knopf>
            <Knopf icon={FolderOpen} onClick={async () => { const r = await los(() => post('/wissen/ordner_oeffnen')); if (r && !r.ok) alert('Ordner öffnen geht nur unter Windows') }}>Ordner öffnen</Knopf>
          </div>
          <div style={{ marginTop: 12 }}>
            {ordner === null ? <Knopf art="leise" className="klein" icon={Folder} onClick={() => setOrdner(w.eigener_ordner || '')}>Anderen Ordner wählen</Knopf> : (
              <div className="spalte">
                <Feld titel="Ordnerpfad" hilfe="z.B. ein Ordner auf OneDrive mit euren Datenblättern. Leer = Standardordner.">
                  <input className="feld" value={ordner} onChange={(x) => setOrdner(x.target.value)} placeholder={w.standard_ordner} />
                </Feld>
                <div className="zeile">
                  <Knopf className="klein" onClick={async () => { if (await los(() => post('/wissen/ordner', { pfad: ordner }), 'Gespeichert')) { setOrdner(null); neu() } }}>Speichern</Knopf>
                  <Knopf art="leise" className="klein" onClick={() => setOrdner(null)}>Abbrechen</Knopf>
                </div>
              </div>
            )}
          </div>
        </Karte>
      </div>
      {!w.mit_bedeutung && <Hinweis><Lightbulb size={16} style={{ verticalAlign: -3 }} /> Tipp: Mit dem Modell <b>{w.modell}</b> (ca. 1.2 GB) findet die Suche auch Stellen mit anderen Worten (z.B. «Zahlungsziel» ↔ «30 Tage netto»). Im Terminal: <code>ollama pull {w.modell}</code>, dann «Einlesen». Ohne funktioniert die Wortsuche.</Hinweis>}
      {w.dokumente.length > 0 && (
        <div style={{ marginTop: 16 }}>
          <Klapp titel={`Eingelesene Dokumente (${w.dokumente.length})`} icon={Folder}>
            <Tabelle hoehe={340} daten={{ spalten: ['Datei', 'Seiten', 'Abschnitte', 'Eingelesen', 'Status'],
              zeilen: w.dokumente.map((d) => [d.name, d.seiten, d.abschnitte, (d.eingelesen || '').slice(0, 16).replace('T', ' '), d.fehler ? `Fehler: ${d.fehler}` : 'OK']), gesamt: w.dokumente.length }} />
            <div className="raster" style={{ gridTemplateColumns: '3fr 1fr', alignItems: 'end', marginTop: 12 }}>
              <Feld titel="Dokument entfernen"><Auswahl wert={weg} leer="Dokument wählen …" optionen={w.dokumente.map((d) => [String(d.id), `${d.name}  (${d.pfad})`])} onChange={setWeg} /></Feld>
              <Knopf art="gefahr" icon={Trash2} disabled={!weg} onClick={async () => {
                const r = await los(() => del(`/wissen/dokument/${weg}`))
                if (r) {
                  alert(r.geloescht ? 'Entfernt (Datei aus dem Wissens-Ordner gelöscht).'
                    : 'Aus der Suche entfernt. Die Datei liegt in deinem eigenen Ordner und wurde nicht gelöscht – nimm sie dort heraus, sonst kommt sie beim nächsten «Einlesen» zurück.')
                  setWeg(''); neu()
                }
              }}>Entfernen</Knopf>
            </div>
          </Klapp>
        </div>
      )}
    </div>
  )
}
