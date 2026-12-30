// Echte Seiten als Bild (Folien und PDF) und der Knopf «Als PDF», den alle Werkzeuge benutzen
import { useState } from 'react'
import { createPortal } from 'react-dom'
import { Download, FileText, ShieldAlert, ShieldCheck, X } from 'lucide-react'
import { pdfLaden } from './api'
import { profilJetzt } from './profil'
import { n, zahlText } from './texte'
import { Fenster, Hinweis, Knopf, useAktion, useMeldung } from './ui'

// Eine Seite im Raster: Bild, Nummer, Titel, Knöpfe. bild: Adresse oder null (wird gerade gezeichnet)
export function Seite({ nr, bild, titel, aus, onClick, mass, children, klasse = '', name, ...rest }) {
  return (
    <figure className={`seite ${aus ? 'aus' : ''} ${klasse}`} style={{ margin: 0, '--mass': mass }} {...rest}>
      <button type="button" className={`seite-bild ${bild ? '' : 'wartet'}`} onClick={onClick} aria-label={name || `Seite ${nr} ansehen`}>{bild && <img src={bild} alt="" loading="lazy" draggable={false} />}</button>
      <figcaption className="seite-zeile"><span className="seite-nr">{nr}</span>{titel !== undefined && <span className="seite-titel">{titel}</span>}{children && <span className="seite-knoepfe">{children}</span>}</figcaption>
    </figure>
  )
}

// Jede Zahl wurde nach dem Erstellen nochmals aus der fertigen Datei gelesen und mit der Quelle verglichen
export function Geprueft({ zahlen, falsch = 0, was = 'Zahlen', text = 'mit deiner Datei verglichen' }) {
  if (!zahlen) return null
  return falsch ? <span className="geprueft gelb"><ShieldAlert size={19} aria-hidden="true" />{n(falsch, 'Abweichung', 'Abweichungen')} bei {zahlen} {was}</span>
    : <span className="geprueft"><ShieldCheck size={19} aria-hidden="true" /><span>{zahlText(zahlen)} {was} <span className="gepr-lang">{text}</span><span className="gepr-kurz">geprüft</span></span></span>
}

export function Lichtbild({ src, zu, titel }) {
  return createPortal(<div className="lightbox" role="dialog" aria-modal="true" aria-label={titel} onClick={zu} onKeyDown={(e) => { if (e.key === 'Escape') zu() }}>
    <img src={src} alt={titel} style={{ background: '#fff' }} /><Knopf icon={X} autoFocus onClick={zu}>Schliessen</Knopf></div>, document.body)
}

export function PdfSeiten({ token, seiten, masse = [], breite = 420 }) {
  const [gross, setGross] = useState(null)
  return (
    <>
      <div className="seiten hoch">
        {Array.from({ length: seiten }, (_, i) => <Seite key={`${token}-${i}`} nr={i + 1} mass={masse[i] || '210 / 297'} bild={`/api/pdf/bild/${token}/${i}?b=${breite}`} onClick={() => setGross(i)} />)}
      </div>
      {gross !== null && <Lichtbild src={`/api/pdf/bild/${token}/${gross}?b=1500`} titel={`Seite ${gross + 1}`} zu={() => setGross(null)} />}
    </>
  )
}

export function PdfFenster({ r, zu }) {
  const [laeuft, los] = useAktion()
  return (
    <Fenster titel={r.name} icon={FileText} breit zu={zu} unter={n(r.seiten, 'Seite', 'Seiten')}
      fuss={<><span className="links"><Geprueft zahlen={r.pruefung?.zellen} falsch={r.pruefung?.fehlen?.length} was="Angaben" text="nachgeprüft" /></span><Knopf onClick={zu}>Schliessen</Knopf>
        <Knopf art="haupt" icon={Download} laeuft={laeuft} data-fokus onClick={async () => { if (await los(() => pdfLaden(r.token, r.name), 'PDF gespeichert, im Ordner «Downloads»')) zu() }}>PDF herunterladen</Knopf></>}>
      <div className="stapel">
        {(r.hinweise || []).map((h) => <Hinweis key={h} art="info">{h}</Hinweis>)}
        <PdfSeiten token={r.token} seiten={r.seiten} masse={r.masse} />
      </div>
    </Fenster>
  )
}

// holen(): legt das PDF auf dem Server ab und liefert { token, name, seiten, … }. Je nach Profil gleich speichern oder zuerst zeigen.
// const [zeigen, fenster, laeuft] = usePdf()
export function usePdf() {
  const [laeuft, los] = useAktion()
  const [r, setR] = useState(null)
  const melden = useMeldung()
  const zeigen = async (holen) => {
    const x = await los(holen)
    if (!x) return
    if (!profilJetzt().einstellungen.ausgabe.sofort) { setR(x); return }
    if (await los(() => pdfLaden(x.token, x.name))) melden('PDF gespeichert, im Ordner «Downloads»', 'ok', { text: 'Ansehen', icon: null, los: () => setR(x) })
  }
  return [zeigen, r && <PdfFenster r={r} zu={() => setR(null)} />, laeuft]
}

export function PdfKnopf({ holen, children = 'Als PDF', ...rest }) {
  const [zeigen, fenster, laeuft] = usePdf()
  return <><Knopf icon={FileText} laeuft={laeuft} onClick={() => zeigen(holen)} {...rest}>{children}</Knopf>{fenster}</>
}
