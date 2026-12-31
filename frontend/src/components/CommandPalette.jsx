import React, { useEffect, useState } from 'react';

export default function CommandPalette({ open, onClose, items = [] }) {
  const [query, setQuery] = useState('');
  const [activeIdx, setActiveIdx] = useState(0);

  const filtered = items.filter(
    item =>
      item.label.toLowerCase().includes(query.toLowerCase()) ||
      (item.category || '').toLowerCase().includes(query.toLowerCase())
  );

  useEffect(() => {
    setActiveIdx(0);
  }, [query, open]);

  useEffect(() => {
    if (!open) return;
    const onKey = (e) => {
      if (e.key === 'Escape') onClose();
      if (e.key === 'ArrowDown') {
        e.preventDefault();
        setActiveIdx(i => Math.min(i + 1, Math.max(filtered.length - 1, 0)));
      }
      if (e.key === 'ArrowUp') {
        e.preventDefault();
        setActiveIdx(i => Math.max(i - 1, 0));
      }
      if (e.key === 'Enter' && filtered[activeIdx]) {
        filtered[activeIdx].action();
        onClose();
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open, filtered, activeIdx, onClose]);

  if (!open) return null;

  return (
    <div
      role="dialog"
      aria-label="Command Palette"
      onClick={onClose}
      style={{
        position: 'fixed',
        inset: 0,
        background: 'rgba(2, 6, 23, 0.7)',
        display: 'flex',
        alignItems: 'flex-start',
        justifyContent: 'center',
        paddingTop: '12vh',
        zIndex: 1000,
      }}
    >
      <div
        className="panel"
        onClick={e => e.stopPropagation()}
        style={{ width: '100%', maxWidth: '540px', overflow: 'hidden', boxShadow: '0 24px 48px rgba(0,0,0,0.45)' }}
      >
        <div style={{ padding: '12px 16px', borderBottom: '1px solid var(--border-color)' }}>
          <input
            autoFocus
            className="input"
            style={{ width: '100%', border: 'none', background: 'transparent', fontSize: '0.95rem' }}
            placeholder="Type a command, workspace section, or action..."
            value={query}
            onChange={e => setQuery(e.target.value)}
          />
        </div>
        <div style={{ maxHeight: '320px', overflowY: 'auto', padding: '6px' }}>
          {filtered.length === 0 ? (
            <div style={{ padding: '16px', fontSize: '0.82rem', color: 'var(--text-muted)', textAlign: 'center' }}>
              No matching commands
            </div>
          ) : (
            filtered.map((item, idx) => (
              <button
                key={item.id}
                onClick={() => { item.action(); onClose(); }}
                style={{
                  width: '100%',
                  textAlign: 'left',
                  padding: '10px 12px',
                  borderRadius: '6px',
                  border: 'none',
                  cursor: 'pointer',
                  display: 'flex',
                  justifyContent: 'space-between',
                  alignItems: 'center',
                  background: idx === activeIdx ? 'var(--accent-soft)' : 'transparent',
                  color: idx === activeIdx ? 'var(--accent)' : 'var(--text-primary)',
                  fontSize: '0.85rem',
                }}
              >
                <span>{item.label}</span>
                <span style={{ fontSize: '0.72rem', color: 'var(--text-muted)' }}>{item.category}</span>
              </button>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
