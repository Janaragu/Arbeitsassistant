// Abhaken und Nachfassen – klein gehalten, weil auch die Startseite sie braucht (alles Weitere zu einer Aufgabe: AufgabeDetail.jsx)
import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { BellOff, Check, ExternalLink, Sparkles } from 'lucide-react'
import { post } from './api'
import { MailTitel } from './teile'
import { Fenster, Hinweis, Knopf, useAktion, useMeldung } from './ui'
import { istOutlookMail, kuerzen, kurzDatum, tageBis } from './texte'

export const geaendertMelden = () => window.dispatchEvent(new Event('aufgaben-geaendert'))

// Kreis zum Abhaken – mit «Rückgängig» in der Meldung
export function AbhakKreis({ a, fertig, setWeg }) {
  const [an, setAn] = useState(false)
  const [laeuft, los] = useAktion()
  const melden = useMeldung()
  const klick = async () => {
    setAn(true); setWeg?.(true)
    if (!await los(() => post(`/aufgaben/${a.id}/erledigt`, {}))) { setAn(false); setWeg?.(false); fertig(); return }
    melden(`Erledigt: ${kuerzen(a.text)}`, 'ok', { text: 'Rückgängig',
      los: async () => { await los(() => post(`/aufgaben/${a.id}/wiederherstellen`)); fertig(); geaendertMelden() } })
    setTimeout(() => { fertig(); geaendertMelden() }, 420)                    // kurz zeigen, was passiert ist
  }
  return (
    <button type="button" className={`kreis-knopf ${an ? 'an' : ''}`} onClick={klick} disabled={laeuft || an} title="Erledigt? Klicken zum Abhaken" aria-label={`Erledigt: ${a.text}`}>
      <i><Check size={17} strokeWidth={3.2} aria-hidden="true" /></i>
    </button>
  )
}

// Mail, bei der jemand anderes am Zug ist («Wartet auf Antwort»)
export function WartenFenster({ m, d, zu, geaendert }) {
  const nav = useNavigate()
  const [laeuft, los] = useAktion()
  const tage = Math.max(0, -tageBis(m.datum))
  const beenden = async () => {
    const wieder = { text: 'Rückgängig', los: async () => { await los(() => post('/warten_beenden', { mail_id: m.id, beenden: false })); geaendert() } }
    if (await los(() => post('/warten_beenden', { mail_id: m.id }), 'Diese Mail wird nicht mehr verfolgt', wieder)) { geaendert(); zu() }
  }
  return (
    <Fenster titel={<span><MailTitel a={m} /></span>} unter={`Betreff: ${m.betreff || '(ohne Betreff)'}`} zu={zu}
      fuss={<>
        <Knopf className="links" icon={BellOff} laeuft={laeuft} onClick={beenden}>Nicht mehr verfolgen</Knopf>
        <Knopf art="haupt" icon={Sparkles} onClick={() => { zu(); nav(`/mails?fokus=${encodeURIComponent(m.id)}`) }}>Nachfassen</Knopf>
      </>}>
      <div className="stapel">
        <Hinweis art="info">Du wartest seit <b>{tage} Tagen</b> auf eine Antwort (letzte Mail vom {kurzDatum(m.datum)}). Mit «Nachfassen» schlägt dir der Assistent eine Erinnerung vor.</Hinweis>
        {d.outlook && istOutlookMail(m.id) && (
          <div><Knopf icon={ExternalLink} laeuft={laeuft} onClick={() => los(() => post('/outlook/oeffnen', { mail_id: m.id, store_id: m.store_id, betreff: m.betreff, datum: m.datum }), 'In Outlook geöffnet')}>In Outlook öffnen</Knopf></div>
        )}
      </div>
    </Fenster>
  )
}
