// Texte und Daten einheitlich formulieren (überall gleich: Start, Mails, «Was steht an», Chat)
const WT = ['So', 'Mo', 'Di', 'Mi', 'Do', 'Fr', 'Sa']
// Gemerkte Formatierer: bei grossen Tabellen viel schneller als toLocaleString in jeder Zelle
const PREIS = new Intl.NumberFormat('de-CH', { minimumFractionDigits: 2, maximumFractionDigits: 4 }), ZAHL = new Intl.NumberFormat('de-CH', { maximumFractionDigits: 4 })
export const preisText = (x) => PREIS.format(x)
export const zahlText = (x) => ZAHL.format(x)
const zwei = (x) => String(x).padStart(2, '0')
const WT_LANG = ['Sonntag', 'Montag', 'Dienstag', 'Mittwoch', 'Donnerstag', 'Freitag', 'Samstag']

export const tagAus = (iso) => new Date(`${String(iso).slice(0, 10)}T00:00:00`)
export const heuteTag = () => { const h = new Date(); h.setHours(0, 0, 0, 0); return h }
export const tageBis = (iso) => Math.round((tagAus(iso) - heuteTag()) / 86400000)
export const isoTag = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
export const inTagen = (n) => { const d = heuteTag(); d.setDate(d.getDate() + n); return isoTag(d) }

// 1 -> «1 Zeile», 3 -> «3 Zeilen»
export const n = (zahl, eins, viele) => `${zahl} ${zahl === 1 ? eins : viele}`

// Langen Text am Wortende kürzen
export function kuerzen(text, laenge = 60) {
  const x = (text || '').trim()
  if (x.length <= laenge) return x
  const k = x.slice(0, laenge - 1)
  return `${k.slice(0, Math.max(k.lastIndexOf(' '), laenge * 0.6)).replace(/[\s,;:–-]+$/, '')} …`
}

// «Di 29.12.» – mit Jahr, wenn es weit weg ist
export function kurzDatum(iso, { tag = true, lang = false } = {}) {
  if (!iso) return ''
  const t = tagAus(iso)
  if (Number.isNaN(t.getTime())) return ''
  const weit = Math.abs(t - heuteTag()) > 300 * 86400000
  return `${tag ? `${(lang ? WT_LANG : WT)[t.getDay()]} ` : ''}${zwei(t.getDate())}.${zwei(t.getMonth() + 1)}.${weit ? t.getFullYear() : ''}`
}

// Zeitpunkt: «heute 09:41», «gestern 17:05», «24.12. 08:30»
export function zeitText(iso) {
  if (!iso) return ''
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return ''
  const uhr = `${zwei(d.getHours())}:${zwei(d.getMinutes())}`
  const tage = tageBis(isoTag(d))
  if (tage === 0) return `heute ${uhr}`
  if (tage === -1) return `gestern ${uhr}`
  return `${kurzDatum(isoTag(d), { tag: false })} ${uhr}`
}

// Frist in zwei Teilen: was fällt auf, was erklärt es
export function fristTeile(frist) {
  if (!frist) return { haupt: 'Ohne Frist', neben: '', art: '' }
  const t = tageBis(frist)
  if (t < 0) return { haupt: 'Überfällig', neben: `seit ${kurzDatum(frist)}`, art: 'rot' }
  if (t === 0) return { haupt: 'Heute', neben: kurzDatum(frist), art: 'rot' }
  if (t === 1) return { haupt: 'Morgen', neben: kurzDatum(frist), art: 'gelb' }
  return { haupt: kurzDatum(frist), neben: `in ${t} Tagen`, art: t <= 7 ? 'gelb' : '' }
}
export function fristSatz(frist) {
  const f = fristTeile(frist)
  if (!frist) return 'ohne Frist'
  const t = tageBis(frist)
  return t < 0 ? `überfällig ${f.neben}` : t <= 1 ? `fällig ${f.haupt.toLowerCase()}` : `fällig ${f.haupt}`
}

// «Muster, Ben <ben.muster@…>» -> «Ben Muster»
export function absenderName(a) {
  const x = (a || '').replace(/<[^>]*(>|$)/g, '').replace(/["']/g, '').trim()
  if (/^[^,@]+,\s*[^,@]+$/.test(x)) { const [nach, vor] = x.split(','); return `${vor.trim()} ${nach.trim()}` }
  return x || 'unbekannt'
}
export function initialen(name) {
  const w = absenderName(name).replace(/@.*/, '').split(/[\s._-]+/).filter(Boolean)
  return ((w[0]?.[0] || '?') + (w.length > 1 ? w[w.length - 1][0] : w[0]?.[1] || '')).toUpperCase()
}

// «Mail von Ben Muster – Preisliste Lumina · Lieferverzug» (als Text; als Element: MailTitel in teile.jsx)
export const mailTitelText = (a) => `Mail von ${absenderName(a.absender || a.auftraggeber)}${a.stichworte?.length ? ` – ${a.stichworte.join(' · ')}` : ''}`

export function geld(x, w = '') {
  if (x === null || x === undefined) return '–'
  return `${w ? `${w} ` : ''}${preisText(x)}`
}
export const prozent = (x) => `${x > 0 ? '+' : ''}${(x * 100).toFixed(1)} %`

// Outlook-Mail (nicht aus einer Datei geladen)?
export const istOutlookMail = (id) => !!id && !String(id).startsWith('datei:')

// Liegt eine Tabelle in der Zwischenablage (aus Mail oder Excel kopiert)?
export function istTabelle(html, text) {
  if (/<table[\s>]/i.test(html || '')) return true
  const zeilen = (text || '').split(/\r?\n/).filter((z) => z.trim())
  return zeilen.length >= 2 && zeilen.filter((z) => z.includes('\t')).length >= 2
}

// Zahlen bis zwölf als Wort: «drei Dinge», am Satzanfang gross
const ZAHLWORT = ['null', 'ein', 'zwei', 'drei', 'vier', 'fünf', 'sechs', 'sieben', 'acht', 'neun', 'zehn', 'elf', 'zwölf']
export const zahlWort = (x) => ZAHLWORT[x] || zahlText(x)
export const gross = (t) => t.charAt(0).toUpperCase() + t.slice(1)

// Wie dein Tag aussieht: «Fünf Dinge sind heute dringend, drei davon überfällig.»
export function tagesSatz({ dringend, ueberfaellig, erledigt }) {
  if (!dringend) return erledigt ? 'Alles Dringende ist erledigt. Gut gemacht!' : 'Heute ist nichts dringend.'
  if (dringend === 1) return ueberfaellig ? 'Eine Sache ist überfällig.' : 'Eine Sache ist heute dringend.'
  if (ueberfaellig === dringend) return `${gross(zahlWort(dringend))} Dinge sind überfällig.`
  return `${gross(zahlWort(dringend))} Dinge sind heute dringend${ueberfaellig ? `, ${ueberfaellig === 1 ? 'eins davon' : `${zahlWort(ueberfaellig)} davon`} überfällig` : ''}.`
}

// Frist als kurzer Satz: «Überfällig seit Sonntag», «Heute fällig», «Bis Dienstag, 5.1.»
export function fristWort(frist) {
  if (!frist) return 'Ohne Frist'
  const t = tageBis(frist), d = tagAus(frist), tag = WT_LANG[d.getDay()], datum = `${d.getDate()}.${d.getMonth() + 1}.`
  if (t < 0) return `Überfällig seit ${t === -1 ? 'gestern' : t >= -6 ? tag : datum}`
  if (t <= 1) return t ? 'Morgen fällig' : 'Heute fällig'
  return t <= 6 ? `Bis ${tag}` : `Bis ${tag}, ${datum}${t > 300 ? d.getFullYear() : ''}`
}

// Frist in einer Liste, die schon nach «Überfällig», «Heute», «Morgen» … gruppiert ist: nur was dort noch fehlt
export function fristKurz(frist) {
  if (!frist) return ''
  const t = tageBis(frist)
  if (t < 0) return t === -1 ? 'seit gestern' : t >= -6 ? `seit ${WT_LANG[tagAus(frist).getDay()]}` : `seit ${kurzDatum(frist, { tag: false })}`
  return t <= 1 ? '' : t <= 6 ? WT_LANG[tagAus(frist).getDay()] : kurzDatum(frist)
}
