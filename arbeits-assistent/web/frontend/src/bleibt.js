// Werte, die beim Seitenwechsel bleiben (bis zum Neuladen des Browsers): wie useState, aber mit Namen und von überall setzbar
import { useCallback, useSyncExternalStore } from 'react'

const speicher = new Map()
const hoerer = new Map()

export function useBleibt(schluessel, start) {
  if (!speicher.has(schluessel)) speicher.set(schluessel, typeof start === 'function' ? start() : start)
  const wert = useSyncExternalStore(
    useCallback((fn) => {
      if (!hoerer.has(schluessel)) hoerer.set(schluessel, new Set())
      hoerer.get(schluessel).add(fn)
      return () => hoerer.get(schluessel).delete(fn)
    }, [schluessel]),
    () => speicher.get(schluessel))
  const setzen = useCallback((x) => {
    speicher.set(schluessel, typeof x === 'function' ? x(speicher.get(schluessel)) : x)
    hoerer.get(schluessel)?.forEach((fn) => fn())
  }, [schluessel])
  return [wert, setzen]
}

// Einen solchen Wert von einer anderen Seite aus setzen (z.B. «Damit Artikel eröffnen»)
export function bleibtSetzen(schluessel, wert) {
  speicher.set(schluessel, wert)
  hoerer.get(schluessel)?.forEach((fn) => fn())
}
