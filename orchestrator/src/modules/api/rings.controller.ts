import { Controller, Get } from '@nestjs/common';
import { ApiOkResponse, ApiTags } from '@nestjs/swagger';
import { ApiService } from './api.service';
import { RingDto } from './dto/ring.dto';

// Contract: XREVRANGE stream:graph-flags COUNT 50 for the frontend viz.
const RINGS_COUNT = 50;

@ApiTags('rings')
@Controller('rings')
export class RingsController {
  constructor(private readonly api: ApiService) {}

  @Get()
  @ApiOkResponse({ type: RingDto, isArray: true })
  rings(): Promise<RingDto[]> {
    return this.api.recentRings(RINGS_COUNT);
  }
}
