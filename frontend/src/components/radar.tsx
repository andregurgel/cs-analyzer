import { useState } from 'react';
import type { Point } from '@/lib/api';
import { clock, mapName, plural, weapon } from '@/lib/format';
import { cn } from '@/lib/utils';

export function Legend() {
  return (
    <ul className="flex gap-4 text-sm">
      <li className="flex items-center gap-1.5">
        <span className="size-2.5 rounded-full bg-kill" /> Kill
      </li>
      <li className="flex items-center gap-1.5">
        <svg viewBox="-8 -8 16 16" className="size-3 stroke-death stroke-4" aria-hidden="true">
          <path d="M-6-6 6 6M6-6-6 6" />
        </svg>
        Morte
      </li>
    </ul>
  );
}

export function Radar(props: { map: string; level: 'upper' | 'lower'; points: Point[] }) {
  const { map, level } = props;
  const [active, setActive] = useState<Point | null>(null);
  const points = props.points.filter((p) => p.level === level);
  const kills = points.filter((p) => p.type === 'kill').length;
  return (
    <figure className="space-y-2">
      {/* O radar é sempre escuro; `dark` faz as marcas usarem as cores desse fundo. */}
      <div className="dark relative rounded-lg bg-neutral-950">
        <img
          src={`/api/radar/${map}/${level}`}
          alt={`Radar de ${mapName(map)}`}
          className="aspect-square w-full"
        />
        <svg viewBox="0 0 1000 1000" className="absolute inset-0 size-full" aria-hidden="true">
          {points.map((p, i) => (
            <g
              key={i}
              transform={`translate(${p.x * 1000} ${p.y * 1000})`}
              onMouseEnter={() => setActive(p)}
              onMouseLeave={() => setActive(null)}
              className={cn('transition-opacity', active && active !== p && 'opacity-40')}
            >
              <circle r="16" fill="transparent" />
              {p.type === 'kill' ? (
                <circle r="8" className="fill-kill stroke-neutral-950 stroke-2" />
              ) : (
                <path d="M-7-7 7 7M7-7-7 7" className="stroke-death stroke-4" strokeLinecap="round" />
              )}
            </g>
          ))}
        </svg>
        {active && (
          <div
            className="pointer-events-none absolute z-10 w-max max-w-60 rounded-lg border bg-popover px-3 py-2 text-xs text-popover-foreground shadow-lg"
            style={{
              left: `${active.x * 100}%`,
              top: `${active.y * 100}%`,
              transform: `translate(${active.x > 0.5 ? 'calc(-100% - 14px)' : '14px'}, -50%)`,
            }}
          >
            <p className="font-medium">
              {active.type === 'kill' ? 'Kill em' : 'Morte para'} {active.other}
            </p>
            <p className="text-muted-foreground">
              {weapon(active.weapon)}, de {active.side}, rodada {active.round} aos {clock(active.seconds)}
            </p>
            {active.opening && <p>Abertura da rodada</p>}
            {active.type === 'death' && <p>{active.traded ? 'Trocada' : 'Não trocada'}</p>}
          </div>
        )}
      </div>
      <figcaption className="text-center text-sm text-muted-foreground tabular-nums">
        {level === 'lower' && 'Nível inferior: '}
        {plural(kills, 'kill', 'kills')} e {plural(points.length - kills, 'morte', 'mortes')}
      </figcaption>
    </figure>
  );
}
