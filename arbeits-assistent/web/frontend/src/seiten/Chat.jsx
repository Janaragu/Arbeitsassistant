// Startseite: ein Feld für alles. Links das Gespräch, rechts das Ergebnis. Solange noch nichts da ist, stehen hier dein Tag,
// Beispielsätze und zwei Karten («Was steht an», «Trends»; welche, stellt jede Person selbst ein).
import { Suspense, lazy, useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { ArrowUp, Check, ClipboardPaste, Paperclip, Plus, Square, Volume2 } from 'lucide-react'
import { get } from '../api'
import Ergebnis from '../Ergebnis'
import { Becken, platsch } from '../fluss'
import { abbrechen, anhangWeg, chatOffen, dateienAus, dateienNehmen, neuesGespraech, senden, tafelZeigen, textSetzen, useGespraech } from '../gespraech'
import Nachricht, { Du } from '../Nachricht'
import { useProfil, wenigBewegung } from '../profil'
import StartKarten from '../StartKarten'
import Tagesbild from '../Tagesbild'
import { fristSatz, mailTitelText, tagesSatz } from '../texte'
import { istMail } from '../teile'
import { Hinweis, Karte, KartenTitel, Knopf, Md, useAblage, useDaten, useMeldung, useMerken } from '../ui'
import { useVorlesen } from '../vorlesen'
import { welle } from '../wasser'
import { DateiChip, KiZeichen } from '../Zeichen'

// Liegt eine Tabelle in der Zwischenablage (aus Mail, MPT oder Excel)? Eine einzelne Zelle ist keine.
const istTabelle = (html, text) => {
  const zeilen = (text || '').split(/\r?\n/).filter((z) => z.trim())
  return zeilen.length >= 2 && (zeilen.filter((z) => z.includes('\t')).length >= 2 || /<table[\s>]/i.test(html || '') && text.includes('\t'))
}
const nurBilder = (daten) => [...(daten?.items || [])].filter((i) => i.kind === 'file').map((i) => i.getAsFile()).filter(Boolean)
  .map((f, i) => (f.name && f.name !== 'image.png' ? f : new File([f], `Screenshot${i ? ` ${i + 1}` : ''}.png`, { type: f.type })))

// ---------------------------------------------------------------------------
//  Begrüssung
// ---------------------------------------------------------------------------
const EigenerHeld = lazy(() => import('../helden')), EIGENE = ['einfach', 'produktiv']          // diese Designs beginnen mit der nächsten Aufgabe

function Held({ d, neu, arbeitet, stil }) {
  const vorlesen = useVorlesen()
  const stunde = new Date().getHours()
  const gruss = `${stunde < 11 ? 'Guten Morgen' : stunde < 17 ? 'Guten Tag' : 'Guten Abend'}${d?.name ? `, ${d.name.split(' ')[0]}` : ''}`
  const heute = d?.heute_faellig || [], erledigt = d?.erledigt_heute || 0
  const satz = d ? tagesSatz({ dringend: heute.length, ueberfaellig: d.ueberfaellig, erledigt }) : ' '
  const ueberblick = () => (vorlesen.spricht ? vorlesen.stop() : vorlesen.los([`${gruss}.`, satz,
    ...heute.slice(0, 5).map((a, i) => `${i + 1}. ${istMail(a) ? `${mailTitelText(a).replace(/\s*[–·]\s*/g, ', ')}: ` : ''}${a.text}, ${fristSatz(a.frist).replace(/^(überfällig) seit.*/, '$1')}.`)]))
  if (d && EIGENE.includes(stil)) return <Suspense fallback={<div className="held" />}><EigenerHeld {...{ stil, d, neu, gruss, satz }} /></Suspense>
  return (
    <section className="held" aria-label="Dein Tag">
      <Tagesbild gesamt={heute.length + erledigt} fertig={erledigt} denkt={arbeitet} groesse={132} d={d} />
      <div className="held-text">
        <h1 className="gruss">{gruss}</h1>
        <p className="gruss-satz">{satz}{erledigt > 0 && heute.length > 0 && <span className="geschafft"> {erledigt} {erledigt === 1 ? 'ist' : 'sind'} schon erledigt.</span>}
          {vorlesen.da && d && <Knopf className="klein" art="leise" icon={vorlesen.spricht ? Square : Volume2} title={vorlesen.spricht ? 'Vorlesen stoppen' : 'Vorlesen'} onClick={ueberblick} />}</p>
        {stil === 'effizient' && <p className="tasten-hinweis nur-maus"><span><kbd>1</kbd> bis <kbd>9</kbd>abhaken</span><span><kbd>W</kbd><kbd>R</kbd>Seite öffnen</span><span><kbd>Leertaste</kbd>schreiben</span></p>}
      </div>
    </section>
  )
}

// Beim ersten Mal: was noch einzurichten ist
function ErsteSchritte({ e }) {
  const [weg, setWeg] = useMerken('erste_schritte_weg', '')
  const [gesehen, setGesehen] = useMerken('anzeige_gesehen', '')
  const nav = useNavigate()
  const schritte = [
    [e.name, 'Deinen Namen eintragen', 'Damit dich der Assistent mit Namen begrüsst.', 'Eintragen', () => nav('/einstellungen?bereich=ich')],
    [e.pms, 'Deine PMs erfassen', 'Dann ordnet der Assistent Mails und Aufgaben von selbst zu.', 'Erfassen', () => nav('/einstellungen?bereich=pms')],
    ...(e.outlook ? [[e.mails, 'Mails aus Outlook holen', 'Der Assistent zeigt danach, wo du dran bist.', 'Zu den Mails', () => nav('/mails')]] : []),
    [!!gesehen, 'Dein Aussehen wählen', 'Elf Designs, deine Farbe und die Schriftgrösse, die für deine Augen angenehm ist.', 'Auswählen', () => { setGesehen('1'); window.dispatchEvent(new Event('aussehen-oeffnen')) }],
  ]
  const offen = schritte.filter(([fertig]) => !fertig)
  if (weg || !offen.length) return null
  if (offen.length === 1) {                            // fast fertig: eine Zeile genügt
    const [, titel, text, knopf, los] = offen[0]
    return <Hinweis titel={`${titel}.`} rechts={<div className="zeile"><Knopf className="klein" onClick={los}>{knopf}</Knopf><Knopf className="klein" art="leise" onClick={() => setWeg('1')}>Ausblenden</Knopf></div>}>{text}</Hinweis>
  }
  return (
    <Karte als="section">
      <KartenTitel unter="Dauert zwei Minuten. Du kannst alles später noch ändern." rechts={<Knopf art="leise" onClick={() => setWeg('1')}>Ausblenden</Knopf>}>Willkommen! So richtest du dich ein</KartenTitel>
      <ol className="erste-schritte">
        {schritte.map(([fertig, titel, text, knopf, los], i) => (
          <li key={titel} className={fertig ? 'fertig' : ''}>
            <span className="stand" aria-hidden="true">{fertig ? <Check size={17} strokeWidth={3} /> : i + 1}</span>
            <div><b>{titel}</b><small>{text}</small></div>
            {fertig ? <span className="sehr-leise">Erledigt</span> : <Knopf className="klein" onClick={los}>{knopf}</Knopf>}
          </li>
        ))}
      </ol>
    </Karte>
  )
}

// ---------------------------------------------------------------------------
//  Das Feld: schreiben, Dateien hineinziehen, Tabellen und Bilder einfügen
// ---------------------------------------------------------------------------
function Eingabe({ g, ref_: feld, leer, platzhalter, drueber }) {
  const { text, anhang, satz, wahl, arbeit } = g
  const datei = useRef(null), huelle = useRef(null)
  const melden = useMeldung()
  const [lang, kurz] = platzhalter, [passt, setPasst] = useState(true)          // der ganze Hinweis nur, wenn er auf eine Zeile passt
  useEffect(() => {
    const messen = () => setPasst(feld.current.clientWidth / parseFloat(getComputedStyle(document.documentElement).fontSize) > lang.length * (leer ? 0.6 : 0.52) + 2.4)
    const o = new ResizeObserver(messen); o.observe(feld.current); messen()
    return () => o.disconnect()
  }, [lang, leer, feld])
  useLayoutEffect(() => {                              // das Feld wächst mit dem Text
    const el = feld.current
    el.style.height = 'auto'; el.style.height = `${Math.min(el.scrollHeight, window.innerHeight * 0.36)}px`
  }, [text, leer, feld])
  // Neue Dateien: Das Wasser schwappt
  const anzahl = useRef(anhang.length)
  useEffect(() => { if (anhang.length > anzahl.current) { const r = huelle.current.getBoundingClientRect(); platsch(huelle.current, r.left + r.width * 0.2) } anzahl.current = anhang.length }, [anhang.length])
  const abschicken = (e) => { e?.preventDefault(); if (!arbeit) senden() }
  const einfuegen = async () => {
    try {
      const teile = await navigator.clipboard.read()
      let html = '', roh = ''
      const bilder = []
      for (const t of teile) {
        for (const art of t.types) {
          if (art.startsWith('image/')) bilder.push(new File([await t.getType(art)], 'Screenshot.png', { type: art }))
          else if (art === 'text/html') html = await (await t.getType(art)).text()
          else if (art === 'text/plain') roh = await (await t.getType(art)).text()
        }
      }
      if (istTabelle(html, roh)) senden({ text, tabelle: { html, text: roh } })
      else if (roh.trim()) { textSetzen(text ? `${text} ${roh}` : roh); feld.current?.focus() } else if (bilder.length) dateienNehmen(bilder)
      else melden('In der Zwischenablage ist nichts, was ich brauchen kann. Kopier zuerst eine Tabelle, einen Text oder ein Bild.', 'info')
    } catch (e) { feld.current?.focus(); melden('Klick ins Feld und drück Strg + V, dann füge ich es ein.', 'info') }
  }
  return (
    <div className={`eingabe-huelle ${drueber ? 'drueber' : ''}`}>
      <form className="eingabe" ref={huelle} onSubmit={abschicken} onClick={(e) => { if (e.target === e.currentTarget) feld.current?.focus() }}>
        <Becken pegel={drueber ? 0.62 : anhang.length ? 0.32 : leer ? 0.17 : 0.15} unruhig={!!arbeit || anhang.some((a) => a.laeuft)} />
        {anhang.length > 0 && <div className="anhang">{anhang.map((d) => <DateiChip key={d.s} {...d} weg={() => anhangWeg(d.s)} />)}</div>}
        <label htmlFor="eingabe" className="nur-vorlesen">Frage, Auftrag oder Datei</label>
        <textarea id="eingabe" ref={feld} rows={1} value={text} placeholder={passt ? lang : kurz} autoComplete="off" onChange={(e) => textSetzen(e.target.value)}
          onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) abschicken(e) }} />
        <div className="eingabe-fuss">
          <button type="button" className="still" onClick={() => datei.current.click()} title="Dateien auswählen"><Paperclip size={20} aria-hidden="true" /><span className="txt">Datei</span></button>
          <button type="button" className="still" onClick={einfuegen} title="Kopierte Tabelle, Text oder Bild einfügen (Strg + V)"><ClipboardPaste size={20} aria-hidden="true" /><span className="txt">Einfügen</span></button>
          {arbeit ? <button type="button" className="senden stopp" onClick={abbrechen} aria-label="Abbrechen" title="Abbrechen"><Square size={17} fill="currentColor" aria-hidden="true" /></button>
            : <button type="submit" className="senden" aria-label="Senden" title="Senden (Enter)" disabled={!text.trim() && !anhang.length}><ArrowUp size={24} strokeWidth={2.6} aria-hidden="true" /></button>}
        </div>
        <input ref={datei} type="file" multiple hidden tabIndex={-1} onChange={(e) => { dateienNehmen(e.target.files); e.target.value = ''; feld.current?.focus() }} />
      </form>
      {anhang.length > 0 && !arbeit && (satz || wahl.length > 0) && (
        <div className="anhang-wahl" role="status">
          <p>{satz}{wahl.length > 0 && ' Was soll ich damit machen?'}</p>
          <div className="knopfreihe">{wahl.map((k, i) => <Knopf key={k.key} art={i ? undefined : 'haupt'} onClick={() => senden({ name: k.name, aktion: { werkzeug: k.key, mitAnhang: true, werte: text.trim() ? { text: text.trim() } : {} } })}>{k.name}</Knopf>)}</div>
        </div>
      )}
    </div>
  )
}

function Beispiele({ d, feld }) {
  const { einstellungen: { start } } = useProfil()
  const los = (s) => { if (s.anfang) { textSetzen(s.anfang); feld.current?.focus() } else senden({ text: s.frage || s.name }) }
  const saetze = [...start.chips, { name: 'Mach aus einer Preisliste ein Excel' }, { name: 'Was ist teurer geworden?' }, { name: 'Mach Folien aus meinen Zahlen' },
    ...(d?.beispiel_hersteller ? [{ name: `Wer ist für ${d.beispiel_hersteller} zuständig?` }] : []), ...(d?.outlook ? [{ name: 'Welche Mails warten auf mich?' }] : []), { name: 'Erinnere mich am Montag an …', anfang: 'Erinnere mich am Montag an ' }]
  return <div className="saetze">{saetze.slice(0, Math.max(6, start.chips.length + 3)).map((s, i) => <button key={`${s.name}${i}`} type="button" className="satz" title={s.frage && s.frage !== s.name ? s.frage : undefined} onClick={() => los(s)}>{s.name}</button>)}</div>
}

// ---------------------------------------------------------------------------
//  Während gearbeitet wird
// ---------------------------------------------------------------------------
function Arbeitet({ a }) {
  const text = a.zwischen?.text
  return (
    <div className="von-ki">
      <KiZeichen denkt anteil={a.anteil} />
      <div className="ki-text" role="status">{text ? <Md text={text} /> : <p className="arbeit-text">{a.text || 'Einen Moment'} …</p>}</div>
    </div>
  )
}

// Die Datei schwimmt, das Wasser steigt mit dem Fortschritt
function Wasserglas({ a }) {
  const { einstellungen: { aussehen: { stil } } } = useProfil()
  return (
    <section className="rechts tafel wasserglas" aria-hidden="true">
      <Becken pegel={0.24 + 0.4 * a.anteil} unruhig />
      <div className="boot"><DateiChip name={a.zwischen.datei.name} /></div>
      {stil !== 'fluessig' && <div className="balken"><i style={{ width: `${Math.round(100 * Math.max(0.06, a.anteil))}%` }} /></div>}
    </section>
  )
}

const FEDER = 'linear(0, .067, .212, .381, .542, .68, .79, .871, .929, .968, .991, 1.005, 1.011, 1.013, 1.011, 1.007, 1.003, 1)'

export default function Chat() {
  const g = useGespraech(), { verlauf, arbeit, tafel } = g
  const [d, neu] = useDaten(() => get('/start'), [], 'start')
  const feld = useRef(null), liste = useRef(null), stelle = useRef(null), lage = useRef(null)
  const [drueber, setDrueber] = useState(false)
  const ort = useLocation(), navigate = useNavigate()
  const { einstellungen: { aussehen: { stil } } } = useProfil()
  const leer = !verlauf.length && !arbeit, tasten = stil === 'effizient'
  const letzte = verlauf[verlauf.length - 1], gewaehlt = verlauf.find((m) => m.nr === tafel && m.ergebnis)
  const glas = !!arbeit?.zwischen?.datei

  useEffect(() => { document.title = 'Arbeits-Assistent' }, [])
  useEffect(chatOffen, [])
  useEffect(() => {
    if (tasten) { if (leer && !feld.current.value) feld.current.blur() }              // bei «Effizient» gehören die Tasten zuerst der Seite
    else if (matchMedia('(pointer: fine)').matches) feld.current.focus({ preventScroll: true })
  }, [leer, tasten])
  useEffect(() => { window.addEventListener('aufgaben-geaendert', neu); return () => window.removeEventListener('aufgaben-geaendert', neu) }, [neu])
  useAblage(useCallback((_, uebertragung) => { dateienAus(uebertragung).then(dateienNehmen); feld.current?.focus() }, []))

  // Eine Datei wird über das Fenster gezogen: Das Feld kommt ihr entgegen
  useEffect(() => {
    const schwebt = () => setDrueber(document.documentElement.classList.contains('datei-schwebt'))
    const faellt = (e) => { if ([...(e.dataTransfer?.types || [])].includes('Files')) welle(e.clientX, e.clientY, 2) }
    window.addEventListener('datei-schwebt', schwebt); window.addEventListener('drop', faellt)
    return () => { window.removeEventListener('datei-schwebt', schwebt); window.removeEventListener('drop', faellt) }
  }, [])
  // Einfügen geht überall auf der Seite: Bilder und Dateien, Tabellen, sonst normaler Text ins Feld
  useEffect(() => {
    const einfuegen = (e) => {
      const ziel = e.target, imFeld = ziel === feld.current, anderes = !imFeld && ['INPUT', 'TEXTAREA'].includes(ziel?.tagName)
      if (anderes || document.documentElement.classList.contains('fenster-offen')) return
      const html = e.clipboardData?.getData('text/html') || '', text = e.clipboardData?.getData('text/plain') || ''
      if (istTabelle(html, text)) { e.preventDefault(); senden({ tabelle: { html, text } }); return }
      const dateien = text.trim() ? [] : nurBilder(e.clipboardData)                 // aus Word und Excel kommt neben dem Text oft auch ein Bild mit
      if (dateien.length) { e.preventDefault(); dateienNehmen(dateien); return }
      if (!imFeld && text) { e.preventDefault(); textSetzen(`${feld.current.value}${text}`); feld.current.focus() }
    }
    window.addEventListener('paste', einfuegen)
    return () => window.removeEventListener('paste', einfuegen)
  }, [])
  // Frage aus der Suche (Strg+K) übernommen
  useEffect(() => {
    if (!ort.state?.frage) return
    navigate('/', { replace: true, state: null })
    senden({ text: ort.state.frage })
  }, [ort.state, navigate])

  // Neue Nachricht: Deine Frage kommt nach oben, damit du die Antwort von Anfang an liest
  useEffect(() => {
    const box = liste.current, frage = box && [...box.querySelectorAll('.von-dir')].pop()
    if (!frage) return
    if (box.scrollHeight > box.clientHeight + 4 && getComputedStyle(box).overflowY !== 'visible') box.scrollTo({ top: frage.offsetTop - 6, behavior: wenigBewegung() ? 'auto' : 'smooth' })
    else if (getComputedStyle(box).overflowY === 'visible') frage.scrollIntoView({ block: 'start', behavior: wenigBewegung() ? 'auto' : 'smooth' })
  }, [verlauf.length, tafel])
  // Vom Start ins Gespräch: Das Feld gleitet nach unten statt zu springen
  useLayoutEffect(() => {
    const el = stelle.current, r = el.getBoundingClientRect(), v = lage.current
    lage.current = { leer, r }
    if (!v || v.leer === leer || wenigBewegung() || !el.animate) return
    el.animate([{ transform: `translate(${v.r.left - r.left}px, ${v.r.top - r.top}px)` }, { transform: 'none' }], { duration: 560, easing: FEDER })
  })

  const platzhalter = leer ? ['Schreib, was du brauchst, oder zieh eine Datei hierher', 'Schreib, was du brauchst'] : letzte?.wartet_auf === 'datei' ? ['Zieh die Datei hierher', 'Zieh die Datei hierher'] : letzte?.wartet_auf === 'text' ? ['Füge den Text hier ein', 'Füge den Text hier ein'] : ['Schreib weiter oder zieh eine Datei hierher', 'Schreib weiter']
  return (
    <div className={`buehne chat ${leer ? 'start' : 'gespraech'} ${gewaehlt || glas ? 'mit-tafel' : ''}`}>
      <section className="links" aria-label="Chat">
        {leer ? <Held d={d} neu={neu} arbeitet={!!arbeit} stil={stil} /> : (
          <>
            <div className="verlauf-kopf"><button type="button" className="still" onClick={neuesGespraech}><Plus size={19} aria-hidden="true" />Neues Gespräch</button></div>
            <div className="verlauf" ref={liste} aria-live="polite" aria-label="Gespräch">
              {verlauf.map((m) => (m.du ? <Du key={m.nr} m={m} /> : <Nachricht key={m.nr} m={m} offen={gewaehlt === m} letzte={m === letzte} arbeitet={!!arbeit} />))}
              {arbeit && <Arbeitet a={arbeit} />}
            </div>
          </>
        )}
        <div className="eingabe-platz" ref={stelle}><Eingabe g={g} ref_={feld} leer={leer} platzhalter={platzhalter} drueber={drueber} /></div>
        {leer && !g.anhang.length && stil !== 'einfach' && <Beispiele d={d} feld={feld} />}
        {leer && d?.einrichten && <ErsteSchritte e={d.einrichten} />}
        {leer && stil !== 'einfach' && <StartKarten d={d} neu={neu} />}
      </section>
      {glas ? <Wasserglas a={arbeit} /> : gewaehlt && <Ergebnis key={gewaehlt.nr} m={gewaehlt} zu={() => tafelZeigen(null)} />}
    </div>
  )
}
