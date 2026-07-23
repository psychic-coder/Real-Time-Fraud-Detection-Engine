import { Module } from '@nestjs/common';
import { ConfigService } from '@nestjs/config';
import { AppConfig } from '../../config/configuration';
import { RiskDecisionService } from './risk-decision.service';

@Module({
  providers: [
    {
      provide: RiskDecisionService,
      inject: [ConfigService],
      useFactory: (config: ConfigService<AppConfig, true>): RiskDecisionService => {
        const risk = config.get('risk', { infer: true });
        return new RiskDecisionService({
          mlDecline: risk.mlDecline,
          mlReview: risk.mlReview,
        });
      },
    },
  ],
  exports: [RiskDecisionService],
})
export class RiskModule {}
