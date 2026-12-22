import { CircleCheck, ExternalLink, LoaderCircle } from 'lucide-react';
import { useEffect, useState, type FormEvent } from 'react';
import { toast } from 'sonner';
import { ErrorAlert, PageTitle, Panel, Pending, SelectField, ToggleField, type Option } from '@/components/common';
import { CopyDiagnostics } from '@/components/diagnostics';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { get, send, type AiConfig, type AiProvider, type AppSettings } from '@/lib/api';
import { dollars, plural, size } from '@/lib/format';

type Save = (changes: Record<string, unknown>) => Promise<void>;

const MODEL_NAMES: Record<string, string> = {
  'claude-opus-5-6': 'Claude Opus 5.6 (melhor análise)',
  'claude-sonnet-5-6': 'Claude Sonnet 5.6 (gasta menos do plano)',
};

function Account({ config, save }: { config: AiConfig; save: Save }) {
  const account = config.account!;
  return (
    <Panel title="Sua conta do Claude" description="Esta versão usa o login do Claude Code deste PC, sem chave de API.">
      <div className="space-y-4">
        {account.connected ? (
          <p className="flex items-center gap-2">
            <CircleCheck className="size-4 text-win" aria-hidden="true" />
            Conectada{account.plan && `, plano ${account.plan[0].toUpperCase()}${account.plan.slice(1)}`}
          </p>
        ) : (
          <ErrorAlert>{account.message}</ErrorAlert>
        )}
        <SelectField
          label="Modelo"
          value={config.model ?? ''}
          onChange={(model) => save({ model })}
          options={config.models!.map((m): Option => [m, MODEL_NAMES[m] ?? m])}
        />
        <p className="text-muted-foreground">
          As análises não têm custo extra, mas gastam os mesmos limites que você usa no Claude e no Claude Code.
        </p>
      </div>
    </Panel>
  );
}

function ProviderForm({ provider: p, onChange, save }: { provider: AiProvider; onChange: () => Promise<void>; save: Save }) {
  const [key, setKey] = useState('');
  const [url, setUrl] = useState(p.base_url ?? '');
  const [models, setModels] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const connected = p.needs_key ? !!p.key_hint : !!p.model;

  useEffect(() => {
    if (!connected) return;
    let current = true;
    get<string[]>(`/api/ai/models?provider=${p.id}`).then(
      (found) => current && setModels(found),
      (e: Error) => current && setError(e.message),
    );
    return () => {
      current = false;
    };
  }, [p.id]);

  const connect = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError('');
    try {
      setModels(await send<string[]>('POST', '/api/ai/connect', { provider: p.id, key, base_url: url || null }));
      setKey('');
      await onChange();
      toast.success(`${p.label} conectado`);
    } catch (e) {
      setError((e as Error).message);
    }
    setBusy(false);
  };
  const remove = () =>
    send('DELETE', `/api/ai/key/${p.id}`).then(() => {
      setModels([]);
      return onChange();
    }, (e: Error) => setError(e.message));

  const options = [...new Set([...(p.model ? [p.model] : []), ...models])];
  return (
    <div className="space-y-5">
      {error && <ErrorAlert>{error}</ErrorAlert>}
      <form onSubmit={connect} className="space-y-4">
        {p.id === 'local' && (
          <label className="grid max-w-lg gap-1.5">
            <span className="text-xs text-muted-foreground">Endereço</span>
            <Input value={url} onChange={(e) => setUrl(e.target.value)} placeholder="http://127.0.0.1:11434/v1" />
          </label>
        )}
        <label className="grid max-w-lg gap-1.5">
          <span className="text-xs text-muted-foreground">
            Chave de API{!p.needs_key && ' (só se o seu servidor pedir)'}
          </span>
          <Input
            type="password"
            autoComplete="off"
            value={key}
            onChange={(e) => setKey(e.target.value)}
            placeholder={p.key_hint ? `Salva, termina em ${p.key_hint}` : 'Cole a chave aqui'}
          />
        </label>
        <div className="flex flex-wrap items-center gap-3">
          <Button type="submit" disabled={busy || (p.needs_key && !key.trim() && !p.key_hint)}>
            {busy && <LoaderCircle className="animate-spin" />}
            {busy ? 'Testando…' : 'Testar e salvar'}
          </Button>
          {p.key_url && (
            <Button asChild variant="ghost">
              <a href={p.key_url} target="_blank" rel="noreferrer">
                Criar uma chave <ExternalLink />
              </a>
            </Button>
          )}
          {p.key_hint && (
            <Button type="button" variant="ghost" onClick={remove}>
              Remover chave
            </Button>
          )}
        </div>
      </form>
      {connected && options.length > 0 && (
        <SelectField
          label="Modelo"
          value={p.model ?? ''}
          onChange={(model) => save({ provider: p.id, model })}
          options={options.map((m): Option => [m, m === p.default_model ? `${m} (sugerido)` : m])}
        />
      )}
      {connected && !p.model && models.length > 0 && <p>Escolha um modelo para começar.</p>}
      {p.note && <p className="text-muted-foreground">{p.note}</p>}
    </div>
  );
}

function Limit({ config, save }: { config: AiConfig; save: Save }) {
  const [text, setText] = useState(config.limit?.toString() ?? '');
  const { used } = config;
  const value = text.trim() === '' ? null : Number(text);
  const valid = value === null || (Number.isInteger(value) && value >= 0 && value <= 10000);
  return (
    <Panel title="Uso neste mês">
      <div className="space-y-4">
        <p className="tabular-nums">
          {plural(used.count, 'análise', 'análises')}
          {config.edition === 'key' && `, cerca de ${dollars(used.cost)}`}
          {used.unknown && ' (sem contar modelos de preço desconhecido)'}
        </p>
        <form
          className="flex flex-wrap items-end gap-3"
          onSubmit={(e) => {
            e.preventDefault();
            save({ limit: value }).then(() => toast.success('Limite salvo'));
          }}
        >
          <label className="grid gap-1.5">
            <span className="text-xs text-muted-foreground">Máximo de análises por mês</span>
            <Input inputMode="numeric" value={text} onChange={(e) => setText(e.target.value)} placeholder="Sem limite" aria-invalid={!valid} />
          </label>
          <Button type="submit" variant="outline" disabled={!valid || value === config.limit}>
            Salvar limite
          </Button>
        </form>
        {config.edition === 'key' && (
          <p className="text-muted-foreground">O custo é uma estimativa. O valor cobrado aparece no site do provedor.</p>
        )}
      </div>
    </Panel>
  );
}

const total = (sizes: number[]) => sizes.reduce((a, b) => a + b, 0);

function General() {
  const [data, setData] = useState<AppSettings>();
  const [error, setError] = useState('');
  const [keep, setKeep] = useState('');
  const load = () => get<AppSettings>('/api/settings').then(setData, (e: Error) => setError(e.message));
  useEffect(() => {
    load();
  }, []);
  if (!data) return error ? <ErrorAlert>{error}</ErrorAlert> : null;
  const save = (changes: Partial<AppSettings>) =>
    send<AppSettings>('PATCH', '/api/settings', changes).then(setData, (e: Error) => setError(e.message));
  const saved = String(data.keep_demos ?? 0);
  const chosen = keep || saved;
  const extra = chosen === '0' ? [] : data.demos.slice(Number(chosen));
  const apply = async () => {
    await save({ keep_demos: Number(chosen) || null });
    setKeep('');
    toast.success('Preferência salva');
    setTimeout(load, 1500); // a limpeza roda em segundo plano
  };
  return (
    <>
      {error && <ErrorAlert>{error}</ErrorAlert>}
      <Panel
        title="Sincronização"
        description="Ao abrir o app, busca as partidas novas. Com o CS2 aberto, ele avisa e não sincroniza, para não atrapalhar o jogo."
      >
        <ToggleField
          label="Sincronizar ao abrir"
          value={data.auto_sync ? '1' : '0'}
          onChange={(v) => save({ auto_sync: v === '1' })}
          options={[
            ['1', 'Ligado'],
            ['0', 'Desligado'],
          ]}
        />
      </Panel>
      <Panel
        title="Espaço em disco"
        description={`${plural(data.demos.length, 'demo baixada', 'demos baixadas')} pelo app, ${size(total(data.demos))}.`}
      >
        <div className="space-y-3">
          <div className="flex flex-wrap items-end gap-3">
            <SelectField
              label="Guardar demos"
              value={chosen}
              onChange={setKeep}
              options={[
                ['0', 'Todas'],
                ...[...new Set([5, 10, 20, 50, ...(data.keep_demos ? [data.keep_demos] : [])])]
                  .sort((a, b) => a - b)
                  .map((n): Option => [String(n), `As ${n} mais recentes`]),
              ]}
            />
            {chosen !== saved && (
              <Button variant={extra.length ? 'destructive' : 'default'} onClick={apply}>
                {extra.length
                  ? `Salvar e apagar ${plural(extra.length, 'demo', 'demos')} (${size(total(extra))})`
                  : 'Salvar'}
              </Button>
            )}
          </div>
          <p className="text-muted-foreground">
            Apagar a demo mantém estatísticas, dicas, análises da IA e replay 2D. Você perde a opção de abrir a demo no
            CS2, e a partida não ganha métricas criadas em versões futuras. As demos da pasta do CS2 nunca são apagadas.
          </p>
        </div>
      </Panel>
      <Panel
        title="Ajuda"
        description={`Versão ${data.version}. O diagnóstico traz versão, erros e registro, sem seu nome, contas ou chaves.`}
      >
        <CopyDiagnostics />
      </Panel>
    </>
  );
}

export function Settings() {
  const [config, setConfig] = useState<AiConfig>();
  const [error, setError] = useState('');
  const [shown, setShown] = useState('');
  const load = () => get<AiConfig>('/api/ai/config').then(setConfig, (e: Error) => setError(e.message));
  const save: Save = (changes) =>
    send<AiConfig>('PATCH', '/api/ai/config', changes).then(setConfig, (e: Error) => setError(e.message));
  useEffect(() => {
    load();
  }, []);
  if (!config) {
    return (
      <div className="max-w-3xl space-y-4">
        <PageTitle title="Configurações" />
        <General />
        <Pending error={error} />
      </div>
    );
  }
  const id = shown || config.provider || config.providers?.[0].id;
  const provider = config.providers?.find((p) => p.id === id);
  const active = config.providers?.find((p) => p.id === config.provider);
  return (
    <>
      <PageTitle title="Configurações" />
      <div className="max-w-3xl space-y-4">
        <General />
        <div className="pt-4">
          <h2 className="text-lg font-semibold tracking-tight">Inteligência artificial</h2>
          <p className="text-sm text-muted-foreground">Opcional. O resto do CS Analyzer funciona sem ela.</p>
        </div>
        {error && <ErrorAlert>{error}</ErrorAlert>}
        {config.edition === 'account' && <Account config={config} save={save} />}
        {provider && (
          <Panel
            title="Provedor de IA"
            description="A chave é sua e fica no Gerenciador de Credenciais do Windows. O provedor cobra de você pelo uso."
          >
            <div className="space-y-5">
              <SelectField
                label="Provedor"
                value={provider.id}
                onChange={(next) => {
                  setShown(next);
                  const p = config.providers!.find((x) => x.id === next)!;
                  if (p.model && (p.key_hint || !p.needs_key)) save({ provider: next });
                }}
                options={config.providers!.map((p): Option => [p.id, p.label])}
              />
              <ProviderForm key={provider.id} provider={provider} onChange={load} save={save} />
              {config.ready && active && (
                <p className="flex items-center gap-2" role="status">
                  <CircleCheck className="size-4 shrink-0 text-win" aria-hidden="true" />
                  Em uso: {active.label}, {config.model}
                </p>
              )}
            </div>
          </Panel>
        )}
        <Limit config={config} save={save} />
        <Panel title="O que é enviado">
          <p>
            Placar, compras, posições, kills, granadas e métricas da partida, só quando você clica em analisar. Os nomes
            viram “Aliado 2” ou “Inimigo 3”, e nenhum SteamID é enviado. A demo não sai do seu PC.
          </p>
        </Panel>
      </div>
    </>
  );
}
