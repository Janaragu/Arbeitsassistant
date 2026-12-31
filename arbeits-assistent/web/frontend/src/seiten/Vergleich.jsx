// Preislisten vergleichen: alte und neue Liste (PDF, Excel, CSV) -> teurer, günstiger, neu, weggefallen, zu ändern
import { useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { ArrowDownRight, ArrowUpRight, CheckSquare, Download, FileDiff, MinusCircle, Package, Pencil, PlusCircle, Tag } from 'lucide-react'
import { beispielDatei, herunterladen, listeLesen, post } from '../api'
import {
  Ablage, Auswahl, DateiZeile, Feld, Fortschritt, Hinweis, Karte, Klapp, Knopf, Kopf, Laedt, Regler, Reiter, Schritte, Segmente,
  Tabelle, useAktion, useBleibt,
} from '../ui'
import Zuordnung from '../Zuordnung'
import { LISTEN_TYPEN, LeereListe } from './Preisliste'
import { artikelEroeffnen } from '../uebergabe'
import { geld, n, preisText, prozent } from '../texte'
import { useThema } from '../anzeige'
import { PdfKnopf } from '../pdf'

const LEER = { alt: null, neu: null }

function Liste({ titel, datei, info, stand, lesen, weg, beispiel }) {
  return (
    <section className="stapel" style={{ gap: '.6rem', alignContent: 'start' }} aria-label={titel}>
      <h2 className="unter-titel" style={{ margin: 0 }}>{titel}</h2>
      {!datei ? <Ablage typen={LISTEN_TYPEN} einfuegbar onDateien={([f]) => lesen(f)} text={`${titel} hierher ziehen`} beispiel={beispiel} />
        : <DateiZeile name={datei.name} laeuft={!info} info={info ? `${n(info.artikel ?? info.zeilen, 'Artikel', 'Artikel')} auf ${n(info.seiten, 'Seite', 'Seiten')}` : ''} entfernen={weg} entfernenText="Andere Datei" />}
      {datei && !info && <Fortschritt stand={stand} text="Wird gelesen" />}
      {info?.leer && <LeereListe info={{ ...info, ki_bereit: false }} />}
      {info && !info.leer && info.hinweis && <Hinweis art="warnung">{info.hinweis}</Hinweis>}
    </section>
  )
}

const differenz = (x) => (typeof x !== 'number' ? x : <span className={x > 0 ? 'plus' : 'minus'}>{x > 0 ? '+' : '−'}{preisText(Math.abs(x))}</span>)
const differenzProzent = (x) => (typeof x !== 'number' ? x : <span className={x > 0 ? 'plus' : 'minus'}>{x > 0 ? <ArrowUpRight size={16} style={{ verticalAlign: '-.15em' }} aria-label="teurer" /> : <ArrowDownRight size={16} style={{ verticalAlign: '-.15em' }} aria-label="günstiger" />} {prozent(x).replace('-', '−')}</span>)

function Extrem({ titel, x, w, art }) {
  if (!x) return null
  return <div><span className="leise">{titel}: </span><b>{x.Artikelnummer} {String(x.Bezeichnung || '').slice(0, 40)}</b> <span style={{ whiteSpace: 'nowrap' }}>{geld(x.Alt, w)} → {geld(x.Neu, w)} <span className={art}>({prozent(x['Differenz %'])})</span></span></div>
}

export default function Vergleich() {
  const { farbe } = useThema()
  const navigate = useNavigate()
  const [dateien, setDateien] = useBleibt('vergleich-dateien', LEER)
  const [stand, setStand] = useState(LEER)
  const [infos, setInfos] = useBleibt('vergleich-infos', LEER)
  const [auswahl, setAuswahl] = useBleibt('vergleich-auswahl', LEER)
  const [erg, setErg] = useBleibt('vergleich-erg', null)
  const [geladen, setGeladen] = useBleibt('vergleich-geladen', false)
  const [reiter, setReiter] = useState('preise')
  const [preisfeld, setPreisfeld] = useState(null)
  const [ab, setAb] = useState(0)
  const [richtung, setRichtung] = useState('alle')
  const [laeuft, los] = useAktion()
  const t = useRef(null)

  const bereit = !!(auswahl.alt && auswahl.neu && infos.alt && !infos.alt.leer && infos.neu && !infos.neu.leer)
  useEffect(() => {
    if (!bereit) { setErg(null); return undefined }
    clearTimeout(t.current)
    t.current = setTimeout(async () => {
      try { setErg(await post('/vergleich', auswahl)) } catch (e) { setErg({ fehler: e.message }) }
    }, 300)
    return () => clearTimeout(t.current)
  }, [bereit, JSON.stringify(auswahl)]) // eslint-disable-line react-hooks/exhaustive-deps
  const feld = erg?.felder ? (preisfeld === 'alle' || erg.felder.includes(preisfeld) ? preisfeld : erg.felder[0] || 'alle') : 'alle'

  const imFeld = useMemo(() => {
    if (!erg?.preise) return []
    const i = erg.preise.spalten.indexOf('Preisfeld')
    return erg.preise.zeilen.filter((r) => feld === 'alle' || r[i] === feld)
  }, [erg, feld])
  const preise = useMemo(() => {
    if (!erg?.preise) return null
    const i = Object.fromEntries(erg.preise.spalten.map((s, x) => [s, x]))
    return { ...erg.preise, gefiltert: true, zeilen: imFeld.filter((r) => (!ab || Math.abs(r[i['Differenz %']] || 0) >= ab / 100)
      && (richtung === 'alle' || (richtung === 'hoch' ? r[i.Differenz] > 0 : r[i.Differenz] < 0))) }
  }, [erg, imFeld, ab, richtung])

  const lesen = async (art, f) => {
    setGeladen(false); setDateien((d) => ({ ...d, [art]: { name: f.name } }))
    const r = await los(() => listeLesen(f, (a) => setStand((d) => ({ ...d, [art]: a }))))
    setStand((d) => ({ ...d, [art]: null }))
    if (r) setInfos((d) => ({ ...d, [art]: r })); else setDateien((d) => ({ ...d, [art]: null }))
  }
  const weg = (art) => { for (const s of [setDateien, setInfos, setAuswahl]) s((d) => ({ ...d, [art]: null })); setGeladen(false) }
  const beispiel = async () => {
    const [a, b] = await Promise.all([los(() => beispielDatei('preisliste')), los(() => beispielDatei('preisliste_neu'))])
    if (a && b) { lesen('alt', a); lesen('neu', b) }
  }
  const k = erg?.kennzahlen, w = erg?.waehrung || 'CHF'
  const schritt = geladen ? 2 : dateien.alt && dateien.neu ? 1 : 0
  const preisSpalten = { preis: ['Einkaufspreis', 'UVP'] }
  return (
    <div>
      <Kopf titel="Preislisten vergleichen" icon={FileDiff} farbe={farbe('vergleich')} hilfe="vergleich" text="Was ist teurer geworden, was günstiger, was ist neu? Alte und neue Liste nebeneinander." />
      <Schritte aktiv={schritt} erledigt={geladen ? 3 : schritt} namen={['Listen wählen', 'Prüfen', 'Herunterladen']} />
      <div className="stapel">
        <div className="raster raster-2">
          <Liste titel="Alte Preisliste" datei={dateien.alt} info={infos.alt} stand={stand.alt} lesen={(f) => lesen('alt', f)} weg={() => weg('alt')} beispiel={!dateien.neu ? beispiel : undefined} />
          <Liste titel="Neue Preisliste" datei={dateien.neu} info={infos.neu} stand={stand.neu} lesen={(f) => lesen('neu', f)} weg={() => weg('neu')} />
        </div>
        {bereit && !erg && <Laedt text="Die Listen werden verglichen …" />}
        {erg?.fehler && <Hinweis art="fehler">{erg.fehler}</Hinweis>}
        {k && (
          <>
            {!k.gefunden && <Hinweis art="warnung" titel="Kein Artikel kommt in beiden Listen vor.">Stimmt unten die Spalte für Artikelnummer oder EAN?</Hinweis>}
            <Karte className="ergebnis">
              <div className="ergebnis-text"><div>
                <h2>{k.aenderungen ? `${n(k.aenderungen, 'Preis hat', 'Preise haben')} sich geändert` : 'Keine Preise geändert'}</h2>
                <p>{k.aenderungen > 0 && <><b className="plus">{k.erhoehungen} teurer</b>, <b className="minus">{k.senkungen} günstiger</b>{k.durchschnitt != null && <>, im Schnitt <b className={k.durchschnitt > 0 ? 'plus' : 'minus'}>{prozent(k.durchschnitt)}</b></>} ({k.preisfeld}). </>}
                  {n(k.gefunden, 'Artikel steht', 'Artikel stehen')} in beiden Listen, {k.neu} neu, {k.weggefallen} weggefallen.</p>
              </div></div>
              <div className="zeile"><PdfKnopf className="gross" holen={() => post('/vergleich/pdf', auswahl)} />
              <Knopf art="haupt" className="gross" icon={Download} laeuft={laeuft} onClick={async () => { if (await los(() => herunterladen('/vergleich/excel', auswahl, 'Vergleich.xlsx'), 'Vergleich gespeichert – im Ordner «Downloads»')) setGeladen(true) }}>Excel herunterladen</Knopf></div>
            </Karte>
            <Karte>
              <Reiter name="Unterschiede" aktiv={reiter} onChange={setReiter} reiter={[['preise', 'Preise', Tag, imFeld.length], ['neu', 'Neu', PlusCircle, k.neu], ['weg', 'Weggefallen', MinusCircle, k.weggefallen],
                ['daten', 'Andere Angaben', Pencil, k.daten], ['aendern', 'Zu ändern', CheckSquare, erg.zu_aendern.gesamt]]} />
              {reiter === 'preise' && (
                <div className="stapel">
                  <div className="raster raster-3">
                    <Feld titel="Welcher Preis?"><Auswahl wert={feld} optionen={[...erg.felder, ['alle', 'Alle Preise']]} onChange={setPreisfeld} /></Feld>
                    <Feld titel="Richtung"><Segmente name="Richtung" optionen={[['alle', 'Alle'], ['hoch', 'Teurer'], ['runter', 'Günstiger']]} wert={richtung} onChange={setRichtung} /></Feld>
                    <Feld titel="Kleine Änderungen ausblenden" rechts={<span className="feld-wert">{ab ? `unter ${ab} %` : 'nein'}</span>}><Regler min={0} max={30} wert={ab} onChange={setAb} aria-valuetext={ab ? `unter ${ab} Prozent` : 'nein'} /></Feld>
                  </div>
                  {(k.groesste_erhoehung || k.groesste_senkung) && <div className="spalte" style={{ gap: '.2rem' }}><Extrem titel="Grösste Erhöhung" x={k.groesste_erhoehung} w={w} art="plus" /><Extrem titel="Grösste Senkung" x={k.groesste_senkung} w={w} art="minus" /></div>}
                  <Tabelle name="Preisänderungen" daten={preise} spalten={['Artikelnummer', 'Bezeichnung', ...(feld === 'alle' ? ['Preisfeld'] : []), 'Alt', 'Neu', 'Differenz', 'Differenz %']} zellen={{ Differenz: differenz, 'Differenz %': differenzProzent }} leer="Mit diesem Filter gibt es keine Änderung." />
                </div>
              )}
              {reiter === 'neu' && <Tabelle key="neu" name="Neue Artikel" daten={erg.neu} spalten={['Artikelnummer', 'EAN', 'Bezeichnung', 'Einkaufspreis', 'UVP']} formate={preisSpalten} leer="Keine neuen Artikel."
                rechts={k.neu > 0 && <Knopf icon={Package} onClick={() => artikelEroeffnen(navigate, infos.neu, auswahl.neu, erg.neu_zeilen)}>{k.neu === 1 ? 'Diesen Artikel eröffnen' : `Diese ${k.neu} Artikel eröffnen`}</Knopf>} />}
              {reiter === 'weg' && <Tabelle key="weg" name="Weggefallene Artikel" daten={erg.weggefallen} spalten={['Artikelnummer', 'EAN', 'Bezeichnung', 'Einkaufspreis', 'UVP']} formate={preisSpalten} leer="Es ist kein Artikel weggefallen." />}
              {reiter === 'daten' && <Tabelle key="daten" name="Andere Angaben" daten={erg.daten} spalten={['Artikelnummer', 'Bezeichnung', 'Feld', 'Alt', 'Neu']} leer="Bezeichnung, Einheit und EAN sind überall gleich." />}
              {reiter === 'aendern' && <><p className="leise" style={{ margin: '0 0 .9rem' }}>Das muss im System angepasst werden – gleiches Blatt wie in der Excel.</p><Tabelle key="aendern" name="Zu ändern" daten={erg.zu_aendern} leer="Es gibt nichts anzupassen." /></>}
            </Karte>
          </>
        )}
        {['alt', 'neu'].map((art) => infos[art] && !infos[art].leer && (
          <Klapp key={infos[art].id} titel={`Spalten der ${art === 'alt' ? 'alten' : 'neuen'} Liste`} unter={infos[art].name} icon={Pencil}>
            <Zuordnung dateiId={infos[art].id} roh={infos[art].roh} bisher={auswahl[art]} onChange={(a) => setAuswahl((d) => ({ ...d, [art]: a }))} />
          </Klapp>
        ))}
      </div>
    </div>
  )
}
