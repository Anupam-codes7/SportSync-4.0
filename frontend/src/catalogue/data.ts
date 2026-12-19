import editorial from './editorial.json';
import { PublicRequestError } from './useRequest';

export interface Sport {
  slug: string;
  name: string;
  category: string;
  setting: string;
  format: string;
  image: string;
  imageAlt: string;
  line: string;
  summary: string;
  description: string;
  equipment: string[];
  featuredOrder: number;
}

export interface CatalogueResponse {
  sports: Sport[];
  categories: string[];
}

export const featuredEditorial: readonly Sport[] = editorial;

const responsiveImages = new Set(featuredEditorial.map((sport) => sport.image));
const spotlightPhotos = new Set(['cricket', 'basketball', 'tennis', 'boxing'].map((slug) => `/media/${slug}-spotlight.webp`));

export function photoSources(image: string) {
  if (spotlightPhotos.has(image)) return image.replace('.webp', '-small.webp') + ' 480w, ' + image + ' 930w';
  if (!responsiveImages.has(image)) return undefined;
  const fullWidth = image === '/media/athletics.webp' ? 1536 : 1600;
  return image.replace('.webp', '-small.webp') + ' 760w, ' + image + ' ' + fullWidth + 'w';
}

function strings(value: unknown): value is string[] {
  return Array.isArray(value) && value.every((item) => typeof item === 'string');
}

function isSport(value: unknown): value is Sport {
  if (!value || typeof value !== 'object') return false;
  const sport = value as Record<string, unknown>;
  return ['slug', 'name', 'category', 'setting', 'format', 'image', 'imageAlt', 'line', 'summary', 'description']
    .every((key) => typeof sport[key] === 'string')
    && typeof sport.featuredOrder === 'number' && strings(sport.equipment);
}

async function readResponse(response: Response): Promise<unknown> {
  return response.json().catch(() => {
    throw new PublicRequestError('We received an unexpected response. Please try again.');
  });
}

export async function getCatalogue(query: URLSearchParams, signal: AbortSignal): Promise<CatalogueResponse> {
  const response = await fetch('/api/v1/sports/?' + query, { signal });
  if (!response.ok) throw new PublicRequestError('The sports catalogue is temporarily unavailable. Please try again.');
  const data = await readResponse(response) as Partial<CatalogueResponse> | null;
  if (!data || !Array.isArray(data.sports) || !data.sports.every(isSport) || !strings(data.categories)) {
    throw new PublicRequestError('We received an unexpected sports catalogue. Please try again.');
  }
  return { sports: data.sports, categories: data.categories };
}

export async function getSport(slug: string, signal: AbortSignal): Promise<Sport | null> {
  const response = await fetch('/api/v1/sports/' + encodeURIComponent(slug) + '/', { signal });
  if (response.status === 404) return null;
  if (!response.ok) throw new PublicRequestError('This sport could not be loaded. Please try again.');
  const data = await readResponse(response);
  if (!isSport(data) || data.slug !== slug) throw new PublicRequestError('We received unexpected sport details. Please try again.');
  return data;
}
