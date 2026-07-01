import MetricsCollector from '../../backend/src/collectors/MetricsCollector.js';

describe('MetricsCollector', () => {
  let collector;

  beforeEach(() => {
    collector = new MetricsCollector();
  });

  afterEach(() => {
    collector.stop();
  });

  test('should initialize with default config', () => {
    expect(collector.collectionInterval).toBeGreaterThan(0);
    expect(collector.servers.size).toBe(0);
  });

  test('should collect metrics when started', async () => {
    await collector.collectMetrics();
    const metrics = collector.getLatestMetrics();
    
    expect(metrics).toBeDefined();
    expect(metrics.cpu).toBeDefined();
    expect(metrics.memory).toBeDefined();
    expect(metrics.disk).toBeDefined();
    expect(metrics.processes).toBeDefined();
  }, 10000);

  test('should have valid CPU data', async () => {
    await collector.collectMetrics();
    const metrics = collector.getLatestMetrics();
    
    expect(metrics.cpu.usage).toBeGreaterThanOrEqual(0);
    expect(metrics.cpu.usage).toBeLessThanOrEqual(100);
    expect(metrics.cpu.cores).toBeGreaterThan(0);
  }, 10000);

  test('should have valid memory data', async () => {
    await collector.collectMetrics();
    const metrics = collector.getLatestMetrics();
    
    expect(metrics.memory.total).toBeGreaterThan(0);
    expect(metrics.memory.used).toBeGreaterThanOrEqual(0);
    expect(metrics.memory.percentUsed).toBeGreaterThanOrEqual(0);
    expect(metrics.memory.percentUsed).toBeLessThanOrEqual(100);
  }, 10000);

  test('should have valid disk data', async () => {
    await collector.collectMetrics();
    const metrics = collector.getLatestMetrics();
    
    expect(Array.isArray(metrics.disk)).toBe(true);
    expect(metrics.disk.length).toBeGreaterThan(0);
    
    metrics.disk.forEach(disk => {
      expect(disk.mount).toBeDefined();
      expect(disk.percentUsed).toBeGreaterThanOrEqual(0);
      expect(disk.percentUsed).toBeLessThanOrEqual(100);
    });
  }, 10000);
});
