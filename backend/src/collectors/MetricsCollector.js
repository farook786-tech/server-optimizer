import si from 'systeminformation';
import logger from '../utils/logger.js';

export default class MetricsCollector {
  constructor() {
    this.metrics = {};
    this.interval = null;
    this.collectionInterval = parseInt(process.env.METRICS_COLLECTION_INTERVAL || 5000);
    this.servers = new Map();
  }

  async start() {
    logger.info(`Starting metrics collection every ${this.collectionInterval}ms`);
    await this.collectMetrics(); // Initial collection
    
    this.interval = setInterval(async () => {
      await this.collectMetrics();
    }, this.collectionInterval);
  }

  stop() {
    if (this.interval) {
      clearInterval(this.interval);
      logger.info('Metrics collection stopped');
    }
  }

  async collectMetrics() {
    try {
      const timestamp = new Date().toISOString();
      
      // Collect CPU metrics
      const cpu = await si.currentLoad();
      const cpuInfo = await si.cpu();
      
      // Collect memory metrics
      const mem = await si.mem();
      
      // Collect disk metrics
      const disk = await si.fsSize();
      
      // Collect process metrics
      const processes = await si.processes();
      
      // Collect network metrics
      const network = await si.networkStats();

      // Get top processes by CPU - use processes() instead
      let processesData = [];
      let processesMemory = [];
      try {
        const allProcesses = await si.processes();
        // Sort by CPU usage
        processesData = allProcesses.list
          .filter(p => p.cpu)
          .sort((a, b) => (b.cpu || 0) - (a.cpu || 0))
          .slice(0, 10);
        
        // Sort by memory usage
        processesMemory = allProcesses.list
          .filter(p => p.memVsys)
          .sort((a, b) => (b.memVsys || 0) - (a.memVsys || 0))
          .slice(0, 10);
      } catch (err) {
        logger.warn('Error getting top processes:', err.message);
      }

      const metrics = {
        timestamp,
        cpu: {
          usage: cpu.currentLoad,
          cores: cpuInfo.cores,
          model: cpuInfo.model,
          speed: cpuInfo.speed,
        },
        memory: {
          total: mem.total,
          used: mem.used,
          available: mem.available,
          percentUsed: (mem.used / mem.total) * 100,
        },
        disk: disk.map(d => ({
          filesystem: d.fs,
          size: d.size,
          used: d.used,
          available: d.available,
          percentUsed: (d.used / d.size) * 100,
          mount: d.mount,
        })),
        processes: {
          total: processes.all,
          running: processes.running,
          blocked: processes.blocked,
          sleep: processes.sleeping,
          zombie: processes.zombie || 0,
          stopped: processes.stopped || 0,
        },
        topCpuProcesses: processesData.slice(0, 10),
        topMemoryProcesses: processesMemory.slice(0, 10),
        network: network.map(n => ({
          iface: n.iface,
          rx_bytes: n.rx_bytes,
          tx_bytes: n.tx_bytes,
          rx_sec: n.rx_sec,
          tx_sec: n.tx_sec,
        })),
      };

      this.metrics = metrics;
      
      // Store in server map (for local server)
      this.servers.set('local', metrics);

      logger.debug(`Metrics collected - CPU: ${cpu.currentLoad.toFixed(2)}%, MEM: ${(mem.used / mem.total * 100).toFixed(2)}%`);

      return metrics;
    } catch (error) {
      logger.error('Error collecting metrics:', error);
      return null;
    }
  }

  getLatestMetrics() {
    return this.metrics;
  }

  getMetricsByServer(serverId) {
    return this.servers.get(serverId) || null;
  }

  getServers() {
    return Array.from(this.servers.keys());
  }

  getAllServersMetrics() {
    return Array.from(this.servers.entries()).map(([serverId, metrics]) => ({
      serverId,
      ...metrics,
    }));
  }
}
