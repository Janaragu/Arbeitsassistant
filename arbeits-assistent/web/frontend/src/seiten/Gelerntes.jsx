// Gelerntes: was sich das Tool aus deinen Korrekturen gemerkt hat (ansehen, löschen, zurücksetzen), Einstellungen
import { useState } from 'react'
import { Brain, FileSpreadsheet, Mail, PenLine, RotateCcw, Settings, Trash2 } from 'lucide-react'
import { get, post } from '../api'
import { Feld, Karte, Kennzahlen, Klapp, Knopf, Kopf, Laedt, Leer, Reiter, Schalter, useAktion, useDaten } from '../ui'
import { useThema } from '../Layout'

function Liste({ art, zeilen, spalten, leer, neu }) {
  const [gewaehlt, setGewaehlt] = useState([])
  const [laeuft, los] = useAktion()
  if (!zeilen.length) return <Leer>{leer}</Leer>
  const alle = gewaehlt.length === zeilen.length
  return (
    <div>
      <div className="tabelle-huelle">
        <table className="tabelle">
          <thead><tr>
            <th style={{ width: 40 }}><input type="checkbox" checked={alle} onChange={() => setGewaehlt(alle ? [] : zeilen.map((z) => z.id))} aria-label="Alle wählen" /></th>
            {spalten.map((s) => <th key={s}>{s}</th>)}
          </tr></thead>
          <tbody>
            {zeilen.map((z) => (
              <tr key={z.id} className={gewaehlt.includes(z.id) ? 'gewaehlt' : ''}>
                <td><input type="checkbox" checked={gewaehlt.includes(z.id)} onChange={() => setGewaehlt((g) => (g.includes(z.id) ? g.filter((x) => x !== z.id) : [...g, z.id]))} /></td>
                {spalten.map((s) => <td key={s}>{typeof z[s] === 'object' && z[s] !== null ? Object.entries(z[s]).filter(([, v]) => v).map(([k, v]) => `${k}: ${v}`).join(' · ') : String(z[s] ?? '')}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <Knopf art="gefahr" icon={Trash2} style={{ marginTop: 12 }} disabled={!gewaehlt.length} laeuft={laeuft}
        onClick={async () => { if (await los(() => post('/gelerntes/loeschen', { art, ids: gewaehlt }), `${gewaehlt.length} Eintrag/Einträge gelöscht`)) { setGewaehlt([]); neu() } }}>
        Ausgewählte löschen ({gewaehlt.length})
      </Knopf>
    </div>
  )
}

function Einstellung({ titel, hilfe, schluessel, wert }) {
  const [v, setV] = useState(wert || '')
  const [, los] = useAktion()
  return (
    <Feld titel={titel} hilfe={hilfe}>
      <input className="feld" value={v} onChange={(e) => setV(e.target.value)}
        onBlur={() => { if (v !== (wert || '')) los(() => post('/einstellung', { schluessel, wert: v }), 'Gespeichert') }} />
    </Feld>
  )
}

export default function Gelerntes() {
  const { farbe } = useThema()
  const [d, neu] = useDaten(() => get('/gelerntes'))
  const [reiter, setReiter] = useState('profile')
  const [sicher, setSicher] = useState(false)
  const [laeuft, los] = useAktion()
  if (!d) return <Laedt />
  const profilSpalten = d.profile.length ? Object.keys(d.profile[0]).filter((k) => k !== 'id') : []
  return (
    <div>
      <Kopf titel="Gelerntes" icon={Brain} farbe={farbe('gelerntes')} text="Was sich das Tool aus deinen Korrekturen gemerkt hat. Alles liegt nur auf diesem Laptop (daten/gelernt.sqlite)." />
      <Kennzahlen liste={[['Lieferanten-Profile', d.anzahl.profile, 'Spaltenzuordnungen pro Lieferant'], ['Mail-Beispiele', d.anzahl.mail, 'Geänderte Kategorien/Prioritäten und gelöschte Aufgaben'],
        ['Antwort-Beispiele', d.anzahl.antwort, 'Deine bearbeiteten Entwürfe (Stilvorlagen)']]} />
      <Karte>
        <Reiter aktiv={reiter} onChange={setReiter} reiter={[['profile', 'Lieferanten-Profile', FileSpreadsheet], ['mail', 'Mail-Einordnung', Mail], ['antwort', 'Antwort-Stil', PenLine], ['einstellungen', 'Einstellungen', Settings]]} />
        {reiter === 'profile' && <>
          <div className="sehr-leise" style={{ marginBottom: 12 }}>Wird beim nächsten PDF desselben Lieferanten automatisch angewendet (gleiche Spalten oder Lieferantenname im PDF).</div>
          <Liste art="profile" zeilen={d.profile} spalten={profilSpalten} neu={neu} leer="Noch keine Profile. Korrigiere eine Spaltenzuordnung und lade die Excel herunter (oder klicke «Zuordnung merken»)." />
        </>}
        {reiter === 'mail' && <>
          <div className="sehr-leise" style={{ marginBottom: 12 }}>Wird dem Mail-Assistenten als Beispiel mitgegeben. Es wird kein Mailtext gespeichert.</div>
          <Liste art="mail" zeilen={d.mail} spalten={['Art', 'Betreff', 'Absender', 'Änderung', 'Zeit']} neu={neu} leer="Noch keine Mail-Korrekturen (kommt mit dem Mail-Assistenten)." />
        </>}
        {reiter === 'antwort' && <>
          <div className="sehr-leise" style={{ marginBottom: 12 }}>Deine bearbeiteten Antwortentwürfe (gekürzt). Die neuesten dienen als Stilvorlage für neue Entwürfe.</div>
          <Liste art="antwort" zeilen={d.antwort} spalten={['Betreff', 'Kategorie', 'Deine Fassung', 'Zeit']} neu={neu} leer="Noch keine Antwort-Beispiele (kommt mit dem Mail-Assistenten)." />
        </>}
        {reiter === 'einstellungen' && (
          <div className="raster raster-2">
            <Einstellung titel="Eigene Firma" schluessel="eigene_firma" wert={d.eigene_firma} hilfe="Wird nie als Lieferant vorgeschlagen (z.B. wenn sie als Empfänger im Angebot steht)." />
            <Einstellung titel="Dein Name (für die Begrüssung auf der Startseite)" schluessel="name" wert={d.name} />
          </div>
        )}
      </Karte>
      <div className="abstand" />
      <Klapp titel="Alles zurücksetzen" icon={RotateCcw}>
        <div className="sehr-leise" style={{ marginBottom: 12 }}>Löscht alle Profile, Mail- und Antwort-Beispiele. Das kann nicht rückgängig gemacht werden.</div>
        <Schalter an={sicher} onChange={setSicher}>Ja, alles Gelernte löschen</Schalter>
        <div style={{ marginTop: 12 }}>
          <Knopf art="haupt" icon={Trash2} disabled={!sicher} laeuft={laeuft}
            onClick={async () => { if (await los(() => post('/gelerntes/zuruecksetzen'), 'Alles Gelernte wurde gelöscht')) { setSicher(false); neu() } }}>Alles zurücksetzen</Knopf>
        </div>
      </Klapp>
    </div>
  )
}
