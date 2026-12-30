// Zeichen des Assistenten im Gespräch (eine kleine Wasserkugel, in anderen Designs das Zeichen des Designs) und Dateien als Kärtchen
import { FileWarning, X } from 'lucide-react'
import { useProfil } from './profil'

export function KiZeichen({ denkt = false, anteil = 0.4, gross = false }) {
  const { einstellungen: { aussehen: { stil } } } = useProfil()
  return <span className={`ki-zeichen ${stil === 'fluessig' ? 'kugelchen' : ''} ${denkt ? 'denkt' : ''} ${gross ? 'gross' : ''}`} style={{ '--pegel': `${Math.round(18 + 74 * Math.min(1, anteil))}%` }} aria-hidden="true"><i /></span>
}

const ARTEN = [[/^pdf$/, 'PDF', '#B4233D'], [/^(xlsx|xlsm|xls)$/, 'XLS', '#116530'], [/^csv$/, 'CSV', '#0F6A62'], [/^(pptx|potx|ppt)$/, 'PPT', '#B23C0C'], [/^(docx?|rtf)$/, 'DOC', '#1D4ED8'],
  [/^(png|jpe?g|gif|webp|bmp)$/, 'Bild', '#5B21B6'], [/^(eml|msg)$/, 'Mail', '#1D4ED8'], [/^zip$/, 'ZIP', '#8F4700'], [/^(txt|md|html?)$/, 'Text', '#3D485A']]
export function dateiArt(name) {
  const e = (name || '').split('.').pop().toLowerCase()
  const a = ARTEN.find(([m]) => m.test(e))
  return a ? [a[1], a[2]] : ['Datei', '#3D485A']
}

// Datei als Kärtchen: Art in Farbe, Name; dazu was sie enthält, Fehler oder dass sie noch gelesen wird
export function DateiChip({ name, art, umfang, fehler, laeuft, weg, onClick, title }) {
  const [kurz, farbe] = dateiArt(name)
  const Als = onClick ? 'button' : 'span'
  return (
    <span className={`chip ${fehler ? 'fehler' : ''} ${laeuft ? 'laeuft' : ''}`}>
      <Als className="chip-inhalt" {...(onClick ? { type: 'button', onClick } : {})} title={title || (fehler ? undefined : name)}>
        <em style={{ '--f': farbe }}>{laeuft ? <span className="dreher" /> : fehler ? <FileWarning size={18} aria-hidden="true" /> : kurz}</em>
        <span className="chip-text"><span className="chip-name">{name}</span>{fehler ? <small>{fehler}</small> : (art && art !== 'Dokument' || umfang) && <small>{[art, umfang].filter(Boolean).join(', ')}</small>}</span>
      </Als>
      {weg && <button type="button" className="chip-weg" onClick={weg} aria-label={`${name} entfernen`} title="Entfernen"><X size={17} /></button>}
    </span>
  )
}
