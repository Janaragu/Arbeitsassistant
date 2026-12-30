// Preisliste (PDF, Excel, CSV) lesen und dann: CSV für das ImportTool, Artikel in Navision eröffnen oder saubere Excel
import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { AlertTriangle, ArrowRight, Bot, Check, CircleCheckBig, Download, FileText, FileUp, Package, Table2 } from 'lucide-react'
import { aufWarten, beispielDatei, herunterladen, listeLesen, post } from '../api'
import {
  Ablage, Badge, Balken, DateiZeile, Fortschritt, Hinweis, Karte, Klapp, Knopf, Kopf, Laedt, Reiter, Schritte, Segmente, Tabelle, bleibtSetzen,
  useAktion, useBleibt,
} from '../ui'
import Zuordnung from '../Zuordnung'
import { n } from '../texte'
import { useThema } from '../anzeige'
import { PdfKnopf } from '../pdf'
import { useEinstellung } from '../profil'

export const LISTEN_TYPEN = ['pdf', 'xlsx', 'xlsm', 'csv']

// Liste an «Artikel eröffnen» weitergeben (ganz oder nur bestimmte Zeilen, z.B. die neuen aus dem Vergleich), dazu bei Bedarf Datenblätter
export function artikelEroeffnen(navigate, info, auswahl = null, nur = null, blaetter = []) {
  for (const [k, w] of Object.entries({ blaetter, preisdatei: info && { name: info.name }, preisinfo: info, preisauswahl: auswahl, ohne: null, korrekturen: {}, texte: {}, erg: null,
    geladen: false, alle: {}, aenderungen: {}, abgewaehlt: [], nur, zeilen: null, sicht: 'navision' })) bleibtSetzen(`artikel-${k}`, w)
  navigate('/artikel')
}

// Schon gelesene Liste (aus einer Mail oder vom Assistenten) auf der Seite «Preisliste umwandeln» zeigen
export function preislisteOeffnen(navigate, info) {
  for (const [k, w] of Object.entries({ datei: { name: info.name }, info, auswahl: null, erg: null, geladen: '', nummer: null })) bleibtSetzen(`preisliste-${k}`, w)
  navigate('/preisliste')
}

function useErgebnis(dateiId, auswahl) {
  const [erg, setErg] = useBleibt('preisliste-erg', null)
  const [fehler, setFehler] = useState(null)
  const t = useRef(null)
  useEffect(() => {
    if (!dateiId || !auswahl) return undefined
    let weg = false
    clearTimeout(t.current)
    t.current = setTimeout(async () => {
      try { const r = await post(`/tabelle/${dateiId}/ergebnis`, auswahl); if (!weg) { setErg(r); setFehler(null) } } catch (e) { if (!weg) setFehler(e.message) }
    }, 200)
    return () => { weg = true; clearTimeout(t.current) }
  }, [dateiId, JSON.stringify(auswahl?.zuordnung), auswahl?.waehrung, auswahl?.nummer_art]) // eslint-disable-line react-hooks/exhaustive-deps
  return [erg, fehler, setErg]
}

export const hinweisZelle = (x) => (x ? <span className="zell-hinweis"><AlertTriangle size={16} aria-hidden="true" />{x}</span> : '')

function KiLesen({ info, stand, los }) {
  if (stand) return <Karte><div className="leise" style={{ marginBottom: '.6rem' }}>{stand.text || 'Die KI liest …'}</div><Balken anteil={stand.anteil} name="KI liest das PDF" /></Karte>
  return <Knopf icon={Bot} onClick={los}>Mit der KI aus dem Text lesen ({n(info.seiten, 'Seite', 'Seiten')}, dauert etwas)</Knopf>
}

// Kein Text im PDF gefunden: warum, und was hilft
export function LeereListe({ info }) {
  if (info.hat_text) return <Hinweis art="warnung" titel="Ich habe keine Tabelle erkannt.">{info.ki_bereit ? 'Die KI kann versuchen, die Artikel direkt aus dem Text zu lesen.' : 'Mit eingeschalteter KI könnte ich die Artikel direkt aus dem Text lesen.'}</Hinweis>
  return <Hinweis art="fehler" titel="Dieses PDF ist ein Bild (eingescannt).">{info.ocr_fehler ? `Die Texterkennung von Windows konnte es nicht lesen: ${info.ocr_fehler}` : 'Ich konnte daraus keinen Text lesen.'} Frag den Lieferanten nach dem Original-PDF oder einer Excel-Liste.</Hinweis>
}

// Kontrolle bei mehrseitigen PDFs: Wie viele Artikel stehen auf welcher Seite?
function SeitenKontrolle({ info }) {
  const s = info.seiten_info || []
  if (s.length < 2 || info.textmodus) return null
  const mit = s.filter((x) => x.artikel)
  const neben = info.nebeneinander > 1
  return (
    <Klapp icon={CircleCheckBig} titel={s.length === 2 ? 'Beide Seiten gelesen' : `Alle ${s.length} Seiten gelesen`}
      unter={neben ? `Breite Tabelle: je ${info.nebeneinander} Seiten gehören nebeneinander, ich habe sie zusammengesetzt` : 'Kontrollieren, wie viele Artikel von welcher Seite kommen'}>
      <div className="seiten-raster">
        {(neben ? mit : s).map((x) => (
          <span key={x.seite} className={`seiten-feld ${x.artikel ? '' : 'leer-feld'}`}><small>Seite {x.seite}</small><b>{x.artikel || '–'}</b>{x.bild && <small>Bild</small>}</span>
        ))}
      </div>
      <p className="sehr-leise" style={{ margin: '.8rem 0 0' }}>{neben ? 'Die Zahl steht jeweils bei der linken Seite. ' : ''}{!neben && mit.length < s.length ? '«–» heisst: Auf dieser Seite habe ich keine Artikel gefunden (zum Beispiel Titelblatt oder AGB).' : ''}</p>
    </Klapp>
  )
}

export function Anleitung({ titel, schritte, offen }) {
  return (
    <Klapp titel={titel} icon={ArrowRight} offen={offen}>
      <ol className="anleitung">{schritte.map(([t, x]) => <li key={t}><b>{t}</b><span>{x}</span></li>)}</ol>
    </Klapp>
  )
}
const IMPORTTOOL_SCHRITTE = [
  ['ImportTool öffnen', 'In Navision die Kreditoren- oder Artikelkarte öffnen und Shift + Ctrl + I drücken.'],
  ['Preisliste hochladen', 'Lieferant wählen, «Preisliste hochladen» und die CSV aus dem Ordner «Downloads» nehmen.'],
  ['Spalten zuordnen', 'Die Überschriften heissen schon wie im ImportTool: Herstellerartikelnummer, Einkaufspreis und so weiter.'],
  ['Preise übernehmen', 'Unter Kreditoren & Einkauf › Preiskalkulation prüfen und mit «Speichern» übernehmen.'],
]

function Ziel({ icon: Icon, titel, text, info, children, haupt }) {
  return (
    <Karte als="section" className={`ziel ${haupt ? 'haupt' : ''}`} aria-label={titel}>
      <h3><span className="ziel-icon" aria-hidden="true"><Icon size={22} /></span>{titel}</h3>
      <p>{text}</p>
      {info}
      <div className="ziel-knopf">{children}</div>
    </Karte>
  )
}

export default function Preisliste() {
  const { farbe } = useThema()
  const navigate = useNavigate()
  const [arbeit] = useEinstellung('arbeit')
  const [datei, setDatei] = useBleibt('preisliste-datei', null)
  const [info, setInfo] = useBleibt('preisliste-info', null)
  const [auswahl, setAuswahl] = useBleibt('preisliste-auswahl', null)
  const [geladen, setGeladen] = useBleibt('preisliste-geladen', '')          // '', 'excel' oder 'csv'
  const [neuNr, setNeuNr] = useBleibt('preisliste-nr', 0)
  const [nummerArt, setNummerArt] = useBleibt('preisliste-nummer', null)
  const [zeigen, setZeigen] = useState('alle')
  const [stand, setStand] = useState(null)
  const [kiStand, setKiStand] = useState(null)
  const [laeuft, los] = useAktion()
  const wahl = auswahl && { ...auswahl, nummer_art: nummerArt }
  const [erg, ergFehler, setErg] = useErgebnis(info && !info.leer ? info.id : null, wahl)

  const leeren = () => { setDatei(null); setInfo(null); setAuswahl(null); setErg(null); setGeladen(''); setNummerArt(null); setZeigen('alle'); setStand(null) }
  const lesen = async (f) => {
    leeren(); setDatei({ name: f.name })
    const r = await los(() => listeLesen(f, setStand))
    setStand(null)
    if (r) setInfo(r); else setDatei(null)
  }
  const beispiel = async () => { const f = await los(() => beispielDatei('preisliste')); if (f) lesen(f) }
  const kiLesen = async () => {
    setKiStand({ anteil: 0, text: 'Die KI liest …' })
    const r = await los(async () => aufWarten(await post(`/tabelle/${info.id}/text_ki`), setKiStand))
    setKiStand(null)
    if (r) { setInfo({ ...info, leer: false, zeilen: r.zeilen, roh: r.roh, textmodus: true, hinweis: null }); setNeuNr((x) => x + 1) }
  }
  const laden = async (art) => {
    const name = await los(() => herunterladen(`/tabelle/${info.id}/${art === 'csv' ? 'importtool' : 'excel'}`, wahl, `preisliste.${art}`),
      `${art === 'csv' ? 'CSV' : 'Excel'} gespeichert – im Ordner «Downloads»`)
    if (name) setGeladen(art)
  }

  const schritt = geladen ? 2 : datei ? 1 : 0
  const iHinweis = erg ? erg.artikel.spalten.indexOf('Hinweis') : -1
  const pruefen = erg ? { ...erg.artikel, gefiltert: true, zeilen: erg.artikel.zeilen.filter((z) => z[iHinweis]) } : null
  const ansicht = zeigen === 'pruefen' && !erg?.mit_hinweis ? 'alle' : zeigen
  const it = erg?.importtool, zuerst = arbeit.liste || 'importtool'         // was diese Person meistens braucht, steht vorne
  return (
    <div>
      <Kopf titel="Preisliste umwandeln" icon={Table2} farbe={farbe('preisliste')} hilfe="preisliste" text="Aus der Preisliste oder dem Angebot eines Lieferanten wird genau die Datei, die du brauchst." />
      <Schritte aktiv={schritt} erledigt={geladen ? 3 : schritt} />
      <div className="stapel">
        {!datei ? <Ablage typen={LISTEN_TYPEN} gross onDateien={([f]) => lesen(f)} text="Preisliste oder Angebot hierher ziehen" beispiel={beispiel} laeuft={laeuft} />
          : <DateiZeile name={datei.name} laeuft={!info} icon={FileText} info={info ? `${n(info.artikel ?? info.zeilen, 'Artikel', 'Artikel')} auf ${n(info.seiten, 'Seite', 'Seiten')}` : ''} entfernen={leeren} entfernenText="Andere Datei" />}
        {datei && !info && <Fortschritt stand={stand} text="Die Liste wird gelesen" />}

        {info?.leer && <><LeereListe info={info} />{info.hat_text && info.ki_bereit && <div><KiLesen info={info} stand={kiStand} los={kiLesen} /></div>}</>}
        {info && !info.leer && info.hinweis && (
          <><Hinweis art="warnung" titel="Bitte prüfen.">{info.hinweis}</Hinweis>{info.ki_bereit && !info.ocr_seiten && <div><KiLesen info={info} stand={kiStand} los={kiLesen} /></div>}</>
        )}
        {ergFehler && <Hinweis art="fehler">{ergFehler}</Hinweis>}
        {info && !info.leer && !erg && !ergFehler && <Laedt text="Das Ergebnis wird vorbereitet …" />}

        {erg && (
          <>
            <Karte className="ergebnis">
              <div className="ergebnis-text">
                <span className={`ergebnis-icon ${erg.mit_hinweis ? 'gelb' : ''}`} aria-hidden="true">{erg.mit_hinweis ? <AlertTriangle size={28} /> : <Check size={30} strokeWidth={3} />}</span>
                <div>
                  <h2>{n(erg.artikel.gesamt, 'Artikel', 'Artikel')} erkannt</h2>
                  <p>{erg.mit_hinweis ? <>{n(erg.mit_hinweis, 'Zeile', 'Zeilen')} bitte kurz anschauen – unten im Reiter «Zu prüfen».</> : 'Alles vollständig, nichts zu prüfen.'}</p>
                </div>
              </div>
            </Karte>
            <section aria-label="Was möchtest du damit machen?">
              <h2 className="unter-titel">Was möchtest du damit machen?</h2>
              <div className="raster raster-3">{[
                ['importtool', (haupt) => <Ziel key="importtool" haupt={haupt} icon={FileUp} titel="Preise einlesen" text="CSV für das ImportTool, mit den richtigen Spaltennamen."
                  info={<>
                    <div className="badges"><Badge farbe="akzent">{n(it.anzahl, 'Zeile', 'Zeilen')}</Badge>{it.ausgelassen_anzahl > 0 && <Badge farbe="gelb" icon={AlertTriangle}>{it.ausgelassen_anzahl} ausgelassen</Badge>}</div>
                    {!it.zwei_nummern && it.beispiel && (
                      <div className="ziel-frage"><span>«{it.beispiel}» ist die Nummer vom</span>
                        <Segmente name="Von wem ist die Artikelnummer?" optionen={['Hersteller', 'Lieferant'].map((x) => [x, x])} wert={it.nummer_art} onChange={setNummerArt} /></div>
                    )}
                  </>}>
                  <Knopf art={haupt ? 'haupt' : ''} icon={Download} laeuft={laeuft} disabled={!it.anzahl} onClick={() => laden('csv')}>CSV herunterladen</Knopf>
                </Ziel>],
                ['navision', (haupt) => <Ziel key="navision" haupt={haupt} icon={Package} titel="Neue Artikel eröffnen" text="Excel für das Artikelerfassungsjournal in Navision. Du wählst, welche Artikel hineinkommen.">
                  <Knopf art={haupt ? 'haupt' : ''} icon={ArrowRight} onClick={() => artikelEroeffnen(navigate, info, auswahl)}>Artikel auswählen</Knopf>
                </Ziel>],
                ['excel', (haupt) => <Ziel key="excel" haupt={haupt} icon={Table2} titel="Liste weiterverwenden" text="Saubere Liste mit allen Angaben, als Excel zum Rechnen oder als PDF zum Weiterleiten.">
                  <div className="zeile" style={{ flexWrap: 'nowrap' }}><Knopf art={haupt ? 'haupt' : ''} icon={Download} laeuft={laeuft} onClick={() => laden('excel')}>Excel</Knopf><PdfKnopf holen={() => post(`/tabelle/${info.id}/pdf`, wahl)}>PDF</PdfKnopf></div>
                </Ziel>],
              ].sort((a, b) => (b[0] === zuerst) - (a[0] === zuerst)).map(([k, bauen]) => bauen(k === zuerst))}</div>
            </section>
            {it.hinweise.map((h) => <Hinweis key={h} art="warnung">{h}</Hinweis>)}
            {geladen === 'csv' && <Hinweis art="info">Die CSV direkt ins ImportTool laden und nicht vorher in Excel öffnen und speichern: Excel macht aus EAN und Nummern mit führenden Nullen falsche Zahlen.</Hinweis>}
            <Anleitung key={geladen === 'csv' ? 'da' : 'zu'} offen={geladen === 'csv'} titel="So kommen die Preise ins ImportTool" schritte={IMPORTTOOL_SCHRITTE} />
          </>
        )}
        {info && !info.leer && <Karte><Zuordnung dateiId={info.id} onChange={setAuswahl} neuNr={neuNr} roh={info.roh} bisher={auswahl} /></Karte>}
        {erg && (
          <Karte>
            <Reiter name="Zeilen anzeigen" aktiv={ansicht} onChange={setZeigen} reiter={[['alle', 'Alle Artikel', null, erg.artikel.gesamt], ...(erg.mit_hinweis ? [['pruefen', 'Zu prüfen', AlertTriangle, erg.mit_hinweis]] : []),
              ['csv', 'Vorschau CSV', null, it.anzahl], ['weg', 'Ausgelassen', null, erg.ausgelassen.gesamt], ['roh', 'Original', null, info?.zeilen]]} />
            {ansicht === 'pruefen' && <p className="leise" style={{ margin: '0 0 .9rem' }}>{erg.hinweis_arten.map(([a, x]) => `${a} (${x})`).join(', ')}</p>}
            {ansicht === 'weg' && <p className="leise" style={{ margin: '0 0 .9rem' }}>Zwischentitel, Summen und Fusszeilen. Kurz schauen, ob kein Artikel dabei ist.</p>}
            {ansicht === 'roh' && <p className="leise" style={{ margin: '0 0 .9rem' }}>So stand es in der Datei vom Lieferanten, vor dem Aufräumen.</p>}
            {(ansicht === 'alle' || ansicht === 'pruefen') && (
              <Tabelle key={ansicht} name="Artikel" formate={erg.formate} daten={ansicht === 'alle' ? erg.artikel : pruefen} zeileKlasse={(z, idx) => (z[idx.Hinweis] ? 'gelb' : '')} zellen={{ Hinweis: hinweisZelle }} />
            )}
            {ansicht === 'csv' && (
              <div className="stapel">
                {it.ausgelassen_anzahl > 0 && <Hinweis art="warnung" titel={`${n(it.ausgelassen_anzahl, 'Artikel kommt', 'Artikel kommen')} nicht in die CSV:`}>{it.ausgelassen.slice(0, 5).map((a) => `${a.artikel} (${a.grund})`).join(', ')}{it.ausgelassen_anzahl > 5 ? ' …' : ''}</Hinweis>}
                <Tabelle key="csv" name="Vorschau der CSV" daten={{ spalten: it.spalten, zeilen: it.zeilen, gesamt: it.anzahl }} leer="Kein Artikel hat Nummer und Einkaufspreis." />
              </div>
            )}
            {ansicht === 'weg' && <Tabelle key="weg" name="Ausgelassene Zeilen" daten={erg.ausgelassen} leer="Es wurde nichts ausgelassen." />}
            {ansicht === 'roh' && <Tabelle key="roh" name="Original" daten={info.roh} />}
          </Karte>
        )}
        {info && !info.leer && <SeitenKontrolle info={info} />}
      </div>
    </div>
  )
}
