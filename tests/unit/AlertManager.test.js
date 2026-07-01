import AlertManager from '../../backend/src/alerts/AlertManager.js';

describe('AlertManager', () => {
  let alertManager;
  let mockMetrics;

  beforeEach(() => {
    alertManager = new AlertManager();
    mockMetrics = {
      cpu: { usage: 50 },
      memory: { percentUsed: 60 },
      disk: [
        { percentUsed: 50, mount: '/' },
      ],
      processes: { zombie: 2 },
    };
  });

  afterEach(() => {
    alertManager.stop();
  });

  test('should initialize with default thresholds', () => {
    expect(alertManager.thresholds.cpu).toBe(80);
    expect(alertManager.thresholds.memory).toBe(85);
    expect(alertManager.thresholds.disk).toBe(90);
  });

  test('should not create alert when below threshold', () => {
    const alerts = alertManager.evaluateMetrics(mockMetrics);
    expect(alerts.length).toBe(0);
  });

  test('should create CPU alert when threshold exceeded', () => {
    mockMetrics.cpu.usage = 85;
    const alerts = alertManager.evaluateMetrics(mockMetrics);
    
    const cpuAlert = alerts.find(a => a.type === 'CPU_HIGH');
    expect(cpuAlert).toBeDefined();
    expect(cpuAlert.severity).toBe('WARNING');
  });

  test('should create CRITICAL alert when very high', () => {
    mockMetrics.cpu.usage = 98;
    const alerts = alertManager.evaluateMetrics(mockMetrics);
    
    const cpuAlert = alerts.find(a => a.type === 'CPU_HIGH');
    expect(cpuAlert.severity).toBe('CRITICAL');
  });

  test('should create memory alert', () => {
    mockMetrics.memory.percentUsed = 87;
    const alerts = alertManager.evaluateMetrics(mockMetrics);
    
    const memAlert = alerts.find(a => a.type === 'MEMORY_HIGH');
    expect(memAlert).toBeDefined();
  });

  test('should create disk alert', () => {
    mockMetrics.disk[0].percentUsed = 95;
    const alerts = alertManager.evaluateMetrics(mockMetrics);
    
    const diskAlert = alerts.find(a => a.type === 'DISK_HIGH');
    expect(diskAlert).toBeDefined();
  });

  test('should create zombie process alert', () => {
    mockMetrics.processes.zombie = 10;
    const alerts = alertManager.evaluateMetrics(mockMetrics);
    
    const zombieAlert = alerts.find(a => a.type === 'ZOMBIE_PROCESSES');
    expect(zombieAlert).toBeDefined();
  });

  test('should update thresholds', () => {
    alertManager.updateThresholds({ cpu: 70, memory: 75, disk: 80 });
    
    expect(alertManager.thresholds.cpu).toBe(70);
    expect(alertManager.thresholds.memory).toBe(75);
    expect(alertManager.thresholds.disk).toBe(80);
  });

  test('should acknowledge alert', () => {
    mockMetrics.cpu.usage = 85;
    const alerts = alertManager.evaluateMetrics(mockMetrics);
    const alertId = alerts[0].id;
    
    const success = alertManager.acknowledgeAlert(alertId);
    expect(success).toBe(true);
  });

  test('should maintain alert history', () => {
    for (let i = 0; i < 5; i++) {
      mockMetrics.cpu.usage = 85 + i;
      alertManager.evaluateMetrics(mockMetrics);
    }
    
    const history = alertManager.getAlertHistory();
    expect(history.length).toBeGreaterThan(0);
  });
});
