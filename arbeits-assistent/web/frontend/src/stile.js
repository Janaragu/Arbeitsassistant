// Die Designs des Tools. Jedes bringt Material, Schrift und Farbe mit; Farbe, Helligkeit und Ecken kann jede Person ändern (und je Design behalten).
// schrift: Name und Familie der Schrift, die zum Design gehört. Wie sie aussehen, steht in stile/<key>.css (Gemeinsames: stile.css), die Farben rechnet farben.js, das Bild des Tages zeichnet figuren.jsx.
export const STILE = [
  { key: 'fluessig', name: 'Flüssiges Glas', text: 'Glas, das auf Wasser schwimmt', akzent: '#0E7490', thema: 'auto', ecken: 'rund', grund: 'Wasser', grundText: 'fliesst, wenn du etwas tust', schrift: ['Manrope', 'Manrope Variable'] },
  { key: 'lichtraum', name: 'Lichtraum', text: 'Eine warme Wand im Licht einer Lampe', akzent: '#F0A33C', thema: 'dunkel', ecken: 'weich', grund: 'Wand', grundText: 'rauer Putz im Streiflicht', schrift: ['Jost', 'Jost Variable'] },
  { key: 'tafel', name: 'Abfahrtstafel', text: 'Kacheln, Emailschilder und Klappanzeige', akzent: '#0B4F5C', thema: 'hell', ecken: 'weich', grund: 'Kacheln', grundText: 'wie im Bahnhof', schrift: ['Barlow', 'Barlow'] },
  { key: 'schaltplan', name: 'Schaltplan', text: 'Feine Linien auf Rasterpapier', akzent: '#1B2A5B', thema: 'hell', ecken: 'klar', grund: 'Rasterpapier', grundText: 'feines Gitter', schrift: ['IBM Plex', 'IBM Plex Sans'] },
  { key: 'papier', name: 'Papier und Stempel', text: 'Zettel, Register und ein Datumsstempel', akzent: '#2F5D50', thema: 'hell', ecken: 'weich', grund: 'Schreibtisch', grundText: 'Filz unter dem Papier', schrift: ['Public Sans', 'Public Sans Variable'] },
  { key: 'plakat', name: 'Plakat', text: 'Eine grosse Zahl und klare schwarze Linien', akzent: '#D5200F', thema: 'hell', ecken: 'klar', grund: 'Papierweiss', grundText: 'ganz ruhig', schrift: ['Archivo', 'Archivo Variable'] },
  { key: 'futur', name: 'Futuristisch', text: 'Schwarz mit schillernden Kanten', akzent: '#7CE8D0', thema: 'dunkel', ecken: 'rund', grund: 'Nachtlicht', grundText: 'ein Schimmer im Dunkeln', schrift: ['Saira', 'Saira Variable'] },
  { key: 'bluete', name: 'Ästhetisch', text: 'Zarte Farben und eine Blüte, die aufgeht', akzent: '#C21F5B', thema: 'hell', ecken: 'weich', grund: 'Morgenlicht', grundText: 'Flieder und Rosa', schrift: ['Ysabeau', 'Ysabeau Variable'] },
  { key: 'effizient', name: 'Effizient', text: 'Knöpfe wie Tasten, alles auch mit der Tastatur', akzent: '#1D55D6', thema: 'hell', ecken: 'weich', grund: 'Hellgrau', grundText: 'nichts lenkt ab', schrift: ['Sofia Sans', 'Sofia Sans Semi Condensed Variable'] },
  { key: 'einfach', name: 'Einfach', text: 'Eine Sache nach der anderen, gross und klar', akzent: '#FFD23B', thema: 'hell', ecken: 'rund', grund: 'Farbe', grundText: 'deine Farbe, ganz ruhig', schrift: ['Atkinson', 'Atkinson Hyperlegible Next Variable'] },
  { key: 'produktiv', name: 'Produktiv', text: 'Dein Fokus, eine Uhr und die Woche im Blick', akzent: '#2F55D4', thema: 'hell', ecken: 'weich', grund: 'Graublau', grundText: 'ruhig und kühl', schrift: ['Figtree', 'Figtree Variable'] },
]
export const stilVon = (key) => STILE.find((s) => s.key === key) || STILE[0]
export const stilVorgabe = (key) => { const { akzent, thema, ecken } = stilVon(key); return { akzent, thema, ecken } }

// Jedes Design ist ein eigenes Paket mit seiner Schrift: Geladen wird nur, was jemand wirklich benutzt
const LADEN = {
  lichtraum: () => import('./stile/lichtraum.css'), tafel: () => import('./stile/tafel.css'), schaltplan: () => import('./stile/schaltplan.css'), papier: () => import('./stile/papier.css'), plakat: () => import('./stile/plakat.css'),
  futur: () => import('./stile/futur.css'), bluete: () => import('./stile/bluete.css'), effizient: () => import('./stile/effizient.css'), einfach: () => import('./stile/einfach.css'), produktiv: () => import('./stile/produktiv.css'),
}
const geladen = new Set(['fluessig'])
export const stilDa = (key) => geladen.has(key) || !LADEN[key]
export const stilLaden = (key) => (stilDa(key) ? Promise.resolve() : LADEN[key]().catch(() => {}).then(() => { geladen.add(key) }))
