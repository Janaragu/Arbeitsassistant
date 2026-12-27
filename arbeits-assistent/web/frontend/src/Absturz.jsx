// Fängt unerwartete Fehler einer Seite ab: verständliche Meldung statt weisser Seite
import { Component } from 'react'

export default class Absturz extends Component {
  state = { fehler: null }

  static getDerivedStateFromError(fehler) { return { fehler } }

  componentDidUpdate(vorher) {
    if (this.state.fehler && vorher.ort !== this.props.ort) this.setState({ fehler: null })    // andere Seite gewählt
  }

  render() {
    if (!this.state.fehler) return this.props.children
    return (
      <div className="karte" style={{ maxWidth: '40rem', margin: '10vh auto' }} role="alert">
        <h1 style={{ fontSize: '1.5rem' }}>Diese Seite hat sich verschluckt</h1>
        <p>Deine Daten sind nicht betroffen. Lade die Seite neu – meistens geht es dann weiter.</p>
        <button type="button" className="knopf haupt" onClick={() => window.location.reload()}>Seite neu laden</button>
        <details style={{ marginTop: '1rem' }}><summary>Einzelheiten (für den Entwickler)</summary><code>{String(this.state.fehler?.message || this.state.fehler)}</code></details>
      </div>
    )
  }
}
