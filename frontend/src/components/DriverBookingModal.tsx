import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { DriverProfileOut, MatchCardOut } from "../types/api";
import { Button, Icon } from "./ui";

function formatPublishedAgo(iso?: string): string {
  if (!iso) return "recently";
  const ts = new Date(iso).getTime();
  if (Number.isNaN(ts)) return "recently";
  const diffSec = Math.max(0, Math.floor((Date.now() - ts) / 1000));
  if (diffSec < 60) return "just now";
  const mins = Math.floor(diffSec / 60);
  if (mins < 60) return `${mins} min ago`;
  const hrs = Math.floor(mins / 60);
  if (hrs < 24) return `${hrs} ${hrs === 1 ? "hr" : "hrs"} ago`;
  const days = Math.floor(hrs / 24);
  return `${days} ${days === 1 ? "day" : "days"} ago`;
}

interface DriverBookingModalProps {
  match: MatchCardOut;
  pickupName: string;
  dropoffName: string;
  backendConnected: boolean;
  alreadyRequested: boolean;
  onClose: () => void;
  onConfirmBooking: (match: MatchCardOut, seatsRequested: number) => Promise<void>;
}

export default function DriverBookingModal({
  match,
  pickupName,
  dropoffName,
  backendConnected,
  alreadyRequested,
  onClose,
  onConfirmBooking,
}: DriverBookingModalProps) {
  const [profile, setProfile] = useState<DriverProfileOut | null>(null);
  const [loading, setLoading] = useState(backendConnected);
  const [seatsRequested, setSeatsRequested] = useState(1);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (!backendConnected) {
      setProfile({
        id: match.driver.id,
        full_name: match.driver.full_name,
        initials: match.driver.initials,
        email: "verified.driver@rbu.ac.in",
        phone: "+91 98160 44210",
        bio: "Verified campus commuter.",
        profession: "student",
        campus_name: match.driver.campus_name,
        department: "B.Tech",
        academic_year: "3rd Year",
        student_verification_status: "verified",
        driver_verification_status: match.driver.is_verified ? "verified" : "pending",
        is_suspended: false,
        is_banned: false,
        rating_avg: 4.8,
        rating_count: 12,
        negative_report_count: 0,
        shared_trips_count: match.driver.shared_trips_count,
        completed_rides_count: match.driver.shared_trips_count,
        vehicles: [
          {
            id: "veh-preview",
            vehicle_type: match.vehicle_type,
            label: match.vehicle_type === "bike" ? "Commuter Bike" : "Sedan / Hatchback",
            registration_number: "HP 37 Verified",
            total_passenger_capacity: match.total_seats,
            has_ac: match.has_ac,
            is_default: true,
          },
        ],
        feedbacks: [],
      });
      setLoading(false);
      return;
    }

    setLoading(true);
    api
      .getDriverProfile(match.driver.id)
      .then((data) => setProfile(data))
      .catch(() => setProfile(null))
      .finally(() => setLoading(false));
  }, [backendConnected, match]);

  const farePerSeat = Number(match.fare_inr ?? 50);
  const totalFare = farePerSeat * seatsRequested;
  const defaultVehicle =
    profile?.vehicles?.find((v) => v.is_default) ?? profile?.vehicles?.[0];

  const handleBook = async () => {
    setSubmitting(true);
    try {
      await onConfirmBooking(match, seatsRequested);
      onClose();
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="overlay rebalance-overlay" onMouseDown={onClose}>
      <section
        className="rebalance-modal booking-profile-modal"
        onMouseDown={(e) => e.stopPropagation()}
      >
        <button type="button" className="icon-btn close-modal" onClick={onClose}>
          <Icon name="close" />
        </button>

        <p className="eyebrow">DRIVER PROFILE &amp; BOOKING CONFIRMATION</p>

        {loading ? (
          <div style={{ padding: "32px 0", textAlign: "center", color: "var(--muted)" }}>
            Loading driver profile and verification details...
          </div>
        ) : (
          <>
            {/* Driver Identity Header */}
            <div className="booking-driver-head">
              <div className={`pv-avatar ${match.driver.avatar_tone}`}>
                {match.driver.profile_picture ? (
                  <img
                    src={match.driver.profile_picture}
                    alt={profile?.full_name ?? match.driver.full_name}
                    style={{ width: "100%", height: "100%", borderRadius: "50%", objectFit: "cover" }}
                  />
                ) : (
                  profile?.initials ?? match.driver.initials
                )}
              </div>
              <div style={{ flex: 1, minWidth: 0 }}>
                <div className="pv-name-row">
                  <h2 style={{ margin: 0, fontSize: "22px" }}>
                    {profile?.full_name ?? match.driver.full_name}
                  </h2>
                  {(profile?.driver_verification_status === "verified" ||
                    match.driver.is_verified) && (
                    <span className="verify-badge driver">
                      <Icon name="shield" size={12} /> Verified Driver
                    </span>
                  )}
                  {profile?.student_verification_status === "verified" && (
                    <span className="verify-badge student">Verified Student</span>
                  )}
                </div>
                <p className="pv-meta" style={{ margin: "4px 0" }}>
                  {profile?.campus_name ?? match.driver.campus_name}
                  {profile?.department ? ` · ${profile.department}` : ""}
                  {profile?.profession ? ` · ${profile.profession.replace("_", " ")}` : ""}
                </p>
                <div className="booking-contact-row">
                  <span>Email: <strong>{profile?.email || "Not provided"}</strong></span>
                  <span>•</span>
                  <span>Phone: <strong>{profile?.phone || "Not provided"}</strong></span>
                </div>
              </div>
            </div>

            {/* Trust, History & Vehicle Grid */}
            <div className="booking-info-grid">
              <div className="booking-info-box">
                <span>COMPLETED RIDES</span>
                <strong>{profile?.completed_rides_count ?? match.driver.shared_trips_count}</strong>
                <small>Verified platform trips</small>
              </div>
              <div className="booking-info-box">
                <span>DRIVER RATING</span>
                <strong>
                  {profile && profile.rating_count > 0
                    ? `${profile.rating_avg.toFixed(1)} / 5.0`
                    : "New Driver"}
                </strong>
                <small>{profile?.rating_count ?? 0} passenger reviews</small>
              </div>
              <div className="booking-info-box">
                <span>VEHICLE DETAILS</span>
                <strong>
                  {defaultVehicle
                    ? `${defaultVehicle.label} (${defaultVehicle.vehicle_type.toUpperCase()})`
                    : `${match.vehicle_type.toUpperCase()}`}
                </strong>
                <small>
                  {defaultVehicle?.registration_number
                    ? `Reg: ${defaultVehicle.registration_number}`
                    : match.has_ac
                      ? "Air conditioned"
                      : "Standard"}
                </small>
              </div>
            </div>

            {/* Previous Passenger Reviews */}
            <div className="booking-reviews-section">
              <span className="booking-section-label">PASSENGER REVIEWS</span>
              {!profile?.feedbacks || profile.feedbacks.length === 0 ? (
                <p className="pv-subcopy" style={{ margin: "6px 0 0" }}>
                  No passenger reviews yet for this driver.
                </p>
              ) : (
                <div className="booking-reviews-list">
                  {profile.feedbacks.slice(0, 4).map((fb) => (
                    <article key={fb.id} className="booking-review-item">
                      <div>
                        <strong>{fb.passenger_name}</strong>
                        <span>Rating: {fb.rating}/5</span>
                      </div>
                      {fb.comment && <p>{fb.comment}</p>}
                    </article>
                  ))}
                </div>
              )}
            </div>

            {/* Transparent Fare & Booking Summary */}
            <div className="booking-fare-card">
              <div className="booking-fare-top">
                <div>
                  <span className="booking-section-label">ROUTE &amp; FARE BREAKDOWN</span>
                  <strong>
                    {pickupName} → {dropoffName}
                  </strong>
                  <small>
                    Departs {match.departure_label} · +{match.detour_km.toFixed(1)} km detour ·
                    Published {formatPublishedAgo(match.created_at)}
                  </small>
                </div>
                <div className="booking-seat-picker">
                  <small>SEATS</small>
                  <select
                    value={seatsRequested}
                    onChange={(e) => setSeatsRequested(Number(e.target.value))}
                    aria-label="Seats to book"
                  >
                    {Array.from(
                      { length: Math.min(4, Math.max(1, match.available_seats)) },
                      (_, i) => i + 1
                    ).map((n) => (
                      <option key={n} value={n}>
                        {n} {n === 1 ? "seat" : "seats"}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="booking-fare-rows">
                {match.pricing_breakdown && (
                  <>
                    <div>
                      <span>
                        Dynamic Pricing ({match.vehicle_type.toUpperCase()} ·{" "}
                        {match.pricing_breakdown.distance_km} km)
                      </span>
                      <span>
                        Rs {match.pricing_breakdown.base_fare_inr} base + Rs{" "}
                        {match.pricing_breakdown.per_km_rate_inr}/km
                      </span>
                    </div>
                    <div>
                      <span>
                        Terrain ({match.pricing_breakdown.terrain_type.replace("_", " ")}) · Weather (
                        {match.pricing_breakdown.weather_condition.replace("_", " ")})
                      </span>
                      <span>
                        ×{match.pricing_breakdown.terrain_multiplier} · ×
                        {match.pricing_breakdown.weather_multiplier}
                      </span>
                    </div>
                  </>
                )}
                <div>
                  <span>Fare per seat</span>
                  <span>₹{Math.round(farePerSeat)}</span>
                </div>
                <div>
                  <span>Platform / hidden fees</span>
                  <span>₹0 (No hidden charges)</span>
                </div>
                <div className="booking-fare-total">
                  <strong>Total Payable Fare</strong>
                  <strong>₹{Math.round(totalFare)}</strong>
                </div>
              </div>
              <p className="booking-cancel-policy">
                Cancellation Policy: Cancelling within 15 min of departure or after 2.5+ km
                traveled incurs a convenience fee (Rs 25 or 20% of fare).
              </p>
            </div>

            <div className="fb-actions" style={{ marginTop: "16px" }}>
              <Button variant="secondary" onClick={onClose}>
                Cancel
              </Button>
              <Button
                disabled={alreadyRequested || submitting}
                onClick={() => void handleBook()}
              >
                {alreadyRequested
                  ? "Already Requested"
                  : submitting
                    ? "Confirming..."
                    : `Confirm Booking · ₹${Math.round(totalFare)}`}
              </Button>
            </div>
          </>
        )}
      </section>
    </div>
  );
}
