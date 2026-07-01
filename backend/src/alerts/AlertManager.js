import logger from '../utils/logger.js';

export default class AlertManager {
  constructor() {
    this.alerts = [];
    this.thresholds = {
      cpu: parseInt(process.env.CPU_THRESHOLD || 80),
      memory: parseInt(process.env.MEMORY_THRESHOLD || 85),
      disk: parseInt(process.env.DISK_THRESHOLD || 90),
    };
    this.checkInterval = parseInt(process.env.ALERT_CHECK_INTERVAL || 30000);
    this.interval = null;
    this.alertHistory = [];
    this.maxAlerts = 1000;
  }

  start() {
    logger.info(`Alert manager started (check interval: ${this.checkInterval}ms)`);
    this.interval = setInterval(() => {
      this.checkAlerts();
    }, this.checkInterval);
  }

  stop() {
    if (this.interval) {
      clearInterval(this.interval);
      logger.info('Alert manager stopped');
    }
  }

  checkAlerts() {
    // This will be called by routes with actual metrics
  }

  evaluateMetrics(metrics) {
    const newAlerts = [];
    const timestamp = new Date().toISOString();

    // CPU threshold
    if (metrics.cpu.usage > this.thresholds.cpu) {
      newAlerts.push({
        id: `alert_${Date.now()}_cpu`,
        type: 'CPU_HIGH',
        severity: metrics.cpu.usage > 95 ? 'CRITICAL' : 'WARNING',
        value: metrics.cpu.usage,
        threshold: this.thresholds.cpu,
        message: `CPU usage at ${metrics.cpu.usage.toFixed(2)}%`,
        timestamp,
        acknowledged: false,
      });
    }

    // Memory threshold
    if (metrics.memory.percentUsed > this.thresholds.memory) {
      newAlerts.push({
        id: `alert_${Date.now()}_mem`,
        type: 'MEMORY_HIGH',
        severity: metrics.memory.percentUsed > 95 ? 'CRITICAL' : 'WARNING',
        value: metrics.memory.percentUsed,
        threshold: this.thresholds.memory,
        message: `Memory usage at ${metrics.memory.percentUsed.toFixed(2)}%`,
        timestamp,
        acknowledged: false,
      });
    }

    // Disk threshold
    metrics.disk.forEach((disk) => {
      if (disk.percentUsed > this.thresholds.disk) {
        newAlerts.push({
          id: `alert_${Date.now()}_disk_${disk.filesystem}`,
          type: 'DISK_HIGH',
          severity: disk.percentUsed > 95 ? 'CRITICAL' : 'WARNING',
          value: disk.percentUsed,
          threshold: this.thresholds.disk,
          filesystem: disk.mount,
          message: `Disk ${disk.mount} at ${disk.percentUsed.toFixed(2)}%`,
          timestamp,
          acknowledged: false,
        });
      }
    });

    // Zombie processes
    if (metrics.processes.zombie > 5) {
      newAlerts.push({
        id: `alert_${Date.now()}_zombies`,
        type: 'ZOMBIE_PROCESSES',
        severity: 'WARNING',
        value: metrics.processes.zombie,
        message: `${metrics.processes.zombie} zombie processes detected`,
        timestamp,
        acknowledged: false,
      });
    }

    // Add new alerts
    this.alerts.push(...newAlerts);
    this.alertHistory.push(...newAlerts);

    // Keep history size reasonable
    if (this.alertHistory.length > this.maxAlerts) {
      this.alertHistory = this.alertHistory.slice(-this.maxAlerts);
    }

    // Remove acknowledged or old resolved alerts
    this.alerts = this.alerts.filter((alert) => {
      const alertAge = Date.now() - new Date(alert.timestamp).getTime();
      return !alert.acknowledged && alertAge < 3600000; // Keep for 1 hour
    });

    return newAlerts;
  }

  getActiveAlerts() {
    return this.alerts;
  }

  getAlertHistory(limit = 100) {
    return this.alertHistory.slice(-limit).reverse();
  }

  acknowledgeAlert(alertId) {
    const alert = this.alerts.find(a => a.id === alertId);
    if (alert) {
      alert.acknowledged = true;
      logger.info(`Alert ${alertId} acknowledged`);
      return true;
    }
    return false;
  }

  updateThresholds(newThresholds) {
    if (newThresholds.cpu) this.thresholds.cpu = newThresholds.cpu;
    if (newThresholds.memory) this.thresholds.memory = newThresholds.memory;
    if (newThresholds.disk) this.thresholds.disk = newThresholds.disk;
    logger.info('Alert thresholds updated:', this.thresholds);
  }

  getThresholds() {
    return this.thresholds;
  }
}
