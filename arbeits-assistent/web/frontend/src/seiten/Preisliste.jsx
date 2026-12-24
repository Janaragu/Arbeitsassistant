// Preisliste (PDF) -> saubere Excel: Tabelle lesen, Spalten prüfen, Ergebnis ansehen, herunterladen
import { useEffect, useRef, useState } from 'react'
import { Bot, Download, EyeOff, Table, Table2, X } from 'lucide-react'
import { aufWarten, herunterladen, hochladen, post } from '../api'
import {
  Ablage, Badge, Balken, Hinweis, Karte, Kennzahlen, Klapp, Knopf, Kopf, Laedt, Schalter, Schritte, Tabelle,
  useAktion,
} from '../ui'
import Zuordnung from '../Zuordnung'
import { useThema } from '../Layout'

export function useErgebnis(dateiId, auswahl) {
  const [erg, setErg] = useState(null)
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
  return [erg, fehler]
}

export function geld(x, w) {
  return `${w} ${x.toLocaleString('de-CH', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`
}

export default function Preisliste() {
  const { farbe } = useThema()
  const [datei, setDatei] = useState(null)
  const [info, setInfo] = useState(null)
  const [auswahl, setAuswahl] = useState(null)
  const [nurHinweise, setNurHinweise] = useState(false)
  const [heruntergeladen, setHeruntergeladen] = useState(false)
  const [kiStand, setKiStand] = useState(null)
  const [neuNr, setNeuNr] = useState(0)
  const [laeuft, los] = useAktion()
  const [erg, ergFehler] = useErgebnis(info && !info.leer ? info.id : null, auswahl)

  const lesen = async (f) => {
    setDatei(f); setInfo(null); setAuswahl(null); setHeruntergeladen(false)
    const r = await los(() => hochladen('/tabelle/lesen', { datei: f }))
    if (r) setInfo(r); else setDatei(null)
  }
  const kiLesen = async () => {
    setKiStand({ anteil: 0, text: 'KI liest …' })
    const r = await los(async () => {
      const a = await post(`/tabelle/${info.id}/text_ki`)
      return aufWarten(a, (x) => setKiStand(x))
    })
    setKiStand(null)
    if (r) { setInfo({ ...info, leer: false, zeilen: r.zeilen, roh: r.roh, textmodus: true, hinweis: null }); setNeuNr((n) => n + 1) }
  }

  const schritt = heruntergeladen ? 2 : datei ? 1 : 0
  const formate = erg?.formate || {}
  return (
    <div>
      <Kopf titel="Preislisten → Excel" icon={Table2} farbe={farbe('preisliste')}
        text="Preisliste oder Angebot als PDF hineinziehen, Spalten prüfen, saubere Excel herunterladen." />
      <Schritte aktiv={schritt} erledigt={heruntergeladen ? 3 : schritt} />
      {!datei ? (
        <Ablage typen={['pdf']} gross onDateien={([f]) => lesen(f)} text="PDF-Preisliste oder Angebot hierher ziehen" />
      ) : (
        <Karte>
          <div className="zeile-zwischen">
            <div className="zeile"><Table size={20} style={{ color: 'var(--akzent-text)' }} /><b>{datei.name}</b>
              {info && <span className="sehr-leise">{info.zeilen} Zeilen aus {info.seiten} Seite(n)</span>}</div>
            <Knopf art="leise" className="klein" icon={X} onClick={() => { setDatei(null); setInfo(null); setAuswahl(null) }}>Andere Datei</Knopf>
          </div>
        </Karte>
      )}
      {laeuft && !kiStand && <Laedt text="PDF wird gelesen …" />}
      {info && info.leer && (
        <div style={{ marginTop: 14 }}>
          <Hinweis art="warnung">In den {info.seiten} Seiten wurde keine Tabelle erkannt.</Hinweis>
          {!info.hat_text ? <Hinweis art="fehler">Das PDF enthält keinen Text (eingescannt?). Bitte eine digitale Version vom Lieferanten anfordern.</Hinweis>
            : !info.ki_bereit ? <Hinweis>Mit laufender lokaler KI kann das Tool die Artikel direkt aus dem Text lesen.</Hinweis>
              : kiStand ? <Karte><div className="leise" style={{ marginBottom: 8 }}>{kiStand.text || 'KI liest …'}</div><Balken anteil={kiStand.anteil} /></Karte>
                : <Knopf art="haupt" icon={Bot} onClick={kiLesen}>Artikel mit KI aus dem Text lesen ({info.seiten} Seiten, dauert etwas)</Knopf>}
        </div>
      )}
      {info && !info.leer && (
        <>
          {info.hinweis && (
            <div style={{ marginTop: 14 }}>
              <Hinweis art="warnung">{info.hinweis}</Hinweis>
              {info.ki_bereit && !kiStand && <Knopf icon={Bot} onClick={kiLesen}>Artikel mit KI aus dem Text lesen ({info.seiten} Seiten, dauert etwas)</Knopf>}
              {kiStand && <Karte><div className="leise" style={{ marginBottom: 8 }}>{kiStand.text || 'KI liest …'}</div><Balken anteil={kiStand.anteil} /></Karte>}
            </div>
          )}
          <div className="abstand" />
          <Klapp titel={`Gelesene Rohdaten · ${info.zeilen} Zeilen aus ${info.seiten} Seite(n)`} icon={Table}>
            <Tabelle daten={info.roh} hoehe={320} />
          </Klapp>
          <div className="abstand" />
          <Karte><Zuordnung dateiId={info.id} onChange={setAuswahl} neuNr={neuNr} /></Karte>
          <div className="abstand" />
          {ergFehler && <Hinweis art="fehler">{ergFehler}</Hinweis>}
          {erg && (
            <>
              <h2 style={{ fontSize: 24, margin: '10px 0 16px' }}>Ergebnis</h2>
              <Kennzahlen liste={[['Artikel', erg.artikel.gesamt], ['Mit Hinweis', erg.mit_hinweis, 'Zeilen, die du kurz prüfen solltest (in der Excel gelb)'],
                ['Ausgelassen', erg.ausgelassen.gesamt, 'Zwischentitel, Summen, Fusszeilen'],
                ...(erg.schnitt != null ? [['Ø Einkaufspreis', geld(erg.schnitt, erg.waehrung)]] : [])]} />
              {erg.hinweis_arten.length > 0 && <div className="badges" style={{ marginBottom: 14 }}>{erg.hinweis_arten.map(([a, n]) => <Badge key={a} farbe="gelb">{a} · {n}</Badge>)}</div>}
              <div style={{ marginBottom: 12 }}><Schalter an={nurHinweise} onChange={setNurHinweise}>Nur Zeilen mit Hinweis</Schalter></div>
              <Tabelle formate={formate}
                daten={nurHinweise ? { ...erg.artikel, zeilen: erg.artikel.zeilen.filter((z) => z[erg.artikel.spalten.indexOf('Hinweis')]) } : erg.artikel}
                spalten={erg.wichtig.length ? undefined : undefined}
                zeileKlasse={(z, idx) => (z[idx.Hinweis] ? 'gelb' : '')} />
              {erg.ausgelassen.gesamt > 0 && (
                <div style={{ marginTop: 16 }}>
                  <Klapp titel={`Ausgelassene Zeilen (${erg.ausgelassen.gesamt}) – kurz prüfen, ob kein Artikel dabei ist`} icon={EyeOff}>
                    <Tabelle daten={erg.ausgelassen} hoehe={300} />
                  </Klapp>
                </div>
              )}
              <div className="abstand" />
              <Knopf art="haupt" className="gross" icon={Download} laeuft={laeuft}
                onClick={async () => {
                  const r = await los(() => herunterladen(`/tabelle/${info.id}/excel`, auswahl, 'preisliste.xlsx').then(() => true))
                  if (r) setHeruntergeladen(true)
                }}>Excel herunterladen</Knopf>
            </>
          )}
        </>
      )}
    </div>
  )
}
