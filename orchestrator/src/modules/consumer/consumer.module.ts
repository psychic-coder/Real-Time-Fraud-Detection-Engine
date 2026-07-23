import { Module } from '@nestjs/common';
import { EnrichmentModule } from '../enrichment/enrichment.module';
import { RiskModule } from '../risk/risk.module';
import { EventsModule } from '../../gateways/events.module';
import { ScoredConsumerService } from './scored-consumer.service';

@Module({
  imports: [EnrichmentModule, RiskModule, EventsModule],
  providers: [ScoredConsumerService],
})
export class ConsumerModule {}
