import type { Lineup, LineupBody, Mark, RadarScale } from './api';
import { mapName } from './format';

export const NADE_LABEL: Record<string, string> = {
  smoke: 'Smoke', flashbang: 'Flash', he: 'HE', molotov: 'Molotov', decoy: 'Decoy',
}; // prettier-ignore

export const BUTTON: Record<Lineup['button'], string> = {
  left: 'Botão esquerdo',
  right: 'Botão direito',
  both: 'Os dois botões',
};

export const MOVEMENT: Record<Lineup['movement'], string> = {
  stand: 'Parado',
  crouch: 'Agachado',
  walk: 'Andando (Shift)',
  run: 'Correndo',
};

export const DIRECTION: Record<Exclude<Lineup['direction'], ''>, string> = {
  W: 'para frente (W)', A: 'para a esquerda (A)', S: 'para trás (S)', D: 'para a direita (D)',
  WA: 'na diagonal (W+A)', WD: 'na diagonal (W+D)', SA: 'na diagonal (S+A)', SD: 'na diagonal (S+D)',
}; // prettier-ignore

export const STATUS: Record<Lineup['status'], string> = {
  learn: 'Para treinar',
  ready: 'Pronta',
  broken: 'Não funciona mais',
};

export const moving = (l: Pick<Lineup, 'movement'>) => l.movement === 'walk' || l.movement === 'run';

/** Ex.: "Correndo para frente (W), pule e solte. Botão esquerdo." */
export function howToThrow(l: Pick<Lineup, 'button' | 'movement' | 'direction' | 'jump'>) {
  const way = moving(l) && l.direction ? ` ${DIRECTION[l.direction]}` : '';
  return `${MOVEMENT[l.movement]}${way}, ${l.jump ? 'pule e solte' : 'solte'}. ${BUTTON[l.button]}.`;
}

const MAPS = [
  'de_ancient', 'de_anubis', 'de_cache', 'de_dust2', 'de_inferno', 'de_mirage', 'de_nuke', 'de_overpass',
  'de_train', 'de_vertigo',
]; // prettier-ignore

export const mapOptions = (used: string[]): [string, string][] =>
  [...new Set([...MAPS, ...used])].map((m): [string, string] => [m, mapName(m)]).sort((a, b) => a[1].localeCompare(b[1]));

export function youtubeId(link: string) {
  try {
    const url = new URL(link);
    const host = url.hostname.replace(/^(www|m)\./, '');
    const id =
      host === 'youtu.be'
        ? url.pathname.slice(1)
        : host === 'youtube.com'
          ? (url.searchParams.get('v') ?? url.pathname.match(/^\/(?:shorts|embed|live)\/([^/]+)/)?.[1])
          : null;
    return id && /^[\w-]{11}$/.test(id) ? id : null;
  } catch {
    return null;
  }
}

/** Início que veio no próprio link: t=90, t=90s ou t=1m30s. */
export function linkStart(link: string) {
  const t = link.match(/[?&#](?:t|start)=(?:(\d+)h)?(?:(\d+)m)?(?:(\d+)s?)?/);
  return t ? Number(t[1] ?? 0) * 3600 + Number(t[2] ?? 0) * 60 + Number(t[3] ?? 0) : 0;
}

/** "1:30" ou "90" em segundos; null se não der para entender. */
export function parseClock(text: string) {
  const found = text.trim().match(/^(?:(\d{1,3}):)?(\d{1,5})$/);
  return found ? Number(found[1] ?? 0) * 60 + Number(found[2]) : null;
}

export const emptyLineup = (map: string, side: LineupBody['side']): LineupBody => ({
  map, side, type: 'smoke', name: '', origin: '', button: 'left', movement: 'stand', direction: '', jump: false,
  detail: '', notes: '', link: '', video_start: 0, command: '', from_mark: null, to_mark: null, status: 'learn', favorite: false,
}); // prettier-ignore

const COMMAND =
  /^\s*setpos(?:_exact)?\s+(-?[\d.]+)\s+(-?[\d.]+)\s+(-?[\d.]+)\s*;\s*setang(?:_exact)?\s+-?[\d.]+\s+-?[\d.]+(?:\s+-?[\d.]+)?\s*;?\s*$/;

/** Posição [x, y, z] do resultado do getpos; null se o texto não for um. */
export function commandPosition(text: string) {
  const found = text.match(COMMAND);
  return found ? found.slice(1, 4).map(Number) : null;
}

type Placed = Pick<LineupBody, 'command' | 'from_mark' | 'to_mark'> & { path?: Lineup['path'] };

const markAt = ([x, y, z]: number[], scale: RadarScale): Mark => ({
  x,
  y,
  level: scale.lower !== null && z < scale.lower ? 'lower' : 'upper',
});

/** De onde sai: o getpos é exato, então vale mais que a marca feita no mapa. */
export function fromPoint(l: Placed, scale: RadarScale) {
  const position = commandPosition(l.command);
  return position ? markAt(position, scale) : l.from_mark;
}

/** Onde cai: a marca feita no mapa ou o fim da trajetória gravada na partida. */
export function toPoint(l: Placed, scale: RadarScale) {
  const end = l.path?.at(-1);
  return l.to_mark ?? (end ? markAt(end, scale) : null);
}

/** Diminui o print para até 1920 px de largura, para o acervo não ocupar demais. */
export async function shrink(file: Blob): Promise<Blob> {
  const image = await createImageBitmap(file);
  const scale = Math.min(1, 1920 / image.width);
  const canvas = document.createElement('canvas');
  canvas.width = Math.round(image.width * scale);
  canvas.height = Math.round(image.height * scale);
  canvas.getContext('2d')!.drawImage(image, 0, 0, canvas.width, canvas.height);
  image.close();
  return new Promise((done, fail) =>
    canvas.toBlob((b) => (b ? done(b) : fail(new Error('Não foi possível ler a imagem.'))), 'image/webp', 0.9),
  );
}
