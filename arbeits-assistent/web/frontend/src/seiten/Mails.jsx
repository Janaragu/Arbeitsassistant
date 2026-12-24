// Mail-Assistent: Mails im Zusammenhang einordnen, Aufgaben erkennen, Anhänge auswerten,
// Antworten vorschlagen und das Antwort-/Weiterleiten-Fenster in Outlook öffnen. Gesendet wird nie etwas.
import { useCallback, useEffect, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import {
  Bot, CheckCheck, Clock, Download, ExternalLink, FileText, Flag, Forward, Hand, Hourglass, Inbox, Link2, Mail,
  MailOpen, MessagesSquare, Paperclip, Pin, RefreshCw, Reply, ReplyAll, Save, Sparkles, StopCircle, Tag, Trash2, X,
  BookOpen, Table2, ListChecks,
} from 'lucide-react'
import { get, hochladen, post, tokenLaden } from '../api'
import {
  Ablage, Auswahl, Badge, Balken, Feld, Hinweis, Karte, Kennzahlen, Klapp, Knopf, Kopf, Laedt, Leer, Md, Pillen,
  Reiter, Schalter, Segmente, datumText, useAktion, useDaten, useMeldung,
} from '../ui'
import { useThema } from '../Layout'

const PRIO_FARBE = { hoch: 'rot', mittel: 'gelb', niedrig: '' }

// ---------------------------------------------------------------------------
//  Automatisch im Hintergrund
// ---------------------------------------------------------------------------
const TAKT = [[60, 'jede Stunde'], [120, 'alle 2 Stunden'], [180, 'alle 3 Stunden'], [240, 'alle 4 Stunden']]

function AutoKarte() {
  const [hg, neu, , setHg] = useDaten(() => get('/hintergrund'))
  const [laeuft, los] = useAktion()
  useEffect(() => { const t = setInterval(neu, 10000); return () => clearInterval(t) }, [neu])
  if (!hg || !hg.outlook) return null
  const e = hg.einstellungen
  const setzen = async (aenderung) => { const r = await los(() => post('/hintergrund', aenderung)); if (r) setHg(r) }
  const stunden = Array.from({ length: 15 }, (_, i) => i + 6)
  return (
    <Karte>
      <div className="zeile-zwischen">
        <Schalter an={e.an} onChange={(an) => setzen({ an })}
          title="Solange das Tool läuft, schaut der Assistent selbst in dein Postfach: neue Mails einordnen, Anhänge lesen und zusammenfassen, Aufgaben anlegen. Gesendet wird nie etwas.">
          <span className="fett">Mails automatisch prüfen</span>
        </Schalter>
        {e.an && <Knopf className="klein" icon={RefreshCw} laeuft={hg.laeuft || laeuft}
          onClick={async () => { await los(() => post('/hintergrund/jetzt'), 'Ich schaue jetzt nach – das läuft im Hintergrund.'); setTimeout(neu, 1500) }}>Jetzt prüfen</Knopf>}
      </div>
      {e.an && (
        <>
          <div className="raster raster-4" style={{ marginTop: 14, alignItems: 'end' }}>
            <Feld titel="Wie oft"><Auswahl wert={String(e.minuten)} optionen={TAKT.map(([m, t]) => [String(m), t])} onChange={(v) => setzen({ minuten: Number(v) })} /></Feld>
            <Feld titel="Ab (Uhr)"><Auswahl wert={String(e.von)} optionen={stunden.map(String)} onChange={(v) => setzen({ von: Number(v) })} /></Feld>
            <Feld titel="Bis (Uhr)"><Auswahl wert={String(e.bis)} optionen={stunden.map(String)} onChange={(v) => setzen({ bis: Number(v) })} /></Feld>
            <Schalter an={e.meldungen} onChange={(m) => setzen({ meldungen: m })}>Meldung bei dringenden Mails</Schalter>
          </div>
          <div className="sehr-leise" style={{ marginTop: 10 }}>{hg.status}</div>
          {hg.fehler && <Hinweis art="warnung">Letzte Prüfung hat nicht geklappt: {hg.fehler}</Hinweis>}
          {hg.neu?.length > 0 && (
            <div style={{ marginTop: 10 }}>
              <Klapp titel={`Zuletzt automatisch eingeordnet (${hg.neu.length})`}>
                {hg.neu.map((x) => (
                  <div key={x.id} className="verlauf-eintrag">
                    <span className="wann">{datumText(x.zeit)}</span> · <b>{x.betreff || '(ohne Betreff)'}</b>
                    <span className="leise"> · {x.absender} · {x.kategorie} · {x.prio}</span>
                    {x.anhaenge?.length > 0 && <span className="leise"> · 📎 {x.anhaenge.join(', ')}</span>}
                  </div>
                ))}
              </Klapp>
            </div>
          )}
        </>
      )}
    </Karte>
  )
}

// ---------------------------------------------------------------------------
//  Quelle wählen und laden
// ---------------------------------------------------------------------------
const KEIN_TEAM = '__kein__'
const ANDERES = '__anderes__'

function QuelleKarte({ info, setInfo, laden, laeuft }) {
  const [quelle, setQuelle] = useState(info.outlook ? 'outlook' : 'dateien')
  const [tage, setTage] = useState(3)
  const [anzahl, setAnzahl] = useState(30)
  const [unterordner, setUnterordner] = useState(false)
  const [neuEinordnen, setNeuEinordnen] = useState(false)
  const [dateien, setDateien] = useState([])
  const [verbindet, los] = useAktion()
  const team = info.team || {}
  const pf = info.postfaecher
  const eigenes = pf ? (pf.find((p) => p.standard)?.name || pf[0]?.name || '') : ''
  const andere = pf ? pf.map((p) => p.name).filter((n) => n !== eigenes) : []
  const teamWahl = andere.includes(team.name) ? team.name : team.adresse ? ANDERES : KEIN_TEAM
  const teamSetzen = async (t) => { await post('/mail/team', t); setInfo({ ...info, team: t }) }

  return (
    <Karte>
      <div className="zeile-zwischen">
        <Segmente optionen={[['outlook', 'Outlook'], ['dateien', 'Dateien']]} wert={quelle}
          onChange={(q) => (q === 'outlook' && !info.outlook ? null : setQuelle(q))} />
        {!info.outlook && <span className="sehr-leise">Outlook ist auf diesem Rechner nicht installiert.</span>}
      </div>
      <div className="abstand" />
      {quelle === 'outlook' && !pf && (
        <div className="zeile">
          <Knopf art="haupt" icon={Link2} laeuft={verbindet}
            onClick={async () => { const r = await los(() => post('/mail/verbinden')); if (r) setInfo({ ...info, postfaecher: r }) }}>
            Mit Outlook verbinden
          </Knopf>
          <span className="sehr-leise">Outlook wird erst beim Verbinden angesprochen.</span>
        </div>
      )}
      {quelle === 'outlook' && pf && (
        <div className="spalte">
          <div className="raster raster-2">
            <Feld titel="Mein Postfach"><input className="feld" value={eigenes} disabled /></Feld>
            <Feld titel="Team-Postfach" hilfe="Eingebundene Postfächer aus Outlook. Fehlt es, «Anderes» wählen und die Adresse eingeben (braucht Leserechte).">
              <Auswahl wert={teamWahl} onChange={(v) => teamSetzen(v === KEIN_TEAM ? { name: '', adresse: '' } : v === ANDERES ? { name: '', adresse: team.adresse || '' } : { name: v, adresse: '' })}
                optionen={[[KEIN_TEAM, '— kein Team-Postfach —'], ...andere.map((a) => [a, a]), [ANDERES, 'Anderes Postfach (Adresse eingeben) …']]} />
              {teamWahl === ANDERES && (
                <input className="feld" placeholder="z.B. licht-haustechnik@firma.ch" defaultValue={team.adresse}
                  onBlur={(e) => teamSetzen({ name: '', adresse: e.target.value.trim() })} />
              )}
            </Feld>
          </div>
          <div className="raster raster-3" style={{ alignItems: 'end' }}>
            <Feld titel={`Zeitraum: ${tage} Tag${tage === 1 ? '' : 'e'}`}>
              <input type="range" min={1} max={30} value={tage} onChange={(e) => setTage(Number(e.target.value))} style={{ accentColor: 'var(--akzent)' }} />
            </Feld>
            <Feld titel="Höchstens Mails pro Postfach">
              <input className="feld" type="number" min={5} max={200} value={anzahl} onChange={(e) => setAnzahl(Number(e.target.value))} />
            </Feld>
            <Schalter an={unterordner} onChange={setUnterordner}>Unterordner einbeziehen</Schalter>
          </div>
          <div><Knopf art="leise" className="klein" icon={RefreshCw}
            onClick={async () => { const r = await los(() => post('/mail/verbinden')); if (r) setInfo({ ...info, postfaecher: r }) }}>
            Postfächer neu einlesen</Knopf></div>
        </div>
      )}
      {quelle === 'dateien' && (
        <Ablage typen={['eml', 'msg', 'txt']} mehrere dateien={dateien} text="Mails als Dateien hierher ziehen"
          onDateien={(neu) => setDateien((d) => [...d, ...neu])} entfernen={(i) => setDateien((d) => d.filter((_, j) => j !== i))} />
      )}
      <div className="zeile-zwischen" style={{ marginTop: 16 }}>
        <Schalter an={neuEinordnen} onChange={setNeuEinordnen} title="Sonst werden bekannte Mails nicht nochmals an die KI geschickt.">Bereits eingeordnete Mails neu einordnen</Schalter>
        <Knopf art="haupt" icon={Download} laeuft={laeuft}
          disabled={(quelle === 'outlook' && !pf) || (quelle === 'dateien' && !dateien.length)}
          onClick={() => laden(quelle === 'outlook'
            ? { quelle, tage, anzahl, unterordner, neu_einordnen: neuEinordnen }
            : { quelle, dateien, neu_einordnen: neuEinordnen })}>
          Mails laden
        </Knopf>
      </div>
    </Karte>
  )
}

// ---------------------------------------------------------------------------
//  Anhänge
// ---------------------------------------------------------------------------
function AnhangKarte({ mailId, nr, a }) {
  const [frage, setFrage] = useState('')
  const [antworten, setAntworten] = useState(a.antworten || [])
  const [excel, setExcel] = useState(null)
  const [laeuft, los] = useAktion()
  if (a.fehler) return <div className="anhang-karte"><FileText size={16} /> <b>{a.name}</b><div className="sehr-leise">{a.fehler}</div></div>
  const umfang = a.tabellen?.length ? a.tabellen.slice(0, 3).map((b) => `${b.blatt}: ${b.zeilen} Zeilen`).join(' · ') : `${a.seiten} Seite(n)`
  const p = a.preisliste
  return (
    <div className="anhang-karte">
      <div className="zeile"><FileText size={18} style={{ color: 'var(--akzent-text)' }} /><b>{a.name}</b><Badge farbe="blau">{a.art}</Badge>
        <span className="sehr-leise">{umfang} · {a.groesse_kb} KB</span></div>
      <Md text={a.zusammenfassung} className="klein" />
      {a.wichtig?.length > 0 && <ul style={{ margin: '6px 0', paddingLeft: 22 }}>{a.wichtig.map((w) => <li key={w}>{w}</li>)}</ul>}
      {a.tabellen?.slice(0, 3).filter((b) => b.spalten?.length).map((b) => <div key={b.blatt} className="sehr-leise">{b.blatt} – Spalten: {b.spalten.join(', ')}</div>)}
      {p && <Hinweis art="ok">Preisliste erkannt: <b>{p.artikel} Artikel</b> ({p.waehrung}){p.hinweise ? `, ${p.hinweise} zum Prüfen` : ''}</Hinweis>}
      {p?.lesehinweis && <Hinweis art="warnung">{p.lesehinweis} Genauer geht es auf der Seite «Preisliste umwandeln».</Hinweis>}
      <div className="zeile" style={{ marginTop: 8 }}>
        {p && (excel
          ? <Knopf art="haupt" icon={Download} onClick={() => tokenLaden(excel.token, excel.name)}>Excel herunterladen</Knopf>
          : <Knopf icon={Table2} laeuft={laeuft} onClick={async () => { const r = await los(() => post('/mail/anhang/excel', { id: mailId, nr })); if (r) setExcel(r) }}>Als Excel umwandeln</Knopf>)}
        <Knopf icon={BookOpen} title="Speichert den Anhang im Wissens-Ordner auf diesem Laptop. Danach können alle Fragen dazu gestellt werden, auch über die Startseite."
          onClick={() => los(() => post('/mail/anhang/wissen', { id: mailId, nr }), 'Wird eingelesen – danach kannst du überall Fragen dazu stellen.')}>
          Zu «Dokumente fragen» hinzufügen
        </Knopf>
      </div>
      <form className="zeile" style={{ marginTop: 10, flexWrap: 'nowrap' }} onSubmit={async (e) => {
        e.preventDefault()
        if (!frage.trim()) return
        const r = await los(() => post('/mail/anhang/frage', { id: mailId, nr, frage }))
        if (r) { setAntworten((x) => [...x, [frage, r.antwort]]); setFrage('') }
      }}>
        <input className="feld" value={frage} onChange={(e) => setFrage(e.target.value)} placeholder="Frage zu diesem Anhang, z.B. Bis wann gilt das Angebot?" />
        <Knopf icon={Sparkles} type="submit" laeuft={laeuft} disabled={!frage.trim()}>Fragen</Knopf>
      </form>
      {antworten.slice(-3).map(([f, an], i) => <div key={i} style={{ marginTop: 8 }}><b>{f}</b><Md text={an} /></div>)}
    </div>
  )
}

function Anhaenge({ mailId }) {
  const [liste, setListe] = useState(undefined)
  const [laeuft, los] = useAktion()
  useEffect(() => { post('/mail/anhaenge', { id: mailId }).then(setListe).catch(() => setListe(null)) }, [mailId])
  if (liste === undefined) return <Laedt />
  if (liste === null) {
    return <Knopf icon={Paperclip} laeuft={laeuft}
      onClick={async () => { const r = await los(() => post('/mail/anhaenge', { id: mailId, lesen: true })); if (r !== undefined) setListe(r || []) }}>
      Anhänge lesen und auswerten</Knopf>
  }
  if (!liste.length) return <div className="sehr-leise">Diese Mail hat keine Anhänge (Logos in der Signatur zählen nicht).</div>
  return liste.map((a, i) => <AnhangKarte key={`${a.name}-${i}`} mailId={mailId} nr={i} a={a} />)
}

// ---------------------------------------------------------------------------
//  Antwort-Vorschläge
// ---------------------------------------------------------------------------
const ART = { antworten: ['Antworten', Reply], allen_antworten: ['Allen antworten', ReplyAll], weiterleiten: ['Weiterleiten', Forward] }

function Vorschlag({ m, v, nr }) {
  const [text, setText] = useState(v.text)
  const [an, setAn] = useState(v.an || '')
  const [laeuft, los] = useAktion()
  const melden = useMeldung()
  const reihenfolge = [v.art, ...Object.keys(ART).filter((x) => x !== v.art)]
  return (
    <div className="vorschlag">
      <div><b>{nr + 1}. {v.titel}</b> <span className="sehr-leise">· {ART[v.art][0]}{v.art === 'weiterleiten' && v.an ? ` an ${v.an}` : ''}</span></div>
      <textarea className="feld" rows={7} value={text} onChange={(e) => setText(e.target.value)} style={{ marginTop: 8 }} />
      {m.quelle !== 'outlook' ? <div className="sehr-leise">Diese Mail stammt aus einer Datei: Text hier kopieren.</div> : (
        <>
          {v.art === 'weiterleiten' && <input className="feld" style={{ marginTop: 8 }} value={an} onChange={(e) => setAn(e.target.value)} placeholder="Weiterleiten an (Name oder Mail-Adresse)" />}
          <div className="zeile" style={{ marginTop: 10 }}>
            {reihenfolge.map((art) => {
              const [name, Icon] = ART[art]
              return (
                <Knopf key={art} art={art === v.art ? 'haupt' : undefined} icon={Icon} laeuft={laeuft}
                  onClick={async () => {
                    const r = await los(() => post('/mail/fenster', { id: m.id, text, art, an: art === 'weiterleiten' ? an : '', original: v.text }))
                    if (r) melden(`In Outlook geöffnet – prüfen und dort selbst senden.${r.gelernt ? ' Deine Änderungen werden als Stil gemerkt.' : ''}`)
                  }}>
                  {art === v.art ? `In Outlook: ${name}` : name}
                </Knopf>
              )
            })}
            <Knopf icon={Save} title="Still im Ordner «Entwürfe» ablegen, ohne Fenster" laeuft={laeuft}
              onClick={() => los(() => post('/mail/entwurf', { id: m.id, text, original: v.text }), 'Entwurf in Outlook gespeichert (nicht gesendet).')}>Als Entwurf</Knopf>
          </div>
        </>
      )}
    </div>
  )
}

function Vorschlaege({ m, info }) {
  const [stil, setStil] = useState(info.stil_wahl)
  const [hinweis, setHinweis] = useState('')
  const [erg, setErg] = useState(null)
  const [laeuft, los] = useAktion()
  return (
    <div>
      <div className="sehr-leise">Die KI liest den ganzen Verlauf und schlägt passende Antworten vor. Ein Klick öffnet das Antwort- oder Weiterleiten-Fenster in Outlook – gesendet wird erst, wenn du dort auf «Senden» drückst.</div>
      <div className="raster" style={{ gridTemplateColumns: '1.2fr 1.2fr auto', alignItems: 'end', marginTop: 10 }}>
        <Feld titel="Schreiben wie"><Auswahl wert={stil} optionen={info.stil_optionen} onChange={setStil} /></Feld>
        <Feld titel="Hinweis an die KI (optional)"><input className="feld" value={hinweis} onChange={(e) => setHinweis(e.target.value)} placeholder="z.B. Teillieferung ja, Rest im Januar" /></Feld>
        <Knopf art="haupt" icon={Sparkles} laeuft={laeuft} onClick={async () => {
          const r = await los(() => post('/mail/vorschlaege', { id: m.id, stil, hinweis }))
          if (r) setErg(r)
        }}>Antworten vorschlagen</Knopf>
      </div>
      {laeuft && <div className="sehr-leise" style={{ marginTop: 8 }}>Die KI liest den Verlauf und schreibt Vorschläge (grosses Modell, kann dauern) …</div>}
      {erg && !erg.liste?.length && <Hinweis>Die KI hat keinen brauchbaren Vorschlag geliefert. Mit einem Hinweis nochmals versuchen.</Hinweis>}
      {erg?.liste?.length > 0 && <div className="sehr-leise" style={{ marginTop: 8 }}>{erg.info}</div>}
      {erg?.liste?.map((v, i) => <Vorschlag key={`${i}-${v.text.slice(0, 20)}`} m={m} v={v} nr={i} />)}
    </div>
  )
}

// ---------------------------------------------------------------------------
//  Eine Mail
// ---------------------------------------------------------------------------
function MailDetails({ m, info, geaendert }) {
  const [verlauf, setVerlauf] = useState(null)
  const [laeuft, los] = useAktion()
  useEffect(() => { post('/mail/verlauf', { id: m.id }).then(setVerlauf).catch(() => setVerlauf([])) }, [m.id])
  return (
    <div className="spalte" style={{ gap: 16, marginTop: 12 }}>
      <div>
        <div className="fett">Mailverlauf</div>
        {!verlauf ? <Laedt /> : verlauf.map((v, i) => (
          <div key={i} className="verlauf-eintrag"><div className="wann">{datumText(v.zeit)} · {v.titel}</div><div className="leise">{v.text}</div></div>
        ))}
      </div>
      <div className="sehr-leise">Eingeordnet mit: {m.eingeordnet_mit}</div>
      {m.nur_regeln && (
        <div><Knopf icon={Bot} laeuft={laeuft} onClick={async () => { const r = await los(() => post('/mail/ki_einordnen', { id: m.id }), 'Mit KI eingeordnet'); if (r) geaendert() }}>Mit KI einordnen</Knopf></div>
      )}
      <div className="raster raster-2">
        <Feld titel="Kategorie"><Auswahl wert={m.kategorie} optionen={info.kategorien} onChange={async (k) => { await los(() => post('/mail/einordnung', { id: m.id, kategorie: k }), 'Korrektur gemerkt'); geaendert() }} /></Feld>
        <Feld titel="Priorität"><Auswahl wert={m.prio} optionen={info.prios} onChange={async (p) => { await los(() => post('/mail/einordnung', { id: m.id, prio: p }), 'Korrektur gemerkt'); geaendert() }} /></Feld>
      </div>
      <div>
        <div className="fett">Aufgaben</div>
        {!m.aufgaben.length && <div className="sehr-leise">Keine Aufgabe erkannt.</div>}
        {m.aufgaben.map((a) => (
          <div key={a.id} className="zeile-zwischen verlauf-eintrag" style={{ flexWrap: 'nowrap' }}>
            <div>{a.text}<div className="sehr-leise">{a.auftraggeber || m.absender}{a.frist ? ` · bis ${a.frist.slice(8, 10)}.${a.frist.slice(5, 7)}.` : ''}{a.erledigt ? ' · erledigt' : ''}</div></div>
            <Knopf art="leise" className="rund" icon={Trash2} title="Keine Aufgabe – löschen (wird gelernt)"
              onClick={async () => { await los(() => post('/mail/aufgabe_loeschen', { id: m.id, aufgabe_id: a.id })); geaendert() }} />
          </div>
        ))}
      </div>
      {m.quelle === 'outlook' && <div><div className="fett" style={{ marginBottom: 6 }}>Anhänge</div><Anhaenge mailId={m.id} /></div>}
      <div><div className="fett" style={{ marginBottom: 6 }}>Antwort-Vorschläge</div><Vorschlaege m={m} info={info} /></div>
    </div>
  )
}

// Titel: «Mail von Luciano Gianola – Preisliste Lumina · Lieferverzug»
export function absenderName(a) {
  const n = (a || '').replace(/<[^>]*>/g, '').replace(/["']/g, '').trim()
  if (/^[^,@]+,\s*[^,@]+$/.test(n)) { const [nach, vor] = n.split(','); return `${vor.trim()} ${nach.trim()}` }   // «Gianola, Luciano»
  return n || 'unbekannt'
}
function MailTitel({ m }) {
  return (
    <span>
      <span className="mail-von">Mail von {absenderName(m.absender)}</span>
      {m.stichworte?.length > 0 && <span className="mail-stichworte"> – {m.stichworte.join(' · ')}</span>}
    </span>
  )
}

function MailKarte({ m, info, geaendert, offen: anfangOffen }) {
  const [offen, setOffen] = useState(!!anfangOffen)
  const [laeuft, los] = useAktion()
  const offeneAufgaben = m.aufgaben.filter((a) => !a.erledigt)
  return (
    <Karte className="mail" id={`mail-${m.id}`}>
      <div className="badges">
        <Badge farbe={PRIO_FARBE[m.prio]} icon={Flag}>{m.prio}</Badge>
        <Badge icon={Tag}>{m.kategorie}</Badge>
        {m.status_text && <Badge farbe={m.status === 'beantwortet' ? 'gruen' : ''} icon={m.status === 'beantwortet' ? Reply : Forward}>{m.status_text}</Badge>}
        {!m.status_text && m.kategorie !== 'Info' && m.quelle === 'outlook' && m.wer !== 'ich' && <Badge farbe="gelb" icon={Clock}>Noch nicht beantwortet</Badge>}
        {m.wer === 'ich' && m.kategorie !== 'Info' && <Badge farbe={m.prio === 'hoch' ? 'rot' : 'gelb'} icon={Hand}>Du bist dran</Badge>}
        {m.wer === 'andere' && <Badge icon={Hourglass}>Wartet auf andere</Badge>}
        {!m.gelesen && <Badge farbe="akzent" icon={MailOpen}>ungelesen</Badge>}
        {m.verlauf_anzahl > 1 && <Badge icon={MessagesSquare}>{m.verlauf_anzahl} Nachrichten im Verlauf</Badge>}
        {m.aufgaben.length > 0 && <Badge farbe="akzent" icon={ListChecks}>{m.aufgaben.length} Aufgabe(n)</Badge>}
        {m.wartet && <Badge icon={Hourglass}>KI folgt …</Badge>}
      </div>
      {m.quelle === 'outlook' ? (
        <button type="button" className="mail-betreff" title="In Outlook anzeigen"
          onClick={() => los(() => post('/mail/oeffnen', { id: m.id }), 'In Outlook geöffnet')}>
          <ExternalLink size={17} /><MailTitel m={m} />
        </button>
      ) : <div className="mail-betreff" style={{ cursor: 'default' }}><MailTitel m={m} /></div>}
      <div className="mail-meta">Betreff: {m.betreff} · {datumText(m.datum)}{m.postfach ? ` · ${m.postfach}` : ''}</div>
      {m.zusammenfassung && <div className="mail-meta" style={{ marginTop: 2 }}>{m.zusammenfassung}</div>}
      {m.status !== 'offen' && offeneAufgaben.length > 0 && (
        <div className="zeile-zwischen" style={{ marginTop: 8 }}>
          <span className="sehr-leise">Die Mail wurde inzwischen beantwortet – sind die Aufgaben erledigt?</span>
          <Knopf className="klein" icon={CheckCheck} laeuft={laeuft} onClick={async () => { await los(() => post('/mail/aufgaben_erledigt', { id: m.id })); geaendert() }}>Aufgaben erledigt</Knopf>
        </div>
      )}
      <div style={{ marginTop: 12 }}>
        <Knopf className="klein" icon={Sparkles} onClick={() => setOffen(!offen)}>{offen ? 'Zuklappen' : 'Verlauf, Details und Antwort'}</Knopf>
      </div>
      {offen && <MailDetails m={m} info={info} geaendert={geaendert} />}
    </Karte>
  )
}

// ---------------------------------------------------------------------------
//  Seite
// ---------------------------------------------------------------------------
export default function Mails() {
  const { farbe } = useThema()
  const [info, setInfo] = useState(null)
  const [liste, setListe] = useState(null)
  const [laden_, los] = useAktion()
  const [bereich, setBereich] = useState(null)
  const [nurDran, setNurDran] = useState(false)
  const [kats, setKats] = useState([])
  const [params, setParams] = useSearchParams()
  const fokus = params.get('fokus')
  const autoGeladen = useRef(false)

  const listeLaden = useCallback(async () => { try { setListe(await get('/mail/liste')) } catch (e) { /* später */ } }, [])
  useEffect(() => { get('/mail/info').then(setInfo); listeLaden() }, [listeLaden])
  useEffect(() => {
    if (!liste?.ki?.laeuft) return undefined
    const t = setInterval(listeLaden, 2000)
    return () => clearInterval(t)
  }, [liste?.ki?.laeuft, listeLaden])
  useEffect(() => {
    if (liste && !bereich && liste.bereiche.length) setBereich(liste.bereiche[0].key)
  }, [liste, bereich])

  const laden = async (o) => {
    const r = await los(() => (o.quelle === 'outlook' ? post('/mail/laden', o)
      : hochladen('/mail/laden_dateien', { dateien: o.dateien, neu_einordnen: o.neu_einordnen ? 'true' : 'false' })))
    if (r) { setListe(r); setBereich(r.bereiche[0]?.key || null) }
  }

  // Von der Startseite angeklickt: Mail anzeigen, bei Bedarf Outlook verbinden und laden
  useEffect(() => {
    if (!fokus || !info || !liste || autoGeladen.current) return
    const da = liste.bereiche.some((b) => b.mails.some((m) => m.id === fokus))
    if (da || !info.outlook) return
    autoGeladen.current = true
    ;(async () => {
      let pf = info.postfaecher
      if (!pf) { pf = await los(() => post('/mail/verbinden')); if (pf) setInfo((i) => ({ ...i, postfaecher: pf })) }
      if (pf) await laden({ quelle: 'outlook', tage: 14, anzahl: 60, unterordner: false, neu_einordnen: false })
    })()
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [fokus, info, liste])

  const alleMails = liste ? liste.bereiche.flatMap((b) => b.mails) : []
  const fokusMail = fokus ? alleMails.find((m) => m.id === fokus) : null
  const aktiv = liste?.bereiche.find((b) => b.key === bereich) || liste?.bereiche[0]
  const kategorien = aktiv ? [...new Set(aktiv.mails.map((m) => m.kategorie))] : []
  const gezeigt = aktiv ? aktiv.mails.filter((m) => (!nurDran || m.dran) && (!kats.length || kats.includes(m.kategorie)) && m.id !== fokus) : []

  return (
    <div>
      <Kopf titel="Mail-Assistent" icon={Mail} farbe={farbe('mail')}
        text="Mailverläufe im Zusammenhang einordnen (WEP, Artikeleröffnung, Kundenanfrage …, wer ist dran?), Aufgaben mit Fristen erkennen, Anhänge auswerten und Antworten vorschlagen – gesendet wird nie automatisch." />
      {fokus && info && (
            <Karte style={{ borderColor: 'var(--akzent)', marginBottom: 18 }}>
              <div className="zeile-zwischen">
                <div className="karte-titel"><Pin size={18} style={{ color: 'var(--akzent-text)' }} />Von der Startseite geöffnet</div>
                <Knopf art="leise" className="klein" icon={X} onClick={() => { params.delete('fokus'); setParams(params) }}>Schliessen</Knopf>
              </div>
              {fokusMail ? <div style={{ marginTop: 12 }}><MailKarte m={fokusMail} info={info} geaendert={listeLaden} offen /></div>
                : (laden_ || !liste?.geladen) && info.outlook ? <Laedt text="Mail wird gesucht (Outlook wird gelesen) …" />
                  : <Hinweis>Diese Mail ist nicht in den geladenen Mails (älter oder in einem anderen Ordner). Erhöhe den Zeitraum und lade neu – oder öffne sie direkt in Outlook.</Hinweis>}
            </Karte>
          )}
      <AutoKarte />
      {liste?.geladen && liste.stand && (
        <Karte style={{ marginTop: 18 }}>
          <div className="zeile-zwischen">
            <div>
              <div className="karte-titel"><Clock size={20} style={{ color: 'var(--akzent-text)' }} />Stand vom {datumText(liste.stand.zeit)}</div>
              <div className="karte-unter">
                {liste.nur_gemerkt ? 'Aus dem letzten Abgleich gemerkt – du musst nicht neu synchronisieren.' : 'Zuletzt mit Outlook abgeglichen.'}
                {liste.stand.tage ? ` Zeitraum ${liste.stand.tage} Tag${liste.stand.tage === 1 ? '' : 'e'}, höchstens ${liste.stand.anzahl} Mails.` : ''}
              </div>
              {liste.neu_seit_stand > 0 && <div style={{ marginTop: 8 }}><Badge farbe="akzent" icon={Mail}>{liste.neu_seit_stand} neue Mail{liste.neu_seit_stand === 1 ? '' : 's'} seither (im Hintergrund schon eingeordnet)</Badge></div>}
            </div>
            {info?.outlook && <Knopf art="haupt" icon={RefreshCw} laeuft={laden_} title="Neue Mails holen. Bekannte Mails gehen nicht nochmals an die KI."
              onClick={async () => { const r = await los(() => post('/mail/aktualisieren')); if (r) setListe(r) }}>Aktualisieren</Knopf>}
          </div>
        </Karte>
      )}
      {info && (liste?.geladen
        ? <div style={{ marginTop: 14 }}><Klapp titel="Quelle, Postfach oder Zeitraum ändern" icon={Inbox}><QuelleKarte info={info} setInfo={setInfo} laden={laden} laeuft={laden_} /></Klapp></div>
        : <QuelleKarte info={info} setInfo={setInfo} laden={laden} laeuft={laden_} />)}
      {laden_ && <Karte><Laedt text="Mails werden gelesen und eingeordnet …" /><Balken unbestimmt /></Karte>}
      <div className="abstand" />
      {liste?.ki?.laeuft && (
        <Karte>
          <div className="zeile-zwischen">
            <span>Lokale KI ordnet im Hintergrund ein: <b>{liste.ki.erledigt} von {liste.ki.gesamt}</b>
              {liste.ki.aktuell ? ` · ${liste.ki.aktuell.slice(0, 60)}` : ''}{liste.ki.schnitt ? ` · Ø ${liste.ki.schnitt} s pro Mail` : ''}</span>
            <Knopf art="leise" className="klein" icon={StopCircle} onClick={() => post('/mail/ki_anhalten').then(listeLaden)}>KI anhalten</Knopf>
          </div>
          <div style={{ marginTop: 10 }}><Balken anteil={liste.ki.erledigt / Math.max(1, liste.ki.gesamt)} /></div>
        </Karte>
      )}
      {liste?.warnung && <Hinweis art="warnung">{liste.warnung}</Hinweis>}
      {liste?.ki?.fehler && <Hinweis art="warnung">KI-Einordnung unterbrochen: {liste.ki.fehler}</Hinweis>}
      {liste?.ki_fehler && <Hinweis>Teilweise mit Regeln statt KI eingeordnet: {liste.ki_fehler}</Hinweis>}
      {liste && !liste.geladen && !laden_ && <Karte><Leer icon={Inbox}>Noch keine Mails geladen.</Leer></Karte>}
      {liste?.geladen && info && (
        <>
          <div className="abstand" />
          <Kennzahlen liste={[['Verläufe', liste.kennzahlen.verlaeufe], ['Du bist dran', liste.kennzahlen.dran, 'Verläufe, bei denen du antworten oder etwas tun musst'],
            ['Priorität hoch', liste.kennzahlen.hoch], ['Erkannte Aufgaben', liste.kennzahlen.aufgaben, 'Alle offenen Aufgaben: «Was steht an»']]} />
          {liste.dauer && <div className="sehr-leise" style={{ marginTop: -10, marginBottom: 16 }}>⏱ {liste.dauer}</div>}
          <Reiter reiter={liste.bereiche.map((b) => [b.key, `${b.name} (${b.mails.filter((m) => m.dran).length} für dich)`, Inbox])}
            aktiv={aktiv?.key} onChange={(k) => { setBereich(k); setKats([]) }} />
          <div className="zeile-zwischen" style={{ marginBottom: 14 }}>
            <Schalter an={nurDran} onChange={setNurDran}>Nur wo ich dran bin</Schalter>
            {kategorien.length > 1 && <Pillen optionen={kategorien} gewaehlt={kats} onChange={setKats} />}
          </div>
          {!gezeigt.length && <div className="sehr-leise">Keine Mails mit diesem Filter.</div>}
          {gezeigt.map((m) => <MailKarte key={m.id} m={m} info={info} geaendert={listeLaden} />)}
        </>
      )}
    </div>
  )
}
