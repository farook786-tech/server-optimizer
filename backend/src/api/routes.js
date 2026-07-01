import logger from '../utils/logger.js';

export default function setupRoutes(app) {
  const { metricsCollector, optimizationEngine, alertManager } = app.locals;

  // ==================== Metrics Routes ====================
  
  app.get('/api/metrics/servers', (req, res) => {
    const servers = metricsCollector.getServers();
    res.json({
      servers,
      count: servers.length,
      timestamp: new Date().toISOString(),
    });
  });

  app.get('/api/metrics', (req, res) => {
    const metrics = metricsCollector.getLatestMetrics();
    if (!metrics) {
      return res.status(503).json({ error: 'Metrics not yet available' });
    }
    res.json(metrics);
  });

  app.get('/api/metrics/current', (req, res) => {
    const metrics = metricsCollector.getLatestMetrics();
    if (!metrics) {
      return res.status(503).json({ error: 'Metrics not yet available' });
    }

    // Send simplified view
    res.json({
      cpu: metrics.cpu.usage,
      memory: metrics.memory.percentUsed,
      disk: metrics.disk.map(d => ({
        mount: d.mount,
        percentUsed: d.percentUsed,
      })),
      processes: metrics.processes,
      timestamp: metrics.timestamp,
    });
  });

  app.get('/api/processes', (req, res) => {
    const metrics = metricsCollector.getLatestMetrics();
    if (!metrics) {
      return res.status(503).json({ error: 'Metrics not yet available' });
    }

    const limit = req.query.limit || 20;
    res.json({
      topCpuProcesses: metrics.topCpuProcesses.slice(0, limit),
      topMemoryProcesses: metrics.topMemoryProcesses.slice(0, limit),
      summary: metrics.processes,
      timestamp: metrics.timestamp,
    });
  });

  // ==================== Optimization Routes ====================

  app.post('/api/optimize', async (req, res) => {
    try {
      const metrics = metricsCollector.getLatestMetrics();
      if (!metrics) {
        return res.status(503).json({ error: 'Metrics not yet available' });
      }

      const mode = req.body.mode || 'auto';
      const result = await optimizationEngine.optimize(metrics, mode);

      // Evaluate alerts after optimization
      const alerts = alertManager.evaluateMetrics(metrics);

      res.json({
        optimization: result,
        newAlerts: alerts,
        timestamp: new Date().toISOString(),
      });
    } catch (error) {
      logger.error('Optimization error:', error);
      res.status(500).json({ error: error.message });
    }
  });

  app.get('/api/recommendations', (req, res) => {
    const metrics = metricsCollector.getLatestMetrics();
    if (!metrics) {
      return res.status(503).json({ error: 'Metrics not yet available' });
    }

    const recommendations = optimizationEngine.generateRecommendations(metrics);
    res.json({
      recommendations,
      count: recommendations.length,
      timestamp: new Date().toISOString(),
    });
  });

  // ==================== Alert Routes ====================

  app.get('/api/alerts', (req, res) => {
    const alerts = alertManager.getActiveAlerts();
    res.json({
      alerts,
      count: alerts.length,
      critical: alerts.filter(a => a.severity === 'CRITICAL').length,
      warning: alerts.filter(a => a.severity === 'WARNING').length,
      timestamp: new Date().toISOString(),
    });
  });

  app.get('/api/alerts/history', (req, res) => {
    const limit = req.query.limit || 100;
    const history = alertManager.getAlertHistory(limit);
    res.json({
      history,
      count: history.length,
      timestamp: new Date().toISOString(),
    });
  });

  app.post('/api/alerts/:alertId/acknowledge', (req, res) => {
    const { alertId } = req.params;
    const success = alertManager.acknowledgeAlert(alertId);
    res.json({
      success,
      alertId,
      timestamp: new Date().toISOString(),
    });
  });

  // ==================== Configuration Routes ====================

  app.get('/api/config/thresholds', (req, res) => {
    const thresholds = alertManager.getThresholds();
    res.json({
      thresholds,
      timestamp: new Date().toISOString(),
    });
  });

  app.put('/api/config/thresholds', (req, res) => {
    const { cpu, memory, disk } = req.body;

    if (!cpu || !memory || !disk) {
      return res.status(400).json({
        error: 'All thresholds (cpu, memory, disk) are required',
      });
    }

    if (cpu < 0 || cpu > 100 || memory < 0 || memory > 100 || disk < 0 || disk > 100) {
      return res.status(400).json({
        error: 'Thresholds must be between 0 and 100',
      });
    }

    alertManager.updateThresholds({ cpu, memory, disk });
    res.json({
      thresholds: alertManager.getThresholds(),
      message: 'Thresholds updated successfully',
      timestamp: new Date().toISOString(),
    });
  });

  // ==================== System Routes ====================

  app.get('/api/version', (req, res) => {
    res.json({
      version: '1.0.0',
      name: 'Server Optimizer',
      environment: process.env.NODE_ENV,
      timestamp: new Date().toISOString(),
    });
  });

  app.get('/api/status', (req, res) => {
    const metrics = metricsCollector.getLatestMetrics();
    const alerts = alertManager.getActiveAlerts();

    res.json({
      status: 'running',
      uptime: process.uptime(),
      metrics: {
        available: !!metrics,
        age: metrics ? Date.now() - new Date(metrics.timestamp).getTime() : null,
      },
      alerts: {
        active: alerts.length,
        critical: alerts.filter(a => a.severity === 'CRITICAL').length,
      },
      timestamp: new Date().toISOString(),
    });
  });

  logger.info('API routes configured');
}
