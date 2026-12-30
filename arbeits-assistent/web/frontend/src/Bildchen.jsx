// Bild zu einer Meldung in den Trends: das Foto aus dem Artikel, sonst eine kleine Zeichnung zum Thema.
// Das Foto hat das Tool schon geholt und verkleinert (trend_bilder.py), der Browser lädt nichts von fremden Seiten.
import { useState } from 'react'

// Farben der Zeichnungen: --bl Linie, --bd dunkle Fläche, --bf helle Fläche, --bg2 Schatten, --bw warmes Licht – jedes Design setzt sie passend.
const L = { stroke: 'var(--bl)', strokeWidth: 2, strokeLinejoin: 'round', strokeLinecap: 'round' }
const F = { ...L, fill: 'var(--bf)' }
const licht = { fill: 'var(--bw)' }, schein = { fill: 'var(--bw)', opacity: 0.42 }, dunkel = { fill: 'var(--bd)' }

const BILDER = {
  decke: <><path d="M80 0v18" {...L} /><path d="M34 62 6 120h148L126 62z" {...schein} /><ellipse cx="80" cy="47" rx="60" ry="17" {...F} /><ellipse cx="80" cy="53" rx="50" ry="11" {...licht} /><path d="M62 24h36l6 9H56z" {...dunkel} /></>,
  panel: <><path d="M40 2v20M120 2v20" {...L} /><path d="M20 58h120l12 62H8z" {...schein} /><path d="M30 22h100l22 34H8z" {...F} /><path d="M37 27h86l17 24H20z" {...licht} /></>,
  kette: <><path d="M0 26c30 30 62 34 86 18s46-20 74 6" fill="none" {...L} strokeWidth="3" /><g {...licht}><ellipse cx="22" cy="55" rx="8" ry="11" /><ellipse cx="50" cy="66" rx="8" ry="11" /><ellipse cx="80" cy="62" rx="8" ry="11" /><ellipse cx="108" cy="48" rx="8" ry="11" /><ellipse cx="138" cy="52" rx="8" ry="11" /></g><path d="M0 98h160" {...L} /></>,
  wegleuchte: <><circle cx="128" cy="24" r="13" {...licht} /><path d="M76 118V62h10v56z" {...dunkel} /><path d="M44 118 60 74h42l16 44z" {...schein} /><rect x="56" y="52" width="50" height="21" rx="7" {...F} /><rect x="60" y="65" width="42" height="6" rx="3" {...licht} /><path d="m52 50 12-20h42l8 20z" {...dunkel} /></>,
  strahler: <><path d="M80 0v14" {...L} strokeWidth="4" /><path d="M66 54 34 120h92L94 54z" {...schein} /><path d="M62 14h36v26l-6 14H68l-6-14z" {...F} /><ellipse cx="80" cy="54" rx="13" ry="4.500" {...licht} /></>,
  birne: <><path d="M116 34c9 9 9 25 0 34M129 24c15 15 15 39 0 54M44 34c-9 9-9 25 0 34M31 24c-15 15-15 39 0 54" fill="none" {...L} opacity=".6" /><path d="M80 18c-20 0-32 14-32 31 0 12 7 19 13 27 3 4 4 8 4 12h30c0-4 1-8 4-12 6-8 13-15 13-27 0-17-12-31-32-31z" {...F} /><path d="M80 28c-14 0-22 10-22 21 0 9 6 15 11 22h22c5-7 11-13 11-22 0-11-8-21-22-21z" {...licht} /><path d="M66 94h28M69 102h22M74 110h12" {...L} strokeWidth="4" /></>,
  solar: <><circle cx="126" cy="26" r="14" {...licht} /><path d="M80 78v28M60 110h40" {...L} strokeWidth="4" /><path d="M34 40h78l16 40H18z" {...dunkel} /><path d="M28 60h92M60 40l-8 40M87 40l8 40" fill="none" stroke="var(--bf)" strokeWidth="2" /></>,
  auto: <><rect x="26" y="16" width="44" height="66" rx="9" {...F} /><rect x="35" y="27" width="26" height="15" rx="3" {...licht} /><path d="M50 50l-7 12h10l-7 12" fill="none" {...L} strokeWidth="3" /><path d="M48 82v10c0 14 24 14 32 4s6-34 22-34h8" fill="none" {...L} strokeWidth="4" /><path d="M110 50h16l12 8v10l-12 8h-16z" {...dunkel} /><path d="M138 60h8M138 68h8" {...L} strokeWidth="4" /></>,
  rauch: <><path d="M0 12h160" {...L} strokeWidth="4" /><path d="M44 14h72l-6 22H50z" {...F} /><circle cx="80" cy="25" r="4.500" fill="#D23A3A" /><path d="M58 52c12 9 32 9 44 0M46 66c19 15 49 15 68 0M34 81c26 21 66 21 92 0" fill="none" {...L} opacity=".65" /></>,
  feuer: <><path d="M82 16c4 16-22 24-22 48 0 16 10 28 22 28s23-11 23-26c0-12-7-18-10-28-4 6-6 8-9 9 2-12 0-22-4-31z" {...licht} {...L} /><path d="M82 60c2 8-9 11-9 20 0 7 4 12 9 12s10-5 10-11c0-8-7-12-10-21z" fill="var(--bf)" /><path d="M40 108h80" {...L} strokeWidth="4" /></>,
  schloss: <><rect x="50" y="10" width="60" height="100" rx="12" {...F} /><circle cx="80" cy="36" r="12" {...licht} {...L} /><g fill="var(--bd)">{[62, 76, 90].flatMap((y) => [66, 80, 94].map((x) => <circle key={`${x}${y}`} cx={x} cy={y} r="3.6" />))}</g></>,
  storen: <><rect x="30" y="8" width="100" height="100" rx="5" {...F} /><path d="M38 60h84v40H38z" {...schein} /><path d="M32 18h96M32 28h96M32 38h96M32 48h96M32 58h96" {...L} strokeWidth="5" /><path d="M116 60v28" {...L} /><circle cx="116" cy="92" r="4" {...dunkel} /></>,
  thermostat: <><circle cx="80" cy="60" r="46" {...F} /><path d="M50 84a38 38 0 1 1 60 0" fill="none" stroke="var(--bg2)" strokeWidth="7" strokeLinecap="round" /><path d="M50 84a38 38 0 0 1 30-62" fill="none" stroke="var(--bw)" strokeWidth="7" strokeLinecap="round" /><path d="M70 50v20M70 60h9M79 50v20M92 49a5 5 0 1 0 .1 0" fill="none" {...L} strokeWidth="3.500" /></>,
  messgeraet: <><rect x="48" y="6" width="58" height="92" rx="9" {...dunkel} /><rect x="56" y="14" width="42" height="24" rx="4" {...licht} /><path d="M62 31l7-10 6 6 7-7 8 9" fill="none" stroke="var(--bd)" strokeWidth="2.500" strokeLinejoin="round" /><circle cx="77" cy="62" r="14" {...F} /><path d="M77 62l7-8" {...L} strokeWidth="3.500" /><path d="M64 98c-4 14-22 8-32 18M90 98c4 12 24 8 34 18" fill="none" {...L} strokeWidth="3.500" /></>,
  leiste: <><rect x="16" y="40" width="112" height="40" rx="13" {...F} />{[40, 72, 104].map((x) => <g key={x}><circle cx={x} cy="60" r="12" fill="var(--bg2)" /><g fill="var(--bd)"><circle cx={x - 4.5} cy="58" r="2" /><circle cx={x + 4.5} cy="58" r="2" /><circle cx={x} cy="65" r="2" /></g></g>)}<path d="M128 60c22 0 10 34 32 34" fill="none" {...L} strokeWidth="4" /></>,
  ladegeraet: <><rect x="42" y="30" width="50" height="58" rx="11" {...F} /><path d="M54 30V16M80 30V16" {...L} strokeWidth="5" /><path d="M71 42 59 62h12l-6 16 16-22H69z" {...licht} {...L} /><path d="M92 62c26 0 14 34 40 34" fill="none" {...L} strokeWidth="4" /><rect x="130" y="89" width="18" height="14" rx="3" {...dunkel} /></>,
  dose: <><rect x="46" y="18" width="68" height="84" rx="19" {...F} /><circle cx="80" cy="52" r="22" fill="var(--bg2)" {...L} /><g {...dunkel}><circle cx="71" cy="49" r="3.600" /><circle cx="89" cy="49" r="3.600" /><circle cx="80" cy="58" r="3.600" /></g><path d="M58 88h10l4-7 6 12 5-9h19" fill="none" stroke="var(--bw)" strokeWidth="3.500" strokeLinejoin="round" strokeLinecap="round" /></>,
  schalter: <><rect x="42" y="12" width="76" height="92" rx="13" {...F} /><rect x="53" y="24" width="54" height="68" rx="7" fill="var(--bg2)" {...L} /><path d="M53 58h54" {...L} /><circle cx="80" cy="76" r="4" {...licht} /></>,
  haus: <><path d="M28 60 80 16l52 44" fill="none" {...L} strokeWidth="5" /><path d="M42 52v54h76V52L80 20z" {...F} /><circle cx="80" cy="84" r="5" {...dunkel} /><path d="M70 74c5-6 15-6 20 0M62 65c10-11 26-11 36 0M54 56c14-16 38-16 52 0" fill="none" stroke="var(--bw)" strokeWidth="4" strokeLinecap="round" /></>,
}
const WORTE = [[/lichterkette|girlande/i, 'kette'], [/wegleucht|gartenleucht|solarleucht|solar-\w*leucht|aussenleucht/i, 'wegleuchte'], [/panel/i, 'panel'], [/strahler|spot|downlight|schiene/i, 'strahler'], [/deckenl/i, 'decke'],
  [/wallbox|ladestation/i, 'auto'], [/solar|photovolt|balkonkraft|wechselrichter/i, 'solar'], [/thermostat|heizk/i, 'thermostat'], [/rauch|co-melder/i, 'rauch'], [/türschloss|schloss|zutritt/i, 'schloss'], [/rolll|storen|jalousie/i, 'storen'],
  [/schalter|taster|dimmer/i, 'schalter'], [/steckerleiste|steckdosenleiste/i, 'leiste'], [/steckdose|zwischenstecker|plug/i, 'dose'], [/birne|lampe|leuchtmittel|bulb|filament/i, 'birne']]
const THEMA = { 'E-Mobilität': 'auto', 'Solar & Speicher': 'solar', 'Rauch- & CO-Melder': 'rauch', Brandschutz: 'feuer', 'Sicherheit & Zutritt': 'schloss', 'Smarte Beleuchtung': 'birne', Beleuchtung: 'decke', Beschattung: 'storen',
  'Heizung & Klima': 'thermostat', 'Messgeräte': 'messgeraet', 'Kabel & Steckerleisten': 'leiste', 'Netzteile & Ladegeräte': 'ladegeraet', Elektroinstallation: 'dose', 'Smart Home & Automation': 'haus' }

function Foto({ x, gross, weg }) {
  const f = x.bild, v = f.b / f.h, adresse = (klein) => `/api/trends/bild/${x.id}?${klein ? 'klein=1&' : ''}v=${f.v}`
  // Übliche Fotos füllen die Fläche. Produkte auf Weiss, Hochformate und sehr breite Bilder bleiben ganz sichtbar.
  const ganz = gross && !f.frei && (v < 1.28 || v > 2.05)
  const bild = <img src={adresse(!gross)} width={gross ? f.b : 276} height={gross ? f.h : 210} alt={gross ? `Bild zum Artikel «${x.titel}»` : ''} loading={gross ? 'eager' : 'lazy'} decoding="async" onError={weg} />
  const klasse = `${gross ? 'bildfeld' : 'kleinbild'} foto ${f.frei ? 'frei' : ganz ? 'ganz' : ''}`, style = ganz ? { '--foto': `url("${adresse(true)}")` } : undefined
  if (gross && x.link) return <a className={klasse} style={style} href={x.link} target="_blank" rel="noreferrer" tabIndex={-1} title="Artikel lesen">{bild}</a>
  return <span className={klasse} style={style}>{bild}</span>
}

export default function Bildchen({ x, gross }) {
  const [weg, setWeg] = useState('')                              // dieses Foto liess sich nicht laden
  if (x.bild && weg !== x.bild.v) return <Foto key={x.bild.v} x={x} gross={gross} weg={() => setWeg(x.bild.v)} />
  const text = `${x.titel} ${x.geraet || ''}`, k = (WORTE.find(([m]) => m.test(text)) || [])[1] || THEMA[x.thema] || 'haus'
  return <span className={gross ? 'bildfeld' : 'kleinbild'} aria-hidden="true"><svg viewBox="0 0 160 120" preserveAspectRatio="xMidYMid meet">{BILDER[k]}</svg></span>
}
