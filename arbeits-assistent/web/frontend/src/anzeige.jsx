// Aussehen nach Wunsch – jede Person für sich: Farbe, Hintergrund, Helligkeit, Schrift, Glas, Ecken, Abstände, Bewegung.
// Gespeichert im Profil (profil.jsx). index.html setzt alles schon vor dem ersten Zeichnen (kein Aufblitzen).
import { useCallback, useMemo, useRef, useState } from 'react'
import { flushSync } from 'react-dom'
import { Check, Droplets, FileText, ImagePlus, Monitor, Moon, Palette, RotateCcw, Sun, Trash2, Waves, X } from 'lucide-react'
import { del, hochladen } from './api'
import { zuOklch } from './farben'
import { FARBEN as AKZENTE, bildNeu, profilZuruecksetzen, themaAufloesen, useEinstellung, useProfil, wenigBewegung } from './profil'
import { Knopf, Regler, Segmente, Schalter, useAktion } from './ui'

export { wenigBewegung }

// Farben der Werkzeuge (Symbole im Menü und im Seitenkopf)
const FARBEN = {
  dunkel: { start: '#6FE3F5', mail: '#9DBBFF', aufgaben: '#6FE3F5', preisliste: '#FFB86B', vergleich: '#FBC75A', tabelle: '#5EEAD4',
    artikel: '#A8C1FF', praesentation: '#C9BBFF', pdf: '#FF9FA9', wissen: '#62E08F', trends: '#F7A3CF', einstellungen: '#C6CDD9' },
  hell: { start: '#0B6478', mail: '#1D4ED8', aufgaben: '#0B6478', preisliste: '#B23C0C', vergleich: '#8F4700', tabelle: '#0F6A62',
    artikel: '#3F37C2', praesentation: '#5B21B6', pdf: '#B4233D', wissen: '#116530', trends: '#A8145A', einstellungen: '#3D485A' },
}
export const SCHRIFTEN = [['normal', 'Normal'], ['gross', 'Gross'], ['sehr-gross', 'Sehr gross']]

export function useThema() {
  const { einstellungen: { aussehen: anzeige } } = useProfil()
  const [, aendern] = useEinstellung('aussehen')
  const thema = themaAufloesen(anzeige.thema)
  // Lichtschalter: das neue Licht breitet sich vom Schalter her aus
  const setzen = useCallback((aenderung, ereignis) => {
    const wechsel = aenderung.thema && themaAufloesen(aenderung.thema) !== document.documentElement.dataset.thema
    if (!wechsel || !document.startViewTransition || wenigBewegung()) { aendern(aenderung); return }
    const r = ereignis?.currentTarget?.getBoundingClientRect?.()
    const x = r ? r.left + r.width / 2 : window.innerWidth / 2, y = r ? r.top + r.height / 2 : window.innerHeight / 2
    const radius = Math.hypot(Math.max(x, window.innerWidth - x), Math.max(y, window.innerHeight - y))
    const uebergang = document.startViewTransition(() => flushSync(() => aendern(aenderung)))
    uebergang.ready.then(() => document.documentElement.animate(
      { clipPath: [`circle(0px at ${x}px ${y}px)`, `circle(${radius}px at ${x}px ${y}px)`] },
      { duration: 550, easing: 'cubic-bezier(.3,.7,.2,1)', pseudoElement: '::view-transition-new(root)' })).catch(() => {})
  }, [aendern])
  return useMemo(() => ({ thema, anzeige, setzen, farbe: (k) => FARBEN[thema][k] }), [thema, anzeige, setzen])
}

function Wahl({ an, onClick, icon: Icon, titel, text, probe }) {
  return (
    <button type="button" className={`wahl glanz ${an ? 'an' : ''}`} aria-pressed={an} onClick={onClick}>
      {Icon && <Icon size={22} aria-hidden="true" />}
      {probe}
      <span><b>{titel}</b>{text && <small>{text}</small>}</span>
      {an && <Check className="wahl-haken" size={18} aria-hidden="true" />}
    </button>
  )
}

const FARBNAMEN = ['Petrol', 'Blau', 'Violett', 'Magenta', 'Rot', 'Kupfer', 'Grün', 'Schiefer']

function Farbwahl({ akzent, setzen }) {
  const eigene = !AKZENTE.some((f) => f.toLowerCase() === akzent.toLowerCase())
  return (
    <div className="farbwahl" role="group" aria-label="Deine Farbe">
      {AKZENTE.map((f, i) => (
        <button key={f} type="button" className={`farbe ${f.toLowerCase() === akzent.toLowerCase() ? 'an' : ''}`} style={{ '--f': f }} aria-pressed={f.toLowerCase() === akzent.toLowerCase()}
          aria-label={FARBNAMEN[i]} title={FARBNAMEN[i]} onClick={() => setzen({ akzent: f })}><Check size={20} strokeWidth={3} aria-hidden="true" /></button>
      ))}
      <label className={`farbe eigene ${eigene ? 'an' : ''}`} style={eigene ? { '--f': akzent } : undefined} title="Eigene Farbe">
        {eigene ? <Check size={20} strokeWidth={3} aria-hidden="true" /> : <Palette size={20} aria-hidden="true" />}
        <input type="color" value={akzent} aria-label="Eigene Farbe wählen" onChange={(e) => setzen({ akzent: e.target.value })} />
      </label>
    </div>
  )
}

function Eigenesbild({ p, setzen }) {
  const eingabe = useRef(null)
  const [laeuft, los] = useAktion()
  const laden = async (datei) => {
    if (await los(() => hochladen(`/profile/${p.id}/bild/hintergrund`, { datei }))) { await bildNeu(); setzen({ hintergrund: 'bild' }) }
  }
  return (
    <>
      <Wahl an={p.einstellungen.aussehen.hintergrund === 'bild' && p.bild} icon={ImagePlus} titel="Eigenes Bild" text={laeuft ? 'wird geladen …' : p.bild ? 'dein Foto' : 'Foto auswählen'}
        onClick={() => (p.bild && p.einstellungen.aussehen.hintergrund !== 'bild' ? setzen({ hintergrund: 'bild' }) : eingabe.current.click())} />
      <input ref={eingabe} type="file" accept=".png,.jpg,.jpeg,.webp" hidden onChange={(e) => { if (e.target.files[0]) laden(e.target.files[0]); e.target.value = '' }} />
    </>
  )
}

// Die Auswahl selbst – im Seitenfenster «Aussehen» (mit Vorschau am ganzen Tool) und in den Einstellungen
export function AnzeigeWahl({ kurz }) {
  const p = useProfil()
  const { anzeige: a, setzen, thema } = useThema()
  const [mehr, setMehr] = useState(!kurz)
  const bunt = zuOklch(a.akzent)[1] > 0.02
  return (
    <div className="aussehen">
      <section>
        <h3>Deine Farbe</h3>
        <Farbwahl akzent={a.akzent} setzen={setzen} />
        <p className="hilfe">Auch das Wasser, PowerPoint und PDF nehmen diese Farbe an.{bunt ? '' : ' Grau bleibt grau.'} Text bleibt immer gut lesbar.</p>
      </section>
      <section>
        <h3>Helligkeit</h3>
        <div className="wahl-reihe drei">
          <Wahl an={a.thema === 'hell'} onClick={(e) => setzen({ thema: 'hell' }, e)} icon={Sun} titel="Hell" />
          <Wahl an={a.thema === 'dunkel'} onClick={(e) => setzen({ thema: 'dunkel' }, e)} icon={Moon} titel="Dunkel" />
          <Wahl an={a.thema === 'auto'} onClick={(e) => setzen({ thema: 'auto' }, e)} icon={Monitor} titel="Wie Windows" />
        </div>
      </section>
      <section>
        <h3>Schriftgrösse</h3>
        <div className="wahl-reihe drei">
          {SCHRIFTEN.map(([k, name], i) => <Wahl key={k} an={a.schrift === k} onClick={() => setzen({ schrift: k })} titel={name} probe={<span className="wahl-probe" style={{ fontSize: ['18px', '23px', '28px'][i] }} aria-hidden="true">Aa</span>} />)}
        </div>
      </section>
      <section>
        <h3>Hintergrund</h3>
        <div className="wahl-reihe zwei">
          <Wahl an={a.hintergrund === 'fluss'} onClick={() => setzen({ hintergrund: 'fluss' })} icon={Waves} titel="Wasser" text="fliesst, wenn du etwas tust" />
          <Wahl an={a.hintergrund === 'ruhig'} onClick={() => setzen({ hintergrund: 'ruhig' })} icon={Droplets} titel="Ruhig" text="weicher Farbverlauf" />
          <Wahl an={a.hintergrund === 'papier'} onClick={() => setzen({ hintergrund: 'papier' })} icon={FileText} titel="Einfarbig" text="ganz schlicht" />
          <Eigenesbild p={p} setzen={setzen} />
        </div>
        {p.bild && <Knopf className="klein" art="leise" icon={Trash2} style={{ marginTop: '.4rem' }} onClick={async () => { await del(`/profile/${p.id}/bild/hintergrund`); if (a.hintergrund === 'bild') setzen({ hintergrund: 'fluss' }); bildNeu() }}>Eigenes Bild entfernen</Knopf>}
      </section>
      {!mehr ? <Knopf onClick={() => setMehr(true)}>Mehr einstellen</Knopf> : (
        <>
          <section>
            <h3>Schriftart</h3>
            <div className="wahl-reihe drei">
              <Wahl an={a.schriftart === 'manrope'} onClick={() => setzen({ schriftart: 'manrope' })} titel="Manrope" text="klar und modern" probe={<span className="wahl-probe" style={{ fontFamily: 'Manrope Variable' }} aria-hidden="true">ag1</span>} />
              <Wahl an={a.schriftart === 'atkinson'} onClick={() => setzen({ schriftart: 'atkinson' })} titel="Atkinson" text="am besten lesbar" probe={<AtkinsonProbe />} />
              <Wahl an={a.schriftart === 'system'} onClick={() => setzen({ schriftart: 'system' })} titel="Windows" text="wie in Outlook" probe={<span className="wahl-probe" style={{ fontFamily: 'Segoe UI, system-ui' }} aria-hidden="true">ag1</span>} />
            </div>
          </section>
          <section>
            <h3><label htmlFor="glas">Durchsichtigkeit</label><span className="feld-wert">{a.glas === 0 ? 'keine' : `${a.glas} %`}</span></h3>
            <Regler id="glas" min={0} max={100} wert={a.glas} disabled={a.effekte === 'aus' || a.kontrast === 'stark'} onChange={(glas) => setzen({ glas })} />
          </section>
          <section className="paar">
            <div><h3>Ecken</h3><Segmente name="Ecken" wert={a.ecken} onChange={(ecken) => setzen({ ecken })} optionen={[['rund', 'Rund'], ['weich', 'Weich'], ['klar', 'Gerade']]} /></div>
            <div><h3>Abstände</h3><Segmente name="Abstände" wert={a.dichte} onChange={(dichte) => setzen({ dichte })} optionen={[['luftig', 'Luftig'], ['normal', 'Normal'], ['kompakt', 'Eng']]} /></div>
          </section>
          <section>
            <h3>Bewegung</h3>
            <Segmente name="Effekte" wert={a.bewegung === 'wenig' ? 'aus' : a.effekte} onChange={(x) => setzen({ effekte: x, bewegung: x === 'aus' ? 'wenig' : 'normal' })}
              optionen={[['voll', 'Alles fliesst'], ['leicht', 'Wenig'], ['aus', 'Keine']]} />
            <p className="hilfe">{a.effekte === 'aus' || a.bewegung === 'wenig' ? 'Alles steht still und die Flächen sind deckend.' : a.effekte === 'leicht' ? 'Der Hintergrund steht still, nur Knöpfe und Auswahl bewegen sich.' : 'Das Wasser fliesst und reagiert auf Klicks. Nach einer Minute Pause steht es still.'}</p>
          </section>
          <section>
            <h3>Lesbarkeit</h3>
            <Schalter an={a.kontrast === 'stark'} onChange={(x) => setzen({ kontrast: x ? 'stark' : 'normal' })}>Starker Kontrast <span className="sehr-leise">(kräftige Schrift und Ränder, {thema === 'hell' ? 'weisser' : 'schwarzer'} Grund)</span></Schalter>
          </section>
          <Knopf art="leise" icon={RotateCcw} onClick={() => profilZuruecksetzen('aussehen')}>Zurück auf Standard</Knopf>
        </>
      )}
    </div>
  )
}
function AtkinsonProbe() {
  useMemo(() => { import('./atkinson') }, [])
  return <span className="wahl-probe" style={{ fontFamily: 'Atkinson Hyperlegible Next Variable' }} aria-hidden="true">ag1</span>
}

// Seitenfenster «Aussehen»: schwebt rechts, der Rest des Tools bleibt sichtbar und ändert sich sofort mit
export function AussehenFenster({ zu }) {
  const p = useProfil()
  return (
    <aside className="seitenfenster" aria-label="Aussehen" onKeyDown={(e) => { if (e.key === 'Escape') { e.stopPropagation(); zu() } }}>
      <header><div><h2>Aussehen</h2><p>{p.profile.length > 1 ? `Gilt nur für ${p.name}.` : 'Du siehst jede Änderung sofort.'}</p></div><Knopf art="leise" icon={X} title="Schliessen (Esc)" onClick={zu} autoFocus /></header>
      <div className="seitenfenster-inhalt"><AnzeigeWahl kurz /></div>
    </aside>
  )
}
