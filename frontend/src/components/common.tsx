import { CircleAlert, Info } from 'lucide-react';
import { useId, useState, type ReactNode } from 'react';
import { Alert, AlertDescription } from '@/components/ui/alert';
import { Card, CardAction, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from '@/components/ui/select';
import { Skeleton } from '@/components/ui/skeleton';
import { ToggleGroup, ToggleGroupItem } from '@/components/ui/toggle-group';
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip';
import type { Result } from '@/lib/api';
import { integer, mapName, RESULT, signed } from '@/lib/format';
import { cn } from '@/lib/utils';

export function PageTitle({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="mb-6 space-y-1">
      <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
      {children && <p className="text-sm text-muted-foreground">{children}</p>}
    </div>
  );
}

export function Panel(props: {
  title: string;
  description?: string;
  action?: ReactNode;
  className?: string;
  children: ReactNode;
}) {
  return (
    <Card className={props.className}>
      <CardHeader>
        <CardTitle>
          <h2>{props.title}</h2>
        </CardTitle>
        {props.description && <CardDescription>{props.description}</CardDescription>}
        {props.action && <CardAction>{props.action}</CardAction>}
      </CardHeader>
      <CardContent>{props.children}</CardContent>
    </Card>
  );
}

/** Carregando ou erro, enquanto a tela não tem dados. */
export function Pending({ error }: { error?: string }) {
  if (error) return <ErrorAlert>{error}</ErrorAlert>;
  return (
    <div className="space-y-4" role="status" aria-label="Carregando">
      <Skeleton className="h-8 w-48" />
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        {[0, 1, 2, 3].map((i) => (
          <Skeleton key={i} className="h-24 rounded-xl" />
        ))}
      </div>
      <Skeleton className="h-80 rounded-xl" />
    </div>
  );
}

export function ErrorAlert({ children }: { children: ReactNode }) {
  return (
    <Alert variant="destructive">
      <CircleAlert />
      <AlertDescription>{children}</AlertDescription>
    </Alert>
  );
}

export function Stat(props: { label: string; value: ReactNode; detail?: ReactNode; help?: string }) {
  return (
    <Card size="sm">
      <CardContent className="space-y-1">
        <div className="flex items-center gap-1 text-muted-foreground">
          {props.label}
          {props.help && <Help label={props.label}>{props.help}</Help>}
        </div>
        <div className="text-2xl font-semibold tracking-tight tabular-nums">{props.value}</div>
        <div className="min-h-4 text-xs text-muted-foreground">{props.detail}</div>
      </CardContent>
    </Card>
  );
}

export function Help({ label, children }: { label: string; children: ReactNode }) {
  const [open, setOpen] = useState(false);
  return (
    <Tooltip open={open} onOpenChange={setOpen}>
      <TooltipTrigger asChild>
        <button
          type="button"
          className="rounded-full p-0.5 text-muted-foreground outline-none hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring"
          aria-label={`O que é ${label}`}
          onClick={(e) => {
            e.preventDefault(); // no toque não há hover: o clique abre
            setOpen(true);
          }}
        >
          <Info className="size-3.5" />
        </button>
      </TooltipTrigger>
      <TooltipContent className="max-w-64">{children}</TooltipContent>
    </Tooltip>
  );
}

export type Option = [value: string, label: string];

export function SelectField(props: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  options: Option[];
}) {
  const id = useId();
  return (
    <div className="grid gap-1.5">
      <label htmlFor={id} className="text-xs text-muted-foreground">
        {props.label}
      </label>
      <Select value={props.value} onValueChange={props.onChange}>
        <SelectTrigger id={id} className="min-w-32">
          <SelectValue />
        </SelectTrigger>
        <SelectContent position="popper" align="start">
          {props.options.map(([value, label]) => (
            <SelectItem key={value} value={value}>
              {label}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
    </div>
  );
}

export function ToggleField(props: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  options: Option[];
}) {
  const id = useId();
  return (
    <div className="grid gap-1.5">
      <span id={id} className="text-xs text-muted-foreground">
        {props.label}
      </span>
      <ToggleGroup
        type="single"
        variant="outline"
        spacing={0}
        aria-labelledby={id}
        value={props.value}
        onValueChange={(v) => v && props.onChange(v)}
      >
        {props.options.map(([value, label]) => (
          <ToggleGroupItem key={value} value={value} className="px-2! sm:px-3!">
            {label}
          </ToggleGroupItem>
        ))}
      </ToggleGroup>
    </div>
  );
}

export const SIDES: Option[] = [
  ['all', 'Ambos'],
  ['CT', 'CT'],
  ['T', 'T'],
];

export function MapThumb({ map, className }: { map: string; className?: string }) {
  return (
    <span className={cn('block shrink-0 overflow-hidden rounded-md bg-neutral-950', className)}>
      <img
        src={`/api/radar/${map}/upper`}
        alt=""
        loading="lazy"
        className="size-full object-cover"
        onError={(e) => (e.currentTarget.hidden = true)}
      />
    </span>
  );
}

export function ResultLabel({ result }: { result: Result }) {
  return (
    <span
      className={cn('font-medium', result === 'win' && 'text-win', result === 'loss' && 'text-loss')}
    >
      {RESULT[result]}
    </span>
  );
}

// Faixas de cor do Premier no próprio jogo.
const TIERS: [number, string][] = [
  [30000, '#e4ae39'],
  [25000, '#eb4b4b'],
  [20000, '#d32ce6'],
  [15000, '#8847ff'],
  [10000, '#4b69ff'],
  [5000, '#5e98d9'],
  [0, '#b0c3d9'],
];

export function Rating({ value, change }: { value: number | null; change?: number | null }) {
  if (value === null) return <span className="text-muted-foreground">–</span>;
  const color = TIERS.find(([min]) => value >= min)![1];
  return (
    <span className="inline-flex items-center gap-2 whitespace-nowrap tabular-nums">
      <span aria-hidden="true" className="h-[1em] w-1 -skew-x-12 rounded-xs" style={{ background: color }} />
      <span className="font-semibold">{integer(value)}</span>
      {change ? <Delta value={change} /> : null}
    </span>
  );
}

export function Delta({ value }: { value: number }) {
  return (
    <span className={cn('text-xs font-medium', value > 0 ? 'text-win' : 'text-loss')}>
      {signed(value)}
    </span>
  );
}

export const mapOption = (map: string): Option => [map, mapName(map)];
