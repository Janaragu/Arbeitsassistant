// Preisliste (PDF, Excel, CSV) -> saubere Excel: Ergebnis zuerst, gelbe Zeilen prüfen, herunterladen
import { useEffect, useRef, useState } from 'react'
import { AlertTriangle, Bot, Check, Download, FileText, Table2 } from 'lucide-react'
import { aufWarten, beispielDatei, herunterladen, hochladen, post } from '../api'
import {
  Ablage, Balken, DateiZeile, Hinweis, Karte, Knopf, Kopf, Laedt, Reiter, Schritte, Tabelle, useAktion, useBleibt,
} from '../ui'
import Zuordnung from '../Zuordnung'
import { n } from '../texte'
import { useThema } from '../anzeige'

export const LISTEN_TYPEN = ['pdf', 'xlsx', 'xlsm', 'csv']

function useErgebnis(dateiId, auswahl) {
  const [erg, setErg] = useBleibt('preisliste-erg', null)
  const [fehler, setFehler] = useState(null)
  const t = useRef(null)
  useEffect(() => {
    if (!dateiId || !auswahl) return undefined
    clearTimeout(t.current)
    t.current = setTimeout(async () => {
      try { setErg(await post(`/tabelle/${dateiId}/ergebnis`, auswahl)); setFehler(null) } catch (e) { setFehler(e.message) }
    }, 250)
    return () => clearTimeout(t.current)
  }, [dateiId, JSON.stringify(auswahl?.zuordnung), auswahl?.waehrung]) // eslint-disable-line react-hooks/exhaustive-deps
  return [erg, fehler, setErg]
}

export const hinweisZelle = (x) => (x ? <span className="zell-hinweis"><AlertTriangle size={16} aria-hidden="true" />{x}</span> : '')

function KiLesen({ info, stand, los }) {
  if (stand) return <Karte><div className="leise" style={{ marginBottom: '.6rem' }}>{stand.text || 'Die KI liest …'}</div><Balken anteil={stand.anteil} name="KI liest das PDF" /></Karte>
  return <Knopf icon={Bot} onClick={los}>Mit der KI aus dem Text lesen ({n(info.seiten, 'Seite', 'Seiten')}, dauert etwas)</Knopf>
}

export default function Preisliste() {
  const { farbe } = useThema()
  const [datei, setDatei] = useBleibt('preisliste-datei', null)
  const [info, setInfo] = useBleibt('preisliste-info', null)
  const [auswahl, setAuswahl] = useBleibt('preisliste-auswahl', null)
  const [geladen, setGeladen] = useBleibt('preisliste-geladen', false)
  const [neuNr, setNeuNr] = useBleibt('preisliste-nr', 0)
  const [zeigen, setZeigen] = useState('alle')
  const [kiStand, setKiStand] = useState(null)
  const [laeuft, los] = useAktion()
  const [erg, ergFehler, setErg] = useErgebnis(info && !info.leer ? info.id : null, auswahl)

  const leeren = () => { setDatei(null); setInfo(null); setAuswahl(null); setErg(null); setGeladen(false); setZeigen('alle') }
  const lesen = async (f) => {
    leeren(); setDatei({ name: f.name })
    const r = await los(() => hochladen('/tabelle/lesen', { datei: f }))
    if (r) setInfo(r); else setDatei(null)
  }
  const beispiel = async () => { const f = await los(() => beispielDatei('preisliste')); if (f) lesen(f) }
  const kiLesen = async () => {
    setKiStand({ anteil: 0, text: 'Die KI liest …' })
    const r = await los(async () => aufWarten(await post(`/tabelle/${info.id}/text_ki`), setKiStand))
    setKiStand(null)
    if (r) { setInfo({ ...info, leer: false, zeilen: r.zeilen, roh: r.roh, textmodus: true, hinweis: null }); setNeuNr((x) => x + 1) }
  }
  const laden = async () => {
    const name = await los(() => herunterladen(`/tabelle/${info.id}/excel`, auswahl, 'preisliste.xlsx'), 'Excel gespeichert – im Ordner «Downloads»')
    if (name) setGeladen(true)
  }

  const schritt = geladen ? 2 : datei ? 1 : 0
  const iHinweis = erg ? erg.artikel.spalten.indexOf('Hinweis') : -1
  const pruefen = erg ? { ...erg.artikel, gefiltert: true, zeilen: erg.artikel.zeilen.filter((z) => z[iHinweis]) } : null
  const ansicht = zeigen === 'pruefen' && !erg?.mit_hinweis ? 'alle' : zeigen
  return (
    <div>
      <Kopf titel="Preisliste umwandeln" icon={Table2} farbe={farbe('preisliste')} hilfe="preisliste" text="Aus der Preisliste oder dem Angebot eines Lieferanten wird eine saubere Excel-Liste." />
      <Schritte aktiv={schritt} erledigt={geladen ? 3 : schritt} />
      <div className="stapel">
        {!datei ? <Ablage typen={LISTEN_TYPEN} gross onDateien={([f]) => lesen(f)} text="Preisliste oder Angebot hierher ziehen" beispiel={beispiel} laeuft={laeuft} />
          : <DateiZeile name={datei.name} laeuft={!info} icon={FileText} info={info ? `${n(info.zeilen, 'Zeile', 'Zeilen')} aus ${n(info.seiten, 'Seite', 'Seiten')}` : ''} entfernen={leeren} entfernenText="Andere Datei" />}
        {datei && !info && <Laedt text="Die Liste wird gelesen. Bei langen PDFs dauert das einen Moment …" />}

        {info?.leer && (
          <>
            {!info.hat_text ? <Hinweis art="fehler" titel="Dieses PDF ist nur ein Bild.">Es ist eingescannt und enthält keinen lesbaren Text. Frag den Lieferanten nach dem Original-PDF oder einer Excel-Liste.</Hinweis>
              : <Hinweis art="warnung" titel="Ich habe keine Tabelle erkannt.">{info.ki_bereit ? 'Die KI kann versuchen, die Artikel direkt aus dem Text zu lesen.' : 'Mit eingeschalteter KI könnte ich die Artikel direkt aus dem Text lesen.'}</Hinweis>}
            {info.hat_text && info.ki_bereit && <div><KiLesen info={info} stand={kiStand} los={kiLesen} /></div>}
          </>
        )}
        {info && !info.leer && info.hinweis && (
          <><Hinweis art="warnung" titel="Bitte prüfen.">{info.hinweis}</Hinweis>{info.ki_bereit && <div><KiLesen info={info} stand={kiStand} los={kiLesen} /></div>}</>
        )}
        {ergFehler && <Hinweis art="fehler">{ergFehler}</Hinweis>}
        {info && !info.leer && !erg && !ergFehler && <Laedt text="Das Ergebnis wird vorbereitet …" />}

        {erg && (
          <Karte className="ergebnis">
            <div className="ergebnis-text">
              <span className={`ergebnis-icon ${erg.mit_hinweis ? 'gelb' : ''}`} aria-hidden="true">{erg.mit_hinweis ? <AlertTriangle size={28} /> : <Check size={30} strokeWidth={3} />}</span>
              <div>
                <h2>{n(erg.artikel.gesamt, 'Artikel', 'Artikel')} erkannt</h2>
                <p>{erg.mit_hinweis ? <>{n(erg.mit_hinweis, 'Zeile', 'Zeilen')} bitte kurz anschauen – {erg.mit_hinweis === 1 ? 'sie ist' : 'sie sind'} auch in der Excel gelb.</> : 'Alles vollständig, nichts zu prüfen.'}</p>
              </div>
            </div>
            <Knopf art="haupt" className="gross" icon={Download} laeuft={laeuft} onClick={laden}>Excel herunterladen</Knopf>
          </Karte>
        )}
        {info && !info.leer && <Karte><Zuordnung dateiId={info.id} onChange={setAuswahl} neuNr={neuNr} roh={info.roh} bisher={auswahl} /></Karte>}
        {erg && (
          <Karte>
            <Reiter name="Zeilen anzeigen" aktiv={ansicht} onChange={setZeigen} reiter={[['alle', 'Alle Artikel', null, erg.artikel.gesamt], ...(erg.mit_hinweis ? [['pruefen', 'Zu prüfen', AlertTriangle, erg.mit_hinweis]] : []),
              ['weg', 'Ausgelassen', null, erg.ausgelassen.gesamt], ['roh', 'Original', null, info?.zeilen]]} />
            {ansicht === 'pruefen' && <p className="leise" style={{ margin: '0 0 .9rem' }}>{erg.hinweis_arten.map(([a, x]) => `${a} (${x})`).join(', ')}</p>}
            {ansicht === 'weg' && <p className="leise" style={{ margin: '0 0 .9rem' }}>Zwischentitel, Summen und Fusszeilen. Kurz schauen, ob kein Artikel dabei ist.</p>}
            {ansicht === 'roh' && <p className="leise" style={{ margin: '0 0 .9rem' }}>So stand es in der Datei vom Lieferanten, vor dem Aufräumen.</p>}
            {(ansicht === 'alle' || ansicht === 'pruefen') && (
              <Tabelle key={ansicht} name="Artikel" formate={erg.formate} daten={ansicht === 'alle' ? erg.artikel : pruefen} zeileKlasse={(z, idx) => (z[idx.Hinweis] ? 'gelb' : '')} zellen={{ Hinweis: hinweisZelle }} />
            )}
            {ansicht === 'weg' && <Tabelle key="weg" name="Ausgelassene Zeilen" daten={erg.ausgelassen} leer="Es wurde nichts ausgelassen." />}
            {ansicht === 'roh' && <Tabelle key="roh" name="Original" daten={info.roh} />}
          </Karte>
        )}
      </div>
    </div>
  )
}
