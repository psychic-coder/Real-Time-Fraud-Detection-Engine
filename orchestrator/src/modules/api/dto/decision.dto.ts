import { ApiProperty } from '@nestjs/swagger';

export class DecisionDto {
  @ApiProperty({ example: 'stream entry id', description: 'Redis stream entry id.' })
  entry_id!: string;

  @ApiProperty()
  transaction_id!: string;

  @ApiProperty()
  account_id!: string;

  @ApiProperty()
  dest_account_id!: string;

  @ApiProperty()
  type!: string;

  @ApiProperty()
  amount!: number;

  @ApiProperty()
  fraud_score!: number;

  @ApiProperty({ enum: ['ALLOW', 'REVIEW', 'DECLINE'] })
  decision!: string;

  @ApiProperty({ type: [String] })
  reasons!: string[];

  @ApiProperty()
  graph_ring!: boolean;

  @ApiProperty()
  similarity_dup!: boolean;

  @ApiProperty()
  degraded!: boolean;

  @ApiProperty()
  is_fraud!: number;

  @ApiProperty()
  tx_timestamp!: string;

  @ApiProperty()
  decided_at!: string;

  @ApiProperty()
  latency_ms!: number;
}
