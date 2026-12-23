// «Was steht an»: alle offenen Aufgaben (Mails, MPT, eigene) pro PM als Kacheln oder nach Frist.
import { useMemo, useState } from 'react'
import {
  Box, Calendar, Check, ClipboardList, Download, ExternalLink, FlaskConical, Flag, LayoutGrid, ListChecks, Mail,
  Megaphone, Monitor, MoreHorizontal, Network, Package, Pencil, Plus, Save, ShoppingCart, Star, Tag, Trash2, Undo2,
  User, Users, ArrowRight, ImagePlus, Bell, Search,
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
import { absenderName } from './Mails'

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
        <Feld titel="Bereich" hilfe="Automatisch: aus Stichworten im Text (z.B. «Preis», «WEP», «Präsentation»)">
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
        <Feld titel="Bereich"><Auswahl wert={a.kachel} optionen={kacheln} onChange={async (k) => { const r = await los(() => post(`/aufgaben/${a.id}/kachel`, { kachel: k })); if (r) { fertig(); zu() } }} /></Feld>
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

// Mail-Aufgabe: «Mail von Luciano Gianola – Preisliste Lumina · Lieferverzug»
function MailTitel({ a }) {
  return (
    <>
      <Mail size={14} style={{ verticalAlign: -2, marginRight: 5, color: 'var(--akzent-text)' }} />
      Mail von {absenderName(a.absender || a.auftraggeber)}
      {a.stichworte?.length > 0 && <span className="a-stichworte"> – {a.stichworte.join(' · ')}</span>}
    </>
  )
}

// ---------------------------------------------------------------------------
//  Eine Liste nach Dringlichkeit, links filtern (PM, Bereich, Quelle), oben suchen
// ---------------------------------------------------------------------------
const ALLE = '__alle__'
const GRUPPE_PUNKT = { 'Überfällig': 'var(--rot)', Heute: 'var(--rot)', Morgen: 'var(--gelb)', 'Diese Woche': 'var(--gelb)', 'Später': 'var(--text3)', 'Ohne Frist': 'var(--text3)' }

// MPT-Eintrag: Titel «Name – Budget», darunter Status, Fälligkeit und Aktionszeitraum auf einen Blick
const kurzDatum = (iso, jahr = false) => {
  if (!iso) return ''
  const t = new Date(`${iso.slice(0, 10)}T00:00:00`)
  return `${WT[t.getDay()]} ${t.toLocaleDateString('de-CH', { day: '2-digit', month: '2-digit', ...(jahr ? { year: 'numeric' } : {}) })}`
}
function MptTitel({ m }) {
  return (
    <>
      <span>{m.name || m.gefaess || 'MPT-Eintrag'}</span>
      {m.budget && <span className="a-stichworte"> – {m.budget}</span>}
      {m.anzahl > 1 && <span className="a-stichworte"> ({m.anzahl} Einträge)</span>}
    </>
  )
}
function MptAngaben({ m }) {
  return (
    <span className="mpt-angaben">
      {m.status && <span className="mpt-status">{m.status}</span>}
      {m.start && <span>Start {kurzDatum(m.start)}</span>}
      {m.ende && <span>Ende {kurzDatum(m.ende)}</span>}
      {(m.kanal || m.gefaess) && <span>{[m.kanal, m.gefaess !== m.name ? m.gefaess : null].filter(Boolean).join(' · ')}</span>}
    </span>
  )
}

function ListenZeile({ a, d, fertig, zeigeDetail, bearbeiten, screenshots }) {
  const [laeuft, los] = useAktion()
  const melden = useMeldung()
  const ist_mail = a.mail_id && a.betreff
  const mpt = a.quelle === 'mpt' && a.details ? a.details : null
  const BIcon = KACHEL_ICON[a.kachel] || LayoutGrid
  return (
    <div className="l-zeile">
      <Knopf className="klein rund l-haken" icon={Check} title="Erledigt" laeuft={laeuft}
        onClick={async () => { const r = await los(() => post(`/aufgaben/${a.id}/erledigt`, {}), 'Erledigt'); if (r) fertig() }} />
      <button type="button" className="a-inhalt" onClick={() => (ist_mail ? zeigeDetail(a) : bearbeiten(a))} title={ist_mail ? 'Mail ansehen' : 'Bearbeiten'}>
        <span className="l-titel">{ist_mail ? <MailTitel a={a} /> : mpt ? <MptTitel m={mpt} /> : a.text}</span>
        <span className="l-meta">
          {ist_mail && <span className="l-aufgabe">{a.text}</span>}
          {mpt && <MptAngaben m={mpt} />}
          {!ist_mail && a.auftraggeber && a.quelle !== 'mpt' && <span>{a.auftraggeber}</span>}
          <span className="l-teil"><BIcon size={14} />{KACHEL_KURZ[a.kachel] || a.kachel}</span>
          {a.pm && <span className="l-teil l-pm"><span className="punkt" style={{ background: d.pm_farben[a.pm] }} />{a.pm}</span>}
          {a.prio === 'hoch' && <Badge farbe="rot" icon={Flag}>hoch</Badge>}
          {a.erinnern && <Erinnerung a={a} />}
          {a.bilder?.length > 0 && <span className="l-teil"><ImagePlus size={13} />{a.bilder.length}</span>}
        </span>
      </button>
      <div className="l-rechts">
        <span className="l-frist" style={{ color: FRIST_FARBE[a.gruppe] }}>{mpt ? `Fällig: ${fristText(a)}` : fristText(a)}</span>
        <div className="a-knoepfe">
          <Knopf className="klein rund" icon={ImagePlus} title="Screenshot anhängen (Strg+V)" onClick={() => screenshots(a)} />
          <Knopf className="klein rund" icon={MoreHorizontal} title="PM ändern, Bereich ändern, löschen" onClick={() => bearbeiten(a)} />
        </div>
      </div>
      {!a.pm && (
        <div className="l-pm-wahl">
          <Auswahl wert="" leer="PM zuordnen …" optionen={d.pms.map((p) => p.name)} onChange={async (pm) => {
            if (!pm) return
            const r = await los(() => post(`/aufgaben/${a.id}/pm`, { pm, lernen_von: a.quelle === 'mail' ? a.absender : null }))
            if (r) { if (a.quelle === 'mail' && a.absender) melden(`Gemerkt: Mails von ${a.absender} gehören zu ${pm}`); fertig() }
          }} />
        </div>
      )}
    </div>
  )
}

function Filter({ titel, optionen, wert, setWert }) {
  return (
    <div className="l-filter karte">
      <div className="l-filter-titel">{titel}</div>
      {optionen.map(([k, name, zahl, vorne]) => (
        <button key={k} type="button" aria-pressed={wert === k} className={`l-chip ${wert === k ? 'an' : ''}`} onClick={() => setWert(k)}>
          {vorne}<span className="nm">{name}</span><span className="zahl">{zahl}</span>
        </button>
      ))}
    </div>
  )
}

function useMerken(schluessel, start) {
  const [w, setW] = useState(() => { try { return localStorage.getItem(schluessel) || start } catch (e) { return start } })
  return [w, (x) => { setW(x); try { localStorage.setItem(schluessel, x) } catch (e) { /* egal */ } }]
}

function Liste({ d, quelle, setQuelle, karteProps }) {
  const [pm, setPm] = useMerken('aufgaben_filter_pm', ALLE)
  const [bereich, setBereich] = useMerken('aufgaben_filter_bereich', ALLE)
  const [suche, setSuche] = useState('')
  const passtPm = (a, k = pm) => k === ALLE || (k === OHNE_PM ? !a.pm : a.pm === k)
  const passtBereich = (a, k = bereich) => k === ALLE || a.kachel === k
  const passtQuelle = (a, k = quelle) => k === ALLE || a.quelle === k
  const q = suche.trim().toLowerCase()
  const passtSuche = (a) => !q || [a.text, a.betreff, a.absender, a.auftraggeber, a.pm, a.kachel, ...(a.stichworte || [])]
    .some((x) => (x || '').toLowerCase().includes(q))
  const alle = d.aufgaben
  const sichtbar = alle.filter((a) => passtPm(a) && passtBereich(a) && passtQuelle(a) && passtSuche(a))
  // Zahlen je Filter: mit den anderen Filtern, damit man sieht, was übrig bleibt
  const zahlPm = (k) => alle.filter((a) => passtPm(a, k) && passtBereich(a) && passtQuelle(a)).length
  const zahlBereich = (k) => alle.filter((a) => passtPm(a) && passtBereich(a, k) && passtQuelle(a)).length
  const zahlQuelle = (k) => alle.filter((a) => passtPm(a) && passtBereich(a) && passtQuelle(a, k)).length
  const bereiche = d.kacheln.filter((k) => alle.some((a) => a.kachel === k))
  const punkt = (f) => <span className="punkt" style={{ background: f }} />
  const pmOpt = [[ALLE, 'Alle PMs', zahlPm(ALLE)], ...d.pms.map((p) => [p.name, p.name, zahlPm(p.name), punkt(d.pm_farben[p.name])]),
    ...(alle.some((a) => !a.pm) ? [[OHNE_PM, OHNE_PM, zahlPm(OHNE_PM), punkt('#A9AEB8')]] : [])]
  const bOpt = [[ALLE, 'Alle Bereiche', zahlBereich(ALLE)], ...bereiche.map((k) => {
    const I = KACHEL_ICON[k] || LayoutGrid
    return [k, KACHEL_KURZ[k] || k, zahlBereich(k), <I key="i" size={15} className="ic" />]
  })]
  const qOpt = [[ALLE, 'Alle Quellen', zahlQuelle(ALLE)], ...Object.entries(d.quellen).map(([k, name]) => {
    const I = QUELLE_ICON[k] || Mail
    return [k, name, zahlQuelle(k), <I key="i" size={15} className="ic" />]
  })]
  const gefiltert = pm !== ALLE || bereich !== ALLE || quelle !== ALLE || q
  return (
    <div className="l-raster">
      <aside className="l-seite" aria-label="Filter">
        <Filter titel="PM" optionen={pmOpt} wert={pmOpt.some(([k]) => k === pm) ? pm : ALLE} setWert={setPm} />
        <Filter titel="Bereich" optionen={bOpt} wert={bOpt.some(([k]) => k === bereich) ? bereich : ALLE} setWert={setBereich} />
        <Filter titel="Quelle" optionen={qOpt} wert={quelle} setWert={setQuelle} />
      </aside>
      <div className="l-haupt">
        <label className="l-suche">
          <Search size={18} />
          <span className="nur-vorlesen">Aufgaben suchen</span>
          <input type="search" value={suche} onChange={(e) => setSuche(e.target.value)} placeholder="Suchen – z.B. «Lumina», «MPT», «WEP 4711» …" />
          {gefiltert && <button type="button" className="l-zurueck" onClick={() => { setPm(ALLE); setBereich(ALLE); setQuelle(ALLE); setSuche('') }}>Filter zurücksetzen</button>}
        </label>
        {!sichtbar.length && <Karte><Leer icon={ListChecks}>{alle.length ? 'Mit diesen Filtern ist nichts offen.' : 'Keine offenen Aufgaben. Im Mail-Assistenten Mails einordnen oder MPT einlesen, dann erscheinen sie hier.'}</Leer></Karte>}
        {d.gruppen.map((g) => {
          const l = sortiert(sichtbar.filter((a) => a.gruppe === g), d.gruppen)
          if (!l.length) return null
          return (
            <section key={g} className="karte l-gruppe" aria-label={g}>
              <h2 className="l-gruppe-titel"><span className="punkt" style={{ background: GRUPPE_PUNKT[g] }} />{g}<span className="zahl">{l.length}</span></h2>
              {l.map((a) => <ListenZeile key={a.id} a={a} d={d} {...karteProps} />)}
            </section>
          )
        })}
      </div>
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
  const [quelle, setQuelle] = useMerken('aufgaben_filter_quelle', ALLE)
  const [neuOffen, setNeuOffen] = useState(false)
  const [mptOffen, setMptOffen] = useState(false)
  const [detail, setDetail] = useState(null)
  const [bearbeiten, setBearbeiten] = useState(null)
  const [screenshots, setScreenshots] = useState(null)
  if (!d) return <Laedt />
  const gewaehlt = quelle === ALLE ? Object.keys(d.quellen) : [quelle]
  const karteProps = { fertig: neu, zeigeDetail: (a) => setDetail({ art: 'mail', mail_id: a.mail_id, betreff: a.betreff, absender: a.absender, datum: a.datum, kategorie: a.kategorie, store_id: a.store_id, pm: a.pm }), bearbeiten: setBearbeiten, screenshots: setScreenshots }
  const zaehler = (g) => d.aufgaben.filter((a) => a.gruppe === g).length

  return (
    <div>
      <Kopf titel="Was steht an" icon={ListChecks} farbe={farbe('aufgaben')} text="Alle offenen Aufgaben aus Mails, MPT und eigenen Einträgen – nach Dringlichkeit. Links filtern nach PM oder Bereich." />
      {!d.pms.length ? (
        <Karte><div className="karte-titel" style={{ marginBottom: 12 }}><Users size={20} />Zuerst: deine PMs</div><PmFormular bisher={[]} gespeichert={neu} /></Karte>
      ) : (
        <>
          <Kennzahlen liste={[['Offen', d.aufgaben.length], ['Überfällig', zaehler('Überfällig')], ['Heute', zaehler('Heute')], ['Diese Woche', zaehler('Morgen') + zaehler('Diese Woche')]]} />
          <div className="zeile-zwischen" style={{ marginBottom: 18, justifyContent: 'flex-end' }}>
            <div className="zeile">
              <Knopf icon={Megaphone} onClick={() => setMptOffen(true)}>MPT einlesen</Knopf>
              <Knopf icon={Plus} onClick={() => setNeuOffen(true)}>Neue Aufgabe</Knopf>
            </div>
          </div>
          <Liste d={d} quelle={quelle} setQuelle={setQuelle} karteProps={karteProps} />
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
