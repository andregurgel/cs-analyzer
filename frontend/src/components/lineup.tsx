import { Check, Copy, Star } from 'lucide-react';
import { useState } from 'react';
import { toast } from 'sonner';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { MapThumb } from '@/components/common';
import { send, type Lineup, type PhotoKind } from '@/lib/api';
import { howToThrow, NADE_LABEL, STATUS } from '@/lib/grenades';
import { cn } from '@/lib/utils';

export const photoUrl = (l: Lineup, kind: PhotoKind) => `/api/grenades/${l.id}/photos/${kind}?v=${l.photos[kind]}`;

const PHOTO: Record<PhotoKind, string> = { stand: 'Onde ficar', aim: 'Onde mirar', result: 'Resultado' };
export const PHOTO_KINDS = Object.entries(PHOTO) as [PhotoKind, string][];

/** Mouse com os botões que devem ser pressionados pintados. */
function MouseIcon({ button, className }: { button: Lineup['button']; className?: string }) {
  const on = (side: string) => (button === side || button === 'both' ? 'fill-kill' : 'fill-transparent');
  return (
    <svg viewBox="0 0 24 32" className={cn('shrink-0 stroke-current', className)} strokeWidth="1.5" aria-hidden="true">
      <path d="M12 1.5A10.5 10.5 0 0 0 1.5 12v2H12Z" className={on('left')} />
      <path d="M12 1.5A10.5 10.5 0 0 1 22.5 12v2H12Z" className={on('right')} />
      <path d="M1.5 14v6a10.5 10.5 0 0 0 21 0v-6Z" fill="none" />
    </svg>
  );
}

export function HowTo({ lineup, large }: { lineup: Lineup; large?: boolean }) {
  return (
    <div className={cn('flex items-center', large ? 'gap-3' : 'gap-2')}>
      <MouseIcon button={lineup.button} className={large ? 'h-10' : 'h-6'} />
      <div className="min-w-0">
        <p className={cn(large ? 'text-lg font-semibold' : 'text-sm')}>{howToThrow(lineup)}</p>
        {lineup.detail && (
          <p className={cn('text-muted-foreground', large ? 'text-base' : 'text-xs')}>{lineup.detail}</p>
        )}
      </div>
    </div>
  );
}

export function Tags({ lineup: l }: { lineup: Lineup }) {
  return (
    <span className="flex flex-wrap gap-1">
      <Badge variant="secondary">{NADE_LABEL[l.type]}</Badge>
      {l.side && <Badge variant="outline">{l.side}</Badge>}
      {l.status !== 'ready' && (
        <Badge variant={l.status === 'broken' ? 'destructive' : 'outline'}>{STATUS[l.status]}</Badge>
      )}
    </span>
  );
}

export function FavoriteButton({ lineup: l, onChange }: { lineup: Lineup; onChange: () => void }) {
  return (
    <Button
      variant="ghost"
      size="icon"
      aria-pressed={l.favorite}
      aria-label={l.favorite ? 'Tirar das favoritas' : 'Marcar como favorita'}
      onClick={() =>
        send('PATCH', `/api/grenades/${l.id}`, { favorite: !l.favorite }).then(onChange, (e: Error) =>
          toast.error(e.message),
        )
      }
    >
      <Star className={cn(l.favorite && 'fill-warn text-warn')} />
    </Button>
  );
}

export function LineupCard({ lineup: l, onChange }: { lineup: Lineup; onChange: () => void }) {
  const cover = l.photos.aim ? 'aim' : l.photos.stand ? 'stand' : null;
  return (
    <li className="relative flex flex-col overflow-hidden rounded-xl bg-card text-sm ring-1 ring-foreground/10 transition-shadow focus-within:ring-2 focus-within:ring-ring hover:ring-foreground/30">
      {cover ? (
        <img src={photoUrl(l, cover)} alt="" loading="lazy" className="aspect-video w-full bg-neutral-950 object-cover" />
      ) : (
        <MapThumb map={l.map} className="aspect-video w-full rounded-none opacity-60" />
      )}
      <div className="flex flex-1 flex-col gap-2 p-3">
        <div className="flex items-start gap-1">
          <a href={`#/granadas/${l.id}`} className="min-w-0 flex-1 outline-none after:absolute after:inset-0">
            <span className="block text-base leading-snug font-semibold break-words">{l.name}</span>
            {l.origin && <span className="block text-muted-foreground break-words">de {l.origin}</span>}
          </a>
          <span className="relative z-10 -mt-1 -mr-1">
            <FavoriteButton lineup={l} onChange={onChange} />
          </span>
        </div>
        <HowTo lineup={l} />
        <span className="mt-auto">
          <Tags lineup={l} />
        </span>
      </div>
    </li>
  );
}

export function Photos({ lineup: l, kinds = PHOTO_KINDS }: { lineup: Lineup; kinds?: typeof PHOTO_KINDS }) {
  const found = kinds.filter(([kind]) => l.photos[kind]);
  if (!found.length) return null;
  return (
    <div className={cn('grid gap-3', found.length > 1 && 'md:grid-cols-2')}>
      {found.map(([kind, label]) => (
        <figure key={kind} className="space-y-1.5">
          <a href={photoUrl(l, kind)} target="_blank" rel="noreferrer" aria-label={`${label}: abrir em tamanho real`}>
            <img src={photoUrl(l, kind)} alt={`${label}: ${l.name}`} className="w-full rounded-lg bg-neutral-950" />
          </a>
          <figcaption className="text-sm text-muted-foreground">{label}</figcaption>
        </figure>
      ))}
    </div>
  );
}

export function CopyButton({ text, label }: { text: string; label: string }) {
  const [copied, setCopied] = useState(false);
  const Icon = copied ? Check : Copy;
  const copy = () =>
    navigator.clipboard.writeText(text).then(
      () => {
        setCopied(true);
        setTimeout(() => setCopied(false), 2000);
      },
      () => toast.error('Não foi possível copiar'),
    );
  return (
    <Button variant="outline" onClick={copy}>
      <Icon /> {copied ? 'Copiado' : label}
    </Button>
  );
}
