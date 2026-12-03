import {
  clearAllApiCache,
  invalidateCacheTags,
  setCacheScope,
  swrFetch,
} from "../lib/cache";
import { getFreshAuthToken, stripOuterQuotes } from "../lib/firebase";
import type {
  AdminBookingOut,
  AdminFeedbackItemOut,
  AdminOverviewOut,
  AdminTripOut,
  AdminWalletOverviewOut,
  AdminWalletUserOut,
  CancellationPreviewOut,
  CommutePreferenceOut,
  CommunityImpactOut,
  DriverProfileOut,
  FeedbackOut,
  HomeDashboardOut,
  ImpactSummaryOut,
  IncomingRequestsResponse,
  MatchCardOut,
  NotificationOut,
  PricingBreakdownOut,
  RebalanceEventOut,
  TerrainType,
  TripCreatePayload,
  TripsListResponse,
  TripTimelineItem,
  UserOut,
  WalletSummaryOut,
  WeatherCondition,
} from "../types/api";

const API_BASE = (
  stripOuterQuotes(import.meta.env.VITE_API_BASE_URL) || "/api/v1"
).replace(/\/$/, "");
export const API_ORIGIN = API_BASE.replace(/\/api\/v1$/, "");

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function apiFetchWithMeta<T>(
  path: string,
  init: RequestInit = {},
  etag?: string
): Promise<{ data: T; etag?: string; notModified?: boolean }> {
  const token = await getFreshAuthToken();
  const headers = new Headers(init.headers);
  if (!headers.has("Content-Type") && init.body && !(init.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  if (etag) {
    headers.set("If-None-Match", etag);
  }

  const response = await fetch(`${API_BASE}${path}`, {
    cache: init.cache ?? "no-store",
    ...init,
    headers,
  });

  if (response.status === 304) {
    return {
      data: undefined as T,
      etag: response.headers.get("ETag") ?? etag,
      notModified: true,
    };
  }

  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    try {
      const body = await response.json();
      if (body?.detail) {
        message = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
      }
    } catch {
      // Ignore JSON parse failure
    }
    throw new ApiError(message, response.status);
  }

  if (response.status === 204) {
    return {
      data: undefined as T,
      etag: response.headers.get("ETag") ?? undefined,
    };
  }

  const data = (await response.json()) as T;
  return {
    data,
    etag: response.headers.get("ETag") ?? undefined,
  };
}

async function apiFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const res = await apiFetchWithMeta<T>(path, init);
  return res.data;
}

export function resetClientCache(): void {
  clearAllApiCache();
  setCacheScope("anon");
}

export const api = {
  syncSession: async (payload?: { full_name?: string; campus_name?: string; home_area?: string }) => {
    const user = await apiFetch<UserOut>("/auth/session", {
      method: "POST",
      body: JSON.stringify(payload ?? {}),
    });
    setCacheScope(user.id);
    invalidateCacheTags(["me"]);
    return user;
  },

  getMe: async (force = false) => {
    const user = await swrFetch<UserOut>(
      "auth:me",
      (etag) => apiFetchWithMeta<UserOut>("/auth/me", {}, etag),
      { freshMs: 120_000, staleMs: 480_000, tags: ["me"], force }
    );
    setCacheScope(user.id);
    return user;
  },

  updateProfile: async (payload: {
    full_name?: string;
    email?: string;
    phone?: string;
    campus_name?: string;
    home_area?: string;
    department?: string;
    academic_year?: string;
    bio?: string;
    profession?: string;
  }) => {
    const updated = await apiFetch<UserOut>("/users/me", {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
    invalidateCacheTags(["me", "home"]);
    return updated;
  },

  updatePreferences: async (payload: {
    default_origin: string;
    origin_landmark?: string;
    origin_lat?: number;
    origin_lng?: number;
    default_destination: string;
    dest_gate?: string;
    dest_lat?: number;
    dest_lng?: number;
    default_departure_time: string;
    max_detour_km?: number;
    pickup_flexibility_min?: number;
  }) => {
    const pref = await apiFetch<CommutePreferenceOut>("/users/me/preferences", {
      method: "PUT",
      body: JSON.stringify(payload),
    });
    invalidateCacheTags(["me", "home", "matches"]);
    return pref;
  },

  submitStudentVerification: async (formData: FormData) => {
    const updated = await apiFetch<UserOut>("/users/me/student-verification", {
      method: "POST",
      body: formData,
    });
    invalidateCacheTags(["me"]);
    return updated;
  },

  submitDriverVerification: async (formData: FormData) => {
    const updated = await apiFetch<UserOut>("/users/me/driver-verification", {
      method: "POST",
      body: formData,
    });
    invalidateCacheTags(["me"]);
    return updated;
  },

  getDriverProfile: (driverId: string, force = false) =>
    swrFetch<DriverProfileOut>(
      `driver-profile:${driverId}`,
      (etag) => apiFetchWithMeta<DriverProfileOut>(`/users/${driverId}/driver-profile`, {}, etag),
      { freshMs: 120_000, staleMs: 300_000, tags: [`driver:${driverId}`], force }
    ),

  submitFeedback: async (payload: {
    trip_id: string;
    rating: number;
    comment: string;
    is_negative_report: boolean;
    report_reason?: string;
  }) => {
    const res = await apiFetch<FeedbackOut>("/feedback", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    invalidateCacheTags(["trips", `driver:${res.driver_id}`]);
    return res;
  },

  adminOverview: () => apiFetch<AdminOverviewOut>("/admin/overview"),

  adminListUsers: (
    filterBy: "all" | "pending" | "flagged" | "verified" | "suspended" = "all",
    q = "",
    sortBy: "newest" | "name" | "reports" | "rating" = "newest"
  ) => {
    const params = new URLSearchParams({ filter_by: filterBy, sort_by: sortBy });
    if (q.trim()) params.set("q", q.trim());
    return apiFetch<UserOut[]>(`/admin/users?${params.toString()}`);
  },

  adminListTrips: (
    statusFilter: "all" | "upcoming" | "active" | "completed" | "cancelled" = "all",
    q = ""
  ) => {
    const params = new URLSearchParams({ status_filter: statusFilter });
    if (q.trim()) params.set("q", q.trim());
    return apiFetch<AdminTripOut[]>(`/admin/trips?${params.toString()}`);
  },

  adminUpdateTrip: (
    tripId: string,
    payload: {
      origin_name?: string;
      destination_name?: string;
      fare_inr?: number;
      total_seats?: number;
      available_seats?: number;
      status?: "upcoming" | "active" | "completed" | "cancelled";
    }
  ) =>
    apiFetch<AdminTripOut>(`/admin/trips/${tripId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  adminDeleteTrip: (tripId: string) =>
    apiFetch<void>(`/admin/trips/${tripId}`, { method: "DELETE" }),

  adminListBookings: (
    statusFilter: "all" | "requested" | "confirmed" | "declined" | "cancelled" | "completed" = "all",
    q = ""
  ) => {
    const params = new URLSearchParams({ status_filter: statusFilter });
    if (q.trim()) params.set("q", q.trim());
    return apiFetch<AdminBookingOut[]>(`/admin/bookings?${params.toString()}`);
  },

  adminUpdateBookingStatus: (
    requestId: string,
    status: "requested" | "confirmed" | "declined" | "cancelled" | "completed"
  ) =>
    apiFetch<{ id: string; status: string }>(`/admin/bookings/${requestId}`, {
      method: "PATCH",
      body: JSON.stringify({ status }),
    }),

  adminListAllFeedback: (onlyNegative = false) =>
    apiFetch<AdminFeedbackItemOut[]>(`/admin/feedback?only_negative=${onlyNegative}`),

  adminListWallets: () => apiFetch<AdminWalletOverviewOut>("/admin/wallets"),

  adminAdjustWallet: (userId: string, amount_inr: number, reason: string) =>
    apiFetch<AdminWalletUserOut>(`/admin/wallets/${userId}/adjust`, {
      method: "POST",
      body: JSON.stringify({ amount_inr, reason }),
    }),

  adminVerifyStudent: async (userId: string, decision: "verified" | "rejected", reason?: string) => {
    const res = await apiFetch<UserOut>(`/admin/users/${userId}/verify-student`, {
      method: "POST",
      body: JSON.stringify({ decision, reason }),
    });
    invalidateCacheTags(["me", `driver:${userId}`, "matches", "trips"]);
    return res;
  },

  adminVerifyDriver: async (userId: string, decision: "verified" | "rejected", reason?: string) => {
    const res = await apiFetch<UserOut>(`/admin/users/${userId}/verify-driver`, {
      method: "POST",
      body: JSON.stringify({ decision, reason }),
    });
    invalidateCacheTags(["me", `driver:${userId}`, "matches", "trips"]);
    return res;
  },

  adminGetUserFeedback: (userId: string) =>
    apiFetch<FeedbackOut[]>(`/admin/users/${userId}/feedback`),

  adminModerateDriver: async (
    userId: string,
    action: "suspend" | "ban" | "reinstate",
    reason?: string
  ) => {
    const res = await apiFetch<UserOut>(`/admin/users/${userId}/moderation`, {
      method: "POST",
      body: JSON.stringify({ action, reason }),
    });
    invalidateCacheTags(["me", `driver:${userId}`, "matches", "trips"]);
    return res;
  },

  getHomeDashboard: (force = true) =>
    swrFetch<HomeDashboardOut>(
      "dashboard:home",
      (etag) => apiFetchWithMeta<HomeDashboardOut>("/dashboard/home", {}, etag),
      { freshMs: 0, staleMs: 0, tags: ["home"], force }
    ),

  searchMatches: (
    params: {
      origin: string;
      destination: string;
      originLat?: number;
      originLng?: number;
      destLat?: number;
      destLng?: number;
      departureAt?: string;
      maxDetourKm?: number;
      acOnly?: boolean;
      showAll?: boolean;
    },
    force = true
  ) => {
    const query = new URLSearchParams({
      origin: params.origin,
      destination: params.destination,
    });
    if (params.originLat !== undefined) query.set("origin_lat", params.originLat.toFixed(4));
    if (params.originLng !== undefined) query.set("origin_lng", params.originLng.toFixed(4));
    if (params.destLat !== undefined) query.set("dest_lat", params.destLat.toFixed(4));
    if (params.destLng !== undefined) query.set("dest_lng", params.destLng.toFixed(4));
    if (params.departureAt) query.set("departure_at", params.departureAt);
    if (params.maxDetourKm !== undefined) query.set("max_detour_km", String(params.maxDetourKm));
    if (params.acOnly) query.set("ac_only", "true");
    if (params.showAll) query.set("show_all", "true");
    const qs = query.toString();
    return swrFetch<MatchCardOut[]>(
      `matches:${qs}`,
      (etag) => apiFetchWithMeta<MatchCardOut[]>(`/matches/search?${qs}`, {}, etag),
      { freshMs: 0, staleMs: 0, tags: ["matches"], force }
    );
  },

  createTrip: async (payload: TripCreatePayload) => {
    const created = await apiFetch<TripTimelineItem>("/trips", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    invalidateCacheTags(["home", "matches", "trips", "requests"]);
    return created;
  },

  getMyTrips: (force = true) =>
    swrFetch<TripsListResponse>(
      "trips:my",
      (etag) => apiFetchWithMeta<TripsListResponse>("/trips/my", {}, etag),
      { freshMs: 0, staleMs: 0, tags: ["trips"], force }
    ),

  startTrip: async (tripId: string) => {
    const res = await apiFetch<{ id: string; status: string }>(`/trips/${tripId}/start`, {
      method: "POST",
    });
    invalidateCacheTags(["trips", "requests", "home"]);
    return res;
  },

  toggleTripPause: async (tripId: string) => {
    const res = await apiFetch<{ id: string; is_paused: boolean }>(`/trips/${tripId}/pause`, {
      method: "POST",
    });
    invalidateCacheTags(["trips", "requests", "matches", "home"]);
    return res;
  },

  cancelTrip: async (tripId: string) => {
    const events = await apiFetch<RebalanceEventOut[]>(`/trips/${tripId}/cancel`, {
      method: "POST",
    });
    invalidateCacheTags(["trips", "requests", "matches", "home", "notifications"]);
    return events;
  },

  completeTrip: async (tripId: string) => {
    const res = await apiFetch<{ id: string; status: string }>(`/trips/${tripId}/complete`, {
      method: "POST",
    });
    invalidateCacheTags(["trips", "requests", "home", "impact", "me"]);
    return res;
  },

  recordTripProgress: async (tripId: string, distance_traveled_km: number) => {
    const res = await apiFetch<{ id: string; status: string; distance_traveled_km: number }>(
      `/trips/${tripId}/progress`,
      {
        method: "POST",
        body: JSON.stringify({ distance_traveled_km }),
      }
    );
    invalidateCacheTags(["trips", "requests"]);
    return res;
  },

  getPricingQuote: (payload: {
    origin_lat: number;
    origin_lng: number;
    dest_lat: number;
    dest_lng: number;
    vehicle_type: "car" | "bike";
    has_ac: boolean;
    terrain_override?: TerrainType | null;
    weather_override?: WeatherCondition | null;
  }) =>
    apiFetch<PricingBreakdownOut>("/pricing/quote", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getMyWallet: () => apiFetch<WalletSummaryOut>("/wallet/me"),

  topupWallet: async (
    amount_inr: number,
    payment_method: "upi" | "card" | "netbanking" = "upi"
  ) => {
    const res = await apiFetch<WalletSummaryOut>("/wallet/topup", {
      method: "POST",
      body: JSON.stringify({ amount_inr, payment_method }),
    });
    invalidateCacheTags(["me"]);
    return res;
  },

  getCancellationPreview: (tripId: string, requestId?: string) => {
    const params = new URLSearchParams({ trip_id: tripId });
    if (requestId) params.set("request_id", requestId);
    return apiFetch<CancellationPreviewOut>(`/wallet/cancellation-preview?${params.toString()}`);
  },

  requestRide: async (payload: {
    trip_id: string;
    pickup_name: string;
    pickup_lat?: number;
    pickup_lng?: number;
    dropoff_name: string;
    seats_requested?: number;
  }) => {
    const res = await apiFetch<{ id: string; status: string }>("/ride-requests", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    invalidateCacheTags(["trips", "matches", "home", "requests"]);
    return res;
  },

  getIncomingRequests: (force = true) =>
    swrFetch<IncomingRequestsResponse>(
      "requests:incoming",
      (etag) => apiFetchWithMeta<IncomingRequestsResponse>("/ride-requests/incoming", {}, etag),
      { freshMs: 0, staleMs: 0, tags: ["requests"], force }
    ),

  acceptRideRequest: async (requestId: string) => {
    const res = await apiFetch<{ id: string; status: string }>(`/ride-requests/${requestId}/accept`, {
      method: "POST",
    });
    invalidateCacheTags(["trips", "requests", "matches", "home"]);
    return res;
  },

  declineRideRequest: async (requestId: string) => {
    const res = await apiFetch<{ id: string; status: string }>(`/ride-requests/${requestId}/decline`, {
      method: "POST",
    });
    invalidateCacheTags(["trips", "requests", "matches", "home"]);
    return res;
  },

  reopenRideRequest: async (requestId: string) => {
    const res = await apiFetch<{ id: string; status: string }>(`/ride-requests/${requestId}/reopen`, {
      method: "POST",
    });
    invalidateCacheTags(["trips", "requests", "matches", "home"]);
    return res;
  },

  cancelRideRequest: async (requestId: string) => {
    const res = await apiFetch<{ id: string; status: string }>(`/ride-requests/${requestId}/cancel`, {
      method: "POST",
    });
    invalidateCacheTags(["trips", "requests", "matches", "home"]);
    return res;
  },

  getRebalanceEvents: (force = true) =>
    swrFetch<RebalanceEventOut[]>(
      "rebalance:events",
      (etag) => apiFetchWithMeta<RebalanceEventOut[]>("/rebalance/events", {}, etag),
      { freshMs: 0, staleMs: 0, tags: ["notifications"], force }
    ),

  acceptRebalanceEvent: async (eventId: string, selectedTripId: string) => {
    const res = await apiFetch<RebalanceEventOut>(`/rebalance/events/${eventId}/accept`, {
      method: "POST",
      body: JSON.stringify({ selected_trip_id: selectedTripId }),
    });
    invalidateCacheTags(["notifications", "trips", "matches", "home"]);
    return res;
  },

  getNotifications: (force = true) =>
    swrFetch<NotificationOut[]>(
      "rebalance:notifications",
      (etag) => apiFetchWithMeta<NotificationOut[]>("/rebalance/notifications", {}, etag),
      { freshMs: 0, staleMs: 0, tags: ["notifications"], force }
    ),

  markNotificationsRead: async () => {
    const res = await apiFetch<{ marked_read: number }>("/rebalance/notifications/read", {
      method: "POST",
    });
    invalidateCacheTags(["notifications", "home"]);
    return res;
  },

  getImpactSummary: (weeks = 8, force = false) =>
    swrFetch<ImpactSummaryOut>(
      `impact:summary:${weeks}`,
      (etag) => apiFetchWithMeta<ImpactSummaryOut>(`/impact/summary?weeks=${weeks}`, {}, etag),
      { freshMs: 120_000, staleMs: 480_000, tags: ["impact"], force }
    ),

  getCommunityImpact: (campus = "RBU Campus", force = false) =>
    swrFetch<CommunityImpactOut>(
      `impact:community:${campus}`,
      (etag) =>
        apiFetchWithMeta<CommunityImpactOut>(
          `/impact/community?campus=${encodeURIComponent(campus)}`,
          {},
          etag
        ),
      { freshMs: 300_000, staleMs: 600_000, tags: ["impact"], force }
    ),
};
