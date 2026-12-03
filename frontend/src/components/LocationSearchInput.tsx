import { useCallback, useEffect, useRef, useState } from "react";
import { PRESET_STOPS, type MapLocation } from "./CampusMap";

const REGIONAL_STOPS: MapLocation[] = [
  { name: "Chandigarh", subtitle: "Chandigarh Tricity", lat: 30.7333, lng: 76.7794 },
  { name: "Mohali", subtitle: "SAS Nagar, Punjab", lat: 30.7046, lng: 76.7179 },
  { name: "Kharar", subtitle: "Chandigarh Highway", lat: 30.7463, lng: 76.6469 },
  { name: "Kangra", subtitle: "Kangra Valley, HP", lat: 32.0998, lng: 76.2691 },
  { name: "Dharamshala", subtitle: "Kangra District, HP", lat: 32.219, lng: 76.3234 },
  { name: "Hamirpur", subtitle: "Himachal Pradesh", lat: 31.6862, lng: 76.5213 },
  { name: "Una", subtitle: "Una, HP", lat: 31.4685, lng: 76.2708 },
  { name: "Mandi", subtitle: "Mandi, HP", lat: 31.7087, lng: 76.932 },
];

const ALL_KNOWN_STOPS: MapLocation[] = [...PRESET_STOPS, ...REGIONAL_STOPS];

interface NominatimResult {
  place_id: number;
  display_name: string;
  lat: string;
  lon: string;
}

interface LocationSearchInputProps {
  value: MapLocation;
  onChange: (loc: MapLocation) => void;
  placeholder?: string;
  ariaLabel: string;
  compact?: boolean;
}

export default function LocationSearchInput({
  value,
  onChange,
  placeholder = "Type a place or address...",
  ariaLabel,
  compact = false,
}: LocationSearchInputProps) {
  const [query, setQuery] = useState(value.name);
  const [open, setOpen] = useState(false);
  const [remoteResults, setRemoteResults] = useState<MapLocation[]>([]);
  const [loading, setLoading] = useState(false);
  const wrapRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    setQuery(value.name);
  }, [value.name]);

  const normalizedQuery = query.trim().toLowerCase();
  const presetMatches = ALL_KNOWN_STOPS.filter(
    (s) =>
      !normalizedQuery ||
      normalizedQuery === value.name.toLowerCase() ||
      s.name.toLowerCase().includes(normalizedQuery) ||
      s.subtitle.toLowerCase().includes(normalizedQuery)
  );

  const commitTypedOrBestMatch = useCallback(
    (rawText: string) => {
      const trimmed = rawText.trim();
      if (!trimmed || trimmed === value.name) {
        setQuery(value.name);
        return;
      }
      const lower = trimmed.toLowerCase();
      const exactKnown = ALL_KNOWN_STOPS.find((s) => s.name.toLowerCase() === lower);
      if (exactKnown) {
        onChange(exactKnown);
        setQuery(exactKnown.name);
        return;
      }
      const firstMatch = remoteResults[0] || presetMatches[0];
      if (firstMatch && firstMatch.name.toLowerCase().includes(lower)) {
        onChange(firstMatch);
        setQuery(firstMatch.name);
        return;
      }
      onChange({
        name: trimmed,
        subtitle: "Custom location",
        lat: value.lat,
        lng: value.lng,
      });
      setQuery(trimmed);
    },
    [onChange, presetMatches, remoteResults, value.lat, value.lng, value.name]
  );

  useEffect(() => {
    const handleOutside = (e: MouseEvent) => {
      if (wrapRef.current && !wrapRef.current.contains(e.target as Node)) {
        setOpen(false);
        commitTypedOrBestMatch(query);
      }
    };
    document.addEventListener("mousedown", handleOutside);
    return () => document.removeEventListener("mousedown", handleOutside);
  }, [commitTypedOrBestMatch, query]);

  useEffect(() => {
    if (!open) return;
    const trimmed = query.trim();
    if (trimmed.length < 2 || trimmed === value.name) {
      setRemoteResults([]);
      setLoading(false);
      return;
    }

    const controller = new AbortController();
    const timer = window.setTimeout(async () => {
      setLoading(true);
      try {
        const url = `https://nominatim.openstreetmap.org/search?format=json&limit=5&q=${encodeURIComponent(
          trimmed
        )}`;
        const res = await fetch(url, {
          signal: controller.signal,
          headers: { Accept: "application/json" },
        });
        if (!res.ok) throw new Error("Search failed");
        const data = (await res.json()) as NominatimResult[];
        const mapped: MapLocation[] = data.map((item) => {
          const parts = item.display_name.split(",").map((s) => s.trim());
          return {
            name: parts[0] || trimmed,
            subtitle: parts.slice(1, 3).join(", ") || "OpenStreetMap result",
            lat: parseFloat(item.lat),
            lng: parseFloat(item.lon),
          };
        });
        setRemoteResults(mapped);
      } catch {
        setRemoteResults([]);
      } finally {
        setLoading(false);
      }
    }, 350);

    return () => {
      controller.abort();
      window.clearTimeout(timer);
    };
  }, [query, open, value.name]);

  const handleSelect = (loc: MapLocation) => {
    onChange(loc);
    setQuery(loc.name);
    setOpen(false);
  };

  return (
    <div className={`cx-search-wrap ${compact ? "compact" : ""}`} ref={wrapRef}>
      <input
        type="text"
        aria-label={ariaLabel}
        className={`cx-search-input ${compact ? "compact" : ""}`}
        value={query}
        placeholder={placeholder}
        onFocus={(e) => {
          setOpen(true);
          e.target.select();
        }}
        onChange={(e) => {
          setQuery(e.target.value);
          setOpen(true);
        }}
        onKeyDown={(e) => {
          if (e.key === "Escape") {
            setOpen(false);
            setQuery(value.name);
          } else if (e.key === "Enter") {
            e.preventDefault();
            setOpen(false);
            commitTypedOrBestMatch(query);
          }
        }}
      />

      {open && (
        <div className="cx-search-dropdown" role="listbox" aria-label={`${ariaLabel} suggestions`}>
          {loading && (
            <div className="cx-search-status">Searching OpenStreetMap...</div>
          )}

          {remoteResults.length > 0 && (
            <div className="cx-search-group">
              <span className="cx-search-group-label">SEARCH RESULTS</span>
              {remoteResults.map((loc, idx) => (
                <button
                  type="button"
                  key={`${loc.name}-${loc.lat}-${idx}`}
                  className="cx-search-option"
                  onMouseDown={(e) => e.preventDefault()}
                  onClick={() => handleSelect(loc)}
                >
                  <strong>{loc.name}</strong>
                  <small>{loc.subtitle}</small>
                </button>
              ))}
            </div>
          )}

          {presetMatches.length > 0 && (
            <div className="cx-search-group">
              <span className="cx-search-group-label">CAMPUS &amp; CORRIDOR STOPS</span>
              {presetMatches.map((loc) => (
                <button
                  type="button"
                  key={loc.name}
                  className="cx-search-option"
                  onMouseDown={(e) => e.preventDefault()}
                  onClick={() => handleSelect(loc)}
                >
                  <strong>{loc.name}</strong>
                  <small>{loc.subtitle}</small>
                </button>
              ))}
            </div>
          )}

          {!loading && remoteResults.length === 0 && presetMatches.length === 0 && (
            <div className="cx-search-status">
              No matching places found. Try another city, street, or campus stop.
            </div>
          )}
        </div>
      )}
    </div>
  );
}
