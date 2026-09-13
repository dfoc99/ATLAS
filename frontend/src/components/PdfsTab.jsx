import { useEffect, useState, useRef } from 'react';
import { api } from '../api.js';
import './PdfsTab.css';
import PdfViewer from './PDFViewer.jsx';

function monthLabel(folder) {
  const [y, m] = folder.split('-');
  const d = new Date(Number(y), Number(m) - 1, 1);

  return d.toLocaleDateString(undefined, {
    month: 'long',
    year: 'numeric',
  });
}

export default function PdfsTab() {
  const [selectedPdf, setSelectedPdf] = useState(null);
  const [folders, setFolders] = useState({});
  const [activeFolder, setActiveFolder] = useState(null);
  const [uploading, setUploading] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const fileInputRef = useRef(null);

  async function refresh() {
    setLoading(true);

    try {
      const data = await api.listPdfs();
      const nextFolders = data.folders || {};
      const sortedFolders = Object.keys(nextFolders).sort().reverse();

      setFolders(nextFolders);
      setActiveFolder((prev) =>
        prev && nextFolders[prev] ? prev : sortedFolders[0] || null
      );
      setSelectedPdf((prev) => {
        if (!prev) return null;

        const refreshedPdf = Object.values(nextFolders)
          .flat()
          .find((pdf) => pdf.id === prev.id);

        return refreshedPdf ? { ...refreshedPdf, url: api.pdfFileUrl(refreshedPdf.id) } : null;
      });
      setError(null);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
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

      if (fileInputRef.current) {
        fileInputRef.current.value = '';
      }
    }
  }

  async function handleDelete(id) {
    setError(null);

    try {
      await api.deletePdf(id);
      await refresh();
    } catch (err) {
      setError(err.message);
    }
  }

  function openPdf(d) {
    setSelectedPdf({
      ...d,
      url: api.pdfFileUrl(d.id),
    });
  }

  const folderNames = Object.keys(folders)
    .sort()
    .reverse();

  const activeDocs = activeFolder
    ? folders[activeFolder] || []
    : [];

  return (
    <div className="pdfs-tab">

      {/* LEFT: Archive folders */}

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

        {loading ? (
          <p className="muted">Loading archive…</p>
        ) : (
          <ul>
            {folderNames.map((f) => (
              <li key={f}>
                <button
                  className={`folder-tab ${
                    activeFolder === f ? 'is-active' : ''
                  }`}
                  onClick={() => setActiveFolder(f)}
                >
                  <span className="folder-tab-label">
                    {monthLabel(f)}
                  </span>

                  <span className="folder-tab-count">
                    {folders[f].length}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        )}

        {!loading && folderNames.length === 0 && (
          <p className="muted">
            No PDFs yet. Upload one to start building the archive.
          </p>
        )}
      </aside>

      {/* RIGHT: Documents + integrated PDF viewer */}

      <section className="pdf-content">

        <div className="doc-list scrollbar">
          {loading ? (
            <div className="pdf-list-empty">
              <h3 className="doc-list-heading">Archive</h3>
              <p className="muted">Loading documents…</p>
            </div>
          ) : activeFolder ? (
            <>
              <h3 className="doc-list-heading">
                {monthLabel(activeFolder)}
              </h3>

              <ul>
                {activeDocs.map((d) => (
                  <li
                    key={d.id}
                    className={`doc-row ${
                      selectedPdf?.id === d.id
                        ? 'is-selected'
                        : ''
                    }`}
                  >
                    <div className="doc-info">
                      <button
                        className="doc-name"
                        onClick={() => openPdf(d)}
                      >
                        {d.original_name}
                      </button>

                      <span className="doc-meta">
                        {d.page_count
                          ? `${d.page_count} pages · `
                          : ''}
                        added{' '}
                        {new Date(
                          d.uploaded_at
                        ).toLocaleDateString()}
                      </span>
                    </div>

                    <button
                      className="doc-delete"
                      onClick={() => handleDelete(d.id)}
                      title={`Remove ${d.original_name}`}
                    >
                      Remove
                    </button>
                  </li>
                ))}
              </ul>
            </>
          ) : (
            <p className="muted">
              Select a month to browse its documents.
            </p>
          )}
        </div>

        {/* PDF is rendered in this same page area */}

        <div className="pdf-viewer-container">
          {selectedPdf ? (
            <PdfViewer
              pdf={selectedPdf}
              onClose={() => setSelectedPdf(null)}
            />
          ) : (
            <div className="pdf-empty-state">
              <h3>PDF Viewer</h3>
              <p>
                Select a document to view it here.
              </p>
            </div>
          )}
        </div>

      </section>
    </div>
  );
}