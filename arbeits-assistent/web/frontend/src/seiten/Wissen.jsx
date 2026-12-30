// Dokumente fragen: eigene Dokumente lokal durchsuchen und fragen (mit Quellen), hinzufügen, einlesen, entfernen
import { useEffect, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { BookOpen, CheckCircle2, ExternalLink, FileText, FolderOpen, HelpCircle, RefreshCw, Search, Settings, Sparkles, StopCircle, Trash2 } from 'lucide-react'
import { aufWarten, del, get, hochladen, post } from '../api'
import { Stellen, Tab } from '../Ergebnis'
import { Ablage, Badge, Balken, Feld, Hinweis, Karte, KartenTitel, Klapp, Knopf, Kopf, Laedt, Leer, Md, Suchfeld, Zustand, useAktion, useBleibt, useDaten, useFrage, useMeldung } from '../ui'
import { n, zeitText } from '../texte'
import { useThema } from '../anzeige'
import { PdfKnopf } from '../pdf'

// Antwort: sofort aus einer Tabelle, sonst Wort für Wort von der KI. Darunter die Stellen, aus denen sie kommt.
function Antwort({ erg, laeuft }) {
  if (erg.nur_suchen) return erg.treffer.length ? <><h3 className="unter-titel">{n(erg.treffer.length, 'passende Stelle', 'passende Stellen')}</h3><Stellen stellen={erg.treffer} /></> : <Hinweis>Nichts gefunden. Versuch es mit anderen Wörtern, zum Beispiel dem Lieferanten oder einer Artikelnummer.</Hinweis>
  const quellen = erg.quellen || erg.stellen || [], t = erg.tabelle
  return (
    <div className="stapel" aria-live="polite">
      {!laeuft && (
        <div className="badges">
          {erg.art === 'tabelle' ? <Badge farbe="gruen" icon={CheckCircle2}>Direkt aus der Tabelle, ohne KI</Badge>
            : !erg.gefunden ? <Badge farbe="gelb" icon={HelpCircle}>Steht nicht in deinen Dokumenten</Badge>
              : erg.ki ? <Badge farbe="gruen" icon={CheckCircle2}>In deinen Dokumenten gefunden</Badge> : <Badge farbe="gelb">Ohne KI: die beste Stelle</Badge>}
          {erg.zweifel?.length > 0 && <Badge farbe="gelb" icon={HelpCircle}>Bitte prüfen: {erg.zweifel.slice(0, 3).join(', ')} {erg.zweifel.length === 1 ? 'steht' : 'stehen'} so nicht in der Quelle</Badge>}
        </div>
      )}
      <div className="antwort-text">{erg.antwort ? <Md text={erg.antwort} /> : <Laedt text="Ich suche in deinen Dokumenten …" />}</div>
      {erg.hinweis && <p className="leise" style={{ margin: 0 }}>{erg.hinweis}</p>}
      {t && <div className="tab-rahmen"><Tab e={{ titel: quellen[0]?.quelle || 'Tabelle', spalten: t.spalten.map((name) => ({ name, art: 'text' })), zeilen: t.zeilen, gesamt: t.gesamt, treffer: t.treffer }} /></div>}
      {!t && quellen.length > 0 && <section><h3 className="unter-titel">Daher weiss ich das</h3><Stellen stellen={quellen} /></section>}
      {!laeuft && erg.weitere?.length > 0 && !t && <Klapp titel={`${n(erg.weitere.length, 'weitere Stelle', 'weitere Stellen')}, die passen könnten`} icon={Search}><Stellen stellen={erg.weitere} gemeint={0} /></Klapp>}
      {!laeuft && erg.gefunden && (
        <div className="zeile-zwischen">
          <span className="sehr-leise">{erg.ki ? `Von der KI geschrieben (${erg.ki.modell}, ${Math.max(1, Math.round(erg.ki.sekunden))} s). Bei Wichtigem kurz im Dokument nachschauen.` : `Quelle: ${quellen.map((q) => q.quelle).join(', ')}`}</span>
          <PdfKnopf className="klein" holen={() => post('/pdf/text', { titel: erg.frage || 'Antwort aus deinen Dokumenten', text: `${erg.antwort}\n\n## Quellen\n${quellen.map((q, i) => `${i + 1}. ${q.quelle}`).join('\n')}` })} />
        </div>
      )}
    </div>
  )
}

export default function Wissen() {
  const { farbe } = useThema()
  const [w, neu, fehler] = useDaten(() => get('/wissen'))
  const [frage, setFrage] = useBleibt('wissen-frage', '')
  const [erg, setErg] = useBleibt('wissen-erg', null)
  const [zwischen, setZwischen] = useState(null)         // solange die KI schreibt: Text und Stellen bisher
  const lauf = useRef(null)
  const [dateien, setDateien] = useState([])
  const [suche, setSuche] = useState('')
  const [ordner, setOrdner] = useState(null)
  const [params, setParams] = useSearchParams()
  const [laeuft, los] = useAktion()
  const [sucht, losSuchen] = useAktion()
  const eingabe = useRef(null)
  const melden = useMeldung()
  const fragenOb = useFrage()
  const auftrag = w?.auftrag

  useEffect(() => {
    if (!auftrag?.laeuft) return undefined
    const t = setInterval(neu, 1200)
    return () => clearInterval(t)
  }, [auftrag?.laeuft, neu])
  useEffect(() => {
    const f = params.get('frage')
    if (f === null || !w) return
    setFrage(f); setParams({}, { replace: true }); eingabe.current?.focus()
  }, [params, w]) // eslint-disable-line react-hooks/exhaustive-deps

  const fragen = async (nurSuchen, text = frage) => {
    if (!text.trim()) return
    setFrage(text)
    setErg(null); setZwischen({})
    const r = await losSuchen(async () => aufWarten(await post('/wissen/fragen', { frage: text, nur_suchen: nurSuchen }), (a) => { lauf.current = a.id; setZwischen({ antwort: a.zwischen?.text, stellen: a.zwischen?.stellen }) }))
    setZwischen(null); lauf.current = null
    if (r) setErg(r)
  }
  const aufnehmen = async (liste) => {
    setDateien(liste)
    if (await los(() => hochladen('/wissen/hochladen', { dateien: liste }))) { setDateien([]); neu() }
  }
  const entfernen = async (d) => {
    if (!await fragenOb({ titel: `«${d.name}» entfernen?`, text: 'Der Assistent beantwortet danach keine Fragen mehr zu diesem Dokument.', ja: 'Entfernen', gefahr: true })) return
    const r = await los(() => del(`/wissen/dokument/${d.id}`))
    if (r) { melden(r.geloescht ? 'Dokument entfernt' : 'Aus der Suche entfernt. Die Datei liegt noch in deinem eigenen Ordner. Nimm sie dort heraus, sonst kommt sie beim nächsten Einlesen zurück.', r.geloescht ? 'ok' : 'info'); neu() }
  }
  const kopf = <Kopf titel="Dokumente fragen" icon={BookOpen} farbe={farbe('wissen')} hilfe="wissen" text="Stell eine Frage. Die Antwort kommt aus deinen eigenen Dokumenten, mit Quelle." />
  if (!w) return <>{kopf}<Zustand fehler={fehler} neu={neu} /></>
  const e = auftrag?.ergebnis
  const q = suche.trim().toLowerCase()
  const docs = w.dokumente.filter((d) => !q || d.name.toLowerCase().includes(q))
  return (
    <div>
      {kopf}
      <div className="stapel">
        {w.dokumente.length > 0 && (
          <Karte>
            <form className="frage-leiste" style={{ marginTop: 0 }} onSubmit={(x) => { x.preventDefault(); fragen(false) }}>
              <input ref={eingabe} value={frage} onChange={(x) => setFrage(x.target.value)} placeholder="Was möchtest du wissen?" aria-label="Deine Frage" />
              <Knopf icon={Search} disabled={sucht || !frage.trim()} onClick={() => fragen(true)} title="Zeigt sofort die passenden Stellen, ohne KI">Nur suchen</Knopf>
              {sucht ? <Knopf icon={StopCircle} onClick={() => lauf.current && post(`/auftrag/${lauf.current}/abbrechen`)}>Stopp</Knopf> : <Knopf art="haupt" type="submit" icon={Sparkles} disabled={!frage.trim()}>Fragen</Knopf>}
            </form>
            {!erg && !sucht && w.beispiele.length > 0 && <div className="chips"><span className="leise" style={{ alignSelf: 'center' }}>Zum Beispiel:</span>{w.beispiele.map((b) => <button key={b} type="button" className="pille" onClick={() => fragen(false, b)}>{b}</button>)}</div>}
            {(zwischen || erg) && <div style={{ marginTop: '1.1rem' }}><Antwort erg={zwischen || erg} laeuft={!!zwischen} /></div>}
          </Karte>
        )}

        <div className="raster raster-32">
          <Karte>
            <KartenTitel icon={FileText} rechts={w.dokumente.length > 8 && <Suchfeld wert={suche} onChange={setSuche} placeholder="Dokument suchen …" name="Dokument suchen" />}>Deine Dokumente ({w.dokumente.length})</KartenTitel>
            {!w.dokumente.length ? <Leer icon={BookOpen} titel="Noch keine Dokumente">Füge Datenblätter, Konditionen oder Abläufe hinzu. Danach kannst du ihnen Fragen stellen.</Leer> : (
              <div className="dateien" style={{ marginTop: 0, maxHeight: '26rem', overflowY: 'auto' }}>
                {docs.map((d) => (
                  <div key={d.id} className="datei">
                    <FileText size={20} style={{ color: d.fehler ? 'var(--rot)' : 'var(--akzent-text)', flex: 'none' }} aria-hidden="true" />
                    <span className="name" style={{ whiteSpace: 'normal' }}>{d.name}<br /><span className="sehr-leise" style={{ fontWeight: 500 }}>{d.fehler ? <span style={{ color: 'var(--rot)' }}>Nicht lesbar: {d.fehler}</span> : `${n(d.seiten || 1, 'Seite', 'Seiten')}, gelesen ${zeitText(d.eingelesen)}`}</span></span>
                    <Knopf art="leise" className="klein" icon={ExternalLink} title="Dokument öffnen" onClick={() => los(() => post('/wissen/datei_oeffnen', { pfad: d.pfad }))} />
                    <Knopf art="leise" className="klein" icon={Trash2} title={`${d.name} entfernen`} onClick={() => entfernen(d)} />
                  </div>
                ))}
                {!docs.length && <p className="leise">Kein Dokument mit «{suche}».</p>}
              </div>
            )}
          </Karte>
          <div className="stapel">
            <Ablage mehrere typen={w.endungen.map((x) => x.replace('.', ''))} laeuft={laeuft || auftrag?.laeuft} text="Dokumente hierher ziehen" unter="PDF, Word, Excel, PowerPoint, Text oder HTML. Eingescannte PDFs ohne Text gehen nicht." dateien={dateien} onDateien={aufnehmen} />
            {auftrag?.laeuft && <Karte><div className="leise" style={{ marginBottom: '.6rem' }}>{auftrag.text}</div><Balken anteil={auftrag.anteil} name="Dokumente einlesen" /><Knopf art="leise" className="klein" icon={StopCircle} style={{ marginTop: '.6rem' }} onClick={() => post('/wissen/abbrechen').then(neu)}>Abbrechen</Knopf></Karte>}
            {auftrag && !auftrag.laeuft && (auftrag.fehler ? <Hinweis art="fehler">Einlesen abgebrochen: {auftrag.fehler}</Hinweis> : e && <Hinweis art="ok">{e.neu || e.entfernt ? `${n(e.neu, 'Dokument', 'Dokumente')} gelesen${e.entfernt ? `, ${e.entfernt} entfernt (nicht mehr im Ordner)` : ''}.` : 'Alles aktuell, nichts Neues im Ordner.'}</Hinweis>)}
            {!auftrag?.laeuft && (e?.fehler || []).map((f) => <Hinweis key={f} art="warnung">{f}</Hinweis>)}
          </div>
        </div>

        <Klapp titel="Ordner und bessere Suche" unter="Dateien direkt in einen Ordner legen, z.B. auf OneDrive" icon={Settings}>
          <div className="stapel">
            <div><b>Ordner:</b> <code>{w.ordner}</code></div>
            <p className="leise" style={{ margin: 0 }}>Du kannst Dateien auch direkt in diesen Ordner kopieren und dann «Neu einlesen» drücken.</p>
            <div className="zeile">
              <Knopf icon={RefreshCw} disabled={auftrag?.laeuft} onClick={async () => { await los(() => post('/wissen/einlesen')); neu() }}>Neu einlesen</Knopf>
              <Knopf icon={FolderOpen} onClick={async () => { const r = await los(() => post('/wissen/ordner_oeffnen')); if (r && !r.ok) melden('Der Ordner lässt sich nur unter Windows öffnen.', 'info') }}>Ordner öffnen</Knopf>
              {ordner === null && <Knopf art="leise" onClick={() => setOrdner(w.eigener_ordner || '')}>Anderen Ordner nehmen</Knopf>}
            </div>
            {ordner !== null && (
              <div className="stapel">
                <Feld titel="Pfad zum Ordner" hilfe="Leer lassen für den Standardordner."><input className="feld" value={ordner} onChange={(x) => setOrdner(x.target.value)} placeholder={w.standard_ordner} /></Feld>
                <div className="zeile"><Knopf art="haupt" onClick={async () => { if (await los(() => post('/wissen/ordner', { pfad: ordner }), 'Ordner gespeichert')) { setOrdner(null); neu() } }}>Speichern</Knopf><Knopf onClick={() => setOrdner(null)}>Abbrechen</Knopf></div>
              </div>
            )}
            {w.mit_bedeutung ? <Hinweis art="ok">Die Suche versteht auch andere Formulierungen (z.B. «Zahlungsziel» findet «30 Tage netto»).</Hinweis>
              : <Hinweis titel="Zurzeit werden nur gleiche Wörter gefunden.">Mit dem Zusatzmodell {w.modell} (1.2 GB) versteht die Suche auch andere Formulierungen. Einmalig in der Eingabeaufforderung: <code>ollama pull {w.modell}</code>, danach «Neu einlesen».</Hinweis>}
          </div>
        </Klapp>
      </div>
    </div>
  )
}
