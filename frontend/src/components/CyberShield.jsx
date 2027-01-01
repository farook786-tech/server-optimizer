import React, { useEffect, useState } from 'react';
import * as api from '../services/api';

const TABS = [
  { id: 'overview', label: 'Dashboard' },
  { id: 'events', label: 'Live Security Events' },
  { id: 'doctor', label: 'Security Doctor' },
  { id: 'twin', label: 'Threat Digital Twin' },
  { id: 'replay', label: 'Incident Replay' },
  { id: 'policies', label: 'Security Policies' },
];

export default function CyberShield({ incidents = [], topology = null, onNotify }) {
  const [tab, setTab] = useState('overview');
  const [overview, setOverview] = useState(null);
  const [events, setEvents] = useState([]);
  const [doctor, setDoctor] = useState(null);
  const [policies, setPolicies] = useState([]);
  const [isolation, setIsolation] = useState(null);
  const [replayMode, setReplayMode] = useState('business');
  const [selectedInc, setSelectedInc] = useState('');
  const [replay, setReplay] = useState(null);
  const [policyForm, setPolicyForm] = useState({ name: 'Beta Read-Only Policy', auth_failure_threshold: 5, antivirus_provider: 'none' });

  const load = async () => {
    const [ov, ev, doc, pol] = await Promise.all([
      api.fetchCyberShieldOverview().catch(() => null),
      api.fetchSecurityEvents().catch(() => []),
      api.fetchSecurityDoctor().catch(() => null),
      api.fetchSecurityPolicies().catch(() => []),
    ]);
    setOverview(ov);
    setEvents(ev || []);
    setDoctor(doc);
    setPolicies(pol || []);
  };

  useEffect(() => { load(); }, []);

  const badgeClass = (cls) => {
    if (cls === 'CONFIRMED_THREAT') return 'badge-critical';
    if (cls === 'SUSPICIOUS') return 'badge-degraded';
    if (cls === 'Healthy') return 'badge-healthy';
    return 'badge-offline';
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
      <div className="panel" style={{ padding: '16px 20px', display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '10px' }}>
        <div>
          <h2 style={{ fontSize: '1.1rem', fontWeight: 800 }}>Orion CyberShield</h2>
          <div style={{ fontSize: '0.78rem', color: 'var(--text-muted)' }}>Monitor. Predict. Protect. Explain. • Read-Only Mode Active</div>
        </div>
        <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
          <button className="btn" onClick={() => api.downloadCyberShieldReport('csv').catch(e => onNotify?.('error', e.message))}>Export CSV</button>
          <button className="btn btn-primary" onClick={() => api.downloadCyberShieldReport('pdf').catch(e => onNotify?.('error', e.message))}>Export PDF</button>
        </div>
      </div>

      <div style={{ display: 'flex', gap: '6px', flexWrap: 'wrap' }}>
        {TABS.map(t => (
          <button
            key={t.id}
            className={`btn ${tab === t.id ? 'btn-primary' : ''}`}
            onClick={() => setTab(t.id)}
          >
            {t.label}
          </button>
        ))}
      </div>

      {tab === 'overview' && overview && (
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: '12px' }}>
          <div className="panel" style={{ padding: '16px' }}>
            <div style={{ fontSize: '0.72rem', color: 'var(--text-muted)', fontWeight: 700 }}>SECURITY RISK SCORE</div>
            <div style={{ fontSize: '1.7rem', fontWeight: 800 }}>{overview.security_risk_score == null ? 'Insufficient Data' : overview.security_risk_score + ' / 100'}</div>
          </div>
          <div className="panel" style={{ padding: '16px' }}>
            <div style={{ fontSize: '0.72rem', color: 'var(--text-muted)', fontWeight: 700 }}>CONFIRMED THREATS</div>
            <div style={{ fontSize: '1.7rem', fontWeight: 800, color: overview.counts.confirmed_threats > 0 ? 'var(--danger)' : 'var(--success)' }}>{overview.counts.confirmed_threats}</div>
          </div>
          <div className="panel" style={{ padding: '16px' }}>
            <div style={{ fontSize: '0.72rem', color: 'var(--text-muted)', fontWeight: 700 }}>SUSPICIOUS EVENTS</div>
            <div style={{ fontSize: '1.7rem', fontWeight: 800 }}>{overview.counts.suspicious}</div>
          </div>
          <div className="panel" style={{ padding: '16px' }}>
            <div style={{ fontSize: '0.72rem', color: 'var(--text-muted)', fontWeight: 700 }}>ANTIVIRUS SCANNERS</div>
            <div style={{ fontSize: '0.82rem', marginTop: '6px' }}>ClamAV: <strong>{overview.antivirus_status?.clamav?.status}</strong></div>
            <div style={{ fontSize: '0.82rem' }}>Defender: <strong>{overview.antivirus_status?.microsoft_defender?.status}</strong></div>
          </div>
        </div>
      )}

      {tab === 'events' && (
        <div className="panel" style={{ padding: '20px' }}>
          {events.length === 0 ? <div style={{ fontSize: '0.84rem', color: 'var(--text-muted)' }}>No security events recorded yet.</div> : events.map(ev => (
            <div key={ev.id} style={{ padding: '12px', border: '1px solid var(--border-color)', borderRadius: '8px', marginBottom: '8px', display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: '8px' }}>
              <div>
                <span className={`badge ${badgeClass(ev.classification)}`} style={{ marginRight: '8px' }}>{ev.classification}</span>
                <strong>{ev.title}</strong>
                <div style={{ fontSize: '0.78rem', color: 'var(--text-secondary)', marginTop: '4px' }}>{ev.summary}</div>
              </div>
              <div style={{ display: 'flex', gap: '6px', alignItems: 'center' }}>
                <button className="btn" onClick={() => api.updateSecurityEventStatus(ev.id, 'INVESTIGATING').then(load)}>Investigate</button>
                <button className="btn" onClick={() => api.updateSecurityEventStatus(ev.id, 'FALSE_POSITIVE').then(load)}>False Positive</button>
                <button className="btn" onClick={() => api.updateSecurityEventStatus(ev.id, 'RESOLVED').then(load)}>Resolve</button>
              </div>
            </div>
          ))}
        </div>
      )}

      {tab === 'doctor' && doctor && (
        <div className="panel" style={{ padding: '20px' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '12px' }}>
            <h3 style={{ fontSize: '1rem' }}>Orion Security Doctor — {doctor.hostname || 'No Host'}</h3>
            <span className={`badge ${badgeClass(doctor.status)}`}>{doctor.status}</span>
          </div>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: '12px', marginBottom: '12px' }}>
            <div className="panel" style={{ padding: '12px', background: 'var(--bg-elevated)' }}>Infra Health: <strong>{doctor.infrastructure_health_score ?? 'Insufficient Data'}</strong></div>
            <div className="panel" style={{ padding: '12px', background: 'var(--bg-elevated)' }}>Security Risk: <strong>{doctor.security_risk_score ?? 'Insufficient Data'}</strong></div>
          </div>
          <div style={{ fontSize: '0.84rem', marginBottom: '8px' }}><strong>Missing / Unavailable Data:</strong><ul>{(doctor.missing_data || []).map((m, i) => <li key={i}>{m}</li>)}</ul></div>
          <div style={{ fontSize: '0.84rem' }}><strong>Prioritized Recommendations:</strong><ul>{(doctor.recommendations || []).map((r, i) => <li key={i}>{r}</li>)}</ul></div>
        </div>
      )}

      {tab === 'twin' && (
        <div className="panel" style={{ padding: '20px' }}>
          <h3 style={{ fontSize: '1rem', marginBottom: '10px' }}>Predictive Threat Digital Twin (Isolation Simulator)</h3>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: '10px' }}>
            {(topology?.nodes || []).map(node => (
              <div key={node.id} style={{ padding: '12px', border: '1px solid var(--border-color)', borderRadius: '8px', background: 'var(--bg-elevated)' }}>
                <div style={{ fontSize: '0.7rem', color: 'var(--accent)', fontWeight: 700 }}>{node.type}</div>
                <div style={{ fontWeight: 700, marginBottom: '8px' }}>{node.name}</div>
                <button className="btn" onClick={() => api.simulateNodeIsolation(node.id).then(setIsolation).catch(e => onNotify?.('error', e.message))}>Simulate Isolation</button>
              </div>
            ))}
          </div>
          {isolation && <pre style={{ marginTop: '12px', padding: '12px', background: 'var(--bg-elevated)', borderRadius: '6px', fontSize: '0.78rem', overflowX: 'auto' }}>{JSON.stringify(isolation, null, 2)}</pre>}
        </div>
      )}

      {tab === 'replay' && (
        <div className="panel" style={{ padding: '20px' }}>
          <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap', marginBottom: '12px' }}>
            <select className="input" value={selectedInc} onChange={e => setSelectedInc(e.target.value)}>
              <option value="">Select incident...</option>
              {incidents.map(inc => <option key={inc.id} value={inc.id}>{inc.title}</option>)}
            </select>
            <select className="input" value={replayMode} onChange={e => setReplayMode(e.target.value)}>
              <option value="business">Business Mode</option>
              <option value="technical">Technical Mode</option>
            </select>
            <button className="btn btn-primary" disabled={!selectedInc} onClick={() => api.fetchDualModeReplay(selectedInc, replayMode).then(setReplay).catch(e => onNotify?.('error', e.message))}>Load Replay</button>
          </div>
          {replay && <pre style={{ padding: '12px', background: 'var(--bg-elevated)', borderRadius: '6px', fontSize: '0.78rem', overflowX: 'auto' }}>{JSON.stringify(replay, null, 2)}</pre>}
        </div>
      )}

      {tab === 'policies' && (
        <div className="panel" style={{ padding: '20px' }}>
          <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap', marginBottom: '12px' }}>
            <input className="input" value={policyForm.name} onChange={e => setPolicyForm({ ...policyForm, name: e.target.value })} />
            <input className="input" type="number" min="2" max="100" value={policyForm.auth_failure_threshold} onChange={e => setPolicyForm({ ...policyForm, auth_failure_threshold: Number(e.target.value) })} />
            <button className="btn btn-primary" onClick={() => api.createSecurityPolicy(policyForm).then(load)}>Save Policy (Read-Only)</button>
          </div>
          {policies.map(p => <div key={p.id} style={{ padding: '8px 0', borderBottom: '1px solid var(--border-color)', fontSize: '0.82rem' }}><strong>{p.name}</strong> • Auth threshold: {p.auth_failure_threshold} • Auto-contain: {String(p.auto_contain_enabled)}</div>)}
        </div>
      )}
    </div>
  );
}
