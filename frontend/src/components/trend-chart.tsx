import { CartesianGrid, Line, LineChart, XAxis, YAxis } from 'recharts';
import { ChartContainer, ChartTooltip } from '@/components/ui/chart';
import type { TrendPoint } from '@/lib/api';
import { date, mapName } from '@/lib/format';
import { ResultLabel } from './common';

export function TrendChart(props: {
  data: TrendPoint[];
  metric: string;
  label: string;
  format: (v: number) => string;
}) {
  const { metric, format } = props;
  const points = props.data.filter((p) => typeof p[metric] === 'number');
  if (points.length < 2) {
    return <p className="text-muted-foreground">São necessárias ao menos duas partidas.</p>;
  }
  return (
    <ChartContainer
      config={{ [metric]: { label: props.label, color: 'var(--chart-1)' } }}
      className="aspect-auto h-64 w-full"
    >
      <LineChart data={points} margin={{ top: 8, right: 12, left: 0, bottom: 0 }} accessibilityLayer>
        <CartesianGrid vertical={false} />
        <XAxis
          dataKey="id"
          tickLine={false}
          axisLine={false}
          tickMargin={8}
          minTickGap={32}
          tickFormatter={(id) => date(points.find((p) => p.id === id)!.played_at).slice(0, 5)}
        />
        <YAxis
          domain={['auto', 'auto']}
          tickLine={false}
          axisLine={false}
          width={56}
          tickFormatter={format}
        />
        <ChartTooltip
          isAnimationActive={false}
          content={({ active, payload }) => {
            const point = active && (payload?.[0]?.payload as TrendPoint | undefined);
            if (!point) return null;
            return (
              <div className="rounded-lg border bg-popover px-3 py-2 text-xs text-popover-foreground shadow-lg">
                <p className="text-base font-semibold tabular-nums">{format(point[metric] as number)}</p>
                <p>
                  {mapName(point.map)}, <ResultLabel result={point.result} />
                </p>
                <p className="text-muted-foreground">{date(point.played_at, true)}</p>
              </div>
            );
          }}
        />
        <Line
          dataKey={metric}
          type="linear"
          stroke="var(--chart-1)"
          strokeWidth={2}
          dot={{ r: 4, fill: 'var(--chart-1)', stroke: 'var(--card)', strokeWidth: 2 }}
          activeDot={{ r: 6, stroke: 'var(--card)', strokeWidth: 2 }}
          isAnimationActive={false}
        />
      </LineChart>
    </ChartContainer>
  );
}
