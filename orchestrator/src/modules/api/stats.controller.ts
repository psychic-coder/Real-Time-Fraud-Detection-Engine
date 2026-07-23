import { Controller, Get } from '@nestjs/common';
import { ApiOkResponse, ApiTags } from '@nestjs/swagger';
import { ApiService } from './api.service';
import { StatsDto } from './dto/misc.dto';

@ApiTags('stats')
@Controller('stats')
export class StatsController {
  constructor(private readonly api: ApiService) {}

  @Get()
  @ApiOkResponse({ type: StatsDto })
  stats(): Promise<StatsDto> {
    return this.api.stats();
  }
}
