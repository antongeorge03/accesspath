import { useRef, useState } from "react";
import { ActivityIndicator, Pressable, SafeAreaView, ScrollView, StyleSheet, Text, View } from "react-native";
import Svg, { Circle, Polyline } from "react-native-svg";

import { distance, getRoute, type LatLon, type Profile, type Route } from "./api";

// Places in Leipzig, the sample map. Change these to match the city you import.
const PLACES: Record<string, LatLon> = {
  "Central Station": [51.3445, 12.3815],
  Augustusplatz: [51.3388, 12.3806],
  "Clara Park": [51.3319, 12.3569],
  "Zoo Leipzig": [51.3487, 12.3713],
  "Südplatz": [51.3226, 12.3745],
};
const PROFILES: Record<string, Profile> = { "Wheelchair, step-free": "wheelchair", Walking: "walking" };

function Choice({ title, options, value, onChange }: {
  title: string; options: string[]; value: string; onChange: (v: string) => void;
}) {
  return (
    <View accessibilityRole="radiogroup" accessibilityLabel={title} style={s.group}>
      <Text style={s.label}>{title}</Text>
      <View style={s.options}>
        {options.map((o) => {
          const on = o === value;
          return (
            <Pressable key={o} onPress={() => onChange(o)} accessibilityRole="radio"
              accessibilityState={{ checked: on }} aria-checked={on} style={[s.option, on && s.optionOn]}>
              {/* The tick means the choice does not depend on seeing colour. */}
              <Text style={[s.optionText, on && s.optionTextOn]}>{on ? "✓ " : ""}{o}</Text>
            </Pressable>
          );
        })}
      </View>
    </View>
  );
}

function Drawing({ points }: { points: [number, number][] }) {
  const squash = Math.cos((points[0][1] * Math.PI) / 180); // a degree east is shorter than a degree north
  const xs = points.map((p) => p[0] * squash);
  const ys = points.map((p) => -p[1]);
  const [x0, y0] = [Math.min(...xs), Math.min(...ys)];
  const [w, h] = [Math.max(...xs) - x0, Math.max(...ys) - y0];
  const k = 280 / Math.max(w, h, 1e-9);
  const at = xs.map((x, i) => [10 + (x - x0) * k, 10 + (ys[i] - y0) * k]);
  const end = at[at.length - 1];
  // Hidden from screen readers: the written directions say the same thing better.
  return (
    <View aria-hidden importantForAccessibility="no-hide-descendants" accessibilityElementsHidden style={s.drawing}>
      <Svg width={w * k + 20} height={h * k + 20}>
        <Polyline points={at.map((p) => p.join(",")).join(" ")} fill="none" stroke="#0b57a4" strokeWidth={4} />
        <Circle cx={at[0][0]} cy={at[0][1]} r={7} fill="#fff" stroke="#0b57a4" strokeWidth={3} />
        <Circle cx={end[0]} cy={end[1]} r={8} fill="#0b57a4" />
      </Svg>
    </View>
  );
}

export default function App() {
  const names = Object.keys(PLACES);
  const [from, setFrom] = useState(names[0]);
  const [to, setTo] = useState(names[1]);
  const [kind, setKind] = useState(Object.keys(PROFILES)[0]);
  const [route, setRoute] = useState<Route | null>(null);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const latest = useRef(0);

  // An old route must not stay on screen next to newly chosen places.
  const change = (set: (v: string) => void) => (v: string) => {
    latest.current++;
    set(v);
    setRoute(null);
    setMessage("");
    setBusy(false);
  };

  async function find() {
    if (from === to) return setMessage("Choose two different places.");
    const mine = ++latest.current;
    setBusy(true);
    setRoute(null);
    setMessage("Finding a route…");
    try {
      const r = await getRoute(PLACES[from], PLACES[to], PROFILES[kind]);
      if (mine !== latest.current) return; // the choices changed while waiting
      setRoute(r);
      const avoid = r.active_reports && PROFILES[kind] === "wheelchair" ? " Reported obstacles were taken into account." : "";
      setMessage(`Route found: ${distance(r.metres)}, about ${Math.max(1, Math.round(r.minutes))} minutes.${avoid}`);
    } catch (e) {
      if (mine === latest.current) setMessage((e as Error).message);
    } finally {
      if (mine === latest.current) setBusy(false);
    }
  }

  return (
    <SafeAreaView style={s.page}>
      <ScrollView contentContainerStyle={s.content}>
        <Text accessibilityRole="header" aria-level={1} style={s.h1}>AccessPath</Text>
        <Choice title="From" options={names} value={from} onChange={change(setFrom)} />
        <Choice title="To" options={names} value={to} onChange={change(setTo)} />
        <Choice title="How are you travelling?" options={Object.keys(PROFILES)} value={kind} onChange={change(setKind)} />
        <Pressable onPress={find} disabled={busy} accessibilityRole="button" accessibilityState={{ disabled: busy, busy }}
          style={[s.button, busy && s.buttonBusy]}>
          <Text style={s.buttonText}>Find route</Text>
        </Pressable>
        <View style={s.status}>
          {busy && <ActivityIndicator color="#0b57a4" />}
          {/* Read aloud by screen readers whenever it changes. */}
          <Text accessibilityLiveRegion="polite" style={s.message}>{message}</Text>
        </View>
        {route && route.steps.length > 0 && (
          <>
            <Drawing points={route.geometry.coordinates} />
            <Text accessibilityRole="header" aria-level={2} style={s.h2}>Directions</Text>
            {route.steps.map((step, i) => (
              <Text key={i} style={s.step}>
                {i + 1}. Follow {step.on} for {distance(step.metres)}
                {step.surface ? ` (${step.surface.replace(/_/g, " ")})` : ""}
              </Text>
            ))}
          </>
        )}
        <Text style={s.small}>Map data © OpenStreetMap contributors</Text>
      </ScrollView>
    </SafeAreaView>
  );
}

// Text contrast is at least 4.5:1, and every control is at least 48 points tall.
const s = StyleSheet.create({
  page: { flex: 1, backgroundColor: "#fff" },
  content: { padding: 20, gap: 16, maxWidth: 640, width: "100%", alignSelf: "center" },
  h1: { fontSize: 30, fontWeight: "700", color: "#12202e" },
  h2: { fontSize: 22, fontWeight: "700", color: "#12202e" },
  group: { gap: 8 },
  label: { fontSize: 17, fontWeight: "600", color: "#12202e" },
  options: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  option: { minHeight: 48, justifyContent: "center", paddingHorizontal: 14, borderRadius: 8, borderWidth: 2, borderColor: "#5b6b7a" },
  optionOn: { backgroundColor: "#0b57a4", borderColor: "#0b57a4" },
  optionText: { fontSize: 16, color: "#12202e" },
  optionTextOn: { color: "#fff", fontWeight: "600" },
  button: { minHeight: 52, justifyContent: "center", alignItems: "center", borderRadius: 8, backgroundColor: "#12202e" },
  buttonBusy: { backgroundColor: "#4a5866" },
  buttonText: { color: "#fff", fontSize: 18, fontWeight: "700" },
  status: { flexDirection: "row", gap: 10, alignItems: "center", minHeight: 24 },
  message: { fontSize: 17, color: "#12202e", flexShrink: 1 },
  drawing: { alignItems: "center", padding: 12, borderRadius: 8, backgroundColor: "#eef3f8" },
  step: { fontSize: 16, lineHeight: 24, color: "#12202e" },
  small: { fontSize: 13, color: "#4a5866" },
});
