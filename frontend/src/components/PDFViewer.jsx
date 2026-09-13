import { useState } from 'react';
import './PDFViewer.css';

export default function PdfViewer({ pdf, onClose }) {
  const [zoom, setZoom] = useState(100);

  function changeZoom(amount) {
    setZoom((prev) =>
      Math.min(200, Math.max(50, prev + amount))
    );
  }

  return (
    <div className="pdf-viewer">

      {/* Viewer header */}

      <header className="pdf-viewer-header">
        <div className="pdf-viewer-title">
          <span className="pdf-icon">PDF</span>

          <span title={pdf.original_name}>
            {pdf.original_name}
          </span>
        </div>

        <button
          className="pdf-close"
          onClick={onClose}
          title="Close PDF"
            aria-label="Close PDF viewer"
        >
          &times;
        </button>
      </header>

      {/* Toolbar */}

      <div className="pdf-toolbar">
        <div className="pdf-toolbar-group">
          <button
            onClick={() => changeZoom(-10)}
            disabled={zoom === 50}
            aria-label="Zoom out"
          >
            &minus;
          </button>

          <output className="pdf-zoom-level">{zoom}%</output>

          <button
            onClick={() => changeZoom(10)}
            disabled={zoom === 200}
            aria-label="Zoom in"
          >
            +
          </button>

          <button
            onClick={() => setZoom(100)}
            disabled={zoom === 100}
          >
            Reset
          </button>
        </div>

        <a
          href={pdf.url}
          target="_blank"
          rel="noreferrer"
          className="open-external"
        >
          Open separately ↗
        </a>
      </div>

      {/* PDF document */}

      <div className="pdf-document-area">
        <iframe
          src={`${pdf.url}#zoom=${zoom}`}
          title={pdf.original_name}
          className="pdf-frame"
        />
      </div>

    </div>
  );
}