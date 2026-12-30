// Tasten für das Design «Effizient»: 1 bis 9 haken ab, Buchstaben öffnen Seiten und Tools, die Leertaste geht ins Feld, Esc wieder heraus.
// Nie, während jemand schreibt oder ein Fenster offen ist. Abgehaktes lässt sich wie immer zurückholen («Rückgängig»).
import { useEffect } from 'react'
import { useNavigate } from 'react-router-dom'
import { ALLE_SEITEN } from './menue'

export function useTasten(an) {
  const navigate = useNavigate()
  useEffect(() => {
    if (!an) return undefined
    const taste = (e) => {
      if (e.ctrlKey || e.metaKey || e.altKey || e.defaultPrevented || e.repeat) return
      if (document.documentElement.classList.contains('fenster-offen') || document.querySelector('.kiste, .aufklapp')) return
      const ziel = e.target, feld = document.getElementById('eingabe')
      if (ziel === feld && e.key === 'Escape') { feld.blur(); return }
      if (ziel.closest?.('input, textarea, select, [contenteditable="true"], .seitenfenster')) return
      if (e.key === ' ') { if (feld && !ziel.closest?.('button, summary, [role="button"]')) { e.preventDefault(); feld.focus() } return }
      const ziffer = /^(?:Digit|Numpad)([1-9])$/.exec(e.code)?.[1]
      if (ziffer) { const k = document.querySelectorAll('.start-karten .kreis-knopf, .seitenliste .kreis-knopf')[ziffer - 1]; if (k) { e.preventDefault(); k.click() } return }
      const seite = e.key.length === 1 && ALLE_SEITEN.find((s) => s.taste === e.key.toUpperCase())
      if (seite) { e.preventDefault(); navigate(seite.pfad) }
    }
    window.addEventListener('keydown', taste)
    return () => window.removeEventListener('keydown', taste)
  }, [an, navigate])
}
