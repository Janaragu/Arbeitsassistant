// Eine Folie bearbeiten: links das echte Bild der Folie, rechts Titel, Satz, Darstellung und welche Spalten sie zeigt.
// Jede Änderung wird gleich neu gebaut; das Bild zeigt genau das, was in PowerPoint steht.
import { useEffect, useRef, useState } from 'react'
import { AlignLeft, ArrowLeft, ArrowRight, BarChart3, BarChartHorizontal, ChartColumnStacked, Image as BildIcon, LineChart, Sparkles, Table2 } from 'lucide-react'
import { hochladen } from './api'
import { Auswahl, Feld, Fenster, Knopf, Pillen, Schalter, useAktion } from './ui'

export const FORMEN = [['saeulen', 'Säulen', BarChart3], ['balken', 'Balken', BarChartHorizontal], ['linie', 'Linie', LineChart], ['gestapelt', 'Gestapelt', ChartColumnStacked], ['tabelle', 'Tabelle', Table2]]
export const ART_NAME = { titel: 'Titelfolie', diagramm: 'Diagramm', tabelle: 'Tabelle', kennzahlen: 'Kennzahlen', text: 'Text', bild: 'Bild', abschnitt: 'Zwischentitel', schluss: 'Schlussfolie' }
export const ART_ICON = { titel: AlignLeft, diagramm: BarChart3, tabelle: Table2, kennzahlen: Sparkles, text: AlignLeft, bild: BildIcon, abschnitt: AlignLeft, schluss: AlignLeft }

const punkteText = (l) => (l || []).map((p) => (p.startsWith('\t') ? `   ${p.slice(1)}` : p)).join('\n')
const punkteLesen = (t) => t.split('\n').map((z) => (/^(\t|\s{2,})/.test(z) ? `\t${z.trim()}` : z.trim().replace(/^[-–•*]\s+/, ''))).filter((z) => z.trim())

function BildFeld({ e, aendern }) {
  const [laeuft, los] = useAktion()
  const eingabe = useRef(null)
  return (
    <Feld titel="Bild" hilfe="PNG oder JPG. Es wird nie verzerrt.">
      <Knopf icon={BildIcon} laeuft={laeuft} onClick={() => eingabe.current.click()}>{e.bild ? 'Anderes Bild wählen' : 'Bild wählen'}</Knopf>
      <input ref={eingabe} type="file" hidden accept=".png,.jpg,.jpeg,.webp" onChange={async (x) => {
        const datei = x.target.files[0]; x.target.value = ''
        const r = datei && await los(() => hochladen('/praesentation/bild', { datei }))
        if (r) aendern({ bild: r.id, ...(e.titel && e.titel !== 'Bild' ? {} : { titel: r.name.replace(/\.[^.]+$/, '').replace(/[_-]+/g, ' ') }) })
      }} />
    </Feld>
  )
}

export default function FolieFenster({ e, teil, bilder, baut, aendern, zu, vor, zurueck, stelle }) {
  const [seite, setSeite] = useState(0)
  const [punkte, setPunkte] = useState(() => punkteText(e.punkte))
  useEffect(() => { setSeite(0); setPunkte(punkteText(e.punkte)) }, [e.id]) // eslint-disable-line react-hooks/exhaustive-deps
  const spalten = teil?.spalten || []
  const zahlen = spalten.map((s, i) => [i, s.name, s.art]).filter(([, , a]) => a === 'zahl' || a === 'prozent')
  const texte = spalten.map((s, i) => [i, s.name, s.art]).filter(([, , a]) => a === 'text' || a === 'datum')
  const s = Math.min(seite, Math.max(0, bilder.length - 1))
  const taste = (x) => { if (['INPUT', 'TEXTAREA', 'SELECT'].includes(x.target.tagName)) return; if (x.key === 'ArrowRight' && vor) vor(); if (x.key === 'ArrowLeft' && zurueck) zurueck() }
  return (
    <Fenster titel={`Folie ${stelle}`} unter={ART_NAME[e.art]} breit zu={zu} fuss={<><span className="links zeile"><Knopf icon={ArrowLeft} disabled={!zurueck} onClick={zurueck}>Vorherige</Knopf><Knopf disabled={!vor} onClick={vor}>Nächste<ArrowRight size={19} aria-hidden="true" /></Knopf></span><Knopf art="haupt" onClick={zu}>Fertig</Knopf></>}>
      <div className="folie-bearbeiten" onKeyDown={taste}>
        <div className="stapel" style={{ gap: '.7rem' }}>
          <div className={`seite-bild ${baut || !bilder.length ? 'wartet' : ''}`} style={{ cursor: 'default', transform: 'none' }}>{bilder.length > 0 && <img key={e.id} src={`${bilder[s]}?b=1200`} alt={`Folie ${stelle}`} />}</div>
          {bilder.length > 1 && <div className="zeile" style={{ justifyContent: 'center' }}><Knopf className="klein" icon={ArrowLeft} title="Vorherige Seite" disabled={!s} onClick={() => setSeite(s - 1)} /><span className="leise">{s + 1} von {bilder.length} Folien</span><Knopf className="klein" icon={ArrowRight} title="Nächste Seite" disabled={s >= bilder.length - 1} onClick={() => setSeite(s + 1)} /></div>}
        </div>
        <div className="spalte" style={{ gap: '1.15rem' }}>
          <Feld titel="Titel"><input className="feld" data-fokus value={e.titel || ''} onChange={(x) => aendern({ titel: x.target.value })} /></Feld>
          {!['schluss', 'kennzahlen'].includes(e.art) && (
            <Feld titel={e.art === 'titel' ? 'Untertitel' : 'Satz darunter'} rechts={e.art === 'diagramm' && !e.unter_auto && <button type="button" className="link-knopf klein" onClick={() => aendern({ unter_auto: true })}>wieder berechnen</button>}
              hilfe={e.art === 'diagramm' && e.unter_auto ? 'Aus deinen Zahlen berechnet. Du kannst ihn überschreiben.' : undefined}>
              <textarea className="feld" rows={e.art === 'titel' ? 1 : 3} value={e.unter || ''} onChange={(x) => aendern({ unter: x.target.value, unter_auto: false })} /></Feld>
          )}
          {e.art === 'diagramm' && (
            <>
              <div><div className="feld-titel" style={{ marginBottom: '.4rem' }}>Darstellung</div>
                <div className="formwahl" role="group" aria-label="Darstellung">{FORMEN.map(([k, name, Icon]) => <button key={k} type="button" className={e.form === k ? 'an' : ''} aria-pressed={e.form === k} onClick={() => aendern({ form: k })}><Icon size={24} aria-hidden="true" />{name}</button>)}</div></div>
              {zahlen.length > 1 && !e.quer && (
                <div><div className="feld-titel" style={{ marginBottom: '.4rem' }}>Werte</div>
                  <Pillen name="Werte" optionen={zahlen.map(([i, name]) => [i, name])} gewaehlt={e.werte} onChange={(w) => w.length && w.length <= 6 && aendern({ werte: zahlen.map(([i]) => i).filter((i) => w.includes(i)) })} /></div>
              )}
              {texte.length > 1 && !e.quer && (
                <Feld titel="Zeigen pro"><Auswahl wert={e.achse} optionen={texte.map(([i, name]) => [i, name])} onChange={(v) => aendern({ achse: Number(v), gruppe: e.gruppe === null || e.gruppe === undefined ? null : Number(v) })} /></Feld>
              )}
              {teil?.anzahl > 5 && !e.quer && (
                <div className="raster raster-filter" style={{ alignItems: 'end' }}>
                  <Feld titel="Wie viele"><Auswahl wert={e.top || ''} optionen={[['', 'alle'], ...[5, 8, 10, 11, 15].map((x) => [x, x === 11 ? '10 + Übrige' : `${x} grösste`])]} onChange={(v) => aendern(v ? { top: Number(v), sortieren: true } : { top: null })} /></Feld>
                  <Schalter an={e.sortieren || !!e.top} disabled={!!e.top} onChange={(sortieren) => aendern({ sortieren })}>Grösste zuerst</Schalter>
                </div>
              )}
            </>
          )}
          {e.art === 'tabelle' && (
            <>
              <div><div className="feld-titel" style={{ marginBottom: '.4rem' }}>Spalten</div>
                <Pillen name="Spalten" optionen={spalten.map((x, i) => [i, x.name])} gewaehlt={e.spalten} onChange={(w) => w.length && aendern({ spalten: spalten.map((_, i) => i).filter((i) => w.includes(i)) })} /></div>
              {teil?.anzahl > 10 && <Feld titel="Zeilen"><Auswahl wert={String(e.zeilen)} optionen={[['alle', `alle ${teil.anzahl}`], ...[10, 15, 25, 50].filter((x) => x < teil.anzahl).map((x) => [String(x), `die ersten ${x}`])]} onChange={(zeilen) => aendern({ zeilen })} /></Feld>}
            </>
          )}
          {e.art === 'text' && <Feld titel="Stichworte" hilfe="Eine Zeile pro Punkt. Mit zwei Leerzeichen am Anfang wird es ein Unterpunkt."><textarea className="feld" rows={7} value={punkte} onChange={(x) => { setPunkte(x.target.value); aendern({ punkte: punkteLesen(x.target.value) }) }} /></Feld>}
          {e.art === 'bild' && <BildFeld e={e} aendern={aendern} />}
        </div>
      </div>
    </Fenster>
  )
}
