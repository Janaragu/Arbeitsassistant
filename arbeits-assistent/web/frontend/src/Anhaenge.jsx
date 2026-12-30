// Anhänge einer Mail: was darin steckt, ansehen, etwas dazu fragen – und die Knöpfe, mit denen der Chat gleich loslegt.
// Steht bei den Mails und bei «Was steht an». Gelesen werden die Anhänge auf diesem Laptop, gespeichert nur Name, Art und Umfang.
import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { BookOpen, Download, Eye, FileQuestion, MoreHorizontal, Paperclip, Sparkles } from 'lucide-react'
import { aufWarten, herunterladen, post } from './api'
import Aufklapp from './Aufklapp'
import { auftragGeben } from './gespraech'
import { Lichtbild } from './pdf'
import { Knopf, Laedt, Md, useAktion } from './ui'
import { dateiArt } from './Zeichen'

const MIT_BILD = /\.(pdf|png|jpe?g|gif|webp|bmp)$/i

function Karte({ mailId, a, wichtigZeigen }) {
  const [kurz, farbe] = dateiArt(a.name)
  const [bild, setBild] = useState(false)
  const [menue, setMenue] = useState(false)
  const [frage, setFrage] = useState(null)               // null: Feld ist zu
  const [antworten, setAntworten] = useState([])
  const [laeuft, los] = useAktion()
  const knopf = useRef(null)
  const id = { id: mailId, nr: a.nr }
  const fragen = async (e) => {
    e.preventDefault()
    const f = frage.trim()
    if (!f) return
    setFrage('')
    const nr = antworten.length
    setAntworten((l) => [...l, [f, '']])
    const zeigen = (t) => setAntworten((l) => l.map((x, i) => (i === nr ? [f, t] : x)))
    const r = await los(async () => aufWarten(await post('/mail/anhang/frage', { ...id, frage: f }), (x) => x.zwischen?.text && zeigen(x.zwischen.text)))
    zeigen(r ? r.antwort : 'Das hat nicht geklappt.')
  }
  return (
    <div className={`anhang-karte ${a.fehler ? 'fehler' : ''}`}>
      <em style={{ '--f': farbe }} aria-hidden="true">{kurz}</em>
      <div className="name">{a.name}<small>{a.fehler || [a.art !== 'Dokument' && a.art, a.umfang].filter(Boolean).join(', ')}</small></div>
      {!a.fehler && <button type="button" ref={knopf} className="still nur-icon" aria-haspopup="menu" aria-expanded={menue} aria-label={`${a.name}: ansehen, fragen, herunterladen`} title="Ansehen, fragen, herunterladen" onClick={() => setMenue(!menue)}><MoreHorizontal size={20} aria-hidden="true" /></button>}
      {a.zusammenfassung && <p className="kurz">{a.zusammenfassung}</p>}
      {wichtigZeigen && a.wichtig?.length > 0 && <ul>{a.wichtig.slice(0, 4).map((w) => <li key={w}>{w}</li>)}</ul>}
      {antworten.map(([f, t], i) => <div key={i} className="anhang-antwort"><b>{f}</b>{t ? <Md text={t} /> : <Laedt text="Ich lese nach …" />}</div>)}
      {frage !== null && <form className="anhang-frage" onSubmit={fragen}><input className="feld" value={frage} autoFocus onChange={(e) => setFrage(e.target.value)} aria-label={`Frage zu ${a.name}`} placeholder="Bis wann gilt das Angebot?" /><Knopf icon={Sparkles} type="submit" title="Fragen" laeuft={laeuft} disabled={!frage.trim()} /></form>}
      {menue && (
        <Aufklapp an={knopf} zu={() => setMenue(false)} breite={18} name={a.name} menue>
          {MIT_BILD.test(a.name) && <button type="button" role="menuitem" onClick={() => { setMenue(false); setBild(true) }}><Eye size={19} aria-hidden="true" /><span>Ansehen</span></button>}
          <button type="button" role="menuitem" onClick={() => { setMenue(false); setFrage('') }}><FileQuestion size={19} aria-hidden="true" /><span>Etwas dazu fragen</span></button>
          <button type="button" role="menuitem" onClick={() => { setMenue(false); los(() => herunterladen('/mail/anhang/laden', id, a.name), 'Gespeichert, im Ordner «Downloads»') }}><Download size={19} aria-hidden="true" /><span>Herunterladen</span></button>
          <button type="button" role="menuitem" onClick={() => { setMenue(false); los(() => post('/mail/anhang/wissen', id), 'Wird in «Dokumente fragen» aufgenommen') }}><BookOpen size={19} aria-hidden="true" /><span>In «Dokumente fragen» aufnehmen</span></button>
        </Aufklapp>
      )}
      {bild && <Lichtbild src={`/api/mail/anhang/bild?id=${encodeURIComponent(mailId)}&nr=${a.nr}&b=1500`} titel={a.name} zu={() => setBild(false)} />}
    </div>
  )
}

/** liste: Anhänge vom Server oder null (noch nicht gelesen) · hat: false = sicher keiner · neu(): neu laden */
export function Anhaenge({ mailId, liste, hat, neu, laeuft: imGang, wichtig = true }) {
  const [eigene, setEigene] = useState(null)
  const [laeuft, los] = useAktion()
  useEffect(() => setEigene(null), [mailId, liste])
  const l = eigene || liste
  const lesen = async () => { const r = await los(() => post('/mail/anhaenge', { id: mailId, lesen: true })); if (r !== undefined) { setEigene(r || []); neu?.() } }
  if (!l) {
    if (hat === false) return null
    return imGang ? <span className="sehr-leise anhang-warten"><span className="dreher" aria-hidden="true" /> Anhänge werden gelesen</span>
      : <div><Knopf className="klein" icon={Paperclip} laeuft={laeuft} onClick={lesen}>{hat ? 'Anhänge lesen' : 'Nach Anhängen schauen'}</Knopf></div>
  }
  if (!l.length) return eigene ? <span className="sehr-leise">Diese Mail hat keine Anhänge.</span> : null
  return <div className="anhang-karten">{l.map((a) => <Karte key={`${a.nr}${a.name}`} mailId={mailId} a={a} wichtigZeigen={wichtig} />)}</div>
}

// Knöpfe «Das kann ich dir abnehmen»: aktionen vom Server [{werkzeug, name, nrs (Anhänge) | werte}]. Der Chat öffnet sich und arbeitet los.
export function AktionsKnoepfe({ mailId, liste, aktionen, haupt = true, klein, children }) {
  const navigate = useNavigate()
  if (!aktionen?.length && !children) return null
  const los = (k) => auftragGeben(navigate, { name: k.name, werkzeug: k.werkzeug, werte: k.werte || {}, verweise: (k.nrs || []).map((nr) => ({ mail_id: mailId, nr })),
    dateien: (k.nrs || []).map((nr) => ({ name: liste?.find((a) => a.nr === nr)?.name || 'Anhang' })) })
  return (
    <div className="knopfreihe">
      {(aktionen || []).map((k, i) => <Knopf key={`${k.werkzeug}${i}`} className={klein ? 'klein' : ''} art={haupt && !i ? 'haupt' : undefined} onClick={() => los(k)}>{k.name}</Knopf>)}
      {children}
    </div>
  )
}
