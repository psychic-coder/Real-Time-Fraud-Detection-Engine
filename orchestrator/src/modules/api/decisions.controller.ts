import { Controller, Get, Query } from '@nestjs/common';
import { ApiOkResponse, ApiTags } from '@nestjs/swagger';
import { ApiService } from './api.service';
import { DecisionDto } from './dto/decision.dto';
import { RecentQueryDto } from './dto/query.dto';

@ApiTags('decisions')
@Controller('decisions')
export class DecisionsController {
  constructor(private readonly api: ApiService) {}

  @Get('recent')
  @ApiOkResponse({ type: DecisionDto, isArray: true })
  recent(@Query() query: RecentQueryDto): Promise<DecisionDto[]> {
    return this.api.recentDecisions(query.count);
  }
}
