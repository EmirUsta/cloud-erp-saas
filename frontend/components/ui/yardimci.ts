export type Sinif = string | false | null | undefined;

export function sinif(...siniflar: Sinif[]): string {
  return siniflar.filter(Boolean).join(' ');
}

export const GIRDI_SINIFI =
  'block w-full min-h-11 rounded-md border border-ink-300 bg-yuzey px-3 py-2 text-base text-ink-900 placeholder:text-ink-500 transition-colors aria-[invalid=true]:border-danger-600 focus:border-brand-600 disabled:cursor-not-allowed disabled:bg-ink-100 disabled:text-ink-600';
