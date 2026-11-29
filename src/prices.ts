// Mock lettuce prices. Values are invented but deterministic per city, so the
// same question always gets the same answer.

export const VARIETIES = ["escarola", "costina", "hidroponica", "morada"] as const;
export type Variety = (typeof VARIETIES)[number];

const CITIES = [
  "Arica",
  "Iquique",
  "Antofagasta",
  "Calama",
  "Copiapó",
  "La Serena",
  "Valparaíso",
  "Viña del Mar",
  "Santiago",
  "Rancagua",
  "Talca",
  "Chillán",
  "Concepción",
  "Temuco",
  "Valdivia",
  "Osorno",
  "Puerto Montt",
  "Coyhaique",
  "Punta Arenas",
] as const;

const BASE_PRICE_CLP: Record<Variety, number> = {
  escarola: 900,
  costina: 1000,
  hidroponica: 1300,
  morada: 1500,
};

function normalize(text: string): string {
  return text
    .normalize("NFD")
    .replace(/\p{Diacritic}/gu, "")
    .toLowerCase()
    .trim()
    .replace(/\s+/g, " ");
}

const CITY_BY_KEY = new Map(CITIES.map((city) => [normalize(city), city]));

export function listCities(): readonly string[] {
  return CITIES;
}

/** Returns the canonical city name, or undefined if it is not supported. */
export function resolveCity(input: string): string | undefined {
  return CITY_BY_KEY.get(normalize(input));
}

/** FNV-1a 32-bit hash. */
function hash(text: string): number {
  let h = 0x811c9dc5;
  for (const char of text) {
    h ^= char.codePointAt(0)!;
    h = Math.imul(h, 0x01000193) >>> 0;
  }
  return h;
}

export function unitPrice(city: string, variety: Variety): number {
  // City factor between 0.80 and 1.39, rounded to the nearest 10 CLP.
  const factor = 0.8 + (hash(`${normalize(city)}:${variety}`) % 60) / 100;
  return Math.round((BASE_PRICE_CLP[variety] * factor) / 10) * 10;
}

export interface PriceQuote {
  city: string;
  currency: "CLP";
  prices: { variety: Variety; unitPrice: number }[];
}

export function quote(city: string): PriceQuote {
  return {
    city,
    currency: "CLP",
    prices: VARIETIES.map((variety) => ({ variety, unitPrice: unitPrice(city, variety) })),
  };
}
