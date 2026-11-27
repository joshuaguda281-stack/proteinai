import { useCallback, useEffect, useState } from 'react'
import { LoaderCircle, MessageSquare, Send, ShieldAlert } from 'lucide-react'
import { useAuth } from '../auth/AuthContext'
import { useT } from '../i18n'

const MAX = 1000

// A conversation between a consumer and a farmer. Messages go through the platform, so no contact details are shown.
export function Thread({ conversationId, onChanged }) {
  const { t, formatDate } = useT()
  const { api } = useAuth()
  const [thread, setThread] = useState(null)
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const load = useCallback(async () => {
    try {
      setThread(await api('GET', `v1/enquiries/${conversationId}`))
    } catch (err) {
      setError(err.message || t('common.error'))
    }
  }, [api, conversationId, t])

  useEffect(() => {
    setThread(null)
    setError('')
    load()
  }, [load])

  async function send(event) {
    event.preventDefault()
    if (!text.trim() || busy) return
    setBusy(true)
    setError('')
    try {
      await api('POST', `v1/enquiries/${conversationId}/messages`, { message: text.trim() })
      setText('')
      await load()
      onChanged?.()
    } catch (err) {
      setError(err.message || t('common.error'))
    } finally {
      setBusy(false)
    }
  }

  if (!thread) return <p className="muted">{error || <><LoaderCircle className="spin" size={16} aria-hidden="true" /> {t('common.loading')}</>}</p>
  return (
    <div className="thread">
      <h3>{thread.other_party} · {thread.listing.title}</h3>
      <p className="hint">{t('source.lot')}: {thread.listing.lot_code}</p>
      <ul className="messages" aria-live="polite">
        {thread.messages.map(m => (
          <li key={m.id} className={m.from_me ? 'mine' : 'theirs'}>
            <span className="who">{m.from_me ? t('thread.you') : m.sender_name} · {formatDate(m.sent_at, { dateStyle: 'medium', timeStyle: 'short' })}</span>
            <span>{m.body}</span>
          </li>
        ))}
      </ul>
      <form onSubmit={send} className="form-card" noValidate>
        <div className="field">
          <label htmlFor={`reply-${conversationId}`}>{t('thread.writeReply')}</label>
          <textarea id={`reply-${conversationId}`} rows={3} maxLength={MAX} value={text} onChange={e => setText(e.target.value)} />
        </div>
        {error && <div className="callout callout-error" role="alert"><ShieldAlert size={18} aria-hidden="true" /><p>{error}</p></div>}
        <button type="submit" className="btn btn-primary" disabled={busy || !text.trim()}>
          <Send size={16} aria-hidden="true" /> {t('connect.reply')}
        </button>
      </form>
    </div>
  )
}

export function ConversationList({ conversations, selectedId, onSelect }) {
  const { t } = useT()
  if (!conversations || conversations.length === 0) return <p className="muted">{t('dash.noConversations')}</p>
  return (
    <ul className="conversation-list">
      {conversations.map(c => (
        <li key={c.id}>
          <button type="button" className={c.id === selectedId ? 'selected' : ''} onClick={() => onSelect(c.id)} aria-current={c.id === selectedId ? 'true' : undefined}>
            <MessageSquare size={16} aria-hidden="true" />
            <span className="conv-main">
              <strong>{c.other_party}</strong>
              <span className="hint">{c.listing.title}</span>
              {c.last_message && <span className="preview">{c.last_message.from_me ? `${t('thread.you')}: ` : ''}{c.last_message.body}</span>}
            </span>
            <span className={c.awaiting_reply ? 'pill pill-warn' : 'pill'}>{t(c.awaiting_reply ? 'thread.waiting' : 'thread.sent')}</span>
          </button>
        </li>
      ))}
    </ul>
  )
}
