import { Module } from '@nestjs/common';
import { ApiService } from './api.service';
import { HealthController } from './health.controller';
import { DecisionsController } from './decisions.controller';
import { RingsController } from './rings.controller';
import { StatsController } from './stats.controller';

@Module({
  controllers: [
    HealthController,
    DecisionsController,
    RingsController,
    StatsController,
  ],
  providers: [ApiService],
})
export class ApiModule {}
