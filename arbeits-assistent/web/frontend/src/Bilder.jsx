// Screenshots an Aufgaben: einfügen (Strg+V), hineinziehen oder auswählen; ansehen und löschen
import { useEffect, useRef, useState } from 'react'
import { ImagePlus, Trash2, X } from 'lucide-react'
import { del, get, hochladen } from './api'
import { Fenster, Knopf, Laedt, useAktion } from './ui'

const TYPEN = ['image/png', 'image/jpeg', 'image/gif', 'image/webp']
export const bildUrl = (id, name) => `/api/aufgaben/${id}/bilder/${encodeURIComponent(name)}`

function bilderAus(liste) {
  return [...liste].filter((f) => TYPEN.includes(f.type)).map((f, i) => (f.name && f.name !== 'image.png' ? f
    : new File([f], `screenshot-${Date.now()}-${i}.${f.type.split('/')[1].replace('jpeg', 'jpg')}`, { type: f.type })))
}

// Fläche zum Einfügen: Strg+V funktioniert, solange die Fläche sichtbar ist (z.B. im offenen Fenster)
export function Einfuegen({ onBilder, text = 'Screenshot einfügen' }) {
  const [drueber, setDrueber] = useState(false)
  const eingabe = useRef(null)
  useEffect(() => {
    const einfuegen = (e) => {
      const bilder = bilderAus([...(e.clipboardData?.items || [])].filter((i) => i.kind === 'file').map((i) => i.getAsFile()).filter(Boolean))
      if (bilder.length) { e.preventDefault(); onBilder(bilder) }
    }
    window.addEventListener('paste', einfuegen)
    return () => window.removeEventListener('paste', einfuegen)
  }, [onBilder])
  return (
    <div className={`einfuegen ${drueber ? 'drueber' : ''}`} tabIndex={0} role="button"
      onClick={() => eingabe.current?.click()}
      onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') eingabe.current?.click() }}
      onDragOver={(e) => { e.preventDefault(); setDrueber(true) }} onDragLeave={() => setDrueber(false)}
      onDrop={(e) => { e.preventDefault(); setDrueber(false); const b = bilderAus(e.dataTransfer.files); if (b.length) onBilder(b) }}>
      <span className="ic"><ImagePlus size={22} /></span>
      <div>
        <div className="fett">{text}: <kbd>Strg</kbd> + <kbd>V</kbd></div>
        <div className="sehr-leise">oder Bild hierher ziehen bzw. klicken · Tipp: <kbd>Win</kbd> + <kbd>Shift</kbd> + <kbd>S</kbd> macht einen Screenshot</div>
      </div>
      <input ref={eingabe} type="file" accept={TYPEN.join(',')} multiple hidden
        onChange={(e) => { const b = bilderAus(e.target.files); if (b.length) onBilder(b); e.target.value = '' }} />
    </div>
  )
}

export function Lightbox({ src, zu }) {
  useEffect(() => {
    const taste = (e) => { if (e.key === 'Escape') zu() }
    window.addEventListener('keydown', taste)
    return () => window.removeEventListener('keydown', taste)
  }, [zu])
  return <div className="lightbox" onClick={zu} role="dialog" aria-label="Bild gross"><img src={src} alt="Screenshot" /></div>
}

// Vorschau auf der Aufgaben-Karte
export function BilderLeiste({ a, oeffnen }) {
  if (!a.bilder?.length) return null
  const zeigen = a.bilder.slice(0, 3)
  return (
    <div className="bilder-leiste">
      {zeigen.map((n, i) => (
        <button key={n} type="button" className="bild-mini" onClick={() => oeffnen()} title="Screenshots ansehen">
          <img src={bildUrl(a.id, n)} alt="Screenshot" loading="lazy" />
          {i === 2 && a.bilder.length > 3 && <span className="mehr">+{a.bilder.length - 3}</span>}
        </button>
      ))}
    </div>
  )
}

// Fenster: alle Screenshots einer Aufgabe, neue einfügen, löschen
export function Screenshots({ a, zu, geaendert }) {
  const [namen, setNamen] = useState(a.bilder || null)
  const [gross, setGross] = useState(null)
  const [laeuft, los] = useAktion()
  useEffect(() => { get(`/aufgaben/${a.id}/bilder`).then(setNamen) }, [a.id])
  const hinzufuegen = async (bilder) => {
    const r = await los(() => hochladen(`/aufgaben/${a.id}/bilder`, { dateien: bilder }), bilder.length === 1 ? 'Screenshot angehängt' : `${bilder.length} Screenshots angehängt`)
    if (r) { setNamen(r); geaendert() }
  }
  return (
    <Fenster titel="Screenshots" zu={zu}>
      <div className="leise" style={{ marginTop: 6 }}>{a.text}</div>
      <div style={{ marginTop: 16 }}><Einfuegen onBilder={hinzufuegen} /></div>
      {laeuft && <Laedt text="Wird gespeichert …" />}
      {namen === null ? <Laedt /> : !namen.length ? <div className="sehr-leise" style={{ marginTop: 14 }}>Noch keine Screenshots.</div> : (
        <div className="galerie">
          {namen.map((n) => (
            <div key={n} className="galerie-bild">
              <img src={bildUrl(a.id, n)} alt="Screenshot" onClick={() => setGross(n)} />
              <Knopf className="klein rund weg" icon={Trash2} title="Screenshot löschen" aria-label="Screenshot löschen"
                onClick={async () => { if (await los(() => del(`/aufgaben/${a.id}/bilder/${encodeURIComponent(n)}`))) { setNamen((x) => x.filter((y) => y !== n)); geaendert() } }} />
            </div>
          ))}
        </div>
      )}
      <div className="sehr-leise" style={{ marginTop: 14 }}>Die Bilder bleiben nur auf diesem Laptop (Ordner daten/bilder).</div>
      {gross && <Lightbox src={bildUrl(a.id, gross)} zu={() => setGross(null)} />}
    </Fenster>
  )
}

// Für «Neue Aufgabe»: Bilder sammeln, bevor es die Aufgabe gibt
export function BilderSammeln({ bilder, setBilder, text = 'Screenshot dazu (optional)' }) {
  const [urls, setUrls] = useState([])
  useEffect(() => {
    const u = bilder.map((b) => URL.createObjectURL(b))
    setUrls(u)
    return () => u.forEach((x) => URL.revokeObjectURL(x))
  }, [bilder])
  return (
    <div>
      <Einfuegen onBilder={(b) => setBilder((x) => [...x, ...b])} text={text} />
      {bilder.length > 0 && (
        <div className="bilder-leiste">
          {urls.map((u, i) => (
            <div key={u} className="bild-mini" style={{ cursor: 'default' }}>
              <img src={u} alt="Screenshot" />
              <button type="button" className="knopf klein rund" style={{ position: 'absolute', right: 2, top: 2, minHeight: 22, width: 22 }}
                onClick={() => setBilder((x) => x.filter((_, j) => j !== i))} aria-label="Entfernen"><X size={12} /></button>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
