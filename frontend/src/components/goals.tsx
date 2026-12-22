import { CircleCheck, CircleX, Target, Trash2 } from 'lucide-react';
import { useState } from 'react';
import { toast } from 'sonner';
import { ErrorAlert, Panel, SelectField, type Option } from '@/components/common';
import { Button } from '@/components/ui/button';
import { send, useApi, type AiFocus, type GoalResult, type Goals } from '@/lib/api';
import { mapName, plural, value } from '@/lib/format';
import { cn } from '@/lib/utils';

const most = (max: number) => (max === 0 ? 'nenhuma vez' : `no máximo ${plural(max, 'vez', 'vezes')}`);
const LIMITS = [0, 1, 2, 3, 4, 5, 6, 8, 10];

/** Metas em vigor quando a partida foi jogada. */
export function GoalResults({ goals }: { goals: GoalResult[] }) {
  if (!goals.length) return null;
  return (
    <ul className="flex flex-wrap gap-x-6 gap-y-1.5 text-sm" aria-label="Metas nesta partida">
      {goals.map((g) => {
        const Icon = g.met ? CircleCheck : CircleX;
        return (
          <li key={g.kind} className="flex items-center gap-2">
            <Icon className={cn('size-4 shrink-0', g.met ? 'text-win' : 'text-loss')} aria-hidden="true" />
            <span>
              {g.label}: {plural(g.count, 'vez', 'vezes')}{' '}
              <span className="text-muted-foreground">
                (meta {g.met ? 'cumprida' : 'não cumprida'}, {most(g.max)})
              </span>
            </span>
          </li>
        );
      })}
    </ul>
  );
}

/** Transforma o foco sugerido pela IA em meta. */
export function AdoptGoal({ goal }: { goal: NonNullable<AiFocus['goal']> }) {
  const [done, setDone] = useState(false);
  const adopt = () =>
    send('PUT', `/api/goals/${goal.kind}`, { max: goal.max }).then(
      () => {
        setDone(true);
        toast.success('Meta criada', { description: 'Ela vale a partir da próxima partida.' });
      },
      (e: Error) => toast.error(e.message),
    );
  return (
    <div className="flex flex-wrap items-center gap-3 pt-2">
      <Button size="sm" variant="outline" onClick={adopt} disabled={done}>
        <Target /> {done ? 'Meta criada' : 'Usar como meta'}
      </Button>
      <span className="text-xs text-muted-foreground">
        {goal.label}: {most(goal.max)} por partida
      </span>
    </div>
  );
}

function GoalItem({ goal: g, onRemove }: { goal: Goals['goals'][number]; onRemove: () => void }) {
  return (
    <li className="grid grid-cols-1 gap-x-6 gap-y-3 py-4 first:pt-0 last:pb-0 md:grid-cols-[1fr_auto]">
      <div className="min-w-0 space-y-1">
        <h3 className="font-medium">{g.label}</h3>
        <p>
          Meta: {most(g.max)} por partida.{' '}
          <span className="text-muted-foreground tabular-nums">
            {g.total
              ? `Cumpriu em ${g.met} de ${plural(g.total, 'partida', 'partidas')}.`
              : 'Vale a partir da próxima partida.'}
          </span>
        </p>
        <p className="text-muted-foreground">{g.tip}</p>
      </div>
      <div className="flex min-w-0 items-end gap-3">
        <ol className="flex flex-wrap gap-1" aria-label="Últimas partidas, da mais antiga para a mais recente">
          {g.history.map((h) => (
            <li key={h.match_id}>
              <a
                href={`#/partida/${h.match_id}`}
                title={`${mapName(h.map)}: ${plural(h.count, 'vez', 'vezes')}${h.before ? ', antes da meta' : ''}`}
                aria-label={`${mapName(h.map)}: ${plural(h.count, 'vez', 'vezes')}${h.before ? ', antes da meta' : h.met ? ', cumprida' : ', não cumprida'}`}
                className={cn(
                  'flex size-8 items-center justify-center rounded-sm text-xs font-medium tabular-nums outline-none hover:ring-1 hover:ring-foreground/30 focus-visible:ring-2 focus-visible:ring-ring',
                  h.before
                    ? 'bg-muted text-muted-foreground'
                    : h.met
                      ? 'bg-win/15 text-win'
                      : 'bg-loss/15 text-loss',
                )}
              >
                {h.count}
              </a>
            </li>
          ))}
        </ol>
        <Button variant="ghost" size="icon" onClick={onRemove} aria-label={`Remover meta: ${g.label}`}>
          <Trash2 />
        </Button>
      </div>
    </li>
  );
}

export function GoalsPanel({ version }: { version: number }) {
  const [n, setN] = useState(0);
  const [kind, setKind] = useState('');
  const [max, setMax] = useState('');
  const [problem, setProblem] = useState('');
  const { data, error } = useApi<Goals>('/api/goals', `${version}/${n}`);
  if (!data) return error ? <ErrorAlert>{error}</ErrorAlert> : null;

  const free = data.options.filter((o) => !data.goals.some((g) => g.kind === o.kind));
  const chosen = free.find((o) => o.kind === kind) ?? free[0];
  const limit = max || String(chosen?.suggested ?? 1);
  const run = (method: string, target: string, body?: unknown) =>
    send(method, `/api/goals/${target}`, body).then(
      () => {
        setProblem('');
        setKind('');
        setMax('');
        setN((v) => v + 1);
      },
      (e: Error) => setProblem(e.message),
    );

  return (
    <Panel
      title="Metas"
      description="Escolha o que quer corrigir. O app confere sozinho a cada partida nova com 10 rodadas ou mais."
    >
      <div className="space-y-5">
        {problem && <ErrorAlert>{problem}</ErrorAlert>}
        {data.goals.length > 0 && (
          <ul className="divide-y">
            {data.goals.map((g) => (
              <GoalItem key={g.kind} goal={g} onRemove={() => run('DELETE', g.kind)} />
            ))}
          </ul>
        )}
        {data.goals.length < data.limit && chosen && (
          <form
            className="space-y-2"
            onSubmit={(e) => {
              e.preventDefault();
              run('PUT', chosen.kind, { max: Number(limit) });
            }}
          >
            <div className="flex flex-wrap items-end gap-3">
              <SelectField
                label="Nova meta"
                value={chosen.kind}
                onChange={(next) => {
                  setKind(next);
                  setMax('');
                }}
                options={free.map((o): Option => [o.kind, o.label])}
              />
              <SelectField
                label="Máximo por partida"
                value={limit}
                onChange={setMax}
                options={[...new Set([...LIMITS, Number(limit)])]
                  .sort((a, b) => a - b)
                  .map((l): Option => [String(l), l === 0 ? 'Nenhuma vez' : plural(l, 'vez', 'vezes')])}
              />
              <Button type="submit">
                <Target /> Criar meta
              </Button>
            </div>
            <p className="text-xs text-muted-foreground tabular-nums">
              Sua média recente: {value(chosen.average, '', 1)} por partida.
            </p>
          </form>
        )}
      </div>
    </Panel>
  );
}
