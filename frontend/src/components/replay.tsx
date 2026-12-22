import { BookmarkPlus, Bomb, ChevronLeft, ChevronRight, Pause, Play, RotateCcw, Skull } from 'lucide-react';
import { useEffect, useMemo, useRef, useState } from 'react';
import { ErrorAlert, Panel, SelectField, ToggleField, type Option } from '@/components/common';
import { Button } from '@/components/ui/button';
import { Skeleton } from '@/components/ui/skeleton';
import { send, useApi, type MatchDetail, type RadarScale, type Replay, type Side } from '@/lib/api';
import { clock, weapon } from '@/lib/format';
import { howToThrow, NADE_LABEL } from '@/lib/grenades';
import { cn } from '@/lib/utils';

type Round = MatchDetail['rounds'][number];
type Level = 'upper' | 'lower';
/** `n` muda a cada pedido, para clicar de novo no mesmo lance recomeçar o trecho. */
export type Focus = { round: number; tick: number | null; n: number };

const LEAD_SECONDS = 6; // quanto mostrar antes do lance
const TEAM: Record<Side, string> = { CT: '#6cb2ff', T: '#f0b43c' };
const SMOKE_RADIUS = 144; // unidades do jogo
const FIRE_RADIUS = 130;
const NADE: Record<string, string> = {
  smoke: '#d4d4d4', flashbang: '#ffffff', he: '#ff6b5e', molotov: '#ff8a1f', decoy: '#a3a3a3',
}; // prettier-ignore

interface State {
  x: number;
  y: number;
  z: number;
  yaw: number;
  hp: number;
  weapon: string | null;
  alive: boolean;
}

/** Estado do jogador `i` no instante `tick`, interpolando entre as posições gravadas. */
function stateAt(r: Replay, i: number, tick: number): State | null {
  const p = r.players[i];
  const death = r.kills.find((k) => k.victim === i);
  const dead = !!death && tick >= death.tick;
  // Morto fica onde caiu, e não onde o corpo ou a câmera foram parar.
  const at = (Math.min(tick, death ? death.tick - 1 : tick) - r.start) / r.step;
  const a = Math.max(0, Math.min(p.x.length - 1, Math.floor(at)));
  const b = Math.min(p.x.length - 1, a + 1);
  const [x, y, yaw] = [p.x[a], p.y[a], p.yaw[a]];
  if (x === null || y === null) return null;
  const [nx, ny] = [p.x[b] ?? x, p.y[b] ?? y];
  const t = Math.hypot(nx - x, ny - y) < 200 && p.hp[b] > 0 ? Math.max(0, at - a) : 0;
  const turn = ((((p.yaw[b] ?? yaw ?? 0) - (yaw ?? 0) + 540) % 360) + 360) % 360 - 180;
  const w = p.weapon[a];
  return {
    x: x + (nx - x) * t,
    y: y + (ny - y) * t,
    z: p.z[a] ?? 0,
    yaw: (yaw ?? 0) + turn * t,
    hp: dead ? 0 : p.hp[a],
    weapon: w === null ? null : r.weapons[w],
    alive: !dead && p.hp[a] > 0,
  };
}

function bombAt(r: Replay, tick: number) {
  const last = r.bomb.filter((b) => b.tick <= tick).at(-1);
  if (!last || last.event === 'pickup' || last.x === null || last.y === null) return null;
  const planted = last.event === 'finish_plant' || last.event === 'defuse';
  return {
    x: last.x,
    y: last.y,
    z: last.z ?? 0,
    planted,
    defused: last.event === 'defuse',
    exploded: planted && r.exploded && tick >= r.end,
  };
}

function Scene(props: {
  r: Replay;
  tick: number;
  map: string;
  scale: RadarScale;
  level: Level;
  states: (State | null)[];
  me: number;
  follow: boolean;
  narrow: boolean;
}) {
  const { r, tick, map, scale, level, states, me, follow, narrow } = props;
  const px = (x: number) => ((x - scale.pos_x) / scale.scale / 1024) * 1000;
  const py = (y: number) => ((scale.pos_y - y) / scale.scale / 1024) * 1000;
  const length = (units: number) => (units / scale.scale / 1024) * 1000;
  const here = (z: number) => scale.lower === null || z < scale.lower === (level === 'lower');
  const other = (z: number) => (here(z) ? undefined : 0.25);
  const seconds = (n: number) => n * r.rate;

  const mine = states[me];
  const size = follow && mine ? 420 : 1000;
  const corner = (v: number) => Math.max(0, Math.min(1000 - size, v - size / 2));
  const view = follow && mine ? [corner(px(mine.x)), corner(py(mine.y))] : [0, 0];
  // No zoom as marcas crescem menos que o mapa; em tela estreita precisam ser maiores.
  const s = (follow ? 0.6 : 1) * (narrow ? 1.7 : 1);
  const bomb = bombAt(r, tick);

  return (
    <svg
      viewBox={`${view[0]} ${view[1]} ${size} ${size}`}
      className="aspect-square w-full rounded-lg bg-neutral-950 select-none"
      role="img"
      aria-label="Mapa da rodada visto de cima"
    >
      <image href={`/api/radar/${map}/${level}`} width="1000" height="1000" opacity="0.8" />

      {r.fires.map((f, i) =>
        tick >= f.start && tick < f.end ? (
          <circle
            key={i}
            cx={px(f.x)}
            cy={py(f.y)}
            r={length(FIRE_RADIUS)}
            fill="#ff7a1a"
            fillOpacity="0.45"
            stroke="#ff7a1a"
            opacity={other(f.z)}
          />
        ) : null,
      )}
      {r.smokes.map((f, i) =>
        tick >= f.start && tick < f.end ? (
          <circle
            key={i}
            cx={px(f.x)}
            cy={py(f.y)}
            r={length(SMOKE_RADIUS)}
            fill="#d4d4d4"
            fillOpacity="0.55"
            stroke="#fafafa"
            strokeOpacity="0.5"
            opacity={other(f.z)}
          />
        ) : null,
      )}

      {r.nades.map((n, i) => {
        const last = n.path[n.path.length - 1];
        if (tick < n.path[0][0]) return null;
        if (tick >= last[0]) {
          const boom = n.type === 'he' || n.type === 'flashbang';
          const age = (tick - last[0]) / seconds(0.5);
          return boom && age < 1 ? (
            <circle
              key={i}
              cx={px(last[1])}
              cy={py(last[2])}
              r={8 + 20 * age}
              fill={NADE[n.type]}
              opacity={(1 - age) * (other(last[3]) ?? 1)}
            />
          ) : null;
        }
        const flown = n.path.filter((p) => p[0] <= tick);
        const head = flown[flown.length - 1];
        return (
          <g key={i} opacity={other(head[3])}>
            <polyline
              points={flown.map((p) => `${px(p[1])},${py(p[2])}`).join(' ')}
              fill="none"
              stroke={NADE[n.type] ?? '#fff'}
              strokeOpacity="0.6"
              strokeWidth={1.5 * s}
            />
            <circle cx={px(head[1])} cy={py(head[2])} r={4 * s} fill={NADE[n.type] ?? '#fff'} />
          </g>
        );
      })}

      {r.shots.map(([at, who, x, y, yaw], i) => {
        if (tick < at || tick > at + seconds(0.12)) return null;
        const angle = (yaw * Math.PI) / 180;
        return (
          <line
            key={i}
            x1={px(x)}
            y1={py(y)}
            x2={px(x) + Math.cos(angle) * 90}
            y2={py(y) - Math.sin(angle) * 90}
            stroke={TEAM[r.players[who].side]}
            strokeOpacity="0.8"
            strokeWidth={1.5 * s}
          />
        );
      })}

      {r.kills.map((k, i) => {
        const [a, v] = [k.attacker, k.victim].map((p) => (p === null ? null : states[p]));
        if (!a || !v || k.attacker === null || tick < k.tick - 1 || tick > k.tick + seconds(1)) return null;
        return (
          <line
            key={i}
            x1={px(a.x)}
            y1={py(a.y)}
            x2={px(v.x)}
            y2={py(v.y)}
            stroke={TEAM[r.players[k.attacker].side]}
            strokeWidth={3 * s}
            strokeDasharray={`${8 * s} ${4 * s}`}
          />
        );
      })}

      {bomb && (
        <g transform={`translate(${px(bomb.x)} ${py(bomb.y)}) scale(${s})`} opacity={other(bomb.z)}>
          {bomb.exploded && <circle r="60" fill="#ff5a1f" opacity="0.5" />}
          <rect
            x="-9"
            y="-6"
            width="18"
            height="12"
            rx="2"
            fill={bomb.defused ? '#35c04b' : bomb.planted ? '#ff4d4d' : '#f0b43c'}
            stroke="#000"
          />
          <text textAnchor="middle" y="3.5" fontSize="9" fontWeight="700" fill="#000">
            C4
          </text>
        </g>
      )}

      {/* Mortos embaixo, você por cima de todos. */}
      {states
        .map((p, i) => ({ p, i }))
        .sort((a, b) => Number(a.p?.alive) - Number(b.p?.alive) || Number(a.i === me) - Number(b.i === me))
        .map(({ p, i }) => {
          if (!p) return null;
          const { side, name } = r.players[i];
          const blind = r.blinds.some(([who, from, to]) => who === i && tick >= from && tick < to);
          const carrying = r.carrier[Math.floor((tick - r.start) / r.step)] === i;
          return (
            <g
              key={i}
              transform={`translate(${px(p.x)} ${py(p.y)}) scale(${s})`}
              opacity={other(p.z) ?? (p.alive ? 1 : 0.6)}
            >
              {p.alive ? (
                <>
                  <path
                    d="M0-7 20 0 0 7Z"
                    transform={`rotate(${-p.yaw})`}
                    fill={i === me ? '#fff' : TEAM[side]}
                  />
                  <circle
                    r="10"
                    fill={blind ? '#fff' : TEAM[side]}
                    stroke={i === me ? '#fff' : blind ? TEAM[side] : '#000'}
                    strokeWidth={i === me || blind ? 3.5 : 1.5}
                  />
                  {carrying && <rect x="-4" y="-3" width="8" height="6" rx="1" fill="#000" />}
                </>
              ) : (
                <path d="M-6-6 6 6M6-6-6 6" stroke={TEAM[side]} strokeWidth="4" />
              )}
              {(p.alive || i === me) && (
                <text
                  y="25"
                  textAnchor="middle"
                  fontSize="13"
                  fontWeight={i === me ? 700 : 500}
                  fill="#fff"
                  stroke="#000"
                  strokeWidth="3"
                  paintOrder="stroke"
                >
                  {i === me ? 'Você' : [...name].slice(0, 12).join('')}
                </text>
              )}
            </g>
          );
        })}
    </svg>
  );
}

function Team(props: { r: Replay; side: Side; title: string; states: (State | null)[]; me: number; tick: number }) {
  const { r, side, states, me } = props;
  const carrier = r.carrier[Math.floor((props.tick - r.start) / r.step)];
  return (
    <section>
      <h3 className="mb-1.5 flex items-center gap-1.5 text-xs text-muted-foreground">
        <span className="size-2.5 rounded-full ring-1 ring-foreground/20" style={{ background: TEAM[side] }} />
        {props.title} ({side})
      </h3>
      <ul className="space-y-1.5 text-sm">
        {r.players.map((p, i) => {
          const s = states[i];
          if (p.side !== side) return null;
          return (
            <li key={p.id} className={cn(!s?.alive && 'opacity-50')}>
              <div className="flex items-center gap-1.5">
                <span className={cn('min-w-0 truncate', i === me && 'font-semibold')}>{p.name}</span>
                {carrier === i && <Bomb className="size-3.5 shrink-0" aria-label="com a C4" />}
                <span className="ml-auto shrink-0 text-xs text-muted-foreground tabular-nums">
                  {s?.alive ? (
                    `${s.weapon ? weapon(s.weapon) : ''} ${s.hp}`
                  ) : (
                    <Skull className="size-3.5" aria-label="morto" />
                  )}
                </span>
              </div>
              <div className="h-1 overflow-hidden rounded-full bg-muted">
                <div className="h-full" style={{ width: `${s?.hp ?? 0}%`, background: TEAM[side] }} />
              </div>
            </li>
          );
        })}
      </ul>
    </section>
  );
}

interface Moment {
  tick: number;
  seconds: number;
  kind: 'kill' | 'death' | 'mistake';
  title: string;
  mistakes: string[];
}

/** Suas kills, mortes e erros da rodada, um item por instante. */
function momentsOf(round: Round): Moment[] {
  const found = new Map<number, Moment>();
  for (const e of round.events) {
    const title = `${e.type === 'kill' ? 'Matou' : 'Morreu para'} ${e.other ?? 'o ambiente'} (${weapon(e.weapon)})`;
    found.set(e.tick, { tick: e.tick, seconds: e.seconds, kind: e.type, title, mistakes: [] });
  }
  for (const m of round.mistakes) {
    const same = found.get(m.tick);
    if (same) same.mistakes.push(m.text);
    else found.set(m.tick, { tick: m.tick, seconds: m.seconds, kind: 'mistake', title: m.label, mistakes: [m.text] });
  }
  return [...found.values()].sort((a, b) => a.tick - b.tick);
}

const MARK = { kill: 'bg-kill', death: 'bg-death', mistake: 'bg-warn' };
const SPEEDS: Option[] = [['0.5', '0,5×'], ['1', '1×'], ['2', '2×'], ['4', '4×']];
const LEVELS: Option[] = [['auto', 'Automático'], ['upper', 'Superior'], ['lower', 'Inferior']];
const VIEWS: Option[] = [['all', 'Mapa todo'], ['me', 'Seguir você']];

/** Granadas da rodada: ver o arremesso e guardar no acervo. */
function Nades(props: { r: Replay; matchId: string; me: number; onShow: (tick: number) => void }) {
  const { r, me } = props;
  const [who, setWho] = useState(me >= 0 ? 'me' : 'all');
  const [problem, setProblem] = useState('');
  const found = r.nades
    .map((n, index) => ({ ...n, index, tick: n.path[0][0] }))
    .filter((n) => who === 'all' || n.thrower === me)
    .sort((a, b) => a.tick - b.tick);
  const save = (nade: number) =>
    send<{ id: number }>('POST', '/api/grenades/from-replay', { match_id: props.matchId, round: r.num, nade }).then(
      ({ id }) => (location.hash = `#/granadas/${id}/editar`),
      (e: Error) => setProblem(e.message),
    );
  return (
    <section>
      <h3 className="mb-1.5 text-xs text-muted-foreground">Granadas da rodada</h3>
      {me >= 0 && (
        <ToggleField label="De quem" value={who} onChange={setWho} options={[['me', 'Suas'], ['all', 'Todas']]} />
      )}
      {problem && <ErrorAlert>{problem}</ErrorAlert>}
      {!found.length && <p className="mt-2 text-sm text-muted-foreground">Nenhuma granada.</p>}
      <ul className="mt-2 max-h-80 space-y-1 overflow-y-auto">
        {found.map((n) => (
          <li key={n.index} className="flex items-center gap-1">
            <button
              type="button"
              onClick={() => props.onShow(n.tick)}
              className="min-w-0 flex-1 rounded-md px-2 py-1.5 text-left text-sm outline-none hover:bg-muted focus-visible:ring-2 focus-visible:ring-ring"
            >
              <span className="text-muted-foreground tabular-nums">
                {clock(Math.max(0, (n.tick - r.freeze_end) / r.rate))}
              </span>{' '}
              <span className="font-medium">{NADE_LABEL[n.type] ?? n.type}</span>
              {who === 'all' && n.thrower !== null && (
                <span style={{ color: TEAM[r.players[n.thrower].side] }}> {r.players[n.thrower].name}</span>
              )}
              {n.throw && <span className="block text-xs text-muted-foreground">{howToThrow(n.throw)}</span>}
            </button>
            {n.throw && (
              <Button variant="ghost" size="icon" onClick={() => save(n.index)} aria-label="Salvar no acervo" title="Salvar no acervo">
                <BookmarkPlus />
              </Button>
            )}
          </li>
        ))}
      </ul>
      {!!found.length && found.every((n) => !n.throw) && (
        <p className="mt-2 text-xs text-muted-foreground">
          Sem os dados do arremesso para salvar: a partida ainda está sendo reprocessada ou a demo foi apagada.
        </p>
      )}
    </section>
  );
}

function Player(props: { matchId: string; r: Replay; round: Round; map: string; scale: RadarScale; meId: string; focus: number | null }) {
  const { r, round, scale } = props;
  const moments = useMemo(() => momentsOf(round), [round]);
  const me = r.players.findIndex((p) => p.id === props.meId);
  const lead = (tick: number) => Math.max(r.start, tick - LEAD_SECONDS * r.rate);
  // No tick da morte a vida já é zero: o lance é mostrado um tick antes.
  const [tick, setTick] = useState(props.focus === null ? r.start : lead(props.focus));
  const [target, setTarget] = useState(props.focus);
  const [playing, setPlaying] = useState(props.focus !== null);
  const [speed, setSpeed] = useState('1');
  const [level, setLevel] = useState('auto');
  const [view, setView] = useState('all');
  const [narrow] = useState(() => matchMedia('(max-width: 640px)').matches);
  const current = useRef(tick);
  current.current = tick;
  // Só para na ida até o lance; depois dele, Reproduzir segue até o fim.
  const pauseAt = target !== null && tick < target - 1 ? target - 1 : r.stop;

  useEffect(() => {
    if (!playing) return;
    let last = performance.now();
    let frame = requestAnimationFrame(function step(now) {
      const next = current.current + (Math.max(0, now - last) / 1000) * r.rate * Number(speed);
      last = now;
      if (next >= pauseAt) {
        setTick(pauseAt);
        setPlaying(false);
        return;
      }
      setTick(next);
      frame = requestAnimationFrame(step);
    });
    return () => cancelAnimationFrame(frame);
  }, [playing, speed, pauseAt, r]);

  const show = (moment: number) => {
    setTarget(moment);
    setTick(lead(moment));
    setPlaying(true);
  };
  const toggle = () => {
    if (!playing && tick >= r.stop) {
      setTarget(null);
      setTick(r.start);
    }
    setPlaying(!playing);
  };

  const states = r.players.map((_, i) => stateAt(r, i, tick));
  const mine = states[me];
  const auto: Level = scale.lower !== null && mine && mine.z < scale.lower ? 'lower' : 'upper';
  const shown = level === 'auto' ? auto : (level as Level);
  const elapsed = (t: number) => clock(Math.max(0, (t - r.freeze_end) / r.rate));
  const feed = r.kills.filter((k) => tick >= k.tick - 1 && tick < k.tick + 5 * r.rate);
  const side = r.players[me]?.side ?? 'CT';
  const position = (t: number) => (t - r.start) / (r.stop - r.start);

  return (
    <div className="grid gap-x-6 gap-y-5 lg:grid-cols-[minmax(0,1fr)_17rem]">
      <div className="mx-auto w-full max-w-[max(20rem,calc(100svh-18.5rem))] space-y-3">
        <div className="relative">
          <Scene {...{ r, tick, scale, states, me }} map={props.map} level={shown} follow={view === 'me' && me >= 0} narrow={narrow} />
          <ul className="pointer-events-none absolute top-2 right-2 space-y-1 text-xs text-white">
            {feed.map((k, i) => (
              <li key={i} className="ml-auto w-fit rounded bg-black/75 px-2 py-0.5">
                {k.attacker !== null && k.attacker !== k.victim && (
                  <b style={{ color: TEAM[r.players[k.attacker].side] }}>{r.players[k.attacker].name} </b>
                )}
                {weapon(k.weapon)}
                {k.headshot && ' (HS)'}
                {k.victim !== null && (
                  <b style={{ color: TEAM[r.players[k.victim].side] }}> {r.players[k.victim].name}</b>
                )}
              </li>
            ))}
          </ul>
        </div>

        <div className="flex items-center gap-3">
          <Button size="icon" onClick={toggle} aria-label={playing ? 'Pausar' : 'Reproduzir'}>
            {playing ? <Pause /> : tick >= r.stop ? <RotateCcw /> : <Play />}
          </Button>
          <div className="relative flex-1 pt-2.5">
            {moments.map((m) => (
              <span
                key={m.tick}
                aria-hidden="true"
                className={cn('absolute top-0 h-2 w-1 -translate-x-1/2 rounded-full', MARK[m.kind])}
                style={{ left: `calc(8px + ${position(m.tick)} * (100% - 16px))` }}
              />
            ))}
            <input
              type="range"
              aria-label="Posição no replay"
              aria-valuetext={elapsed(tick)}
              min={r.start}
              max={r.stop}
              step="1"
              value={Math.round(tick)}
              onChange={(e) => {
                setPlaying(false);
                setTarget(null);
                setTick(Number(e.target.value));
              }}
              onKeyDown={(e) => {
                const move = { ArrowLeft: -1, ArrowRight: 1 }[e.key];
                if (!move) return;
                e.preventDefault(); // um tick por tecla seria imperceptível
                setTarget(null);
                setTick(Math.max(r.start, Math.min(r.stop, tick + move * r.rate)));
              }}
              className="block h-4 w-full cursor-pointer accent-primary"
            />
          </div>
          <span className="w-20 text-right text-sm text-muted-foreground tabular-nums">
            {elapsed(tick)} / {elapsed(r.stop)}
          </span>
        </div>
        <div className="flex flex-wrap gap-4">
          <ToggleField label="Velocidade" value={speed} onChange={setSpeed} options={SPEEDS} />
          {me >= 0 && <ToggleField label="Câmera" value={view} onChange={setView} options={VIEWS} />}
          {scale.lower !== null && (
            <ToggleField label="Andar" value={level} onChange={setLevel} options={LEVELS} />
          )}
        </div>
      </div>

      <div className="space-y-5">
        <section>
          <h3 className="mb-1.5 text-xs text-muted-foreground">Seus momentos</h3>
          {!moments.length && <p className="text-sm text-muted-foreground">Sobreviveu sem kills.</p>}
          <ul className="space-y-1">
            {moments.map((m) => (
              <li key={m.tick}>
                <button
                  type="button"
                  onClick={() => show(m.tick)}
                  aria-current={target === m.tick || undefined}
                  className="w-full rounded-md px-2 py-1.5 text-left text-sm outline-none hover:bg-muted focus-visible:ring-2 focus-visible:ring-ring aria-[current]:bg-muted"
                >
                  <span className="flex items-baseline gap-2">
                    <span aria-hidden="true" className={cn('size-2 shrink-0 rounded-full', MARK[m.kind])} />
                    <span className="text-muted-foreground tabular-nums">{clock(m.seconds)}</span>
                    <span className="min-w-0 font-medium break-words">{m.title}</span>
                  </span>
                  {m.mistakes.map((text) => (
                    <span key={text} className="mt-1 block pl-4 text-muted-foreground">
                      {text}
                    </span>
                  ))}
                </button>
              </li>
            ))}
          </ul>
        </section>
        <Nades r={r} matchId={props.matchId} me={me} onShow={show} />
        <Team {...{ r, states, me, tick }} side={side} title="Seu time" />
        <Team {...{ r, states, me, tick }} side={side === 'CT' ? 'T' : 'CT'} title="Adversários" />
      </div>
    </div>
  );
}

export function ReplayPanel(props: {
  data: MatchDetail;
  focus: Focus;
  onRound: (num: number) => void;
  version: number;
}) {
  const { data, focus, onRound } = props;
  const { data: replay, error } = useApi<Replay>(
    `/api/matches/${encodeURIComponent(data.info.id)}/replay/${focus.round}`,
    props.version,
  );
  const panel = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (focus.tick !== null) panel.current?.scrollIntoView({ block: 'start' });
  }, [focus]);

  const at = data.rounds.findIndex((r) => r.num === focus.round);
  const round = data.rounds[at];
  const step = (label: string, to: Round | undefined, Icon: typeof Play) => (
    <Button variant="outline" size="icon" disabled={!to} aria-label={label} onClick={() => to && onRound(to.num)}>
      <Icon />
    </Button>
  );
  return (
    <div ref={panel} className="scroll-mt-28 sm:scroll-mt-16">
      <Panel
        title="Replay 2D"
        action={
          <div className="flex items-end gap-1.5">
            {step('Rodada anterior', data.rounds[at - 1], ChevronLeft)}
            <SelectField
              label="Rodada"
              value={String(focus.round)}
              onChange={(v) => onRound(Number(v))}
              options={data.rounds.map((r): Option => [String(r.num), `Rodada ${r.num}`])}
            />
            {step('Próxima rodada', data.rounds[at + 1], ChevronRight)}
          </div>
        }
      >
        {!data.radar ? (
          <p className="text-muted-foreground">Não há radar para este mapa.</p>
        ) : error ? (
          <ErrorAlert>{error}</ErrorAlert>
        ) : !round ? (
          <p className="text-muted-foreground">Esta rodada não existe.</p>
        ) : replay?.num !== focus.round ? (
          <Skeleton className="aspect-square max-h-[70svh] w-full rounded-lg" />
        ) : (
          <Player
            key={`${focus.round}/${focus.n}`}
            matchId={data.info.id}
            r={replay}
            round={round}
            map={data.info.map}
            scale={data.radar}
            meId={data.scoreboard.find((p) => p.me)?.steamid ?? ''}
            focus={focus.tick}
          />
        )}
      </Panel>
    </div>
  );
}
