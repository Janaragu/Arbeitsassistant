// Vorschlag für eine Antwort: Text anpassen, dann das Fenster in Outlook öffnen oder als Entwurf ablegen. Gesendet wird nie etwas.
// Steht bei den Mails und rechts im Chat.
import { useState } from 'react'
import { Copy, Forward, Reply, ReplyAll, Save } from 'lucide-react'
import { post } from './api'
import { Feld, Knopf, useAktion, useMeldung } from './ui'

const ART = { antworten: ['Antworten', Reply], allen_antworten: ['Allen antworten', ReplyAll], weiterleiten: ['Weiterleiten', Forward] }
export async function kopieren(text, melden) {
  try { await navigator.clipboard.writeText(text); melden('Kopiert') } catch (e) { melden('Das Kopieren hat nicht geklappt. Markier den Text und drück Strg + C.', 'fehler') }
}

/** m: {id, quelle} · v: {art, an, text} · fuellen: Das Textfeld nimmt die ganze Höhe */
export default function Entwurf({ m, v, name = 'Text', fuellen }) {
  const [text, setText] = useState(v.text)
  const [an, setAn] = useState(v.an || '')
  const [laeuft, los] = useAktion()
  const melden = useMeldung()
  const oeffnen = async (art) => {
    const r = await los(() => post('/mail/fenster', { id: m.id, text, art, an: art === 'weiterleiten' ? an : '', original: v.text }))
    if (r) melden(`In Outlook geöffnet. Bitte prüfen und dort selbst senden.${r.gelernt ? ' Deinen Stil habe ich mir gemerkt.' : ''}`)
  }
  const [wort, Icon] = ART[v.art] || ART.antworten
  return (
    <div className={`entwurf ${fuellen ? 'fuellen' : ''}`}>
      {v.art === 'weiterleiten' && m.quelle === 'outlook' && <Feld titel="Weiterleiten an"><input className="feld" value={an} onChange={(e) => setAn(e.target.value)} placeholder="Name oder Mail-Adresse" /></Feld>}
      <textarea className="feld" rows={fuellen ? 8 : Math.min(14, Math.max(6, text.split('\n').length + 1))} value={text} aria-label={name} onChange={(e) => setText(e.target.value)} />
      <div className="zeile">
        {m.quelle !== 'outlook' ? <Knopf art="haupt" icon={Copy} onClick={() => kopieren(text, melden)}>Text kopieren</Knopf> : <>
          <Knopf art="haupt" icon={Icon} laeuft={laeuft} onClick={() => oeffnen(v.art)}>In Outlook öffnen: {wort}</Knopf>
          {Object.entries(ART).filter(([k]) => k !== v.art && (k !== 'weiterleiten' || an)).map(([k, [w, I]]) => <Knopf key={k} icon={I} disabled={laeuft} onClick={() => oeffnen(k)}>{w}</Knopf>)}
          <Knopf art="leise" icon={Save} title="Still im Ordner «Entwürfe» ablegen, ohne Fenster" disabled={laeuft} onClick={() => los(() => post('/mail/entwurf', { id: m.id, text, original: v.text }), 'Entwurf in Outlook gespeichert (nicht gesendet)')}>Als Entwurf</Knopf>
          <Knopf art="leise" icon={Copy} title="Text kopieren" onClick={() => kopieren(text, melden)} />
        </>}
      </div>
    </div>
  )
}
