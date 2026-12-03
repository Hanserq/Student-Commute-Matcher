import { useCallback, useEffect, useRef, useState } from "react";
import { API_ORIGIN, api } from "../api/client";
import type {
  AdminBookingOut,
  AdminFeedbackItemOut,
  AdminOverviewOut,
  AdminTripOut,
  AdminWalletOverviewOut,
  AdminWalletUserOut,
  FeedbackOut,
  UserOut,
} from "../types/api";
import ConfirmDialog from "./ConfirmDialog";
import { Button, Icon } from "./ui";

interface AdminDashboardProps {
  backendConnected: boolean;
  currentUser: UserOut;
  onUserUpdated: (user: UserOut) => void;
  onNotify: (msg: string) => void;
}

type AdminSection = "overview" | "users" | "rides" | "bookings" | "wallets" | "feedback";

function resolveDocUrl(path?: string | null): string | null {
  if (!path) return null;
  if (path.startsWith("http") || path.startsWith("blob:") || path.startsWith("data:")) {
    return path;
  }
  return `${API_ORIGIN}${path}`;
}

export default function AdminDashboard({
  backendConnected,
  currentUser,
  onUserUpdated,
  onNotify,
}: AdminDashboardProps) {
  const [section, setSection] = useState<AdminSection>("overview");
  const [overview, setOverview] = useState<AdminOverviewOut | null>(null);

  // Users state
  const [userFilter, setUserFilter] = useState<
    "all" | "pending" | "flagged" | "verified" | "suspended"
  >("all");
  const [userSearch, setUserSearch] = useState("");
  const [userSort, setUserSort] = useState<"newest" | "name" | "reports" | "rating">("newest");
  const [users, setUsers] = useState<UserOut[]>([currentUser]);
  const [userPage, setUserPage] = useState(1);

  // Rides state
  const [tripStatusFilter, setTripStatusFilter] = useState<
    "all" | "upcoming" | "active" | "completed" | "cancelled"
  >("all");
  const [tripSearch, setTripSearch] = useState("");
  const [trips, setTrips] = useState<AdminTripOut[]>([]);
  const [tripPage, setTripPage] = useState(1);
  const [editingTrip, setEditingTrip] = useState<AdminTripOut | null>(null);
  const [editOrigin, setEditOrigin] = useState("");
  const [editDest, setEditDest] = useState("");
  const [editFare, setEditFare] = useState(50);
  const [editTotalSeats, setEditTotalSeats] = useState(3);
  const [editAvailSeats, setEditAvailSeats] = useState(2);
  const [editStatus, setEditStatus] = useState<"upcoming" | "active" | "completed" | "cancelled">(
    "upcoming"
  );

  // Bookings state
  const [bookingStatusFilter, setBookingStatusFilter] = useState<
    "all" | "requested" | "confirmed" | "declined" | "cancelled" | "completed"
  >("all");
  const [bookingSearch, setBookingSearch] = useState("");
  const [bookings, setBookings] = useState<AdminBookingOut[]>([]);
  const [bookingPage, setBookingPage] = useState(1);

  // Feedback state
  const [onlyNegative, setOnlyNegative] = useState(false);
  const [allFeedbacks, setAllFeedbacks] = useState<AdminFeedbackItemOut[]>([]);

  // Wallets state
  const [walletOverview, setWalletOverview] = useState<AdminWalletOverviewOut | null>(null);
  const [adjustTarget, setAdjustTarget] = useState<AdminWalletUserOut | null>(null);
  const [adjustAmount, setAdjustAmount] = useState(100);
  const [adjustReason, setAdjustReason] = useState("");

  // Shared UI state
  const [loading, setLoading] = useState(false);
  const [rejectReasons, setRejectReasons] = useState<Record<string, string>>({});
  const [selectedFeedbackUser, setSelectedFeedbackUser] = useState<UserOut | null>(null);
  const [feedbackHistory, setFeedbackHistory] = useState<FeedbackOut[]>([]);
  const [zoomImage, setZoomImage] = useState<string | null>(null);
  const [confirmState, setConfirmState] = useState<{
    title: string;
    message: string;
    confirmLabel: string;
    danger?: boolean;
    onConfirm: () => Promise<void>;
  } | null>(null);
  const [confirmBusy, setConfirmBusy] = useState(false);
  const [busyKey, setBusyKey] = useState<string | null>(null);

  const PAGE_SIZE = 6;
  const onNotifyRef = useRef(onNotify);
  const currentUserRef = useRef(currentUser);
  useEffect(() => {
    onNotifyRef.current = onNotify;
  }, [onNotify]);
  useEffect(() => {
    currentUserRef.current = currentUser;
  }, [currentUser]);

  const loadSectionData = useCallback(async () => {
    if (!backendConnected) {
      setUsers([currentUserRef.current]);
      return;
    }
    setLoading(true);
    try {
      if (section === "overview") {
        const data = await api.adminOverview();
        setOverview(data);
      } else if (section === "users") {
        const list = await api.adminListUsers(userFilter, userSearch, userSort);
        setUsers(list);
      } else if (section === "rides") {
        const list = await api.adminListTrips(tripStatusFilter, tripSearch);
        setTrips(list);
      } else if (section === "bookings") {
        const list = await api.adminListBookings(bookingStatusFilter, bookingSearch);
        setBookings(list);
      } else if (section === "feedback") {
        const list = await api.adminListAllFeedback(onlyNegative);
        setAllFeedbacks(list);
      } else if (section === "wallets") {
        const w = await api.adminListWallets();
        setWalletOverview(w);
      }
    } catch (err) {
      onNotifyRef.current(err instanceof Error ? err.message : "Could not load admin data");
    } finally {
      setLoading(false);
    }
  }, [
    backendConnected,
    section,
    userFilter,
    userSearch,
    userSort,
    tripStatusFilter,
    tripSearch,
    bookingStatusFilter,
    bookingSearch,
    onlyNegative,
  ]);

  useEffect(() => {
    setUserPage(1);
  }, [userFilter, userSearch, userSort]);

  useEffect(() => {
    setTripPage(1);
  }, [tripStatusFilter, tripSearch]);

  useEffect(() => {
    setBookingPage(1);
  }, [bookingStatusFilter, bookingSearch]);

  useEffect(() => {
    void loadSectionData();
  }, [loadSectionData]);

  const runConfirmed = async () => {
    if (!confirmState) return;
    setConfirmBusy(true);
    try {
      await confirmState.onConfirm();
      setConfirmState(null);
    } catch (err) {
      onNotify(err instanceof Error ? err.message : "Action failed");
    } finally {
      setConfirmBusy(false);
    }
  };

  const handleVerifyStudent = async (userId: string, decision: "verified" | "rejected") => {
    const reason = rejectReasons[`stu-${userId}`];
    const exec = async () => {
      setBusyKey(`stu-${userId}`);
      try {
        if (backendConnected) {
          const updated = await api.adminVerifyStudent(userId, decision, reason);
          setUsers((prev) => prev.map((u) => (u.id === userId ? updated : u)));
          if (updated.id === currentUser.id) onUserUpdated(updated);
          void api.adminOverview().then(setOverview).catch(() => {});
        } else {
          setUsers((prev) =>
            prev.map((u) =>
              u.id === userId
                ? {
                    ...u,
                    student_verification_status: decision,
                    student_rejection_reason:
                      decision === "rejected" ? reason || "Rejected by admin" : null,
                  }
                : u
            )
          );
          if (userId === currentUser.id) {
            onUserUpdated({
              ...currentUser,
              student_verification_status: decision,
              student_rejection_reason: decision === "rejected" ? reason || "Rejected by admin" : null,
            });
          }
        }
        onNotify(`Student verification marked ${decision}`);
      } catch (err) {
        onNotify(err instanceof Error ? err.message : "Could not update student verification");
      } finally {
        setBusyKey(null);
      }
    };
    if (decision === "rejected") {
      setConfirmState({
        title: "Reject Student ID Verification?",
        message: reason
          ? `Rejection reason: "${reason}"`
          : "The student will be notified to re-upload a valid college ID card.",
        confirmLabel: "Reject Student ID",
        danger: true,
        onConfirm: exec,
      });
    } else {
      await exec();
    }
  };

  const handleVerifyDriver = async (userId: string, decision: "verified" | "rejected") => {
    const reason = rejectReasons[`drv-${userId}`];
    const exec = async () => {
      setBusyKey(`drv-${userId}`);
      try {
        if (backendConnected) {
          const updated = await api.adminVerifyDriver(userId, decision, reason);
          setUsers((prev) => prev.map((u) => (u.id === userId ? updated : u)));
          if (updated.id === currentUser.id) onUserUpdated(updated);
          void api.adminOverview().then(setOverview).catch(() => {});
        } else {
          setUsers((prev) =>
            prev.map((u) =>
              u.id === userId
                ? {
                    ...u,
                    driver_verification_status: decision,
                    driver_rejection_reason:
                      decision === "rejected" ? reason || "Rejected by admin" : null,
                  }
                : u
            )
          );
          if (userId === currentUser.id) {
            onUserUpdated({
              ...currentUser,
              driver_verification_status: decision,
              driver_rejection_reason: decision === "rejected" ? reason || "Rejected by admin" : null,
            });
          }
        }
        onNotify(`Driver verification marked ${decision}`);
      } catch (err) {
        onNotify(err instanceof Error ? err.message : "Could not update driver verification");
      } finally {
        setBusyKey(null);
      }
    };
    if (decision === "rejected") {
      setConfirmState({
        title: "Reject Driver Verification?",
        message: reason
          ? `Rejection reason: "${reason}"`
          : "The driver will not be able to offer rides until approved documents are uploaded.",
        confirmLabel: "Reject Driver Docs",
        danger: true,
        onConfirm: exec,
      });
    } else {
      await exec();
    }
  };

  const handleModerate = (
    userId: string,
    fullName: string,
    action: "suspend" | "ban" | "reinstate"
  ) => {
    const reason = rejectReasons[`mod-${userId}`];
    const exec = async () => {
      setBusyKey(`mod-${userId}`);
      try {
        if (backendConnected) {
          const updated = await api.adminModerateDriver(userId, action, reason);
          setUsers((prev) => prev.map((u) => (u.id === userId ? updated : u)));
          if (updated.id === currentUser.id) onUserUpdated(updated);
          if (section === "feedback") {
            const list = await api.adminListAllFeedback(onlyNegative);
            setAllFeedbacks(list);
          }
        }
        onNotify(`${fullName} has been ${action === "reinstate" ? "reinstated" : `${action}ed`}`);
      } catch (err) {
        onNotify(err instanceof Error ? err.message : "Could not update moderation status");
      } finally {
        setBusyKey(null);
      }
    };

    if (action === "reinstate") {
      void exec();
      return;
    }

    setConfirmState({
      title: `${action === "ban" ? "Permanently Ban" : "Suspend"} ${fullName}?`,
      message:
        action === "ban"
          ? "Banned drivers are permanently blocked from offering rides on the platform."
          : "Suspended drivers cannot publish new rides until reinstated by an administrator.",
      confirmLabel: action === "ban" ? "Ban Driver" : "Suspend Driver",
      danger: true,
      onConfirm: exec,
    });
  };

  const openFeedbackHistory = async (target: UserOut) => {
    setSelectedFeedbackUser(target);
    if (!backendConnected) {
      setFeedbackHistory([]);
      return;
    }
    try {
      const list = await api.adminGetUserFeedback(target.id);
      setFeedbackHistory(list);
    } catch {
      setFeedbackHistory([]);
    }
  };

  const openEditTrip = (t: AdminTripOut) => {
    setEditingTrip(t);
    setEditOrigin(t.origin_name);
    setEditDest(t.destination_name);
    setEditFare(Number(t.fare_inr));
    setEditTotalSeats(t.total_seats);
    setEditAvailSeats(t.available_seats);
    setEditStatus(
      (t.status as "upcoming" | "active" | "completed" | "cancelled") || "upcoming"
    );
  };

  const handleSaveTrip = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editingTrip) return;
    try {
      const updated = await api.adminUpdateTrip(editingTrip.id, {
        origin_name: editOrigin.trim(),
        destination_name: editDest.trim(),
        fare_inr: editFare,
        total_seats: editTotalSeats,
        available_seats: Math.min(editAvailSeats, editTotalSeats),
        status: editStatus,
      });
      setTrips((prev) => prev.map((t) => (t.id === updated.id ? updated : t)));
      setEditingTrip(null);
      onNotify("Ride updated successfully");
    } catch (err) {
      onNotify(err instanceof Error ? err.message : "Could not update ride");
    }
  };

  const handleDeleteTrip = (trip: AdminTripOut) => {
    setConfirmState({
      title: `Delete ride ${trip.origin_name} → ${trip.destination_name}?`,
      message:
        "This will permanently delete the ride and mark any active/pending bookings as cancelled.",
      confirmLabel: "Delete Ride",
      danger: true,
      onConfirm: async () => {
        await api.adminDeleteTrip(trip.id);
        setTrips((prev) => prev.filter((t) => t.id !== trip.id));
        onNotify("Ride deleted");
      },
    });
  };

  const handleSaveWalletAdjustment = (e: React.FormEvent) => {
    e.preventDefault();
    if (!adjustTarget || !adjustReason.trim() || adjustAmount === 0) return;
    const targetUser = adjustTarget;
    const amt = adjustAmount;
    const rsn = adjustReason.trim();
    setConfirmState({
      title: `${amt >= 0 ? "Credit" : "Debit"} Rs ${Math.abs(amt)} (${targetUser.full_name})?`,
      message: `Reason: "${rsn}". This will be recorded in the wallet audit ledger.`,
      confirmLabel: amt >= 0 ? "Credit Wallet" : "Debit Wallet",
      danger: amt < 0,
      onConfirm: async () => {
        await api.adminAdjustWallet(targetUser.user_id, amt, rsn);
        const updated = await api.adminListWallets();
        setWalletOverview(updated);
        setAdjustTarget(null);
        setAdjustReason("");
        onNotify(`Adjusted ${targetUser.full_name}'s wallet by Rs ${amt}`);
      },
    });
  };

  const handleBookingStatusChange = async (
    bookingId: string,
    nextStatus: "requested" | "confirmed" | "declined" | "cancelled" | "completed"
  ) => {
    try {
      await api.adminUpdateBookingStatus(bookingId, nextStatus);
      setBookings((prev) =>
        prev.map((b) => (b.id === bookingId ? { ...b, status: nextStatus } : b))
      );
      onNotify(`Booking marked ${nextStatus}`);
    } catch (err) {
      onNotify(err instanceof Error ? err.message : "Could not update booking");
    }
  };

  const pagedUsers = users.slice((userPage - 1) * PAGE_SIZE, userPage * PAGE_SIZE);
  const userTotalPages = Math.max(1, Math.ceil(users.length / PAGE_SIZE));

  const pagedTrips = trips.slice((tripPage - 1) * PAGE_SIZE, tripPage * PAGE_SIZE);
  const tripTotalPages = Math.max(1, Math.ceil(trips.length / PAGE_SIZE));

  const pagedBookings = bookings.slice(
    (bookingPage - 1) * PAGE_SIZE,
    bookingPage * PAGE_SIZE
  );
  const bookingTotalPages = Math.max(1, Math.ceil(bookings.length / PAGE_SIZE));

  return (
    <main className="page admin-page">
      <div className="page-heading">
        <div>
          <p className="eyebrow">ADMINISTRATION &amp; PLATFORM CONTROL</p>
          <h1>CommuteX Admin Console</h1>
          <p>
            Manage users, verify documents, monitor rides &amp; bookings, and review safety
            feedback.
          </p>
        </div>
        <Button variant="secondary" onClick={() => void loadSectionData()}>
          Refresh Data
        </Button>
      </div>

      {/* Admin Layout: Sidebar + Main Content */}
      <div className="admin-shell">
        <aside className="admin-sidebar" aria-label="Admin sections">
          {(
            [
              ["overview", "Overview & Stats"],
              ["users", "Users & Verification"],
              ["rides", "Rides Management"],
              ["bookings", "Bookings & History"],
              ["wallets", "Wallets & Fees"],
              ["feedback", "Feedback & Reports"],
            ] as const
          ).map(([key, label]) => (
            <button
              key={key}
              type="button"
              className={`admin-nav-btn ${section === key ? "active" : ""}`}
              onClick={() => setSection(key)}
            >
              <span>{label}</span>
              {key === "users" && overview && overview.pending_verifications > 0 && (
                <b className="nav-badge">{overview.pending_verifications}</b>
              )}
              {key === "feedback" && overview && overview.flagged_drivers > 0 && (
                <b className="nav-badge" style={{ background: "var(--danger)" }}>
                  {overview.flagged_drivers}
                </b>
              )}
            </button>
          ))}
        </aside>

        <div className="admin-content">
          {/* 1. OVERVIEW SECTION */}
          {section === "overview" && (
            <>
              <section className="provider-kpis">
                <div className="kpi-card highlight">
                  <span>TOTAL USERS</span>
                  <strong>{overview?.total_users ?? users.length}</strong>
                  <small>{overview?.pending_verifications ?? 0} pending verification</small>
                </div>
                <div className="kpi-card">
                  <span>VERIFIED DRIVERS</span>
                  <strong>{overview?.verified_drivers ?? 0}</strong>
                  <small>{overview?.suspended_or_banned ?? 0} suspended / banned</small>
                </div>
                <div className="kpi-card">
                  <span>TOTAL RIDES</span>
                  <strong>{overview?.total_trips ?? 0}</strong>
                  <small>
                    {overview?.upcoming_trips ?? 0} upcoming · {overview?.completed_trips ?? 0}{" "}
                    completed
                  </small>
                </div>
                <div className="kpi-card">
                  <span>BOOKINGS &amp; VOLUME</span>
                  <strong>₹{Math.round(Number(overview?.total_fare_volume_inr ?? 0))}</strong>
                  <small>
                    {overview?.confirmed_bookings ?? 0} confirmed · {overview?.pending_bookings ?? 0}{" "}
                    pending
                  </small>
                </div>
                <div className="kpi-card">
                  <span>SECURITY WALLETS</span>
                  <strong>Rs {Math.round(Number(overview?.total_wallet_security_inr ?? 0))}</strong>
                  <small>
                    Rs {Math.round(Number(overview?.total_convenience_fees_inr ?? 0))} fees collected
                  </small>
                </div>
              </section>

              <div className="pv-card" style={{ marginTop: "18px" }}>
                <div className="pv-card-head">
                  <div>
                    <p className="eyebrow">REAL-TIME AUDIT FEED</p>
                    <h2>Recent Platform Activity</h2>
                  </div>
                  <div className="pv-score-pill">
                    <strong>
                      {overview && overview.total_feedbacks > 0
                        ? `${overview.average_rating.toFixed(1)} / 5`
                        : "—"}
                    </strong>
                    <span>{overview?.negative_reports ?? 0} negative reports</span>
                  </div>
                </div>
                {!overview || overview.recent_activities.length === 0 ? (
                  <p className="pv-subcopy">No recent platform activity recorded yet.</p>
                ) : (
                  <div className="admin-activity-list">
                    {overview.recent_activities.map((act) => (
                      <div key={act.id} className="admin-activity-item">
                        <span className={`verify-pill ${act.kind}`}>{act.kind}</span>
                        <div style={{ flex: 1, minWidth: 0 }}>
                          <strong>{act.title}</strong>
                          <small>{act.subtitle}</small>
                        </div>
                        <time>{new Date(act.timestamp).toLocaleString()}</time>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </>
          )}

          {/* 2. USERS & VERIFICATION SECTION */}
          {section === "users" && (
            <>
              <div className="admin-controls-bar">
                <input
                  type="search"
                  className="admin-search-input"
                  placeholder="Search by name, email, phone, student ID, or licence..."
                  value={userSearch}
                  onChange={(e) => setUserSearch(e.target.value)}
                />
                <select
                  className="admin-select"
                  value={userSort}
                  onChange={(e) =>
                    setUserSort(
                      e.target.value as "newest" | "name" | "reports" | "rating"
                    )
                  }
                  aria-label="Sort users"
                >
                  <option value="newest">Sort: Newest</option>
                  <option value="name">Sort: Name (A–Z)</option>
                  <option value="reports">Sort: Most Reports</option>
                  <option value="rating">Sort: Highest Rating</option>
                </select>
              </div>

              <div className="tabs">
                {(
                  [
                    ["all", "All Users"],
                    ["pending", "Pending Review"],
                    ["flagged", "Flagged (10+ Reports)"],
                    ["verified", "Verified Drivers"],
                    ["suspended", "Suspended / Banned"],
                  ] as const
                ).map(([key, label]) => (
                  <button
                    key={key}
                    type="button"
                    className={userFilter === key ? "active" : ""}
                    onClick={() => setUserFilter(key)}
                  >
                    {label}
                  </button>
                ))}
              </div>

              <section className="admin-list">
                {loading ? (
                  <div className="cx-empty-matches">
                    <p>Loading users...</p>
                  </div>
                ) : pagedUsers.length === 0 ? (
                  <div className="cx-empty-matches">
                    <p>No users match the selected search/filter.</p>
                  </div>
                ) : (
                  pagedUsers.map((u) => {
                    const stuImg = resolveDocUrl(u.student_id_image_path);
                    const licImg = resolveDocUrl(u.driver_license_image_path);
                    const rcImg = resolveDocUrl(u.vehicle_rc_image_path);
                    const defaultVeh =
                      u.vehicles.find((v) => v.is_default) ?? u.vehicles[0];

                    return (
                      <article
                        key={u.id}
                        className={`admin-user-card ${
                          u.negative_report_count >= 10 ? "flagged" : ""
                        }`}
                      >
                        <div className="admin-card-header">
                          <div className={`avatar ${u.avatar_tone}`}>{u.initials}</div>
                          <div className="admin-user-info">
                            <div className="pv-name-row">
                              <h3>{u.full_name}</h3>
                              <span
                                className="verify-badge student"
                                style={{ textTransform: "capitalize" }}
                              >
                                {u.profession.replace("_", " ")}
                              </span>
                              {u.student_verification_status === "verified" && (
                                <span className="verify-badge student">Verified Student</span>
                              )}
                              {u.driver_verification_status === "verified" && (
                                <span className="verify-badge driver">Verified Driver</span>
                              )}
                              {u.negative_report_count >= 10 && (
                                <span className="verify-badge danger">
                                  {u.negative_report_count} Negative Reports
                                </span>
                              )}
                              {u.is_banned && (
                                <span className="verify-badge danger">Banned</span>
                              )}
                              {u.is_suspended && !u.is_banned && (
                                <span className="verify-badge danger">Suspended</span>
                              )}
                            </div>
                            <p>
                              {u.email || "No email"} · {u.phone || "No phone"} ·{" "}
                              {u.campus_name}
                            </p>
                          </div>
                          <div className="admin-rating-box">
                            <strong>
                              {u.rating_count > 0 ? `${u.rating_avg.toFixed(1)} / 5` : "—"}
                            </strong>
                            <small>{u.rating_count} reviews</small>
                          </div>
                        </div>

                        <div className="admin-panels-grid">
                          <div className="admin-subpanel">
                            <div className="admin-subhead">
                              <span>STUDENT VERIFICATION</span>
                              <span className={`verify-pill ${u.student_verification_status}`}>
                                {u.student_verification_status}
                              </span>
                            </div>
                            <p className="admin-detail-line">
                              Student ID:{" "}
                              <strong>{u.student_id_number || "Not submitted"}</strong>
                            </p>
                            {stuImg && (
                              <button
                                type="button"
                                className="admin-thumb-btn"
                                onClick={() => setZoomImage(stuImg)}
                              >
                                <img src={stuImg} alt={`${u.full_name} college ID`} />
                                <span>Inspect College ID</span>
                              </button>
                            )}
                            <div className="admin-action-row">
                              <input
                                type="text"
                                placeholder="Rejection reason (if rejecting)"
                                value={rejectReasons[`stu-${u.id}`] ?? ""}
                                onChange={(e) =>
                                  setRejectReasons((p) => ({
                                    ...p,
                                    [`stu-${u.id}`]: e.target.value,
                                  }))
                                }
                              />
                              <div className="admin-btn-pair">
                                <Button
                                  variant="secondary"
                                  disabled={busyKey === `stu-${u.id}`}
                                  onClick={() => void handleVerifyStudent(u.id, "rejected")}
                                >
                                  Reject
                                </Button>
                                <Button
                                  disabled={
                                    busyKey === `stu-${u.id}` ||
                                    u.student_verification_status === "verified"
                                  }
                                  onClick={() => void handleVerifyStudent(u.id, "verified")}
                                >
                                  {busyKey === `stu-${u.id}`
                                    ? "Verifying..."
                                    : u.student_verification_status === "verified"
                                      ? "Verified ✓"
                                      : "Verify Student"}
                                </Button>
                              </div>
                            </div>
                          </div>

                          <div className="admin-subpanel">
                            <div className="admin-subhead">
                              <span>DRIVER &amp; VEHICLE VERIFICATION</span>
                              <span className={`verify-pill ${u.driver_verification_status}`}>
                                {u.driver_verification_status}
                              </span>
                            </div>
                            <p className="admin-detail-line">
                              Licence:{" "}
                              <strong>{u.driving_license_number || "Not submitted"}</strong>
                              {defaultVeh && (
                                <>
                                  {" "}
                                  · Vehicle:{" "}
                                  <strong>
                                    {defaultVeh.label} ({defaultVeh.vehicle_type.toUpperCase()})
                                    {defaultVeh.registration_number
                                      ? ` · ${defaultVeh.registration_number}`
                                      : ""}
                                  </strong>
                                </>
                              )}
                            </p>
                            <div className="admin-thumbs">
                              {licImg && (
                                <button
                                  type="button"
                                  className="admin-thumb-btn"
                                  onClick={() => setZoomImage(licImg)}
                                >
                                  <img src={licImg} alt={`${u.full_name} licence`} />
                                  <span>Driving Licence</span>
                                </button>
                              )}
                              {rcImg && (
                                <button
                                  type="button"
                                  className="admin-thumb-btn"
                                  onClick={() => setZoomImage(rcImg)}
                                >
                                  <img src={rcImg} alt={`${u.full_name} vehicle RC`} />
                                  <span>Vehicle RC</span>
                                </button>
                              )}
                            </div>
                            <div className="admin-action-row">
                              <input
                                type="text"
                                placeholder="Rejection reason (if rejecting)"
                                value={rejectReasons[`drv-${u.id}`] ?? ""}
                                onChange={(e) =>
                                  setRejectReasons((p) => ({
                                    ...p,
                                    [`drv-${u.id}`]: e.target.value,
                                  }))
                                }
                              />
                              <div className="admin-btn-pair">
                                <Button
                                  variant="secondary"
                                  disabled={busyKey === `drv-${u.id}`}
                                  onClick={() => void handleVerifyDriver(u.id, "rejected")}
                                >
                                  Reject
                                </Button>
                                <Button
                                  disabled={
                                    busyKey === `drv-${u.id}` ||
                                    u.driver_verification_status === "verified"
                                  }
                                  onClick={() => void handleVerifyDriver(u.id, "verified")}
                                >
                                  {busyKey === `drv-${u.id}`
                                    ? "Verifying..."
                                    : u.driver_verification_status === "verified"
                                      ? "Verified ✓"
                                      : "Verify Driver"}
                                </Button>
                              </div>
                            </div>
                          </div>
                        </div>

                        <div className="admin-mod-bar">
                          <div className="admin-mod-info">
                            <span>
                              Negative reports: <strong>{u.negative_report_count}</strong> / 10
                              threshold
                            </span>
                            <button
                              type="button"
                              className="reset-filter-link"
                              onClick={() => void openFeedbackHistory(u)}
                            >
                              Review Feedback History
                            </button>
                          </div>
                          <div className="admin-btn-pair">
                            {!u.is_suspended && !u.is_banned ? (
                              <>
                                <Button
                                  variant="secondary"
                                  onClick={() =>
                                    handleModerate(u.id, u.full_name, "suspend")
                                  }
                                >
                                  Suspend Driver
                                </Button>
                                <Button
                                  variant="secondary"
                                  onClick={() => handleModerate(u.id, u.full_name, "ban")}
                                >
                                  Ban Driver
                                </Button>
                              </>
                            ) : (
                              <Button
                                onClick={() =>
                                  handleModerate(u.id, u.full_name, "reinstate")
                                }
                              >
                                Reinstate Driver
                              </Button>
                            )}
                          </div>
                        </div>
                      </article>
                    );
                  })
                )}
              </section>

              {userTotalPages > 1 && (
                <div className="admin-pagination">
                  <Button
                    variant="secondary"
                    disabled={userPage <= 1}
                    onClick={() => setUserPage((p) => p - 1)}
                  >
                    Previous
                  </Button>
                  <span>
                    Page {userPage} of {userTotalPages}
                  </span>
                  <Button
                    variant="secondary"
                    disabled={userPage >= userTotalPages}
                    onClick={() => setUserPage((p) => p + 1)}
                  >
                    Next
                  </Button>
                </div>
              )}
            </>
          )}

          {/* 3. RIDES MANAGEMENT SECTION */}
          {section === "rides" && (
            <>
              <div className="admin-controls-bar">
                <input
                  type="search"
                  className="admin-search-input"
                  placeholder="Search rides by origin, destination, or driver..."
                  value={tripSearch}
                  onChange={(e) => setTripSearch(e.target.value)}
                />
                <select
                  className="admin-select"
                  value={tripStatusFilter}
                  onChange={(e) =>
                    setTripStatusFilter(
                      e.target.value as
                        | "all"
                        | "upcoming"
                        | "active"
                        | "completed"
                        | "cancelled"
                    )
                  }
                  aria-label="Filter rides by status"
                >
                  <option value="all">Status: All</option>
                  <option value="upcoming">Upcoming</option>
                  <option value="active">Active</option>
                  <option value="completed">Completed</option>
                  <option value="cancelled">Cancelled</option>
                </select>
              </div>

              <div className="admin-list">
                {loading ? (
                  <div className="cx-empty-matches">
                    <p>Loading offered rides...</p>
                  </div>
                ) : pagedTrips.length === 0 ? (
                  <div className="cx-empty-matches">
                    <p>No rides found.</p>
                  </div>
                ) : (
                  pagedTrips.map((t) => (
                    <article key={t.id} className="admin-user-card">
                      <div className="admin-card-header" style={{ borderBottom: 0, paddingBottom: 0 }}>
                        <div style={{ flex: 1, minWidth: 0 }}>
                          <div className="pv-name-row">
                            <h3>
                              {t.origin_name} → {t.destination_name}
                            </h3>
                            <span className={`verify-pill ${t.status}`}>{t.status}</span>
                            {t.driver_verified && (
                              <span className="verify-badge driver">Verified Driver</span>
                            )}
                          </div>
                          <p>
                            Driver: <strong>{t.driver_name}</strong> · Departs{" "}
                            {new Date(t.departure_at).toLocaleString()} ·{" "}
                            {t.vehicle_type.toUpperCase()} ({t.available_seats}/{t.total_seats}{" "}
                            seats open) · Fare: <strong>₹{Math.round(Number(t.fare_inr))}</strong>{" "}
                            · {t.bookings_count} booking(s)
                          </p>
                        </div>
                        <div className="admin-btn-pair">
                          <Button variant="secondary" onClick={() => openEditTrip(t)}>
                            Edit
                          </Button>
                          <Button variant="secondary" onClick={() => handleDeleteTrip(t)}>
                            Delete
                          </Button>
                        </div>
                      </div>
                    </article>
                  ))
                )}
              </div>

              {tripTotalPages > 1 && (
                <div className="admin-pagination">
                  <Button
                    variant="secondary"
                    disabled={tripPage <= 1}
                    onClick={() => setTripPage((p) => p - 1)}
                  >
                    Previous
                  </Button>
                  <span>
                    Page {tripPage} of {tripTotalPages}
                  </span>
                  <Button
                    variant="secondary"
                    disabled={tripPage >= tripTotalPages}
                    onClick={() => setTripPage((p) => p + 1)}
                  >
                    Next
                  </Button>
                </div>
              )}
            </>
          )}

          {/* 4. BOOKINGS SECTION */}
          {section === "bookings" && (
            <>
              <div className="admin-controls-bar">
                <input
                  type="search"
                  className="admin-search-input"
                  placeholder="Search bookings by passenger, driver, or route..."
                  value={bookingSearch}
                  onChange={(e) => setBookingSearch(e.target.value)}
                />
                <select
                  className="admin-select"
                  value={bookingStatusFilter}
                  onChange={(e) =>
                    setBookingStatusFilter(
                      e.target.value as
                        | "all"
                        | "requested"
                        | "confirmed"
                        | "declined"
                        | "cancelled"
                        | "completed"
                    )
                  }
                  aria-label="Filter bookings by status"
                >
                  <option value="all">Status: All</option>
                  <option value="requested">Requested</option>
                  <option value="confirmed">Confirmed</option>
                  <option value="completed">Completed</option>
                  <option value="declined">Declined</option>
                  <option value="cancelled">Cancelled</option>
                </select>
              </div>

              <div className="admin-list">
                {loading ? (
                  <div className="cx-empty-matches">
                    <p>Loading bookings...</p>
                  </div>
                ) : pagedBookings.length === 0 ? (
                  <div className="cx-empty-matches">
                    <p>No bookings found.</p>
                  </div>
                ) : (
                  pagedBookings.map((b) => (
                    <article key={b.id} className="admin-user-card">
                      <div className="admin-card-header" style={{ borderBottom: 0, paddingBottom: 0 }}>
                        <div style={{ flex: 1, minWidth: 0 }}>
                          <div className="pv-name-row">
                            <h3>
                              {b.passenger_name} → {b.driver_name}
                            </h3>
                            <span className={`verify-pill ${b.status}`}>{b.status}</span>
                          </div>
                          <p>
                            Route: <strong>{b.pickup_name}</strong> to{" "}
                            <strong>{b.dropoff_name}</strong> · Seats:{" "}
                            <strong>{b.seats_requested}</strong> · Fare:{" "}
                            <strong>
                              ₹{Math.round(Number(b.fare_inr))} × {b.seats_requested} = ₹
                              {Math.round(Number(b.total_fare_inr))}
                            </strong>{" "}
                            · Trip: {b.trip_status}
                          </p>
                        </div>
                        <div>
                          <select
                            className="admin-select"
                            value={b.status}
                            aria-label="Update booking status"
                            onChange={(e) =>
                              void handleBookingStatusChange(
                                b.id,
                                e.target.value as
                                  | "requested"
                                  | "confirmed"
                                  | "declined"
                                  | "cancelled"
                                  | "completed"
                              )
                            }
                          >
                            <option value="requested">Requested</option>
                            <option value="confirmed">Confirmed</option>
                            <option value="completed">Completed</option>
                            <option value="declined">Declined</option>
                            <option value="cancelled">Cancelled</option>
                          </select>
                        </div>
                      </div>
                    </article>
                  ))
                )}
              </div>

              {bookingTotalPages > 1 && (
                <div className="admin-pagination">
                  <Button
                    variant="secondary"
                    disabled={bookingPage <= 1}
                    onClick={() => setBookingPage((p) => p - 1)}
                  >
                    Previous
                  </Button>
                  <span>
                    Page {bookingPage} of {bookingTotalPages}
                  </span>
                  <Button
                    variant="secondary"
                    disabled={bookingPage >= bookingTotalPages}
                    onClick={() => setBookingPage((p) => p + 1)}
                  >
                    Next
                  </Button>
                </div>
              )}
            </>
          )}

          {/* 5. FEEDBACK & REPORTS SECTION */}
          {section === "feedback" && (
            <>
              <div className="tabs">
                <button
                  type="button"
                  className={!onlyNegative ? "active" : ""}
                  onClick={() => setOnlyNegative(false)}
                >
                  All Feedback
                </button>
                <button
                  type="button"
                  className={onlyNegative ? "active" : ""}
                  onClick={() => setOnlyNegative(true)}
                >
                  Negative Reports Only
                </button>
              </div>

              <div className="admin-list">
                {loading ? (
                  <div className="cx-empty-matches">
                    <p>Loading feedback...</p>
                  </div>
                ) : allFeedbacks.length === 0 ? (
                  <div className="cx-empty-matches">
                    <p>No feedback records found.</p>
                  </div>
                ) : (
                  allFeedbacks.map((fb) => (
                    <article
                      key={fb.id}
                      className={`admin-user-card ${fb.is_negative_report ? "flagged" : ""}`}
                    >
                      <div className="admin-card-header" style={{ borderBottom: 0, paddingBottom: 0 }}>
                        <div className="avatar green">{fb.passenger_initials}</div>
                        <div className="admin-user-info">
                          <div className="pv-name-row">
                            <h3>
                              {fb.passenger_name} reviewed {fb.driver_name}
                            </h3>
                            <span className="verify-pill verified">{fb.rating}/5</span>
                            {fb.is_negative_report && (
                              <span className="verify-badge danger">Negative Report</span>
                            )}
                            {fb.driver_negative_reports >= 10 && (
                              <span className="verify-badge danger">
                                {fb.driver_negative_reports} Total Reports
                              </span>
                            )}
                          </div>
                          <p>
                            {fb.comment || "No written comment"}
                            {fb.report_reason ? ` · Reason: ${fb.report_reason}` : ""}
                          </p>
                        </div>
                        <div className="admin-btn-pair">
                          {!fb.driver_is_suspended && !fb.driver_is_banned ? (
                            <Button
                              variant="secondary"
                              onClick={() =>
                                handleModerate(fb.driver_id, fb.driver_name, "suspend")
                              }
                            >
                              Suspend Driver
                            </Button>
                          ) : (
                            <Button
                              onClick={() =>
                                handleModerate(fb.driver_id, fb.driver_name, "reinstate")
                              }
                            >
                              Reinstate
                            </Button>
                          )}
                        </div>
                      </div>
                    </article>
                  ))
                )}
              </div>
            </>
          )}

          {/* 5. WALLETS & CONVENIENCE FEES SECTION */}
          {section === "wallets" && (
            <>
              <section className="provider-kpis">
                <div className="kpi-card highlight">
                  <span>TOTAL SECURITY HELD</span>
                  <strong>
                    Rs {Number(walletOverview?.total_security_held_inr ?? 0).toFixed(0)}
                  </strong>
                  <small>
                    Min driver deposit: Rs{" "}
                    {Number(walletOverview?.minimum_security_inr ?? 200).toFixed(0)}
                  </small>
                </div>
                <div className="kpi-card">
                  <span>FEES COLLECTED</span>
                  <strong>
                    Rs {Number(walletOverview?.total_convenience_fees_inr ?? 0).toFixed(0)}
                  </strong>
                  <small>From late / 2.5+ km cancellations</small>
                </div>
                <div className="kpi-card">
                  <span>PENDING PASSENGER DUES</span>
                  <strong>
                    Rs {Number(walletOverview?.total_pending_dues_inr ?? 0).toFixed(0)}
                  </strong>
                  <small>Unsettled late-cancel fees</small>
                </div>
              </section>

              <div className="admin-users-list" style={{ marginTop: "14px" }}>
                {loading ? (
                  <p className="pv-subcopy">Loading wallet directory...</p>
                ) : !walletOverview || walletOverview.wallets.length === 0 ? (
                  <p className="pv-subcopy">No wallet accounts found.</p>
                ) : (
                  walletOverview.wallets.map((w) => (
                    <article key={w.user_id} className="admin-user-card">
                      <div className="admin-user-head">
                        <div>
                          <div className="pv-name-row">
                            <h3>{w.full_name}</h3>
                            <span
                              className={`verify-badge ${w.is_security_met ? "driver" : "danger"}`}
                            >
                              {w.is_security_met ? "Security Active" : "Below Minimum"}
                            </span>
                          </div>
                          <p className="admin-user-meta">
                            {w.email || "No email"} · {w.profession.replace("_", " ")} · Driver:{" "}
                            {w.driver_verification_status}
                          </p>
                        </div>
                        <div className="admin-user-actions">
                          <strong>Bal: Rs {Number(w.wallet_balance_inr).toFixed(2)}</strong>
                          {Number(w.pending_dues_inr) > 0 && (
                            <span className="verify-badge danger">
                              Dues: Rs {Number(w.pending_dues_inr).toFixed(2)}
                            </span>
                          )}
                          <Button
                            variant="secondary"
                            onClick={() => {
                              setAdjustTarget(w);
                              setAdjustAmount(200);
                              setAdjustReason("");
                            }}
                          >
                            Adjust Balance
                          </Button>
                        </div>
                      </div>
                    </article>
                  ))
                )}
              </div>

              {walletOverview && walletOverview.recent_transactions.length > 0 && (
                <div className="pv-card" style={{ marginTop: "18px" }}>
                  <h3>Recent Wallet &amp; Fee Ledger</h3>
                  <div className="wallet-ledger-list">
                    {walletOverview.recent_transactions.slice(0, 20).map((tx) => {
                      const amt = Number(tx.amount_inr);
                      return (
                        <article key={tx.id} className="wallet-ledger-item">
                          <div>
                            <strong>{tx.type.replace(/_/g, " ").toUpperCase()}</strong>
                            <p>{tx.reason}</p>
                            <small>{new Date(tx.created_at).toLocaleString()}</small>
                          </div>
                          <div className={`wallet-ledger-amt ${amt >= 0 ? "credit" : "debit"}`}>
                            <strong>
                              {amt >= 0 ? "+" : "-"}Rs {Math.abs(amt).toFixed(2)}
                            </strong>
                            <small>Bal: Rs {Number(tx.balance_after_inr).toFixed(2)}</small>
                          </div>
                        </article>
                      );
                    })}
                  </div>
                </div>
              )}
            </>
          )}
        </div>
      </div>

      {/* Adjust Wallet Modal */}
      {adjustTarget && (
        <div className="overlay rebalance-overlay" onMouseDown={() => setAdjustTarget(null)}>
          <section className="rebalance-modal" onMouseDown={(e) => e.stopPropagation()}>
            <button
              type="button"
              className="icon-btn close-modal"
              onClick={() => setAdjustTarget(null)}
            >
              <Icon name="close" />
            </button>
            <p className="eyebrow">WALLET AUDIT ADJUSTMENT</p>
            <h2>Adjust Wallet: {adjustTarget.full_name}</h2>
            <p className="modal-sub">
              Current Balance: Rs {Number(adjustTarget.wallet_balance_inr).toFixed(2)}
            </p>
            <form className="fb-form" onSubmit={handleSaveWalletAdjustment}>
              <div className="pv-form-grid">
                <label>
                  <span>AMOUNT (RS, USE NEGATIVE TO DEBIT)</span>
                  <input
                    type="number"
                    min={-5000}
                    max={10000}
                    value={adjustAmount}
                    onChange={(e) => setAdjustAmount(Number(e.target.value))}
                    required
                  />
                </label>
                <label>
                  <span>REASON</span>
                  <input
                    required
                    minLength={3}
                    value={adjustReason}
                    onChange={(e) => setAdjustReason(e.target.value)}
                    placeholder="e.g. Manual security bonus or penalty refund"
                  />
                </label>
              </div>
              <div className="fb-actions">
                <Button variant="secondary" onClick={() => setAdjustTarget(null)}>
                  Cancel
                </Button>
                <Button type="submit">Review Adjustment</Button>
              </div>
            </form>
          </section>
        </div>
      )}

      {/* Edit Ride Modal */}
      {editingTrip && (
        <div className="overlay rebalance-overlay" onMouseDown={() => setEditingTrip(null)}>
          <section className="rebalance-modal" onMouseDown={(e) => e.stopPropagation()}>
            <button
              type="button"
              className="icon-btn close-modal"
              onClick={() => setEditingTrip(null)}
            >
              <Icon name="close" />
            </button>
            <p className="eyebrow">EDIT RIDE DETAILS</p>
            <h2>Update Ride ({editingTrip.driver_name})</h2>
            <form className="fb-form" onSubmit={handleSaveTrip}>
              <div className="pv-form-grid">
                <label>
                  <span>ORIGIN</span>
                  <input
                    required
                    value={editOrigin}
                    onChange={(e) => setEditOrigin(e.target.value)}
                  />
                </label>
                <label>
                  <span>DESTINATION</span>
                  <input
                    required
                    value={editDest}
                    onChange={(e) => setEditDest(e.target.value)}
                  />
                </label>
                <label>
                  <span>FARE PER SEAT (₹)</span>
                  <input
                    type="number"
                    min={0}
                    max={5000}
                    value={editFare}
                    onChange={(e) => setEditFare(Number(e.target.value))}
                  />
                </label>
                <label>
                  <span>STATUS</span>
                  <select
                    value={editStatus}
                    onChange={(e) =>
                      setEditStatus(
                        e.target.value as "upcoming" | "active" | "completed" | "cancelled"
                      )
                    }
                  >
                    <option value="upcoming">Upcoming</option>
                    <option value="active">Active</option>
                    <option value="completed">Completed</option>
                    <option value="cancelled">Cancelled</option>
                  </select>
                </label>
                <label>
                  <span>TOTAL SEATS</span>
                  <input
                    type="number"
                    min={1}
                    max={6}
                    value={editTotalSeats}
                    onChange={(e) => setEditTotalSeats(Number(e.target.value))}
                  />
                </label>
                <label>
                  <span>AVAILABLE SEATS</span>
                  <input
                    type="number"
                    min={0}
                    max={editTotalSeats}
                    value={editAvailSeats}
                    onChange={(e) => setEditAvailSeats(Number(e.target.value))}
                  />
                </label>
              </div>
              <div className="fb-actions">
                <Button variant="secondary" onClick={() => setEditingTrip(null)}>
                  Cancel
                </Button>
                <Button type="submit">Save Ride Changes</Button>
              </div>
            </form>
          </section>
        </div>
      )}

      {/* Feedback History Modal */}
      {selectedFeedbackUser && (
        <div
          className="overlay rebalance-overlay"
          onMouseDown={() => setSelectedFeedbackUser(null)}
        >
          <section className="rebalance-modal" onMouseDown={(e) => e.stopPropagation()}>
            <button
              type="button"
              className="icon-btn close-modal"
              onClick={() => setSelectedFeedbackUser(null)}
            >
              <Icon name="close" />
            </button>
            <p className="eyebrow">FEEDBACK HISTORY</p>
            <h2>{selectedFeedbackUser.full_name}</h2>
            <p className="modal-sub">
              {selectedFeedbackUser.negative_report_count} negative reports ·{" "}
              {selectedFeedbackUser.rating_count} total reviews
            </p>
            <div
              className="pv-feedback-list"
              style={{ marginTop: "16px", maxHeight: "340px", overflowY: "auto" }}
            >
              {feedbackHistory.length === 0 ? (
                <p className="pv-subcopy">No feedback records found for this driver.</p>
              ) : (
                feedbackHistory.map((fb) => (
                  <article
                    key={fb.id}
                    className={`pv-feedback-item ${fb.is_negative_report ? "flagged" : ""}`}
                  >
                    <div className="pv-feedback-head">
                      <div className="avatar green">{fb.passenger_initials}</div>
                      <div>
                        <strong>{fb.passenger_name}</strong>
                        <small>
                          Rating: {fb.rating}/5 ·{" "}
                          {new Date(fb.created_at).toLocaleDateString()}
                        </small>
                      </div>
                      {fb.is_negative_report && (
                        <span className="verify-badge danger">Negative Report</span>
                      )}
                    </div>
                    {fb.comment && <p className="pv-feedback-comment">{fb.comment}</p>}
                    {fb.report_reason && (
                      <p className="pv-feedback-reason">Reason: {fb.report_reason}</p>
                    )}
                  </article>
                ))
              )}
            </div>
          </section>
        </div>
      )}

      {/* Document Lightbox */}
      {zoomImage && (
        <div className="overlay rebalance-overlay" onMouseDown={() => setZoomImage(null)}>
          <div className="admin-lightbox" onMouseDown={(e) => e.stopPropagation()}>
            <button
              type="button"
              className="icon-btn close-modal"
              onClick={() => setZoomImage(null)}
            >
              <Icon name="close" />
            </button>
            <img src={zoomImage} alt="Uploaded verification document" />
          </div>
        </div>
      )}

      {/* Confirmation Dialog */}
      {confirmState && (
        <ConfirmDialog
          title={confirmState.title}
          message={confirmState.message}
          confirmLabel={confirmState.confirmLabel}
          danger={confirmState.danger}
          busy={confirmBusy}
          onConfirm={runConfirmed}
          onCancel={() => setConfirmState(null)}
        />
      )}
    </main>
  );
}
