// Zustand der KI oben rechts: ein Licht, zwei Worte, und beim Klick der Grund mit dem passenden Knopf.
// Solange das Tool offen ist, meldet diese Anzeige dem Server regelmässig, dass jemand da ist – dann bleibt die KI wach.
import { memo, useCallback, useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Moon, Settings, Sun } from 'lucide-react'
import { get, post } from './api'
import { Knopf, useAktion } from './ui'
import Aufklapp from './Aufklapp'
import { zahlText } from './texte'

const LICHT = { wach: 'gruen', arbeitet: 'gruen denkt', wacht_auf: 'gelb denkt', schlaeft: 'blau', aus: 'grau', fehlt: 'grau', modell: 'gelb', speicher: 'gelb' }
const TAKT = { wacht_auf: 2500, arbeitet: 5000 }

export function useKi() {
  const [lage, setLage] = useState(null)
  const neu = useCallback(async () => { try { setLage(await get('/ki/stand')) } catch (e) { /* die Verbindungs-Anzeige meldet es */ } }, [])
  const stand = lage?.stand
  useEffect(() => {
    if (!document.hidden) neu()
    const t = setInterval(() => { if (!document.hidden) neu() }, TAKT[stand] || 20000), da = () => { if (!document.hidden) neu() }
    document.addEventListener('visibilitychange', da); window.addEventListener('ki-neu', neu)
    return () => { clearInterval(t); document.removeEventListener('visibilitychange', da); window.removeEventListener('ki-neu', neu) }
  }, [neu, stand])
  return [lage, setLage]
}

export const KiLicht = ({ stand }) => <span className={`lampe ${LICHT[stand] || 'grau'}`} aria-hidden="true" />

// Knopf zum Wecken oder Schlafenlegen (auch in den Einstellungen)
export function KiKnopf({ lage, setLage, ...rest }) {
  const [laeuft, los] = useAktion()
  if (!lage.kann) return null
  const wecken = lage.kann === 'wecken'
  return <Knopf icon={wecken ? Sun : Moon} laeuft={laeuft} {...rest} onClick={async () => { const r = await los(() => post(`/ki/${lage.kann}`)); if (r) { setLage(r); window.dispatchEvent(new Event('ki-neu')) } }}>{wecken ? 'KI wecken' : 'Schlafen legen'}</Knopf>
}

export default memo(function KiStand() {
  const [lage, setLage] = useKi()
  const [offen, setOffen] = useState(false)
  const knopf = useRef(null)
  const navigate = useNavigate()
  if (!lage) return null
  return (
    <>
      <button type="button" ref={knopf} className="oben-knopf kipille" aria-haspopup="dialog" aria-expanded={offen} title={lage.kurz} onClick={() => setOffen(!offen)}>
        <KiLicht stand={lage.stand} /><span className="txt">{lage.kurz}</span>
      </button>
      {offen && (
        <Aufklapp an={knopf} zu={() => setOffen(false)} breite={23} name="Zustand der KI">
          <div className="ki-fenster">
            <h2><KiLicht stand={lage.stand} />{lage.kurz}</h2>
            <p>{lage.text}</p>
            <p className="sehr-leise">{lage.modell ? `Modell ${lage.modell}, läuft auf diesem Laptop.` : 'Alles bleibt auf diesem Laptop.'}{lage.frei_gb != null ? ` Freier Speicher: ${zahlText(Math.round(lage.frei_gb * 10) / 10)} GB.` : ''}</p>
            <div className="zeile">
              <KiKnopf lage={lage} setLage={setLage} art={lage.kann === 'wecken' ? 'haupt' : undefined} />
              <Knopf art="leise" icon={Settings} onClick={() => { setOffen(false); navigate('/einstellungen?bereich=ki') }}>Einstellen</Knopf>
            </div>
          </div>
        </Aufklapp>
      )}
    </>
  )
})
