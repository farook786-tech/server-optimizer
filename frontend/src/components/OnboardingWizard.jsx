import React, { useState } from 'react';
import * as api from '../services/api';

const HOSTED_BETA = import.meta.env.VITE_HOSTED_BETA === 'true';
const AGENT_URL = HOSTED_BETA ? window.location.origin : 'http://127.0.0.1:8000';

const INFRA_TYPES = [
  { id: 'linux', label: 'Linux Server', supported: true },
  { id: 'windows', label: 'Windows Server', supported: true },
  { id: 'docker', label: 'Docker Host', supported: true },
  { id: 'onprem', label: 'On-Premises Server', supported: true },
  { id: 'kubernetes', label: 'Kubernetes (Pod Env)', supported: true },
  { id: 'aws', label: 'AWS (Via Host Agent)', supported: true },
  { id: 'azure', label: 'Azure (Via Host Agent)', supported: true },
  { id: 'gcp', label: 'Google Cloud (Via Host Agent)', supported: true },
];

export default function OnboardingWizard({ onComplete, onCancel }) {
  const [step, setStep] = useState(1);
  const [form, setForm] = useState({ email: '', password: '', full_name: '', organization_name: '' });
  const [infraType, setInfraType] = useState('linux');
  const [apiKey, setApiKey] = useState(null);
  const [verifyStatus, setVerifyStatus] = useState(null);
  const [discovery, setDiscovery] = useState(null);
  const [error, setError] = useState(null);

  const handleRegisterAndKey = async () => {
    setError(null);
    try {
      const reg = await api.registerOrg(form);
      localStorage.setItem('inframind_token', reg.access_token);
      const keyRes = await api.createApiKey(`${infraType}-onboarding-key`);
      setApiKey(keyRes.raw_key);
      setStep(5);
    } catch (err) {
      setError(err.message);
    }
  };

  const handleVerifyConnection = async () => {
    setError(null);
    try {
      const [srv, disc, intel] = await Promise.all([
        api.fetchServers(),
        HOSTED_BETA ? Promise.resolve(null) : api.fetchDiscoveryInventory(),
        api.fetchIntelligenceOverview(),
      ]);
      if (HOSTED_BETA && (srv.length === 0 || !intel?.telemetry?.cpu)) {
        setError('No live agent telemetry yet. Start the agent on your server and retry.');
        return;
      }
      setVerifyStatus({ servers: srv.length, risk: intel?.risk_assessment?.risk_score, status: intel?.telemetry_freshness?.status });
      setDiscovery(disc);
      setStep(8);
    } catch (err) {
      setError(err.message);
    }
  };

  return (
    <div style={{ minHeight: '100vh', background: 'var(--bg-app)', color: 'var(--text-primary)', display: 'flex', alignItems: 'center', justifyContent: 'center', padding: '24px' }}>
      <div className="panel" style={{ width: '100%', maxWidth: '680px', padding: '28px' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '18px' }}>
          <div>
            <div style={{ fontSize: '0.75rem', color: 'var(--accent)', fontWeight: 700 }}>GUIDED ONBOARDING • STEP {step} OF 10</div>
            <h2 style={{ fontSize: '1.25rem', fontWeight: 800 }}>Connect Your Infrastructure to InfraMind</h2>
          </div>
          <button className="btn" onClick={onCancel}>Skip to Workspace</button>
        </div>

        {error && (
          <div style={{ padding: '10px 14px', borderRadius: '6px', background: 'rgba(239,68,68,0.14)', color: '#fca5a5', marginBottom: '14px', fontSize: '0.84rem' }}>
            {error}
          </div>
        )}

        {step <= 4 && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
            <div style={{ fontSize: '0.85rem', color: 'var(--text-secondary)' }}>
              1–4. Create your account, organization workspace, select target infrastructure, and generate a scoped Agent API Key:
            </div>
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '10px' }}>
              <input className="input" placeholder="Full Name" value={form.full_name} onChange={e => setForm({ ...form, full_name: e.target.value })} />
              <input className="input" placeholder="Organization / Workspace" value={form.organization_name} onChange={e => setForm({ ...form, organization_name: e.target.value })} />
              <input className="input" placeholder="Work Email" value={form.email} onChange={e => setForm({ ...form, email: e.target.value })} />
              <input className="input" type="password" placeholder="Password (min 8 chars)" value={form.password} onChange={e => setForm({ ...form, password: e.target.value })} />
            </div>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(150px, 1fr))', gap: '8px', marginTop: '6px' }}>
              {INFRA_TYPES.map(t => (
                <button
                  key={t.id}
                  onClick={() => setInfraType(t.id)}
                  className="btn"
                  style={{
                    borderColor: infraType === t.id ? 'var(--accent)' : 'var(--border-color)',
                    background: infraType === t.id ? 'var(--accent-soft)' : 'var(--bg-elevated)',
                  }}
                >
                  {t.label}
                </button>
              ))}
            </div>
            <button className="btn btn-primary" onClick={handleRegisterAndKey}>Create Workspace & Generate Agent Key</button>
          </div>
        )}

        {step >= 5 && step < 8 && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
            <div style={{ fontSize: '0.85rem', color: 'var(--text-secondary)' }}>
              5–7. Install and run the cross-platform monitoring agent on your target host, then verify connectivity:
            </div>
            {HOSTED_BETA && <a className="btn" href="/inframind_agent.py" download="inframind_agent.py">Download monitoring agent</a>}
            <div style={{ fontSize: '0.78rem', fontWeight: 700, color: 'var(--text-muted)' }}>Windows (PowerShell):</div>
            <pre style={{ background: 'var(--bg-elevated)', padding: '10px', borderRadius: '6px', fontSize: '0.76rem', overflowX: 'auto' }}>
{`$env:INFRAMIND_API_KEY="${apiKey || '<YOUR_KEY>'}"
python -m pip install psutil
python ${HOSTED_BETA ? 'inframind_agent.py' : 'agents\\inframind_agent.py'} --url ${AGENT_URL} --interval 10`}
            </pre>
            <div style={{ fontSize: '0.78rem', fontWeight: 700, color: 'var(--text-muted)' }}>Linux (Bash / Background):</div>
            <pre style={{ background: 'var(--bg-elevated)', padding: '10px', borderRadius: '6px', fontSize: '0.76rem', overflowX: 'auto' }}>
{`python3 -m pip install psutil
INFRAMIND_API_KEY="${apiKey || '<YOUR_KEY>'}" nohup python3 ${HOSTED_BETA ? 'inframind_agent.py' : 'agents/inframind_agent.py'} --url ${AGENT_URL} --interval 10 > inframind-agent.log 2>&1 &
# Uninstall / Stop: pkill -f inframind_agent.py`}
            </pre>
            <button className="btn btn-primary" onClick={handleVerifyConnection}>Verify Connection & Discover Host</button>
          </div>
        )}

        {step >= 8 && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
            <div style={{ fontSize: '0.85rem', color: 'var(--success)', fontWeight: 700 }}>
              8–10. Live Telemetry Verified & First Health Assessment Ready
            </div>
            <pre style={{ background: 'var(--bg-elevated)', padding: '12px', borderRadius: '6px', fontSize: '0.78rem', overflowX: 'auto' }}>
              {JSON.stringify({ verification: verifyStatus, host: discovery?.host?.hostname }, null, 2)}
            </pre>
            <button className="btn btn-primary" onClick={onComplete}>Enter InfraMind Workspace</button>
          </div>
        )}
      </div>
    </div>
  );
}
