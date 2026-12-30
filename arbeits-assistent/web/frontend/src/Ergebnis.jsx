// Das Ergebnis rechts im Chat: Tabelle, Preisvergleich, Folien, PDF, Fundstellen, Antwort-Entwurf oder Text – darunter die Dateien zum Herunterladen.
// Was drinsteht, liefert web/r_chat.py (zeigen()).
import { useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Copy, Download, ExternalLink, FileText, Maximize2, SquareArrowOutUpRight, X } from 'lucide-react'
import { post } from './api'
import Entwurf, { kopieren } from './Entwurf'
import { ergebnisNachladen, laden } from './gespraech'
import { ToolZeichen } from './Kaestchen'
import { toolFuer } from './menue'
import { MptErgebnis } from './Mpt'
import { Lichtbild, PdfKnopf, PdfSeiten } from './pdf'
import { zahlText } from './texte'
import { seiteOeffnen } from './uebergabe'
import { Fenster, Hinweis, Knopf, Laedt, Md, Reiter, Tabelle, useAktion, useMeldung } from './ui'

const GESPEICHERT = 'Gespeichert, im Ordner «Downloads»'

// ---------------------------------------------------------------------------
//  Tabelle
// ---------------------------------------------------------------------------
export function Tab({ e }) {
  const [gross, setGross] = useState(false)
  const [ragt, setRagt] = useState(false)               // breiter als die Fläche: dann hilft die grosse Ansicht
  const tabelle = useRef(null)
  useEffect(() => { const t = tabelle.current, messen = () => t && setRagt(t.offsetWidth > t.parentElement.clientWidth); messen(); const o = new ResizeObserver(messen); if (t) o.observe(t.parentElement); return () => o.disconnect() }, [e])
  const gelb = useMemo(() => new Set((e.gelb || []).map(([i, j]) => `${i}|${j}`)), [e])
  const treffer = new Set(e.treffer || []), breit = e.spalten.length > 5, rechts = (s) => s.art === 'zahl' || s.art === 'preis'
  if (!e.zeilen.length) return <p className="leise">Die Tabelle ist leer.</p>
  return (
    <>
      <table ref={tabelle} className={`tab ${breit ? 'breit' : ''}`}>
        <thead><tr>{e.spalten.map((s, j) => <th key={j} scope="col" className={`${rechts(s) ? 'r' : ''} ${treffer.has(j) ? 'treffer' : ''}`}>{s.name}</th>)}</tr></thead>
        <tbody>
          {e.zeilen.map((z, i) => (
            <tr key={i}>{e.spalten.map((s, j) => {
              const Als = j ? 'td' : 'th', x = z[j] ?? ''
              return <Als key={j} {...(j ? {} : { scope: 'row' })} className={`${rechts(s) ? 'r' : ''} ${gelb.has(`${i}|${j}`) ? 'gelb' : ''} ${treffer.has(j) ? 'treffer' : ''} ${s.art === 'hinweis' ? 'hinweis-z' : ''} ${String(x).length > 26 ? 'lang' : ''}`}>{x}</Als>
            })}</tr>
          ))}
        </tbody>
      </table>
      <div className="tab-fuss">
        <span>{e.gesamt > e.zeilen.length ? `Die ersten ${zahlText(e.zeilen.length)} von ${zahlText(e.gesamt)} Zeilen` : `${zahlText(e.gesamt)} ${e.gesamt === 1 ? 'Zeile' : 'Zeilen'}`}</span>
        {(e.zeilen.length > 10 || ragt) && <Knopf className="klein" art="leise" icon={Maximize2} onClick={() => setGross(true)}>Gross ansehen und suchen</Knopf>}
      </div>
      {gross && <Fenster titel={e.titel} voll zu={() => setGross(false)}><Tabelle name={e.titel} daten={{ spalten: e.spalten.map((s) => s.name), zeilen: e.zeilen, gesamt: e.gesamt }} /></Fenster>}
    </>
  )
}

// ---------------------------------------------------------------------------
//  Preisvergleich
// ---------------------------------------------------------------------------
function Vergleich({ e }) {
  const [art, setArt] = useState('alle')
  const z = e.zahlen, hoechste = Math.max(1, ...e.zeilen.map((x) => Math.abs(x.prozent || 0)))
  const wahl = [['alle', 'Alle', z.alle], ['teurer', 'Teurer', z.teurer], ['guenstiger', 'Günstiger', z.guenstiger], ['neu', 'Neu', z.neu], ['weg', 'Weggefallen', z.weg]].filter(([, , x]) => x)
  const zeilen = e.zeilen.filter((x) => art === 'alle' || x.art === art)
  return (
    <>
      <div className="filterreihe" role="group" aria-label="Welche Artikel?">{wahl.map(([k, name, x]) => <button key={k} type="button" className={`pille ${art === k ? 'an' : ''}`} aria-pressed={art === k} onClick={() => setArt(k)}>{name} <b>{x}</b></button>)}</div>
      <table className="tab">
        <thead><tr><th scope="col">Artikel</th><th scope="col" className="r">{e.spalten[0]}</th><th scope="col" className="r">{e.spalten[1]}</th><th scope="col">Änderung</th></tr></thead>
        <tbody>
          {zeilen.map((x, i) => (
            <tr key={`${x.nr}${i}`}>
              <th scope="row"><span className="nr-bez">{x.nr}<small>{x.bez}</small></span></th>
              <td className="r blass">{x.alt || '–'}</td><td className="r fett">{x.neu || '–'}</td>
              <td className={`aend ${x.art}`}>{x.prozent == null ? (x.art === 'neu' ? 'neu' : 'weggefallen') : <><i style={{ width: `${Math.max(4, Math.min(1, Math.abs(x.prozent) / hoechste) * 72)}px` }} aria-hidden="true" />{x.prozent > 0 ? '+' : '−'}{Math.abs(x.prozent).toFixed(1)} %</>}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  )
}

// ---------------------------------------------------------------------------
//  Folien
// ---------------------------------------------------------------------------
function Folien({ e }) {
  const [nr, setNr] = useState(0)
  const [gross, setGross] = useState(false)
  const bild = (i, b) => `/api/praesentation/bild/${e.token}/${i}?b=${b}`, anzahl = e.folien.length
  const taste = (x) => { const s = { ArrowRight: 1, ArrowLeft: -1 }[x.key]; if (s) { x.preventDefault(); setNr((i) => Math.max(0, Math.min(anzahl - 1, i + s))) } }
  return (
    <div className="folien-schau" onKeyDown={taste}>
      <button type="button" className="folie-gross" onClick={() => setGross(true)} aria-label={`Folie ${nr + 1} gross ansehen: ${e.folien[nr].titel}`}><img src={bild(nr, 1100)} alt={`Folie ${nr + 1}: ${e.folien[nr].titel}`} /></button>
      <div className="folien-klein" role="group" aria-label="Folien">
        {e.folien.map((f, i) => <button key={i} type="button" className={i === nr ? 'an' : ''} aria-pressed={i === nr} title={f.titel} aria-label={`Folie ${i + 1}: ${f.titel}`} onClick={() => setNr(i)}><img src={bild(i, 300)} alt="" loading="lazy" /><span aria-hidden="true">{i + 1}</span></button>)}
      </div>
      {gross && <Lichtbild src={bild(nr, 1700)} titel={`Folie ${nr + 1}`} zu={() => setGross(false)} />}
    </div>
  )
}

// ---------------------------------------------------------------------------
//  Fundstellen in Dokumenten
// ---------------------------------------------------------------------------
export function Stellen({ stellen, gemeint = stellen.length }) {
  const [laeuft, los] = useAktion()
  return (
    <div className="fundstellen">
      {stellen.map((t, i) => (
        <article key={`${t.id}${i}`} className={`blatt ${i < gemeint ? '' : 'auch'}`}>
          <header>{gemeint > 1 && i < gemeint ? <span className="nr" aria-label={`Quelle ${i + 1}`}>{i + 1}</span> : <FileText size={18} aria-hidden="true" />}<b>{t.quelle}</b>{t.pfad && <Knopf className="klein" art="leise" icon={ExternalLink} laeuft={laeuft} title="Dokument öffnen" onClick={() => los(() => post('/wissen/datei_oeffnen', { pfad: t.pfad }))} />}</header>
          <Md text={t.ausschnitt} />
        </article>
      ))}
    </div>
  )
}

function Vorschlaege({ e }) {
  const [nr, setNr] = useState(0)
  return (
    <div className="entwuerfe">
      {e.vorschlaege.length > 1 && <Reiter name="Vorschläge" aktiv={nr} onChange={setNr} reiter={e.vorschlaege.map((v, i) => [i, v.titel || `Vorschlag ${i + 1}`])} />}
      {e.vorschlaege.map((v, i) => <div key={i} hidden={i !== nr} className="entwurf-huelle"><Entwurf m={e.mail} v={v} name={`Text: ${v.titel}`} fuellen /></div>)}
    </div>
  )
}

function Text({ e }) {
  const [text, setText] = useState(e.text)
  const melden = useMeldung()
  if (e.roh) return <pre className="blatt roh">{e.text}</pre>
  return (
    <div className="entwurf fuellen">
      {e.bearbeiten ? <textarea className="feld" value={text} aria-label={e.titel} onChange={(x) => setText(x.target.value)} /> : <div className="blatt"><Md text={text} /></div>}
      <div className="zeile"><Knopf art="haupt" icon={Copy} onClick={() => kopieren(text, melden)}>Kopieren</Knopf><PdfKnopf holen={() => post('/pdf/text', { text, titel: e.bearbeiten ? '' : e.titel })} /></div>
    </div>
  )
}

const INHALT = {
  tabelle: Tab, vergleich: Vergleich, folien: Folien, entwurf: Vorschlaege, text: Text,
  stellen: ({ e }) => <Stellen stellen={e.stellen} gemeint={e.gemeint} />,
  pdf: ({ e }) => <><PdfSeiten token={e.token} seiten={Math.min(e.seiten, 40)} masse={e.masse} />{e.seiten > 40 && <p className="sehr-leise">Hier stehen die ersten 40 von {e.seiten} Seiten.</p>}</>,
  mpt: ({ e }) => <MptErgebnis erg={e.mpt} />,
}

const EIGENE_KNOEPFE = ['entwurf', 'text', 'mpt']                  // haben ihre Knöpfe beim Inhalt
function Fuss({ downloads, seite, art }) {
  const navigate = useNavigate()
  const [laeuft, los] = useAktion()
  const [welcher, setWelcher] = useState(null)
  if (EIGENE_KNOEPFE.includes(art) || !downloads.length && !seite) return null
  return (
    <footer className="tafel-fuss">
      {downloads.map((d, i) => (
        <Knopf key={`${d.name}${d.titel}`} art={i ? undefined : 'haupt'} icon={d.art === 'pdf_bauen' || d.form === 'pdf' ? FileText : Download} title={d.name} laeuft={laeuft && welcher === i} disabled={laeuft}
          onClick={() => { setWelcher(i); los(() => laden(d), GESPEICHERT) }}>{d.titel}</Knopf>
      ))}
      {seite && <Knopf art="leise" icon={SquareArrowOutUpRight} onClick={() => seiteOeffnen(navigate, seite)}>{seite.art === 'praesentation' ? 'Folien ändern' : 'Genauer ansehen'}</Knopf>}
    </footer>
  )
}

export default function Ergebnis({ m, zu }) {
  const e = m.ergebnis, tool = toolFuer(e.werkzeug), fehlt = !!e.nachladen
  const [teil, setTeil] = useState(0)
  useEffect(() => { if (fehlt) ergebnisNachladen(m.nr) }, [fehlt, m.nr])
  const offen = e.art === 'mehrere' ? { art: 'tabelle', ...e.teile?.[teil] } : e, Inhalt = INHALT[offen.art]
  return (
    <section className="rechts tafel" aria-label={`Ergebnis: ${e.titel}`}>
      <header className="tafel-kopf">
        <ToolZeichen tool={tool} />
        <div><h2>{e.art === 'mehrere' && offen.unter ? offen.titel : e.titel}</h2><p>{e.art === 'mehrere' && offen.unter ? offen.unter : e.unter}</p></div>
        <Knopf art="leise" icon={X} title="Ergebnis schliessen" onClick={zu} />
      </header>
      {e.art === 'mehrere' && e.teile && <div className="tafel-reiter"><Reiter name="Teile" aktiv={teil} onChange={setTeil} reiter={e.teile.map((t, i) => [i, t.titel])} /></div>}
      <div className={`tafel-innen art-${offen.art}`} tabIndex={['tabelle', 'vergleich'].includes(offen.art) ? 0 : undefined}>
        {fehlt ? <Laedt text="Das Ergebnis wird geholt …" /> : e.weg ? <Hinweis art="warnung">{e.weg}</Hinweis> : Inhalt && <Inhalt key={`${e.id}${teil}`} e={offen} />}
      </div>
      {!fehlt && !e.weg && <Fuss downloads={[...(offen.downloads || []), ...(offen === e ? [] : e.downloads || [])]} seite={offen.seite || e.seite} art={offen.art} />}
    </section>
  )
}
