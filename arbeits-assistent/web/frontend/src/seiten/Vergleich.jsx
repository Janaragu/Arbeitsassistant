// Preislisten vergleichen: alte und neue Liste (PDF oder Excel) -> Preisänderungen, neu, weggefallen
import { useEffect, useMemo, useRef, useState } from 'react'
import { CheckSquare, Download, FileDiff, Link2, MinusCircle, Pencil, PlusCircle, SlidersHorizontal, Tag, TrendingDown, TrendingUp, X } from 'lucide-react'
import { herunterladen, hochladen, post } from '../api'
import {
  Ablage, Auswahl, Badge, Feld, Hinweis, Karte, Kennzahlen, Klapp, Knopf, Kopf, Laedt, Reiter, Schritte, Segmente,
  Tabelle, useAktion,
} from '../ui'
import Zuordnung from '../Zuordnung'
import { geld } from './Preisliste'
import { useThema } from '../Layout'

function Liste({ titel, datei, info, setDatei, setInfo, setAuswahl, los }) {
  if (!datei) {
    return (
      <div>
        <div className="feld-titel" style={{ marginBottom: 8 }}>{titel}</div>
        <Ablage typen={['pdf', 'xlsx']} onDateien={async ([f]) => {
          setDatei(f)
          const r = await los(() => hochladen('/tabelle/lesen', { datei: f }))
          if (r) setInfo(r); else setDatei(null)
        }} text={`${titel} hierher ziehen`} unter="PDF oder Excel" />
      </div>
    )
  }
  return (
    <div>
      <div className="feld-titel" style={{ marginBottom: 8 }}>{titel}</div>
      <div className="datei"><FileDiff size={18} style={{ color: 'var(--akzent-text)' }} /><span className="name">{datei.name}</span>
        {info && <span className="sehr-leise">{info.zeilen} Zeilen</span>}
        <Knopf art="leise" className="klein rund" icon={X} onClick={() => { setDatei(null); setInfo(null); setAuswahl(null) }} aria-label="Entfernen" /></div>
      {!info && <Laedt text="Wird gelesen …" />}
      {info?.leer && <Hinweis art="fehler">In «{datei.name}» wurde keine Tabelle erkannt.</Hinweis>}
      {info && !info.leer && info.hinweis && <Hinweis art="warnung">{info.hinweis}</Hinweis>}
    </div>
  )
}

export default function Vergleich() {
  const { farbe } = useThema()
  const [dateien, setDateien] = useState({ alt: null, neu: null })
  const [infos, setInfos] = useState({ alt: null, neu: null })
  const [auswahl, setAuswahl] = useState({ alt: null, neu: null })
  const [erg, setErg] = useState(null)
  const [reiter, setReiter] = useState('preise')
  const [preisfeld, setPreisfeld] = useState(null)
  const [ab, setAb] = useState(0)
  const [richtung, setRichtung] = useState('alle')
  const [heruntergeladen, setHeruntergeladen] = useState(false)
  const [laeuft, los] = useAktion()
  const t = useRef(null)

  const bereit = auswahl.alt && auswahl.neu && infos.alt && !infos.alt.leer && infos.neu && !infos.neu.leer
  useEffect(() => {
    if (!bereit) { setErg(null); return undefined }
    clearTimeout(t.current)
    t.current = setTimeout(async () => {
      try {
        const r = await post('/vergleich', auswahl)
        setErg(r)
        setPreisfeld((p) => p ?? r.felder[0] ?? 'alle')
      } catch (e) { setErg({ fehler: e.message }) }
    }, 300)
    return () => clearTimeout(t.current)
  }, [bereit, JSON.stringify(auswahl)]) // eslint-disable-line react-hooks/exhaustive-deps

  const preise = useMemo(() => {
    if (!erg?.preise) return null
    const i = Object.fromEntries(erg.preise.spalten.map((s, n) => [s, n]))
    const z = erg.preise.zeilen.filter((r) => (!preisfeld || preisfeld === 'alle' || r[i.Preisfeld] === preisfeld)
      && (!ab || Math.abs(r[i['Differenz %']] || 0) >= ab / 100)
      && (richtung === 'alle' || (richtung === 'hoch' ? r[i.Differenz] > 0 : r[i.Differenz] < 0)))
    return { ...erg.preise, zeilen: z }
  }, [erg, preisfeld, ab, richtung])

  const setze = (art) => ({
    setDatei: (f) => setDateien((d) => ({ ...d, [art]: f })),
    setInfo: (i) => setInfos((d) => ({ ...d, [art]: i })),
    setAuswahl: (a) => setAuswahl((d) => ({ ...d, [art]: a })),
  })
  const k = erg?.kennzahlen
  const w = erg?.waehrung || 'CHF'
  const schritt = heruntergeladen ? 2 : dateien.alt && dateien.neu ? 1 : 0

  return (
    <div>
      <Kopf titel="Preislisten-Vergleich" icon={FileDiff} farbe={farbe('vergleich')}
        text="Alte und neue Preisliste hineinziehen (PDF oder Excel): Preisänderungen, neue und weggefallene Artikel." />
      <Schritte aktiv={schritt} erledigt={heruntergeladen ? 3 : schritt} />
      <div className="raster raster-2">
        <Liste titel="Alte Preisliste" datei={dateien.alt} info={infos.alt} los={los} {...setze('alt')} />
        <Liste titel="Neue Preisliste" datei={dateien.neu} info={infos.neu} los={los} {...setze('neu')} />
      </div>
      {['alt', 'neu'].map((art) => (infos[art] && !infos[art].leer ? (
        <div key={art} style={{ marginTop: 14 }}>
          <Klapp titel={`${art === 'alt' ? 'Alte' : 'Neue'} Liste: ${infos[art].name} · ${infos[art].zeilen} Zeilen · Spaltenzuordnung`} icon={SlidersHorizontal}>
            <Zuordnung dateiId={infos[art].id} titel={`Spaltenzuordnung ${art === 'alt' ? 'alte' : 'neue'} Liste`} onChange={setze(art).setAuswahl} />
          </Klapp>
        </div>
      ) : null))}
      {bereit && !erg && <Laedt text="Listen werden verglichen …" />}
      {erg?.fehler && <Hinweis art="fehler">{erg.fehler}</Hinweis>}
      {k && (
        <>
          <h2 style={{ fontSize: 24, margin: '28px 0 16px' }}>Ergebnis</h2>
          {!k.gefunden && <Hinweis art="warnung">Kein Artikel kommt in beiden Listen vor. Stimmt die Zuordnung von Artikelnummer/EAN/E-Nr?</Hinweis>}
          <Kennzahlen liste={[[`Preisänderungen (${k.preisfeld})`, k.aenderungen, `${k.erhoehungen} Erhöhungen, ${k.senkungen} Senkungen von ${k.gefunden} Artikeln in beiden Listen`],
            ['Ø Änderung', k.durchschnitt != null ? `${k.durchschnitt > 0 ? '+' : ''}${(k.durchschnitt * 100).toFixed(1)} %` : '–', 'Durchschnitt der geänderten Preise'],
            ['Neue Artikel', k.neu], ['Weggefallen', k.weggefallen], ['Geänderte Stammdaten', k.daten, 'Bezeichnung, Einheit oder EAN anders']]} />
          <div className="badges" style={{ marginBottom: 18 }}>
            {k.groesste_erhoehung && <Badge farbe="rot" icon={TrendingUp}>Grösste Erhöhung: {k.groesste_erhoehung.Artikelnummer} {String(k.groesste_erhoehung.Bezeichnung || '').slice(0, 30)} {geld(k.groesste_erhoehung.Alt, w)} → {geld(k.groesste_erhoehung.Neu, w)} (+{(k.groesste_erhoehung['Differenz %'] * 100).toFixed(1)} %)</Badge>}
            {k.groesste_senkung && <Badge farbe="gruen" icon={TrendingDown}>Grösste Senkung: {k.groesste_senkung.Artikelnummer} {String(k.groesste_senkung.Bezeichnung || '').slice(0, 30)} {geld(k.groesste_senkung.Alt, w)} → {geld(k.groesste_senkung.Neu, w)} ({(k.groesste_senkung['Differenz %'] * 100).toFixed(1)} %)</Badge>}
          </div>
          <Reiter aktiv={reiter} onChange={setReiter} reiter={[['preise', `Preisänderungen (${erg.preise.gesamt})`, Tag], ['neu', `Neu (${k.neu})`, PlusCircle],
            ['weg', `Weggefallen (${k.weggefallen})`, MinusCircle], ['daten', `Stammdaten (${k.daten})`, Pencil], ['aendern', `Zu ändern (${erg.zu_aendern.gesamt})`, CheckSquare]]} />
          {reiter === 'preise' && (
            <>
              <div className="raster raster-3" style={{ alignItems: 'end', marginBottom: 14 }}>
                <Feld titel="Preisfeld"><Auswahl wert={preisfeld || 'alle'} optionen={['alle', ...erg.felder]} onChange={setPreisfeld} /></Feld>
                <Feld titel={`Nur Änderungen ab ${ab} %`}><input type="range" min={0} max={30} value={ab} onChange={(e) => setAb(Number(e.target.value))} style={{ accentColor: 'var(--akzent)' }} /></Feld>
                <Feld titel="Richtung"><Segmente optionen={[['alle', 'alle'], ['hoch', 'Erhöhungen'], ['runter', 'Senkungen']]} wert={richtung} onChange={setRichtung} /></Feld>
              </div>
              <div className="sehr-leise" style={{ marginBottom: 8 }}>{preise.zeilen.length} von {erg.preise.gesamt} Preisänderungen</div>
              <Tabelle daten={preise} spalten={['Artikelnummer', 'Bezeichnung', 'Preisfeld', 'Alt', 'Neu', 'Differenz', 'Differenz %']} />
            </>
          )}
          {reiter === 'neu' && <Tabelle daten={erg.neu} spalten={['Artikelnummer', 'EAN', 'Bezeichnung', 'Einkaufspreis', 'UVP']} formate={{ preis: ['Einkaufspreis', 'UVP'] }} />}
          {reiter === 'weg' && <Tabelle daten={erg.weggefallen} spalten={['Artikelnummer', 'EAN', 'Bezeichnung', 'Einkaufspreis', 'UVP']} formate={{ preis: ['Einkaufspreis', 'UVP'] }} />}
          {reiter === 'daten' && <Tabelle daten={erg.daten} spalten={['Artikelnummer', 'Bezeichnung', 'Feld', 'Alt', 'Neu']} />}
          {reiter === 'aendern' && <><div className="sehr-leise" style={{ marginBottom: 8 }}>Was in unserem System angepasst werden muss.</div><Tabelle daten={erg.zu_aendern} /></>}
          <div className="abstand" />
          <Knopf art="haupt" className="gross" icon={Download} laeuft={laeuft}
            onClick={async () => { if (await los(() => herunterladen('/vergleich/excel', auswahl, 'Vergleich.xlsx').then(() => true))) setHeruntergeladen(true) }}>
            Vergleich als Excel herunterladen
          </Knopf>
        </>
      )}
    </div>
  )
}
