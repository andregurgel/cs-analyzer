import { Download, RefreshCw } from 'lucide-react';
import { useEffect, useState } from 'react';
import { ErrorAlert, PageTitle, Pending } from '@/components/common';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { get, type Updates } from '@/lib/api';
import { isoDate } from '@/lib/format';
import { cn } from '@/lib/utils';

const SEEN = 'cs-analyzer-versao-vista';

/** Consulta as versões ao abrir e de tempos em tempos; o servidor evita repetir pedidos ao GitHub. */
export function useUpdates() {
  const [data, setData] = useState<Updates>();
  const [seen, setSeen] = useState(() => localStorage.getItem(SEEN));
  const load = (force = false) =>
    get<Updates>(`/api/updates${force ? '?force=true' : ''}`).then(setData, () => {});
  useEffect(() => {
    load();
    const timer = setInterval(load, 3600_000);
    return () => clearInterval(timer);
  }, []);
  const markSeen = () => {
    if (!data || seen === data.current) return;
    localStorage.setItem(SEEN, data.current);
    setSeen(data.current);
  };
  return { data, load, markSeen, unseen: !!data && (!!data.update || seen !== data.current) };
}

function DownloadButton({ update }: { update: NonNullable<Updates['update']> }) {
  return (
    <Button asChild size="sm">
      <a href={update.download} rel="noreferrer">
        <Download /> Baixar versão {update.version}
      </a>
    </Button>
  );
}

/** Aviso em todas as telas enquanto houver uma versão mais nova que a instalada. */
export function UpdateBanner({ data }: { data?: Updates }) {
  const [later, setLater] = useState('');
  if (!data?.installed || !data.update || later === data.update.version) return null;
  return (
    <section
      aria-label="Atualização disponível"
      className="mb-6 flex flex-wrap items-center gap-x-4 gap-y-3 rounded-xl bg-kill/10 p-4 text-sm ring-1 ring-kill/30"
    >
      <div className="min-w-0 flex-1 basis-72">
        <p className="font-medium">A versão {data.update.version} está disponível</p>
        <p className="text-muted-foreground">
          Você usa a {data.current}. Baixe e abra o instalador: ele atualiza por cima e mantém suas partidas.
        </p>
      </div>
      <div className="flex flex-wrap gap-2">
        <DownloadButton update={data.update} />
        <Button asChild variant="ghost" size="sm">
          <a href="#/novidades">O que mudou</a>
        </Button>
        <Button variant="ghost" size="sm" onClick={() => setLater(data.update!.version)}>
          Depois
        </Button>
      </div>
    </section>
  );
}

export function News({ data, load, markSeen }: Omit<ReturnType<typeof useUpdates>, 'unseen'>) {
  const [busy, setBusy] = useState(false);
  useEffect(markSeen, [data]);
  if (!data) return <Pending />;
  const check = async () => {
    setBusy(true);
    await load(true);
    setBusy(false);
  };
  const state = data.error
    ? null
    : !data.configured
      ? 'A procura por versões novas ainda não foi configurada.'
      : data.update
        ? data.installed
          ? `Há uma versão mais nova: ${data.update.version}.`
          : `A versão ${data.update.version} foi publicada. Esta é a versão do projeto: atualize pelo código.`
        : 'Você está na versão mais recente.';
  return (
    <div className="max-w-3xl">
      <PageTitle title="Novidades">Você usa a versão {data.current}.</PageTitle>
      <div className="mb-8 space-y-3">
        {data.error && <ErrorAlert>{data.error}</ErrorAlert>}
        <div className="flex flex-wrap items-center gap-3 text-sm">
          {state && <p role="status">{state}</p>}
          {data.configured && (
            <Button variant="outline" size="sm" onClick={check} disabled={busy}>
              <RefreshCw className={cn(busy && 'animate-spin')} /> {busy ? 'Procurando…' : 'Procurar atualização'}
            </Button>
          )}
        </div>
      </div>
      <ol className="space-y-8">
        {data.versions.map((v) => (
          <li key={v.version} className="grid gap-x-6 gap-y-2 sm:grid-cols-[9rem_1fr]">
            <div>
              <h2 className="font-semibold tabular-nums">
                {v.version}
                {v.status !== 'old' && (
                  <Badge variant={v.status === 'new' ? 'default' : 'secondary'} className="ml-2">
                    {v.status === 'new' ? 'nova' : 'a sua'}
                  </Badge>
                )}
              </h2>
              <p className="text-sm text-muted-foreground tabular-nums">{isoDate(v.date)}</p>
            </div>
            <ul className="list-disc space-y-1.5 pl-4 text-sm marker:text-muted-foreground">
              {v.items.map((item, i) => (
                <li key={i} className="break-words">
                  {item}
                </li>
              ))}
              {!v.items.length && <li>Sem descrição.</li>}
            </ul>
          </li>
        ))}
      </ol>
    </div>
  );
}
