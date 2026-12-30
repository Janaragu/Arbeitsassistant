// Kleines Fenster, das aus einem Knopf in der Kopfzeile herausklappt. Schliesst mit Esc, Klick daneben oder beim Seitenwechsel.
import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { useLocation } from 'react-router-dom'

export default function Aufklapp({ an, zu, breite = 20, seite = 'rechts', klasse = '', name, menue = false, children }) {
  const ref = useRef(null), ort = useLocation(), erster = useRef(ort.key)
  const [platz, setPlatz] = useState(null)
  const schliessen = useRef(zu); schliessen.current = zu
  useLayoutEffect(() => {
    const messen = () => {
      if (!an.current) return
      const r = an.current.getBoundingClientRect(), rem = parseFloat(getComputedStyle(document.documentElement).fontSize), fenster = document.documentElement.clientWidth
      const b = Math.min(breite * rem, fenster - 16), links = Math.max(8, Math.min(fenster - b - 8, seite === 'rechts' ? r.right - b : r.left))
      setPlatz({ top: r.bottom + 0.6 * rem, left: links, width: b, maxHeight: window.innerHeight - r.bottom - 1.2 * rem, transformOrigin: `${r.left + r.width / 2 - links}px -0.6rem` })
    }
    messen(); window.addEventListener('resize', messen)
    return () => window.removeEventListener('resize', messen)
  }, [an, breite, seite])
  useEffect(() => { if (ort.key !== erster.current) schliessen.current() }, [ort.key])
  useEffect(() => {
    if (!platz) return undefined
    const el = ref.current
    if (!el.contains(document.activeElement)) (el.querySelector(menue ? 'button, a' : '[data-fokus]') || el).focus({ preventScroll: true })
    return undefined
  }, [!!platz]) // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    const weg = (e) => { if (!ref.current?.contains(e.target) && !an.current?.contains(e.target)) schliessen.current() }
    const taste = (e) => {
      if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); schliessen.current(); an.current?.focus() }
      const s = menue && { ArrowDown: 1, ArrowUp: -1 }[e.key]
      if (s && ref.current?.contains(document.activeElement)) { e.preventDefault(); const l = [...ref.current.querySelectorAll('button, a')]; l[(l.indexOf(document.activeElement) + s + l.length) % l.length]?.focus() }
    }
    window.addEventListener('pointerdown', weg); window.addEventListener('keydown', taste, true)
    return () => { window.removeEventListener('pointerdown', weg); window.removeEventListener('keydown', taste, true) }
  }, [an, menue])
  return createPortal(
    <div ref={ref} className={`aufklapp ${klasse}`} style={platz || { visibility: 'hidden' }} role={menue ? 'menu' : 'dialog'} aria-label={name} tabIndex={-1}>{children}</div>, document.body)
}
