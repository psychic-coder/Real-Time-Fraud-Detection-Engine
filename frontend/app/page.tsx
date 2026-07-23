import ConnectionStatus from '@/components/ConnectionStatus';
import MetricsPanel from '@/components/MetricsPanel';
import TransactionFeed from '@/components/TransactionFeed';
import FlaggedPanel from '@/components/FlaggedPanel';
import RingGraph from '@/components/RingGraph';

export default function Page() {
  return (
    <main className="mx-auto flex min-h-screen max-w-[1600px] flex-col gap-4 p-4 md:p-6">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-lg font-semibold tracking-tight text-gray-100">
            Fraud Detection
            <span className="ml-2 text-sm font-normal text-gray-500">
              live decision monitor
            </span>
          </h1>
        </div>
        <ConnectionStatus />
      </header>

      <MetricsPanel />

      <div className="grid min-h-0 flex-1 grid-cols-1 gap-4 lg:grid-cols-3">
        <section className="lg:col-span-2 min-h-[420px] lg:min-h-0">
          <TransactionFeed />
        </section>
        <section className="min-h-[420px] lg:min-h-0">
          <FlaggedPanel />
        </section>
      </div>

      <div className="min-h-[380px]">
        <RingGraph />
      </div>
    </main>
  );
}
