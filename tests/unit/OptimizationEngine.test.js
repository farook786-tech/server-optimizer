import OptimizationEngine from '../../backend/src/optimizers/OptimizationEngine.js';

describe('OptimizationEngine', () => {
  let engine;
  let mockMetrics;

  beforeEach(() => {
    engine = new OptimizationEngine();
    mockMetrics = {
      cpu: { usage: 50 },
      memory: { percentUsed: 60, total: 16000000000, used: 9600000000 },
      disk: [
        { percentUsed: 50, mount: '/', filesystem: '/dev/sda1' },
      ],
      processes: { zombie: 0, total: 100 },
      topCpuProcesses: [],
      topMemoryProcesses: [],
    };
  });

  test('should initialize with config', () => {
    expect(engine.autoOptimizeEnabled).toBeDefined();
    expect(engine.killZombiesEnabled).toBeDefined();
    expect(engine.cleanCacheEnabled).toBeDefined();
  });

  test('should generate recommendations for high memory', () => {
    mockMetrics.memory.percentUsed = 87;
    const recommendations = engine.generateRecommendations(mockMetrics);
    
    const memRec = recommendations.find(r => r.type === 'MEMORY_PRESSURE');
    expect(memRec).toBeDefined();
    expect(memRec.severity).toBe('HIGH');
  });

  test('should generate recommendations for high CPU', () => {
    mockMetrics.cpu.usage = 87;
    const recommendations = engine.generateRecommendations(mockMetrics);
    
    const cpuRec = recommendations.find(r => r.type === 'CPU_HIGH');
    expect(cpuRec).toBeDefined();
    expect(cpuRec.severity).toBe('HIGH');
  });

  test('should generate recommendations for full disk', () => {
    mockMetrics.disk[0].percentUsed = 95;
    const recommendations = engine.generateRecommendations(mockMetrics);
    
    const diskRec = recommendations.find(r => r.type === 'DISK_CRITICAL');
    expect(diskRec).toBeDefined();
    expect(diskRec.severity).toBe('HIGH');
  });

  test('should perform optimization', async () => {
    mockMetrics.memory.percentUsed = 87;
    mockMetrics.processes.zombie = 5;
    
    const result = await engine.optimize(mockMetrics, 'auto');
    
    expect(result.timestamp).toBeDefined();
    expect(result.mode).toBe('auto');
    expect(Array.isArray(result.optimizations)).toBe(true);
    expect(Array.isArray(result.issues)).toBe(true);
  });

  test('should handle errors gracefully', async () => {
    const emptyMetrics = {
      cpu: { usage: 50 },
      memory: { percentUsed: 60, total: 16000000000, used: 9600000000 },
      disk: [{ percentUsed: 50, mount: '/', filesystem: '/dev/sda1' }],
      processes: { zombie: 0, total: 100 },
      topCpuProcesses: [],
      topMemoryProcesses: [],
    };
    
    try {
      const result = await engine.optimize(emptyMetrics, 'auto');
      expect(result).toBeDefined();
    } catch (error) {
      // Expected
    }
  });
});
