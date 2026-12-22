import { ArrowLeft, Crosshair, Play, Skull } from 'lucide-react';
import { useState } from 'react';
import { MatchCoach } from '@/components/ai';
import { GoalResults } from '@/components/goals';
import { MapThumb, Panel, Pending, Rating, ResultLabel } from '@/components/common';
import { ReplayPanel, type Focus } from '@/components/replay';
import { MistakeLine, Review, type Watch } from '@/components/review';
import { MetricComparison } from '@/components/metric-comparison';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import {
  Table, TableBody, TableCell, TableHead, TableHeader, TableRow,
} from '@/components/ui/table';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { useApi, type MatchDetail, type RoundEvent } from '@/lib/api';
import { BUY, clock, date, mapName, plural, REASON, value, weapon } from '@/lib/format';
import { cn } from '@/lib/utils';

type Round = MatchDetail['rounds'][number];
const won = (r: Round) => r.side !== null && r.side === r.winner;

/** Uma coluna por rodada: resultado, suas kills e sua morte. */
function RoundStrip({ rounds, onPick }: { rounds: Round[]; onPick: (num: number) => void }) {
  return (
    <div className="-mx-1 overflow-x-auto px-1 pb-1">
      <ol className="flex min-w-max gap-1">
        {rounds.map((r, i) => {
          const kills = r.events.filter((e) => e.type === 'kill').length;
          const died = r.events.some((e) => e.type === 'death');
          const switched = i > 0 && r.side !== rounds[i - 1].side;
          return (
            <li key={r.num} className={cn('flex', switched && 'ml-2 border-l pl-2.5')}>
              <button
                type="button"
                onClick={() => onPick(r.num)}
                aria-label={`Rodada ${r.num}, de ${r.side}: ${won(r) ? 'ganha' : 'perdida'}, ${plural(kills, 'kill', 'kills')}${died ? ', morreu' : ''}`}
                className="flex w-8 flex-col items-center gap-1 rounded-md py-1 text-xs outline-none hover:bg-muted focus-visible:ring-2 focus-visible:ring-ring"
              >
                <span
                  className={cn(
                    'flex h-6 w-full items-center justify-center rounded-sm font-medium tabular-nums',
                    won(r) ? 'bg-win/15 text-win' : 'bg-loss/15 text-loss',
                  )}
                >
                  {r.num}
                </span>
                <span className="flex h-4 items-center gap-0.5 tabular-nums">
                  {kills > 0 && (
                    <>
                      <Crosshair className="size-3 text-kill" />
                      {kills}
                    </>
                  )}
                </span>
                <span className="h-3.5">{died && <Skull className="size-3.5 text-death" />}</span>
              </button>
            </li>
          );
        })}
      </ol>
    </div>
  );
}

function EventLine({ event: e, onWatch }: { event: RoundEvent; onWatch: () => void }) {
  const kill = e.type === 'kill';
  const Icon = kill ? Crosshair : Skull;
  const tags = [
    e.headshot && 'headshot',
    e.opening && 'abertura',
    kill && e.is_trade && 'trade',
    !kill && e.traded && 'trocada',
    !kill && e.util_left > 0 && plural(e.util_left, 'granada na mão', 'granadas na mão'),
  ].filter((t): t is string => !!t);
  return (
    <li className="flex flex-wrap items-center gap-x-2 gap-y-1">
      <button
        type="button"
        onClick={onWatch}
        aria-label={`Ver no replay 2D, aos ${clock(e.seconds)}`}
        className="flex w-13 items-center gap-1 rounded-sm text-muted-foreground tabular-nums outline-none hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring"
      >
        <Play className="size-3" aria-hidden="true" />
        {clock(e.seconds)}
      </button>
      <Icon aria-hidden="true" className={cn('size-4', kill ? 'text-kill' : 'text-death')} />
      <span>
        {kill ? 'Matou' : 'Morreu para'} <span className="font-medium">{e.other ?? 'o ambiente'}</span>
      </span>
      <span className="text-muted-foreground">
        {weapon(e.weapon)}
        {e.distance !== null && `, ${Math.round(e.distance)} m`}
      </span>
      {tags.map((t) => (
        <Badge key={t} variant="secondary">
          {t}
        </Badge>
      ))}
    </li>
  );
}

function Rounds({ rounds, picked, onWatch }: { rounds: Round[]; picked: number | null; onWatch: Watch }) {
  return (
    <ol className="divide-y">
      {rounds.map((r) => (
        <li
          key={r.num}
          ref={(el) => {
            if (el && r.num === picked) el.scrollIntoView({ block: 'center' });
          }}
          className={cn(
            'grid gap-x-6 gap-y-2 rounded-md px-2 py-3 md:grid-cols-[15rem_1fr]',
            r.num === picked && 'bg-muted/50 ring-1 ring-foreground/20',
          )}
        >
          <div className="flex gap-3">
            <span
              className={cn(
                'flex size-8 shrink-0 items-center justify-center rounded-md font-semibold tabular-nums',
                won(r) ? 'bg-win/15 text-win' : 'bg-loss/15 text-loss',
              )}
            >
              {r.num}
            </span>
            <div>
              <p>
                {won(r) ? 'Ganha' : 'Perdida'} de {r.side}
                {REASON[r.reason] && <span className="text-muted-foreground">, {REASON[r.reason]}</span>}
              </p>
              <p className="text-xs text-muted-foreground">
                Compra: CT {BUY[r.buy_ct ?? '']?.toLowerCase() ?? '–'}, T{' '}
                {BUY[r.buy_t ?? '']?.toLowerCase() ?? '–'}
              </p>
            </div>
          </div>
          <ul className="space-y-1.5 self-center">
            {r.events.map((e, i) => (
              <EventLine key={i} event={e} onWatch={() => onWatch(r.num, e.tick)} />
            ))}
            {!r.events.length && <li className="text-muted-foreground">Sobreviveu sem kills</li>}
            {r.mistakes.map((m, i) => (
              <MistakeLine
                key={i}
                mistake={m}
                onWatch={m.on_death ? undefined : () => onWatch(r.num, m.tick)}
              />
            ))}
          </ul>
        </li>
      ))}
    </ol>
  );
}

function Scoreboard({ players }: { players: MatchDetail['scoreboard'] }) {
  const teams = [
    { title: 'Seu time', players: players.filter((p) => p.mine) },
    { title: 'Adversários', players: players.filter((p) => !p.mine) },
  ];
  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>Jogador</TableHead>
          {['K', 'D', 'A', 'ADR', 'KAST', 'HS'].map((h) => (
            <TableHead key={h} className="text-right">
              {h}
            </TableHead>
          ))}
          <TableHead className="text-right">Rating na entrada</TableHead>
        </TableRow>
      </TableHeader>
      {teams.map((team) => (
        <TableBody key={team.title} className="border-b last:border-0">
          <TableRow className="border-0 hover:bg-transparent">
            <th colSpan={8} scope="rowgroup" className="px-2 pt-4 pb-1 text-left font-medium">
              {team.title}
            </th>
          </TableRow>
          {team.players.map((p) => (
            <TableRow key={p.steamid} className={cn('tabular-nums', p.me && 'bg-kill/10 hover:bg-kill/15')}>
              <TableCell className="max-w-56 truncate font-medium">
                {p.name}
                {p.me && (
                  <Badge variant="outline" className="ml-2">
                    você
                  </Badge>
                )}
              </TableCell>
              <TableCell className="text-right">{p.kills}</TableCell>
              <TableCell className="text-right">{p.deaths}</TableCell>
              <TableCell className="text-right">{p.assists}</TableCell>
              <TableCell className="text-right">{value(p.adr, '', 0)}</TableCell>
              <TableCell className="text-right">{value(p.kast, '%')}</TableCell>
              <TableCell className="text-right">{value(p.hs, '%')}</TableCell>
              <TableCell className="text-right">
                <Rating value={p.rating} />
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      ))}
    </Table>
  );
}

export function MatchPage(props: {
  id: string;
  round: number | null;
  tick: number | null;
  version: number;
}) {
  const { id, round, tick, version } = props;
  const { data, error } = useApi<MatchDetail>(`/api/matches/${encodeURIComponent(id)}`, version);
  const [tab, setTab] = useState(tick ? 'replay' : round ? 'rodadas' : 'revisao');
  const [picked, setPicked] = useState(round);
  const [focus, setFocus] = useState<Focus | null>(round ? { round, tick, n: 0 } : null);
  const watch = (round: number, tick: number | null) => {
    setPicked(round);
    setFocus((f) => ({ round, tick, n: (f?.n ?? 0) + 1 }));
    setTab('replay');
  };
  const pick = (num: number) => {
    if (tab === 'replay') return watch(num, null);
    setPicked(num);
    setTab('rodadas');
  };
  if (!data) return <Pending error={error} />;
  const { info } = data;
  const me = data.scoreboard.find((p) => p.me);
  const change = info.rating && info.rating_after ? info.rating_after - info.rating : null;
  return (
    <>
      <Button asChild variant="ghost" size="sm" className="mb-3 -ml-2.5">
        <a href="#/">
          <ArrowLeft /> Partidas
        </a>
      </Button>
      <header className="mb-6 space-y-5 rounded-xl bg-card p-4 ring-1 ring-foreground/10 sm:p-5">
        <div className="flex flex-wrap items-center gap-x-8 gap-y-4">
          <div className="flex items-center gap-4">
            <MapThumb map={info.map} className="size-16" />
            <div>
              <h1 className="text-2xl font-semibold tracking-tight">{mapName(info.map)}</h1>
              <p className="text-sm text-muted-foreground">
                {date(info.played_at, true)}, {Math.round(info.duration / 60)} min
              </p>
            </div>
          </div>
          <p className="flex items-baseline gap-3">
            <span className="text-4xl font-semibold tracking-tight tabular-nums">
              {info.rounds_won}–{info.rounds_lost}
            </span>
            <ResultLabel result={info.result} />
          </p>
          {me && (
            <p className="text-sm">
              <span className="block text-xs text-muted-foreground">K / D / A</span>
              <span className="text-lg font-medium tabular-nums">
                {me.kills} / {me.deaths} / {me.assists}
              </span>
            </p>
          )}
          <p className="text-lg sm:ml-auto">
            <span className="block text-xs text-muted-foreground">Rating</span>
            <Rating value={info.rating_after ?? info.rating} change={change} />
          </p>
        </div>
        <GoalResults goals={data.goals} />
        <RoundStrip rounds={data.rounds} onPick={pick} />
      </header>

      <Tabs value={tab} onValueChange={setTab} className="gap-4">
        <div className="overflow-x-auto">
          <TabsList>
          <TabsTrigger value="revisao" className="px-3">O que errei</TabsTrigger>
          <TabsTrigger value="treinador" className="px-3">Treinador IA</TabsTrigger>
          <TabsTrigger value="replay" className="px-3">Replay 2D</TabsTrigger>
          <TabsTrigger value="rodadas" className="px-3">Rodadas</TabsTrigger>
          <TabsTrigger value="placar" className="px-3">Placar</TabsTrigger>
          <TabsTrigger value="metricas" className="px-3">Métricas</TabsTrigger>
          </TabsList>
        </div>
        <TabsContent value="revisao">
          <Review review={data.review} rounds={data.rounds} onWatch={watch} />
        </TabsContent>
        <TabsContent value="treinador">
          <MatchCoach id={id} version={version} onWatch={watch} />
        </TabsContent>
        <TabsContent value="replay">
          <ReplayPanel
            data={data}
            focus={focus ?? { round: picked ?? data.rounds[0].num, tick: null, n: 0 }}
            onRound={(num) => watch(num, null)}
            version={version}
          />
        </TabsContent>
        <TabsContent value="metricas">
          <Panel title="Suas métricas" description="Barras apagadas têm pouca amostra e podem ser acaso.">
            <MetricComparison
              metrics={data.metrics}
              history={data.history}
              historyLabel={data.history_matches === 1 ? 'Sua anterior' : `Suas ${data.history_matches} anteriores`}
            />
          </Panel>
        </TabsContent>
        <TabsContent value="placar">
          <Panel title="Placar">
            <Scoreboard players={data.scoreboard} />
          </Panel>
        </TabsContent>
        <TabsContent value="rodadas">
          <Panel title="Rodadas" description="Suas kills e mortes, com o tempo desde o fim da compra. Clique no tempo para ver o lance.">
            <Rounds rounds={data.rounds} picked={picked} onWatch={watch} />
          </Panel>
        </TabsContent>
      </Tabs>
    </>
  );
}
