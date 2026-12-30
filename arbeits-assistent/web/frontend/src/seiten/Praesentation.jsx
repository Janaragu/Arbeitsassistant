// Präsentation erstellen: aus Excel/CSV, einer kopierten Tabelle, Stichworten oder als Jahresgespräch im Formular.
// Man sieht die echten Folien, ändert sie direkt und lädt PowerPoint, PDF oder einen Bericht herunter.
import { Suspense, lazy, useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { AlignLeft, BarChart3, Copy, Download, Eye, EyeOff, FileText, Heading, Image as BildIcon, NotebookPen, Pencil, Plus, Presentation, Trash2, Upload, Users } from 'lucide-react'
import { useSearchParams } from 'react-router-dom'
import { beispielDatei, del, get, herunterladen, hochladen, post } from '../api'
import { useThema } from '../anzeige'
import FolieFenster, { ART_ICON, ART_NAME } from '../FolieFenster'
import { Geprueft, Seite } from '../pdf'
import { useEinstellung } from '../profil'
import { useNachruecken } from '../fluss'
import { istTabelle, n } from '../texte'
import { Ablage, Auswahl, DateiZeile, Feld, Hinweis, Karte, KartenTitel, Knopf, Kopf, Laedt, Schalter, Segmente, useAktion, useBleibt, useDaten, useFrage, useMeldung, useZiehen, verschoben } from '../ui'

const Jahresgespraech = lazy(() => import('../Jahresgespraech'))
const TYPEN = ['xlsx', 'xlsm', 'csv']
const TEXT_BEISPIEL = 'Sortiment Aussenleuchten 2027\n\nWas gut läuft\n- Solarleuchten: Umsatz verdoppelt\n- Neue Serie in allen Filialen\n\nWas noch fehlt\n- Bilder für 40 Artikel\n- Preisliste vom Lieferanten\n  bis Ende Januar versprochen'

// Was für den Bau zählt (ohne die berechneten Sätze, die der Server selbst einsetzt)
const kern = (s) => JSON.stringify([s.id, s.vorlage, s.stil, { ...s.plan, folien: s.plan.folien.map((f) => (f.art === 'diagramm' && f.unter_auto ? { ...f, unter: 0 } : f)) }])
let laufNr = 0
const neueId = () => `n${Date.now().toString(36)}${(laufNr += 1)}`

export function VorlageWahl({ info, neuInfo, wert, setWert }) {
  const [laeuft, los] = useAktion()
  const eingabe = useRef(null)
  const fragen = useFrage()
  return (
    <Feld titel="Vorlage" rechts={wert && wert !== info?.muster && <button type="button" className="link-knopf klein" onClick={async () => { if (await fragen({ titel: `«${wert}» entfernen?`, text: 'Die Vorlage wird nur hier im Tool gelöscht.', ja: 'Entfernen', gefahr: true }) && await los(() => del(`/praesentation/vorlage/${encodeURIComponent(wert)}`))) { setWert(''); neuInfo() } }}>entfernen</button>}
      hilfe="PowerPoint-Datei mit eurem Design (.pptx oder .potx).">
      <Auswahl wert={wert} optionen={[['', 'Eigenes Design in deiner Farbe'], ...(info?.vorlagen || []).map((v) => [v, v === info.muster ? 'Firmen-Design (aus dem Jahresgespräch)' : v.replace(/\.[^.]+$/, '')])]} onChange={setWert} />
      <Knopf key="k" className="klein" icon={Upload} laeuft={laeuft} style={{ alignSelf: 'start' }} onClick={() => eingabe.current.click()}>Vorlage hinzufügen</Knopf>
      <input key="i" ref={eingabe} type="file" hidden accept=".pptx,.potx" onChange={async (e) => { const datei = e.target.files[0]; e.target.value = ''; const r = datei && await los(() => hochladen('/praesentation/vorlage', { datei }), 'Vorlage gespeichert'); if (r) { neuInfo(); setWert(r.neu) } }} />
    </Feld>
  )
}

// ---------------------------------------------------------------------------
//  Anfang: Datei, Jahresgespräch oder Stichworte
// ---------------------------------------------------------------------------
function Anfang({ lesen, weg, laeuft, beispiel }) {
  return (
    <div className="stapel">
      <Ablage typen={TYPEN} gross laeuft={laeuft} onDateien={([datei]) => lesen({ datei })} text="Excel oder CSV hierher ziehen" beispiel={beispiel}
        unter={<>Daraus werden Diagramme und Tabellen, die du in PowerPoint weiter bearbeiten kannst. Eine kopierte Tabelle geht auch: <span className="tasten"><kbd>Strg</kbd> + <kbd>V</kbd></span></>} />
      <div className="andere-wege">
        <button type="button" className="art-karte glanz" onClick={() => weg('jg')}><span className="ic" aria-hidden="true"><Users size={24} /></span><span><b>Jahresgespräch</b><small>Zahlen direkt hier eintragen, die 17 Folien im Firmen-Design entstehen daneben.</small></span></button>
        <button type="button" className="art-karte glanz" onClick={() => weg('text')}><span className="ic" aria-hidden="true"><NotebookPen size={24} /></span><span><b>Aus Stichworten</b><small>Du schreibst Notizen, daraus werden saubere Textfolien.</small></span></button>
      </div>
    </div>
  )
}

function Stichworte({ text, setText, lesen, laeuft, zurueck }) {
  return (
    <Karte>
      <KartenTitel icon={NotebookPen} unter="Eine Leerzeile beginnt eine neue Folie. Die erste Zeile ist ihr Titel, die Zeilen darunter sind die Punkte.">Deine Stichworte</KartenTitel>
      <form className="stapel" onSubmit={(e) => { e.preventDefault(); lesen({ text }) }}>
        <textarea className="feld" rows={12} autoFocus value={text} onChange={(e) => setText(e.target.value)} placeholder={TEXT_BEISPIEL} aria-label="Stichworte" />
        <div className="zeile"><Knopf art="haupt" type="submit" icon={Presentation} laeuft={laeuft} disabled={!text.trim()}>Folien erstellen</Knopf>
          {!text.trim() && <Knopf onClick={() => setText(TEXT_BEISPIEL)}>Mit Beispiel ausprobieren</Knopf>}<Knopf art="leise" onClick={zurueck}>Zurück</Knopf></div>
      </form>
    </Karte>
  )
}

// ---------------------------------------------------------------------------
//  Folien ansehen und ändern
// ---------------------------------------------------------------------------
function Folien({ stand, setStand, leeren, info, neuInfo, textAendern }) {
  const { plan, erg } = stand
  const [baut, setBaut] = useState(false)
  const [offen, setOffen] = useState(null)                    // Kennung der Folie im Bearbeiten-Fenster
  const [mehr, setMehr] = useState(false)
  const [ausgabe, merken] = useEinstellung('ausgabe')
  const [laeuft, los] = useAktion()
  const melden = useMeldung()
  const nr = useRef(0), gebaut = useRef(erg ? stand.gebaut : null), raster = useRef(null)
  useNachruecken(raster)
  const sig = kern(stand)

  useEffect(() => {                                            // jede Änderung: kurz warten, dann neu bauen
    if (gebaut.current === sig) return undefined
    const erstes = !gebaut.current
    const t = setTimeout(async () => {
      const meine = ++nr.current
      setBaut(true)
      try {
        const bilder = Object.fromEntries(plan.folien.filter((f) => f.bild).map((f) => [f.bild, f.bild]))
        const r = await post('/praesentation/bauen', { id: stand.id, plan, vorlage: stand.vorlage, stil: stand.stil, bilder })
        if (meine !== nr.current) return
        gebaut.current = sig
        const saetze = Object.fromEntries(r.plan.folien.map((f) => [f.id, f.unter]))
        setStand((s) => ({ ...s, gebaut: sig, erg: r, plan: { ...s.plan, folien: s.plan.folien.map((f) => (f.art === 'diagramm' && f.unter_auto ? { ...f, unter: saetze[f.id] ?? f.unter } : f)) } }))
      } catch (e) { if (meine === nr.current) { gebaut.current = sig; melden(e.message, 'fehler') } } finally { if (meine === nr.current) setBaut(false) }
    }, erstes ? 0 : 380)
    return () => clearTimeout(t)
  }, [sig]) // eslint-disable-line react-hooks/exhaustive-deps

  const folien = plan.folien
  const setFolien = (f) => setStand((s) => ({ ...s, plan: { ...s.plan, folien: f(s.plan.folien) } }))
  const aendern = (id, x) => setFolien((l) => l.map((f) => (f.id === id ? { ...f, ...x } : f)))
  const ziehen = useZiehen((von, nach) => setFolien((l) => verschoben(l, von, nach)))
  const einfuegen = (f) => { const neu = { id: neueId(), aus: false, titel: '', unter: '', unter_auto: false, ...f }; setFolien((l) => { const ende = l.findIndex((x) => x.art === 'schluss'); const k = [...l]; k.splice(ende < 0 ? l.length : ende, 0, neu); return k }); setOffen(neu.id); setMehr(false) }
  const kopieren = (f) => { const neu = { ...f, id: neueId() }; setFolien((l) => l.flatMap((x) => (x.id === f.id ? [x, neu] : [x]))); setOffen(neu.id) }
  const loeschen = (f) => { const i = folien.indexOf(f); setFolien((l) => l.filter((x) => x.id !== f.id)); melden('Folie gelöscht', 'ok', { text: 'Rückgängig', los: () => setFolien((l) => { const k = [...l]; k.splice(i, 0, f); return k }) }) }
  const seiten = useMemo(() => { const m = {}; (erg?.folien || []).forEach((x, i) => { (m[x.eintrag] ||= []).push(i) }); return m }, [erg])
  const bildVon = useCallback((i) => `/api/praesentation/bild/${erg.token}/${i}`, [erg])
  const sichtbar = folien.filter((f) => !f.aus), e = folien.find((f) => f.id === offen), stelle = sichtbar.findIndex((f) => f.id === offen)
  const laden = async (art, text) => { await los(() => herunterladen('/praesentation/datei', { token: erg.token, art }, erg.name), text) }
  const stil = { zahlen: ausgabe.zahlen, fusszeile: ausgabe.fusszeile, seitenzahl: ausgabe.seitenzahl, ...stand.stil }
  const setStil = (x) => setStand((s) => ({ ...s, stil: { ...stil, ...x } }))
  const anders = stand.vorlage !== ausgabe.vorlage || stil.zahlen !== ausgabe.zahlen || stil.fusszeile !== ausgabe.fusszeile || stil.seitenzahl !== ausgabe.seitenzahl
  const hinweise = [...new Set([...(stand.hinweise || []), ...(erg?.hinweise || []), ...(erg?.warnungen || [])])]
  let nummer = 0

  return (
    <div className="stapel">
      {textAendern ? <div className="zeile"><Knopf icon={Pencil} onClick={textAendern}>Stichworte ändern</Knopf><Knopf art="leise" onClick={leeren}>Neu beginnen</Knopf></div> : <DateiZeile name={stand.name} info={n(stand.teile.length, 'Tabelle', 'Tabellen')} entfernen={leeren} entfernenText="Andere Datei" />}
      <div className="werkbank">
        <section aria-label="Folien">
          <div className="seiten" ref={raster}>
            {folien.map((f, i) => {
              const { zustand, ...z } = ziehen(i), Icon = ART_ICON[f.art], l = f.aus ? [] : seiten[f.id] || []
              const knoepfe = (
                <>
                  <Knopf className="klein" art="leise" icon={f.aus ? Eye : EyeOff} title={f.aus ? 'Folie wieder zeigen' : 'Folie weglassen'} onClick={() => aendern(f.id, { aus: !f.aus })} />
                  {!['titel', 'schluss'].includes(f.art) && <Knopf className="klein" art="leise" icon={Copy} title="Folie kopieren, z.B. für ein anderes Diagramm" onClick={() => kopieren(f)} />}
                  {f.id.startsWith('n') && <Knopf className="klein" art="leise" icon={Trash2} title="Folie löschen" onClick={() => loeschen(f)} />}
                </>
              )
              if (f.aus || !l.length) {
                return (
                  <figure key={f.id} data-k={f.id} className={`seite aus ${zustand}`} style={{ margin: 0 }} {...z}>
                    <button type="button" className={`seite-bild ${f.aus ? '' : 'wartet'}`} style={{ display: 'grid', placeItems: 'center', color: '#4A5568' }} onClick={() => (f.aus ? aendern(f.id, { aus: false }) : setOffen(f.id))} aria-label={f.aus ? `${f.titel} wieder zeigen` : f.titel}><Icon size={34} aria-hidden="true" /></button>
                    <figcaption className="seite-zeile"><span className="seite-titel leise">{f.titel || ART_NAME[f.art]}{f.aus && <span className="sehr-leise"> (weggelassen)</span>}</span><span className="seite-knoepfe">{knoepfe}</span></figcaption>
                  </figure>
                )
              }
              return l.map((s, j) => {
                nummer += 1
                return (
                  <Seite key={`${f.id}-${j}`} data-k={`${f.id}-${j}`} nr={nummer} klasse={zustand} bild={`${bildVon(s)}?b=560`} titel={erg.folien[s].titel} onClick={() => setOffen(f.id)} name={`Folie ${nummer} bearbeiten: ${erg.folien[s].titel}`} {...z}>
                    {j === 0 && <Knopf className="klein" art="leise" icon={Pencil} title="Folie bearbeiten" onClick={() => setOffen(f.id)} />}{j === 0 && knoepfe}
                  </Seite>
                )
              })
            })}
          </div>
          <div className="zeile" style={{ marginTop: '1.2rem' }}>
            {!mehr ? <Knopf icon={Plus} onClick={() => setMehr(true)}>Folie hinzufügen</Knopf> : (
              <>
                <Knopf icon={AlignLeft} onClick={() => einfuegen({ art: 'text', titel: 'Neuer Punkt', punkte: ['Stichwort'] })}>Text</Knopf>
                <Knopf icon={BildIcon} onClick={() => einfuegen({ art: 'bild', titel: 'Bild' })}>Bild</Knopf>
                <Knopf icon={Heading} onClick={() => einfuegen({ art: 'abschnitt', titel: 'Zwischentitel' })}>Zwischentitel</Knopf>
                {stand.teile.map((t, i) => {
                  if (t.text || !t.spalten?.some((s) => s.art === 'zahl' || s.art === 'prozent')) return null
                  const alt = folien.find((f) => f.art === 'diagramm' && f.teil === i)
                  const w = t.spalten.map((s, k) => [s, k]).filter(([s]) => s.art === 'zahl' || s.art === 'prozent').map(([, k]) => k)
                  const a = t.spalten.findIndex((s) => s.art === 'text' || s.art === 'datum')
                  if (a < 0) return null
                  return <Knopf key={i} icon={BarChart3} onClick={() => einfuegen({ ...(alt || { art: 'diagramm', teil: i, achse: a, werte: w.slice(0, 1), quer: false, form: 'balken', sortieren: true, top: t.anzahl > 12 ? 10 : null, gruppe: null }), id: neueId(), titel: t.titel || t.blatt || 'Diagramm', unter_auto: true })}>Diagramm {stand.teile.length > 1 ? `aus «${(t.titel || t.blatt || 'Tabelle').slice(0, 26)}»` : ''}</Knopf>
                })}
                <Knopf art="leise" onClick={() => setMehr(false)}>Abbrechen</Knopf>
              </>
            )}
          </div>
        </section>
        <aside className="stapel">
          <Karte>
            <div className="spalte" style={{ gap: '1.1rem' }}>
              <VorlageWahl info={info} neuInfo={neuInfo} wert={stand.vorlage} setWert={(vorlage) => setStand((s) => ({ ...s, vorlage }))} />
              <div><div className="feld-titel" style={{ marginBottom: '.4rem' }}>Zahlen in Diagrammen</div><Segmente name="Zahlen" wert={stil.zahlen} onChange={(zahlen) => setStil({ zahlen })} optionen={[['genau', '1’234’560'], ['kurz', '1.23 Mio.']]} /></div>
              <Feld titel="Fusszeile"><input className="feld" value={stil.fusszeile || ''} placeholder={plan.titel} onChange={(x) => setStil({ fusszeile: x.target.value })} /></Feld>
              <Schalter an={stil.seitenzahl} onChange={(seitenzahl) => setStil({ seitenzahl })}>Seitenzahlen</Schalter>
              {anders && <Knopf className="klein" onClick={() => { merken({ vorlage: stand.vorlage, zahlen: stil.zahlen, fusszeile: stil.fusszeile || '', seitenzahl: !!stil.seitenzahl }); melden('Gilt ab jetzt für alle deine Präsentationen') }}>Für nächstes Mal merken</Knopf>}
            </div>
          </Karte>
          {hinweise.length > 0 && <Karte><h3 className="unter-titel">Gut zu wissen</h3><ul style={{ margin: 0, paddingLeft: '1.15rem', display: 'grid', gap: '.45rem' }}>{hinweise.slice(0, 8).map((h) => <li key={h}>{h}</li>)}</ul></Karte>}
        </aside>
      </div>
      <div className="insel" role="group" aria-label="Herunterladen">
        <div className="insel-text">{erg ? <><b>{n(erg.folien.length, 'Folie', 'Folien')}{baut && ' werden angepasst …'}</b><span>Diagramme und Tabellen bleiben in PowerPoint bearbeitbar.</span></> : <b>Die Folien entstehen …</b>}</div>
        {erg && <Geprueft zahlen={erg.pruefung.zahlen} falsch={erg.pruefung.falsch?.length} text={erg.pruefung.quelle ? undefined : 'nachgeprüft'} />}
        <div className="zeile"><Knopf icon={FileText} disabled={!erg || baut} laeuft={laeuft} onClick={() => laden('dokument', 'Bericht gespeichert – im Ordner «Downloads»')}>Bericht A4</Knopf>
          <Knopf icon={FileText} disabled={!erg || baut} laeuft={laeuft} onClick={() => laden('pdf', 'PDF gespeichert – im Ordner «Downloads»')}>PDF</Knopf>
          <Knopf art="haupt" icon={Download} disabled={!erg || baut} laeuft={laeuft} onClick={() => laden('pptx', 'PowerPoint gespeichert – im Ordner «Downloads»')}>PowerPoint</Knopf></div>
      </div>
      {e && <FolieFenster e={e} teil={stand.teile[e.teil]} baut={baut} bilder={erg ? (seiten[e.id] || []).map(bildVon) : []} aendern={(x) => aendern(e.id, x)} zu={() => setOffen(null)} stelle={stelle + 1 || '–'}
        vor={stelle >= 0 && stelle < sichtbar.length - 1 ? () => setOffen(sichtbar[stelle + 1].id) : null} zurueck={stelle > 0 ? () => setOffen(sichtbar[stelle - 1].id) : null} />}
    </div>
  )
}

export default function Praesentation() {
  const { farbe } = useThema()
  const [info, neuInfo] = useDaten(() => get('/praesentation/info'), [], 'praesentation-info')
  const [ausgabe] = useEinstellung('ausgabe')
  const [weg, setWeg] = useBleibt('folien-weg', null)          // null, 'plan', 'text' oder 'jg'
  const [stand, setStand] = useBleibt('folien-stand', null)
  const [text, setText] = useBleibt('folien-text', '')
  const [jg, setJg] = useBleibt('jg-daten', null)
  const [params, setParams] = useSearchParams()
  useEffect(() => {                                            // aus dem Chat: «Mach ein Jahresgespräch mit Lumina»
    if (params.get('art') !== 'jahresgespraech') return
    const lieferant = params.get('lieferant')
    if (lieferant && lieferant !== jg?.daten?.Lieferant) setJg({ daten: { Lieferant: lieferant }, dateien: {} })          // das bisherige bleibt als Entwurf gespeichert
    setWeg('jg'); setParams({}, { replace: true })
  }, [params]) // eslint-disable-line react-hooks/exhaustive-deps
  const [laeuft, los] = useAktion()

  const lesen = async (felder) => {
    const r = await los(() => hochladen('/praesentation/plan', felder))
    if (!r) return
    if (r.art === 'jg') { setJg({ daten: r.daten, dateien: {} }); setWeg('jg'); return }
    const vorlage = (info?.vorlagen || []).includes(ausgabe.vorlage) ? ausgabe.vorlage : ''
    setStand({ id: r.id, name: r.name, plan: r.plan, teile: r.teile, hinweise: r.hinweise, vorlage, stil: null, erg: null, ausText: !!felder.text && !felder.html && !istTabelle('', felder.text) })
    setWeg('plan')
  }
  const lesenRef = useRef(lesen); lesenRef.current = lesen
  useEffect(() => {                                            // kopierte Tabelle irgendwo auf der Seite einfügen
    if (weg) return undefined
    const einfuegen = (e) => {
      if (['INPUT', 'TEXTAREA'].includes(e.target?.tagName) || e.defaultPrevented) return
      const html = e.clipboardData?.getData('text/html') || '', t = e.clipboardData?.getData('text/plain') || ''
      if (!istTabelle(html, t)) return
      e.preventDefault(); lesenRef.current({ html, text: t })
    }
    window.addEventListener('paste', einfuegen)
    return () => window.removeEventListener('paste', einfuegen)
  }, [weg])
  const leeren = () => { setStand(null); setWeg(null) }

  return (
    <div>
      <Kopf titel="Präsentation erstellen" icon={Presentation} farbe={farbe('praesentation')} hilfe="praesentation" text="Du siehst die fertigen Folien sofort und kannst sie hier noch ändern. Danach als PowerPoint oder PDF herunterladen." />
      {weg === 'jg' ? <Suspense fallback={<Laedt />}><Jahresgespraech info={info} neuInfo={neuInfo} zurueck={() => setWeg(null)} /></Suspense>
        : weg === 'text' ? <Stichworte text={text} setText={setText} lesen={lesen} laeuft={laeuft} zurueck={() => setWeg(null)} />
          : weg === 'plan' && stand ? <Folien key={stand.id} stand={stand} setStand={setStand} leeren={leeren} info={info} neuInfo={neuInfo} textAendern={stand.ausText ? () => { setStand(null); setWeg('text') } : null} />
            : <Anfang lesen={lesen} weg={setWeg} laeuft={laeuft} beispiel={async () => { const datei = await los(() => beispielDatei('praesentation')); if (datei) lesen({ datei }) }} />}
      {info && !info.powerpoint && weg && <div style={{ marginTop: '1rem' }}><Hinweis>PowerPoint ist auf diesem Computer nicht installiert. Das PDF zeichnet der Assistent darum selbst.</Hinweis></div>}
    </div>
  )
}
