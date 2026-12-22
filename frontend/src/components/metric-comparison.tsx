import { Badge } from '@/components/ui/badge';
import {
  Table, TableBody, TableCell, TableHead, TableHeader, TableRow,
} from '@/components/ui/table';
import type { Metric } from '@/lib/api';
import { metricValue } from '@/lib/format';
import { HELP } from '@/lib/metrics';
import { cn } from '@/lib/utils';
import { Help } from './common';

const LIMIT = 0.5; // a barra satura em 50% de diferença

/** Barra a partir do centro: à direita você está melhor que o lobby, à esquerda, pior. */
function Bar({ metric: m }: { metric: Metric }) {
  if (!m.better || m.value === null || !m.reference) return null;
  const effect = ((m.value - m.reference) / m.reference) * m.better;
  const width = (Math.min(Math.abs(effect), LIMIT) / LIMIT) * 50;
  const percent = Math.round(Math.abs(effect) * 100);
  return (
    <div
      role="img"
      aria-label={percent ? `${percent}% ${effect > 0 ? 'melhor' : 'pior'} que o lobby` : 'Igual ao lobby'}
      className={cn('relative h-2 w-full min-w-28 rounded-full bg-muted', !m.enough && 'opacity-40')}
    >
      <span
        className={cn(
          'absolute inset-y-0',
          effect > 0 ? 'left-1/2 rounded-r-full bg-win' : 'right-1/2 rounded-l-full bg-loss',
        )}
        style={{ width: `${width}%` }}
      />
      <span className="absolute -inset-y-0.5 left-1/2 w-px bg-foreground/50" />
    </div>
  );
}

export function MetricComparison(props: {
  metrics: Metric[];
  history?: Record<string, number | null>;
  historyLabel?: string;
}) {
  const { metrics, history } = props;
  const groups = [...new Set(metrics.map((m) => m.group))];
  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>Métrica</TableHead>
          <TableHead className="text-right">Você</TableHead>
          <TableHead className="text-right">Lobby</TableHead>
          <TableHead className="w-1/4">
            <span className="flex justify-between gap-2 text-xs text-muted-foreground">
              <span>Pior</span>
              <span>Melhor</span>
            </span>
          </TableHead>
          {history && <TableHead className="text-right">{props.historyLabel}</TableHead>}
          <TableHead className="text-right">Amostra</TableHead>
        </TableRow>
      </TableHeader>
      {groups.map((group) => (
        <TableBody key={group} className="border-b last:border-0">
          <TableRow className="border-0 hover:bg-transparent">
            <th colSpan={6} scope="rowgroup" className="px-2 pt-4 pb-1 text-left font-medium">
              {group}
            </th>
          </TableRow>
          {metrics
            .filter((m) => m.group === group)
            .map((m) => (
              <TableRow key={m.key}>
                <TableCell>
                  <span className="flex items-center gap-1.5">
                    {m.label}
                    <Help label={m.label}>{HELP[m.key]}</Help>
                    {m.approximate && <Badge variant="outline">aprox.</Badge>}
                  </span>
                </TableCell>
                <TableCell className="text-right font-semibold tabular-nums">
                  {metricValue(m, m.value)}
                </TableCell>
                <TableCell className="text-right text-muted-foreground tabular-nums">
                  {metricValue(m, m.reference)}
                </TableCell>
                <TableCell>
                  <Bar metric={m} />
                </TableCell>
                {history && (
                  <TableCell className="text-right text-muted-foreground tabular-nums">
                    {metricValue(m, history[m.key])}
                  </TableCell>
                )}
                <TableCell className="text-right text-xs text-muted-foreground tabular-nums">
                  {m.sample} {m.sample_label}
                  {!m.enough && ' (pouca)'}
                </TableCell>
              </TableRow>
            ))}
        </TableBody>
      ))}
    </Table>
  );
}
