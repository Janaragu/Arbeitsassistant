// Das Kästchen oben links: neun Punkte, ein Klick, und die Tools fliegen heraus – wie beim App-Starter von Microsoft
import { useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { MoreHorizontal, Search } from 'lucide-react'
import { kachelFarben } from './anzeige'
import { toolsFuer, vorladen } from './menue'
import { useProfil } from './profil'

const PUNKTE = [6, 15, 24].flatMap((y) => [6, 15, 24].map((x) => [x, y]))
export const Punkte = () => <svg viewBox="0 0 30 30" aria-hidden="true">{PUNKTE.map(([x, y]) => <circle key={`${x}${y}`} cx={x} cy={y} r="2.9" />)}</svg>

export function ToolZeichen({ tool, ...rest }) {
  const [f, h] = kachelFarben(tool.farbe)
  return <span className="tool-zeichen" style={{ '--f': f, '--h': h, ...rest.style }} aria-hidden="true"><tool.icon /></span>
}

export default function Kaestchen({ knopf, zu, suchen }) {
  const { einstellungen: { menue } } = useProfil()
  const { da, weitere } = toolsFuer(menue)
  const [mehr, setMehr] = useState(false)
  const navigate = useNavigate()
  const ref = useRef(null), ort = useLocation(), erster = useRef(ort.key)
  const tools = mehr ? [...da, ...weitere] : da
  useEffect(() => { if (ort.key !== erster.current) zu() }, [ort.key]) // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { ref.current?.querySelector('a')?.focus({ preventScroll: true }) }, [])
  const taste = (e) => {
    if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); zu(); knopf.current?.focus(); return }
    const tool = !e.ctrlKey && !e.metaKey && !e.altKey && toolsFuer(menue).alle.find((t) => t.taste === e.key.toUpperCase())
    if (tool) { e.preventDefault(); zu(); navigate(tool.pfad); return }
    const s = { ArrowRight: 1, ArrowLeft: -1, ArrowDown: 3, ArrowUp: -3 }[e.key]
    if (!s) return
    const l = [...ref.current.querySelectorAll('.kacheln a')], i = l.indexOf(document.activeElement)
    if (i < 0) return
    e.preventDefault(); l[Math.max(0, Math.min(l.length - 1, i + s))].focus()
  }
  return createPortal(
    <>
      <div className="kiste-schleier" onPointerDown={zu} />
      <nav className="kiste" ref={ref} aria-label="Deine Tools" onKeyDown={taste}>
        <div className="kacheln">
          {tools.map((t, i) => (
            <Link key={t.pfad} to={t.pfad} className={`kachel ${ort.pathname === t.pfad ? 'hier' : ''}`} aria-current={ort.pathname === t.pfad ? 'page' : undefined} onClick={zu} onPointerEnter={() => vorladen(t.pfad)} onFocus={() => vorladen(t.pfad)}>
              <ToolZeichen tool={t} style={{ '--s': i % 3, '--z': Math.floor(i / 3), '--i': i }} /><span>{t.kurz || t.name}</span><kbd className="taste" aria-hidden="true">{t.taste}</kbd>
            </Link>
          ))}
        </div>
        <div className="kiste-fuss">
          <button type="button" onClick={() => { zu(); suchen() }}><Search size={19} aria-hidden="true" /><span>Suchen</span><kbd>Strg K</kbd></button>
          {weitere.length > 0 && !mehr && <button type="button" onClick={() => setMehr(true)}><MoreHorizontal size={19} aria-hidden="true" /><span>Weitere ({weitere.length})</span></button>}
        </div>
      </nav>
    </>, document.body)
}
