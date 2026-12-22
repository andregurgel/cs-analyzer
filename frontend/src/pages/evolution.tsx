import { useState } from 'react';
import { EvolutionCoach } from '@/components/ai';
import {
  mapOption, PageTitle, Panel, Pending, SelectField, SIDES, Stat, ToggleField,
} from '@/components/common';
import { GoalsPanel } from '@/components/goals';
import { HabitList } from '@/components/habits';
import { InsightList } from '@/components/insights';
import { MetricComparison } from '@/components/metric-comparison';
import { TrendChart } from '@/components/trend-chart';
import {
  Table, TableBody, TableCell, TableHead, TableHeader, TableRow,
} from '@/components/ui/table';
import { query, useApi, type Overview } from '@/lib/api';
import { integer, metricValue, plural, weapon } from '@/lib/format';
import { HELP } from '@/lib/metrics';

const HIGHLIGHTS = ['adr', 'kd', 'kast', 'opening'];

function Distances({ rows }: { rows: Overview['distances'] }) {
  const most = Math.max(1, ...rows.flatMap((d) => [d.kills, d.deaths]));
  return (
    <div className="space-y-4">
      <ul className="flex gap-4">
        <li className="flex items-center gap-1.5">
          <span className="size-2.5 rounded-full bg-kill" /> Kills
        </li>
        <li className="flex items-center gap-1.5">
          <span className="size-2.5 rounded-full bg-death" /> Mortes
        </li>
      </ul>
      <dl className="space-y-4">
        {rows.map((d) => (
          <div key={d.band} className="space-y-1">
            <dt className="text-muted-foreground">{d.band}</dt>
            <dd className="flex items-center gap-2 tabular-nums">
              <span className="h-3.5 rounded-r-sm bg-kill" style={{ width: `${(d.kills / most) * 85}%` }} />
              {d.kills}
            </dd>
            <dd className="flex items-center gap-2 tabular-nums">
              <span className="h-3.5 rounded-r-sm bg-death" style={{ width: `${(d.deaths / most) * 85}%` }} />
              {d.deaths}
            </dd>
          </div>
        ))}
      </dl>
    </div>
  );
}

function Weapons({ rows }: { rows: Overview['weapons'] }) {
  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>Arma</TableHead>
          <TableHead className="text-right">Kills</TableHead>
          <TableHead className="text-right">Headshots</TableHead>
          <TableHead className="text-right">Mortes</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {rows.map((w) => (
          <TableRow key={w.weapon} className="tabular-nums">
            <TableCell>{weapon(w.weapon)}</TableCell>
            <TableCell className="text-right">{w.kills}</TableCell>
            <TableCell className="text-right">{w.headshots}</TableCell>
            <TableCell className="text-right">{w.deaths}</TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}

export default function Evolution({ version }: { version: number }) {
  const [filters, setFilters] = useState({ map: 'all', side: 'all', buy: 'all', last: '20' });
  const [metric, setMetric] = useState('rating');
  const set = (key: keyof typeof filters) => (v: string) => setFilters({ ...filters, [key]: v });
  const active = Object.fromEntries(Object.entries(filters).filter(([, v]) => v !== 'all'));
  const all = useApi<Overview>('/api/overview?last=0', version);
  const { data, error } = useApi<Overview>(`/api/overview?${query(active)}`, version);
  if (!data) return <Pending error={error} />;
  const chosen = data.metrics.find((m) => m.key === metric);

  return (
    <>
      <PageTitle title="Evolução">
        “Lobby” são os outros nove jogadores das mesmas partidas, com os mesmos filtros.
      </PageTitle>
      <div className="mb-6 flex flex-wrap items-end gap-x-4 gap-y-3">
        <SelectField
          label="Período"
          value={filters.last}
          onChange={set('last')}
          options={[
            ['10', 'Últimas 10'],
            ['20', 'Últimas 20'],
            ['50', 'Últimas 50'],
            ['0', 'Todas'],
          ]}
        />
        <SelectField
          label="Mapa"
          value={filters.map}
          onChange={set('map')}
          options={[['all', 'Todos'], ...(all.data?.maps ?? []).map((m) => mapOption(m.map))]}
        />
        <SelectField
          label="Compra do time"
          value={filters.buy}
          onChange={set('buy')}
          options={[
            ['all', 'Todas'],
            ['pistol', 'Pistol'],
            ['eco', 'Eco'],
            ['force', 'Forçado'],
            ['full', 'Completo'],
          ]}
        />
        <ToggleField label="Lado" value={filters.side} onChange={set('side')} options={SIDES} />
        <p className="ml-auto text-sm text-muted-foreground tabular-nums" role="status">
          {plural(data.matches, 'partida', 'partidas')}
        </p>
      </div>

      <div className="space-y-4">
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          {data.metrics
            .filter((m) => HIGHLIGHTS.includes(m.key))
            .map((m) => (
              <Stat
                key={m.key}
                label={m.label}
                value={metricValue(m, m.value)}
                detail={`Lobby: ${metricValue(m, m.reference)}${m.enough ? '' : ', pouca amostra'}`}
                help={HELP[m.key]}
              />
            ))}
        </div>
        <GoalsPanel version={version} />
        <Panel
          title="Dicas"
          description="Onde você difere do lobby. “Indício” ainda pode ser acaso: confirme com mais partidas."
        >
          <InsightList
            insights={data.insights}
            empty="Nenhuma diferença confiável com estes filtros. Mais partidas trazem mais dicas."
          />
        </Panel>
        <Panel
          title="O que mais se repete nas suas mortes"
          description="Situações encontradas morte a morte. Abra um exemplo para ver o lance no replay 2D."
        >
          <HabitList habits={data.habits} />
        </Panel>
        <EvolutionCoach version={version} />
        <Panel
          title="Tendência por partida"
          action={
            <SelectField
              label="Métrica"
              value={metric}
              onChange={setMetric}
              options={[['rating', 'Rating Premier'], ...data.metrics.map((m): [string, string] => [m.key, m.label])]}
            />
          }
        >
          <TrendChart
            data={data.trend}
            metric={metric}
            label={chosen?.label ?? 'Rating Premier'}
            format={(v) => (chosen ? metricValue(chosen, v) : integer(Math.round(v)))}
          />
        </Panel>
        <Panel title="Você e o lobby" description="Barras apagadas têm pouca amostra e podem ser acaso.">
          <MetricComparison metrics={data.metrics} />
        </Panel>
        <div className="grid items-start gap-4 lg:grid-cols-2">
          <Panel title="Duelos por distância">
            <Distances rows={data.distances} />
          </Panel>
          <Panel title="Armas" description="Mortes: a arma usada contra você.">
            <Weapons rows={data.weapons} />
          </Panel>
        </div>
      </div>
    </>
  );
}
