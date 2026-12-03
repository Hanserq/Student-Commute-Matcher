import { useEffect, useMemo, useState } from "react";
import L from "leaflet";
import {
  CircleMarker,
  MapContainer,
  Marker,
  Polyline,
  Popup,
  TileLayer,
  useMap,
  useMapEvents,
} from "react-leaflet";
import "leaflet/dist/leaflet.css";

export interface MapLocation {
  name: string;
  subtitle: string;
  lat: number;
  lng: number;
}

export const PRESET_STOPS: MapLocation[] = [
  {
    name: "Palampur",
    subtitle: "Near Neugal Cafe",
    lat: 32.1109,
    lng: 76.5363,
  },
  {
    name: "Bus Stand",
    subtitle: "Palampur Central",
    lat: 32.1086,
    lng: 76.5305,
  },
  {
    name: "Bundla Tea Estate",
    subtitle: "Mid-route Stop",
    lat: 32.1168,
    lng: 76.5442,
  },
  {
    name: "Holta Camp",
    subtitle: "Highway Junction",
    lat: 32.1025,
    lng: 76.5192,
  },
  {
    name: "RBU Campus",
    subtitle: "Main Gate",
    lat: 32.1248,
    lng: 76.5588,
  },
  {
    name: "RBU North Gate",
    subtitle: "Academic Block",
    lat: 32.1275,
    lng: 76.5552,
  },
];

export function haversineRoadKm(a: MapLocation, b: MapLocation): number {
  const toRad = (deg: number) => (deg * Math.PI) / 180;
  const R = 6371;
  const dLat = toRad(b.lat - a.lat);
  const dLng = toRad(b.lng - a.lng);
  const sinLat = Math.sin(dLat / 2);
  const sinLng = Math.sin(dLng / 2);
  const h =
    sinLat * sinLat +
    Math.cos(toRad(a.lat)) * Math.cos(toRad(b.lat)) * sinLng * sinLng;
  const straightKm = 2 * R * Math.asin(Math.sqrt(h));
  return Math.max(0.4, Number((straightKm * 1.3).toFixed(1)));
}

function resolveNearestStop(lat: number, lng: number, fallbackTitle: string): MapLocation {
  let closest: MapLocation | null = null;
  let minKm = Infinity;
  for (const stop of PRESET_STOPS) {
    const dist = haversineRoadKm(
      { name: "", subtitle: "", lat, lng },
      stop
    );
    if (dist < minKm) {
      minKm = dist;
      closest = stop;
    }
  }
  if (closest && minKm <= 0.45) {
    return closest;
  }
  return {
    name: fallbackTitle,
    subtitle: `${lat.toFixed(4)}, ${lng.toFixed(4)}`,
    lat,
    lng,
  };
}

function createPinIcon(kind: "pickup" | "dropoff" | "car", label?: string) {
  if (kind === "car") {
    return L.divIcon({
      className: "cx-div-icon",
      html: `<div class="cx-car-pin"><span>CAR</span>${label ? `<small>${label}</small>` : ""}</div>`,
      iconSize: [34, 34],
      iconAnchor: [17, 17],
    });
  }
  return L.divIcon({
    className: "cx-div-icon",
    html: `<div class="cx-pin cx-pin-${kind}"><span></span></div>`,
    iconSize: [24, 24],
    iconAnchor: [12, 12],
  });
}

function MapClickHandler({
  interactive,
  mode,
  onSelectPickup,
  onSelectDropoff,
}: {
  interactive: boolean;
  mode: "pickup" | "dropoff";
  onSelectPickup?: (loc: MapLocation) => void;
  onSelectDropoff?: (loc: MapLocation) => void;
}) {
  useMapEvents({
    click(e) {
      if (!interactive) return;
      const { lat, lng } = e.latlng;
      if (mode === "pickup" && onSelectPickup) {
        onSelectPickup(resolveNearestStop(lat, lng, "Custom Pickup"));
      } else if (mode === "dropoff" && onSelectDropoff) {
        onSelectDropoff(resolveNearestStop(lat, lng, "Custom Drop-off"));
      }
    },
  });
  return null;
}

function FitRouteBounds({
  pickup,
  dropoff,
  interactive,
  showFloatingMatch,
}: {
  pickup: MapLocation;
  dropoff: MapLocation;
  interactive: boolean;
  showFloatingMatch: boolean;
}) {
  const map = useMap();

  useEffect(() => {
    const container = map.getContainer();
    const ro = new ResizeObserver(() => {
      map.invalidateSize({ animate: false });
    });
    ro.observe(container);
    return () => ro.disconnect();
  }, [map]);

  useEffect(() => {
    const bounds = L.latLngBounds(
      [pickup.lat, pickup.lng],
      [dropoff.lat, dropoff.lng]
    );
    map.fitBounds(bounds, {
      paddingTopLeft: interactive ? [28, 58] : [28, 28],
      paddingBottomRight: showFloatingMatch ? [28, 92] : interactive ? [28, 46] : [28, 28],
      maxZoom: 15,
      animate: true,
    });
  }, [map, pickup.lat, pickup.lng, dropoff.lat, dropoff.lng, interactive, showFloatingMatch]);
  return null;
}

interface CampusMapProps {
  pickup: MapLocation;
  dropoff: MapLocation;
  onChangePickup?: (loc: MapLocation) => void;
  onChangeDropoff?: (loc: MapLocation) => void;
  interactive?: boolean;
  compact?: boolean;
  showFloatingMatch?: boolean;
}

export default function CampusMap({
  pickup,
  dropoff,
  onChangePickup,
  onChangeDropoff,
  interactive = true,
  compact = false,
  showFloatingMatch = false,
}: CampusMapProps) {
  const [selectMode, setSelectMode] = useState<"pickup" | "dropoff">("pickup");

  const pickupIcon = useMemo(() => createPinIcon("pickup"), []);
  const dropoffIcon = useMemo(() => createPinIcon("dropoff"), []);
  const carIcon = useMemo(() => createPinIcon("car", "2 seats"), []);

  const midPoint: [number, number] = useMemo(
    () => [
      (pickup.lat + dropoff.lat) / 2 + 0.0022,
      (pickup.lng + dropoff.lng) / 2 - 0.0018,
    ],
    [pickup.lat, pickup.lng, dropoff.lat, dropoff.lng]
  );

  const routePositions: [number, number][] = useMemo(
    () => [
      [pickup.lat, pickup.lng],
      midPoint,
      [dropoff.lat, dropoff.lng],
    ],
    [pickup.lat, pickup.lng, midPoint, dropoff.lat, dropoff.lng]
  );

  const overlapPositions: [number, number][] = useMemo(
    () => [
      [
        pickup.lat + (midPoint[0] - pickup.lat) * 0.35,
        pickup.lng + (midPoint[1] - pickup.lng) * 0.35,
      ],
      midPoint,
      [
        midPoint[0] + (dropoff.lat - midPoint[0]) * 0.6,
        midPoint[1] + (dropoff.lng - midPoint[1]) * 0.6,
      ],
    ],
    [pickup.lat, pickup.lng, midPoint, dropoff.lat, dropoff.lng]
  );

  const distanceKm = useMemo(
    () => haversineRoadKm(pickup, dropoff),
    [pickup, dropoff]
  );
  const estimatedSaving = Math.max(18, Math.round(distanceKm * 12));

  const handleSwap = () => {
    if (!onChangePickup || !onChangeDropoff) return;
    const prevPickup = pickup;
    onChangePickup(dropoff);
    onChangeDropoff(prevPickup);
  };

  return (
    <div className={`cx-map-wrap ${compact ? "compact" : ""} ${interactive ? "interactive" : ""}`}>
      {interactive && (
        <div className="cx-map-toolbar" role="group" aria-label="Map location selector">
          <div className="cx-mode-pills">
            <button
              type="button"
              className={`cx-mode-btn ${selectMode === "pickup" ? "active pickup" : ""}`}
              onClick={() => setSelectMode("pickup")}
            >
              <i />
              <span>Set Pickup</span>
            </button>
            <button
              type="button"
              className={`cx-mode-btn ${selectMode === "dropoff" ? "active dropoff" : ""}`}
              onClick={() => setSelectMode("dropoff")}
            >
              <i />
              <span>Set Drop-off</span>
            </button>
          </div>
          <button
            type="button"
            className="cx-swap-btn"
            onClick={handleSwap}
            title="Swap pickup and drop-off"
          >
            Swap
          </button>
        </div>
      )}

      <MapContainer
        center={[
          (pickup.lat + dropoff.lat) / 2,
          (pickup.lng + dropoff.lng) / 2,
        ]}
        zoom={14}
        scrollWheelZoom={interactive}
        zoomControl={!compact}
        className="cx-leaflet-container"
      >
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
        />

        <FitRouteBounds
          pickup={pickup}
          dropoff={dropoff}
          interactive={interactive}
          showFloatingMatch={showFloatingMatch}
        />

        <MapClickHandler
          interactive={interactive}
          mode={selectMode}
          onSelectPickup={onChangePickup}
          onSelectDropoff={onChangeDropoff}
        />

        {/* Road route casing + primary line + shared overlap */}
        <Polyline
          positions={routePositions}
          pathOptions={{ color: "#ffffff", weight: 9, opacity: 0.9 }}
        />
        <Polyline
          positions={routePositions}
          pathOptions={{ color: "#0b6b4f", weight: 4.5, opacity: 0.95 }}
        />
        <Polyline
          positions={overlapPositions}
          pathOptions={{
            color: "#bed55b",
            weight: 5,
            dashArray: "8 8",
            opacity: 0.95,
          }}
        />

        {/* Nearby student stops */}
        {!compact &&
          PRESET_STOPS.slice(1, 4).map((stop) => (
            <CircleMarker
              key={stop.name}
              center={[stop.lat, stop.lng]}
              radius={5}
              pathOptions={{
                color: "#ffffff",
                weight: 2,
                fillColor: "#e9a84c",
                fillOpacity: 1,
              }}
            >
              <Popup>
                <strong>{stop.name}</strong>
                <br />
                <span>{stop.subtitle}</span>
              </Popup>
            </CircleMarker>
          ))}

        {/* Pickup Marker */}
        <Marker
          position={[pickup.lat, pickup.lng]}
          icon={pickupIcon}
          draggable={interactive}
          eventHandlers={
            interactive && onChangePickup
              ? {
                  dragend(e) {
                    const pos = e.target.getLatLng();
                    onChangePickup(
                      resolveNearestStop(pos.lat, pos.lng, "Custom Pickup")
                    );
                  },
                }
              : undefined
          }
        >
          <Popup>
            <strong>Pickup: {pickup.name}</strong>
            <br />
            <span>{pickup.subtitle}</span>
          </Popup>
        </Marker>

        {/* Drop-off Marker */}
        <Marker
          position={[dropoff.lat, dropoff.lng]}
          icon={dropoffIcon}
          draggable={interactive}
          eventHandlers={
            interactive && onChangeDropoff
              ? {
                  dragend(e) {
                    const pos = e.target.getLatLng();
                    onChangeDropoff(
                      resolveNearestStop(pos.lat, pos.lng, "Custom Drop-off")
                    );
                  },
                }
              : undefined
          }
        >
          <Popup>
            <strong>Drop-off: {dropoff.name}</strong>
            <br />
            <span>{dropoff.subtitle}</span>
          </Popup>
        </Marker>

        {/* Active shared car marker */}
        <Marker position={midPoint} icon={carIcon}>
          <Popup>
            <strong>Aman Sharma</strong>
            <br />
            <span>2 seats available along this route</span>
          </Popup>
        </Marker>
      </MapContainer>

      {interactive && !showFloatingMatch && (
        <div className="cx-map-hint">
          Tap map to set <strong>{selectMode === "pickup" ? "Pickup" : "Drop-off"}</strong> or drag pins · {distanceKm} km
        </div>
      )}

      {showFloatingMatch && (
        <div className="cx-map-bottom-card">
          <div className="match-ring small" style={{ "--score": "338deg" } as React.CSSProperties}>
            <div>
              <strong>94%</strong>
              <span>MATCH</span>
            </div>
          </div>
          <div className="cx-map-bottom-copy">
            <strong>
              {pickup.name} to {dropoff.name}
            </strong>
            <span>
              <b>{distanceKm} km</b> · ₹{estimatedSaving} estimated saving
            </span>
          </div>
          <span className="cx-tap-badge">
            Tap map: {selectMode === "pickup" ? "Pickup" : "Drop-off"}
          </span>
        </div>
      )}
    </div>
  );
}
