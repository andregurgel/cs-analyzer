import { ChevronRight, Radar as RadarIcon } from 'lucide-react';
import type { ReactNode } from 'react';
import { MapThumb, PageTitle, Pending, Rating, ResultLabel, Stat } from '@/components/common';
import { Empty, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from '@/components/ui/empty';
import { useApi, type Match, type Status } from '@/lib/api';
import { day, mapName, plural, time, value } from '@/lib/format';
import { cn } from '@/lib/utils';

const RECENT = 10;

function Figure({ label, className, children }: { label: string; className?: string; children: ReactNode }) {
  return (
    <span className={cn('flex flex-col', className)}>
      <span className="text-xs text-muted-foreground">{label}</span>
      <span className="whitespace-nowrap tabular-nums">{children}</span>
    </span>
  );
}

function Row({ match: m }: { match: Match }) {
  const change = m.rating && m.rating_after ? m.rating_after - m.rating : null;
  return (
    <li>
      <a
        href={`#/partida/${m.id}`}
        className="group grid grid-cols-[auto_1fr_auto] items-center gap-x-4 gap-y-3 p-3 text-sm outline-none transition-colors hover:bg-muted/50 focus-visible:bg-muted focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-inset md:grid-cols-[auto_1.4fr_3fr_9rem_auto]"
      >
        <span className="flex items-center gap-3">
          <span
            aria-hidden="true"
            className={cn(
              'h-11 w-1 rounded-full bg-muted-foreground',
              m.result === 'win' && 'bg-win',
              m.result === 'loss' && 'bg-loss',
            )}
          />
          <MapThumb map={m.map} className="size-11" />
        </span>
        <span className="flex flex-col">
          <span className="font-medium">{mapName(m.map)}</span>
          <span className="text-muted-foreground">
            <ResultLabel result={m.result} />{' '}
            <span className="tabular-nums">
              {m.rounds_won}–{m.rounds_lost}
            </span>
            , {time(m.played_at)}
            {m.goals.length > 0 && `, metas ${m.goals.filter((g) => g.met).length} de ${m.goals.length}`}
          </span>
        </span>
        <span className="order-last col-span-3 grid grid-cols-[1.5fr_1fr_1fr_1fr] gap-3 md:order-none md:col-span-1">
          <Figure label="K / D / A">
            {m.kills} / {m.deaths} / {m.assists}
          </Figure>
          <Figure label="ADR">{value(m.adr, '', 0)}</Figure>
          <Figure label="KAST">{value(m.kast, '%')}</Figure>
          <Figure label="HS">{value(m.hs, '%')}</Figure>
        </span>
        <span className="justify-self-end">
          <Rating value={m.rating_after ?? m.rating} change={change} />
        </span>
        <ChevronRight
          aria-hidden="true"
          className="hidden size-4 text-muted-foreground transition-transform group-hover:translate-x-0.5 md:block"
        />
      </a>
    </li>
  );
}

export function Matches({ version, status }: { version: number; status?: Status }) {
  const { data, error } = useApi<Match[]>('/api/matches', version);
  if (!data) return <Pending error={error} />;
  if (!data.length) {
    return (
      <Empty className="border py-16">
        <EmptyHeader>
          <EmptyMedia variant="icon">
            <RadarIcon />
          </EmptyMedia>
          <EmptyTitle>{status?.pending ? 'Analisando as demos…' : 'Nenhuma partida Premier ainda'}</EmptyTitle>
          <EmptyDescription>
            {status?.pending
              ? 'As partidas aparecem aqui assim que ficam prontas.'
              : 'Com a Steam aberta e o CS2 fechado, clique em Sincronizar.'}
          </EmptyDescription>
        </EmptyHeader>
      </Empty>
    );
  }

  const recent = data.slice(0, RECENT);
  const sum = (pick: (m: Match) => number) => recent.reduce((total, m) => total + pick(m), 0);
  const rounds = sum((m) => m.rounds_won + m.rounds_lost);
  const wins = recent.filter((m) => m.result === 'win').length;
  const rated = recent.filter((m) => m.rating && m.rating_after);
  const gained = rated.reduce((total, m) => total + m.rating_after! - m.rating!, 0);
  const latest = data.find((m) => m.rating_after ?? m.rating);
  const days = Map.groupBy(data, (m) => day(m.played_at));
  const scope = `nas últimas ${recent.length}`;

  return (
    <>
      <PageTitle title="Partidas">
        {plural(data.length, 'partida Premier analisada', 'partidas Premier analisadas')}
      </PageTitle>
      <div className="mb-8 grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Stat
          label="Rating Premier"
          value={<Rating value={latest ? (latest.rating_after ?? latest.rating) : null} />}
          detail={
            rated.length > 0 &&
            `${gained >= 0 ? 'Ganhou' : 'Perdeu'} ${Math.abs(gained).toLocaleString('pt-BR')} pontos ${scope}`
          }
          help="Rating após a partida, conforme a previsão de vitória ou derrota que o jogo grava na demo."
        />
        <Stat label="Vitórias" value={`${wins} de ${recent.length}`} detail={scope} />
        <Stat
          label="ADR"
          value={value(sum((m) => (m.adr ?? 0) * (m.rounds_won + m.rounds_lost)) / rounds, '', 0)}
          detail={scope}
        />
        <Stat
          label="K/D"
          value={value(sum((m) => m.kills) / Math.max(1, sum((m) => m.deaths)))}
          detail={`${sum((m) => m.kills)} kills e ${sum((m) => m.deaths)} mortes`}
        />
      </div>
      <div className="space-y-6">
        {[...days].map(([label, matches]) => (
          <section key={label}>
            <h2 className="mb-2 text-sm font-medium text-muted-foreground first-letter:uppercase">
              {label}
            </h2>
            <ul className="divide-y overflow-hidden rounded-xl bg-card ring-1 ring-foreground/10">
              {matches.map((m) => (
                <Row key={m.id} match={m} />
              ))}
            </ul>
          </section>
        ))}
      </div>
    </>
  );
}
