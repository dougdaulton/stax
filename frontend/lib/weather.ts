/**
 * Work-day weather, as the backend sends it on each work day (Open-Meteo, for
 * the household's STAX_LAT / STAX_LON). Null when no location is set, the day
 * is past or more than 16 days out, or the forecast couldn't be fetched; the
 * UI then leaves the weather chip out.
 */
export type DayWeather = {
  maxC: number;
  minC: number;
  maxF: number;
  minF: number;
  precipProbability: number;
  summary: string;
};
