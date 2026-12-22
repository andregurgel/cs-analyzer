import { ThumbsUp, TrendingDown } from 'lucide-react';
import { Badge } from '@/components/ui/badge';
import type { Insight, Insights } from '@/lib/api';
import { metricValue } from '@/lib/format';

function Item({ item }: { item: Insight }) {
  const good = item.effect > 0;
  const Icon = good ? ThumbsUp : TrendingDown;
  return (
    <li className="flex gap-3 rounded-lg border p-3">
      <span
        className={
          good
            ? 'flex size-8 shrink-0 items-center justify-center rounded-md bg-win/10 text-win'
            : 'flex size-8 shrink-0 items-center justify-center rounded-md bg-loss/10 text-loss'
        }
      >
        <Icon className="size-4" aria-hidden="true" />
      </span>
      <div className="min-w-0 space-y-1">
        <p className="font-medium">
          {item.label} {item.segment}
          {!item.firm && (
            <Badge variant="secondary" className="ml-2">
              indício
            </Badge>
          )}
          {item.approximate && (
            <Badge variant="outline" className="ml-2">
              aprox.
            </Badge>
          )}
        </p>
        <p className="tabular-nums">
          <span className="text-lg font-semibold">{metricValue(item, item.value)}</span>
          <span className="text-muted-foreground">
            {' '}
            contra {metricValue(item, item.reference)} ({item.reference_label})
          </span>
        </p>
        {item.tip && <p>{item.tip}</p>}
        <p className="text-xs text-muted-foreground">
          Amostra: {item.sample} {item.sample_label}
        </p>
      </div>
    </li>
  );
}

export function InsightList({ insights, empty }: { insights: Insights; empty: string }) {
  const items = [...insights.improve, ...insights.strengths];
  if (!items.length) return <p className="text-muted-foreground">{empty}</p>;
  const groups = [
    ['O que melhorar', insights.improve],
    ['Pontos fortes', insights.strengths],
  ] as const;
  return (
    <div className="@container">
      <div className="grid gap-4 @2xl:grid-cols-2">
      {groups.map(
        ([title, list]) =>
          list.length > 0 && (
            <div key={title} className="space-y-2">
              <h3 className="text-xs font-medium text-muted-foreground">{title}</h3>
              <ul className="space-y-2">
                {list.map((i) => (
                  <Item key={i.key} item={i} />
                ))}
              </ul>
            </div>
          ),
      )}
      </div>
    </div>
  );
}
