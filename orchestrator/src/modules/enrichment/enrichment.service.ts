import { Injectable, OnModuleInit } from '@nestjs/common';
import { ConfigService } from '@nestjs/config';
import axios, { AxiosInstance } from 'axios';
import CircuitBreaker from 'opossum';
import { AppConfig } from '../../config/configuration';
import { StructuredLogger } from '../../common/logger/structured-logger.service';

export interface GraphSignal {
  ring_id: number | null;
  size: number;
  density: number;
  is_ring: boolean;
}

export interface SimilaritySignal {
  max_similarity: number;
  flag: boolean;
  neighbor_count: number;
}

@Injectable()
export class EnrichmentService implements OnModuleInit {
  private http!: AxiosInstance;
  private graphBreaker!: CircuitBreaker<[string], GraphSignal | null>;
  private similarityBreaker!: CircuitBreaker<[string], SimilaritySignal | null>;
  private graphBaseUrl!: string;
  private similarityBaseUrl!: string;

  constructor(
    private readonly config: ConfigService<AppConfig, true>,
    private readonly logger: StructuredLogger,
  ) {}

  onModuleInit(): void {
    const enrichment = this.config.get('enrichment', { infer: true });
    this.graphBaseUrl = enrichment.graphServiceUrl;
    this.similarityBaseUrl = enrichment.similarityServiceUrl;
    this.http = axios.create({ timeout: enrichment.circuitBreakerTimeoutMs });

    const options: CircuitBreaker.Options = {
      timeout: enrichment.circuitBreakerTimeoutMs,
      errorThresholdPercentage: enrichment.circuitBreakerErrorThresholdPercent,
      resetTimeout: 10_000,
    };

    this.graphBreaker = new CircuitBreaker(
      (accountId: string) => this.callGraph(accountId),
      options,
    );
    this.graphBreaker.fallback((accountId: string) => {
      this.logger.warn('degraded mode', {
        account_id: accountId,
        dependency: 'graph-service',
        breaker_open: this.graphBreaker.opened,
      });
      return null;
    });

    this.similarityBreaker = new CircuitBreaker(
      (transactionId: string) => this.callSimilarity(transactionId),
      options,
    );
    this.similarityBreaker.fallback((transactionId: string) => {
      this.logger.warn('degraded mode', {
        transaction_id: transactionId,
        dependency: 'similarity-service',
        breaker_open: this.similarityBreaker.opened,
      });
      return null;
    });
  }

  private async callGraph(accountId: string): Promise<GraphSignal> {
    const url = `${this.graphBaseUrl}/enrich/account/${encodeURIComponent(accountId)}`;
    const { data } = await this.http.get<GraphSignal>(url);
    return data;
  }

  private async callSimilarity(transactionId: string): Promise<SimilaritySignal> {
    const url = `${this.similarityBaseUrl}/enrich/transaction/${encodeURIComponent(transactionId)}`;
    const { data } = await this.http.get<SimilaritySignal>(url);
    return data;
  }

  graphEnrich(accountId: string): Promise<GraphSignal | null> {
    return this.graphBreaker.fire(accountId);
  }

  similarityEnrich(transactionId: string): Promise<SimilaritySignal | null> {
    return this.similarityBreaker.fire(transactionId);
  }
}
