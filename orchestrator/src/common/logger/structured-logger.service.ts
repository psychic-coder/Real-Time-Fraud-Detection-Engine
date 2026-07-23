import { Injectable, LoggerService, Scope } from '@nestjs/common';

export interface LogContext {
  transaction_id?: string;
  account_id?: string;
  [key: string]: unknown;
}

type Level = 'log' | 'warn' | 'error' | 'debug' | 'verbose';

@Injectable({ scope: Scope.TRANSIENT })
export class StructuredLogger implements LoggerService {
  private readonly serviceName = 'orchestrator';

  private write(level: Level, message: unknown, params: unknown[]): void {
    const ctx =
      params.length > 0 && params[0] && typeof params[0] === 'object'
        ? (params[0] as LogContext)
        : undefined;
    const line = {
      timestamp: new Date().toISOString(),
      service: this.serviceName,
      level,
      message: typeof message === 'string' ? message : JSON.stringify(message),
      ...(ctx ?? {}),
    };
    process.stdout.write(`${JSON.stringify(line)}\n`);
  }

  log(message: unknown, ...params: unknown[]): void {
    this.write('log', message, params);
  }

  warn(message: unknown, ...params: unknown[]): void {
    this.write('warn', message, params);
  }

  error(message: unknown, ...params: unknown[]): void {
    this.write('error', message, params);
  }

  debug(message: unknown, ...params: unknown[]): void {
    this.write('debug', message, params);
  }

  verbose(message: unknown, ...params: unknown[]): void {
    this.write('verbose', message, params);
  }
}
