const BASE = import.meta.env.VITE_API_URL || 'http://localhost:8787';

async function json(res) {
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.error || body.detail || `Request failed (${res.status})`);
  }
  return res.json();
}

export const api = {
  // Sessions
  listSessions: () => fetch(`${BASE}/api/sessions`).then(json),
  createSession: (title) =>
    fetch(`${BASE}/api/sessions`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ title })
    }).then(json),
  renameSession: (id, title) =>
    fetch(`${BASE}/api/sessions/${id}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ title })
    }).then(json),
  deleteSession: (id) => fetch(`${BASE}/api/sessions/${id}`, { method: 'DELETE' }).then(json),
  getMessages: (id) => fetch(`${BASE}/api/sessions/${id}/messages`).then(json),

  // Chat
  sendMessage: (sessionId, message, pdfIds) =>
    fetch(`${BASE}/api/chat`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ sessionId, message, pdfIds })
    }).then(json),

  // PDFs
  listPdfs: () => fetch(`${BASE}/api/pdfs`).then(json),
  uploadPdf: (file, docDate) => {
    const form = new FormData();
    form.append('file', file);
    if (docDate) form.append('docDate', docDate);
    return fetch(`${BASE}/api/pdfs`, { method: 'POST', body: form }).then(json);
  },
  deletePdf: (id) => fetch(`${BASE}/api/pdfs/${id}`, { method: 'DELETE' }).then(json),
  pdfFileUrl: (id) => `${BASE}/api/pdfs/${id}/file`,

  // Graph
  getGraph: () => fetch(`${BASE}/api/graph`).then(json)
};
