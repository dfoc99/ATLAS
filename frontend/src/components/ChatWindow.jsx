import { useEffect, useRef, useState } from 'react';
import { api } from '../api.js';
import './ChatWindow.css';

export default function ChatWindow({ sessionId, onTitleChange }) {
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState('');
  const [sending, setSending] = useState(false);
  const [error, setError] = useState(null);
  const [pdfs, setPdfs] = useState([]);
  const [scope, setScope] = useState([]); // pdf ids to restrict context to; empty = all
  const bottomRef = useRef(null);

  useEffect(() => {
    api.getMessages(sessionId).then(setMessages).catch((e) => setError(e.message));
    api.listPdfs().then((r) => setPdfs(r.flat)).catch(() => {});
  }, [sessionId]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  function toggleScope(id) {
    setScope((prev) => (prev.includes(id) ? prev.filter((p) => p !== id) : [...prev, id]));
  }

  async function send() {
    const text = input.trim();
    if (!text || sending) return;
    setSending(true);
    setError(null);
    setInput('');
    setMessages((prev) => [
      ...prev,
      { id: `tmp-${Date.now()}`, role: 'user', content: text, created_at: new Date().toISOString() }
    ]);

    const isFirstMessage = messages.length === 0;
    try {
      const reply = await api.sendMessage(sessionId, text, scope);
      setMessages((prev) => [...prev, reply]);
      if (isFirstMessage) {
        const title = text.slice(0, 48);
        api.renameSession(sessionId, title).then(() => onTitleChange?.(title)).catch(() => {});
      }
    } catch (e) {
      setError(e.message);
    } finally {
      setSending(false);
    }
  }

  function handleKeyDown(e) {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      send();
    }
  }

  return (
    <div className="chat-window">
      {pdfs.length > 0 && (
        <div className="chat-scope scrollbar">
          <span className="chat-scope-label">Context:</span>
          <button
            className={`scope-chip ${scope.length === 0 ? 'is-active' : ''}`}
            onClick={() => setScope([])}
          >
            All documents
          </button>
          {pdfs.map((p) => (
            <button
              key={p.id}
              className={`scope-chip ${scope.includes(p.id) ? 'is-active' : ''}`}
              onClick={() => toggleScope(p.id)}
              title={p.original_name}
            >
              {p.original_name}
            </button>
          ))}
        </div>
      )}

      <div className="chat-log scrollbar">
        {messages.length === 0 && (
          <p className="chat-hint">Ask a question about anything in your document archive.</p>
        )}
        {messages.map((m) => (
          <div key={m.id} className={`chat-bubble ${m.role}`}>
            <div className="chat-bubble-content">{m.content}</div>
            {m.sources?.length > 0 && (
              <div className="chat-sources">
                Sources: {m.sources.map((s) => s.name).join(', ')}
              </div>
            )}
          </div>
        ))}
        {sending && <div className="chat-bubble assistant is-thinking">Reading the archive…</div>}
        <div ref={bottomRef} />
      </div>

      {error && <div className="chat-error">{error}</div>}

      <div className="chat-input-row">
        <textarea
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder="Ask about your PDFs…"
          rows={1}
        />
        <button className="chat-send" onClick={send} disabled={sending || !input.trim()}>
          Send
        </button>
      </div>
    </div>
  );
}
