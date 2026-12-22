import type { Habit } from '@/lib/api';
import { mapName, plural, value } from '@/lib/format';

export function HabitList({ habits }: { habits: Habit[] }) {
  if (!habits.length) return <p className="text-muted-foreground">Nada encontrado com estes filtros.</p>;
  return (
    <ul className="grid gap-x-8 md:grid-cols-2">
      {habits.map((h) => (
        <li key={h.kind} className="space-y-1.5 border-t py-3">
          <div className="flex items-baseline justify-between gap-3">
            <h3 className="font-medium">{h.label}</h3>
            <span className="shrink-0 font-semibold tabular-nums">{plural(h.count, 'vez', 'vezes')}</span>
          </div>
          {h.value !== null && (
            <p className="text-xs text-muted-foreground tabular-nums">
              {value(h.value, '%')} das suas mortes, lobby {value(h.reference, '%')}
            </p>
          )}
          <p>{h.tip}</p>
          <p className="flex flex-wrap gap-x-3 gap-y-1 text-xs">
            {h.examples.map((e, i) => (
              <a
                key={i}
                href={`#/partida/${e.match_id}/${e.round}/${e.tick}`}
                className="text-muted-foreground underline underline-offset-4 hover:text-foreground"
              >
                {mapName(e.map)}, rodada {e.round}
              </a>
            ))}
          </p>
        </li>
      ))}
    </ul>
  );
}
