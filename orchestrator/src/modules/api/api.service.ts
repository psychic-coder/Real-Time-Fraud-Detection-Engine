import { Inject, Injectable } from '@nestjs/common';
import { ConfigService } from '@nestjs/config';
import Redis from 'ioredis';
import { AppConfig } from '../../config/configuration';
import { REDIS_CLIENT } from '../../redis/redis.module';
import { DecisionDto } from './dto/decision.dto';
import { RingDto } from './dto/ring.dto';
import { StatsDto } from './dto/misc.dto';

type StreamEntry = [string, string[]];

@Injectable()
export class ApiService {
  private readonly decisionsStream: string;
  private readonly graphFlagsStream: string;

  constructor(
    @Inject(REDIS_CLIENT) private readonly redis: Redis,
    config: ConfigService<AppConfig, true>,
  ) {
    const streams = config.get('streams', { infer: true });
    this.decisionsStream = streams.decisions;
    this.graphFlagsStream = streams.graphFlags;
  }

  private parseData<T>(fields: string[]): T | null {
    const idx = fields.indexOf('data');
    if (idx === -1 || idx + 1 >= fields.length) {
      return null;
    }
    try {
      return JSON.parse(fields[idx + 1]) as T;
    } catch {
      return null;
    }
  }

  private async xrevrange(stream: string, count: number): Promise<StreamEntry[]> {
    return (await this.redis.xrevrange(
      stream,
      '+',
      '-',
      'COUNT',
      count,
    )) as StreamEntry[];
  }

  async recentDecisions(count: number): Promise<DecisionDto[]> {
    const entries = await this.xrevrange(this.decisionsStream, count);
    const out: DecisionDto[] = [];
    for (const [id, fields] of entries) {
      const data = this.parseData<Omit<DecisionDto, 'entry_id'>>(fields);
      if (data) {
        out.push({ entry_id: id, ...data });
      }
    }
    return out;
  }

  async recentRings(count: number): Promise<RingDto[]> {
    const entries = await this.xrevrange(this.graphFlagsStream, count);
    const out: RingDto[] = [];
    for (const [id, fields] of entries) {
      const data = this.parseData<Omit<RingDto, 'entry_id'>>(fields);
      if (data) {
        out.push({ entry_id: id, ...data });
      }
    }
    return out;
  }

  async stats(): Promise<StatsDto> {
    const [decisionsTotal, ringsTotal] = await Promise.all([
      this.redis.xlen(this.decisionsStream).catch(() => 0),
      this.redis.xlen(this.graphFlagsStream).catch(() => 0),
    ]);

    const recent = await this.recentDecisions(100).catch(() => []);
    const byDecision: Record<string, number> = {};
    let degradedRecent = 0;
    for (const d of recent) {
      byDecision[d.decision] = (byDecision[d.decision] ?? 0) + 1;
      if (d.degraded) {
        degradedRecent += 1;
      }
    }

    return {
      decisions_total: decisionsTotal,
      by_decision: byDecision,
      degraded_recent: degradedRecent,
      rings_total: ringsTotal,
      timestamp: new Date().toISOString(),
    };
  }
}
