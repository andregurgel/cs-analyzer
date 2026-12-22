import { ArrowDown, ArrowLeft, ArrowUp, Download, ExternalLink, Pencil, Plus, Target, Trash2, Upload, X } from 'lucide-react';
import { useEffect, useId, useRef, useState, type ComponentProps, type ReactNode } from 'react';
import { toast } from 'sonner';
import { ErrorAlert, PageTitle, Panel, Pending, SelectField, SIDES, ToggleField, type Option } from '@/components/common';
import {
  CopyButton, FavoriteButton, HowTo, LineupCard, PHOTO_KINDS, Photos, photoUrl, Tags,
} from '@/components/lineup';
import { GrenadeMap, hasPoint, MapPicker } from '@/components/grenade-map';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { get, query, send, upload, useApi, type Collection, type Execution, type Lineup, type LineupBody, type Mark, type PhotoKind, type RadarScale } from '@/lib/api';
import { clock, date, mapName, plural } from '@/lib/format';
import {
  DIRECTION, emptyLineup, howToThrow, linkStart, mapOptions, MOVEMENT, moving, NADE_LABEL, parseClock,
  commandPosition, fromPoint, shrink, STATUS, toPoint, youtubeId,
} from '@/lib/grenades';
import { cn } from '@/lib/utils';

const API = '/api/grenades';
const options = (labels: Record<string, string>) => Object.entries(labels) as Option[];
const go = (path: string) => (location.hash = `#/granadas${path}`);
const failed = (e: Error) => void toast.error(e.message);

/** Filtro que continua igual quando você volta à tela no meio da partida. */
function useSaved(key: string, initial: string) {
  const name = `cs-analyzer-granadas-${key}`;
  const [value, setValue] = useState(() => localStorage.getItem(name) ?? initial);
  const save = (v: string) => {
    localStorage.setItem(name, v);
    setValue(v);
  };
  return [value, save] as const;
}

const forSide = (x: { side: string }, side: string) => side === 'all' || !x.side || x.side === side;

function Back({ to = '', children }: { to?: string; children: ReactNode }) {
  return (
    <Button asChild variant="ghost" size="sm" className="mb-4 -ml-2">
      <a href={`#/granadas${to}`}>
        <ArrowLeft /> {children}
      </a>
    </Button>
  );
}

/** Abre o CS2 no mapa. Com uma granada, deixa a posição dela pronta para colar no console. */
function PracticeButton({ map, lineup }: { map: string; lineup?: Lineup }) {
  const [busy, setBusy] = useState(false);
  const [help, setHelp] = useState<{ started: boolean; command: string }>();
  const start = async () => {
    setBusy(true);
    try {
      const ready = await send<{ started: boolean; command: string }>('POST', `${API}/practice`, { map });
      await navigator.clipboard.writeText(ready.command).catch(() => {});
      setHelp(ready);
    } catch (e) {
      failed(e as Error);
    }
    setBusy(false);
  };
  return (
    <>
      <Button onClick={start} disabled={busy}>
        <Target /> Treinar em {mapName(map)}
      </Button>
      {help && (
        <div role="status" className="w-full rounded-lg bg-muted p-3 text-sm">
          <ol className="list-decimal space-y-3 pl-5">
            <li>
              {help.started
                ? 'O CS2 está abrindo. Espere o menu principal.'
                : 'O CS2 já está aberto. Saia da partida, se estiver em uma: o próximo passo troca de mapa.'}
            </li>
            <li className="space-y-2">
              <p>
                Abra o console, cole <code className="rounded bg-background px-1.5 py-0.5 select-all">{help.command}</code> e
                aperte Enter. O comando já foi copiado.
              </p>
              <CopyButton text={help.command} label="Copiar comando" />
            </li>
            {lineup?.command && (
              <li className="space-y-2">
                <p>No mapa, copie a posição desta granada, cole no console e aperte Enter.</p>
                <CopyButton text={lineup.command} label="Copiar posição" />
              </li>
            )}
          </ol>
        </div>
      )}
    </>
  );
}

function ExecutionCard({ run, lineups }: { run: Execution; lineups: Map<number, Lineup> }) {
  return (
    <li className="relative rounded-xl bg-card p-4 text-sm ring-1 ring-foreground/10 transition-shadow focus-within:ring-2 focus-within:ring-ring hover:ring-foreground/30">
      <a href={`#/granadas/execucao/${run.id}`} className="text-base font-semibold break-words outline-none after:absolute after:inset-0">
        {run.name}
      </a>
      <p className="mt-1 text-muted-foreground break-words">
        {mapName(run.map)}
        {run.side && `, ${run.side}`}: {run.steps.map((s) => lineups.get(s.lineup)?.name).join(', ') || 'sem granadas'}
      </p>
    </li>
  );
}

function Transfer({ empty, onDone }: { empty: boolean; onDone: () => void }) {
  const input = useRef<HTMLInputElement>(null);
  const load = (file?: File) => {
    if (!file) return;
    upload<{ lineups: number; executions: number }>('POST', `${API}/import`, file).then((added) => {
      toast.success('Acervo importado', {
        description: `${plural(added.lineups, 'granada nova', 'granadas novas')} e ${plural(added.executions, 'execução nova', 'execuções novas')}.`,
      });
      onDone();
    }, failed);
  };
  return (
    <>
      {!empty && (
        <Button asChild variant="outline" title="Baixa um arquivo com granadas, prints e execuções">
          <a href={`${API}/export`} download>
            <Download /> Exportar
          </a>
        </Button>
      )}
      <Button variant="outline" title="Acrescenta as granadas de um arquivo exportado" onClick={() => input.current?.click()}>
        <Upload /> Importar
      </Button>
      <input
        ref={input}
        type="file"
        accept=".json,application/json"
        hidden
        onChange={(e) => {
          load(e.target.files?.[0]);
          e.target.value = '';
        }}
      />
    </>
  );
}

/** Todas as granadas filtradas sobre o radar; escolher uma mostra como jogar. */
function MapView({ map, lineups, reload }: { map: string; lineups: Lineup[]; reload: () => void }) {
  const [picked, setPicked] = useState<number | null>(null);
  const placed = lineups.filter(hasPoint);
  const missing = lineups.filter((l) => !hasPoint(l));
  const chosen = placed.find((l) => l.id === picked);
  if (!lineups.length) return <p className="text-sm text-muted-foreground">Nenhuma granada com esses filtros.</p>;
  return (
    <div className="grid items-start gap-5 lg:grid-cols-[minmax(0,1fr)_20rem]">
      <GrenadeMap map={map} lineups={placed} active={picked} onPick={setPicked} />
      <div className="space-y-4 text-sm">
        {chosen && (
          <ul>
            <LineupCard lineup={chosen} onChange={reload} />
          </ul>
        )}
        <ul className="space-y-1">
          {placed.map((l) => (
            <li key={l.id}>
              <button
                type="button"
                aria-pressed={picked === l.id}
                onClick={() => setPicked(picked === l.id ? null : l.id)}
                className="w-full rounded-md px-2 py-1.5 text-left break-words outline-none hover:bg-muted focus-visible:ring-2 focus-visible:ring-ring aria-pressed:bg-muted"
              >
                <span className="font-medium">
                  {NADE_LABEL[l.type]} {l.name}
                </span>
                {l.origin && <span className="text-muted-foreground"> de {l.origin}</span>}
              </button>
            </li>
          ))}
        </ul>
        {missing.length > 0 && (
          <div>
            <p className="mb-1 text-muted-foreground">Ainda sem marca no mapa:</p>
            <ul className="space-y-1">
              {missing.map((l) => (
                <li key={l.id}>
                  <a href={`#/granadas/${l.id}/editar`} className="block rounded-md px-2 py-1.5 break-words underline underline-offset-4 hover:bg-muted">
                    Marcar {l.name}
                  </a>
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>
    </div>
  );
}

function List({ data, reload }: { data: Collection; reload: () => void }) {
  const [map, setMap] = useSaved('mapa', 'all');
  const [side, setSide] = useSaved('lado', 'all');
  const [type, setType] = useSaved('tipo', 'all');
  const [status, setStatus] = useSaved('situacao', 'all');
  const [view, setView] = useSaved('visao', 'cards');
  const [text, setText] = useState('');
  const byId = new Map(data.lineups.map((l) => [l.id, l]));
  const used = [...new Set([...data.lineups, ...data.executions].map((x) => x.map))];
  const inMap = (x: { map: string; side: string }) => (map === 'all' || x.map === map) && forSide(x, side);
  const plain = (s: string) => s.normalize('NFD').replace(/\p{M}/gu, '').toLowerCase();
  const matches = (...fields: string[]) => plain(fields.join(' ')).includes(plain(text.trim()));
  const lineups = data.lineups.filter(
    (l) =>
      inMap(l) &&
      (type === 'all' || l.type === type) &&
      (status === 'all' || l.status === status) &&
      matches(l.name, l.origin, l.notes, NADE_LABEL[l.type], mapName(l.map)),
  );
  const runs = data.executions.filter((r) => inMap(r) && matches(r.name, r.notes, mapName(r.map)));
  const empty = !data.lineups.length && !data.executions.length;
  const maps = mapOptions(used);

  return (
    <>
      <div className="mb-6 flex flex-wrap items-start justify-between gap-4">
        <div className="[&>div]:mb-0">
          <PageTitle title="Granadas">Seu acervo para treinar e consultar durante as partidas.</PageTitle>
        </div>
        <div className="flex flex-wrap gap-2">
          <Transfer empty={empty} onDone={reload} />
          <Button asChild variant="outline">
            <a href="#/granadas/execucao/nova">
              <Plus /> Nova execução
            </a>
          </Button>
          <Button asChild>
            <a href="#/granadas/nova">
              <Plus /> Nova granada
            </a>
          </Button>
        </div>
      </div>

      {empty ? (
        <Panel title="Comece pelo que você já viu">
          <ul className="mb-5 list-disc space-y-2 pl-4 text-sm">
            <li>Viu uma granada no YouTube ou no Instagram? Crie uma nova e cole o link para treinar depois.</li>
            <li>Acertou uma numa partida? No Replay 2D, em “Granadas da rodada”, salve com posição, mira e jeito de jogar.</li>
            <li>Já tem um acervo em outro PC, ou um amigo tem? Exporte lá e use Importar aqui.</li>
          </ul>
        </Panel>
      ) : (
        <div className="space-y-8">
          <div className="flex flex-wrap items-end gap-x-4 gap-y-3">
            <SelectField label="Mapa" value={map} onChange={setMap} options={[['all', 'Todos'], ...maps.filter(([m]) => used.includes(m) || m === map)]} />
            <ToggleField label="Lado" value={side} onChange={setSide} options={SIDES} />
            <SelectField label="Tipo" value={type} onChange={setType} options={[['all', 'Todos'], ...options(NADE_LABEL)]} />
            <SelectField label="Situação" value={status} onChange={setStatus} options={[['all', 'Todas'], ...options(STATUS)]} />
            <Field label="Buscar" className="w-full sm:w-52">
              {(id) => <Input id={id} type="search" value={text} onChange={(e) => setText(e.target.value)} placeholder="jungle, janela…" />}
            </Field>
          </div>
          <div className="flex flex-wrap items-end gap-3">
            <ToggleField label="Ver como" value={view} onChange={setView} options={[['cards', 'Cartões'], ['map', 'Mapa']]} />
            {map !== 'all' && <PracticeButton key={map} map={map} />}
          </div>
          {runs.length > 0 && (
            <section>
              <h2 className="mb-3 text-lg font-semibold">Execuções</h2>
              <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                {runs.map((r) => (
                  <ExecutionCard key={r.id} run={r} lineups={byId} />
                ))}
              </ul>
            </section>
          )}
          <section>
            <h2 className="mb-3 text-lg font-semibold">Granadas</h2>
            {view === 'map' ? (
              map === 'all' ? (
                <div className="text-sm">
                  <p className="mb-2 text-muted-foreground">Escolha o mapa:</p>
                  <ul className="flex flex-wrap gap-2">
                    {used.map((m) => (
                      <li key={m}>
                        <Button variant="outline" onClick={() => setMap(m)}>
                          {mapName(m)}
                        </Button>
                      </li>
                    ))}
                  </ul>
                </div>
              ) : (
                <MapView key={map} map={map} lineups={lineups} reload={reload} />
              )
            ) : lineups.length ? (
              <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
                {lineups.map((l) => (
                  <LineupCard key={l.id} lineup={l} onChange={reload} />
                ))}
              </ul>
            ) : (
              <p className="text-sm text-muted-foreground">Nenhuma granada com esses filtros.</p>
            )}
          </section>
        </div>
      )}
    </>
  );
}

function Video({ link, start }: { link: string; start: number }) {
  const id = youtubeId(link);
  if (!link) return null;
  return (
    <Panel title="Vídeo">
      {id && (
        <iframe
          title="Vídeo da granada"
          src={`https://www.youtube-nocookie.com/embed/${id}?start=${start}`}
          className="mb-3 aspect-video w-full rounded-lg"
          referrerPolicy="strict-origin-when-cross-origin"
          allow="encrypted-media; picture-in-picture; fullscreen"
          loading="lazy"
        />
      )}
      <Button asChild variant="outline" size="sm">
        <a href={link} target="_blank" rel="noreferrer">
          <ExternalLink /> Abrir vídeo{start > 0 && !id && ` (em ${clock(start)})`}
        </a>
      </Button>
    </Panel>
  );
}

function RemoveButton({ what, label = 'Excluir', onConfirm }: { what: string; label?: string; onConfirm: () => void }) {
  const [asking, setAsking] = useState(false);
  if (!asking)
    return (
      <Button variant="ghost" onClick={() => setAsking(true)}>
        <Trash2 /> {label}
      </Button>
    );
  return (
    <span className="flex flex-wrap items-center gap-2 text-sm">
      Excluir {what}?
      <Button variant="destructive" size="sm" onClick={onConfirm} autoFocus>
        Excluir
      </Button>
      <Button variant="ghost" size="sm" onClick={() => setAsking(false)}>
        Cancelar
      </Button>
    </span>
  );
}

function Detail({ lineup: l, runs, reload }: { lineup: Lineup; runs: Execution[]; reload: () => void }) {
  const mark = (status: Lineup['status']) => send('PATCH', `${API}/${l.id}`, { status }).then(reload, failed);
  const mine = runs.filter((r) => r.steps.some((s) => s.lineup === l.id));
  const placed = hasPoint(l);
  const side = placed || l.link;
  return (
    <>
      <Back>Granadas</Back>
      <div className="mb-5 flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0 space-y-2">
          <h1 className="text-2xl font-semibold tracking-tight break-words">
            {l.name}
            {l.origin && <span className="font-normal text-muted-foreground"> de {l.origin}</span>}
          </h1>
          <div className="flex flex-wrap items-center gap-2 text-sm">
            <span>{mapName(l.map)}</span>
            <Tags lineup={l} />
          </div>
        </div>
        <div className="flex items-center gap-1">
          <FavoriteButton lineup={l} onChange={reload} />
          <Button asChild variant="outline">
            <a href={`#/granadas/${l.id}/editar`}>
              <Pencil /> Editar
            </a>
          </Button>
        </div>
      </div>
      <div className="mb-5 rounded-xl bg-card p-4 ring-1 ring-foreground/10">
        <HowTo lineup={l} large />
        {l.notes && <p className="mt-3 max-w-prose text-sm break-words whitespace-pre-wrap">{l.notes}</p>}
      </div>
      <div className={cn('grid items-start gap-5', side && 'lg:grid-cols-[minmax(0,1fr)_20rem]')}>
        <div className="space-y-5">
          {Object.keys(l.photos).length ? (
            <Photos lineup={l} />
          ) : (
            <p className="rounded-xl border border-dashed p-6 text-sm text-muted-foreground">
              Ainda sem prints. No treino, tire um de onde ficar e outro de onde mirar, e adicione em Editar.
            </p>
          )}
          <div className="flex flex-wrap items-center gap-2">
            <PracticeButton map={l.map} lineup={l} />
            {l.command && <CopyButton text={l.command} label="Copiar posição" />}
          </div>
          <div className="flex flex-wrap items-center gap-2 border-t pt-4">
            {l.status !== 'ready' ? (
              <Button variant="outline" onClick={() => mark('ready')}>
                Acertei, está pronta
              </Button>
            ) : (
              <>
                <Button variant="outline" onClick={() => mark('ready')}>
                  Testei hoje
                </Button>
                <Button variant="ghost" onClick={() => mark('broken')}>
                  Não funciona mais
                </Button>
              </>
            )}
            <span className="text-sm text-muted-foreground">
              {l.tested_at ? `Último teste: ${date(l.tested_at)}` : 'Ainda não testada'}
            </span>
            <span className="ml-auto">
              <RemoveButton
                what={mine.length ? 'e tirar das execuções' : 'esta granada'}
                onConfirm={() => send('DELETE', `${API}/${l.id}`).then(() => (reload(), go('')), failed)}
              />
            </span>
          </div>
        </div>
        {side && (
          <div className="space-y-5">
            {placed && <GrenadeMap map={l.map} lineups={[l]} />}
            <Video link={l.link} start={l.video_start} />
          </div>
        )}
      </div>
      {mine.length > 0 && (
        <p className="mt-6 text-sm text-muted-foreground">
          Usada em:{' '}
          {mine.map((r, i) => (
            <span key={r.id}>
              {i > 0 && ', '}
              <a className="text-foreground underline underline-offset-4" href={`#/granadas/execucao/${r.id}`}>
                {r.name}
              </a>
            </span>
          ))}
        </p>
      )}
    </>
  );
}

function Field(props: { label: string; hint?: ReactNode; error?: string; className?: string; children: (id: string) => ReactNode }) {
  const id = useId();
  return (
    <div className={cn('grid content-start gap-1.5', props.className)}>
      <label htmlFor={id} className="text-xs text-muted-foreground">
        {props.label}
      </label>
      {props.children(id)}
      {props.error ? (
        <p className="text-xs text-destructive" role="alert">{props.error}</p>
      ) : (
        props.hint && <p className="text-xs text-muted-foreground">{props.hint}</p>
      )}
    </div>
  );
}

const TextArea = ({ className, ...props }: ComponentProps<'textarea'>) => (
  <textarea
    className={cn(
      'min-h-20 w-full rounded-lg border border-input bg-transparent px-2.5 py-2 text-base outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 md:text-sm dark:bg-input/30',
      className,
    )}
    {...props}
  />
);

type PhotoChanges = Partial<Record<PhotoKind, { blob: Blob; url: string } | null>>; // null: apagar

function PhotoFields(props: { lineup?: Lineup; changes: PhotoChanges; onChange: (kind: PhotoKind, blob: Blob | null) => void }) {
  const { lineup, changes, onChange } = props;
  const [active, setActive] = useState<PhotoKind>('stand');
  const add = async (kind: PhotoKind, file?: Blob | null) => {
    if (!file) return;
    try {
      onChange(kind, await shrink(file));
      const next = PHOTO_KINDS.findIndex(([k]) => k === kind) + 1;
      if (next < PHOTO_KINDS.length) setActive(PHOTO_KINDS[next][0]);
    } catch {
      toast.error('Não foi possível ler esta imagem.');
    }
  };
  useEffect(() => {
    const paste = (e: ClipboardEvent) => {
      const file = [...(e.clipboardData?.files ?? [])].find((f) => f.type.startsWith('image/'));
      if (!file) return; // texto colado segue para o campo
      e.preventDefault();
      add(active, file);
    };
    addEventListener('paste', paste);
    return () => removeEventListener('paste', paste);
  });
  return (
    <div className="grid gap-4 sm:grid-cols-3">
      {PHOTO_KINDS.map(([kind, label]) => {
        const change = changes[kind];
        const src = change ? change.url : change === undefined && lineup?.photos[kind] ? photoUrl(lineup, kind) : '';
        return (
          <div key={kind} className="space-y-2">
            <button
              type="button"
              aria-pressed={active === kind}
              onClick={() => setActive(kind)}
              onDragOver={(e) => e.preventDefault()}
              onDrop={(e) => {
                e.preventDefault();
                add(kind, e.dataTransfer.files[0]);
              }}
              className={cn(
                'relative flex aspect-video w-full items-center justify-center overflow-hidden rounded-lg border border-dashed bg-muted/40 p-2 text-center text-sm outline-none focus-visible:ring-2 focus-visible:ring-ring',
                active === kind && 'border-2 border-solid border-kill',
              )}
            >
              {src ? (
                <img src={src} alt={label} className="absolute inset-0 size-full object-cover" />
              ) : (
                <span className="text-muted-foreground">{active === kind ? 'Cole aqui com Ctrl+V' : 'Clique para colar aqui'}</span>
              )}
            </button>
            <div className="flex items-center justify-between gap-1 text-sm">
              <span className="font-medium">{label}</span>
              <span className="flex">
                <Button asChild variant="ghost" size="sm">
                  <label className="cursor-pointer focus-within:ring-2 focus-within:ring-ring">
                    Arquivo
                    <input
                      type="file"
                      accept="image/png,image/jpeg,image/webp"
                      className="sr-only"
                      aria-label={`${label}: escolher arquivo`}
                      onChange={(e) => add(kind, e.target.files?.[0])}
                    />
                  </label>
                </Button>
                {src && (
                  <Button type="button" variant="ghost" size="icon-sm" aria-label={`Remover print: ${label}`} onClick={() => onChange(kind, null)}>
                    <X />
                  </Button>
                )}
              </span>
            </div>
          </div>
        );
      })}
    </div>
  );
}

/** Dentro de uma execução: ao terminar volta para ela, em vez de abrir a página da granada. */
interface Inside {
  preset?: Partial<LineupBody>;
  onDone: (result: { saved?: number; deleted?: number }) => void;
}

/** Avisa o nome do lugar quando o ponto muda. `before` é o nome do ponto anterior. */
function usePlace(map: string, point: Mark | null | undefined, z: number | undefined, onPlace: (place: string, before?: string) => void) {
  const last = useRef<{ key: string; place?: string }>(undefined);
  const key = point === undefined ? undefined : point ? query({ x: point.x, y: point.y, z, level: point.level }) : '';
  useEffect(() => {
    if (key === undefined || last.current?.key === key) return;
    const opening = !last.current; // granada já salva: só guarda o nome, não mexe nos campos
    let current = true;
    const timer = setTimeout(async () => {
      let place = '';
      if (key)
        try {
          place = (await get<{ name: string | null }>(`/api/maps/${map}/place?${key}`)).name ?? '';
        } catch {
          return; // sem os nomes, a pessoa preenche
        }
      if (!current) return;
      if (!opening) onPlace(place, last.current?.place);
      last.current = { key, place };
    }, opening ? 0 : 200); // espera terminar de arrastar
    return () => {
      current = false;
      clearTimeout(timer);
    };
  }, [map, key]);
}

function LineupForm(props: { lineup?: Lineup; maps: Option[]; reload: () => void; inside?: Inside }) {
  const { lineup, maps, reload, inside } = props;
  const [form, setForm] = useState<LineupBody>(() => {
    if (lineup) return lineup;
    const map = localStorage.getItem('cs-analyzer-granadas-mapa');
    const side = localStorage.getItem('cs-analyzer-granadas-lado');
    const empty = emptyLineup(map && map !== 'all' ? map : 'de_mirage', side === 'CT' || side === 'T' ? side : '');
    return { ...empty, ...inside?.preset };
  });
  const [start, setStart] = useState(form.video_start ? clock(form.video_start) : '');
  const [photos, setPhotos] = useState<PhotoChanges>({});
  const [tried, setTried] = useState(false);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState('');
  useEffect(() => {
    if (inside) scrollTo(0, 0);
  }, []);
  const set = <K extends keyof LineupBody>(key: K, value: LineupBody[K]) => setForm((f) => ({ ...f, [key]: value }));
  const { data: scale } = useApi<RadarScale | null>(`/api/maps/${form.map}`);
  const path = lineup && lineup.map === form.map ? lineup.path : null;
  // Os campos acompanham os pontos do mapa, sem apagar um nome que a pessoa escreveu.
  const fill = (key: 'origin' | 'name') => (place: string, before?: string) =>
    setForm((f) => (!f[key].trim() || f[key] === before ? { ...f, [key]: place } : f));
  usePlace(form.map, scale ? fromPoint(form, scale) : undefined, commandPosition(form.command)?.[2], fill('origin'));
  usePlace(form.map, scale ? toPoint({ ...form, path }, scale) : undefined, undefined, fill('name'));
  const seconds = start.trim() ? parseClock(start) : 0;
  const errors = {
    name: form.name.trim() ? '' : 'Diga onde a granada cai.',
    link: !form.link.trim() || /^https?:\/\/\S+$/.test(form.link.trim()) ? '' : 'O link precisa começar com https://',
    start: seconds === null ? 'Use minutos e segundos, como 1:30.' : '',
    command: !form.command.trim() || commandPosition(form.command) ? '' : 'Cole a linha inteira do getpos: setpos …;setang …',
  };
  const show = (key: keyof typeof errors) => (tried ? errors[key] : '');

  const save = async () => {
    setTried(true);
    if (Object.values(errors).some(Boolean)) return;
    setBusy(true);
    setProblem('');
    const body: LineupBody = { ...form, video_start: seconds ?? 0, direction: moving(form) ? form.direction : '' };
    // Um getpos novo descarta a trajetória gravada, mas a granada continua caindo no mesmo lugar.
    if (path && scale && form.command !== lineup?.command) body.to_mark = toPoint({ ...form, path }, scale);
    let id = lineup?.id;
    try {
      if (id) await send('PUT', `${API}/${id}`, body);
      else id = (await send<{ id: number }>('POST', API, body)).id;
    } catch (e) {
      setProblem((e as Error).message);
      setBusy(false);
      return;
    }
    try {
      for (const [kind, change] of Object.entries(photos)) {
        const url = `${API}/${id}/photos/${kind}`;
        if (change) await upload('PUT', url, change.blob);
        else await send('DELETE', url);
      }
    } catch (e) {
      toast.error('A granada foi salva, mas um print não', { description: (e as Error).message });
    }
    reload();
    if (inside) inside.onDone({ saved: id });
    else go(`/${id}`);
  };

  return (
    <>
      {inside ? (
        <Button variant="ghost" size="sm" className="mb-4 -ml-2" onClick={() => inside.onDone({})}>
          <ArrowLeft /> Voltar para a execução
        </Button>
      ) : (
        <Back to={lineup ? `/${lineup.id}` : ''}>{lineup ? lineup.name : 'Granadas'}</Back>
      )}
      <PageTitle title={lineup ? 'Editar granada' : 'Nova granada'} />
      <form
        className="max-w-4xl space-y-5"
        onSubmit={(e) => {
          e.preventDefault();
          save();
        }}
      >
        <Panel title="Qual granada">
          <div className="space-y-4">
            <div className="flex flex-wrap gap-4">
              <SelectField label="Mapa" value={form.map} onChange={(v) => v !== form.map && setForm((f) => ({ ...f, map: v, command: '', from_mark: null, to_mark: null }))} options={maps} />
              <ToggleField
                label="Lado"
                value={form.side || 'all'}
                onChange={(v) => set('side', v === 'all' ? '' : (v as 'CT' | 'T'))}
                options={SIDES}
              />
              <ToggleField label="Tipo" value={form.type} onChange={(v) => set('type', v as Lineup['type'])} options={options(NADE_LABEL)} />
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Onde ela cai" error={show('name')}>
                {(id) => <Input id={id} value={form.name} maxLength={120} aria-invalid={!!show('name')} onChange={(e) => set('name', e.target.value)} placeholder="Jungle" />}
              </Field>
              <Field label="De onde você joga">
                {(id) => <Input id={id} value={form.origin} maxLength={120} onChange={(e) => set('origin', e.target.value)} placeholder="Rampa T" />}
              </Field>
            </div>
          </div>
        </Panel>

        <Panel title="No mapa" description="Clique para marcar de onde a granada sai e onde ela cai. Os campos acima são preenchidos com o nome do lugar.">
          <MapPicker
            key={form.map}
            map={form.map}
            scale={scale}
            value={{ ...form, path }}
            onChange={(marks) => setForm((f) => ({ ...f, ...marks }))}
          />
        </Panel>

        <Panel title="Como jogar" description={howToThrow(form)}>
          <div className="space-y-4">
            <div className="flex flex-wrap gap-4">
              <ToggleField label="Botão do mouse" value={form.button} onChange={(v) => set('button', v as Lineup['button'])} options={[['left', 'Esquerdo'], ['right', 'Direito'], ['both', 'Os dois']]} />
              <ToggleField
                label="Soltura"
                value={form.jump ? 'jump' : 'normal'}
                onChange={(v) => set('jump', v === 'jump')}
                options={[['normal', 'Só soltar'], ['jump', 'Pular e soltar']]}
              />
            </div>
            <div className="flex flex-wrap gap-4">
              <ToggleField label="Movimento" value={form.movement} onChange={(v) => set('movement', v as Lineup['movement'])} options={[...options(MOVEMENT).filter(([k]) => k !== 'walk'), ['walk', 'Andando']]} />
              {moving(form) && (
                <SelectField
                  label="Direção"
                  value={form.direction || 'none'}
                  onChange={(v) => set('direction', v === 'none' ? '' : (v as Lineup['direction']))}
                  options={[['none', 'Não informada'], ...options(DIRECTION)]}
                />
              )}
            </div>
            <Field label="Detalhe do movimento">
              {(id) => <Input id={id} value={form.detail} maxLength={120} onChange={(e) => set('detail', e.target.value)} placeholder="Dê 2 passos e solte no terceiro" />}
            </Field>
          </div>
        </Panel>

        <Panel title="Posição e mira" description="No treino, pare no lugar, mire, abra o console e digite getpos. O CS2 copia a posição: é só colar aqui. Ela vale para qualquer resolução e sensibilidade.">
          <Field label="Resultado do getpos" error={show('command')}>
            {(id) => (
              <Input id={id} className="font-mono" value={form.command} aria-invalid={!!show('command')} onChange={(e) => set('command', e.target.value)} placeholder="setpos … ;setang …" />
            )}
          </Field>
        </Panel>

        <Panel title="Prints" description="Tire na sua resolução: é ela que muda onde a referência aparece na tela. No jogo, use Win+Shift+S para recortar. Depois clique em um quadro e cole com Ctrl+V.">
          <PhotoFields
            lineup={lineup}
            changes={photos}
            onChange={(kind, blob) =>
              setPhotos((p) => {
                if (p[kind]) URL.revokeObjectURL(p[kind].url);
                return { ...p, [kind]: blob && { blob, url: URL.createObjectURL(blob) } };
              })
            }
          />
        </Panel>

        <Panel title="Vídeo e observações">
          <div className="space-y-4">
            <div className="grid gap-4 sm:grid-cols-[1fr_9rem]">
              <Field label="Link do YouTube ou Instagram" error={show('link')}>
                {(id) => (
                  <Input
                    id={id}
                    value={form.link}
                    maxLength={500}
                    aria-invalid={!!show('link')}
                    placeholder="https://"
                    onChange={(e) => {
                      set('link', e.target.value);
                      const at = linkStart(e.target.value);
                      if (at) setStart(clock(at));
                    }}
                  />
                )}
              </Field>
              <Field label="Começa em" error={errors.start}>
                {(id) => <Input id={id} value={start} onChange={(e) => setStart(e.target.value)} placeholder="0:00" />}
              </Field>
            </div>
            <Field label="Observações">
              {(id) => <TextArea id={id} value={form.notes} maxLength={2000} onChange={(e) => set('notes', e.target.value)} />}
            </Field>
          </div>
        </Panel>

        {problem && <ErrorAlert>{problem}</ErrorAlert>}
        <div className="flex flex-wrap items-end gap-3">
          <ToggleField
            label="Situação"
            value={form.status}
            onChange={(v) => set('status', v as Lineup['status'])}
            options={options(STATUS)}
          />
          <span className="ml-auto flex gap-2">
            {inside ? (
              <Button type="button" variant="ghost" onClick={() => inside.onDone({})}>
                Cancelar
              </Button>
            ) : (
              <Button asChild variant="ghost">
                <a href={`#/granadas${lineup ? `/${lineup.id}` : ''}`}>Cancelar</a>
              </Button>
            )}
            <Button type="submit" disabled={busy}>
              {busy ? 'Salvando…' : 'Salvar granada'}
            </Button>
          </span>
        </div>
      </form>
      {inside && lineup && (
        <div className="mt-8 max-w-4xl border-t pt-4">
          <RemoveButton
            label="Excluir do acervo"
            what="do acervo e de todas as execuções"
            onConfirm={() =>
              send('DELETE', `${API}/${lineup.id}`).then(() => (reload(), inside.onDone({ deleted: lineup.id })), failed)
            }
          />
        </div>
      )}
    </>
  );
}

const SHORT_PHOTOS = PHOTO_KINDS.filter(([kind]) => kind !== 'result');

function ExecutionView({ run, lineups, reload }: { run: Execution; lineups: Map<number, Lineup>; reload: () => void }) {
  const [editing, setEditing] = useState<Lineup>();
  if (editing)
    return (
      <LineupForm
        lineup={editing}
        maps={[[run.map, mapName(run.map)]]}
        reload={reload}
        inside={{ onDone: () => setEditing(undefined) }}
      />
    );
  const numbers = new Map<number, string>(); // a mesma granada pode sair mais de uma vez
  run.steps.forEach((s, i) => numbers.set(s.lineup, [numbers.get(s.lineup), i + 1].filter(Boolean).join(', ')));
  const placed = [...numbers.keys()].flatMap((id) => lineups.get(id) ?? []).filter(hasPoint);
  return (
    <>
      <Back>Granadas</Back>
      <div className="mb-5 flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0 space-y-2">
          <h1 className="text-2xl font-semibold tracking-tight break-words">{run.name}</h1>
          <p className="flex items-center gap-2 text-sm">
            {mapName(run.map)}
            {run.side && <Badge variant="outline">{run.side}</Badge>}
          </p>
        </div>
        <Button asChild variant="outline">
          <a href={`#/granadas/execucao/${run.id}/editar`}>
            <Pencil /> Editar
          </a>
        </Button>
      </div>
      {run.notes && <p className="mb-5 max-w-prose text-sm break-words whitespace-pre-wrap">{run.notes}</p>}
      {placed.length > 0 && (
        <div className="mb-5 max-w-xl">
          <GrenadeMap map={run.map} lineups={placed} numbers={numbers} />
        </div>
      )}
      <ol className="space-y-5">
        {run.steps.map((s, i) => {
          const l = lineups.get(s.lineup);
          if (!l) return null;
          return (
            <li key={i} className="rounded-xl bg-card p-4 ring-1 ring-foreground/10">
              <div className="mb-3 flex flex-wrap items-start gap-x-6 gap-y-2">
                <div className="min-w-0 flex-1 basis-60">
                  <h2 className="text-lg font-semibold break-words">
                    {i + 1}.{' '}
                    <a href={`#/granadas/${l.id}`} className="underline-offset-4 hover:underline">
                      {NADE_LABEL[l.type]} {l.name}
                    </a>
                    {l.origin && <span className="font-normal text-muted-foreground"> de {l.origin}</span>}
                  </h2>
                  {s.note && <p className="break-words">{s.note}</p>}
                </div>
                <HowTo lineup={l} />
                <Button variant="ghost" size="icon" aria-label={`Editar granada: ${l.name}`} title="Editar granada" onClick={() => setEditing(l)}>
                  <Pencil />
                </Button>
              </div>
              <Photos lineup={l} kinds={SHORT_PHOTOS} />
            </li>
          );
        })}
      </ol>
      <div className="mt-6 flex flex-wrap items-center gap-2">
        <PracticeButton map={run.map} />
        <span className="ml-auto">
          <RemoveButton
            what="esta execução? As granadas continuam no acervo"
            onConfirm={() => send('DELETE', `${API}/executions/${run.id}`).then(() => (reload(), go('')), failed)}
          />
        </span>
      </div>
    </>
  );
}

function ExecutionForm({ run, data, maps, reload }: { run?: Execution; data: Collection; maps: Option[]; reload: () => void }) {
  const [form, setForm] = useState<Omit<Execution, 'id'>>(() => {
    if (run) return run;
    const saved = localStorage.getItem('cs-analyzer-granadas-mapa');
    const map = saved && saved !== 'all' ? saved : (data.lineups[0]?.map ?? 'de_mirage');
    return { map, side: '', name: '', notes: '', favorite: false, steps: [] };
  });
  const [tried, setTried] = useState(false);
  const [problem, setProblem] = useState('');
  const [editing, setEditing] = useState<{ lineup?: Lineup }>();
  const list = useRef<HTMLDivElement>(null);
  const opened = useRef(false);
  useEffect(() => {
    if (editing) opened.current = true;
    else if (opened.current) list.current?.scrollIntoView({ block: 'start' });
  }, [editing]);
  const change = (part: Partial<typeof form>) => setForm((f) => ({ ...f, ...part }));
  const steps = form.steps;
  const available = data.lineups.filter((l) => l.map === form.map && (!form.side || forSide(l, form.side)));
  const move = (i: number, by: number) => {
    const next = [...steps];
    [next[i], next[i + by]] = [next[i + by], next[i]];
    change({ steps: next });
  };
  const nameError = tried && !form.name.trim() ? 'Dê um nome à execução.' : '';
  const save = () => {
    setTried(true);
    if (!form.name.trim()) return;
    const sent = run
      ? send('PUT', `${API}/executions/${run.id}`, form).then(() => run.id)
      : send<{ id: number }>('POST', `${API}/executions`, form).then((r) => r.id);
    sent.then((id) => (reload(), go(`/execucao/${id}`)), (e: Error) => setProblem(e.message));
  };
  if (editing) {
    // O vídeo de uma execução costuma ser o mesmo para todas as granadas.
    const link = steps.map((s) => data.lineups.find((l) => l.id === s.lineup)?.link).findLast(Boolean) ?? '';
    return (
      <LineupForm
        lineup={editing.lineup}
        maps={[[form.map, mapName(form.map)]]}
        reload={reload}
        inside={{
          preset: { map: form.map, side: form.side, link },
          onDone: ({ saved, deleted }) => {
            if (saved && !editing.lineup) change({ steps: [...steps, { lineup: saved, note: '' }] });
            if (deleted) change({ steps: steps.filter((s) => s.lineup !== deleted) });
            setEditing(undefined);
          },
        }}
      />
    );
  }
  return (
    <>
      <Back to={run ? `/execucao/${run.id}` : ''}>{run ? run.name : 'Granadas'}</Back>
      <PageTitle title={run ? 'Editar execução' : 'Nova execução'}>Granadas que saem juntas, na ordem.</PageTitle>
      <form
        className="max-w-4xl space-y-5"
        onSubmit={(e) => {
          e.preventDefault();
          save();
        }}
      >
        <Panel title="Execução">
          <div className="space-y-4">
            <div className="flex flex-wrap gap-4">
              <SelectField label="Mapa" value={form.map} onChange={(map) => map !== form.map && change({ map, steps: [] })} options={maps} />
              <ToggleField
                label="Lado"
                value={form.side || 'all'}
                onChange={(v) => change({ side: v === 'all' ? '' : (v as 'CT' | 'T') })}
                options={SIDES}
              />
              <Field label="Nome" error={nameError} className="min-w-48 flex-1">
                {(id) => <Input id={id} value={form.name} maxLength={120} aria-invalid={!!nameError} onChange={(e) => change({ name: e.target.value })} placeholder="Execução A" />}
              </Field>
            </div>
            <Field label="Observações">
              {(id) => <TextArea id={id} value={form.notes} maxLength={2000} onChange={(e) => change({ notes: e.target.value })} />}
            </Field>
          </div>
        </Panel>
        <div ref={list} className="scroll-mt-20">
        <Panel
          title="Granadas"
          description="Na ordem em que saem. As novas também ficam no seu acervo."
          action={
            <Button type="button" size="sm" disabled={steps.length >= 20} onClick={() => setEditing({})}>
              <Plus /> Nova granada
            </Button>
          }
        >
          <ol className="space-y-2">
            {steps.map((s, i) => {
              const l = data.lineups.find((x) => x.id === s.lineup);
              if (!l) return null;
              return (
                <li key={i} className="flex flex-wrap items-center gap-2 rounded-lg bg-muted/50 p-3 text-sm">
                  <div className="min-w-0 flex-1 basis-56">
                    <p className="font-medium break-words">
                      {i + 1}. {NADE_LABEL[l.type]} {l.name}
                      {l.origin && ` de ${l.origin}`}
                    </p>
                    <p className="text-muted-foreground">{howToThrow(l)}</p>
                  </div>
                  <Input
                    className="w-full sm:w-56"
                    aria-label={`Quem joga e quando: ${l.name}`}
                    placeholder="Quem joga e quando"
                    maxLength={120}
                    value={s.note}
                    onChange={(e) => change({ steps: steps.map((x, k) => (k === i ? { ...x, note: e.target.value } : x)) })}
                  />
                  <span className="flex">
                    <Button type="button" variant="ghost" size="icon-sm" aria-label={`Editar granada: ${l.name}`} title="Editar granada" onClick={() => setEditing({ lineup: l })}>
                      <Pencil />
                    </Button>
                    <Button type="button" variant="ghost" size="icon-sm" aria-label="Subir" disabled={i === 0} onClick={() => move(i, -1)}>
                      <ArrowUp />
                    </Button>
                    <Button type="button" variant="ghost" size="icon-sm" aria-label="Descer" disabled={i === steps.length - 1} onClick={() => move(i, 1)}>
                      <ArrowDown />
                    </Button>
                    <Button type="button" variant="ghost" size="icon-sm" aria-label="Tirar da execução" title="Tirar da execução" onClick={() => change({ steps: steps.filter((_, k) => k !== i) })}>
                      <X />
                    </Button>
                  </span>
                </li>
              );
            })}
          </ol>
          {available.length ? (
            <div className="mt-4">
              <p className="mb-2 text-xs text-muted-foreground">Adicionar do acervo</p>
              <ul className="flex flex-wrap gap-2">
                {available.map((l) => (
                  <li key={l.id}>
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      disabled={steps.length >= 20}
                      onClick={() => change({ steps: [...steps, { lineup: l.id, note: '' }] })}
                    >
                      <Plus /> {NADE_LABEL[l.type]} {l.name}
                      {l.origin && ` de ${l.origin}`}
                    </Button>
                  </li>
                ))}
              </ul>
            </div>
          ) : (
            !steps.length && (
              <p className="text-sm text-muted-foreground">Você ainda não tem granadas deste mapa e lado. Crie a primeira aqui.</p>
            )
          )}
        </Panel>
        </div>
        {problem && <ErrorAlert>{problem}</ErrorAlert>}
        <div className="flex justify-end gap-2">
          <Button asChild variant="ghost">
            <a href={`#/granadas${run ? `/execucao/${run.id}` : ''}`}>Cancelar</a>
          </Button>
          <Button type="submit">Salvar execução</Button>
        </div>
      </form>
    </>
  );
}

export function Grenades({ path: [first, second, third] }: { path: (string | undefined)[] }) {
  const [n, setN] = useState(0);
  const { data, error } = useApi<Collection>(API, n);
  const reload = () => setN((v) => v + 1);
  const place = [first, second, third].join('/');
  useEffect(() => {
    scrollTo(0, 0);
  }, [place]);
  if (!data) return <Pending error={error} />;
  const maps = mapOptions([...data.lineups, ...data.executions].map((x) => x.map));
  if (first === 'nova') return <LineupForm maps={maps} reload={reload} />;
  if (first === 'execucao') {
    if (second === 'nova') return <ExecutionForm data={data} maps={maps} reload={reload} />;
    const run = data.executions.find((r) => r.id === Number(second));
    if (run && third === 'editar') return <ExecutionForm key={run.id} run={run} data={data} maps={maps} reload={reload} />;
    if (run) return <ExecutionView run={run} lineups={new Map(data.lineups.map((l) => [l.id, l]))} reload={reload} />;
  } else if (first) {
    const lineup = data.lineups.find((l) => l.id === Number(first));
    if (lineup && second === 'editar') return <LineupForm key={lineup.id} lineup={lineup} maps={maps} reload={reload} />;
    if (lineup) return <Detail key={lineup.id} lineup={lineup} runs={data.executions} reload={reload} />;
  } else {
    return <List data={data} reload={reload} />;
  }
  return (
    <>
      <Back>Granadas</Back>
      <p>Isto não está mais no seu acervo.</p>
    </>
  );
}
