import {
  OnGatewayConnection,
  OnGatewayDisconnect,
  WebSocketGateway,
  WebSocketServer,
} from '@nestjs/websockets';
import { Server, Socket } from 'socket.io';
import { StructuredLogger } from '../common/logger/structured-logger.service';
import { DecisionEvent } from '../modules/consumer/decision.types';

@WebSocketGateway({ cors: { origin: '*' } })
export class EventsGateway implements OnGatewayConnection, OnGatewayDisconnect {
  @WebSocketServer()
  private server!: Server;

  constructor(private readonly logger: StructuredLogger) {}

  handleConnection(client: Socket): void {
    this.logger.log('ws client connected', { client_id: client.id });
  }

  handleDisconnect(client: Socket): void {
    this.logger.log('ws client disconnected', { client_id: client.id });
  }

  emitDecision(decision: DecisionEvent): void {
    this.server?.emit('decision', decision);
  }

  emitRing(ring: unknown): void {
    this.server?.emit('ring', ring);
  }
}
