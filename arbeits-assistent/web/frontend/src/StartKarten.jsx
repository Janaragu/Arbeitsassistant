// Die Karten auf der Startseite. Welche und in welcher Reihenfolge, stellt jede Person in den Einstellungen ein.
import { Suspense, lazy, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { ArrowRight, CalendarDays, Clock, ListChecks, Mail, TrendingUp } from 'lucide-react'
import { useThema } from './anzeige'
import { AbhakKreis, WartenFenster } from './Aufgabe'
import Bildchen from './Bildchen'
import { useNachruecken } from './fluss'
import { useProfil } from './profil'
import { AufgabeTitel, MailTitel, PmZeichen, istMail } from './teile'
import { absenderName, fristWort, kurzDatum, n, tageBis } from './texte'

export const KARTEN = {
  aufgaben: ['Was steht an', 'überfällig und heute fällig'], trends: ['Trends', 'Neues für deine PMs'], woche: ['Die nächsten Tage', 'was bis in 5 Arbeitstagen fällig wird'],
  mails: ['Weitere Mails', 'wo du noch etwas tun musst'], warten: ['Wartet auf Antwort', 'andere sind dran'],
}
const ROT = ['Überfällig', 'Heute']
const Wochenplan = lazy(() => import('./helden').then((m) => ({ default: m.Wochenplan })))

function StartKarte({ icon: Icon, farbe, titel, link, mehr, children }) {
  return (
    <section className="karte start-karte" aria-label={titel}>
      <h2><Icon size={22} style={{ color: farbe }} aria-hidden="true" />{titel}</h2>
      {children}
      {mehr && <Link to={link} className="mehr">{mehr}<ArrowRight size={19} aria-hidden="true" /></Link>}
    </section>
  )
}

function Zeile({ a, d, neu, unter }) {
  const [weg, setWeg] = useState(false)
  const navigate = useNavigate()
  return (
    <div className={`lz ${weg ? 'weg' : ''}`} data-k={a.id} data-g={a.gruppe}>
      <AbhakKreis a={a} fertig={neu} setWeg={setWeg} />
      <button type="button" className="lz-text" onClick={() => navigate(`/aufgaben?auf=${a.id}`)}>
        <b><AufgabeTitel a={a} icon={false} /></b>
        <small className={ROT.includes(a.gruppe) ? 'rot' : ''}>{fristWort(a.frist)}{unter}</small>
      </button>
      <PmZeichen name={a.pm} farbe={d.pm_farben[a.pm]} />
    </div>
  )
}

const BAUEN = {
  aufgaben: ({ d, neu, farbe }) => {
    const heute = d.heute_faellig, da = new Set(heute.map((a) => a.id)), bald = d.woche.flatMap((t) => t.eintraege).filter((a) => !da.has(a.id))
    const liste = [...heute, ...bald].slice(0, 3)
    return (
      <StartKarte icon={ListChecks} farbe={farbe('aufgaben')} titel="Was steht an" link="/aufgaben" mehr={d.offen ? (d.offen === 1 ? 'Ansehen' : `Alle ${d.offen} ansehen`) : 'Aufgabe notieren'}>
        {liste.map((a) => <Zeile key={a.id} a={a} d={d} neu={neu} />)}
        {!liste.length && <p className="nichts">{d.offen ? 'Diese Woche ist nichts fällig.' : 'Nichts offen. Schön!'}</p>}
      </StartKarte>
    )
  },
  trends: ({ d, farbe }) => (
    <StartKarte icon={TrendingUp} farbe={farbe('trends')} titel="Trends" link="/trends" mehr={d.trends.an ? 'Alle Trends ansehen' : 'Trends einschalten'}>
      {d.trends.eintraege.map((x) => (
        <Link key={x.id} to={`/trends?auf=${x.id}`} className="lz lz-link"><Bildchen x={x} /><span className="lz-text"><b>{x.titel}</b><small>Passt zu {x.pm.split(' ')[0]}, {x.thema}</small></span></Link>
      ))}
      {!d.trends.eintraege.length && <p className="nichts">{d.trends.an ? 'Zurzeit nichts Neues für deine PMs.' : 'Einmal am Tag liest das Tool Fachseiten und zeigt dir Neuheiten, die zu deinen PMs passen. Gesendet wird dabei nichts.'}</p>}
    </StartKarte>
  ),
  woche: ({ d }) => (
    <StartKarte icon={CalendarDays} farbe="var(--akzent-text)" titel="Die nächsten Tage" link="/aufgaben" mehr="Alles ansehen">
      <ul className="agenda">
        {d.woche.map((t) => (
          <li key={t.datum} className={t.heute ? 'heute' : ''}>
            <h3>{t.heute ? 'Heute' : tageBis(t.datum) === 1 ? 'Morgen' : kurzDatum(t.datum, { lang: true }).split(' ')[0]}<small>{kurzDatum(t.datum, { tag: false })}</small></h3>
            <div>
              {t.eintraege.slice(0, 3).map((a) => (
                <Link key={a.id} to={`/aufgaben?auf=${a.id}`} className="agenda-punkt" title={a.text}><PmZeichen name={a.pm} farbe={d.pm_farben[a.pm]} /><span>{istMail(a) ? (a.stichworte || []).join(', ') || `Mail von ${absenderName(a.absender)}` : a.details?.name || a.text}{a.anzahl > 1 && <span className="leise"> ({a.anzahl})</span>}</span></Link>
              ))}
              {t.eintraege.length > 3 && <span className="sehr-leise">und {t.eintraege.length - 3} weitere</span>}
              {!t.eintraege.length && <span className="sehr-leise">nichts fällig</span>}
            </div>
          </li>
        ))}
      </ul>
    </StartKarte>
  ),
  mails: ({ d, neu }) => {
    const da = new Set(d.heute_faellig.map((a) => a.mail_id).filter(Boolean)), mails = d.mails_dran.filter((a) => !da.has(a.mail_id))
    return (
      <StartKarte icon={Mail} farbe="var(--blau)" titel="Weitere Mails" link="/mails" mehr="Zu den Mails">
        {mails.slice(0, 3).map((a) => <Zeile key={a.id} a={a} d={d} neu={neu} />)}
        {!mails.length && <p className="nichts">Keine weiteren Mails offen.</p>}
      </StartKarte>
    )
  },
  warten: ({ d, warten }) => (
    <StartKarte icon={Clock} farbe="var(--gelb)" titel="Wartet auf Antwort" link="/mails?zeigen=andere" mehr={d.warten.length > 3 ? `Alle ${d.warten.length} ansehen` : d.warten.length ? 'Zu den Mails' : null}>
      {d.warten.slice(0, 3).map((m) => <div key={m.id} className="lz"><button type="button" className="lz-text" onClick={() => warten(m)}><b><MailTitel a={m} icon={false} /></b><small>seit {n(Math.max(0, -tageBis(m.datum)), 'Tag', 'Tagen')}</small></button></div>)}
      {!d.warten.length && <p className="nichts">Niemand lässt dich warten.</p>}
    </StartKarte>
  ),
}

export default function StartKarten({ d, neu }) {
  const { farbe } = useThema()
  const { einstellungen: { start, aussehen: { stil } } } = useProfil()
  const [warten, setWarten] = useState(null)
  const ref = useRef(null)
  useNachruecken(ref)
  if (!d) return null
  const alle = start.karten.filter((k) => BAUEN[k]), plan = stil === 'produktiv' && alle.some((k) => k === 'aufgaben' || k === 'woche')      // «Produktiv» zeigt beides als Woche pro PM
  const folge = plan ? alle.filter((k) => k !== 'aufgaben' && k !== 'woche') : alle
  return (
    <>
      {plan && <Suspense fallback={null}><Wochenplan d={d} /></Suspense>}
      <div className={`start-karten ${folge.length === 1 ? 'eine' : ''}`} ref={ref}>{folge.map((k) => { const Karte = BAUEN[k]; return <Karte key={k} d={d} neu={neu} farbe={farbe} warten={setWarten} /> })}</div>
      {warten && <WartenFenster m={warten} d={d} zu={() => setWarten(null)} geaendert={neu} />}
    </>
  )
}
