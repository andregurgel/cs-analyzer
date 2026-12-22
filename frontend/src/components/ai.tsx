import { Equal, LoaderCircle, Play, Sparkles, Target, ThumbsUp, TrendingDown, TrendingUp } from 'lucide-react';
import type { ReactNode } from 'react';
import { AdoptGoal } from '@/components/goals';
import { ErrorAlert, Panel, Pending } from '@/components/common';
import type { Watch } from '@/components/review';
import { Button } from '@/components/ui/button';
import { useAiTask, type AiEvent, type AiFocus, type AiTask, type EvolutionAi, type MatchAi } from '@/lib/api';
import { date, dollars, mapName, plural, weapon } from '@/lib/format';

const LOCAL = 'local';

/** O que sai deste PC, dito antes do primeiro clique. */
function privacy(provider: string | null) {
  if (provider === LOCAL) return 'Tudo fica neste computador.';
  const to = provider === 'claude_account' ? 'à Anthropic, pela sua conta do Claude' : 'ao provedor escolhido';
  return `Os dados da partida são enviados ${to}, com os nomes dos jogadores trocados.`;
}

function Setup() {
  return (
    <div className="space-y-3">
      <p>Escolha um provedor de IA e cadastre a sua chave para usar as análises.</p>
      <Button asChild>
        <a href="#/config">Configurar IA</a>
      </Button>
    </div>
  );
}

function StartButton({ task, onStart, children }: { task: AiTask; onStart: () => void; children: ReactNode }) {
  return (
    <Button onClick={onStart} disabled={task.running}>
      {task.running ? <LoaderCircle className="animate-spin" /> : <Sparkles />}
      {task.running ? 'Analisando…' : children}
    </Button>
  );
}

function FocusBox({ focus, title, children }: { focus: AiFocus; title: string; children?: ReactNode }) {
  return (
    <div className="flex gap-3 rounded-lg bg-muted p-3">
      <Target className="mt-0.5 size-5 shrink-0 text-kill" aria-hidden="true" />
      <div className="space-y-1">
        <p className="text-xs text-muted-foreground">{title}</p>
        <p className="font-medium">{focus.title}</p>
        <p>{focus.how}</p>
        {focus.goal && <AdoptGoal goal={focus.goal} />}
        {children}
      </div>
    </div>
  );
}

function Events({ events, onWatch }: { events: AiEvent[]; onWatch: Watch }) {
  return (
    <ul className="space-y-0.5">
      {events.map((e, i) => (
        <li key={i}>
          <button
            type="button"
            onClick={() => onWatch(e.round, e.tick)}
            aria-label={`Ver no replay 2D: rodada ${e.round}, ${e.clock}, ${e.text}`}
            className="flex w-full items-start gap-2 rounded-md px-2 py-1 text-left text-muted-foreground outline-none hover:bg-muted hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring"
          >
            <Play className="mt-1 size-3 shrink-0" aria-hidden="true" />
            <span className="shrink-0 tabular-nums">
              Rodada {e.round}, {e.clock}
            </span>
            <span className="min-w-0 break-words">
              {e.text}
              {e.weapon && ` (${weapon(e.weapon)})`}
            </span>
          </button>
        </li>
      ))}
    </ul>
  );
}

export function MatchCoach({ id, version, onWatch }: { id: string; version: number; onWatch: Watch }) {
  const { data, start, error } = useAiTask<MatchAi>(`/api/matches/${encodeURIComponent(id)}/ai`, version);
  if (!data) return <Pending error={error ?? undefined} />;
  const { review, estimate } = data;
  const cost = estimate.cost !== null ? `Custo estimado: ${dollars(estimate.cost)}. ` : '';
  const problem = !data.running && error && <ErrorAlert>{error}</ErrorAlert>;
  if (!review) {
    return (
      <Panel
        title="Treinador IA"
        description="Lê a partida rodada por rodada e aponta as decisões que mais custaram caro, com os lances que mostram isso."
      >
        <div className="space-y-4">
          {problem}
          {data.configured ? (
            <>
              <StartButton task={data} onStart={start}>
                Analisar esta partida
              </StartButton>
              <p className="text-muted-foreground" role="status">
                {data.running
                  ? 'Costuma levar cerca de um minuto. Você pode sair desta tela enquanto isso.'
                  : `${cost}${privacy(data.provider)}`}
              </p>
            </>
          ) : (
            <Setup />
          )}
        </div>
      </Panel>
    );
  }
  return (
    <div className="space-y-4">
      {problem}
      <Panel
        title="Resumo do treinador"
        description={`${review.model}, ${date(review.created_at, true)}. A IA pode errar: confira os lances no replay.`}
      >
        <div className="space-y-4">
          <p className="max-w-prose">{review.summary}</p>
          {review.focus && <FocusBox focus={review.focus} title="Foco para a próxima partida" />}
        </div>
      </Panel>
      <div className="grid items-start gap-4 lg:grid-cols-[3fr_2fr]">
        <Panel title="O que mudar" description="Do mais ao menos importante. Clique em um lance para ver no replay 2D.">
          <ol className="divide-y">
            {review.mistakes.map((m, i) => (
              <li key={i} className="space-y-2 py-4 first:pt-0 last:pb-0">
                <h3 className="font-medium">
                  {i + 1}. {m.title}
                </h3>
                <p>{m.why}</p>
                {m.instead && (
                  <p>
                    <span className="font-medium text-win">Faça assim:</span> {m.instead}
                  </p>
                )}
                <Events events={m.events} onWatch={onWatch} />
              </li>
            ))}
            {!review.mistakes.length && <li>Nenhum erro que valha a pena corrigir nesta partida.</li>}
          </ol>
        </Panel>
        <Panel title="O que manter">
          <ul className="divide-y">
            {review.strengths.map((s, i) => (
              <li key={i} className="space-y-2 py-4 first:pt-0 last:pb-0">
                <h3 className="flex gap-2 font-medium">
                  <ThumbsUp className="mt-0.5 size-4 shrink-0 text-win" aria-hidden="true" /> {s.title}
                </h3>
                <p>{s.detail}</p>
                <Events events={s.events} onWatch={onWatch} />
              </li>
            ))}
            {!review.strengths.length && <li className="text-muted-foreground">Nada em destaque.</li>}
          </ul>
        </Panel>
      </div>
      {data.configured && (
        <div className="flex flex-wrap items-center gap-3">
          <Button variant="outline" size="sm" onClick={start} disabled={data.running}>
            {data.running ? <LoaderCircle className="animate-spin" /> : <Sparkles />}
            {data.running ? 'Analisando…' : 'Analisar de novo'}
          </Button>
          <span className="text-xs text-muted-foreground">{cost}Substitui a análise atual.</span>
        </div>
      )}
    </div>
  );
}

const DIRECTION = {
  better: { icon: TrendingUp, color: 'text-win', label: 'Melhorou' },
  worse: { icon: TrendingDown, color: 'text-loss', label: 'Piorou' },
  same: { icon: Equal, color: 'text-muted-foreground', label: 'Igual' },
};

export function EvolutionCoach({ version }: { version: number }) {
  const { data, start, error } = useAiTask<EvolutionAi>('/api/ai/evolution', version);
  if (!data) return error ? <ErrorAlert>{error}</ErrorAlert> : null;
  const { summary, focus } = data;
  const missing = data.needed - data.reviewed;
  return (
    <Panel
      title="Treinador IA"
      description={`${data.reviewed} de ${plural(data.total, 'partida analisada', 'partidas analisadas')} com IA. Os filtros acima não valem aqui.`}
    >
      <div className="space-y-5">
        {!data.running && error && <ErrorAlert>{error}</ErrorAlert>}
        {!data.reviewed &&
          (data.configured ? (
            <p>Abra uma partida e use a aba “Treinador IA”. Os temas que se repetirem aparecem aqui.</p>
          ) : (
            <Setup />
          ))}
        {summary && (
          <div className="space-y-3">
            <p className="max-w-prose">{summary.summary}</p>
            <ul className="space-y-2">
              {summary.trends.map((t, i) => {
                const { icon: Icon, color, label } = DIRECTION[t.direction];
                return (
                  <li key={i} className="flex gap-2">
                    <Icon className={`mt-0.5 size-4 shrink-0 ${color}`} aria-label={label} /> {t.text}
                  </li>
                );
              })}
            </ul>
            {summary.focus && <FocusBox focus={summary.focus} title="Plano para as próximas partidas" />}
            <p className="text-xs text-muted-foreground">
              Resumo de {plural(summary.matches, 'partida', 'partidas')}, feito em {date(summary.created_at, true)}.
            </p>
          </div>
        )}
        {!summary && focus && (
          <FocusBox focus={focus} title="Foco da última partida analisada">
            <a href={`#/partida/${focus.match_id}`} className="text-xs underline underline-offset-4">
              {mapName(focus.map)}
            </a>
          </FocusBox>
        )}
        {data.themes.length > 0 && (
          <div>
            <h3 className="mb-1 font-medium">Temas mais apontados</h3>
            <ul className="divide-y">
              {data.themes.map((t) => (
                <li key={t.theme} className="grid gap-x-6 gap-y-1 py-2.5 sm:grid-cols-[14rem_1fr]">
                  <p>
                    {t.label}
                    <span className="block text-xs text-muted-foreground tabular-nums">
                      em {t.matches} de {plural(data.reviewed, 'partida', 'partidas')}
                    </span>
                  </p>
                  <ul className="space-y-1">
                    {t.examples.map((e, i) => (
                      <li key={i}>
                        <a
                          href={`#/partida/${e.match_id}/${e.round}/${e.tick}`}
                          className="text-muted-foreground underline underline-offset-4 hover:text-foreground"
                        >
                          {mapName(e.map)}: {e.title}
                        </a>
                      </li>
                    ))}
                  </ul>
                </li>
              ))}
            </ul>
          </div>
        )}
        {data.reviewed > 0 &&
          data.configured &&
          (missing > 0 ? (
            <p className="text-muted-foreground">
              Analise mais {plural(missing, 'partida', 'partidas')} para pedir um resumo da sua evolução.
            </p>
          ) : (
            <StartButton task={data} onStart={start}>
              {summary ? 'Atualizar resumo' : 'Resumir minha evolução'}
            </StartButton>
          ))}
      </div>
    </Panel>
  );
}
