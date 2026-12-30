// Der Hintergrund. Im Design «Flüssiges Glas» ruhiges Wasser, auf dessen Grund sich Licht bricht (die anderen Designs malen ihren Grund in der CSS).
// Klicks und Seitenwechsel lösen eine Welle aus, der Zeiger zieht ein wenig Licht mit. Gezeichnet wird klein (rund 1/6 der
// Fensterbreite) auf der Grafikkarte und weich vergrössert. Ohne Grafikkarte, mit «Weniger Bewegung» oder wenn eine Minute
// nichts passiert, steht das Bild still und braucht keine Leistung.
import { memo, useEffect, useRef } from 'react'
import { rgb } from './farben'
import { farbenJetzt, useProfil, wenigBewegung } from './profil'

const ECKEN = 'attribute vec2 e; varying vec2 v; void main() { v = e * .5 + .5; gl_Position = vec4(e, 0., 1.); }'
const BILD = `
precision highp float;
varying vec2 v;
uniform vec2 g, m;
uniform float t, netz;
uniform vec3 tief, flach, licht;
uniform vec4 w[4];

float zufall(vec2 p) { p = fract(p * vec2(123.34, 345.45)); p += dot(p, p + 34.345); return fract(p.x * p.y); }
float rauschen(vec2 p) {
  vec2 i = floor(p), f = fract(p);
  f = f * f * f * (f * (f * 6. - 15.) + 10.);
  return mix(mix(zufall(i), zufall(i + vec2(1., 0.)), f.x), mix(zufall(i + vec2(0., 1.)), zufall(i + vec2(1., 1.)), f.x), f.y);
}
float faden(float n) { return 1. - abs(n * 2. - 1.); }

void main() {
  vec2 p = v * g;
  float kamm = 0.;
  vec2 schub = vec2(0.);
  for (int i = 0; i < 4; i++) {
    vec2 d = p - w[i].xy;
    float r = length(d) + .0001, alter = w[i].z, ring = r - alter * .55;
    float h = sin(ring * 26.) * exp(-ring * ring * 26.) * exp(-alter * 1.5) * w[i].w;
    schub += d / r * h * .16;
    kamm += h;
  }
  vec2 q = p + schub + (m - p) * .05 * exp(-dot(m - p, m - p) * 3.);
  vec2 biegung = vec2(rauschen(q * 1.3 + vec2(t, 3.1)), rauschen(q * 1.3 + vec2(8.2, -t * 1.2)));
  float feld = rauschen(q * .8 + biegung * 1.1 + vec2(-t * .5, t * .3));
  vec3 farbe = mix(tief, flach, smoothstep(.15, .85, feld));
  float a = faden(rauschen(q * 2.3 + biegung * 1.5 + vec2(t * 1.5, -t)));
  float b = faden(rauschen(q * 3.1 - biegung * 1.3 + vec2(-t, t * 1.4) + 7.));
  float glanz = pow(a, 7.) * .55 + pow(b, 9.) * .35 + pow(a * b, 4.) * .8;
  farbe = mix(farbe, licht, clamp(glanz * netz * (.55 + .45 * feld) + kamm * .35 * netz, 0., .85));
  farbe += (zufall(v * 311. + t) - .5) / 160.;
  gl_FragColor = vec4(farbe, 1.);
}`

function baue(gl) {
  const teil = (art, text) => { const s = gl.createShader(art); gl.shaderSource(s, text); gl.compileShader(s); return s }
  const p = gl.createProgram()
  gl.attachShader(p, teil(gl.VERTEX_SHADER, ECKEN)); gl.attachShader(p, teil(gl.FRAGMENT_SHADER, BILD)); gl.linkProgram(p)
  return p
}
function einrichten(gl, p) {
  if (!gl.getProgramParameter(p, gl.LINK_STATUS)) return null
  gl.useProgram(p)
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer())
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW)
  gl.enableVertexAttribArray(0); gl.vertexAttribPointer(gl.getAttribLocation(p, 'e'), 2, gl.FLOAT, false, 0, 0)
  return Object.fromEntries(['g', 'm', 't', 'netz', 'tief', 'flach', 'licht', 'w'].map((n) => [n, gl.getUniformLocation(p, n)]))
}
// Zeichnet hier der Prozessor statt der Grafikkarte? Dann bleibt das Wasser still.
function ohneGrafikkarte(gl) {
  const x = gl.getExtension('WEBGL_debug_renderer_info')
  return /swiftshader|llvmpipe|basic render|software/i.test(x ? gl.getParameter(x.UNMASKED_RENDERER_WEBGL) : '')
}
const NACH = 60000                                  // so lange fliesst das Wasser nach der letzten Bewegung weiter

export const welle = (x, y, kraft = 1) => window.dispatchEvent(new CustomEvent('welle', { detail: { x, y, kraft } }))

export default memo(function Wasser() {
  const ref = useRef(null)
  const { einstellungen: { aussehen: a } } = useProfil()
  const an = a.stil === 'fluessig' && a.hintergrund === 'fluss' && a.effekte !== 'aus' && a.kontrast !== 'stark'

  // Erst wenn die Seite steht, und ohne sie aufzuhalten: Bis das Wasser bereit ist, liegt der Farbverlauf aus der CSS dort
  useEffect(() => {
    if (!an) return undefined
    const c = ref.current
    let weg = null, zu = false, gl, p, fertig, bild = 0
    const warten = () => { if (zu) return; if (fertig && !gl.getProgramParameter(p, fertig.COMPLETION_STATUS_KHR)) bild = requestAnimationFrame(warten); else weg = fliessen(c, gl, p) }
    const los = () => {
      if (zu) return
      gl = c.getContext('webgl', { alpha: false, antialias: false, depth: false, stencil: false, powerPreference: 'low-power', preserveDrawingBuffer: !!window.__wasserTest })
      if (!gl) return
      fertig = gl.getExtension('KHR_parallel_shader_compile'); p = baue(gl); warten()
    }
    const spaeter = window.requestIdleCallback ? requestIdleCallback(los, { timeout: 500 }) : setTimeout(los, 150)
    return () => { zu = true; (window.cancelIdleCallback || clearTimeout)(spaeter); cancelAnimationFrame(bild); weg?.() }
  }, [an])

  return <div className="wasser" aria-hidden="true">{an && <canvas key="fluss" ref={ref} />}</div>
})

function fliessen(c, gl, p) {
  const u = einrichten(gl, p)
  if (!u) return null
  const still = () => (ohneGrafikkarte(gl) && !window.__wasserTest) || wenigBewegung() || document.documentElement.dataset.effekte !== 'voll'
  let ruhig = still(), id = 0, pause = 0, letzte = 0, zuletzt = performance.now(), zeit = 40, seiten = 1.6
  let farben = null, ziel = null, zeiger = [0.8, 0.5], zeigerZiel = [0.8, 0.5]
  const wellen = Array.from({ length: 4 }, () => [0, 0, 99, 0])
  let naechste = 0, langsam = 0, bilder = 0

  const groesse = () => {
    const b = Math.max(160, Math.min(360, Math.round(window.innerWidth / 6)))
    c.width = b; c.height = Math.max(90, Math.round((b * window.innerHeight) / window.innerWidth))
    seiten = window.innerWidth / window.innerHeight
    gl.viewport(0, 0, c.width, c.height)
  }
  const farbenHolen = () => {
    const f = farbenJetzt()
    if (!f) return
    ziel = { tief: rgb(f.tief), flach: rgb(f.flach), licht: rgb(f.licht), netz: document.documentElement.dataset.thema === 'hell' ? 0.82 : 0.4 }
    farben ||= { tief: [...ziel.tief], flach: [...ziel.flach], licht: [...ziel.licht], netz: ziel.netz }
    if (ruhig) farben = { tief: [...ziel.tief], flach: [...ziel.flach], licht: [...ziel.licht], netz: ziel.netz }
  }
  const zeichnen = (dt) => {
    const naeher = Math.min(1, dt * 3.5)
    for (const k of ['tief', 'flach', 'licht']) farben[k] = farben[k].map((x, i) => x + (ziel[k][i] - x) * naeher)
    farben.netz += (ziel.netz - farben.netz) * naeher
    zeiger = zeiger.map((x, i) => x + (zeigerZiel[i] - x) * Math.min(1, dt * 1.8))
    zeit += dt
    for (const x of wellen) x[2] += dt
    gl.uniform2f(u.g, seiten, 1); gl.uniform2f(u.m, zeiger[0], zeiger[1]); gl.uniform1f(u.t, zeit * 0.045); gl.uniform1f(u.netz, farben.netz)
    for (const k of ['tief', 'flach', 'licht']) gl.uniform3fv(u[k], farben[k])
    gl.uniform4fv(u.w, wellen.flat())
    gl.drawArrays(gl.TRIANGLES, 0, 3)
  }
  const lauf = (jetzt) => {
    id = 0
    if (document.hidden || jetzt - zuletzt > NACH) return
    const dt = (jetzt - letzte) / 1000
    // Kommt der Laptop nicht nach (Bilder über 90 ms auseinander), bleibt das Wasser ab jetzt still
    if (dt < 1) { bilder += 1; if (dt > 0.09) langsam += 1; if (bilder > 90) { if (langsam > 30) { ruhig = true; return } bilder = langsam = 0 } }
    letzte = jetzt; zeichnen(Math.min(0.1, dt))
    pause = setTimeout(() => { pause = 0; id = requestAnimationFrame(lauf) }, 22)          // 30 Bilder pro Sekunde reichen für ruhiges Wasser
  }
  const wecken = () => {
    zuletzt = performance.now()
    if (!ruhig && !id && !pause && !document.hidden) { letzte = zuletzt; id = requestAnimationFrame(lauf) }
  }
  const neu = () => { ruhig = still(); farbenHolen(); if (ruhig) zeichnen(0); else wecken() }
  const zeigen = (e) => { zeigerZiel = [(e.clientX / window.innerWidth) * seiten, 1 - e.clientY / window.innerHeight]; wecken() }
  const ausloesen = (e) => {
    const { x, y, kraft } = e.detail
    wellen[naechste] = [(x / window.innerWidth) * seiten, 1 - y / window.innerHeight, 0, kraft]; naechste = (naechste + 1) % 4
    wecken()
  }
  const klick = (e) => { if (e.isPrimary) welle(e.clientX, e.clientY, 0.8) }
  const angepasst = () => { groesse(); zeichnen(0); wecken() }
  const verloren = (e) => { e.preventDefault(); ruhig = true; c.style.display = 'none' }
  groesse(); farbenHolen(); if (farben) zeichnen(0); wecken(); c.classList.add('da')
  window.addEventListener('resize', angepasst); window.addEventListener('aussehen', neu); window.addEventListener('welle', ausloesen)
  window.addEventListener('pointermove', zeigen, { passive: true }); window.addEventListener('pointerdown', klick, { passive: true })
  window.addEventListener('keydown', wecken); window.addEventListener('scroll', wecken, { passive: true }); document.addEventListener('visibilitychange', wecken)
  c.addEventListener('webglcontextlost', verloren)
  return () => {
    cancelAnimationFrame(id); clearTimeout(pause)
    window.removeEventListener('resize', angepasst); window.removeEventListener('aussehen', neu); window.removeEventListener('welle', ausloesen)
    window.removeEventListener('pointermove', zeigen); window.removeEventListener('pointerdown', klick)
    window.removeEventListener('keydown', wecken); window.removeEventListener('scroll', wecken); document.removeEventListener('visibilitychange', wecken)
    c.removeEventListener('webglcontextlost', verloren)
  }
}
