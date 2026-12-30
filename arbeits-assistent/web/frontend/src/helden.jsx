// Eigene Startbilder: «Einfach» zeigt eine Aufgabe mit einem grossen Knopf, «Produktiv» ein Pult mit Stoppuhr und die Woche pro PM.
import { useEffect, useState, useSyncExternalStore } from 'react'
import { useNavigate } from 'react-router-dom'
import { Check, Pause, Play } from 'lucide-react'
import { post } from './api'
import { geaendertMelden } from './Aufgabe'
import { PmZeichen, istMail } from './teile'
import { absenderName, fristWort, kuerzen, kurzDatum, tageBis } from './texte'
import { Knopf, useMeldung } from './ui'

const vorname = (pm) => (pm || '').split(' ')[0]
const aufgabeTitel = (a) => (istMail(a) ? (a.stichworte || []).join(', ') || `Mail von ${absenderName(a.absender)}` : a.details?.name || a.text)
const danach = (a) => [fristWort(a.frist), a.pm && `für ${vorname(a.pm)}`].filter(Boolean).join(', ')

// Die Reihenfolge von heute. «Später» stellt eine Aufgabe nur hier nach hinten, an der Frist ändert sich nichts.
function useReihe(d, neu) {
  const heute = d.heute_faellig, bald = d.woche.flatMap((t) => t.eintraege).filter((a) => !heute.some((h) => h.id === a.id))
  const alle = heute.length ? heute : bald
  const [hinten, setHinten] = useState([])
  const [weg, setWeg] = useState([])
  const melden = useMeldung()
  const reihe = alle.filter((a) => !weg.includes(a.id)).sort((a, b) => hinten.indexOf(a.id) - hinten.indexOf(b.id))
  const erledigen = async (a, dauer) => {
    setWeg((w) => [...w, a.id])
    try {
      await post(`/aufgaben/${a.id}/erledigt`, {})
      melden(`Erledigt${dauer || ''}: ${kuerzen(aufgabeTitel(a))}`, 'ok', { text: 'Rückgängig', los: async () => { await post(`/aufgaben/${a.id}/wiederherstellen`); setWeg((w) => w.filter((x) => x !== a.id)); neu(); geaendertMelden() } })
      geaendertMelden()
    } catch (e) { setWeg((w) => w.filter((x) => x !== a.id)); melden(e.message, 'fehler') }
  }
  return { reihe, istHeute: heute.length > 0, erledigen, spaeter: (a) => setHinten((h) => [...h.filter((x) => x !== a.id), a.id]), gesamt: heute.length + d.erledigt_heute, fertig: d.erledigt_heute + heute.filter((a) => weg.includes(a.id)).length }
}

// ---------------------------------------------------------------------------
//  Einfach: eine Sache nach der anderen
// ---------------------------------------------------------------------------
const bogen = (i, n) => {                                 // Stück des Rings für Aufgabe i von n
  const r = 184, m = 195, luft = n > 1 ? Math.min(7, 60 / n) : 1.2, p = (w) => `${(m + r * Math.cos((w * Math.PI) / 180)).toFixed(2)} ${(m + r * Math.sin((w * Math.PI) / 180)).toFixed(2)}`
  const von = -90 + (i * 360) / n + luft, bis = -90 + ((i + 1) * 360) / n - luft
  return `M${p(von)}A${r} ${r} 0 ${bis - von > 180 ? 1 : 0} 1 ${p(bis)}`
}

function Eines({ d, neu, gruss }) {
  const { reihe, istHeute, erledigen, spaeter, gesamt, fertig } = useReihe(d, neu)
  const nav = useNavigate(), a = reihe[0], titel = a && aufgabeTitel(a)
  const stuecke = Math.min(12, Math.max(1, istHeute || fertig ? gesamt : 1)), voll = gesamt > 12 ? Math.floor((fertig / gesamt) * 12) : fertig
  const alles = !a || (!istHeute && fertig > 0)
  return (
    <section className="eines" aria-label="Dein Tag">
      <div className="eines-text" key={a?.id || 'fertig'}>
        <p className="davor">{gruss}. {a ? (istHeute ? (fertig ? 'Jetzt kommt:' : 'Fang damit an:') : fertig ? 'Für heute ist alles erledigt. Wenn du magst:' : 'Heute ist nichts dringend. Als Nächstes:') : ''}</p>
        <h1 className={(titel || '').length > 34 ? 'lang' : ''}>{a ? titel : fertig ? 'Alles erledigt. Schönen Tag!' : 'Nichts offen. Schön!'}</h1>
        {a ? <p className="danach">{istMail(a) ? `${kuerzen(a.text, 110).replace(/\.$/, '')}. ` : ''}{danach(a)}{istMail(a) && a.absender ? `, von ${absenderName(a.absender)}` : ''}.</p> : <p className="danach">Sobald etwas Neues kommt, steht es hier.</p>}
        <div className="knopfreihe">
          {a && <Knopf art="haupt" onClick={() => nav(`/aufgaben?auf=${a.id}`)}>Zeig es mir</Knopf>}
          {reihe.length > 1 && <Knopf onClick={() => spaeter(a)}>Lieber später</Knopf>}
          <Knopf art={a ? 'leise' : undefined} onClick={() => nav('/aufgaben')}>{d.offen > 1 ? `Alle ${d.offen} ansehen` : 'Was steht an'}</Knopf>
        </div>
      </div>
      <button type="button" className="riesig" disabled={!a} onClick={() => a && erledigen(a)} aria-label={a ? `${titel} ist fertig` : 'Alles erledigt'}>
        <svg className="ring" viewBox="0 0 390 390" aria-hidden="true">{Array.from({ length: stuecke }, (_, i) => <g key={i}><path d={bogen(i, stuecke)} style={{ stroke: 'color-mix(in srgb, var(--text) 20%, transparent)' }} /><path d={bogen(i, stuecke)} pathLength="100" strokeDasharray="100 200" style={{ stroke: 'var(--text)', strokeDashoffset: alles || i < voll ? 0 : 100, opacity: alles || i < voll ? 1 : 0 }} /></g>)}</svg>
        <span className="sockel" aria-hidden="true" /><span className="deckel" aria-hidden="true">{a ? 'Fertig' : <Check size={84} strokeWidth={3.4} />}</span>
      </button>
    </section>
  )
}

// ---------------------------------------------------------------------------
//  Produktiv: Fokus mit Stoppuhr, darunter die Woche
// ---------------------------------------------------------------------------
// Die Uhr läuft weiter, wenn du auf einer anderen Seite arbeitest (nur in diesem Browser-Tab, nichts wird gespeichert)
let uhr = { id: null, summe: 0, seit: 0 }
const hoerer = new Set()
const uhrSetzen = (x) => { uhr = { ...uhr, ...x }; hoerer.forEach((f) => f()) }
const useUhr = () => useSyncExternalStore((f) => { hoerer.add(f); return () => hoerer.delete(f) }, () => uhr)
const sekunden = (u) => Math.floor((u.summe + (u.seit ? Date.now() - u.seit : 0)) / 1000)
const uhrText = (s) => `${s >= 3600 ? `${Math.floor(s / 3600)}:` : ''}${String(Math.floor((s % 3600) / 60)).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`
const dauer = (s) => (s < 60 ? '' : ` in ${Math.round(s / 60)} ${Math.round(s / 60) === 1 ? 'Minute' : 'Minuten'}`)

function Pult({ d, neu, gruss, satz }) {
  const { reihe, istHeute, erledigen, spaeter, gesamt, fertig } = useReihe(d, neu)
  const nav = useNavigate(), stand = useUhr(), [, tick] = useState(0)
  const a = reihe[0], laeuft = !!stand.seit && stand.id === a?.id
  useEffect(() => { if (a && stand.id !== a.id) uhrSetzen({ id: a.id, summe: 0, seit: stand.seit ? Date.now() : 0 }) }, [a, stand.id, stand.seit])
  useEffect(() => { if (!laeuft) return undefined; const t = setInterval(() => tick((x) => x + 1), 500); return () => clearInterval(t) }, [laeuft])
  const s = a && stand.id === a.id ? sekunden(stand) : 0
  return (
    <section className="pult-platz" aria-label="Dein Fokus">
      <p className="fokus-gruss">{gruss}</p><h1 className="fokus-satz">{satz}</h1>
      <div className="pult" style={{ '--anteil': gesamt ? fertig / gesamt : 1 }}>
        <div>
          <p>{a ? `${laeuft ? 'Du bist dran' : s ? 'Pause' : istHeute ? 'Als Nächstes' : 'Wenn du magst'}, ${danach(a).replace(/^./, (x) => x.toLowerCase())}` : 'Für heute und die nächsten Tage'}</p>
          <h2>{a ? <button type="button" onClick={() => nav(`/aufgaben?auf=${a.id}`)}>{kuerzen(aufgabeTitel(a), 90)}</button> : 'Nichts mehr offen. Gut gemacht!'}</h2>
          {a && istMail(a) && <p className="pult-text">{kuerzen(a.text, 100)}</p>}
        </div>
        {a && (
          <div className="zeile">
            <span className="uhr" role="timer" aria-label="Stoppuhr">{uhrText(s)}</span>
            <button type="button" className="rund" onClick={() => uhrSetzen(laeuft ? { summe: stand.summe + Date.now() - stand.seit, seit: 0 } : { id: a.id, seit: Date.now() })} aria-label={laeuft ? 'Pause' : 'Uhr starten'} title={laeuft ? 'Pause' : 'Uhr starten'}>{laeuft ? <Pause size={26} fill="currentColor" strokeWidth={0} /> : <Play size={26} fill="currentColor" strokeWidth={0} style={{ marginLeft: 3 }} />}</button>
            <button type="button" className="weiter" onClick={() => erledigen(a, dauer(s))}>{reihe.length > 1 ? 'Fertig, weiter' : 'Fertig'}</button>
            {reihe.length > 1 && <button type="button" className="spaeter" onClick={() => spaeter(a)}>Später</button>}
          </div>
        )}
      </div>
    </section>
  )
}

const ZEIGEN = 3
/** Woche als Plan: Zeilen sind PMs, Spalten die nächsten fünf Arbeitstage. Überfälliges steht bei heute. */
export function Wochenplan({ d }) {
  const nav = useNavigate()
  const tage = d.woche.map((t) => t.datum), heute = d.woche.find((t) => t.heute)?.datum || tage[0]
  const eintraege = new Map()                              // Aufgabe -> Tag; jede kommt genau einmal vor
  for (const a of d.heute_faellig) eintraege.set(a.id, [a, heute])
  for (const t of d.woche) for (const a of t.eintraege) if (!eintraege.has(a.id)) eintraege.set(a.id, [a, t.datum])
  const zeilen = new Map()
  for (const [a, tag] of eintraege.values()) { const k = a.pm || ''; if (!zeilen.has(k)) zeilen.set(k, {}); (zeilen.get(k)[tag] ||= []).push(a) }
  const titel = [...eintraege.values()].map(([a]) => aufgabeTitel(a)), name = (a) => { const x = aufgabeTitel(a); return titel.indexOf(x) === titel.lastIndexOf(x) ? x : kuerzen(a.text, 60) }          // zwei Aufgaben aus derselben Mail: der Text sagt, welche
  const pms = [...zeilen.keys()].sort((a, b) => (a ? 0 : 1) - (b ? 0 : 1) || Object.values(zeilen.get(b)).flat().length - Object.values(zeilen.get(a)).flat().length)
  if (!pms.length) return <p className="nichts">In den nächsten Tagen ist nichts fällig.</p>
  return (
    <section className="wochenplan" aria-label="Deine Woche">
      <span className="ecke" />
      {d.woche.map((t) => <span key={t.datum} className={`tag ${t.datum === heute ? 'heute' : ''}`}>{t.heute ? 'Heute' : tageBis(t.datum) === 1 ? 'Morgen' : kurzDatum(t.datum)}</span>)}
      {pms.map((pm) => [
        <span key={`${pm}w`} className="wer" title={pm || 'Ohne PM'}><PmZeichen name={pm} farbe={d.pm_farben[pm]} /><span>{pm ? vorname(pm) : 'Ohne PM'}</span></span>,
        ...tage.map((t) => { const l = zeilen.get(pm)[t] || []; return (
          <div key={pm + t} className={`spur ${t === heute ? 'heute' : ''}`} style={{ '--pm': d.pm_farben[pm] }}>
            {l.slice(0, ZEIGEN).map((a) => <button key={a.id} type="button" className={`clip ${a.gruppe === 'Überfällig' ? 'spaet' : ''}`} title={`${a.text} (${fristWort(a.frist)})`} onClick={() => nav(`/aufgaben?auf=${a.id}`)}><span>{name(a)}</span></button>)}
            {l.length > ZEIGEN && <button type="button" className="still mehr-tag" onClick={() => nav('/aufgaben')}>und {l.length - ZEIGEN} mehr</button>}
          </div>) })])}
    </section>
  )
}

export default function EigenerHeld({ stil, ...rest }) { return stil === 'einfach' ? <Eines {...rest} /> : <Pult {...rest} /> }
