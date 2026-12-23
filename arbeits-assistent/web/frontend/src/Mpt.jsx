// MPT einlesen: Screenshot(s) der MPT-Liste oder kopierten Text -> Vorschau prüfen -> Aufgaben mit Erinnerung
import { useState } from 'react'
import { AlertTriangle, Bell, Check, CopyCheck, Megaphone, RotateCcw, ScanText, Sparkles } from 'lucide-react'
import { hochladen, post } from './api'
import { BilderSammeln } from './Bilder'
import { Auswahl, Badge, Fenster, Hinweis, Knopf, useAktion, useMeldung } from './ui'

const OHNE_PM = 'Ohne PM'
const WT = ['So', 'Mo', 'Di', 'Mi', 'Do', 'Fr', 'Sa']
const kurz = (iso, mitTag = false) => {
  if (!iso) return '–'
  const t = new Date(`${iso.slice(0, 10)}T00:00:00`)
  const d = t.toLocaleDateString('de-CH', { day: '2-digit', month: '2-digit', year: mitTag ? undefined : '2-digit' })
  return mitTag ? `${WT[t.getDay()]} ${d}` : d
}

function Zeile({ z, pms, aendern }) {
  const neuBerechnen = z.faellig !== z.faellig_gelesen
  return (
    <div className={`mpt-zeile ${z.uebernehmen ? '' : 'aus'}`}>
      <label className="mpt-haken" title={z.uebernehmen ? 'Wird übernommen' : 'Wird nicht übernommen'}>
        <input type="checkbox" checked={z.uebernehmen} onChange={(e) => aendern({ uebernehmen: e.target.checked })} />
      </label>
      <div className="mpt-eintrag">
        <div className="fett">{z.name || z.gefaess || 'MPT-Eintrag'}{z.budget && <span className="a-stichworte"> – {z.budget}</span>}</div>
        <div className="mpt-angaben" style={{ marginTop: 4 }}>
          {z.status && <span className="mpt-status">{z.status}</span>}
          {z.start && <span>Start {kurz(z.start, true)}</span>}
          {z.ende && <span>Ende {kurz(z.ende, true)}</span>}
          {(z.kanal || z.gefaess) && <span>{[z.kanal, z.gefaess !== z.name ? z.gefaess : null].filter(Boolean).join(' · ')}</span>}
        </div>
        <div className="badges" style={{ marginTop: 6 }}>
          {z.anzahl > 1 && <Badge icon={CopyCheck} title="Gleiche Zeilen im MPT – als eine Aufgabe zusammengefasst">{z.anzahl} Einträge</Badge>}
          {z.ergaenzt?.length > 0 && <Badge farbe="akzent" icon={Sparkles} title={z.ergaenzt.join('\n')}>ergänzt: {z.ergaenzt.map((e) => e.split(' → ')[1]).join(', ')}</Badge>}
          {z.in_produktion && <Badge farbe="gruen" icon={Check} title="Marketing produziert schon – für den PM nichts mehr zu tun">In Produktion{z.bekannt === 'offen' ? ' · Aufgabe wird erledigt' : ' · nichts zu tun'}</Badge>}
          {z.vorbei && !z.in_produktion && <Badge farbe="rot" icon={AlertTriangle}>Frist vorbei</Badge>}
          {z.bekannt === 'offen' && !z.in_produktion && <Badge icon={RotateCcw} title="Diese Aufgabe gibt es schon – sie wird aktualisiert">schon da · wird aktualisiert</Badge>}
          {z.bekannt === 'erledigt' && <Badge farbe="gruen" icon={Check}>schon erledigt</Badge>}
        </div>
      </div>
      <div className="mpt-feld">
        <span className="sehr-leise">Fällig</span>
        <input className="feld" type="date" value={z.faellig || ''} onChange={(e) => aendern({ faellig: e.target.value || null })} />
        <span className="sehr-leise" title="3 Arbeitstage vor der Frist (ohne Wochenenden und Feiertage)">
          <Bell size={12} style={{ verticalAlign: -1 }} /> {neuBerechnen ? 'Erinnerung wird neu berechnet' : `Erinnerung ${kurz(z.erinnern, true)}`}
        </span>
      </div>
      <div className="mpt-feld">
        <span className="sehr-leise">PM{z.pm_mpt ? ` · im MPT: ${z.pm_mpt}` : ''}</span>
        <Auswahl wert={z.pm || OHNE_PM} optionen={[...pms, OHNE_PM]} onChange={(pm) => aendern({ pm: pm === OHNE_PM ? null : pm })} />
      </div>
    </div>
  )
}

export default function MptEinlesen({ zu, fertig }) {
  const [bilder, setBilder] = useState([])
  const [text, setText] = useState('')
  const [erg, setErg] = useState(null)
  const [zeilen, setZeilen] = useState([])
  const [lesen, losLesen] = useAktion()
  const [speichern, losSpeichern] = useAktion()
  const melden = useMeldung()

  const auslesen = async () => {
    const r = await losLesen(() => hochladen('/mpt/lesen', { dateien: bilder, text }))
    if (r) {
      setErg(r)
      setZeilen(r.zeilen.map((z) => ({ ...z, faellig_gelesen: z.faellig })))
    }
  }
  const gewaehlt = zeilen.filter((z) => z.uebernehmen)
  const uebernehmen = async () => {
    const r = await losSpeichern(() => post('/mpt/uebernehmen', { zeilen: gewaehlt }))
    if (r) {
      const teile = [r.neu && `${r.neu} neu`, r.aktualisiert && `${r.aktualisiert} aktualisiert`, r.erledigt && `${r.erledigt} erledigt (in Produktion)`, r.uebersprungen && `${r.uebersprungen} übersprungen`].filter(Boolean)
      melden(`MPT übernommen: ${teile.join(', ') || 'nichts geändert'}`)
      fertig(); zu()
    }
  }

  return (
    <Fenster titel="MPT einlesen" zu={zu} breit>
      {!erg ? (
        <div className="spalte" style={{ marginTop: 14 }}>
          <div className="leise">Mach einen Screenshot der MPT-Liste – am besten mit der Kopfzeile (Status, Start Datum, … Fälligkeitsdatum …) – und füg ihn hier ein. Mehrere Screenshots gehen auch, z.B. Kopfzeile und Zeilen getrennt.</div>
          <BilderSammeln bilder={bilder} setBilder={setBilder} text="MPT-Screenshot einfügen" />
          <details className="mpt-text">
            <summary className="sehr-leise">Oder: Zeilen im MPT markieren, Strg + C und hier als Text einfügen (am genauesten)</summary>
            <textarea className="feld" rows={4} value={text} onChange={(e) => setText(e.target.value)} placeholder="Kopierte MPT-Zeilen hier einfügen …" />
          </details>
          <div className="sehr-leise">Der Screenshot wird nur auf diesem Laptop gelesen und nicht gespeichert.</div>
          <Knopf art="haupt" icon={ScanText} laeuft={lesen} disabled={!bilder.length && !text.trim()} onClick={auslesen}>Auslesen</Knopf>
        </div>
      ) : (
        <div className="spalte" style={{ marginTop: 10 }}>
          <div className="sehr-leise">
            Gelesen mit {erg.motor} · {erg.kopf ? 'Kopfzeile erkannt' : 'ohne Kopfzeile'} · {erg.gelesen} MPT-Zeilen → {zeilen.length} {zeilen.length === 1 ? 'Aufgabe' : 'Aufgaben'} (gleiche zusammengefasst) · Erinnerung jeweils 3 Arbeitstage vor der Frist
          </div>
          {erg.hinweise.map((h) => <Hinweis key={h} art="warnung">{h}</Hinweis>)}
          {zeilen.some((z) => z.in_produktion) && <Hinweis art="info">Einträge «In Produktion» sind schon beim Marketing – sie werden nicht als Aufgabe angelegt. Gibt es dazu noch eine offene Aufgabe, wird sie als erledigt markiert.</Hinweis>}
          {!erg.pms.length && zeilen.length > 0 && <Hinweis art="info">Tipp: Unter «PMs verwalten» deine PMs erfassen – dann werden die MPT-Einträge automatisch zugeordnet.</Hinweis>}
          <div className="mpt-liste">
            {zeilen.map((z, i) => (
              <Zeile key={z.ref} z={z} pms={erg.pms} aendern={(neu) => setZeilen((l) => l.map((x, j) => (j === i ? { ...x, ...neu } : x)))} />
            ))}
          </div>
          <div className="zeile-zwischen">
            <Knopf icon={RotateCcw} onClick={() => { setErg(null); setZeilen([]); setBilder([]); setText('') }}>Anderen Screenshot</Knopf>
            <Knopf art="haupt" icon={Megaphone} laeuft={speichern} disabled={!gewaehlt.length} onClick={uebernehmen}>
              {gewaehlt.length === 1 ? '1 Aufgabe übernehmen' : `${gewaehlt.length} Aufgaben übernehmen`}
            </Knopf>
          </div>
        </div>
      )}
    </Fenster>
  )
}
