// Startseite: KI-Kugel, «Frag mich etwas» für alle Werkzeuge (Schritt für Schritt), heute fällig,
// du bist dran, wartet auf Antwort, diese Woche fällig – alles anklickbar.
import { useEffect, useMemo, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { ArrowRight, Bookmark, Bot, Clock, Download, ListChecks, Mail, Presentation, RefreshCw, X } from 'lucide-react'
import { get, hochladen, post, tokenLaden } from '../api'
import { Ablage, Karte, Knopf, Md, Schalter, useAktion, useDaten } from '../ui'
import Detail from '../Detail'
import { absenderName } from './Mails'

const CHIPS = ['Was ist heute dringend?', 'Was habe ich heute im Kalender?', 'Erstelle eine PowerPoint',
  'Preisliste umwandeln', 'Artikel eröffnen', 'Preislisten vergleichen', 'Was gibt es Neues bei den Trends?']
const WOCHENTAGE = ['Montag', 'Dienstag', 'Mittwoch', 'Donnerstag', 'Freitag']

function Kugel({ denkt }) {
  const punkte = useMemo(() => {
    const n = 300, r = 210 * 0.40, liste = []
    for (let i = 0; i < n; i++) {
      const y = 1 - (2 * (i + 0.5)) / n
      const rad = Math.sqrt(1 - y * y)
      const phi = i * Math.PI * (3 - Math.sqrt(5))
      const t = (y + 1) / 2
      liste.push({ x: Math.cos(phi) * rad * r, y: y * r, z: Math.sin(phi) * rad * r,
        farbe: `rgb(${Math.round(120 - 80 * t)},${Math.round(240 - 130 * t)},255)` })
    }
    return liste
  }, [])
  return (
    <div className={`orb ${denkt ? 'denkt' : ''}`} aria-hidden="true">
      <div className="orb-glow" /><div className="orb-kern" />
      <div className="orb-raum"><div className="orb-neigung"><div className="orb-kugel">
        {punkte.map((p, i) => (
          <i key={i} style={{ transform: `translate3d(${p.x.toFixed(1)}px,${p.y.toFixed(1)}px,${p.z.toFixed(1)}px)` }}>
            <b className="orb-dot" style={{ background: p.farbe, boxShadow: `0 0 5px ${p.farbe}` }} />
          </i>
        ))}
      </div></div></div>
      <div className="orb-ring" />
    </div>
  )
}

function fristKurz(a) {
  if (!a.frist) return 'ohne Frist'
  if (a.gruppe === 'Überfällig') return 'überfällig'
  if (a.gruppe === 'Heute') return 'heute'
  return new Date(`${a.frist}T00:00:00`).toLocaleDateString('de-CH', { day: '2-digit', month: '2-digit' })
}

function KlickZeile({ titel, unter, farbe, onClick }) {
  return (
    <button type="button" className="klickzeile" onClick={onClick}>
      {farbe && <span className="punkt" style={{ background: farbe }} />}
      <span className="txt"><span className="titel">{titel}</span><span className="unter">{unter}</span></span>
      <ArrowRight className="pfeil" size={18} />
    </button>
  )
}

// Mail-Einträge wie im Mail-Assistenten: «Mail von Luciano Gianola – Preisliste Lumina · Lieferverzug»
const mailTitel = (a) => `Mail von ${absenderName(a.absender || a.auftraggeber)}${a.stichworte?.length ? ` – ${a.stichworte.join(' · ')}` : ''}`
const mailDaten = (a) => ({ art: 'mail', mail_id: a.mail_id || a.id, betreff: a.betreff, absender: a.absender,
  datum: a.datum, kategorie: a.kategorie, store_id: a.store_id, pm: a.pm })

function Gespraech({ verlauf, ablauf, setAblauf, weiter, abbrechen, neu, laeuft, vorlagen }) {
  const [merken, setMerken] = useState(false)
  const unten = useRef(null)
  useEffect(() => { unten.current?.scrollIntoView({ behavior: 'smooth', block: 'nearest' }) }, [verlauf.length, ablauf?.schritt])
  const schritt = ablauf && !laeuft ? ablauf.schritte[ablauf.schritt] : null
  return (
    <Karte className="gespraech">
      <div className="zeile-zwischen">
        <div className="karte-titel"><Bot size={20} style={{ color: 'var(--akzent-text)' }} />Gespräch mit dem Assistenten</div>
        <Knopf className="klein" icon={RefreshCw} onClick={neu}>Neu beginnen</Knopf>
      </div>
      {verlauf.slice(-12).map((n, i) => (
        <div key={i} className={`nachricht ${n.rolle}`}>
          <span className="av">{n.rolle === 'ki' ? <Bot size={18} /> : 'Du'}</span>
          <div style={{ flex: 1, minWidth: 0 }}>
            <Md text={n.text} />
            {n.download && (
              <Knopf art="haupt" icon={Download} style={{ marginTop: 10 }} onClick={() => tokenLaden(n.download.token, n.download.name)}>
                {n.download.name} herunterladen
              </Knopf>
            )}
          </div>
        </div>
      ))}
      {laeuft && <div className="laedt"><span className="dreher" />Ich arbeite daran …</div>}
      {schritt && (
        <div style={{ marginTop: 8 }}>
          {schritt.key === 'vorlage' && (
            <div className="raster raster-2" style={{ marginBottom: 12 }}>
              {vorlagen.length > 0 && (
                <Knopf art="haupt" icon={Bookmark} onClick={() => weiter(schritt.key, null, vorlagen[0])}>
                  Gespeicherte Vorlage nehmen ({vorlagen[0]})
                </Knopf>
              )}
              <Knopf icon={Presentation} onClick={() => weiter(schritt.key, null, '')}>Ohne Vorlage (schlichtes Design)</Knopf>
            </div>
          )}
          <Ablage typen={schritt.typen} kompakt onDateien={([f]) => weiter(schritt.key, f, null, merken)}
            text={schritt.frage.replace(/\*\*/g, '')} />
          <div className="zeile-zwischen" style={{ marginTop: 10 }}>
            {schritt.key === 'vorlage' ? <Schalter an={merken} onChange={setMerken}>Als gespeicherte Vorlage für nächstes Mal merken</Schalter> : <span />}
            <Knopf art="leise" icon={X} onClick={abbrechen}>Abbrechen</Knopf>
          </div>
        </div>
      )}
      <div ref={unten} />
    </Karte>
  )
}

export default function Start() {
  const [daten, neuLaden] = useDaten(() => get('/start'))
  const [app] = useDaten(() => get('/app'))
  const [vorlagen] = useDaten(() => get('/vorlagen'))
  const [frage, setFrage] = useState('')
  const navigate = useNavigate()
  // Tabelle (aus Mail oder Excel kopiert) ins Fragefeld eingefügt: direkt zu «Tabelle → Excel»
  const tabelleEinfuegen = async (e) => {
    const html = e.clipboardData?.getData('text/html') || ''
    const text = e.clipboardData?.getData('text/plain') || ''
    const zeilen = text.split(/\r?\n/).filter((z) => z.trim())
    if (!/<table[\s>]/i.test(html) && !(zeilen.length >= 2 && zeilen.filter((z) => z.includes('\t')).length >= 2)) return
    e.preventDefault()
    try {
      const r = await post('/einfuegen/lesen', { html, text })
      sessionStorage.setItem('tabelle_uebergabe', JSON.stringify(r))
      navigate('/tabelle')
    } catch (fehler) { /* keine Tabelle erkannt: nichts tun */ }
  }
  const [verlauf, setVerlauf] = useState(() => {
    try { return JSON.parse(sessionStorage.getItem('assistent') || '[]') } catch (e) { return [] }
  })
  const [ablauf, setAblauf] = useState(null)       // {werkzeug, name, schritte, schritt, dateien: {key: File}, vorlage}
  const [laeuft, los] = useAktion()
  const [detail, setDetail] = useState(null)
  useEffect(() => { try { sessionStorage.setItem('assistent', JSON.stringify(verlauf.slice(-20))) } catch (e) { /* egal */ } }, [verlauf])

  const sagen = (rolle, text, extra = {}) => setVerlauf((v) => [...v, { rolle, text, ...extra }])

  const fragen = async (text) => {
    const f = (text ?? frage).trim()
    if (!f) return
    setFrage('')
    sagen('du', f)
    const r = await los(() => post('/assistent/frage', { frage: f }))
    if (!r) return
    sagen('ki', r.text)
    setAblauf(r.werkzeug ? { ...r.werkzeug, schritt: 0, dateien: {}, vorlage: null } : null)
    if (/notiert/i.test(r.text)) neuLaden()
  }

  const ausfuehren = async (a) => {
    const keys = Object.keys(a.dateien)
    const r = await los(() => hochladen('/assistent/ausfuehren', {
      werkzeug: a.key, vorlage_gespeichert: a.vorlage || '', vorlage_merken: a.merken ? 'true' : 'false',
      dateien: keys.map((k) => a.dateien[k]), schluessel: keys,
    }))
    setAblauf(null)
    if (r) sagen('ki', r.text, r.download ? { download: r.download } : {})
  }

  const weiter = (key, datei, vorlage, merken) => {
    const a = { ...ablauf, dateien: { ...ablauf.dateien }, merken: ablauf.merken || merken }
    if (datei) { a.dateien[key] = datei; sagen('du', `Datei geschickt: ${datei.name}`) }
    else if (vorlage !== null && vorlage !== undefined) {
      a.vorlage = vorlage
      sagen('du', vorlage ? `Gespeicherte Vorlage: ${vorlage}` : 'Ohne Vorlage')
    }
    a.schritt += 1
    if (a.schritt < a.schritte.length) {
      setAblauf(a)
      sagen('ki', a.schritte[a.schritt].frage)
    } else {
      setAblauf({ ...a })
      ausfuehren(a)
    }
  }

  const stunde = new Date().getHours()
  const gruss = stunde < 11 ? 'Guten Morgen' : stunde < 17 ? 'Guten Tag' : 'Guten Abend'
  const farben = daten?.pm_farben || {}
  const heute = daten?.heute_faellig || []
  const outlook = !!app?.outlook

  return (
    <div>
      <div className="start-kopf">
        <Kugel denkt={laeuft} />
        <h1 className="gruss">{gruss}{daten?.name ? `, ${daten.name}` : ''}</h1>
        <p className="gruss-satz">
          {daten && (heute.length
            ? <>Ich habe deine Aufgaben angeschaut. <b>{heute.length} {heute.length === 1 ? 'Sache ist' : 'Dinge sind'} heute dringend</b> – frag mich einfach.</>
            : 'Heute ist nichts dringend. Frag mich etwas oder wähle unten, was du tun möchtest.')}
        </p>
        {daten?.hintergrund && <div className="gruss-status">Mails automatisch: {daten.hintergrund}</div>}
        <form className="frage-leiste" onSubmit={(e) => { e.preventDefault(); fragen() }}>
          <input value={frage} onChange={(e) => setFrage(e.target.value)} onPaste={tabelleEinfuegen} aria-label="Frag mich etwas"
            placeholder="Frag mich etwas, z.B. «Erstelle eine PowerPoint» oder «Was ist für Ben offen?»" />
          <Knopf art="haupt" type="submit" disabled={laeuft || !frage.trim()}>Fragen</Knopf>
        </form>
        <div className="chips">
          {CHIPS.map((c) => <button key={c} type="button" className="pille" onClick={() => fragen(c)} disabled={laeuft}>{c}</button>)}
        </div>
      </div>

      {(verlauf.length > 0 || ablauf) && (
        <Gespraech verlauf={verlauf} ablauf={ablauf} setAblauf={setAblauf} weiter={weiter} laeuft={laeuft}
          vorlagen={vorlagen || []}
          abbrechen={() => { setAblauf(null); sagen('ki', 'Okay, abgebrochen.') }}
          neu={() => { setVerlauf([]); setAblauf(null) }} />
      )}

      <div className="abstand" /><div className="abstand" />
      <div className="raster raster-3" style={{ alignItems: 'stretch' }}>
        <Karte style={{ display: 'flex', flexDirection: 'column' }}>
          <div className="karte-titel"><ListChecks size={22} style={{ color: 'var(--rot)' }} />Heute fällig
            <span className="zahl-gross" style={{ color: 'var(--rot)' }}>{heute.length}</span></div>
          <div className="karte-unter" style={{ color: daten?.ueberfaellig ? 'var(--rot)' : undefined, marginBottom: 6 }}>
            {daten?.ueberfaellig ? `${daten.ueberfaellig} davon überfällig` : 'Was heute erledigt sein muss'}</div>
          {heute.slice(0, 4).map((a) => (
            <KlickZeile key={a.id} titel={a.mail_id && a.betreff ? mailTitel(a) : a.text} farbe={farben[a.pm]}
              unter={<>{a.gruppe === 'Überfällig' ? <b>{fristKurz(a)}</b> : fristKurz(a)}{a.mail_id && a.betreff ? ` · ${a.text}` : a.auftraggeber ? ` · ${a.auftraggeber}` : ''}</>}
              onClick={() => setDetail({ ...mailDaten(a), art: 'aufgabe', mail_id: a.mail_id, text: a.text, id: a.id, frist: a.frist })} />
          ))}
          {daten && !heute.length && <div className="klickzeile" style={{ cursor: 'default' }}>Nichts Dringendes – schön!</div>}
          {heute.length > 4 && <div className="sehr-leise" style={{ padding: '8px 10px 0' }}>+ {heute.length - 4} weitere</div>}
          <Link to="/aufgaben" className="zeile" style={{ marginTop: 'auto', paddingTop: 14, gap: 8, fontWeight: 650 }}><ArrowRight size={17} />Alle Aufgaben ansehen</Link>
        </Karte>

        <Karte style={{ display: 'flex', flexDirection: 'column' }}>
          <div className="karte-titel"><Mail size={22} style={{ color: 'var(--blau)' }} />Du bist dran
            <span className="zahl-gross" style={{ color: 'var(--blau)' }}>{daten?.mails_dran?.length ?? ''}</span></div>
          <div className="karte-unter" style={{ marginBottom: 6 }}>Mails, bei denen du etwas tun musst</div>
          {(daten?.mails_dran || []).slice(0, 4).map((a) => (
            <KlickZeile key={a.id} titel={a.betreff ? mailTitel(a) : a.text} farbe={farben[a.pm]}
              unter={a.anzahl > 1 ? `${a.anzahl} Aufgaben · ${a.text}` : a.text}
              onClick={() => setDetail(mailDaten(a))} />
          ))}
          {daten && !daten.mails_dran.length && <div className="klickzeile" style={{ cursor: 'default' }}>Alles beantwortet.</div>}
          {daten?.mails_dran?.length > 4 && <div className="sehr-leise" style={{ padding: '8px 10px 0' }}>+ {daten.mails_dran.length - 4} weitere</div>}
          <Link to="/mails" className="zeile" style={{ marginTop: 'auto', paddingTop: 14, gap: 8, fontWeight: 650 }}><ArrowRight size={17} />Mails öffnen</Link>
        </Karte>

        <Karte style={{ display: 'flex', flexDirection: 'column' }}>
          <div className="karte-titel"><Clock size={22} style={{ color: 'var(--gelb)' }} />Wartet auf Antwort
            <span className="zahl-gross" style={{ color: 'var(--gelb)' }}>{daten?.warten?.length ?? ''}</span></div>
          <div className="karte-unter" style={{ marginBottom: 6 }}>Seit mehr als 2 Tagen keine Antwort – nachfassen?</div>
          {(daten?.warten || []).slice(0, 4).map((m) => {
            const tage = m.datum ? Math.max(0, Math.floor((Date.now() - new Date(m.datum)) / 86400000)) : 0
            return <KlickZeile key={m.id} titel={mailTitel(m)} unter={`Betreff: ${m.betreff || '(ohne)'} · seit ${tage} Tagen`}
              onClick={() => setDetail({ ...mailDaten(m), mail_id: m.id })} />
          })}
          {daten && !daten.warten.length && <div className="klickzeile" style={{ cursor: 'default' }}>Niemand lässt dich warten.</div>}
          <Link to="/mails" className="zeile" style={{ marginTop: 'auto', paddingTop: 14, gap: 8, fontWeight: 650 }}><ArrowRight size={17} />Zu den Mails</Link>
        </Karte>
      </div>

      <div className="abstand" />
      <Karte>
        <div className="karte-titel">Diese Woche fällig</div>
        <div className="karte-unter" style={{ marginBottom: 10 }}>Fristen aus Mails, MPT und eigenen Aufgaben – klick auf ein Kärtchen für Details</div>
        <div className="raster raster-5" style={{ gap: 14 }}>
          {(daten?.woche || []).map((t, i) => (
            <div key={t.datum}>
              <div className={`tag-kopf ${t.heute ? 'heute' : ''}`}>
                {WOCHENTAGE[i]} {new Date(`${t.datum}T00:00:00`).toLocaleDateString('de-CH', { day: '2-digit', month: '2-digit' })}{t.heute ? ' · heute' : ''}
              </div>
              {t.eintraege.slice(0, 4).map((a) => (
                <button key={a.id} type="button" className="chip-karte"
                  onClick={() => setDetail(a.mail_id ? mailDaten(a) : { art: 'aufgabe', mail_id: null, text: a.text, id: a.id, frist: a.frist, pm: a.pm })}>
                  <div className="t">{a.pm && <span className="punkt" style={{ background: farben[a.pm] }} />}{a.mail_id && a.betreff ? `Mail von ${absenderName(a.absender)}` : a.text}</div>
                  {a.mail_id && a.betreff && <div className="u">{a.stichworte?.length ? a.stichworte.join(' · ') : ''}{a.anzahl > 1 ? ` · ${a.anzahl} Aufgaben` : ''}</div>}
                </button>
              ))}
              {t.eintraege.length > 4 && <div className="sehr-leise" style={{ paddingTop: 6 }}>+ {t.eintraege.length - 4} weitere</div>}
              {!t.eintraege.length && <div className="sehr-leise" style={{ paddingTop: 8 }}>frei</div>}
            </div>
          ))}
        </div>
      </Karte>
      {detail && <Detail daten={detail} outlook={outlook} zu={() => setDetail(null)} geaendert={neuLaden} />}
    </div>
  )
}
