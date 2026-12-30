import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'

const TEILE = {
  a: ({ href, children }) => (href === '#grau' ? <span className="grau">{children}</span> : <a href={href} target="_blank" rel="noreferrer">{children}</a>),
  table: ({ children }) => <div className="md-tabelle"><table>{children}</table></div>,
}
export default function Markdown({ text }) {
  return <ReactMarkdown remarkPlugins={[remarkGfm]} components={TEILE}>{text}</ReactMarkdown>
}
