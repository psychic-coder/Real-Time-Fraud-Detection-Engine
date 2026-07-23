import { Module } from '@nestjs/common';
import { ConfigModule } from '@nestjs/config';
import configuration from './config/configuration';
import { LoggerModule } from './common/logger/logger.module';
import { RedisModule } from './redis/redis.module';
import { EventsModule } from './gateways/events.module';
import { ConsumerModule } from './modules/consumer/consumer.module';
import { ApiModule } from './modules/api/api.module';

@Module({
  imports: [
    ConfigModule.forRoot({
      isGlobal: true,
      load: [configuration],
    }),
    LoggerModule,
    RedisModule,
    EventsModule,
    ConsumerModule,
    ApiModule,
  ],
})
export class AppModule {}
