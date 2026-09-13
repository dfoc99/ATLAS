import { useEffect, useState, useRef } from 'react';
import { api } from '../api.js';
import './PdfsTab.css';

function monthLabel(folder) {
  const [y, m] = folder.split('-');
  const d = new Date(Number(y), Number(m) - 1, 1);
  return d.toLocaleDateString(undefined, { month: 'long', year: 'numeric' });
}

export default function PdfsTab() {
  const [folders, setFolders] = useState({});
  const [activeFolder, setActiveFolder] = useState(null);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState(null);
  const fileInputRef = useRef(null);

  async function refresh() {
    const data = await api.listPdfs();
    setFolders(data.folders);
    const sortedFolders = Object.keys(data.folders).sort().reverse();
    setActiveFolder((prev) => (prev && data.folders[prev] ? prev : sortedFolders[0] || null));
  }

  useEffect(() => {
    refresh();
  }, []);

  async function handleUpload(e) {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploading(true);
    setError(null);
    try {
      await api.uploadPdf(file);
      await refresh();
    } catch (err) {
      setError(err.message);
    } finally {
      setUploading(false);
      if (fileInputRef.current) fileInputRef.current.value = '';
    }
  }

  async function handleDelete(id) {
    await api.deletePdf(id);
    await refresh();
  }

  const folderNames = Object.keys(folders).sort().reverse();
  const activeDocs = activeFolder ? folders[activeFolder] || [] : [];

  return (
    <div className="pdfs-tab">
      <aside className="folder-rail scrollbar">
        <div className="folder-rail-head">
          <h2>Archive</h2>
          <label className="btn-upload">
            {uploading ? 'Uploading…' : '+ Upload'}
            <input
              ref={fileInputRef}
              type="file"
              accept="application/pdf"
              onChange={handleUpload}
              disabled={uploading}
              hidden
            />
          </label>
        </div>
        {error && <p className="error">{error}</p>}
        <ul>
          {folderNames.map((f) => (
            <li key={f}>
              <button
                className={`folder-tab ${activeFolder === f ? 'is-active' : ''}`}
                onClick={() => setActiveFolder(f)}
              >
                <span className="folder-tab-label">{monthLabel(f)}</span>
                <span className="folder-tab-count">{folders[f].length}</span>
              </button>
            </li>
          ))}
        </ul>
        {folderNames.length === 0 && (
          <p className="muted">No PDFs yet. Upload one to start building the archive.</p>
        )}
      </aside>

      <section className="doc-list scrollbar">
        {activeFolder ? (
          <>
            <h3 className="doc-list-heading">{monthLabel(activeFolder)}</h3>
            <ul>
              {activeDocs.map((d) => (
                <li key={d.id} className="doc-row">
                  <div className="doc-info">
                    <a href={api.pdfFileUrl(d.id)} target="_blank" rel="noreferrer" className="doc-name">
                      {d.original_name}
                    </a>
                    <span className="doc-meta">
                      {d.page_count ? `${d.page_count} pages · ` : ''}
                      added {new Date(d.uploaded_at).toLocaleDateString()}
                    </span>
                  </div>
                  <button className="doc-delete" onClick={() => handleDelete(d.id)}>
                    Remove
                  </button>
                </li>
              ))}
            </ul>
          </>
        ) : (
          <p className="muted">Select a month to browse its documents.</p>
        )}
      </section>
    </div>
  );
}
