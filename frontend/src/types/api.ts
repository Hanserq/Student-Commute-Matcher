export interface VehicleOut {
  id: string;
  vehicle_type: "car" | "bike";
  label: string;
  registration_number?: string | null;
  total_passenger_capacity: number;
  has_ac: boolean;
  is_default: boolean;
}

export interface CommutePreferenceOut {
  default_origin: string;
  origin_landmark: string;
  origin_lat: number;
  origin_lng: number;
  default_destination: string;
  dest_gate: string;
  dest_lat: number;
  dest_lng: number;
  default_departure_time: string;
  max_detour_km: number;
  pickup_flexibility_min: number;
}

export interface UserOut {
  id: string;
  firebase_uid: string | null;
  full_name: string;
  initials: string;
  email: string | null;
  phone: string | null;
  campus_name: string;
  home_area: string;
  is_verified: boolean;
  auth_provider: string;
  avatar_tone: string;
  profile_picture?: string | null;
  shared_trips_count: number;
  department?: string | null;
  academic_year?: string | null;
  bio?: string | null;
  profession: "student" | "faculty" | "local_driver" | "driver";
  role?: string;
  student_id_number?: string | null;
  student_id_image_path?: string | null;
  student_verification_status: "unverified" | "pending" | "verified" | "rejected";
  student_rejection_reason?: string | null;
  driving_license_number?: string | null;
  driver_license_image_path?: string | null;
  vehicle_rc_image_path?: string | null;
  driver_verification_status: "unverified" | "pending" | "verified" | "rejected";
  driver_rejection_reason?: string | null;
  is_suspended: boolean;
  is_banned: boolean;
  suspension_reason?: string | null;
  negative_report_count: number;
  rating_avg: number;
  rating_count: number;
  wallet_balance_inr?: string | number;
  pending_dues_inr?: string | number;
  commute_preference: CommutePreferenceOut | null;
  vehicles: VehicleOut[];
}

export interface FeedbackOut {
  id: string;
  trip_id: string;
  driver_id: string;
  passenger_id: string;
  passenger_name: string;
  passenger_initials: string;
  rating: number;
  comment: string;
  is_negative_report: boolean;
  report_reason: string | null;
  created_at: string;
}

export interface DriverProfileOut {
  id: string;
  full_name: string;
  initials: string;
  email?: string | null;
  phone?: string | null;
  bio?: string | null;
  profession?: string;
  campus_name: string;
  department: string | null;
  academic_year: string | null;
  student_verification_status: string;
  driver_verification_status: string;
  is_suspended: boolean;
  is_banned: boolean;
  rating_avg: number;
  rating_count: number;
  negative_report_count: number;
  shared_trips_count: number;
  completed_rides_count?: number;
  vehicles?: VehicleOut[];
  feedbacks: FeedbackOut[];
}

export interface DriverSummary {
  id: string;
  full_name: string;
  initials: string;
  campus_name: string;
  is_verified: boolean;
  avatar_tone: string;
  profile_picture?: string | null;
  email?: string | null;
  phone?: string | null;
  driver_verification_status?: string;
  student_verification_status?: string;
  vehicle_label?: string | null;
  vehicle_registration?: string | null;
  vehicle_type?: string | null;
  has_ac?: boolean | null;
  shared_trips_count: number;
}

export interface MatchCardOut {
  trip_id: string;
  driver: DriverSummary;
  origin_name: string;
  destination_name: string;
  departure_at: string;
  departure_label: string;
  match_score: number;
  route_overlap_pct: number;
  time_compatibility_pct: number;
  time_diff_minutes: number;
  detour_km: number;
  available_seats: number;
  total_seats: number;
  has_ac: boolean;
  vehicle_type: "car" | "bike";
  fare_inr: string | number;
  pricing_breakdown?: PricingBreakdownOut | null;
  estimated_saving_inr: string | number;
  explanation: string;
  created_at?: string;
}

export interface QuickImpactOut {
  saved_today_inr: string | number;
  co2_avoided_kg: number;
  shared_seats: number;
  top_percentile: number;
}

export interface HomeDashboardOut {
  greeting_name: string;
  origin_name: string;
  origin_landmark: string;
  destination_name: string;
  destination_gate: string;
  departure_time: string;
  top_match: MatchCardOut | null;
  quick_impact: QuickImpactOut;
  unread_notifications: number;
}

export interface PassengerChip {
  id: string;
  full_name: string;
  initials: string;
  status: string;
  email?: string | null;
  phone?: string | null;
  profile_picture?: string | null;
  seats_requested?: number;
  pickup_name?: string | null;
}

export interface TripTimelineItem {
  id: string;
  role: "driver" | "passenger";
  driver: DriverSummary;
  origin_name: string;
  origin_landmark: string;
  destination_name: string;
  destination_gate: string;
  departure_at: string;
  total_seats: number;
  available_seats: number;
  max_detour_km?: number;
  pickup_flexibility_min?: number;
  vehicle_type: string;
  has_ac: boolean;
  is_paused?: boolean;
  status: string;
  request_id: string | null;
  request_status: string | null;
  pickup_name?: string | null;
  dropoff_name?: string | null;
  seats_requested?: number;
  total_fare_inr?: string | number | null;
  has_feedback?: boolean;
  match_score: number | null;
  estimated_saving_inr: string | number;
  estimated_co2_kg: number;
  fare_inr?: string | number;
  pricing_breakdown?: PricingBreakdownOut | null;
  distance_traveled_km?: number;
  created_at?: string;
  passengers: PassengerChip[];
}

export interface TripsListResponse {
  upcoming: TripTimelineItem[];
  active: TripTimelineItem[];
  completed: TripTimelineItem[];
  cancelled: TripTimelineItem[];
}

export interface IncomingRideRequestItem {
  id: string;
  trip_id: string;
  requester_name: string;
  requester_initials: string;
  requester_tone: "green" | "sand" | "blue";
  requester_profile_picture?: string | null;
  requester_email?: string | null;
  requester_phone?: string | null;
  campus_name: string;
  shared_trips_count: number;
  pickup_name: string;
  detour_km: number;
  route_overlap_pct: number;
  match_score: number;
  seats_requested: number;
  status: string;
  estimated_saving_inr: string | number;
  created_at: string;
}

export interface IncomingRequestsResponse {
  offered_rides: TripTimelineItem[];
  requests: IncomingRideRequestItem[];
}

export interface RebalanceCandidate {
  trip_id: string;
  driver_name: string;
  driver_initials: string;
  avatar_tone: string;
  vehicle_type: string;
  departure_at: string;
  departure_label: string;
  available_seats: number;
  match_score: number;
  detour_km: number;
}

export interface RebalanceEventOut {
  id: string;
  cancelled_trip_id: string;
  passenger_id: string;
  selected_trip_id: string | null;
  candidates: RebalanceCandidate[];
  total_affected_passengers: number;
  reassigned_passengers: number;
  status: string;
  created_at: string;
}

export interface WeeklySavingPoint {
  label: string;
  amount_inr: string | number;
  height_pct: number;
}

export interface ImpactSummaryOut {
  total_saved_inr: string | number;
  month_delta_pct: number;
  this_week_saved_inr: string | number;
  shared_trips_total: number;
  shared_trips_month: number;
  co2_avoided_kg: number;
  planted_trees_equiv: number;
  shared_seats_total: number;
  seat_utilization_pct: number;
  distance_avoided_km: number;
  weekly_series: WeeklySavingPoint[];
}

export interface CommunityImpactOut {
  campus_name: string;
  total_saved_inr: string | number;
  shared_trips: number;
  co2_avoided_kg: number;
}

export interface NotificationOut {
  id: string;
  kind: string;
  title: string;
  body: string;
  payload: Record<string, unknown>;
  is_read: boolean;
  created_at: string;
}

export interface TripCreatePayload {
  origin_name: string;
  origin_landmark: string;
  origin_lat?: number;
  origin_lng?: number;
  destination_name: string;
  destination_gate: string;
  dest_lat?: number;
  dest_lng?: number;
  departure_at: string;
  vehicle_type: "car" | "bike";
  total_seats: number;
  max_detour_km: number;
  pickup_flexibility_min: number;
  has_ac: boolean;
  terrain_override?: TerrainType | null;
  weather_override?: WeatherCondition | null;
  fare_inr?: number;
}

export type TerrainType = "plain" | "semi_hilly" | "hilly" | "steep_mountain";
export type WeatherCondition = "clear" | "cloudy" | "fog" | "rain" | "heavy_rain";

export interface PricingBreakdownOut {
  vehicle_type: "car" | "bike";
  distance_km: number;
  distance_tier: "short" | "medium" | "long";
  base_fare_inr: string | number;
  per_km_rate_inr: string | number;
  ac_surcharge_inr: string | number;
  terrain_type: TerrainType;
  terrain_multiplier: string | number;
  weather_condition: WeatherCondition;
  weather_multiplier: string | number;
  weather_source: "live" | "selected" | "fallback";
  recommended_fare_inr: string | number;
  min_allowed_fare_inr: string | number;
  max_allowed_fare_inr: string | number;
  formula_summary: string;
}

export interface WalletTransactionOut {
  id: string;
  user_id: string;
  type:
    | "topup"
    | "security_hold"
    | "cancellation_fee_debit"
    | "cancellation_compensation_credit"
    | "admin_adjustment"
    | "passenger_due"
    | "dues_settlement";
  amount_inr: string | number;
  balance_after_inr: string | number;
  trip_id: string | null;
  ride_request_id: string | null;
  reason: string;
  created_at: string;
}

export interface WalletSummaryOut {
  user_id: string;
  wallet_balance_inr: string | number;
  minimum_security_inr: string | number;
  is_security_met: boolean;
  pending_dues_inr: string | number;
  total_fees_deducted_inr: string | number;
  total_compensation_earned_inr: string | number;
  transactions: WalletTransactionOut[];
}

export interface CancellationPreviewOut {
  will_charge_fee: boolean;
  fee_inr: string | number;
  trigger_reason: string | null;
  minutes_until_departure: number;
  distance_traveled_km: number;
  rejector_role: "driver" | "passenger";
  policy_summary: string;
}

export interface AdminWalletUserOut {
  user_id: string;
  full_name: string;
  email: string | null;
  profession: string;
  driver_verification_status: string;
  wallet_balance_inr: string | number;
  is_security_met: boolean;
  pending_dues_inr: string | number;
}

export interface AdminWalletOverviewOut {
  minimum_security_inr: string | number;
  total_security_held_inr: string | number;
  total_convenience_fees_inr: string | number;
  total_pending_dues_inr: string | number;
  wallets: AdminWalletUserOut[];
  recent_transactions: WalletTransactionOut[];
}


export interface AdminActivityItem {
  id: string;
  kind: string;
  title: string;
  subtitle: string;
  timestamp: string;
}

export interface AdminOverviewOut {
  total_users: number;
  pending_verifications: number;
  verified_drivers: number;
  flagged_drivers: number;
  suspended_or_banned: number;
  total_trips: number;
  upcoming_trips: number;
  active_trips: number;
  completed_trips: number;
  cancelled_trips: number;
  total_bookings: number;
  confirmed_bookings: number;
  pending_bookings: number;
  total_feedbacks: number;
  negative_reports: number;
  average_rating: number;
  total_fare_volume_inr: string | number;
  total_wallet_security_inr?: string | number;
  total_convenience_fees_inr?: string | number;
  recent_activities: AdminActivityItem[];
}

export interface AdminTripOut {
  id: string;
  driver_id: string;
  driver_name: string;
  driver_email: string | null;
  driver_verified: boolean;
  origin_name: string;
  destination_name: string;
  departure_at: string;
  vehicle_type: string;
  total_seats: number;
  available_seats: number;
  fare_inr: string | number;
  has_ac: boolean;
  status: string;
  bookings_count: number;
  created_at: string;
}

export interface AdminBookingOut {
  id: string;
  trip_id: string;
  passenger_id: string;
  passenger_name: string;
  passenger_email: string | null;
  driver_id: string;
  driver_name: string;
  origin_name: string;
  destination_name: string;
  pickup_name: string;
  dropoff_name: string;
  seats_requested: number;
  fare_inr: string | number;
  total_fare_inr: string | number;
  status: string;
  trip_status: string;
  created_at: string;
}

export interface AdminFeedbackItemOut {
  id: string;
  trip_id: string;
  driver_id: string;
  driver_name: string;
  driver_negative_reports: number;
  driver_is_suspended: boolean;
  driver_is_banned: boolean;
  passenger_id: string;
  passenger_name: string;
  passenger_initials: string;
  rating: number;
  comment: string;
  is_negative_report: boolean;
  report_reason: string | null;
  created_at: string;
}
