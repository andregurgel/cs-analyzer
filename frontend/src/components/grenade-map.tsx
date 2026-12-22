import { useRef, useState, type KeyboardEvent, type MouseEvent, type ReactNode } from 'react';
import { ToggleField, type Option } from '@/components/common';
import { Button } from '@/components/ui/button';
import { Skeleton } from '@/components/ui/skeleton';
import { useApi, type Lineup, type LineupBody, type Mark, type RadarScale } from '@/lib/api';
import { commandPosition, fromPoint, NADE_LABEL, toPoint } from '@/lib/grenades';
import { cn } from '@/lib/utils';

type Level = Mark['level'];
const LEVELS: Option[] = [['upper', 'Superior'], ['lower', 'Inferior']];
const START = '#6cb2ff';
const COLOR: Record<Lineup['type'], string> = {
  smoke: '#e5e5e5', flashbang: '#fde047', he: '#ff6b5e', molotov: '#ff8a1f', decoy: '#a3a3a3',
}; // prettier-ignore

export const hasPoint = (l: Lineup) => !!(l.start || l.from_mark || l.to_mark || l.path);

/** Converte entre o jogo e o desenho, que tem 1000 de lado. */
const project = (scale: RadarScale) => ({
  px: (x: number) => ((x - scale.pos_x) / scale.scale / 1024) * 1000,
  py: (y: number) => ((scale.pos_y - y) / scale.scale / 1024) * 1000,
  mark: (px: number, py: number, level: Level): Mark => ({
    x: Math.round((px / 1000) * 1024 * scale.scale + scale.pos_x),
    y: Math.round(scale.pos_y - (py / 1000) * 1024 * scale.scale),
    level,
  }),
});

function Legend({ children }: { children?: ReactNode }) {
  return (
    <p className="flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-muted-foreground">
      <span className="flex items-center gap-1.5">
        <span className="size-3 rounded-full ring-1 ring-foreground/30" style={{ background: START }} /> Sai daqui
      </span>
      <span className="flex items-center gap-1.5">
        <span className="size-3.5 rounded-full border-2 border-foreground/70" /> Cai aqui
      </span>
      {children}
    </p>
  );
}

const Unavailable = () => <p className="text-sm text-muted-foreground">Não há radar deste mapa para marcar os pontos.</p>;

/** Granadas sobre o radar. Com `onPick`, cada uma pode ser escolhida. */
export function GrenadeMap(props: {
  map: string;
  lineups: Lineup[];
  active?: number | null;
  onPick?: (id: number | null) => void;
  numbers?: Map<number, string>;
}) {
  const { map, lineups, active, onPick, numbers } = props;
  const { data: scale, error } = useApi<RadarScale | null>(`/api/maps/${map}`);
  const [hover, setHover] = useState<number | null>(null);
  const [chosen, setChosen] = useState<Level>();
  if (scale === null || error) return <Unavailable />;
  if (!scale) return <Skeleton className="aspect-square w-full rounded-lg" />;
  const { px, py } = project(scale);
  const items = lineups.map((l) => ({ l, from: fromPoint(l, scale), to: toPoint(l, scale) }));
  const levels = items.flatMap((i) => [i.from?.level, i.to?.level]);
  const level = chosen ?? (levels.includes('upper') || !levels.includes('lower') ? 'upper' : 'lower');
  const focus = hover ?? active ?? null;
  const faint = (m: Mark) => (m.level === level ? 1 : 0.35);
  return (
    <div className="space-y-2">
      <svg
        viewBox="0 0 1000 1000"
        role="img"
        aria-label="Mapa com de onde as granadas saem e onde caem"
        className="aspect-square w-full rounded-lg bg-neutral-950"
        onClick={() => onPick?.(null)}
      >
        <image href={`/api/radar/${map}/${level}`} width="1000" height="1000" opacity="0.8" />
        {/* A escolhida por último, para ficar por cima. */}
        {[...items]
          .sort((a, b) => Number(a.l.id === focus) - Number(b.l.id === focus))
          .map(({ l, from, to }) => {
            const line =
              l.path && !l.to_mark
                ? l.path.map(([x, y]) => `${px(x)},${py(y)}`).join(' ')
                : from && to
                  ? `${px(from.x)},${py(from.y)} ${px(to.x)},${py(to.y)}`
                  : '';
            const on = focus === l.id;
            const label = numbers?.get(l.id);
            return (
              <g
                key={l.id}
                opacity={focus !== null && !on ? 0.25 : 1}
                className={cn(onPick && 'cursor-pointer')}
                onMouseEnter={() => onPick && setHover(l.id)}
                onMouseLeave={() => setHover(null)}
                onClick={(e) => {
                  if (!onPick) return;
                  e.stopPropagation();
                  onPick(active === l.id ? null : l.id);
                }}
              >
                <title>{`${NADE_LABEL[l.type]} ${l.name}${l.origin ? ` de ${l.origin}` : ''}`}</title>
                {line && (
                  <>
                    <polyline points={line} fill="none" stroke="transparent" strokeWidth="26" />
                    <polyline points={line} fill="none" stroke={COLOR[l.type]} strokeWidth={on ? 6 : 4} strokeDasharray="14 8" />
                  </>
                )}
                {to && (
                  <g opacity={faint(to)}>
                    <circle cx={px(to.x)} cy={py(to.y)} r="26" fill={COLOR[l.type]} fillOpacity="0.45" stroke={COLOR[l.type]} strokeWidth="4" />
                    {label && (
                      <text x={px(to.x)} y={py(to.y) + 10} textAnchor="middle" fontSize="28" fontWeight="700" fill="#fff" stroke="#000" strokeWidth="6" paintOrder="stroke">
                        {label}
                      </text>
                    )}
                  </g>
                )}
                {from && (
                  <circle cx={px(from.x)} cy={py(from.y)} r="14" fill={START} stroke="#fff" strokeWidth="4" opacity={faint(from)} />
                )}
              </g>
            );
          })}
      </svg>
      <Legend />
      {scale.lower !== null && (
        <ToggleField label="Andar" value={level} onChange={(v) => setChosen(v as Level)} options={LEVELS} />
      )}
    </div>
  );
}

type Which = 'from' | 'to';
type Marks = Partial<Pick<LineupBody, 'from_mark' | 'to_mark'>>;

/** Marca no radar de onde a granada sai e onde cai: clique para pôr, arraste ou use as setas para ajustar. */
export function MapPicker(props: {
  map: string;
  scale?: RadarScale | null;
  value: LineupBody & { path: Lineup['path'] };
  onChange: (marks: Marks) => void;
}) {
  const { map, scale, value, onChange } = props;
  const svg = useRef<SVGSVGElement>(null);
  const exact = !!commandPosition(value.command); // o getpos já diz de onde sai
  const [wanted, setWanted] = useState<Which>(exact || value.from_mark ? 'to' : 'from');
  const [dragging, setDragging] = useState<Which | null>(null);
  const [chosen, setChosen] = useState<Level>();
  if (scale === null) return <Unavailable />;
  if (!scale) return <Skeleton className="aspect-square w-full max-w-2xl rounded-lg" />;

  const next: Which = exact ? 'to' : wanted;
  const { px, py, mark } = project(scale);
  const points = { from: fromPoint(value, scale), to: toPoint(value, scale) };
  const level = chosen ?? points.from?.level ?? points.to?.level ?? 'upper';
  const set = (which: Which, m: Mark | null) => onChange(which === 'from' ? { from_mark: m } : { to_mark: m });
  const at = (e: MouseEvent, on: Level) => {
    const p = new DOMPoint(e.clientX, e.clientY).matrixTransform(svg.current!.getScreenCTM()!.inverse());
    const inside = (v: number) => Math.max(0, Math.min(1000, v));
    return mark(inside(p.x), inside(p.y), on);
  };
  const place = (e: MouseEvent) => {
    set(next, at(e, level));
    if (next === 'from') setWanted('to');
  };
  const nudge = (which: Which, m: Mark) => (e: KeyboardEvent) => {
    const step = e.shiftKey ? 100 : 20;
    const by = { ArrowLeft: [-step, 0], ArrowRight: [step, 0], ArrowUp: [0, step], ArrowDown: [0, -step] }[e.key];
    if (!by) return;
    e.preventDefault();
    set(which, { ...m, x: m.x + by[0], y: m.y + by[1] });
  };
  const line =
    value.path && !value.to_mark
      ? value.path.map(([x, y]) => `${px(x)},${py(y)}`).join(' ')
      : points.from && points.to
        ? `${px(points.from.x)},${py(points.from.y)} ${px(points.to.x)},${py(points.to.y)}`
        : '';
  const color = COLOR[value.type];

  const point = (which: Which) => {
    const m = points[which];
    if (!m) return null;
    const fixed = which === 'from' && exact;
    return (
      <g
        transform={`translate(${px(m.x)} ${py(m.y)})`}
        opacity={m.level === level ? 1 : 0.35}
        tabIndex={fixed ? undefined : 0}
        role={fixed ? undefined : 'button'}
        aria-label={fixed ? undefined : `${which === 'from' ? 'De onde sai' : 'Onde cai'}: use as setas para mover`}
        className={cn('outline-none [&:focus-visible>.halo]:opacity-100', fixed ? 'pointer-events-none' : 'cursor-grab touch-none active:cursor-grabbing')}
        onKeyDown={fixed ? undefined : nudge(which, m)}
        onClick={(e) => e.stopPropagation()} // não é um clique no mapa
        onPointerDown={(e) => {
          if (e.button !== 0) return;
          e.currentTarget.setPointerCapture(e.pointerId);
          setDragging(which);
        }}
        onPointerMove={(e) => dragging === which && set(which, at(e, m.level))}
        onPointerUp={() => setDragging(null)}
        onPointerCancel={() => setDragging(null)}
      >
        <circle className="halo opacity-0" r="42" fill="none" stroke="#fff" strokeWidth="4" />
        <circle r="36" fill="transparent" />
        {which === 'from' ? (
          <circle r="15" fill={START} stroke="#fff" strokeWidth="4" />
        ) : (
          <circle r="26" fill={color} fillOpacity="0.45" stroke={color} strokeWidth="4" />
        )}
      </g>
    );
  };

  return (
    <div className="max-w-2xl space-y-3">
      <div className="flex flex-wrap items-end gap-4">
        {!exact && (
          <ToggleField
            label="Marcar agora"
            value={next}
            onChange={(v) => setWanted(v as Which)}
            options={[['from', 'De onde sai'], ['to', 'Onde cai']]}
          />
        )}
        {scale.lower !== null && (
          <ToggleField label="Andar" value={level} onChange={(v) => setChosen(v as Level)} options={LEVELS} />
        )}
      </div>
      <svg
        ref={svg}
        viewBox="0 0 1000 1000"
        className="aspect-square w-full cursor-crosshair touch-manipulation rounded-lg bg-neutral-950 select-none"
        onClick={place}
        aria-label={`Mapa para marcar ${next === 'from' ? 'de onde a granada sai' : 'onde a granada cai'}`}
      >
        <image href={`/api/radar/${map}/${level}`} width="1000" height="1000" opacity="0.85" />
        {line && (
          <polyline points={line} fill="none" stroke={color} strokeWidth="4" strokeDasharray="14 8" className="pointer-events-none" />
        )}
        {point('to')}
        {point('from')}
      </svg>
      <Legend>
        {(value.from_mark || value.to_mark) && (
          <Button
            type="button"
            variant="ghost"
            size="sm"
            onClick={() => {
              onChange({ from_mark: null, to_mark: null });
              setWanted('from');
            }}
          >
            Limpar marcas
          </Button>
        )}
      </Legend>
      {exact && (
        <p className="text-sm text-muted-foreground">
          De onde sai vem do getpos, que é exato. Para marcar à mão, apague a posição mais abaixo.
        </p>
      )}
    </div>
  );
}
