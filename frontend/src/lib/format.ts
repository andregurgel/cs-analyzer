import type { Metric, Result } from './api';

const number = (digits: number) =>
  new Intl.NumberFormat('pt-BR', { minimumFractionDigits: digits, maximumFractionDigits: digits });

export function value(v: number | null | undefined, unit = '', digits?: number) {
  if (v === null || v === undefined) return '–';
  if (unit === '%') return `${number(digits ?? 0).format(v)}%`;
  return number(digits ?? (Math.abs(v) >= 20 ? 0 : 2)).format(v);
}

export const metricValue = (m: Pick<Metric, 'unit'>, v: number | null | undefined) =>
  value(v, m.unit);

export const integer = (v: number | null) => (v === null ? '–' : number(0).format(v));

export const signed = (v: number) => (v > 0 ? '+' : '') + number(0).format(v);

export const date = (seconds: number, withTime = false) =>
  new Date(seconds * 1000).toLocaleString('pt-BR', {
    day: '2-digit',
    month: '2-digit',
    year: '2-digit',
    ...(withTime ? { hour: '2-digit', minute: '2-digit' } : {}),
  });

export const dollars = (v: number) =>
  v > 0 && v < 0.01 ? 'menos de US$ 0,01' : `US$ ${number(2).format(v)}`;

export const size = (bytes: number) =>
  bytes >= 1e9 ? `${number(1).format(bytes / 1e9)} GB` : `${number(0).format(bytes / 1e6)} MB`;

/** 'AAAA-MM-DD' sem passar por fuso horário. */
export const isoDate = (text: string) => text.split('-').reverse().join('/');

export const day = (seconds: number) =>
  new Date(seconds * 1000).toLocaleDateString('pt-BR', {
    weekday: 'long',
    day: 'numeric',
    month: 'long',
  });

export const time = (seconds: number) =>
  new Date(seconds * 1000).toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' });

export const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;

export const clock = (seconds: number) =>
  `${Math.floor(seconds / 60)}:${String(Math.floor(seconds % 60)).padStart(2, '0')}`;

export const mapName = (map: string) =>
  map
    .replace(/^[a-z]+_/, '')
    .split('_')
    .map((w) => w[0].toUpperCase() + w.slice(1))
    .join(' ');

export const RESULT: Record<Result, string> = { win: 'Vitória', loss: 'Derrota', tie: 'Empate' };

export const BUY: Record<string, string> = {
  pistol: 'Pistol',
  eco: 'Eco',
  force: 'Forçado',
  full: 'Completo',
};

export const REASON: Record<string, string> = {
  ct_win: 'eliminação',
  terrorists_win: 'eliminação',
  target_bombed: 'bomba explodiu',
  bomb_defused: 'bomba desarmada',
  target_saved: 'tempo esgotado',
};

const WEAPONS: Record<string, string> = {
  ak47: 'AK-47', m4a1: 'M4A4', m4a1_silencer: 'M4A1-S', awp: 'AWP', ssg08: 'SSG 08',
  galilar: 'Galil AR', famas: 'FAMAS', aug: 'AUG', sg556: 'SG 553', deagle: 'Desert Eagle',
  usp_silencer: 'USP-S', hkp2000: 'P2000', glock: 'Glock-18', p250: 'P250', tec9: 'Tec-9',
  fiveseven: 'Five-SeveN', elite: 'Dual Berettas', cz75a: 'CZ75', revolver: 'R8', mac10: 'MAC-10',
  mp9: 'MP9', mp7: 'MP7', mp5sd: 'MP5-SD', ump45: 'UMP-45', p90: 'P90', bizon: 'PP-Bizon',
  xm1014: 'XM1014', nova: 'Nova', mag7: 'MAG-7', sawedoff: 'Sawed-Off', hegrenade: 'HE',
  inferno: 'Fogo', molotov: 'Molotov', incgrenade: 'Incendiária', flashbang: 'Flash',
  smokegrenade: 'Smoke', decoy: 'Decoy', c4: 'C4', bayonet: 'Faca', taser: 'Zeus', planted_c4: 'C4', world: 'Queda',
}; // prettier-ignore

export const weapon = (w: string) => WEAPONS[w] ?? (w.startsWith('knife') ? 'Faca' : w);
