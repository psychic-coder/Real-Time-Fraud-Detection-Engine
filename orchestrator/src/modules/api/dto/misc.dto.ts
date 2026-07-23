import { ApiProperty } from '@nestjs/swagger';

export class HealthDto {
  @ApiProperty({ example: 'ok' })
  status!: string;

  @ApiProperty()
  service!: string;

  @ApiProperty()
  timestamp!: string;
}

export class StatsDto {
  @ApiProperty({ description: 'Total decisions currently in stream:decisions.' })
  decisions_total!: number;

  @ApiProperty({ description: 'Counts of the most recent decisions by outcome.' })
  by_decision!: Record<string, number>;

  @ApiProperty({ description: 'Number of recent decisions produced in degraded mode.' })
  degraded_recent!: number;

  @ApiProperty({ description: 'Total ring events in stream:graph-flags.' })
  rings_total!: number;

  @ApiProperty()
  timestamp!: string;
}
