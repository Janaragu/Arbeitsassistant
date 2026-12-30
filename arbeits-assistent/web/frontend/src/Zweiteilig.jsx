// Gemeinsames der zweigeteilten Seiten («Was steht an», Trends): PM-Filter oben links, Pfeiltasten in der Liste
import { SlidersHorizontal, X } from 'lucide-react'
import { OHNE_PM, PmZeichen } from './teile'

export const ALLE = '__alle__', MEINE = '__meine__'
export const vorname = (name, alle = []) => { const v = name.split(' ')[0]; return alle.filter((x) => x.split(' ')[0] === v).length > 1 ? name : v }

/** aktiv: gesetzte Filter [[Name, wegnehmen()]] · filter: Knopf für das Filterfenster {ref, offen, onClick} */
export function PmFilter({ pms, farben, eigene, ohne, pm, setPm, filter, aktiv }) {
  const chips = [...(eigene ? [[MEINE, 'Deine']] : []), [ALLE, 'Alle'], ...pms.map((p) => [p, vorname(p, pms), <PmZeichen key="z" name={p} farbe={farben[p]} />]), ...(ohne ? [[OHNE_PM, OHNE_PM, <PmZeichen key="z" />]] : [])]
  return (
    <div className="pms" role="group" aria-label="Filtern">
      {chips.map(([k, name, zeichen]) => <button key={k} type="button" className={`pmw ${zeichen ? '' : 'ohne-zeichen'} ${pm === k ? 'an' : ''}`} aria-pressed={pm === k} onClick={() => setPm(k)}>{zeichen}{name}</button>)}
      <button type="button" ref={filter.ref} className="pmw ohne-zeichen filter-knopf" aria-haspopup="dialog" aria-expanded={filter.offen} onClick={filter.onClick}><SlidersHorizontal size={18} aria-hidden="true" />Filter</button>
      {aktiv.map(([name, weg]) => <button key={name} type="button" className="pmw ohne-zeichen an weg" title="Diesen Filter entfernen" onClick={weg}>{name}<X size={16} aria-hidden="true" /></button>)}
    </div>
  )
}

// Pfeiltasten: nächster Eintrag, ohne die Maus. waehlen(Schlüssel aus data-k)
export const pfeilTasten = (ref, waehlen) => (e) => {
  const s = { ArrowDown: 1, ArrowUp: -1 }[e.key]
  if (!s || !e.target.classList.contains('lz-text')) return
  const l = [...ref.current.querySelectorAll('.lz-text')], ziel = l[l.indexOf(e.target) + s]
  if (!ziel) return
  e.preventDefault(); ziel.focus({ preventScroll: true }); ziel.scrollIntoView({ block: 'nearest' })
  waehlen(ziel.closest('[data-k]').dataset.k)
}

export const mitZahl = (name, zahl) => <>{name} <span className="n">{zahl}</span></>
