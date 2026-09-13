import { useState } from 'react';
import Sidebar from './components/Sidebar.jsx';
import SessionsTab from './components/SessionsTab.jsx';
import PdfsTab from './components/PdfsTab.jsx';
import GraphTab from './components/GraphTab.jsx';
import './App.css';

const TABS = [
  { id: 'sessions', label: 'Sessions', hint: 'chat' },
  { id: 'pdfs', label: 'Archive', hint: 'documents' },
  { id: 'graph', label: 'Connections', hint: 'graph' }
];

export default function App() {
  const [tab, setTab] = useState('sessions');

  return (
    <div className="app-shell">
      <Sidebar tabs={TABS} active={tab} onSelect={setTab} />
      <main className="app-main">
        {tab === 'sessions' && <SessionsTab />}
        {tab === 'pdfs' && <PdfsTab />}
        {tab === 'graph' && <GraphTab />}
      </main>
    </div>
  );
}
