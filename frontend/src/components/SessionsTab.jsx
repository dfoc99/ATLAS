import { useEffect, useState, useCallback } from 'react';
import { api } from '../api.js';
import ChatWindow from './ChatWindow.jsx';
import './SessionsTab.css';

export default function SessionsTab() {
  const [sessions, setSessions] = useState([]);
  const [activeId, setActiveId] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const refresh = useCallback(async () => {
    try {
      const list = await api.listSessions();
      setSessions(list);
      if (!activeId && list.length) setActiveId(list[0].id);
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  }, [activeId]);

  useEffect(() => {
    refresh();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function newSession() {
    const s = await api.createSession('Untitled session');
    setSessions((prev) => [s, ...prev]);
    setActiveId(s.id);
  }

  async function removeSession(id) {
    await api.deleteSession(id);
    setSessions((prev) => prev.filter((s) => s.id !== id));
    if (activeId === id) setActiveId(null);
  }

  return (
    <div className="sessions-tab">
      <aside className="sessions-list">
        <div className="sessions-list-head">
          <h2>Sessions</h2>
          <button className="btn-new" onClick={newSession}>+ New</button>
        </div>
        {loading && <p className="muted">Loading…</p>}
        {error && <p className="error">{error}</p>}
        <ul>
          {sessions.map((s) => (
            <li key={s.id}>
              <button
                className={`session-item ${activeId === s.id ? 'is-active' : ''}`}
                onClick={() => setActiveId(s.id)}
              >
                <span className="session-title">{s.title}</span>
                <span className="session-date">{new Date(s.created_at).toLocaleDateString()}</span>
              </button>
              <button className="session-delete" onClick={() => removeSession(s.id)} aria-label="Delete session">
                ✕
              </button>
            </li>
          ))}
        </ul>
        {!loading && sessions.length === 0 && (
          <p className="muted">No sessions yet. Start one to begin asking questions about your PDFs.</p>
        )}
      </aside>
      <section className="sessions-chat">
        {activeId ? (
          <ChatWindow
            key={activeId}
            sessionId={activeId}
            onTitleChange={(title) =>
              setSessions((prev) => prev.map((s) => (s.id === activeId ? { ...s, title } : s)))
            }
          />
        ) : (
          <div className="chat-empty">Select or start a session to chat with your documents.</div>
        )}
      </section>
    </div>
  );
}
