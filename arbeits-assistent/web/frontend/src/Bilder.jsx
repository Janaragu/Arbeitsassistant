// Screenshots an Aufgaben: einfügen (Strg+V), hineinziehen oder auswählen; ansehen und löschen
import { useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { ImagePlus, Trash2, X } from 'lucide-react'
import { del, get, hochladen } from './api'
import { Becken } from './fluss'
import { Knopf, Laedt, useAktion, useFrage, useMeldung } from './ui'

const TYPEN = ['image/png', 'image/jpeg', 'image/gif', 'image/webp']
export const bildUrl = (id, name) => `/api/aufgaben/${id}/bilder/${encodeURIComponent(name)}`

function bilderAus(liste) {
  return [...liste].filter((f) => TYPEN.includes(f.type)).map((f, i) => (f.name && f.name !== 'image.png' ? f
    : new File([f], `screenshot-${Date.now()}-${i}.${f.type.split('/')[1].replace('jpeg', 'jpg')}`, { type: f.type })))
}

// Fläche zum Einfügen: Strg+V funktioniert, solange die Fläche sichtbar ist (z.B. im offenen Fenster)
export function Einfuegen({ onBilder, text = 'Screenshot einfügen', gross }) {
  const [drueber, setDrueber] = useState(false)
  const eingabe = useRef(null)
  const melden = useMeldung()
  useEffect(() => {
    const einfuegen = (e) => {
      const bilder = bilderAus([...(e.clipboardData?.items || [])].filter((i) => i.kind === 'file').map((i) => i.getAsFile()).filter(Boolean))
      if (bilder.length) { e.preventDefault(); onBilder(bilder) }
    }
    window.addEventListener('paste', einfuegen)
    return () => window.removeEventListener('paste', einfuegen)
  }, [onBilder])
  const nehmen = (liste) => {
    const b = bilderAus(liste)
    if (b.length) onBilder(b); else if (liste.length) melden('Das ist kein Bild. Möglich: PNG, JPG, GIF oder WEBP.', 'fehler')
  }
  return (
    <div className={`einfuegen ${gross ? 'gross' : ''} ${drueber ? 'drueber' : ''}`} style={{ cursor: 'pointer' }} tabIndex={0} role="button" aria-label={`${text}: Strg und V drücken oder Bild auswählen`}
      onClick={() => eingabe.current?.click()}
      onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); eingabe.current?.click() } }}
      onDragOver={(e) => { e.preventDefault(); setDrueber(true) }} onDragLeave={() => setDrueber(false)}
      onDrop={(e) => { e.preventDefault(); setDrueber(false); nehmen(e.dataTransfer.files) }}>
      {gross && <Becken pegel={drueber ? 0.55 : 0.14} />}
      <span className="ic" aria-hidden="true"><ImagePlus size={gross ? 30 : 22} /></span>
      <div>
        <div className="fett haupt-text">{text}: <span className="tasten"><kbd>Strg</kbd> + <kbd>V</kbd></span></div>
        <div className="sehr-leise">oder klicken und ein Bild auswählen. <kbd>Win</kbd> + <kbd>Shift</kbd> + <kbd>S</kbd> macht einen Screenshot.</div>
      </div>
      <input ref={eingabe} type="file" accept={TYPEN.join(',')} multiple hidden onClick={(e) => e.stopPropagation()}
        onChange={(e) => { nehmen(e.target.files); e.target.value = '' }} />
    </div>
  )
}

export function Lightbox({ src, zu }) {
  useEffect(() => {
    const taste = (e) => { if (e.key === 'Escape') { e.stopImmediatePropagation(); e.preventDefault(); zu() } }     // nur das Bild schliessen, nicht das Fenster darunter
    window.addEventListener('keydown', taste, true)
    return () => window.removeEventListener('keydown', taste, true)
  }, [zu])
  return createPortal(
    <div className="lightbox" onClick={zu} role="dialog" aria-label="Bild gross">
      <img src={src} alt="Screenshot gross" /><Knopf icon={X} onClick={zu} autoFocus>Schliessen</Knopf>
    </div>, document.body)
}

// Alle Screenshots einer Aufgabe: ansehen, neue einfügen, löschen
export function Screenshots({ id, geaendert }) {
  const [namen, setNamen] = useState(null)
  const [gross, setGross] = useState(null)
  const [laeuft, los] = useAktion()
  const fragen = useFrage()
  useEffect(() => { get(`/aufgaben/${id}/bilder`).then(setNamen).catch(() => setNamen([])) }, [id])
  const hinzufuegen = async (bilder) => {
    const r = await los(() => hochladen(`/aufgaben/${id}/bilder`, { dateien: bilder }), bilder.length === 1 ? 'Screenshot angehängt' : `${bilder.length} Screenshots angehängt`)
    if (r) { setNamen(r); geaendert?.() }
  }
  return (
    <div>
      <Einfuegen onBilder={hinzufuegen} />
      {laeuft && <Laedt text="Wird gespeichert …" />}
      {namen?.length > 0 && (
        <div className="galerie">
          {namen.map((n) => (
            <div key={n} className="galerie-bild">
              <button type="button" onClick={() => setGross(n)} title="Gross ansehen"><img src={bildUrl(id, n)} alt="Screenshot" /></button>
              <Knopf className="klein weg" icon={Trash2} title="Screenshot löschen"
                onClick={async () => {
                  if (!await fragen({ titel: 'Screenshot löschen?', text: 'Das Bild wird von diesem Laptop entfernt.', ja: 'Löschen', gefahr: true })) return
                  if (await los(() => del(`/aufgaben/${id}/bilder/${encodeURIComponent(n)}`), 'Screenshot gelöscht')) { setNamen((x) => x.filter((y) => y !== n)); geaendert?.() }
                }} />
            </div>
          ))}
        </div>
      )}
      {gross && <Lightbox src={bildUrl(id, gross)} zu={() => setGross(null)} />}
    </div>
  )
}

// Bilder sammeln, bevor es die Aufgabe gibt («Neue Aufgabe», «MPT einlesen»)
export function BilderSammeln({ bilder, setBilder, text = 'Screenshot dazu (freiwillig)', gross }) {
  const [urls, setUrls] = useState([])
  useEffect(() => {
    const u = bilder.map((b) => URL.createObjectURL(b))
    setUrls(u)
    return () => u.forEach((x) => URL.revokeObjectURL(x))
  }, [bilder])
  return (
    <div>
      <Einfuegen onBilder={(b) => setBilder((x) => [...x, ...b])} text={text} gross={gross && !bilder.length} />
      {bilder.length > 0 && (
        <div className="galerie">
          {urls.map((u, i) => (
            <div key={u} className="galerie-bild">
              <button type="button" style={{ cursor: 'default' }} tabIndex={-1}><img src={u} alt="Screenshot" /></button>
              <Knopf className="klein weg" icon={X} title="Bild entfernen" onClick={() => setBilder((x) => x.filter((_, j) => j !== i))} />
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
