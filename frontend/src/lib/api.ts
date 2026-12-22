import { useEffect, useState } from 'react';

export type Result = 'win' | 'loss' | 'tie';
export type Side = 'CT' | 'T';

export interface Status {
  steam_id: string | null;
  name: string | null;
  sync: { running: boolean; message: string; error: string | null };
  pending: number;
  done: number;
  errors: { id: string; path: string; error: string }[];
}

export interface Summary {
  kills: number;
  deaths: number;
  assists: number;
  adr: number | null;
  kast: number | null;
  hs: number | null;
  kd: number | null;
}

export interface GoalResult {
  kind: string;
  label: string;
  max: number;
  count: number;
  met: boolean;
}

export interface Goals {
  goals: {
    kind: string;
    label: string;
    tip: string;
    max: number;
    met: number;
    total: number;
    history: { match_id: string; map: string; count: number; met: boolean; before: boolean }[];
  }[];
  options: { kind: string; label: string; average: number; suggested: number }[];
  limit: number;
}

export interface Updates {
  current: string;
  installed: boolean;
  configured: boolean;
  error: string | null;
  update: { version: string; download: string } | null;
  versions: {
    version: string;
    date: string;
    items: string[];
    download: string | null;
    status: 'new' | 'current' | 'old';
  }[];
}

export interface AppSettings {
  version: string;
  auto_sync: boolean;
  keep_demos: number | null;
  demos: number[];
}

export interface Match extends Summary {
  goals: GoalResult[];
  id: string;
  played_at: number;
  map: string;
  mode: string;
  duration: number;
  rounds_won: number;
  rounds_lost: number;
  rating: number | null;
  rating_after: number | null;
  result: Result;
}

export interface Metric {
  key: string;
  label: string;
  unit: string;
  group: string;
  better: number;
  approximate: boolean;
  value: number | null;
  reference: number | null;
  sample: number;
  sample_label: string;
  enough: boolean;
}

export interface Insight {
  key: string;
  label: string;
  unit: string;
  segment: string;
  effect: number;
  value: number;
  reference: number;
  reference_label: string;
  sample: number;
  sample_label: string;
  approximate: boolean;
  tip: string;
  firm: boolean;
}

export interface Mistake {
  kind: string;
  label: string;
  text: string;
  on_death: boolean;
  seconds: number;
  tick: number;
}

export interface Pattern {
  kind: string;
  label: string;
  tip: string;
  count: number;
  rounds: number[];
  value: number | null;
  reference: number | null;
}

export interface Habit extends Omit<Pattern, 'rounds'> {
  examples: { match_id: string; map: string; round: number; tick: number }[];
}

export interface Insights {
  improve: Insight[];
  strengths: Insight[];
}

export interface RoundEvent {
  type: 'kill' | 'death';
  other: string | null;
  side: Side | null;
  weapon: string;
  headshot: boolean;
  opening: boolean;
  is_trade: boolean;
  traded: boolean;
  tick: number;
  seconds: number;
  distance: number | null;
  util_left: number;
}

/** Conversão de coordenadas do jogo para o radar; `lower` é a altura do andar de baixo. */
export interface RadarScale {
  pos_x: number;
  pos_y: number;
  scale: number;
  lower: number | null;
}

type Track = (number | null)[];
type Area = { start: number; end: number; x: number; y: number; z: number };

/** Uma rodada vista de cima. Jogadores são citados pelo índice em `players`; tempos, em ticks. */
export type PhotoKind = 'stand' | 'aim' | 'result';

export interface Mark {
  x: number;
  y: number;
  level: 'upper' | 'lower';
}

export interface LineupBody {
  map: string;
  side: Side | '';
  type: 'smoke' | 'flashbang' | 'he' | 'molotov' | 'decoy';
  name: string;
  origin: string;
  button: 'left' | 'right' | 'both';
  movement: 'stand' | 'crouch' | 'walk' | 'run';
  direction: '' | 'W' | 'A' | 'S' | 'D' | 'WA' | 'WD' | 'SA' | 'SD';
  jump: boolean;
  detail: string;
  notes: string;
  link: string;
  video_start: number;
  command: string;
  from_mark: Mark | null;
  to_mark: Mark | null;
  status: 'learn' | 'ready' | 'broken';
  favorite: boolean;
}

export interface Lineup extends LineupBody {
  id: number;
  tested_at: number | null;
  start: [x: number, y: number, z: number] | null;
  path: [x: number, y: number, z: number][] | null;
  /** Valor: quando o print foi salvo, para o navegador não usar o antigo. */
  photos: Partial<Record<PhotoKind, number>>;
}

export interface Execution {
  id: number;
  map: string;
  side: Side | '';
  name: string;
  notes: string;
  favorite: boolean;
  steps: { lineup: number; note: string }[];
}

export interface Collection {
  lineups: Lineup[];
  executions: Execution[];
}

export interface Replay {
  num: number;
  rate: number;
  step: number;
  start: number;
  freeze_end: number;
  end: number;
  stop: number;
  exploded: boolean;
  weapons: string[];
  players: {
    id: string;
    name: string;
    side: Side;
    x: Track;
    y: Track;
    z: Track;
    yaw: Track;
    hp: number[];
    weapon: Track;
  }[];
  carrier: Track;
  kills: {
    tick: number;
    attacker: number | null;
    victim: number | null;
    weapon: string;
    headshot: boolean;
  }[];
  shots: [tick: number, player: number, x: number, y: number, yaw: number][];
  blinds: [player: number, from: number, to: number][];
  nades: {
    type: string;
    side: Side | null;
    path: [tick: number, x: number, y: number, z: number][];
    thrower: number | null;
    throw?: (Pick<Lineup, 'button' | 'movement' | 'direction' | 'jump'> & { pitch: number; yaw: number }) | null;
  }[];
  smokes: Area[];
  fires: Area[];
  bomb: {
    tick: number;
    event: 'drop' | 'pickup' | 'finish_plant' | 'defuse';
    x: number | null;
    y: number | null;
    z: number | null;
  }[];
}

export interface MatchDetail {
  radar: RadarScale | null;
  info: Omit<Match, keyof Summary | 'goals'>;
  goals: GoalResult[];
  scoreboard: (Summary & {
    steamid: string;
    name: string;
    rating: number | null;
    mine: boolean;
    me: boolean;
  })[];
  rounds: {
    num: number;
    winner: Side | null;
    reason: string;
    side: Side | null;
    buy_ct: string | null;
    buy_t: string | null;
    events: RoundEvent[];
    mistakes: Mistake[];
  }[];
  metrics: Metric[];
  history: Record<string, number | null>;
  history_matches: number;
  review: { deaths: number; patterns: Pattern[]; key_rounds: number[] };
}

export type TrendPoint = {
  id: string;
  played_at: number;
  map: string;
  result: Result;
  rating: number | null;
} & Record<string, number | string | null>;

export interface MapStats extends Summary {
  map: string;
  matches: number;
  wins: number;
  rounds_ct: number;
  rounds_t: number;
  win_ct: number | null;
  win_t: number | null;
}

export interface Overview {
  matches: number;
  metrics: Metric[];
  insights: Insights;
  habits: Habit[];
  trend: TrendPoint[];
  maps: MapStats[];
  weapons: { weapon: string; kills: number; deaths: number; headshots: number }[];
  distances: { band: string; kills: number; deaths: number }[];
}

export interface Point {
  type: 'kill' | 'death';
  x: number;
  y: number;
  level: 'upper' | 'lower';
  side: Side;
  weapon: string;
  round: number;
  seconds: number;
  opening: boolean;
  traded: boolean;
  match_id: string;
  other: string | null;
}

export interface Positions {
  matches: number;
  has_lower: boolean;
  points: Point[];
}

export interface AiTask {
  running: boolean;
  error: string | null;
  configured: boolean;
  provider: string | null;
}

export interface AiEvent {
  round: number;
  tick: number;
  clock: string;
  text: string;
  weapon: string | null;
}

export interface AiFocus {
  title: string;
  how: string;
  theme: string | null;
  goal?: { kind: string; label: string; max: number } | null;
}

export interface MatchAi extends AiTask {
  model: string | null;
  estimate: { tokens: number; cost: number | null };
  review: {
    summary: string;
    mistakes: { title: string; theme: string | null; why: string; instead: string; events: AiEvent[] }[];
    strengths: { title: string; detail: string; events: AiEvent[] }[];
    focus: AiFocus | null;
    created_at: number;
    model: string;
  } | null;
}

export interface EvolutionAi extends AiTask {
  reviewed: number;
  total: number;
  needed: number;
  themes: {
    theme: string;
    label: string;
    matches: number;
    examples: { match_id: string; map: string; title: string; round: number; tick: number }[];
  }[];
  focus: (AiFocus & { map: string; match_id: string }) | null;
  summary: {
    summary: string;
    trends: { theme: string | null; direction: 'better' | 'worse' | 'same'; text: string }[];
    focus: AiFocus | null;
    created_at: number;
    matches: number;
  } | null;
}

export interface AiProvider {
  id: string;
  label: string;
  default_model: string;
  key_url: string;
  needs_key: boolean;
  note: string;
  key_hint: string | null;
  model: string | null;
  base_url: string | null;
}

export interface AiConfig {
  edition: 'account' | 'key';
  provider: string | null;
  model: string | null;
  limit: number | null;
  used: { count: number; cost: number; unknown: boolean };
  ready: boolean;
  account?: { connected: boolean; plan: string | null; message: string };
  models?: string[];
  providers?: AiProvider[];
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(path, init);
  } catch {
    throw new Error('O servidor local não está respondendo. Inicie o CS Analyzer de novo.');
  }
  const body = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = Array.isArray(body?.detail) ? body.detail[0]?.msg?.replace('Value error, ', '') : body?.detail;
    throw new Error(typeof detail === 'string' ? detail : `Erro ${response.status}`);
  }
  return body as T;
}

export const get = <T>(path: string) => request<T>(path);
export const send = <T = null>(method: string, path: string, body?: unknown) =>
  request<T>(path, {
    method,
    headers: { 'X-CS-Analyzer': '1', 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
export const post = (path: string) => send('POST', path);
export const upload = <T = null>(method: string, path: string, body: Blob) =>
  request<T>(path, { method, headers: { 'X-CS-Analyzer': '1' }, body });

/** Tarefa de IA: consulta de novo enquanto ela roda. */
export function useAiTask<T extends AiTask>(path: string, version: unknown) {
  const [n, setN] = useState(0);
  const [failure, setFailure] = useState('');
  const { data, error } = useApi<T>(path, `${version}/${n}`);
  const refresh = () => setN((v) => v + 1);
  useEffect(() => {
    if (!data?.running) return;
    const timer = setTimeout(refresh, 2000);
    return () => clearTimeout(timer);
  }, [data]);
  const start = () => {
    setFailure('');
    post(path).then(refresh, (e: Error) => setFailure(e.message));
  };
  return { data, start, error: failure || data?.error || error };
}

/** Busca `path` e refaz quando ele ou `version` muda, mantendo os dados antigos enquanto carrega. */
export function useApi<T>(path: string, version: unknown = 0) {
  const [state, setState] = useState<{ data?: T; error?: string }>({});
  useEffect(() => {
    let current = true;
    get<T>(path).then(
      (data) => current && setState({ data }),
      (error: Error) => current && setState({ error: error.message }),
    );
    return () => {
      current = false;
    };
  }, [path, version]);
  return state;
}

export function query(params: Record<string, string | number | boolean | undefined>) {
  const entries = Object.entries(params).filter(([, v]) => v !== '' && v !== undefined);
  return new URLSearchParams(entries.map(([k, v]) => [k, String(v)])).toString();
}
