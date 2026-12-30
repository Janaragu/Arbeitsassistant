// Das Bild deines Tages neben der Begrüssung: Jede erledigte Aufgabe verändert es. Jedes Design hat sein eigenes.
import { Suspense, lazy } from 'react'
import Kugel from './Kugel'
import { useProfil } from './profil'

const Figur = lazy(() => import('./figuren'))

/** gesamt: heute dringend oder schon erledigt · fertig: davon erledigt · denkt: Der Assistent arbeitet gerade */
export default function Tagesbild(props) {
  const { einstellungen: { aussehen: { stil } } } = useProfil()
  if (stil === 'fluessig') return <Kugel {...props} />
  return <Suspense fallback={<span className="figur" />}><Figur stil={stil} {...props} /></Suspense>
}
