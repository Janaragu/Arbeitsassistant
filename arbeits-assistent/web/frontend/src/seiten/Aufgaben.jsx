// «Was steht an»: alle offenen Aufgaben (Mails, MPT, eigene) pro PM als Kacheln oder nach Frist.
import { useMemo, useState } from 'react'
import {
  Box, Calendar, Check, ClipboardList, Download, ExternalLink, FlaskConical, Flag, LayoutGrid, ListChecks, Mail,
  Megaphone, Monitor, MoreHorizontal, Network, Package, Pencil, Plus, Save, ShoppingCart, Star, Tag, Trash2, Undo2,
  User, Users, ArrowRight, ImagePlus, Bell,
} from 'lucide-react'
import { del, get, hochladen, linkHerunterladen, post } from '../api'
import {
  Ablage, Auswahl, Badge, Feld, Fenster, Hinweis, Karte, Kennzahlen, Klapp, Knopf, Kopf, Laedt, Leer, Pillen,
  Segmente, Tabelle, useAktion, useDaten, useMeldung,
} from '../ui'
import Detail, { istOutlookMail } from '../Detail'
import { BilderLeiste, BilderSammeln, Screenshots } from '../Bilder'
import { useThema } from '../Layout'
import MptEinlesen from '../Mpt'

const OHNE_PM = 'Ohne PM'
const KACHEL_ICON = {
  'Mails beantworten': Mail, 'Artikel eröffnen': Package, 'Preise einlesen / ändern': Tag, WEP: Box, MPT: Megaphone,
  'Marketing / DayDeal': Star, Reklamation: Undo2, Bestellung: ShoppingCart, 'Präsentation': Monitor,
  'Aufträge': ClipboardList, Eigene: Pencil,
}
const KACHEL_KURZ = { 'Preise einlesen / ändern': 'Preise', 'Marketing / DayDeal': 'Marketing / DD' }
const GRUPPE_FARBE = { 'Überfällig': 'rot', Heute: 'rot', Morgen: 'gelb', 'Diese Woche': 'gelb', 'Später': '', 'Ohne Frist': '' }
const FRIST_FARBE = { 'Überfällig': 'var(--rot)', Heute: 'var(--rot)', Morgen: 'var(--gelb)', 'Diese Woche': 'var(--gelb)', 'Später': 'var(--text3)', 'Ohne Frist': 'var(--text3)' }
const WT = ['So', 'Mo', 'Di', 'Mi', 'Do', 'Fr', 'Sa']
const QUELLE_ICON = { mail: Mail, mpt: Megaphone, manuell: Pencil }

function fristText(a) {
  if (!a.frist) return 'ohne Frist'
  const t = new Date(`${a.frist.slice(0, 10)}T00:00:00`)
  const kurz = t.toLocaleDateString('de-CH', { day: '2-digit', month: '2-digit' })
  if (a.gruppe === 'Heute' || a.gruppe === 'Morgen') return a.gruppe
  if (a.gruppe === 'Überfällig') return `Überfällig ${kurz}`
  return `${WT[t.getDay()]} ${kurz}`
}

function sortiert(liste, gruppen) {
  const prio = { hoch: 0, mittel: 1, niedrig: 2 }
  return [...liste].sort((a, b) => gruppen.indexOf(a.gruppe) - gruppen.indexOf(b.gruppe)
    || (a.frist || '9999').localeCompare(b.frist || '9999') || (prio[a.prio] ?? 1) - (prio[b.prio] ?? 1))
}

// ---------------------------------------------------------------------------
function PmFormular({ bisher, gespeichert }) {
  const [liste, setListe] = useState(() => {
    const l = bisher.map((p) => ({ name: p.name, kurz: (p.kurz || []).join(', ') }))
    while (l.length < Math.max(4, bisher.length + 1)) l.push({ name: '', kurz: '' })
    return l
  })
  const [laeuft, los] = useAktion()
  return (
    <div className="spalte">
      <div className="sehr-leise">Deine PMs, für die du arbeitest. Kurzformen/Mailnamen helfen bei der automatischen Zuordnung (z.B. «T. Muster, tmuster»).</div>
      {liste.map((p, i) => (
        <div key={i} className="raster" style={{ gridTemplateColumns: '2fr 3fr' }}>
          <input className="feld" placeholder={`PM ${i + 1}: Vorname Nachname`} value={p.name} onChange={(e) => setListe(liste.map((x, j) => (j === i ? { ...x, name: e.target.value } : x)))} />
          <input className="feld" placeholder="Kurzformen (optional, mit Komma getrennt)" value={p.kurz} onChange={(e) => setListe(liste.map((x, j) => (j === i ? { ...x, kurz: e.target.value } : x)))} />
        </div>
      ))}
      <div className="zeile">
        <Knopf className="klein" icon={Plus} onClick={() => setListe([...liste, { name: '', kurz: '' }])}>Weiterer PM</Knopf>
        <Knopf art="haupt" icon={Save} laeuft={laeuft} onClick={async () => {
          const r = await los(() => post('/pms', liste.map((p) => ({ name: p.name, kurz: p.kurz.split(',') }))), 'PMs gespeichert')
          if (r) gespeichert()
        }}>PMs speichern</Knopf>
      </div>
    </div>
  )
}

function NeueAufgabe({ d, zu, fertig }) {
  const [text, setText] = useState('')
  const [pm, setPm] = useState(d.pms[0]?.name || '')
  const [frist, setFrist] = useState('')
  const [kachel, setKachel] = useState('')
  const [bilder, setBilder] = useState([])
  const [laeuft, los] = useAktion()
  return (
    <Fenster titel="Neue Aufgabe" zu={zu}>
      <form className="spalte" style={{ marginTop: 14 }} onSubmit={async (e) => {
        e.preventDefault()
        const r = await los(async () => {
          const neu = await post('/aufgaben', { text, pm: pm === OHNE_PM ? null : pm, frist: frist || null, kachel: kachel || null })
          if (bilder.length && neu.id) await hochladen(`/aufgaben/${neu.id}/bilder`, { dateien: bilder })
          return neu
        }, bilder.length ? 'Aufgabe mit Screenshot hinzugefügt' : 'Aufgabe hinzugefügt')
        if (r) { fertig(); zu() }
      }}>
        <Feld titel="Aufgabe"><input className="feld" autoFocus value={text} onChange={(e) => setText(e.target.value)} placeholder="z.B. Muster an Kunde senden" /></Feld>
        <Feld titel="PM"><Auswahl wert={pm} optionen={[...d.pms.map((p) => p.name), OHNE_PM]} onChange={setPm} /></Feld>
        <Feld titel="Frist"><input className="feld" type="date" value={frist} onChange={(e) => setFrist(e.target.value)} /></Feld>
        <Feld titel="Kachel" hilfe="Automatisch: aus Stichworten im Text (z.B. «Preis», «WEP», «Präsentation»)">
          <Auswahl wert={kachel} leer="Automatisch" optionen={d.kacheln} onChange={setKachel} />
        </Feld>
        <BilderSammeln bilder={bilder} setBilder={setBilder} />
        <Knopf art="haupt" type="submit" icon={Plus} laeuft={laeuft} disabled={!text.trim()}>Hinzufügen</Knopf>
      </form>
    </Fenster>
  )
}

function Bearbeiten({ a, d, zu, fertig }) {
  const [laeuft, los] = useAktion()
  const melden = useMeldung()
  const kacheln = d.kacheln.includes(a.kachel) ? d.kacheln : [...d.kacheln, a.kachel]
  return (
    <Fenster titel="Aufgabe bearbeiten" zu={zu} schmal>
      <div className="leise" style={{ marginTop: 6 }}>{a.text}</div>
      <div className="spalte" style={{ marginTop: 16 }}>
        <Feld titel="PM"><Auswahl wert={a.pm || OHNE_PM} optionen={[...d.pms.map((p) => p.name), OHNE_PM]} onChange={async (pm) => {
          const r = await los(() => post(`/aufgaben/${a.id}/pm`, { pm: pm === OHNE_PM ? null : pm, lernen_von: a.quelle === 'mail' ? a.absender : null }))
          if (r) { if (a.quelle === 'mail' && a.absender && pm !== OHNE_PM) melden(`Gemerkt: Mails von ${a.absender} gehören zu ${pm}`); fertig(); zu() }
        }} /></Feld>
        <Feld titel="Kachel"><Auswahl wert={a.kachel} optionen={kacheln} onChange={async (k) => { const r = await los(() => post(`/aufgaben/${a.id}/kachel`, { kachel: k })); if (r) { fertig(); zu() } }} /></Feld>
        <Knopf art="gefahr" icon={Trash2} laeuft={laeuft} onClick={async () => { const r = await los(() => del(`/aufgaben/${a.id}`), 'Gelöscht'); if (r) { fertig(); zu() } }}>Löschen</Knopf>
      </div>
    </Fenster>
  )
}

// MPT: Erinnerung 3 Arbeitstage vor der Frist – ab dem Tag hervorgehoben
function Erinnerung({ a }) {
  const heute = new Date().toLocaleDateString('sv-SE')   // JJJJ-MM-TT in Ortszeit
  const t = new Date(`${a.erinnern}T00:00:00`)
  const kurz = `${WT[t.getDay()]} ${t.toLocaleDateString('de-CH', { day: '2-digit', month: '2-digit' })}`
  const jetzt = a.erinnern <= heute
  return <Badge farbe={jetzt ? 'gelb' : ''} icon={Bell} title="Erinnerung 3 Arbeitstage vor der Frist – PM ans Ausfüllen erinnern">{jetzt ? 'PM erinnern' : `Erinnerung ${kurz}`}</Badge>
}

function AufgabeKarte({ a, d, mitPm, fertig, zeigeDetail, bearbeiten, screenshots }) {
  const [laeuft, los] = useAktion()
  const melden = useMeldung()
  const ist_mail = a.quelle === 'mail' && istOutlookMail(a.mail_id)
  const QIcon = QUELLE_ICON[a.quelle] || Mail
  return (
    <Karte className="aufgabe">
      <div className="text">{a.text}</div>
      <div className="badges" style={{ marginTop: 8 }}>
        <Badge farbe={GRUPPE_FARBE[a.gruppe]} icon={Calendar}>{fristText(a)}</Badge>
        <Badge icon={QIcon}>{d.quellen[a.quelle] || 'Mail'}</Badge>
        {a.prio === 'hoch' && <Badge farbe="rot" icon={Flag}>hoch</Badge>}
        {mitPm && <Badge farbe={a.pm ? 'akzent' : 'gelb'} icon={User}>{a.pm || OHNE_PM}</Badge>}
        {a.erinnern && <Erinnerung a={a} />}
      </div>
      {a.mail_id && a.betreff ? (
        <button type="button" className="klickzeile" style={{ marginTop: 8 }} onClick={() => zeigeDetail(a)}>
          <Mail size={17} style={{ marginTop: 2, color: 'var(--akzent-text)', flex: 'none' }} />
          <span className="txt"><span className="titel">{a.betreff}</span><span className="unter">{a.auftraggeber || a.absender}</span></span>
          <ArrowRight className="pfeil" size={18} />
        </button>
      ) : (a.auftraggeber || a.absender) ? <div className="sehr-leise" style={{ marginTop: 6 }}>{a.auftraggeber || a.absender}</div> : null}
      <BilderLeiste a={a} oeffnen={() => screenshots(a)} />
      {!a.pm && (
        <div style={{ marginTop: 10 }}>
          <Auswahl wert="" leer="PM zuordnen …" optionen={d.pms.map((p) => p.name)} onChange={async (pm) => {
            if (!pm) return
            const r = await los(() => post(`/aufgaben/${a.id}/pm`, { pm, lernen_von: a.quelle === 'mail' ? a.absender : null }))
            if (r) { if (a.quelle === 'mail' && a.absender) melden(`Gemerkt: Mails von ${a.absender} gehören zu ${pm}`); fertig() }
          }} />
        </div>
      )}
      <div className="aufgabe-knoepfe">
        <Knopf className="klein rund" icon={Check} title="Erledigt" laeuft={laeuft}
          onClick={async () => { const r = await los(() => post(`/aufgaben/${a.id}/erledigt`, {}), 'Erledigt'); if (r) fertig() }} />
        {ist_mail && d.outlook && (
          <Knopf className="klein rund" icon={ExternalLink} title="Mail in Outlook öffnen"
            onClick={() => los(() => post('/outlook/oeffnen', { mail_id: a.mail_id, store_id: a.store_id, betreff: a.betreff, datum: a.datum }), 'In Outlook geöffnet')} />
        )}
        <Knopf className="klein rund" icon={ImagePlus} title="Screenshot anhängen (Strg+V)" onClick={() => screenshots(a)} />
        <Knopf className="klein rund" icon={MoreHorizontal} title="PM ändern, Kachel ändern, löschen" onClick={() => bearbeiten(a)} />
      </div>
    </Karte>
  )
}

function PmSpalte({ name, farbe, liste, kategorien, d, karteProps }) {
  const [offen, setOffen] = useState(null)
  const { thema } = useThema()
  const gruppen = {}
  liste.forEach((a) => { (gruppen[a.kachel] = gruppen[a.kachel] || []).push(a) })
  const dringlichkeit = (l) => Math.min(...l.map((a) => d.gruppen.indexOf(a.gruppe)))
  const reihenfolge = Object.keys(gruppen).sort((x, y) => dringlichkeit(gruppen[x]) - dringlichkeit(gruppen[y])
    || ((d.kacheln.indexOf(x) + 1 || 99) - (d.kacheln.indexOf(y) + 1 || 99)))
  const dringend = liste.filter((a) => a.gruppe === 'Überfällig' || a.gruppe === 'Heute').length
  const aktiv = offen && gruppen[offen] ? offen : null
  return (
    <div>
      <div className="pm-kopf">
        <div className="name"><span className="punkt" style={{ background: farbe }} />{name}</div>
        <div className="zahl">{liste.length} offen{dringend ? <span style={{ color: 'var(--rot)' }}> · {dringend} dringend</span> : ''}</div>
        {kategorien?.length > 0 && <div className="kat" title={kategorien.join(', ')}>{kategorien.slice(0, 3).join(' · ')}</div>}
      </div>
      {!liste.length && <div className="sehr-leise" style={{ marginTop: 10 }}>Nichts offen.</div>}
      <div className="kacheln">
        {reihenfolge.map((k) => {
          const l = sortiert(gruppen[k], d.gruppen)
          const Icon = KACHEL_ICON[k] || LayoutGrid
          const dr = l.some((a) => a.gruppe === 'Überfällig' || a.gruppe === 'Heute')
          return (
            <button key={k} type="button" className={`kachel ${k === aktiv ? 'offen' : ''}`}
              style={k === aktiv ? { boxShadow: `inset 0 0 0 1.5px ${farbe}` } : undefined}
              onClick={() => setOffen(k === aktiv ? null : k)} title={k}>
              <span className={`zahl ${dr ? 'dringend' : ''}`}>{l.length}</span>
              <span className="icon" style={{ color: thema === 'hell' ? 'var(--text2)' : farbe }}><Icon size={19} /></span>
              <span>
                <span className="nm" style={{ display: 'block' }}>{KACHEL_KURZ[k] || k}</span>
                <span className="fr" style={{ color: FRIST_FARBE[l[0].gruppe] }}>{fristText(l[0])}</span>
              </span>
            </button>
          )
        })}
      </div>
      {aktiv && (
        <div style={{ marginTop: 14 }}>
          <div className="abschnitt" style={{ color: farbe }}>{aktiv} · {gruppen[aktiv].length}</div>
          {sortiert(gruppen[aktiv], d.gruppen).map((a) => <AufgabeKarte key={a.id} a={a} d={d} {...karteProps} />)}
        </div>
      )}
    </div>
  )
}

function Zustaendigkeiten({ pms }) {
  const [z, neu] = useDaten(() => get('/zustaendigkeiten'))
  const [probe, setProbe] = useState('')
  const [ergebnis, setErgebnis] = useState(null)
  const [geprueft, setGeprueft] = useState(null)
  const [laeuft, los] = useAktion()
  if (!z) return <Laedt />
  return (
    <Klapp titel={z.anzahl ? `Zuständigkeiten – Hersteller & Kategorien pro PM (${z.anzahl} Einträge)` : 'Zuständigkeiten – Hersteller & Kategorien pro PM'}
      icon={Network} offen={!!(z.anzahl && z.unbekannt.length)}>
      <div className="sehr-leise">Deine Liste mit den Spalten Code | PM (Kürzel) | HerstellerID | Artikel | Hersteller | Shop Bezeichnung | Kategorie. Damit kommen Mails eines Herstellers automatisch zum richtigen PM. Die Liste bleibt auf diesem Laptop.</div>
      {z.anzahl > 0 && (
        <div style={{ marginTop: 12 }}>
          <Tabelle hoehe={300} daten={{ spalten: ['Kürzel', 'PM', 'Hersteller', 'Artikel', 'Kategorien'],
            zeilen: z.uebersicht.map((u) => [u.kuerzel, u.pm || '– nicht zugeordnet –', u.hersteller, u.artikel, (u.kategorien || []).slice(0, 5).join(', ')]), gesamt: z.uebersicht.length }} />
          {z.unbekannt.length > 0 && (
            <>
              <Hinweis art="warnung">Diese Kürzel kennt das Tool noch nicht. Wähle, zu welchem PM sie gehören (wird bei den PMs als Kurzform gespeichert):</Hinweis>
              {z.unbekannt.map((k) => (
                <div key={k} className="raster" style={{ gridTemplateColumns: '120px 1fr', alignItems: 'center', marginTop: 8 }}>
                  <b>{k}</b>
                  <Auswahl wert="" leer="PM wählen …" optionen={pms.map((p) => p.name)}
                    onChange={async (pm) => { if (pm && await los(() => post('/zustaendigkeiten/kuerzel', { kuerzel: k, pm }))) neu() }} />
                </div>
              ))}
            </>
          )}
          <form className="zeile" style={{ marginTop: 14, flexWrap: 'nowrap' }} onSubmit={async (e) => { e.preventDefault(); if (probe.trim()) setErgebnis(await get(`/zustaendigkeiten/test?text=${encodeURIComponent(probe)}`)) }}>
            <input className="feld" value={probe} onChange={(e) => setProbe(e.target.value)} placeholder="Zuordnung testen: Absender, Mail-Adresse oder Betreff" />
            <Knopf icon={FlaskConical} type="submit">Testen</Knopf>
          </form>
          {ergebnis && <div style={{ marginTop: 8 }}>{ergebnis.pm ? <>→ <b>{ergebnis.pm}</b> (Hersteller {ergebnis.hersteller})</> : 'Kein Hersteller aus deiner Liste erkannt.'}</div>}
        </div>
      )}
      <div style={{ marginTop: 14 }}>
        <Ablage typen={['xlsx', 'xls', 'csv']} kompakt text="Liste hierher ziehen (Excel oder CSV)" onDateien={async ([f]) => {
          const r = await los(() => hochladen('/zustaendigkeiten/pruefen', { datei: f }))
          if (r) setGeprueft(r)
        }} />
      </div>
      {geprueft && (geprueft.fehlende_spalten.length
        ? <Hinweis art="fehler">Diese Spalten fehlen: {geprueft.fehlende_spalten.join(', ')}. Erkannt: {geprueft.erkannte_spalten.join(', ')}</Hinweis>
        : (
          <>
            <Hinweis art="ok">{geprueft.zeilen} Zeilen erkannt · Spalten: {geprueft.erkannte_spalten.join(', ')}{geprueft.unbekannt.length ? ` · ${geprueft.unbekannt.length} Kürzel danach noch zuordnen` : ''}</Hinweis>
            <Knopf art="haupt" laeuft={laeuft} onClick={async () => { if (await los(() => post('/zustaendigkeiten/uebernehmen', { token: geprueft.token }), 'Zuständigkeiten gespeichert')) { setGeprueft(null); neu() } }}>
              Liste übernehmen{z.anzahl ? ' (ersetzt die bisherige)' : ''}
            </Knopf>
          </>
        ))}
      {z.anzahl > 0 && <div style={{ marginTop: 12 }}><Knopf art="gefahr" className="klein" icon={Trash2} onClick={async () => { if (window.confirm('Liste wirklich löschen?') && await los(() => del('/zustaendigkeiten'))) neu() }}>Liste löschen</Knopf></div>}
    </Klapp>
  )
}

export default function Aufgaben() {
  const { farbe } = useThema()
  const [d, neu] = useDaten(() => get('/aufgaben'))
  const [ansicht, setAnsicht] = useState('pm')
  const [quellen, setQuellen] = useState(null)
  const [neuOffen, setNeuOffen] = useState(false)
  const [mptOffen, setMptOffen] = useState(false)
  const [detail, setDetail] = useState(null)
  const [bearbeiten, setBearbeiten] = useState(null)
  const [screenshots, setScreenshots] = useState(null)
  const gewaehlt = quellen || (d ? Object.keys(d.quellen) : [])
  const gefiltert = useMemo(() => (d ? d.aufgaben.filter((a) => gewaehlt.includes(a.quelle)) : []), [d, gewaehlt])
  if (!d) return <Laedt />
  const karteProps = { fertig: neu, zeigeDetail: (a) => setDetail({ art: 'mail', mail_id: a.mail_id, betreff: a.betreff, absender: a.absender, datum: a.datum, kategorie: a.kategorie, store_id: a.store_id, pm: a.pm }), bearbeiten: setBearbeiten, screenshots: setScreenshots }
  const zaehler = (g) => d.aufgaben.filter((a) => a.gruppe === g).length

  return (
    <div>
      <Kopf titel="Was steht an" icon={ListChecks} farbe={farbe('aufgaben')} text="Alle offenen Aufgaben aus Mails, MPT und eigenen Einträgen – pro PM oder nach Frist." />
      {!d.pms.length ? (
        <Karte><div className="karte-titel" style={{ marginBottom: 12 }}><Users size={20} />Zuerst: deine PMs</div><PmFormular bisher={[]} gespeichert={neu} /></Karte>
      ) : (
        <>
          <Kennzahlen liste={[['Offen', d.aufgaben.length], ['Überfällig', zaehler('Überfällig')], ['Heute', zaehler('Heute')], ['Diese Woche', zaehler('Morgen') + zaehler('Diese Woche')]]} />
          <div className="zeile-zwischen" style={{ marginBottom: 22 }}>
            <div className="zeile" style={{ gap: 18 }}>
              <Segmente optionen={[['pm', 'Nach PM'], ['frist', 'Nach Frist']]} wert={ansicht} onChange={setAnsicht} />
              <Pillen optionen={Object.entries(d.quellen)} gewaehlt={gewaehlt} onChange={setQuellen} />
            </div>
            <div className="zeile">
              <Knopf icon={Megaphone} onClick={() => setMptOffen(true)}>MPT einlesen</Knopf>
              <Knopf icon={Plus} onClick={() => setNeuOffen(true)}>Neue Aufgabe</Knopf>
            </div>
          </div>
          {!d.aufgaben.length && <Karte><Leer icon={ListChecks}>Keine offenen Aufgaben. Im Mail-Assistenten Mails einordnen oder MPT einlesen, dann erscheinen sie hier.</Leer></Karte>}
          {ansicht === 'pm' ? (
            <>
              <div className="pm-spalten" style={{ gridTemplateColumns: `repeat(${Math.min(d.pms.length, 4)}, minmax(0, 1fr))` }}>
                {d.pms.map((p) => <PmSpalte key={p.name} name={p.name} farbe={d.pm_farben[p.name]} liste={gefiltert.filter((a) => a.pm === p.name)}
                  kategorien={d.pm_kategorien[p.name]} d={d} karteProps={karteProps} />)}
              </div>
              {gefiltert.some((a) => !a.pm) && (
                <div className="pm-spalten" style={{ marginTop: 28, gridTemplateColumns: `repeat(${Math.min(d.pms.length, 4)}, minmax(0, 1fr))` }}>
                  <div>
                    <PmSpalte name={OHNE_PM} farbe="#A9AEB8" liste={gefiltert.filter((a) => !a.pm)} d={d} karteProps={karteProps} />
                    <div className="sehr-leise" style={{ marginTop: 8 }}>Einmal einem PM zuordnen – Mails desselben Absenders kommen danach automatisch dorthin.</div>
                  </div>
                </div>
              )}
            </>
          ) : d.gruppen.map((g) => {
            const l = sortiert(gefiltert.filter((a) => a.gruppe === g), d.gruppen)
            if (!l.length) return null
            return (
              <div key={g} style={{ marginBottom: 24 }}>
                <h3 style={{ fontSize: 20, marginBottom: 12 }}>{g} · {l.length}</h3>
                <div className="raster raster-3" style={{ alignItems: 'start' }}>
                  {l.map((a) => <AufgabeKarte key={a.id} a={a} d={d} mitPm {...karteProps} />)}
                </div>
              </div>
            )
          })}
          <hr className="trenner" style={{ margin: '32px 0 20px' }} />
          <div className="raster raster-2" style={{ alignItems: 'start' }}>
            <Klapp titel="PMs verwalten" icon={Users}><PmFormular bisher={d.pms} gespeichert={neu} /></Klapp>
            <Klapp titel="Export für die Pendenzen-App" icon={Download}>
              <div className="zeile">
                <Knopf icon={Download} onClick={() => linkHerunterladen(`/aufgaben/export?format=json&quellen=${gewaehlt.join(',')}`)}>JSON</Knopf>
                <Knopf icon={Download} onClick={() => linkHerunterladen(`/aufgaben/export?format=csv&quellen=${gewaehlt.join(',')}`)}>CSV</Knopf>
              </div>
            </Klapp>
          </div>
          <div style={{ marginTop: 12 }}><Zustaendigkeiten pms={d.pms} /></div>
        </>
      )}
      {neuOffen && <NeueAufgabe d={d} zu={() => setNeuOffen(false)} fertig={neu} />}
      {mptOffen && <MptEinlesen zu={() => setMptOffen(false)} fertig={neu} />}
      {bearbeiten && <Bearbeiten a={bearbeiten} d={d} zu={() => setBearbeiten(null)} fertig={neu} />}
      {screenshots && <Screenshots a={screenshots} zu={() => setScreenshots(null)} geaendert={neu} />}
      {detail && <Detail daten={detail} outlook={d.outlook} zu={() => setDetail(null)} geaendert={neu} />}
    </div>
  )
}
