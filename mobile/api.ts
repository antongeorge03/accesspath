export type Profile = "wheelchair" | "walking";
export type LatLon = [number, number];

export interface Route {
  metres: number;
  minutes: number;
  active_reports: number;
  steps: { on: string; surface: string | null; metres: number }[];
  geometry: { coordinates: [number, number][] };
}

const BASE = process.env.EXPO_PUBLIC_API_URL ?? "http://localhost:8020";

export async function getRoute(from: LatLon, to: LatLon, profile: Profile): Promise<Route> {
  const stop = new AbortController();
  const timer = setTimeout(() => stop.abort(), 10_000);
  try {
    const query = `from=${from.join(",")}&to=${to.join(",")}&profile=${profile}`;
    const response = await fetch(`${BASE}/route?${query}`, { signal: stop.signal });
    const body = await response.json();
    if (!response.ok) throw new Error(body.error ?? "Something went wrong");
    return body;
  } catch (e) {
    // Errors from the server are written for people; network errors are not.
    if (e instanceof TypeError || (e as Error).name === "AbortError") {
      throw new Error("Could not reach the route service. Check your connection and try again.");
    }
    throw e;
  } finally {
    clearTimeout(timer);
  }
}

export const distance = (m: number) => (m < 1000 ? `${Math.round(m / 10) * 10} m` : `${(m / 1000).toFixed(1)} km`);
