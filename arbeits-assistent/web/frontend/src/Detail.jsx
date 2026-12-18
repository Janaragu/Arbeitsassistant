// Detailfenster für eine Mail oder Aufgabe (Start und «Was steht an»):
// worum geht es, was ist zu tun (abhaken), «In Outlook öffnen», «Im Mail-Assistenten zeigen»
import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Clock, ExternalLink, ListChecks, Sparkles, Tag, User } from 'lucide-react'
import { get, post } from './api'
import { Badge, Fenster, Knopf, Laedt, datumText, useAktion } from './ui'

export function istOutlookMail(id) {
  return !!id && !String(id).startsWith('datei:')
}

export function fristText(frist) {
  if (!frist) return ''
  const f = new Date(`${frist}T00:00:00`)
  const heute = new Date(); heute.setHours(0, 0, 0, 0)
  const t = f.toLocaleDateString('de-CH', { day: '2-digit', month: '2-digit' })
  return f < heute ? `überfällig seit ${t}` : `Frist ${t}`
}

export default function Detail({ daten, zu, geaendert, outlook }) {
  const nav = useNavigate()
  const [aufgaben, setAufgaben] = useState(null)
  const [laeuft, los] = useAktion()
  const mailId = daten.mail_id

  useEffect(() => {
    if (mailId) get(`/aufgaben/der_mail?mail_id=${encodeURIComponent(mailId)}`).then(setAufgaben).catch(() => setAufgaben([]))
    else setAufgaben([daten])
  }, [mailId, daten])

  const offen = (aufgaben || []).filter((a) => !a.erledigt)
  const abhaken = async (a) => {
    const ok = await los(() => post(`/aufgaben/${a.id}/erledigt`, {}), 'Erledigt – gut gemacht!')
    if (ok) {
      setAufgaben((l) => l.map((x) => (x.id === a.id ? { ...x, erledigt: 1 } : x)))
      geaendert?.()
    }
  }

  return (
    <Fenster titel={daten.betreff || daten.text || '(ohne Betreff)'} zu={zu}>
      <div className="badges" style={{ marginTop: 12 }}>
        {daten.absender && <Badge icon={User}>{daten.absender}</Badge>}
        {daten.datum && <Badge icon={Clock}>{datumText(daten.datum)}</Badge>}
        {daten.kategorie && <Badge icon={Tag}>{daten.kategorie}</Badge>}
        {daten.pm && <Badge farbe="akzent" icon={User}>{daten.pm}</Badge>}
      </div>
      <div className="abstand" />
      <div className="fett">{offen.length ? 'Was ist zu tun?' : aufgaben ? 'Keine offenen Aufgaben mehr ✓' : ''}</div>
      {offen.length > 0 && <div className="sehr-leise">Haken setzen = erledigt</div>}
      {!aufgaben && <Laedt />}
      <div className="spalte" style={{ gap: 8, marginTop: 10 }}>
        {offen.map((a) => (
          <label key={a.id} className="zeile" style={{ gap: 12, cursor: 'pointer', alignItems: 'flex-start', flexWrap: 'nowrap' }}>
            <input type="checkbox" onChange={() => abhaken(a)} disabled={laeuft}
              style={{ width: 20, height: 20, accentColor: 'var(--akzent)', marginTop: 3, flex: 'none' }} />
            <span>{a.text}{a.frist && <span style={{ color: fristText(a.frist).startsWith('über') ? 'var(--rot)' : 'var(--text2)' }}> · {fristText(a.frist)}</span>}</span>
          </label>
        ))}
      </div>
      <div className="abstand" />
      <div className="raster raster-2">
        {mailId ? (
          <>
            {outlook && istOutlookMail(mailId) ? (
              <Knopf art="haupt" icon={ExternalLink} laeuft={laeuft}
                onClick={() => los(() => post('/outlook/oeffnen', { mail_id: mailId, store_id: daten.store_id, betreff: daten.betreff, datum: daten.datum }), 'In Outlook geöffnet.')}>
                In Outlook öffnen
              </Knopf>
            ) : <span />}
            <Knopf icon={Sparkles} title="Mit Verlauf, Anhängen und Antwort-Vorschlägen"
              onClick={() => { zu(); nav(`/mails?fokus=${encodeURIComponent(mailId)}`) }}>
              Im Mail-Assistenten zeigen
            </Knopf>
          </>
        ) : (
          <Knopf icon={ListChecks} onClick={() => { zu(); nav('/aufgaben') }}>Zu «Was steht an»</Knopf>
        )}
      </div>
    </Fenster>
  )
}
