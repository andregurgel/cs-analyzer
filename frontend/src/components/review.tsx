import { Check, Copy, Play, TriangleAlert } from 'lucide-react';
import { useState } from 'react';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import type { MatchDetail, Mistake, Pattern } from '@/lib/api';
import { clock, plural, value, weapon } from '@/lib/format';
import { cn } from '@/lib/utils';
import { Panel } from './common';

type Round = MatchDetail['rounds'][number];
export type Watch = (round: number, tick: number) => void;

export function MistakeLine({ mistake: m, onWatch }: { mistake: Mistake; onWatch?: () => void }) {
  return (
    <li className="flex gap-2 text-muted-foreground">
      <TriangleAlert className="mt-0.5 size-4 shrink-0 text-warn" aria-label="Erro" />
      <span>
        {!m.on_death && <span className="tabular-nums">{clock(m.seconds)} </span>}
        {m.text}{' '}
        {onWatch && <WatchLink onClick={onWatch} />}
      </span>
    </li>
  );
}

function WatchLink({ onClick }: { onClick: () => void }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="inline-flex items-center gap-1 rounded-sm whitespace-nowrap text-foreground underline underline-offset-4 outline-none focus-visible:ring-2 focus-visible:ring-ring"
    >
      <Play className="size-3" aria-hidden="true" /> ver
    </button>
  );
}

/** Copia o comando do console do CS2 que leva a demo a alguns segundos antes do lance. */
function CopyTick({ tick }: { tick: number }) {
  const [copied, setCopied] = useState(false);
  const Icon = copied ? Check : Copy;
  return (
    <Button
      variant="outline"
      size="xs"
      onClick={async () => {
        await navigator.clipboard.writeText(`demo_gototick ${Math.max(1, tick - 64 * 8)}`);
        setCopied(true);
        setTimeout(() => setCopied(false), 2000);
      }}
    >
      <Icon /> {copied ? 'Copiado' : 'Copiar comando da demo'}
    </Button>
  );
}

function KeyRound({ round: r, onWatch }: { round: Round; onWatch: Watch }) {
  const won = r.side === r.winner;
  const death = r.events.find((e) => e.type === 'death');
  const last = r.mistakes[r.mistakes.length - 1].tick;
  const kills = r.events.filter((e) => e.type === 'kill').length;
  return (
    <li className="space-y-2 rounded-lg border p-3">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <h3 className="font-medium">Rodada {r.num}</h3>
        <span className={cn('text-xs font-medium', won ? 'text-win' : 'text-loss')}>
          {won ? 'Ganha' : 'Perdida'} de {r.side}
        </span>
      </div>
      {death && (
        <p>
          Morreu aos {clock(death.seconds)} para {death.other} ({weapon(death.weapon)})
          {kills > 0 && `, depois de ${plural(kills, 'kill', 'kills')}`}.
        </p>
      )}
      <ul className="space-y-1">
        {r.mistakes.map((m, i) => (
          <MistakeLine
            key={i}
            mistake={m}
            onWatch={m.tick !== last ? () => onWatch(r.num, m.tick) : undefined}
          />
        ))}
      </ul>
      <div className="flex flex-wrap gap-2 pt-1">
        <Button size="xs" onClick={() => onWatch(r.num, last)}>
          <Play /> Ver no replay 2D
        </Button>
        <CopyTick tick={last} />
      </div>
    </li>
  );
}

function PatternItem({ pattern: p, deaths, rounds, onWatch }: {
  pattern: Pattern;
  deaths: number;
  rounds: Round[];
  onWatch: Watch;
}) {
  const unusual = p.count > 1 && p.value !== null && p.value > 1.5 * (p.reference ?? 0);
  return (
    <li className="space-y-1.5 py-3 first:pt-0 last:pb-0">
      <div className="flex items-baseline justify-between gap-3">
        <h3 className="font-medium">{p.label}</h3>
        <span className="shrink-0 font-semibold tabular-nums">
          {p.value === null ? plural(p.count, 'vez', 'vezes') : `${p.count} de ${deaths}`}
        </span>
      </div>
      <p>{p.tip}</p>
      <div className="flex flex-wrap items-center gap-1.5 text-xs text-muted-foreground">
        {p.rounds.length === 1 ? 'Rodada' : 'Rodadas'}
        {p.rounds.map((n) => {
          const found = rounds.find((r) => r.num === n)?.mistakes.find((m) => m.kind === p.kind);
          return (
            <Badge key={n} asChild variant="secondary" className="hover:bg-foreground hover:text-background">
              <button
                type="button"
                disabled={!found}
                onClick={() => found && onWatch(n, found.tick)}
                aria-label={`Ver rodada ${n} no replay 2D`}
              >
                <Play /> {n}
              </button>
            </Badge>
          );
        })}
        {p.value !== null && p.reference !== null && (
          <span className={cn('ml-auto tabular-nums', unusual && 'font-medium text-warn')}>
            {value(p.value, '%')} das mortes, lobby {value(p.reference, '%')}
          </span>
        )}
      </div>
    </li>
  );
}

export function Review(props: {
  review: MatchDetail['review'];
  rounds: Round[];
  onWatch: Watch;
}) {
  const { review, rounds, onWatch } = props;
  if (!review.patterns.length) {
    return (
      <Panel title="O que errei">
        <p className="text-muted-foreground">Nenhum erro identificado nesta partida.</p>
      </Panel>
    );
  }
  const groups = [
    ['Erros que se repetiram', review.patterns.filter((p) => p.count > 1)],
    ['Aconteceu uma vez', review.patterns.filter((p) => p.count === 1)],
  ] as const;
  const keys = review.key_rounds.map((n) => rounds.find((r) => r.num === n)!);
  return (
    <div className="grid items-start gap-4 lg:grid-cols-2">
      <div className="grid gap-4">
        {groups.map(
          ([title, patterns]) =>
            patterns.length > 0 && (
              <Panel
                key={title}
                title={title}
                description={`Com base nas suas ${plural(review.deaths, 'morte', 'mortes')} para inimigos e nas suas flashes. Clique em uma rodada para ver o lance.`}
              >
                <ul className="divide-y">
                  {patterns.map((p) => (
                    <PatternItem key={p.kind} pattern={p} deaths={review.deaths} rounds={rounds} onWatch={onWatch} />
                  ))}
                </ul>
              </Panel>
            ),
        )}
      </div>
      {keys.length > 0 && (
        <Panel
          title="Rodadas para rever"
          description="As que somam os erros mais caros, com peso maior para rodadas perdidas. O comando copiado vai no console do CS2, com a demo aberta."
        >
          <ul className="space-y-3">
            {keys.map((r) => (
              <KeyRound key={r.num} round={r} onWatch={onWatch} />
            ))}
          </ul>
        </Panel>
      )}
    </div>
  );
}
