import axios from 'axios';
import { EnrichmentService } from '../src/modules/enrichment/enrichment.service';

jest.mock('axios');
const mockedAxios = axios as jest.Mocked<typeof axios>;

const mockGet = jest.fn();

function makeConfig() {
  return {
    get: jest.fn().mockReturnValue({
      graphServiceUrl: 'http://graph-service:8002',
      similarityServiceUrl: 'http://similarity-service:8003',
      circuitBreakerTimeoutMs: 30,
      circuitBreakerErrorThresholdPercent: 50,
    }),
  };
}

function makeLogger() {
  return { warn: jest.fn(), log: jest.fn(), error: jest.fn() };
}

describe('EnrichmentService circuit-breaker fallback', () => {
  let service: EnrichmentService;
  let logger: ReturnType<typeof makeLogger>;

  beforeEach(() => {
    jest.clearAllMocks();
    (mockedAxios.create as unknown as jest.Mock).mockReturnValue({ get: mockGet });
    logger = makeLogger();
    service = new EnrichmentService(makeConfig() as never, logger as never);
    service.onModuleInit();
  });

  it('returns a signal on a healthy graph call', async () => {
    mockGet.mockResolvedValueOnce({
      data: { ring_id: 5, size: 8, density: 0.6, is_ring: true },
    });
    const result = await service.graphEnrich('C123');
    expect(result).toEqual({ ring_id: 5, size: 8, density: 0.6, is_ring: true });
    expect(logger.warn).not.toHaveBeenCalled();
  });

  it('falls back to null and logs "degraded mode" when the graph call rejects', async () => {
    mockGet.mockRejectedValue(new Error('connection refused'));
    const result = await service.graphEnrich('C123');
    expect(result).toBeNull();
    expect(logger.warn).toHaveBeenCalledWith(
      'degraded mode',
      expect.objectContaining({ account_id: 'C123', dependency: 'graph-service' }),
    );
  });

  it('falls back to null and logs "degraded mode" when the similarity call rejects', async () => {
    mockGet.mockRejectedValue(new Error('boom'));
    const result = await service.similarityEnrich('tx-1');
    expect(result).toBeNull();
    expect(logger.warn).toHaveBeenCalledWith(
      'degraded mode',
      expect.objectContaining({
        transaction_id: 'tx-1',
        dependency: 'similarity-service',
      }),
    );
  });

  it('falls back to null on timeout (breaker timeout elapses before resolve)', async () => {
    mockGet.mockImplementation(
      () =>
        new Promise((resolve) => {
          // .unref() so this pending timer never keeps the jest worker alive.
          setTimeout(() => resolve({ data: {} }), 500).unref();
        }),
    );
    const result = await service.graphEnrich('C999');
    expect(result).toBeNull();
    expect(logger.warn).toHaveBeenCalledWith(
      'degraded mode',
      expect.objectContaining({ account_id: 'C999' }),
    );
  });
});
