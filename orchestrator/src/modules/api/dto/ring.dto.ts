import { ApiProperty } from '@nestjs/swagger';

export class RingDto {
  @ApiProperty({ description: 'Redis stream entry id.' })
  entry_id!: string;

  @ApiProperty()
  correlation_id!: string;

  @ApiProperty()
  timestamp!: string;

  @ApiProperty()
  ring_id!: number;

  @ApiProperty({ type: [String] })
  account_ids!: string[];

  @ApiProperty()
  size!: number;

  @ApiProperty()
  density!: number;
}
