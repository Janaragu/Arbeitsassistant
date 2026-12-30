// Person oben rechts: wechseln, Aussehen, Hell/Dunkel, Kästchen und Startseite einrichten, weitere Person
import { memo, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Check, LayoutGrid, Moon, Palette, Search, Sun, UserPlus } from 'lucide-react'
import { post } from './api'
import { useThema } from './anzeige'
import Aufklapp from './Aufklapp'
import { Person, profilWechseln, useProfil } from './profil'
import { Feld, Fenster, Knopf, useAktion, useMeldung } from './ui'
import { welle } from './wasser'

function NeuePerson({ zu }) {
  const { rollen = {} } = useProfil()
  const [name, setName] = useState('')
  const [rolle, setRolle] = useState('pma')
  const [laeuft, los] = useAktion()
  const melden = useMeldung()
  const anlegen = async (e) => {
    e.preventDefault()
    const r = await los(() => post('/profile', { name, rolle }))
    if (r) { await profilWechseln(r.id); zu(); melden(`Hallo ${name.trim().split(' ')[0]}! Richte dir jetzt alles so ein, wie du es magst.`); window.dispatchEvent(new Event('aussehen-oeffnen')) }
  }
  return (
    <Fenster titel="Neue Person" icon={UserPlus} schmal zu={zu} unter="Bekommt ein eigenes Aussehen, ein eigenes Kästchen und eine eigene Startseite."
      fuss={<><Knopf onClick={zu}>Abbrechen</Knopf><Knopf art="haupt" type="submit" form="neue-person" laeuft={laeuft} disabled={!name.trim()}>Anlegen</Knopf></>}>
      <form id="neue-person" className="spalte" onSubmit={anlegen}>
        <Feld titel="Name"><input className="feld" data-fokus value={name} onChange={(e) => setName(e.target.value)} autoComplete="off" /></Feld>
        <Feld titel="Aufgabe"><select className="feld" value={rolle} onChange={(e) => setRolle(e.target.value)}>{Object.entries(rollen).map(([k, t]) => <option key={k} value={k}>{t}</option>)}</select></Feld>
        <p className="hilfe" style={{ margin: 0 }}>Ein Profil ist keine Anmeldung: Aufgaben, Mails und Preislisten sehen alle, die diesen Laptop benutzen.</p>
      </form>
    </Fenster>
  )
}

export default memo(function PersonMenue({ aussehen, suchen }) {
  const p = useProfil()
  const { thema, setzen } = useThema()
  const [offen, setOffen] = useState(false)
  const [neu, setNeu] = useState(false)
  const knopf = useRef(null)
  const navigate = useNavigate()
  const name = p.name && p.name !== 'Mein Profil' ? p.name : 'Dein Profil'
  const los = (f) => (e) => { setOffen(false); f(e) }
  const mitte = () => { const r = knopf.current.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2] }
  return (
    <>
      <button type="button" ref={knopf} className="ich" onClick={() => setOffen(!offen)} aria-haspopup="menu" aria-expanded={offen} title={`${name}: Aussehen und Startseite einrichten`} aria-label={`Profil von ${name}`}>
        <Person p={{ name, akzent: p.einstellungen.aussehen.akzent }} />
      </button>
      {offen && (
        <Aufklapp an={knopf} zu={() => setOffen(false)} breite={20.5} name="Profil" menue>
          {p.profile.length > 1 && <><h3>Wer arbeitet gerade?</h3>
            {p.profile.map((x) => (
              <button key={x.id} type="button" role="menuitemradio" aria-checked={x.id === p.id} onClick={los(() => { if (x.id !== p.id) { profilWechseln(x.id); welle(...mitte(), 1.6) } })}>
                <Person p={x} /><span>{x.name}<small>{p.rollen?.[x.rolle]}</small></span>{x.id === p.id && <Check size={18} aria-hidden="true" />}</button>
            ))}<hr /></>}
          <button type="button" role="menuitem" onClick={los(aussehen)}><Palette size={20} aria-hidden="true" /><span>Aussehen<small>Design, Farbe, Schrift</small></span></button>
          <button type="button" role="menuitem" onClick={los((e) => setzen({ thema: thema === 'hell' ? 'dunkel' : 'hell' }, e))}>{thema === 'hell' ? <Moon size={20} aria-hidden="true" /> : <Sun size={20} aria-hidden="true" />}<span>{thema === 'hell' ? 'Auf Dunkel wechseln' : 'Auf Hell wechseln'}</span></button>
          <button type="button" role="menuitem" onClick={los(() => navigate('/einstellungen?bereich=menue'))}><LayoutGrid size={20} aria-hidden="true" /><span>Kästchen und Startseite<small>Reihenfolge, was angezeigt wird</small></span></button>
          <button type="button" role="menuitem" onClick={los(suchen)}><Search size={20} aria-hidden="true" /><span>Suchen</span><kbd>Strg K</kbd></button>
          <hr />
          <button type="button" role="menuitem" onClick={los(() => setNeu(true))}><UserPlus size={20} aria-hidden="true" /><span>Weitere Person<small>mit eigenen Einstellungen</small></span></button>
        </Aufklapp>
      )}
      {neu && <NeuePerson zu={() => setNeu(false)} />}
    </>
  )
})
