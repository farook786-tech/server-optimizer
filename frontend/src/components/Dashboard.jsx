import React, { useState, useEffect } from 'react';
import './Dashboard.css';

const Dashboard = () => {
  const [metrics, setMetrics] = useState(null);
  const [alerts, setAlerts] = useState([]);
  const [recommendations, setRecommendations] = useState([]);
  const [wsConnected, setWsConnected] = useState(false);
  const [optimizing, setOptimizing] = useState(false);
  const [history, setHistory] = useState({ cpu: [], memory: [], time: [] });

  useEffect(() => {
    // Fetch initial data
    fetchMetrics();
    fetchAlerts();
    fetchRecommendations();

    // Connect to WebSocket for real-time updates
    let websocket;
    const connectWebSocket = () => {
      try {
        const wsUrl = `ws://localhost:5000`;
        websocket = new WebSocket(wsUrl);

        websocket.onopen = () => {
          setWsConnected(true);
          console.log('✅ WebSocket connected');
        };
        websocket.onmessage = (event) => {
          try {
            const data = JSON.parse(event.data);
            if (data.type === 'metrics' && data.data) {
              setMetrics(data.data);
              updateHistory(data.data);
            }
          } catch (e) {
            console.error('Failed to parse WebSocket data:', e);
          }
        };
        websocket.onerror = (error) => {
          console.error('WebSocket error:', error);
          setWsConnected(false);
        };
        websocket.onclose = () => {
          console.log('WebSocket disconnected, will reconnect in 5s...');
          setWsConnected(false);
          // Auto-reconnect after 5 seconds
          setTimeout(connectWebSocket, 5000);
        };
      } catch (e) {
        console.error('Failed to connect WebSocket:', e);
        setWsConnected(false);
        setTimeout(connectWebSocket, 5000);
      }
    };

    connectWebSocket();

    // Poll for metrics every 5 seconds as fallback
    const metricsInterval = setInterval(() => {
      fetchMetrics();
    }, 5000);

    return () => {
      if (websocket) websocket.close();
      clearInterval(metricsInterval);
    };
  }, []);

  const updateHistory = (newMetrics) => {
    setHistory(prev => ({
      cpu: [...prev.cpu.slice(-19), newMetrics.cpu?.usage || 0],
      memory: [...prev.memory.slice(-19), newMetrics.memory?.percentUsed || 0],
      time: [...prev.time.slice(-19), new Date().toLocaleTimeString()]
    }));
  };

  const fetchMetrics = async () => {
    try {
      const res = await fetch('http://localhost:5000/api/metrics');
      if (!res.ok) throw new Error('Failed to fetch');
      const data = await res.json();
      setMetrics(data);
      updateHistory(data);
    } catch (error) {
      console.error('Failed to fetch metrics:', error);
      // Retry after 2 seconds
      setTimeout(() => fetchMetrics(), 2000);
    }
  };

  const fetchAlerts = async () => {
    try {
      const res = await fetch('http://localhost:5000/api/alerts');
      if (!res.ok) throw new Error('Failed to fetch');
      const data = await res.json();
      setAlerts(data.alerts || []);
    } catch (error) {
      console.error('Failed to fetch alerts:', error);
    }
  };

  const fetchRecommendations = async () => {
    try {
      const res = await fetch('http://localhost:5000/api/recommendations');
      if (!res.ok) throw new Error('Failed to fetch');
      const data = await res.json();
      setRecommendations(data.recommendations || []);
    } catch (error) {
      console.error('Failed to fetch recommendations:', error);
    }
  };

  const triggerOptimization = async () => {
    setOptimizing(true);
    try {
      const res = await fetch('http://localhost:5000/api/optimize', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ mode: 'auto' })
      });
      const data = await res.json();
      setTimeout(() => {
        fetchMetrics();
        fetchAlerts();
        fetchRecommendations();
        setOptimizing(false);
      }, 1500);
    } catch (error) {
      console.error('Optimization failed:', error);
      setOptimizing(false);
    }
  };

  const getHealthStatus = (cpu, memory, disk) => {
    if (cpu > 85 || memory > 85 || disk > 90) return 'critical';
    if (cpu > 70 || memory > 70 || disk > 75) return 'warning';
    return 'healthy';
  };

  const getStatusColor = (value, thresholds = { warning: 70, critical: 85 }) => {
    if (value >= thresholds.critical) return '#ff4757';
    if (value >= thresholds.warning) return '#ffa502';
    return '#00b894';
  };

  if (!metrics) return (
    <div className="loading">
      <div className="spinner"></div>
      <p>Loading dashboard...</p>
    </div>
  );

  const health = getHealthStatus(metrics.cpu?.usage, metrics.memory?.percentUsed, metrics.disk[0]?.percentUsed);

  return (
    <div className="dashboard">
      <header className="header">
        <div className="header-content">
          <div className="header-title">
            <h1>🚀 Server Optimizer</h1>
            <p>Enterprise Real-Time Monitoring</p>
          </div>
          <div className={`status-badge status-${health}`}>
            <span className="status-dot"></span>
            {health === 'healthy' && 'All Systems Operational'}
            {health === 'warning' && 'Resource Warning'}
            {health === 'critical' && 'Critical Alert'}
          </div>
        </div>
        <div className="header-stats">
          <div className="ws-indicator">
            <span className={`ws-dot ${wsConnected ? 'connected' : 'disconnected'}`}></span>
            {wsConnected ? 'Live' : 'Offline'}
          </div>
          <div className="timestamp">{new Date().toLocaleTimeString()}</div>
        </div>
      </header>

      <div className="top-metrics">
        <div className="metric-tile cpu-tile">
          <div className="metric-header">
            <h3>CPU Usage</h3>
            <span className="metric-icon">⚙️</span>
          </div>
          <div className="metric-body">
            <div className="large-value" style={{ color: getStatusColor(metrics.cpu?.usage) }}>
              {metrics.cpu?.usage?.toFixed(1)}%
            </div>
            <div className="metric-info">
              <small>{metrics.cpu?.cores || 0} cores @ {metrics.cpu?.speed || 0} MHz</small>
            </div>
            <div className="sparkline">
              {history.cpu.map((val, i) => (
                <div
                  key={i}
                  className="sparkline-bar"
                  style={{
                    height: `${(val / 100) * 30}px`,
                    backgroundColor: getStatusColor(val)
                  }}
                ></div>
              ))}
            </div>
          </div>
        </div>

        <div className="metric-tile memory-tile">
          <div className="metric-header">
            <h3>Memory Usage</h3>
            <span className="metric-icon">📊</span>
          </div>
          <div className="metric-body">
            <div className="large-value" style={{ color: getStatusColor(metrics.memory?.percentUsed) }}>
              {metrics.memory?.percentUsed?.toFixed(1)}%
            </div>
            <div className="metric-info">
              <small>{(metrics.memory?.used / 1024 / 1024 / 1024).toFixed(1)}GB / {(metrics.memory?.total / 1024 / 1024 / 1024).toFixed(1)}GB</small>
            </div>
            <div className="sparkline">
              {history.memory.map((val, i) => (
                <div
                  key={i}
                  className="sparkline-bar"
                  style={{
                    height: `${(val / 100) * 30}px`,
                    backgroundColor: getStatusColor(val)
                  }}
                ></div>
              ))}
            </div>
          </div>
        </div>

        <div className="metric-tile disk-tile">
          <div className="metric-header">
            <h3>Disk Usage</h3>
            <span className="metric-icon">💾</span>
          </div>
          <div className="metric-body">
            <div className="large-value" style={{ color: getStatusColor(metrics.disk[0]?.percentUsed, { warning: 75, critical: 90 }) }}>
              {metrics.disk[0]?.percentUsed?.toFixed(1)}%
            </div>
            <div className="metric-info">
              <small>{metrics.disk[0]?.mount}</small>
            </div>
            <div className="circular-progress">
              <svg viewBox="0 0 100 100">
                <circle cx="50" cy="50" r="45" className="circle-bg"></circle>
                <circle
                  cx="50"
                  cy="50"
                  r="45"
                  className="circle-progress"
                  style={{
                    strokeDashoffset: 283 - (283 * metrics.disk[0]?.percentUsed) / 100,
                    stroke: getStatusColor(metrics.disk[0]?.percentUsed, { warning: 75, critical: 90 })
                  }}
                ></circle>
              </svg>
            </div>
          </div>
        </div>

        <div className="metric-tile processes-tile">
          <div className="metric-header">
            <h3>System</h3>
            <span className="metric-icon">⚡</span>
          </div>
          <div className="metric-body">
            <div className="stats-grid">
              <div className="stat">
                <div className="stat-value">{metrics.processes?.total}</div>
                <div className="stat-label">Processes</div>
              </div>
              <div className="stat">
                <div className="stat-value">{metrics.topCpuProcesses?.length || 0}</div>
                <div className="stat-label">Top CPU</div>
              </div>
              <div className="stat">
                <div className="stat-value">{metrics.network?.length || 0}</div>
                <div className="stat-label">Interfaces</div>
              </div>
            </div>
          </div>
        </div>
      </div>

      <div className="actions">
        <button
          className={`btn btn-primary ${optimizing ? 'btn-loading' : ''}`}
          onClick={triggerOptimization}
          disabled={optimizing}
        >
          {optimizing ? (
            <>
              <span className="spinner-small"></span> Optimizing...
            </>
          ) : (
            <>⚡ Run Optimization</>
          )}
        </button>
        <button className="btn btn-secondary" onClick={fetchMetrics}>
          🔄 Refresh Now
        </button>
        <button className="btn btn-tertiary" onClick={() => { fetchAlerts(); fetchRecommendations(); }}>
          🔔 Update Alerts
        </button>
      </div>

      {alerts.length > 0 && (
        <div className="card alerts-card">
          <div className="card-header">
            <h3>🚨 Active Alerts</h3>
            <span className="alert-count">{alerts.length}</span>
          </div>
          <div className="alerts-list">
            {alerts.slice(0, 6).map((alert, idx) => (
              <div key={idx} className={`alert-item alert-${alert.severity?.toLowerCase() || 'info'}`}>
                <div className="alert-icon">
                  {alert.severity === 'CRITICAL' && '❌'}
                  {alert.severity === 'WARNING' && '⚠️'}
                  {alert.severity === 'INFO' && 'ℹ️'}
                </div>
                <div className="alert-content">
                  <div className="alert-type">{alert.type}</div>
                  <div className="alert-message">{alert.message}</div>
                  <div className="alert-time">{new Date(alert.timestamp).toLocaleTimeString()}</div>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {recommendations.length > 0 && (
        <div className="card recommendations-card">
          <div className="card-header">
            <h3>💡 Smart Recommendations</h3>
            <span className="rec-count">{recommendations.length}</span>
          </div>
          <div className="recommendations-list">
            {recommendations.slice(0, 5).map((rec, idx) => (
              <div key={idx} className={`recommendation rec-${rec.severity?.toLowerCase() || 'low'}`}>
                <div className="rec-icon">
                  {rec.severity === 'HIGH' && '🔴'}
                  {rec.severity === 'MEDIUM' && '🟡'}
                  {rec.severity === 'LOW' && '🟢'}
                </div>
                <div className="rec-content">
                  <div className="rec-message"><strong>{rec.message}</strong></div>
                  <div className="rec-action">{rec.action}</div>
                </div>
                <div className="rec-severity">{rec.severity}</div>
              </div>
            ))}
          </div>
        </div>
      )}

      {metrics.topCpuProcesses && metrics.topCpuProcesses.length > 0 && (
        <div className="card processes-card">
          <div className="card-header">
            <h3>🔥 Top CPU Processes</h3>
          </div>
          <div className="processes-table">
            <div className="table-header">
              <div className="col col-name">Process</div>
              <div className="col col-cpu">CPU %</div>
              <div className="col col-mem">Memory</div>
            </div>
            {metrics.topCpuProcesses.slice(0, 8).map((proc, idx) => (
              <div key={idx} className="table-row">
                <div className="col col-name">{proc.name}</div>
                <div className="col col-cpu">
                  <div className="progress-mini">
                    <div
                      className="progress-fill"
                      style={{
                        width: `${Math.min((proc.cpu || 0) * 5, 100)}%`,
                        backgroundColor: getStatusColor(Math.min((proc.cpu || 0) * 5, 100))
                      }}
                    ></div>
                  </div>
                  {(proc.cpu || 0).toFixed(2)}%
                </div>
                <div className="col col-mem">{(proc.memRss / 1024).toFixed(0)}MB</div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};

export default Dashboard;
