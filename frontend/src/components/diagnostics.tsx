import { Check, Copy } from 'lucide-react';
import { useState } from 'react';
import { toast } from 'sonner';
import { Button } from '@/components/ui/button';

/** Copia versão, erro e registro, já sem nomes, contas nem chaves. */
export function CopyDiagnostics() {
  const [text, setText] = useState('');
  const [copied, setCopied] = useState(false);
  const copy = async () => {
    try {
      const response = await fetch('/api/diagnostics');
      if (!response.ok) throw new Error(`Erro ${response.status}`);
      const report = await response.text();
      setText(report);
      await navigator.clipboard.writeText(report);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch (e) {
      toast.error('Não foi possível copiar', { description: (e as Error).message });
    }
  };
  const Icon = copied ? Check : Copy;
  return (
    <div className="space-y-3">
      <Button variant="outline" size="sm" onClick={copy}>
        <Icon /> {copied ? 'Copiado' : 'Copiar diagnóstico'}
      </Button>
      {text && (
        <details className="text-xs">
          <summary className="cursor-pointer text-muted-foreground">Ver o que foi copiado</summary>
          <pre className="mt-2 max-h-72 overflow-auto rounded-md bg-muted p-3 break-all whitespace-pre-wrap text-foreground">
            {text}
          </pre>
        </details>
      )}
    </div>
  );
}
