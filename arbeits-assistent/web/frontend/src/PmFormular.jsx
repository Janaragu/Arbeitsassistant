// PMs erfassen: Name und Kurzformen (für die automatische Zuordnung)
import { useState } from 'react'
import { Plus, Save, Trash2 } from 'lucide-react'
import { post } from './api'
import { Knopf, useAktion } from './ui'
import { geaendertMelden } from './Aufgabe'

export default function PmFormular({ bisher, gespeichert }) {
  const [liste, setListe] = useState(() => {
    const l = bisher.map((p) => ({ name: p.name, kurz: (p.kurz || []).join(', ') }))
    while (l.length < Math.max(3, bisher.length)) l.push({ name: '', kurz: '' })
    return l
  })
  const [laeuft, los] = useAktion()
  const setze = (i, x) => setListe(liste.map((y, j) => (j === i ? { ...y, ...x } : y)))
  return (
    <form className="stapel" style={{ gap: '.75rem' }} onSubmit={async (e) => {
      e.preventDefault()
      if (await los(() => post('/pms', liste.map((p) => ({ name: p.name, kurz: p.kurz.split(',') }))), 'PMs gespeichert')) { gespeichert(); geaendertMelden() }
    }}>
      <p className="leise" style={{ margin: 0 }}>Kurzformen sind Kürzel oder Mailnamen, unter denen der PM auch vorkommt (z.B. «BMU, b.muster»). Mehrere mit Komma trennen.</p>
      {liste.map((p, i) => (
        <div key={i} className="pm-zeile">
          <input className="feld" placeholder="Vorname Nachname" aria-label={`PM ${i + 1}: Name`} value={p.name} onChange={(e) => setze(i, { name: e.target.value })} />
          <input className="feld" placeholder="Kurzformen (freiwillig)" aria-label={`PM ${i + 1}: Kurzformen`} value={p.kurz} onChange={(e) => setze(i, { kurz: e.target.value })} />
          <Knopf art="leise" icon={Trash2} title={`${p.name || 'Zeile'} entfernen`} onClick={() => setListe(liste.filter((_, j) => j !== i))} />
        </div>
      ))}
      <div className="zeile">
        <Knopf icon={Plus} onClick={() => setListe([...liste, { name: '', kurz: '' }])}>Weiterer PM</Knopf>
        <Knopf art="haupt" icon={Save} type="submit" laeuft={laeuft} disabled={!liste.some((p) => p.name.trim())}>PMs speichern</Knopf>
      </div>
    </form>
  )
}
