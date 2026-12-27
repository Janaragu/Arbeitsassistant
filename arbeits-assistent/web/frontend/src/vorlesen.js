// Vorlesen mit einer deutschen Stimme, die auf diesem Laptop installiert ist.
// Wichtig: Online-Stimmen (z.B. «Natural» in Edge) schicken den Text ins Internet – die werden nie benutzt.
import { useCallback, useEffect, useState } from 'react'

const stimme = () => {
  const alle = (window.speechSynthesis?.getVoices?.() || []).filter((v) => v.localService && !/online/i.test(v.name) && /^de/i.test(v.lang))
  return alle.find((v) => /ch/i.test(v.lang)) || alle.find((v) => /katja|hedda/i.test(v.name)) || alle[0] || null
}

export function useVorlesen() {
  const [da, setDa] = useState(() => !!stimme())
  const [spricht, setSpricht] = useState(false)
  useEffect(() => {
    const s = window.speechSynthesis
    if (!s) return undefined
    const neu = () => setDa(!!stimme())
    neu()
    s.addEventListener?.('voiceschanged', neu)
    return () => { s.removeEventListener?.('voiceschanged', neu); s.cancel() }
  }, [])
  const stop = useCallback(() => { window.speechSynthesis?.cancel(); setSpricht(false) }, [])
  const los = useCallback((saetze) => {
    const v = stimme()
    if (!v) return
    window.speechSynthesis.cancel()
    const teile = saetze.filter(Boolean)
    teile.forEach((t, i) => {
      const u = new SpeechSynthesisUtterance(t)
      u.voice = v; u.lang = v.lang; u.rate = 0.98
      if (i === teile.length - 1) u.onend = () => setSpricht(false)
      u.onerror = () => setSpricht(false)
      window.speechSynthesis.speak(u)
    })
    setSpricht(true)
  }, [])
  return { da, spricht, los, stop }
}
