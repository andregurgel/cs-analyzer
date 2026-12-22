import { useState } from 'react';
import { MapThumb, PageTitle, Panel, Pending, SIDES, ToggleField } from '@/components/common';
import { Legend, Radar } from '@/components/radar';
import { query, useApi, type MapStats, type Overview, type Positions } from '@/lib/api';
import { mapName, plural, value } from '@/lib/format';
import { cn } from '@/lib/utils';

function MapCard({ stats: m, active }: { stats: MapStats; active: boolean }) {
  return (
    <a
      href={`#/mapas/${m.map}`}
      aria-current={active ? 'true' : undefined}
      className={cn(
        'flex items-center gap-3 rounded-xl bg-card p-3 text-sm ring-1 ring-foreground/10 outline-none transition-shadow hover:ring-foreground/30 focus-visible:ring-2 focus-visible:ring-ring',
        active && 'ring-2 ring-kill hover:ring-kill',
      )}
    >
      <MapThumb map={m.map} className="size-14" />
      <span className="min-w-0">
        <span className="block font-medium">{mapName(m.map)}</span>
        <span className="block text-muted-foreground tabular-nums">
          Ganhou {m.wins} de {m.matches}
        </span>
        <span className="block text-muted-foreground tabular-nums">K/D {value(m.kd)}</span>
      </span>
    </a>
  );
}

function SideRate({ side, rate, rounds }: { side: string; rate: number | null; rounds: number }) {
  return (
    <div className="space-y-1.5">
      <p className="flex justify-between">
        <span>Rodadas de {side} ganhas</span>
        <span className="font-semibold tabular-nums">{value(rate, '%')}</span>
      </p>
      <div className="relative h-2 rounded-full bg-muted" aria-hidden="true">
        <span className="absolute inset-y-0 left-0 rounded-full bg-foreground/70" style={{ width: `${rate ?? 0}%` }} />
        <span className="absolute -inset-y-0.5 left-1/2 w-px bg-foreground/50" />
      </div>
      <p className="text-xs text-muted-foreground">{plural(rounds, 'rodada', 'rodadas')}</p>
    </div>
  );
}

function Detail({ stats, version }: { stats: MapStats; version: number }) {
  const [side, setSide] = useState('all');
  const [show, setShow] = useState('all');
  const [duels, setDuels] = useState('all');
  const params = {
    map: stats.map,
    side: side === 'all' ? undefined : side,
    opening: duels === 'opening' || undefined,
  };
  const { data, error } = useApi<Positions>(`/api/positions?${query(params)}`, version);
  const points = data?.points.filter((p) => show === 'all' || p.type === show) ?? [];
  return (
    <div className="grid items-start gap-4 lg:grid-cols-[18rem_1fr]">
      <Panel title={mapName(stats.map)} description={plural(stats.matches, 'partida', 'partidas')}>
        <div className="space-y-5">
          <SideRate side="CT" rate={stats.win_ct} rounds={stats.rounds_ct} />
          <SideRate side="T" rate={stats.win_t} rounds={stats.rounds_t} />
          <dl className="grid grid-cols-3 gap-2 border-t pt-4">
            {[
              ['K/D', value(stats.kd)],
              ['ADR', value(stats.adr, '', 0)],
              ['KAST', value(stats.kast, '%')],
            ].map(([label, v]) => (
              <div key={label}>
                <dt className="text-xs text-muted-foreground">{label}</dt>
                <dd className="text-lg font-semibold tabular-nums">{v}</dd>
              </div>
            ))}
          </dl>
        </div>
      </Panel>
      <Panel
        title="Onde você mata e morre"
        description="Sua posição em cada kill e morte. Passe o mouse para ver os detalhes."
      >
        <div className="mb-4 flex flex-wrap items-end gap-x-4 gap-y-3">
          <ToggleField label="Lado" value={side} onChange={setSide} options={SIDES} />
          <ToggleField
            label="Mostrar"
            value={show}
            onChange={setShow}
            options={[
              ['all', 'Tudo'],
              ['kill', 'Kills'],
              ['death', 'Mortes'],
            ]}
          />
          <ToggleField
            label="Duelos"
            value={duels}
            onChange={setDuels}
            options={[
              ['all', 'Todos'],
              ['opening', 'Aberturas'],
            ]}
          />
          <div className="ml-auto">
            <Legend />
          </div>
        </div>
        {!data ? (
          <Pending error={error} />
        ) : (
          <div className={cn('grid gap-4', data.has_lower && 'xl:grid-cols-2')}>
            <Radar map={stats.map} level="upper" points={points} />
            {data.has_lower && <Radar map={stats.map} level="lower" points={points} />}
          </div>
        )}
      </Panel>
    </div>
  );
}

export function Maps({ version, picked }: { version: number; picked?: string }) {
  const { data, error } = useApi<Overview>('/api/overview?last=0', version);
  if (!data) return <Pending error={error} />;
  const stats = data.maps.find((m) => m.map === picked) ?? data.maps[0];
  return (
    <>
      <PageTitle title="Mapas">
        {stats ? 'Todas as partidas Premier analisadas.' : 'Nenhuma partida Premier analisada ainda.'}
      </PageTitle>
      {stats && (
        <div className="space-y-4">
          <nav aria-label="Mapas" className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
            {data.maps.map((m) => (
              <MapCard key={m.map} stats={m} active={m === stats} />
            ))}
          </nav>
          <Detail key={stats.map} stats={stats} version={version} />
        </div>
      )}
    </>
  );
}
