import './Sidebar.css';

export default function Sidebar({ tabs, active, onSelect }) {
  return (
    <nav className="rail" aria-label="Main sections">
      <div className="rail-mark">PDF · Desk</div>
      <ul className="rail-list">
        {tabs.map((t) => (
          <li key={t.id}>
            <button
              className={`rail-tab ${active === t.id ? 'is-active' : ''}`}
              onClick={() => onSelect(t.id)}
              aria-current={active === t.id}
            >
              <span className="rail-tab-label">{t.label}</span>
              <span className="rail-tab-hint">{t.hint}</span>
            </button>
          </li>
        ))}
      </ul>
    </nav>
  );
}
