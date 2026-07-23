export interface AppConfig {
  service: string;
  port: number;
  logLevel: string;

  redis: {
    host: string;
    port: number;
  };

  streams: {
    scored: string;
    decisions: string;
    graphFlags: string;
  };

  consumerGroup: string;

  enrichment: {
    graphServiceUrl: string;
    similarityServiceUrl: string;
    circuitBreakerTimeoutMs: number;
    circuitBreakerErrorThresholdPercent: number;
  };

  risk: {
    mlDecline: number;
    mlReview: number;
  };
}

function num(value: string | undefined, fallback: number): number {
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : fallback;
}

function str(value: string | undefined, fallback: string): string {
  return value && value.length > 0 ? value : fallback;
}

export default (): AppConfig => ({
  service: 'orchestrator',
  port: num(process.env.ORCHESTRATOR_PORT, 3000),
  logLevel: str(process.env.LOG_LEVEL, 'info'),

  redis: {
    host: str(process.env.REDIS_HOST, 'localhost'),
    port: num(process.env.REDIS_PORT, 6379),
  },

  streams: {
    scored: str(process.env.STREAM_SCORED, 'stream:scored'),
    decisions: str(process.env.STREAM_DECISIONS, 'stream:decisions'),
    graphFlags: str(process.env.STREAM_GRAPH_FLAGS, 'stream:graph-flags'),
  },

  consumerGroup: str(process.env.ORCH_CONSUMER_GROUP, 'cg-orchestrator'),

  enrichment: {
    graphServiceUrl: str(process.env.GRAPH_SERVICE_URL, 'http://graph-service:8002'),
    similarityServiceUrl: str(
      process.env.SIMILARITY_SERVICE_URL,
      'http://similarity-service:8003',
    ),
    circuitBreakerTimeoutMs: num(process.env.CIRCUIT_BREAKER_TIMEOUT_MS, 2000),
    // Maps to opossum errorThresholdPercentage (percent of failing calls that trips open).
    circuitBreakerErrorThresholdPercent: num(
      process.env.CIRCUIT_BREAKER_ERROR_THRESHOLD,
      50,
    ),
  },

  risk: {
    mlDecline: num(process.env.RISK_ML_DECLINE, 0.9),
    mlReview: num(process.env.RISK_ML_REVIEW, 0.5),
  },
});
