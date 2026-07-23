import {
  Inject,
  Injectable,
  OnModuleDestroy,
  OnModuleInit,
} from '@nestjs/common';
import { ConfigService } from '@nestjs/config';
import Redis from 'ioredis';
import { AppConfig } from '../../config/configuration';
import { StructuredLogger } from '../../common/logger/structured-logger.service';
import { REDIS_CLIENT } from '../../redis/redis.module';
import { EnrichmentService } from '../enrichment/enrichment.service';
import { RiskDecisionService } from '../risk/risk-decision.service';
import { EventsGateway } from '../../gateways/events.gateway';
import { DecisionEvent, ScoredEvent } from './decision.types';

const CONSUMER_NAME = `orch-${process.pid}`;
const READ_BLOCK_MS = 5000;
const READ_COUNT = 10;

// Stateless consumer-group loop: Redis tracks delivery so replicas never double-process.
@Injectable()
export class ScoredConsumerService implements OnModuleInit, OnModuleDestroy {
  private running = false;
  private scoredStream!: string;
  private decisionsStream!: string;
  private group!: string;

  constructor(
    @Inject(REDIS_CLIENT) private readonly redis: Redis,
    private readonly config: ConfigService<AppConfig, true>,
    private readonly enrichment: EnrichmentService,
    private readonly risk: RiskDecisionService,
    private readonly gateway: EventsGateway,
    private readonly logger: StructuredLogger,
  ) {}

  async onModuleInit(): Promise<void> {
    const streams = this.config.get('streams', { infer: true });
    this.scoredStream = streams.scored;
    this.decisionsStream = streams.decisions;
    this.group = this.config.get('consumerGroup', { infer: true });

    await this.ensureGroup();
    this.running = true;
    void this.loop();
    this.logger.log('scored consumer started', {
      stream: this.scoredStream,
      group: this.group,
      consumer: CONSUMER_NAME,
    });
  }

  onModuleDestroy(): void {
    this.running = false;
  }

  private async ensureGroup(): Promise<void> {
    try {
      await this.redis.xgroup(
        'CREATE',
        this.scoredStream,
        this.group,
        '$',
        'MKSTREAM',
      );
    } catch (err) {
      // BUSYGROUP => group already exists; any other error is real.
      if (!(err instanceof Error) || !err.message.includes('BUSYGROUP')) {
        throw err;
      }
    }
  }

  private async loop(): Promise<void> {
    while (this.running) {
      try {
        const response = (await this.redis.xreadgroup(
          'GROUP',
          this.group,
          CONSUMER_NAME,
          'COUNT',
          READ_COUNT,
          'BLOCK',
          READ_BLOCK_MS,
          'STREAMS',
          this.scoredStream,
          '>',
        )) as [string, [string, string[]][]][] | null;

        if (!response) {
          continue;
        }

        for (const [, entries] of response) {
          for (const [id, fields] of entries) {
            await this.handleEntry(id, fields);
          }
        }
      } catch (err) {
        if (this.running) {
          this.logger.error('consumer loop error', {
            error: err instanceof Error ? err.message : String(err),
          });
          await new Promise((r) => setTimeout(r, 1000));
        }
      }
    }
  }

  private async handleEntry(id: string, fields: string[]): Promise<void> {
    const dataIndex = fields.indexOf('data');
    if (dataIndex === -1 || dataIndex + 1 >= fields.length) {
      // Malformed entry — ack it so it does not block the group forever.
      await this.redis.xack(this.scoredStream, this.group, id);
      this.logger.warn('scored entry missing data field', { entry_id: id });
      return;
    }

    let scored: ScoredEvent;
    try {
      scored = JSON.parse(fields[dataIndex + 1]) as ScoredEvent;
    } catch {
      await this.redis.xack(this.scoredStream, this.group, id);
      this.logger.warn('scored entry invalid JSON', { entry_id: id });
      return;
    }

    try {
      const decision = await this.buildDecision(scored);
      await this.redis.xadd(
        this.decisionsStream,
        '*',
        'data',
        JSON.stringify(decision),
      );
      await this.redis.xack(this.scoredStream, this.group, id);
      this.gateway.emitDecision(decision);
      this.logger.log('decision produced', {
        transaction_id: decision.transaction_id,
        account_id: decision.account_id,
        decision: decision.decision,
        degraded: decision.degraded,
        latency_ms: decision.latency_ms,
      });
    } catch (err) {
      // Do not ack: leave the entry pending for redelivery/recovery.
      this.logger.error('failed to process scored event', {
        transaction_id: scored.transaction_id,
        error: err instanceof Error ? err.message : String(err),
      });
    }
  }

  private async buildDecision(scored: ScoredEvent): Promise<DecisionEvent> {
    const [graph, similarity] = await Promise.all([
      this.enrichment.graphEnrich(scored.account_id),
      this.enrichment.similarityEnrich(scored.transaction_id),
    ]);

    // null signal => that dependency was degraded (breaker open / call failed).
    const degraded = graph === null || similarity === null;
    const graphRing = graph?.is_ring ?? false;
    const similarityDup = similarity?.flag ?? false;

    const { decision, reasons } = this.risk.decide({
      fraud_score: scored.fraud_score,
      graph_ring: graphRing,
      similarity_dup: similarityDup,
    });
    if (degraded) {
      reasons.push('degraded');
    }

    const decidedAt = new Date();
    const txTime = Date.parse(scored.timestamp);
    const latencyMs = Number.isFinite(txTime)
      ? Math.max(0, decidedAt.getTime() - txTime)
      : 0;

    return {
      transaction_id: scored.transaction_id,
      account_id: scored.account_id,
      dest_account_id: scored.dest_account_id,
      type: scored.type,
      amount: scored.amount,
      fraud_score: scored.fraud_score,
      decision,
      reasons,
      graph_ring: graphRing,
      similarity_dup: similarityDup,
      degraded,
      is_fraud: scored.is_fraud,
      tx_timestamp: scored.timestamp,
      decided_at: decidedAt.toISOString(),
      latency_ms: latencyMs,
    };
  }
}
