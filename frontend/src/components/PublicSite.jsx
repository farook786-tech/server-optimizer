import React, { useEffect, useState } from 'react';
import * as api from '../services/api';

const PAGES = ['home', 'product', 'solutions', 'integrations', 'docs', 'pricing', 'security', 'support'];

export default function PublicSite({ onEnterWorkspace, onStartOnboarding, theme, onToggleTheme, isAuthenticated, initialPage = 'home' }) {
  const [page, setPage] = useState(initialPage);
  const [ticket, setTicket] = useState({ subject: '', description: '', priority: 'NORMAL' });
  const [ticketMsg, setTicketMsg] = useState(null);
  const [ticketBusy, setTicketBusy] = useState(false);
  const [tickets, setTickets] = useState([]);
  const [historyError, setHistoryError] = useState('');
  useEffect(() => {
    if (page !== 'support' || !isAuthenticated) return;
    let active = true;
    api.fetchSupportTickets().then(rows => { if (active) { setTickets(rows); setHistoryError(''); } }).catch(() => { if (active) setHistoryError('Unable to load tickets. Please try again.'); });
    return () => { active = false; };
  }, [page, isAuthenticated]);
  async function submitTicket(event) {
    event.preventDefault();
    setTicketBusy(true);
    setTicketMsg(null);
    try {
      const saved = await api.createSupportTicket(ticket);
      setTickets(rows => [saved, ...rows]);
      setTicketMsg(`Ticket ${saved.id} submitted. Track its status below.`);
      setTicket({ subject: '', description: '', priority: 'NORMAL' });
    } catch (error) { setTicketMsg(error.message); }
    finally { setTicketBusy(false); }
  }

  return (
    <div style={{ minHeight: '100vh', display: 'flex', flexDirection: 'column', background: 'var(--bg-app)', color: 'var(--text-primary)' }}>
      {/* Top Navbar */}
      <header style={{ borderBottom: '1px solid var(--border-color)', background: 'var(--bg-panel)', padding: '14px 28px', display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '12px' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '24px', flexWrap: 'wrap' }}>
          <button onClick={() => setPage('home')} style={{ background: 'none', border: 'none', color: 'var(--text-primary)', fontWeight: 800, fontSize: '1.1rem', cursor: 'pointer' }}>
            InfraMind <span style={{ fontSize: '0.75rem', fontWeight: 600, color: 'var(--accent)' }}>by VMAKITEC</span>
          </button>
          <nav style={{ display: 'flex', gap: '14px', flexWrap: 'wrap' }}>
            {PAGES.map(p => (
              <button
                key={p}
                onClick={() => setPage(p)}
                style={{
                  background: 'none',
                  border: 'none',
                  cursor: 'pointer',
                  fontSize: '0.84rem',
                  textTransform: 'capitalize',
                  fontWeight: page === p ? 700 : 500,
                  color: page === p ? 'var(--accent)' : 'var(--text-secondary)',
                }}
              >
                {p === 'docs' ? 'Documentation' : p}
              </button>
            ))}
          </nav>
        </div>
        <div style={{ display: 'flex', gap: '10px', alignItems: 'center' }}>
          <button className="btn" onClick={onToggleTheme}>{theme === 'dark' ? 'Light' : 'Dark'}</button>
          <button className="btn" onClick={onEnterWorkspace}>{isAuthenticated ? 'Open Workspace' : 'Sign In'}</button>
          <button className="btn btn-primary" onClick={onStartOnboarding}>Get Started</button>
        </div>
      </header>

      {/* Main Content */}
      <main style={{ flex: 1, maxWidth: '1120px', width: '100%', margin: '0 auto', padding: '48px 24px' }}>
        {page === 'home' && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '36px' }}>
            <div>
              <div style={{ fontSize: '0.78rem', fontWeight: 700, color: 'var(--accent)', letterSpacing: '0.06em', textTransform: 'uppercase', marginBottom: '10px' }}>
                Powered by Orion Intelligence Engine
              </div>
              <h1 style={{ fontSize: '2.5rem', fontWeight: 800, letterSpacing: '-0.03em', lineHeight: 1.15, maxWidth: '760px' }}>
                Predict failures. Resolve incidents. Optimize infrastructure.
              </h1>
              <p style={{ fontSize: '1.05rem', color: 'var(--text-secondary)', marginTop: '14px', maxWidth: '680px' }}>
                InfraMind combines real-time host telemetry, statistical & ML anomaly detection, Digital Twin blast-radius modeling, and policy-gated remediation into one operational command center.
              </p>
              <div style={{ display: 'flex', gap: '12px', marginTop: '24px' }}>
                <button className="btn btn-primary" onClick={onStartOnboarding}>Connect Your First Server</button>
                <button className="btn" onClick={onEnterWorkspace}>Open Live Workspace</button>
              </div>
              <p style={{ color: 'var(--text-secondary)', marginTop: '10px', fontSize: '0.84rem' }}>Free hosted beta: 14-day trial, up to 5 servers, no payment required. Automated remediation disabled in the trial.</p>
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))', gap: '16px' }}>
              {[
                { title: 'Downtime Prevention', desc: 'Detects CPU saturation, memory growth, disk exhaustion, and unresponsive HTTP services before outages cascade.' },
                { title: 'Orion Root-Cause Copilot', desc: 'Synthesizes observed telemetry, logs, forecasts, and dependencies with explicit uncertainty reporting.' },
                { title: 'Alert Deduplication', desc: 'Groups correlated signals into single actionable incidents with maintenance window suppression.' },
                { title: 'Controlled Automation', desc: 'Allowlisted runbooks with dry-run validation, human approval, kill switch, and post-execution verification.' },
              ].map(card => (
                <div key={card.title} className="panel" style={{ padding: '20px' }}>
                  <h3 style={{ fontSize: '0.95rem', fontWeight: 700, marginBottom: '6px' }}>{card.title}</h3>
                  <p style={{ fontSize: '0.84rem', color: 'var(--text-secondary)' }}>{card.desc}</p>
                </div>
              ))}
            </div>
          </div>
        )}

        {page === 'product' && (
          <div className="panel" style={{ padding: '28px' }}>
            <h2 style={{ fontSize: '1.5rem', marginBottom: '12px' }}>InfraMind Platform Architecture</h2>
            <p style={{ color: 'var(--text-secondary)', fontSize: '0.92rem' }}>
              Built on FastAPI, React, PostgreSQL, Redis, Prometheus, and OpenTelemetry-compatible tracing. Every metric, forecast, and recommendation is grounded in observed telemetry with zero fabricated data.
            </p>
          </div>
        )}

        {page === 'solutions' && (
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(250px, 1fr))', gap: '16px' }}>
            {[
              'SaaS & Engineering Teams — Reduce MTTD/MTTR with correlated logs, traces, and Orion root-cause analysis.',
              'Managed IT & Hosting — Multi-tenant workspace isolation with per-organization agent API keys and SLA reporting.',
              'AI & Cloud Operators — Track GPU/CPU saturation, disk time-to-exhaustion, and right-sizing opportunities.',
            ].map((s, i) => (
              <div key={i} className="panel" style={{ padding: '20px', fontSize: '0.88rem', color: 'var(--text-secondary)' }}>{s}</div>
            ))}
          </div>
        )}

        {page === 'integrations' && (
          <div className="panel" style={{ padding: '24px' }}>
            <h2 style={{ fontSize: '1.3rem', marginBottom: '12px' }}>Supported Integrations</h2>
            <ul style={{ paddingLeft: '18px', display: 'flex', flexDirection: 'column', gap: '8px', fontSize: '0.88rem', color: 'var(--text-secondary)' }}>
              <li><strong>Implemented & Tested:</strong> Linux & Windows Host Agent (<code>psutil</code>), Prometheus HTTP SD, PostgreSQL, Redis, HTTP Endpoint Probes, Slack/Teams/Email/Webhook delivery testing.</li>
              <li><strong>Environment-Dependent (Detected when present):</strong> Docker CLI container discovery, NVIDIA GPU (<code>nvidia-smi</code>), Kubernetes pod metadata.</li>
              <li><strong>Not Yet Connected:</strong> AWS/Azure/GCP billing APIs (cost estimates use customer-configured pricing inputs).</li>
            </ul>
          </div>
        )}

        {page === 'docs' && (
          <div className="panel" style={{ padding: '24px' }}>
            <h2 style={{ fontSize: '1.3rem', marginBottom: '12px' }}>Quickstart Documentation</h2>
            {import.meta.env.VITE_HOSTED_BETA === 'true' && <a className="btn" href="/inframind_agent.py" download="inframind_agent.py">Download monitoring agent</a>}
            <pre style={{ background: 'var(--bg-elevated)', padding: '14px', borderRadius: '8px', fontSize: '0.8rem', overflowX: 'auto' }}>
{`# 1. Start the cross-platform agent on Linux or Windows
python -m pip install psutil
python ${import.meta.env.VITE_HOSTED_BETA === 'true' ? 'inframind_agent.py' : 'agents/inframind_agent.py'} --url ${import.meta.env.VITE_HOSTED_BETA === 'true' ? window.location.origin : 'http://127.0.0.1:8000'} --api-key <YOUR_ORG_API_KEY> --interval 10`}
            </pre>
          </div>
        )}

        {page === 'pricing' && (
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))', gap: '16px' }}>
            {[
              { tier: 'Developer / Local', price: 'Self-Hosted', desc: 'Single-workspace real-time monitoring, Orion deterministic engine, and local SQLite/PostgreSQL.' },
              { tier: 'Team', price: 'Configurable Entitlements', desc: 'Multi-user RBAC, Slack/Teams/Webhook alerting, incident postmortems, and predictive risk center.' },
              { tier: 'Enterprise', price: 'Custom Workspace Quotas', desc: 'Multi-tenant organization isolation, rotatable agent API keys, audit logs, and controlled runbooks.' },
            ].map(t => (
              <div key={t.tier} className="panel" style={{ padding: '20px' }}>
                <div style={{ fontWeight: 700, fontSize: '1rem' }}>{t.tier}</div>
                <div style={{ color: 'var(--accent)', fontWeight: 700, margin: '6px 0' }}>{t.price}</div>
                <div style={{ fontSize: '0.84rem', color: 'var(--text-secondary)' }}>{t.desc}</div>
              </div>
            ))}
          </div>
        )}

        {page === 'security' && (
          <div className="panel" style={{ padding: '24px' }}>
            <h2 style={{ fontSize: '1.3rem', marginBottom: '12px' }}>Security Controls</h2>
            <ul style={{ paddingLeft: '18px', display: 'flex', flexDirection: 'column', gap: '8px', fontSize: '0.88rem', color: 'var(--text-secondary)' }}>
              <li>PBKDF2-HMAC-SHA256 password hashing and HS256 JWT session tokens.</li>
              <li>Role-based access control (Owner, Admin, SRE, Operator, Viewer) and strict tenant isolation.</li>
              <li>SSRF protection on outbound probes/webhooks, SHA-256 hashed rotatable Agent API keys, and automatic secret redaction.</li>
              <li>Allowlisted automation with dry-run mode, human approval, and per-organization emergency kill switch.</li>
            </ul>
          </div>
        )}

        {page === 'support' && (
          <div className="panel" style={{ padding: '24px', maxWidth: '620px' }}>
            <h2 style={{ fontSize: '1.3rem', marginBottom: '12px' }}>VMAKITEC Customer Support</h2>
            {!isAuthenticated ? <div style={{ display: 'grid', gap: '12px' }}>
              <p>Sign in to your workspace to submit and track private support tickets.</p>
              <button className="btn btn-primary" onClick={onEnterWorkspace}>Sign In</button>
              <button className="btn" onClick={onStartOnboarding}>Create free trial workspace</button>
            </div> : <>
              <form onSubmit={submitTicket} style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
                <label>Subject<input className="input" style={{ width: '100%' }} placeholder="Subject" required minLength={3} maxLength={255} value={ticket.subject} onChange={e => setTicket({ ...ticket, subject: e.target.value })} /></label>
                <label>Description<textarea className="input" style={{ width: '100%' }} rows={4} placeholder="Describe your infrastructure or onboarding issue..." required minLength={5} maxLength={2000} value={ticket.description} onChange={e => setTicket({ ...ticket, description: e.target.value })} /></label>
                <label>Priority<select className="input" value={ticket.priority} onChange={e => setTicket({ ...ticket, priority: e.target.value })}>{['LOW', 'NORMAL', 'HIGH', 'URGENT'].map(p => <option key={p}>{p}</option>)}</select></label>
                <button className="btn btn-primary" disabled={ticketBusy}>{ticketBusy ? 'Submitting…' : 'Submit Support Ticket'}</button>
                {ticketMsg && <div role="status" style={{ fontSize: '0.84rem', color: 'var(--accent)' }}>{ticketMsg}</div>}
              </form>
              <h3 style={{ marginTop: '24px' }}>Your workspace tickets</h3>
              {historyError && <p role="alert">{historyError}</p>}
              {!tickets.length && !historyError && <p>No tickets yet.</p>}
              {tickets.map(t => <div key={t.id} style={{ borderTop: '1px solid var(--border-color)', padding: '10px 0' }}><strong>{t.subject}</strong><div>{t.status.replaceAll('_', ' ')} · {t.priority}</div><small>{t.id}</small></div>)}
            </>}
          </div>
        )}
      </main>
    </div>
  );
}
