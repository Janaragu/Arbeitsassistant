// Bausteine für Mails und Aufgaben, die auf mehreren Seiten gleich aussehen müssen
import {
  Bell, Box, ClipboardList, LayoutGrid, Mail, Megaphone, Monitor, Package, Pencil, ShoppingCart, Star, Tag, Undo2,
} from 'lucide-react'
import { Badge } from './ui'
import { absenderName, fristTeile, initialen, inTagen, kurzDatum } from './texte'

export const OHNE_PM = 'Ohne PM'
export const KACHEL_ICON = {
  'Mails beantworten': Mail, 'Artikel eröffnen': Package, 'Preise einlesen / ändern': Tag, WEP: Box, MPT: Megaphone,
  'Marketing / DayDeal': Star, Reklamation: Undo2, Bestellung: ShoppingCart, 'Präsentation': Monitor,
  'Aufträge': ClipboardList, Eigene: Pencil,
}
export const kachelIcon = (k) => KACHEL_ICON[k] || LayoutGrid
const KACHEL_KURZ = { 'Preise einlesen / ändern': 'Preise', 'Marketing / DayDeal': 'Marketing / DD' }
export const kachelName = (k) => KACHEL_KURZ[k] || k

// PM als Kreis mit Initialen in seiner Farbe (nicht nur ein farbiger Punkt – auch ohne Farbensehen erkennbar)
export function PmZeichen({ name, farbe, gross }) {
  return <span className={`pm-zeichen ${gross ? 'gross' : ''} ${name ? '' : 'ohne'}`} style={farbe ? { '--pm': farbe } : undefined} title={name ? `PM: ${name}` : 'Noch keinem PM zugeordnet'} aria-hidden="true">{name ? initialen(name) : '?'}</span>
}
export function PmName({ name, farbe }) {
  return <span className="pm-name"><PmZeichen name={name} farbe={farbe} />{name || OHNE_PM}</span>
}

// «Mail von Ben Muster – Preisliste Lumina · Lieferverzug»
export function MailTitel({ a, icon = true }) {
  return (
    <>
      {icon && <Mail size={16} className="titel-icon" aria-label="Mail" />}
      Mail von {absenderName(a.absender || a.auftraggeber)}
      {a.stichworte?.length > 0 && <span className="stichworte"> – {a.stichworte.join(' · ')}</span>}
    </>
  )
}
// MPT-Eintrag: «Name – Budget»
export function MptTitel({ m, icon = true }) {
  return (
    <>
      {icon && <Megaphone size={16} className="titel-icon" aria-label="MPT" />}
      {m.name || m.gefaess || 'MPT-Eintrag'}
      {m.budget && <span className="stichworte"> – {m.budget}</span>}
      {m.anzahl > 1 && <span className="stichworte"> ({m.anzahl} Einträge)</span>}
    </>
  )
}
export const istMail = (a) => !!(a.mail_id && a.betreff)
export const mptVon = (a) => (a.quelle === 'mpt' && a.details ? a.details : null)
export function AufgabeTitel({ a, icon }) {
  const m = mptVon(a)
  return istMail(a) ? <MailTitel a={a} icon={icon} /> : m ? <MptTitel m={m} icon={icon} /> : a.text
}

export function MptAngaben({ m }) {
  return (
    <span className="mpt-angaben">
      {m.status && <Badge farbe="akzent">{m.status}</Badge>}
      {m.start && <span>Start <b>{kurzDatum(m.start)}</b></span>}
      {m.ende && <span>Ende <b>{kurzDatum(m.ende)}</b></span>}
      {(m.kanal || m.gefaess) && <span>{[m.kanal, m.gefaess !== m.name ? m.gefaess : null].filter(Boolean).join(', ')}</span>}
    </span>
  )
}

export function Frist({ frist, mpt }) {
  const f = fristTeile(frist)
  return <span className={`frist ${f.art}`}><b>{mpt && !['Überfällig', 'Ohne Frist'].includes(f.haupt) ? `Fällig ${f.haupt}` : f.haupt}</b>{f.neben && <small>{f.neben}</small>}</span>
}

// MPT: Erinnerung 3 Arbeitstage vor der Frist – ab dem Tag hervorgehoben
export function Erinnerung({ datum }) {
  const jetzt = datum <= inTagen(0)
  return <Badge farbe={jetzt ? 'gelb' : ''} icon={Bell} title="Erinnerung 3 Arbeitstage vor der Frist – den PM ans Ausfüllen erinnern">{jetzt ? 'PM jetzt erinnern' : `Erinnerung ${kurzDatum(datum)}`}</Badge>
}
