// Jahresgespräch ohne Excel: Angaben hier eintragen (oder aus Excel einfügen), die Folien entstehen daneben im Firmen-Design.
// Alles wird laufend als Entwurf gespeichert. Die ausgefüllte Eingabe-Excel geht weiterhin: einfach hineinziehen.
import { useCallback, useEffect, useRef, useState } from 'react'
import { ArrowLeft, CalendarClock, ChartNoAxesColumn, ChevronDown, Download, FileText, FolderOpen, Handshake, ImagePlus, Link2, Megaphone, Plus, Star, Table2, Trash2, UserRound, Warehouse, X } from 'lucide-react'
import { del, get, herunterladen, hochladen, post } from './api'
import { Geprueft, Lichtbild, Seite } from './pdf'
import { n, zahlText, zeitText } from './texte'
import { Ablage, Feld, Hinweis, Karte, KartenTitel, Knopf, Laedt, Schalter, Segmente, useAktion, useBleibt, useDaten, useFrage, useMeldung } from './ui'

const jahr = new Date().getFullYear()
const LEER = { Jahr: jahr, Datum: '', Teilnehmende: '', EV_Werte: [null, null, null, null, null], EV_Treiber: [], UG_Tabelle: [], HL1_Aktiv: 'Ja', HL2_Aktiv: 'Ja', HL3_Aktiv: 'Nein', DA_Aktiv: 'Ja', LG_Aktiv: 'Ja', MK_Aktiv: 'Ja', RB_Marketing: [] }

// Schweizer Schreibweise lesen und zeigen: «1'234.50», «1 234,5», «12%»
export function zahlLesen(t) {
  let s = String(t ?? '').replace(/[\s'’`]|CHF|Fr\.?|%/gi, '').replace(/[−–]/g, '-')
  if (!s) return null
  if (/,\d{1,2}$/.test(s) && !s.includes('.')) s = s.replace(',', '.')
  s = s.replace(/,/g, '')
  return /^-?\d*\.?\d+$/.test(s) ? Number(s) : undefined
}
const zahlZeigen = (v) => (v === null || v === undefined || v === '' ? '' : typeof v === 'number' ? zahlText(v) : String(v))
// Prozentwerte stehen in der Vorlage als 0.02 oder 2
const prozentZeigen = (v) => (typeof v !== 'number' ? v ?? '' : `${+(Math.abs(v) <= 1 ? v * 100 : v).toFixed(4)}`)

function Zahl({ wert, onChange, prozent, ...rest }) {
  const zeigen = prozent ? prozentZeigen : zahlZeigen
  const [t, setT] = useState(null)                             // nur solange man tippt
  const ungueltig = t !== null && zahlLesen(t) === undefined
  return <input className="feld zahl" inputMode="decimal" value={t ?? zeigen(wert)} aria-invalid={ungueltig || undefined} style={ungueltig ? { borderColor: 'var(--rot)' } : undefined}
    onFocus={(e) => { setT(zeigen(wert)); setTimeout(() => e.target.select?.(), 0) }}
    onChange={(e) => { setT(e.target.value); const z = zahlLesen(e.target.value); if (z !== undefined) onChange(prozent && z !== null ? z / 100 : z) }} onBlur={() => setT(null)} {...rest} />
}

// Tabelle mit Namen und Zahlen. Kopierte Zeilen aus Excel (Strg+V) füllen sie auf einmal.
function Reihen({ kopf, zeilen, setZeilen, felder, neu = 'Zeile hinzufügen', platz = [], max = 14 }) {
  const l = zeilen?.length ? zeilen : [felder.map(() => null)]
  const setzen = (i, j, v) => setZeilen(l.map((z, k) => (k === i ? felder.map((_, m) => (m === j ? v : z[m] ?? null)) : z)))
  const einfuegen = (e, i, j) => {
    const text = e.clipboardData.getData('text/plain')
    if (!/[\t\n]/.test(text.trim())) return
    e.preventDefault()
    const neue = text.replace(/\r/g, '').split('\n').filter((z) => z.trim()).map((z) => z.split('\t'))
    const aus = l.map((z) => [...z])
    neue.forEach((z, a) => { aus[i + a] = felder.map((art, m) => { const roh = m >= j ? z[m - j] : undefined; if (roh === undefined) return aus[i + a]?.[m] ?? null; if (art === 'text') return roh.trim(); const x = zahlLesen(roh); return x === undefined ? null : art === 'prozent' && x !== null ? x / 100 : x }) })
    setZeilen(aus.filter((z) => z.some((x) => x !== null && x !== '')).slice(0, max))
  }
  return (
    <div className="jg-tabelle" style={{ '--n': felder.length - 1 }}>
      <div className="jg-reihe kopf-reihe" aria-hidden="true">{kopf.map((k) => <span key={k}>{k}</span>)}</div>
      {l.map((z, i) => (
        <div key={i} className="jg-reihe" onPaste={(e) => einfuegen(e, i, [...e.currentTarget.querySelectorAll('input')].indexOf(e.target))}>
          {felder.map((art, j) => (art === 'text' ? <input key={j} className="feld" value={z[j] ?? ''} placeholder={platz[j]} aria-label={`${kopf[j]}, Zeile ${i + 1}`} onChange={(e) => setzen(i, j, e.target.value)} />
            : <Zahl key={j} wert={z[j]} prozent={art === 'prozent'} aria-label={`${kopf[j]}, Zeile ${i + 1}`} onChange={(v) => setzen(i, j, v)} />))}
          <Knopf className="klein" art="leise" icon={X} title="Zeile entfernen" onClick={() => setZeilen(l.filter((_, k) => k !== i))} />
        </div>
      ))}
      {l.length < max && <Knopf className="klein" art="leise" icon={Plus} style={{ justifySelf: 'start' }} onClick={() => setZeilen([...l, felder.map(() => null)])}>{neu}</Knopf>}
    </div>
  )
}

const Punkte = ({ titel, wert, onChange, platz, zeilen = 3 }) => <Feld titel={titel} hilfe="Eine Zeile pro Punkt"><textarea className="feld" rows={zeilen} value={(wert || []).filter((x) => x !== null).join('\n')} placeholder={platz} onChange={(e) => onChange(e.target.value.split('\n'))} /></Feld>

// Bild oder Excel für eine Folie: ziehen, wählen oder mit Strg+V
function BildFeld({ name, unter, datei, laden, weg }) {
  const eingabe = useRef(null)
  const [drueber, setDrueber] = useState(false)
  const url = datei?.url
  return (
    <div className={`jg-bild ${drueber ? 'drueber' : ''}`} tabIndex={0} role="group" aria-label={name} onDragOver={(e) => { e.preventDefault(); setDrueber(true) }} onDragLeave={() => setDrueber(false)}
      onDrop={(e) => { e.preventDefault(); setDrueber(false); if (e.dataTransfer.files[0]) laden(e.dataTransfer.files[0]) }}
      onPaste={(e) => { const b = [...e.clipboardData.items].find((x) => x.type.startsWith('image/')); if (b) { e.preventDefault(); laden(new File([b.getAsFile()], 'Zwischenablage.png', { type: 'image/png' })) } }}>
      {url ? <img src={url} alt="" /> : <span className="ic" aria-hidden="true">{datei?.tabelle ? <Table2 size={22} /> : <ImagePlus size={22} />}</span>}
      <div><b>{name}</b><small title={datei?.name}>{datei ? datei.name : unter}</small></div>
      {datei ? <Knopf className="klein" art="leise" icon={X} title={`${name} entfernen`} onClick={weg} /> : <Knopf className="klein" onClick={() => eingabe.current.click()}>Wählen</Knopf>}
      <input ref={eingabe} type="file" hidden accept=".png,.jpg,.jpeg,.webp,.xlsx,.xlsm,.csv" onChange={(e) => { if (e.target.files[0]) laden(e.target.files[0]); e.target.value = '' }} />
    </div>
  )
}

function Teil({ nr, icon: Icon, titel, fertig, offen, setOffen, an, setAn, children }) {
  return (
    <section className={`klapp ${offen ? 'offen' : ''}`} aria-label={titel}>
      <button type="button" aria-expanded={offen} onClick={() => setOffen(offen ? null : nr)}><Icon size={21} aria-hidden="true" /><span className="klapp-titel">{titel}<small>{an === false ? 'kommt nicht in die Präsentation' : fertig}</small></span><ChevronDown className="pfeil" size={20} aria-hidden="true" /></button>
      {offen && <div className="klapp-inhalt spalte" style={{ gap: '1.1rem' }}>{setAn && <Schalter an={an} onChange={setAn}>In die Präsentation aufnehmen</Schalter>}{an !== false && children}</div>}
    </section>
  )
}

function Fruehere({ laden, stand }) {
  const [liste, neu] = useDaten(() => get('/praesentation/jg/entwuerfe'), [stand])
  const [auf, setAuf] = useState(false)
  const [, los] = useAktion()
  const andere = (liste || []).filter((x) => x.key !== stand)
  if (!andere.length) return null
  return (
    <Karte>
      <KartenTitel icon={FolderOpen} unter="Wird laufend gespeichert, nur auf diesem Laptop.">Angefangene und frühere</KartenTitel>
      <div className="notizen">{andere.slice(0, auf ? 60 : 4).map((x) => (
        <div key={x.key} className="notiz"><div className="waechst"><b>{x.titel}</b> <span className="sehr-leise">{zeitText(x.geaendert)}</span></div>
          <div className="zeile"><Knopf className="klein" onClick={async () => { const e = await los(() => get(`/praesentation/jg/entwurf/${encodeURIComponent(x.key)}`)); if (e) laden(e.daten) }}>Öffnen</Knopf>
            <Knopf className="klein" art="leise" icon={Trash2} title="Löschen" onClick={async () => { if (await los(() => del(`/praesentation/jg/entwurf/${encodeURIComponent(x.key)}`), 'Gelöscht')) neu() }} /></div></div>))}</div>
      {andere.length > 4 && !auf && <Knopf className="klein" art="leise" onClick={() => setAuf(true)}>Alle {andere.length} zeigen</Knopf>}
    </Karte>
  )
}

function MusterFehlt({ neuInfo }) {
  const [laeuft, los] = useAktion()
  return (
    <Karte>
      <KartenTitel icon={FileText} unter="Einmalig: Zieh ein fertiges Jahresgespräch als PowerPoint hinein (mit allen 17 Folien). Von dort kommen Design, Bilder und Aufbau.">Zuerst die Muster-Präsentation</KartenTitel>
      <Ablage typen={['pptx']} laeuft={laeuft} text="Fertiges Jahresgespräch hierher ziehen" unter="Bleibt nur auf diesem Laptop." onDateien={async ([datei]) => { if (await los(() => hochladen('/praesentation/muster', { datei }), 'Muster gespeichert')) neuInfo() }} />
    </Karte>
  )
}

export default function Jahresgespraech({ info, neuInfo, zurueck }) {
  const [jg, setJg] = useBleibt('jg-daten', null)
  const [erg, setErg] = useBleibt('jg-ergebnis', null)
  const [art, setArt] = useBleibt('jg-diagramme', 'genau')
  const [offen, setOffen] = useState(1)
  const [baut, setBaut] = useState(false)
  const [gross, setGross] = useState(null)
  const [laeuft, los] = useAktion()
  const melden = useMeldung(), fragen = useFrage()
  const d = { ...LEER, ...(jg?.daten || {}) }, dateien = jg?.dateien || {}
  const setzen = useCallback((x) => setJg((a) => ({ dateien: {}, ...a, daten: { ...LEER, ...(a?.daten || {}), ...x } })), [setJg])
  const J = Number(d.Jahr) || jahr
  const bereit = info?.muster && String(d.Lieferant || '').trim() && /^\d{4}$/.test(String(d.Jahr))
  const sig = JSON.stringify([d, Object.entries(dateien).map(([k, x]) => [k, x.id]), art])
  const nr = useRef(0), gebaut = useRef(erg?.sig)

  useEffect(() => {                                            // Entwurf sichern
    if (!String(d.Lieferant || '').trim()) return undefined
    const t = setTimeout(() => post('/praesentation/jg/entwurf', { daten: d }).catch(() => {}), 1200)
    return () => clearTimeout(t)
  }, [sig]) // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {                                            // Folien nachziehen
    if (!bereit || gebaut.current === sig) return undefined
    const t = setTimeout(async () => {
      const meine = ++nr.current
      setBaut(true)
      try {
        const r = await post('/praesentation/jg/bauen', { daten: d, dateien: Object.fromEntries(Object.entries(dateien).map(([k, x]) => [k, x.id])), diagramme: art })
        if (meine === nr.current) { gebaut.current = sig; setErg({ ...r, sig }) }
      } catch (e) { if (meine === nr.current) { gebaut.current = sig; melden(e.message, 'fehler') } } finally { if (meine === nr.current) setBaut(false) }
    }, erg ? 700 : 50)
    return () => clearTimeout(t)
  }, [sig, bereit]) // eslint-disable-line react-hooks/exhaustive-deps

  const dateiLaden = async (feld, datei) => {
    const r = await los(() => hochladen('/praesentation/jg/datei', { datei, feld }))
    if (!r) return
    if (!r.feld) { melden(`Zu welcher Folie gehört «${r.name}»? Zieh die Datei direkt auf das passende Feld.`, 'info'); return }
    setJg((a) => ({ ...a, daten: a?.daten || {}, dateien: { ...(a?.dateien || {}), [r.feld]: { id: r.id, name: r.name, tabelle: r.tabelle, url: r.tabelle ? null : URL.createObjectURL(datei) } } }))
  }
  const allgemein = async (liste) => {                         // oben hineingezogen: Eingabe-Excel oder Bilder
    for (const datei of liste) {
      if (/\.xlsx?m?$/i.test(datei.name)) {
        const r = await los(() => hochladen('/praesentation/plan', { datei }))
        if (r?.art === 'jg') { setzen(r.daten); melden('Angaben aus der Excel übernommen') } else if (r) await dateiLaden('', datei)
      } else await dateiLaden('', datei)
    }
  }
  const bild = (feld, name, unter) => <BildFeld name={name} unter={unter} datei={dateien[feld]} laden={(f) => dateiLaden(feld, f)} weg={() => setJg((a) => { const x = { ...a.dateien }; delete x[feld]; return { ...a, dateien: x } })} />
  // Vorschau zur Folie rollen, an der man gerade arbeitet
  const vorschau = useRef(null)
  useEffect(() => {
    const suche = { 1: /^Alltron x/, 2: /^Einkaufsvolumen/, 3: /^Umsatzentwicklung/, 4: /^Highlights/, 5: /^Datenanbindung/, 6: /^Lager/, 7: /Marketing/, 8: /^Rahmenbedingungen/ }[offen]
    const i = suche && erg ? erg.folien.findIndex((f) => suche.test(f.titel)) : -1, el = vorschau.current?.children[i]
    if (el) vorschau.current.scrollTo({ top: el.offsetTop - vorschau.current.offsetTop - 6, behavior: 'smooth' })
  }, [offen, erg?.folien.length]) // eslint-disable-line react-hooks/exhaustive-deps
  const zahlen = (l) => (l || []).filter((z) => z.some((x) => x !== null && x !== ''))
  const an = (k) => String(d[k] ?? 'Ja').toLowerCase() !== 'nein'
  const teil = (k, x) => ({ nr: k, offen: offen === k, setOffen, ...x })
  const feld = (name, titel, x = {}) => <Feld titel={titel} hilfe={x.hilfe}><input className="feld" value={d[name] ?? ''} placeholder={x.platz} onChange={(e) => setzen({ [name]: e.target.value })} /></Feld>
  const highlight = (k) => (
    <div key={k} className="kasten-karte spalte">
      <Schalter an={d[`HL${k}_Aktiv`] === 'Ja'} onChange={(x) => setzen({ [`HL${k}_Aktiv`]: x ? 'Ja' : 'Nein' })}><b>{d[`HL${k}_Titel`] || `Highlight ${k}`}</b></Schalter>
      {d[`HL${k}_Aktiv`] === 'Ja' && <>
        <div className="raster raster-2">{feld(`HL${k}_Titel`, 'Folientitel', { platz: 'z.B. Serie Luma' })}{feld(`HL${k}_Untertitel`, 'Satz darunter', { platz: 'leer: wird berechnet' })}</div>
        <Reihen kopf={['Bezeichnung', `${J} CHF`, `${J - 1} CHF`]} felder={['text', 'zahl', 'zahl']} zeilen={d[`HL${k}_Tabelle`]} setZeilen={(z) => setzen({ [`HL${k}_Tabelle`]: z })} />
      </>}
    </div>
  )
  const laden = (was, text) => los(() => herunterladen('/praesentation/datei', { token: erg.token, art: was }, erg.name), text)

  if (!info) return <Laedt />
  if (!info.muster) return <div className="stapel"><div><Knopf icon={ArrowLeft} onClick={zurueck}>Zurück</Knopf></div><MusterFehlt neuInfo={neuInfo} /></div>
  return (
    <div className="stapel">
      <div className="zeile"><Knopf icon={ArrowLeft} onClick={zurueck}>Zurück</Knopf>
        {jg && <Knopf art="leise" onClick={async () => { if (await fragen({ titel: 'Neues Jahresgespräch beginnen?', text: 'Das jetzige bleibt unter «Angefangene und frühere» gespeichert.', ja: 'Neu beginnen' })) { setJg(null); setErg(null); gebaut.current = null; setOffen(1) } }}>Neues beginnen</Knopf>}</div>
      <div className="werkbank jg">
        <div className="stapel" style={{ gap: '.7rem' }}>
          <Ablage typen={['xlsx', 'xlsm', 'csv', 'png', 'jpg', 'jpeg', 'webp']} mehrere kompakt onDateien={allgemein} text="Schon ausgefüllte Eingabe-Excel oder Bilder hierher ziehen" unter="Oder unten direkt eintragen. Zeilen aus Excel kannst du kopieren und in jede Tabelle einfügen." />
          <Teil {...teil(1, { icon: UserRound, titel: 'Lieferant und Gespräch', fertig: d.Lieferant ? `${d.Lieferant}, ${d.Jahr}` : 'damit geht es los' })}>
            <div className="raster raster-2">{feld('Lieferant', 'Lieferant')}<Feld titel="Gesprächsjahr" hilfe={`Vergleich mit ${J - 1}, Planung ${J + 1}`}><input className="feld" inputMode="numeric" value={d.Jahr ?? ''} onChange={(e) => setzen({ Jahr: e.target.value.replace(/\D/g, '').slice(0, 4) })} /></Feld>
              <Feld titel="Datum des Gesprächs"><input className="feld" type="date" value={d.Datum || ''} onChange={(e) => setzen({ Datum: e.target.value })} /></Feld>
              <Feld titel="Teilnehmende von uns" hilfe="Mit Komma trennen"><input className="feld" value={String(d.Teilnehmende || '').replace(/\s*\|\s*/g, ', ')} onChange={(e) => setzen({ Teilnehmende: e.target.value.replace(/\s*,\s*/g, ' | ') })} /></Feld></div>
            {bild('Logo', 'Logo des Lieferanten', 'PNG oder JPG, freiwillig')}
          </Teil>
          <Teil {...teil(2, { icon: ChartNoAxesColumn, titel: 'Einkaufsvolumen', fertig: d.EV_Werte.some((x) => x !== null && x !== undefined) ? n(d.EV_Werte.filter((x) => x !== null && x !== undefined).length, 'Wert', 'Werte') : 'noch leer' })}>
            <div className="raster raster-filter">{[`${J - 2}`, `${J - 1}`, `${J} bis heute`, `${J} Hochrechnung`, `${J + 1} Ziel (Forecast)`].map((name, i) => <Feld key={name} titel={name}><Zahl wert={d.EV_Werte[i]} onChange={(v) => setzen({ EV_Werte: [0, 1, 2, 3, 4].map((k) => (k === i ? v : d.EV_Werte[k] ?? null)) })} /></Feld>)}</div>
            <Punkte titel={`Wodurch wächst ihr ${J + 1}?`} wert={d.EV_Treiber} onChange={(x) => setzen({ EV_Treiber: x })} platz="Neues Sortiment Aussenleuchten" />
          </Teil>
          <Teil {...teil(3, { icon: Table2, titel: 'Umsatz nach Statistikgruppe', fertig: zahlen(d.UG_Tabelle).length ? n(zahlen(d.UG_Tabelle).length, 'Gruppe', 'Gruppen') : 'noch leer' })}>
            <Reihen kopf={['Bezeichnung', `${J} CHF`, `${J - 1} CHF`]} felder={['text', 'zahl', 'zahl']} zeilen={d.UG_Tabelle} setZeilen={(z) => setzen({ UG_Tabelle: z })} neu="Gruppe hinzufügen" />
          </Teil>
          <Teil {...teil(4, { icon: Star, titel: 'Highlights', fertig: [1, 2, 3].filter((k) => d[`HL${k}_Aktiv`] === 'Ja' && zahlen(d[`HL${k}_Tabelle`]).length).map((k) => d[`HL${k}_Titel`]).filter(Boolean).join(', ') || 'bis zu drei Folien, noch leer' })}>{[1, 2, 3].map(highlight)}</Teil>
          <Teil {...teil(5, { icon: Link2, titel: 'Datenanbindungen', fertig: [d.DA_T1_Titel, d.DA_T2_Titel].filter(Boolean).join(', ') || 'noch leer', an: an('DA_Aktiv'), setAn: (x) => setzen({ DA_Aktiv: x ? 'Ja' : 'Nein' }) })}>
            {feld('DA_Untertitel', 'Satz unter dem Titel', { platz: 'Fortschritt dank Automation' })}
            {[1, 2].map((k) => <div key={k} className="raster raster-2">{feld(`DA_T${k}_Titel`, `Thema ${k}`, { platz: ['Preisliste', 'Produktdatenanbindung'][k - 1] })}<Feld titel="Ein bis zwei Sätze"><textarea className="feld" rows={2} value={d[`DA_T${k}_Text`] ?? ''} onChange={(e) => setzen({ [`DA_T${k}_Text`]: e.target.value })} /></Feld></div>)}
          </Teil>
          <Teil {...teil(6, { icon: Warehouse, titel: 'Lager und Wareneingang (WEP)', fertig: n(['LG_Bild_Wert', 'LG_Bild_Mover', 'WEP_Bild'].filter((k) => dateien[k]).length, 'Datei', 'Dateien'), an: an('LG_Aktiv'), setAn: (x) => setzen({ LG_Aktiv: x ? 'Ja' : 'Nein' }) })}>
            <p className="hilfe" style={{ margin: 0 }}>Am schönsten wird es mit einer Excel oder CSV: Daraus wird eine echte Tabelle oder ein Diagramm. Ein Screenshot geht auch, mit <span className="tasten"><kbd>Strg</kbd> + <kbd>V</kbd></span>.</p>
            {bild('LG_Bild_Wert', 'Lagerwert und Reichweite', 'Excel, CSV oder Bild')}{bild('LG_Bild_Mover', 'Slow- und Nonmover', 'Excel, CSV oder Bild')}{bild('WEP_Bild', 'WEP-Auswertung', 'Excel, CSV oder Bild')}
            <div className="raster raster-2"><Punkte titel="WEP negativ" wert={d.WEP_Negativ} onChange={(x) => setzen({ WEP_Negativ: x })} platz="Etiketten ohne EAN" /><Punkte titel="WEP positiv" wert={d.WEP_Positiv} onChange={(x) => setzen({ WEP_Positiv: x })} platz="Schnelle Antworten bei Rückfragen" /></div>
          </Teil>
          <Teil {...teil(7, { icon: Megaphone, titel: 'Marketing', fertig: dateien.MK_Bild ? 'eigenes Bild' : 'Bild aus dem Muster', an: an('MK_Aktiv'), setAn: (x) => setzen({ MK_Aktiv: x ? 'Ja' : 'Nein' }) })}>{bild('MK_Bild', 'Bild zum Marketingkonzept', 'leer: das Bild aus dem Muster bleibt')}</Teil>
          <Teil {...teil(8, { icon: Handshake, titel: 'Rahmenbedingungen', fertig: (d.RB_Konditionen || []).filter(Boolean).length ? n((d.RB_Konditionen || []).filter(Boolean).length, 'Kondition', 'Konditionen') : 'Konditionen, Bonus, Marketing' })}>
            <Punkte titel="Zahlungskonditionen und Zusicherungen" wert={d.RB_Konditionen} onChange={(x) => setzen({ RB_Konditionen: x })} platz="30 Tage 2% Skonto, 45 Tage netto" />
            <div className="raster raster-2">
              {[['AJ', J], ['FJ', J + 1]].map(([k, j]) => <div key={k} className="kasten-karte spalte"><b>Bonus {j}</b><Feld titel="Grundbonus in %"><Zahl prozent wert={d[`RB_Bonus${k}_Grund`]} onChange={(v) => setzen({ [`RB_Bonus${k}_Grund`]: v })} /></Feld>
                <Reihen kopf={['Ab CHF', 'Bonus %']} felder={['zahl', 'prozent']} zeilen={d[`RB_Bonus${k}_Staffel`]} setZeilen={(z) => setzen({ [`RB_Bonus${k}_Staffel`]: z })} neu="Stufe hinzufügen" max={7} />
                {k === 'FJ' && <Feld titel={`Ziel ${j} in CHF`}><Zahl wert={d.RB_Ziel} onChange={(v) => setzen({ RB_Ziel: v })} /></Feld>}</div>)}
            </div>
            <div><div className="feld-titel" style={{ marginBottom: '.4rem' }}>Marketing-Konditionen</div><Reihen kopf={['Bezeichnung', 'Wert']} felder={['text', 'text']} platz={['WKZ', '2%']} zeilen={d.RB_Marketing} setZeilen={(z) => setzen({ RB_Marketing: z })} max={6} /></div>
          </Teil>
        </div>
        <aside className="jg-vorschau">
          {!bereit ? <Karte><p className="leise" style={{ margin: 0 }}>Trag links den Lieferanten ein, dann erscheinen hier die Folien.</p></Karte> : (
            <Karte>
              <div className="zeile-zwischen" style={{ marginBottom: '.9rem' }}><h2 className="karte-titel">{erg ? n(erg.folien.length, 'Folie', 'Folien') : 'Folien'}{baut && <span className="dreher" style={{ color: 'var(--akzent-text)' }} aria-label="wird angepasst" />}</h2>
                <Segmente name="Diagramme" wert={art} onChange={setArt} optionen={[['genau', 'Mit Zahlen'], ['muster', 'Wie im Muster']]} /></div>
              {!erg ? <Laedt text="Die Folien entstehen …" /> : <div className="jg-folien" ref={vorschau}>{erg.folien.map((f, i) => <Seite key={i} nr={i + 1} titel={f.titel} bild={`/api/praesentation/bild/${erg.token}/${i}?b=560`} onClick={() => setGross(i)} />)}</div>}
            </Karte>
          )}
        </aside>
      </div>
      {erg && [...new Set([...erg.hinweise, ...erg.warnungen])].length > 0 && <Hinweis art="warnung" titel="Vor dem Gespräch anschauen:"><ul style={{ margin: '.3rem 0 0', paddingLeft: '1.1rem' }}>{[...new Set([...erg.hinweise, ...erg.warnungen])].map((h) => <li key={h}>{h}</li>)}</ul></Hinweis>}
      <Fruehere stand={`${String(d.Lieferant || '').trim()} ${d.Jahr}`} laden={(x) => { setJg({ daten: x, dateien: {} }); setOffen(1) }} />
      {erg && (
        <div className="insel" role="group" aria-label="Herunterladen">
          <div className="insel-text"><b title={erg.name}>{erg.name.replace(/\.pptx$/, '')}</b><span>{baut ? 'wird angepasst …' : 'Firmen-Design, alles in PowerPoint bearbeitbar'}</span></div>
          <Geprueft zahlen={erg.pruefung.zahlen} falsch={erg.pruefung.falsch?.length} text="nachgeprüft" />
          <div className="zeile"><Knopf icon={FileText} disabled={baut} laeuft={laeuft} onClick={() => laden('pdf', 'PDF gespeichert – im Ordner «Downloads»')}>PDF</Knopf><Knopf art="haupt" icon={Download} disabled={baut} laeuft={laeuft} onClick={() => laden('pptx', 'PowerPoint gespeichert – im Ordner «Downloads»')}>PowerPoint</Knopf></div>
        </div>
      )}
      {!erg && !bereit && d.Lieferant && <Hinweis icon={CalendarClock}>Das Gesprächsjahr braucht vier Ziffern.</Hinweis>}
      {gross !== null && erg && <Lichtbild src={`/api/praesentation/bild/${erg.token}/${gross}?b=1600`} titel={erg.folien[gross]?.titel} zu={() => setGross(null)} />}
    </div>
  )
}
