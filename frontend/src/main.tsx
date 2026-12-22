import { Crosshair, Moon, RefreshCw, Settings as Gear, Sun } from 'lucide-react';
import { ThemeProvider, useTheme } from 'next-themes';
import { lazy, StrictMode, Suspense, useEffect, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { toast } from 'sonner';
import { CopyDiagnostics } from '@/components/diagnostics';
import { ErrorAlert, Pending } from '@/components/common';
import { Button } from '@/components/ui/button';
import { Toaster } from '@/components/ui/sonner';
import { TooltipProvider } from '@/components/ui/tooltip';
import { get, post, send, type Status } from '@/lib/api';
import { plural } from '@/lib/format';
import { cn } from '@/lib/utils';
import { Grenades } from '@/pages/grenades';
import { Maps } from '@/pages/maps';
import { MatchPage } from '@/pages/match';
import { Matches } from '@/pages/matches';
import { News, UpdateBanner, useUpdates } from '@/pages/news';
import { Settings } from '@/pages/settings';
import './styles.css';

const Evolution = lazy(() => import('@/pages/evolution')); // traz a biblioteca de gráficos

function useRoute() {
  const [hash, setHash] = useState(location.hash);
  useEffect(() => {
    let page = location.hash.split('/')[1];
    const update = () => {
      setHash(location.hash);
      const next = location.hash.split('/')[1];
      if (next !== page) scrollTo(0, 0); // trocar de mapa mantém a posição
      page = next;
    };
    addEventListener('hashchange', update);
    return () => removeEventListener('hashchange', update);
  }, []);
  return hash.replace(/^#\/?/, '').split('/');
}

const PAGES = [
  ['', 'Partidas'],
  ['evolucao', 'Evolução'],
  ['mapas', 'Mapas'],
  ['granadas', 'Granadas'],
  ['novidades', 'Novidades'],
];

function ThemeButton() {
  const { resolvedTheme, setTheme } = useTheme();
  const dark = resolvedTheme === 'dark';
  return (
    <Button
      variant="ghost"
      size="icon"
      aria-label={dark ? 'Usar tema claro' : 'Usar tema escuro'}
      onClick={() => setTheme(dark ? 'light' : 'dark')}
    >
      {dark ? <Sun /> : <Moon />}
    </Button>
  );
}

function App() {
  const [page, id, round, tick] = useRoute();
  const [status, setStatus] = useState<Status>();
  const [problem, setProblem] = useState('');
  const { unseen, ...updates } = useUpdates();
  const wasSyncing = useRef(false);
  const syncing = !!status?.sync.running;
  const busy = syncing || !!status?.pending;

  const refresh = () =>
    get<Status>('/api/status').then(
      (s) => {
        setStatus(s);
        setProblem('');
        if (wasSyncing.current && !s.sync.running && !s.sync.error) {
          toast.success('Sincronização concluída', { description: s.sync.message });
        }
        wasSyncing.current = s.sync.running;
      },
      (e: Error) => setProblem(e.message),
    );
  useEffect(() => {
    refresh();
    const timer = setInterval(refresh, busy ? 1500 : 15000);
    return () => clearInterval(timer);
  }, [busy]);

  // Ao abrir: o servidor decide se é hora e recusa se o CS2 estiver aberto.
  useEffect(() => {
    send<{ started: boolean }>('POST', '/api/sync/auto').then(
      ({ started }) => {
        if (started) {
          wasSyncing.current = true;
          refresh();
        }
      },
      () => {}, // sem servidor, a consulta de status já avisa
    );
  }, []);

  const act = (path: string) => post(path).then(refresh, (e: Error) => setProblem(e.message));
  const sync = () => {
    wasSyncing.current = true;
    act('/api/sync');
  };

  const version = status?.done ?? 0; // as telas recarregam quando uma análise termina
  const error = problem || status?.sync.error;
  const progress = syncing
    ? status.sync.message
    : status?.pending
      ? `Analisando ${plural(status.pending, 'demo', 'demos')}…`
      : '';

  return (
    <>
      <header className="sticky top-0 z-40 border-b bg-background/90 backdrop-blur">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-6 gap-y-2 px-4 py-2.5 sm:px-6">
          <a href="#/" className="flex items-center gap-2 font-semibold tracking-tight">
            <Crosshair className="size-5 text-kill" aria-hidden="true" />
            CS Analyzer
          </a>
          <nav aria-label="Principal" className="order-last flex w-full gap-1 overflow-x-auto md:order-none md:w-auto">
            {PAGES.map(([path, label]) => {
              const current = page === path || (path === '' && page === 'partida');
              return (
                <Button
                  key={path}
                  asChild
                  variant="ghost"
                  size="sm"
                  className={cn(current ? 'bg-muted' : 'text-muted-foreground')}
                >
                  <a href={`#/${path}`} aria-current={current ? 'page' : undefined}>
                    {label}
                    {path === 'novidades' && unseen && (
                      <span className="size-1.5 rounded-full bg-kill" role="img" aria-label="há novidades" />
                    )}
                  </a>
                </Button>
              );
            })}
          </nav>
          <div className="ml-auto flex items-center gap-2">
            <span className="hidden text-sm text-muted-foreground tabular-nums lg:inline" role="status">
              {progress || status?.name}
            </span>
            <Button asChild variant="ghost" size="icon" className={cn(page === 'config' && 'bg-muted')}>
              <a href="#/config" aria-label="Configurações" aria-current={page === 'config' ? 'page' : undefined}>
                <Gear />
              </a>
            </Button>
            <ThemeButton />
            <Button onClick={sync} disabled={syncing}>
              <RefreshCw className={cn(syncing && 'animate-spin')} />
              {syncing ? 'Sincronizando…' : 'Sincronizar'}
            </Button>
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-6xl px-4 py-8 sm:px-6">
        <UpdateBanner data={updates.data} />
        {error && (
          <div className="mb-6">
            <ErrorAlert>
              <div className="space-y-3">
                <p>{error}</p>
                {!problem && !error.includes('CS2 está aberto') && <CopyDiagnostics />}
              </div>
            </ErrorAlert>
          </div>
        )}
        {!!status?.errors.length && (
          <div className="mb-6">
            <ErrorAlert>
              <p>{plural(status.errors.length, 'demo não pôde', 'demos não puderam')} ser lida(s):</p>
              <ul className="my-2 list-disc pl-4 break-all">
                {status.errors.map((e) => (
                  <li key={e.id}>
                    {e.path}: {e.error}
                  </li>
                ))}
              </ul>
              <Button variant="outline" size="sm" onClick={() => act('/api/import')}>
                Tentar de novo
              </Button>
            </ErrorAlert>
          </div>
        )}
        {page === 'partida' && id ? (
          <MatchPage
            key={`${id}/${round}/${tick}`}
            id={id}
            round={Number(round) || null}
            tick={Number(tick) || null}
            version={version}
          />
        ) : page === 'evolucao' ? (
          <Suspense fallback={<Pending />}>
            <Evolution version={version} />
          </Suspense>
        ) : page === 'mapas' ? (
          <Maps version={version} picked={id} />
        ) : page === 'granadas' ? (
          <Grenades path={[id, round, tick]} />
        ) : page === 'novidades' ? (
          <News {...updates} />
        ) : page === 'config' ? (
          <Settings />
        ) : (
          <Matches version={version} status={status} />
        )}
      </main>
      <Toaster />
    </>
  );
}

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <ThemeProvider attribute="class" disableTransitionOnChange>
      <TooltipProvider>
        <App />
      </TooltipProvider>
    </ThemeProvider>
  </StrictMode>,
);
