import { useEffect, useState } from "react";
import { API_ORIGIN, api } from "../api/client";
import type { FeedbackOut, UserOut } from "../types/api";
import { Button, Icon } from "./ui";
import WalletPanel from "./WalletPanel";

type ProfileSection = "personal" | "student" | "driver" | "wallet" | "reviews";

interface ProfileAndVerificationProps {
  user: UserOut;
  backendConnected: boolean;
  initialSection?: ProfileSection;
  onUpdateProfile: (payload: {
    full_name: string;
    email: string;
    phone: string;
    campus_name: string;
    home_area: string;
    department: string;
    academic_year: string;
    bio: string;
    profession: "student" | "faculty" | "local_driver" | "driver";
  }) => Promise<void>;
  onUserUpdated: (user: UserOut) => void;
  onNotify: (msg: string) => void;
  onSignOut: () => void;
}

function statusLabel(status: string) {
  if (status === "verified") return "Verified";
  if (status === "pending") return "Pending Review";
  if (status === "rejected") return "Rejected";
  return "Unverified";
}

function resolveDocUrl(path?: string | null): string | null {
  if (!path) return null;
  if (path.startsWith("http") || path.startsWith("blob:") || path.startsWith("data:")) {
    return path;
  }
  return `${API_ORIGIN}${path}`;
}

export default function ProfileAndVerification({
  user,
  backendConnected,
  initialSection = "personal",
  onUpdateProfile,
  onUserUpdated,
  onNotify,
  onSignOut,
}: ProfileAndVerificationProps) {
  const [section, setSection] = useState<ProfileSection>(initialSection);

  useEffect(() => {
    setSection(initialSection);
  }, [initialSection]);

  // Personal info state
  const [fullName, setFullName] = useState(user.full_name);
  const [email, setEmail] = useState(user.email ?? "");
  const [phone, setPhone] = useState(user.phone ?? "");
  const [campusName, setCampusName] = useState(user.campus_name);
  const [homeArea, setHomeArea] = useState(user.home_area);
  const [department, setDepartment] = useState(user.department ?? "");
  const [academicYear, setAcademicYear] = useState(user.academic_year ?? "");
  const [bio, setBio] = useState(user.bio ?? "");
  const [profession, setProfession] = useState<
    "student" | "faculty" | "local_driver" | "driver"
  >(user.profession || "student");
  const [savingProfile, setSavingProfile] = useState(false);

  // Student verification state
  const [studentIdNumber, setStudentIdNumber] = useState(user.student_id_number ?? "");
  const [studentFile, setStudentFile] = useState<File | null>(null);
  const [studentPreview, setStudentPreview] = useState<string | null>(
    resolveDocUrl(user.student_id_image_path)
  );
  const [submittingStudent, setSubmittingStudent] = useState(false);

  // Driver verification state
  const defaultVehicle = user.vehicles.find((v) => v.is_default) ?? user.vehicles[0];
  const [licenseNumber, setLicenseNumber] = useState(user.driving_license_number ?? "");
  const [vehicleType, setVehicleType] = useState<"car" | "bike">(
    defaultVehicle?.vehicle_type === "bike" ? "bike" : "car"
  );
  const [vehicleLabel, setVehicleLabel] = useState(defaultVehicle?.label ?? "");
  const [registrationNumber, setRegistrationNumber] = useState(
    defaultVehicle?.registration_number ?? ""
  );
  const [capacity, setCapacity] = useState(defaultVehicle?.total_passenger_capacity ?? 3);
  const [hasAc, setHasAc] = useState(defaultVehicle?.has_ac ?? true);
  const [licenseFile, setLicenseFile] = useState<File | null>(null);
  const [licensePreview, setLicensePreview] = useState<string | null>(
    resolveDocUrl(user.driver_license_image_path)
  );
  const [rcFile, setRcFile] = useState<File | null>(null);
  const [rcPreview, setRcPreview] = useState<string | null>(
    resolveDocUrl(user.vehicle_rc_image_path)
  );
  const [submittingDriver, setSubmittingDriver] = useState(false);

  // Driver feedback state
  const [feedbacks, setFeedbacks] = useState<FeedbackOut[]>([]);
  const [loadingFeedbacks, setLoadingFeedbacks] = useState(false);

  useEffect(() => {
    setFullName(user.full_name);
    setEmail(user.email ?? "");
    setPhone(user.phone ?? "");
    setCampusName(user.campus_name);
    setHomeArea(user.home_area);
    setDepartment(user.department ?? "");
    setAcademicYear(user.academic_year ?? "");
    setBio(user.bio ?? "");
    setProfession(user.profession || "student");
    setStudentIdNumber(user.student_id_number ?? "");
    if (user.student_id_image_path) {
      setStudentPreview(resolveDocUrl(user.student_id_image_path));
    }
    setLicenseNumber(user.driving_license_number ?? "");
    if (user.driver_license_image_path) {
      setLicensePreview(resolveDocUrl(user.driver_license_image_path));
    }
    if (user.vehicle_rc_image_path) {
      setRcPreview(resolveDocUrl(user.vehicle_rc_image_path));
    }
  }, [user]);

  useEffect(() => {
    if (section !== "reviews" || !backendConnected) return;
    setLoadingFeedbacks(true);
    api
      .getDriverProfile(user.id)
      .then((res) => setFeedbacks(res.feedbacks))
      .catch(() => setFeedbacks([]))
      .finally(() => setLoadingFeedbacks(false));
  }, [section, backendConnected, user.id]);

  const handleSavePersonal = async (e: React.FormEvent) => {
    e.preventDefault();
    setSavingProfile(true);
    try {
      await onUpdateProfile({
        full_name: fullName.trim(),
        email: email.trim(),
        phone: phone.trim(),
        campus_name: campusName.trim(),
        home_area: homeArea.trim(),
        department: department.trim(),
        academic_year: academicYear.trim(),
        bio: bio.trim(),
        profession,
      });
    } finally {
      setSavingProfile(false);
    }
  };

  const handleStudentSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!studentIdNumber.trim()) {
      onNotify("Enter your Student ID number");
      return;
    }
    if (!studentFile && !user.student_id_image_path) {
      onNotify("Please upload an image of your college ID card");
      return;
    }
    setSubmittingStudent(true);
    try {
      if (backendConnected) {
        const fd = new FormData();
        fd.append("student_id_number", studentIdNumber.trim());
        if (studentFile) {
          fd.append("id_card_image", studentFile);
        }
        const updated = await api.submitStudentVerification(fd);
        onUserUpdated(updated);
      } else {
        onUserUpdated({
          ...user,
          student_id_number: studentIdNumber.trim(),
          student_id_image_path:
            studentPreview || user.student_id_image_path || "/uploads/student_ids/preview.png",
          student_verification_status: "pending",
          student_rejection_reason: null,
        });
      }
      onNotify("Student verification submitted for admin review");
    } catch (err) {
      onNotify(err instanceof Error ? err.message : "Could not submit student verification");
    } finally {
      setSubmittingStudent(false);
    }
  };

  const handleDriverSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!licenseNumber.trim() || !vehicleLabel.trim() || !registrationNumber.trim()) {
      onNotify("Complete driving licence number, vehicle model, and registration number");
      return;
    }
    if (!licenseFile && !user.driver_license_image_path) {
      onNotify("Please upload your driving licence document");
      return;
    }
    setSubmittingDriver(true);
    try {
      if (backendConnected) {
        const fd = new FormData();
        fd.append("driving_license_number", licenseNumber.trim());
        fd.append("vehicle_type", vehicleType);
        fd.append("vehicle_label", vehicleLabel.trim());
        fd.append("registration_number", registrationNumber.trim());
        fd.append("total_passenger_capacity", String(capacity));
        fd.append("has_ac", String(hasAc));
        if (licenseFile) {
          fd.append("license_image", licenseFile);
        }
        if (rcFile) fd.append("rc_image", rcFile);
        const updated = await api.submitDriverVerification(fd);
        onUserUpdated(updated);
      } else {
        onUserUpdated({
          ...user,
          driving_license_number: licenseNumber.trim().toUpperCase(),
          driver_license_image_path:
            licensePreview || user.driver_license_image_path || "/uploads/driver_docs/license.png",
          vehicle_rc_image_path: rcPreview || user.vehicle_rc_image_path,
          driver_verification_status: "pending",
          driver_rejection_reason: null,
        });
      }
      onNotify("Driver verification submitted for admin review");
    } catch (err) {
      onNotify(err instanceof Error ? err.message : "Could not submit driver verification");
    } finally {
      setSubmittingDriver(false);
    }
  };

  return (
    <main className="page pv-page">
      {/* Top Profile Banner */}
      <section className="pv-banner">
        <div className="pv-identity">
          <div className={`pv-avatar ${user.avatar_tone}`}>{user.initials}</div>
          <div>
            <div className="pv-name-row">
              <h1>{user.full_name}</h1>
              {user.student_verification_status === "verified" && (
                <span className="verify-badge student">
                  <Icon name="shield" size={12} /> Verified Student
                </span>
              )}
              {user.driver_verification_status === "verified" && !user.is_suspended && !user.is_banned && (
                <span className="verify-badge driver">
                  <Icon name="shield" size={12} /> Verified Driver
                </span>
              )}
              {user.is_banned && <span className="verify-badge danger">Banned</span>}
              {user.is_suspended && !user.is_banned && (
                <span className="verify-badge danger">Suspended</span>
              )}
            </div>
            <p className="pv-meta">
              {user.campus_name} · {user.home_area}
              {user.department ? ` · ${user.department}` : ""}
              {user.academic_year ? ` (${user.academic_year})` : ""}
            </p>
            <div className="pv-rating-strip">
              <span>
                Rating:{" "}
                <strong>
                  {user.rating_count > 0 ? `${user.rating_avg.toFixed(1)} / 5.0` : "No ratings yet"}
                </strong>{" "}
                ({user.rating_count} reviews)
              </span>
              <span>•</span>
              <span>
                Shared trips: <strong>{user.shared_trips_count}</strong>
              </span>
              {user.negative_report_count > 0 && (
                <>
                  <span>•</span>
                  <span className="pv-report-warn">
                    Negative reports: <strong>{user.negative_report_count}</strong>
                  </span>
                </>
              )}
            </div>
          </div>
        </div>
        <div className="pv-banner-actions">
          <Button variant="secondary" onClick={onSignOut}>
            Sign Out
          </Button>
        </div>
      </section>

      {(user.is_suspended || user.is_banned) && (
        <div className="pv-alert-banner danger">
          <strong>
            {user.is_banned
              ? "Driver privileges permanently banned"
              : "Driver privileges currently suspended"}
          </strong>
          <p>
            {user.suspension_reason ||
              "Your account has been flagged for administrator review due to negative feedback reports."}
          </p>
        </div>
      )}

      {/* Navigation Sub-tabs */}
      <div className="tabs pv-tabs">
        <button
          type="button"
          className={section === "personal" ? "active" : ""}
          onClick={() => setSection("personal")}
        >
          Personal Details
        </button>
        <button
          type="button"
          className={section === "student" ? "active" : ""}
          onClick={() => setSection("student")}
        >
          Student Verification
          <span className={`tab-status-dot ${user.student_verification_status}`}>
            {statusLabel(user.student_verification_status)}
          </span>
        </button>
        <button
          type="button"
          className={section === "driver" ? "active" : ""}
          onClick={() => setSection("driver")}
        >
          Driver Verification
          <span className={`tab-status-dot ${user.driver_verification_status}`}>
            {statusLabel(user.driver_verification_status)}
          </span>
        </button>
        <button
          type="button"
          className={section === "wallet" ? "active" : ""}
          onClick={() => setSection("wallet")}
        >
          Security Wallet <span>Rs {Number(user.wallet_balance_inr ?? 0).toFixed(0)}</span>
        </button>
        <button
          type="button"
          className={section === "reviews" ? "active" : ""}
          onClick={() => setSection("reviews")}
        >
          Ratings &amp; Feedback <span>{user.rating_count}</span>
        </button>
      </div>

      {/* Section 1: Personal Details */}
      {section === "personal" && (
        <form className="pv-card" onSubmit={handleSavePersonal}>
          <div className="pv-card-head">
            <div>
              <p className="eyebrow">PROFILE INFORMATION</p>
              <h2>Personal &amp; Campus Details</h2>
            </div>
          </div>
          <div className="pv-form-grid">
            <label>
              <span>FULL NAME</span>
              <input
                required
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                placeholder="Enter full name"
              />
            </label>
            <label>
              <span>EMAIL ADDRESS</span>
              <input
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="student@university.edu"
              />
            </label>
            <label>
              <span>PHONE NUMBER</span>
              <input
                type="tel"
                value={phone}
                onChange={(e) => setPhone(e.target.value)}
                placeholder="+91 98765 43210"
              />
            </label>
            <label>
              <span>CAMPUS NAME</span>
              <input
                required
                value={campusName}
                onChange={(e) => setCampusName(e.target.value)}
                placeholder="e.g. RBU Campus"
              />
            </label>
            <label>
              <span>HOME AREA / PICKUP ZONE</span>
              <input
                required
                value={homeArea}
                onChange={(e) => setHomeArea(e.target.value)}
                placeholder="e.g. Palampur"
              />
            </label>
            <label>
              <span>PROFESSION</span>
              <select
                value={profession}
                onChange={(e) =>
                  setProfession(
                    e.target.value as "student" | "faculty" | "local_driver" | "driver"
                  )
                }
              >
                <option value="student">College Student</option>
                <option value="faculty">Faculty / Staff</option>
                <option value="local_driver">Local Driver</option>
                <option value="driver">Regular Driver</option>
              </select>
            </label>
            <label>
              <span>DEPARTMENT / PROGRAM</span>
              <input
                value={department}
                onChange={(e) => setDepartment(e.target.value)}
                placeholder="e.g. B.Tech CSE"
              />
            </label>
            <label>
              <span>ACADEMIC YEAR</span>
              <input
                value={academicYear}
                onChange={(e) => setAcademicYear(e.target.value)}
                placeholder="e.g. 3rd Year"
              />
            </label>
            <label className="pv-full-span">
              <span>COMMUTE BIO / NOTES</span>
              <textarea
                rows={2}
                value={bio}
                onChange={(e) => setBio(e.target.value)}
                placeholder="Preferred pickup timings or commute notes for fellow students"
              />
            </label>
          </div>
          <div className="pv-card-footer">
            <Button type="submit" disabled={savingProfile}>
              {savingProfile ? "Saving..." : "Save Profile Information"}
            </Button>
          </div>
        </form>
      )}

      {/* Section 2: Student Verification */}
      {section === "student" && (
        <form className="pv-card" onSubmit={handleStudentSubmit}>
          <div className="pv-card-head">
            <div>
              <p className="eyebrow">CAMPUS IDENTITY PROOF</p>
              <h2>Student Verification</h2>
            </div>
            <span className={`verify-pill ${user.student_verification_status}`}>
              {statusLabel(user.student_verification_status)}
            </span>
          </div>

          {user.student_verification_status === "rejected" && user.student_rejection_reason && (
            <div className="pv-alert-banner danger">
              <strong>Submission rejected</strong>
              <p>{user.student_rejection_reason}</p>
            </div>
          )}

          <div className="pv-form-grid">
            <label>
              <span>STUDENT ID / ROLL NUMBER</span>
              <input
                required
                value={studentIdNumber}
                onChange={(e) => setStudentIdNumber(e.target.value)}
                placeholder="e.g. RBU2023CS014"
              />
            </label>
            <label>
              <span>COLLEGE ID CARD IMAGE (JPG, PNG, WEBP, PDF)</span>
              <input
                type="file"
                accept="image/*,.pdf"
                onChange={(e) => {
                  const f = e.target.files?.[0] ?? null;
                  setStudentFile(f);
                  if (f && f.type.startsWith("image/")) {
                    setStudentPreview(URL.createObjectURL(f));
                  }
                }}
              />
            </label>
          </div>

          {studentPreview && (
            <div className="pv-doc-preview">
              <small>UPLOADED COLLEGE ID PREVIEW</small>
              <img src={studentPreview} alt="College ID card preview" />
              {user.student_id_image_path && (
                <code>Stored path: {user.student_id_image_path}</code>
              )}
            </div>
          )}

          <div className="pv-card-footer">
            <Button type="submit" disabled={submittingStudent}>
              {submittingStudent ? "Uploading..." : "Submit Student Verification"}
            </Button>
          </div>
        </form>
      )}

      {/* Section 3: Driver Verification */}
      {section === "driver" && (
        <form className="pv-card" onSubmit={handleDriverSubmit}>
          <div className="pv-card-head">
            <div>
              <p className="eyebrow">DRIVER &amp; VEHICLE COMPLIANCE</p>
              <h2>Driver Verification</h2>
            </div>
            <span className={`verify-pill ${user.driver_verification_status}`}>
              {statusLabel(user.driver_verification_status)}
            </span>
          </div>

          <p className="pv-subcopy">
            Only verified drivers can publish and offer rides on CommuteX. Upload your
            driving licence and vehicle registration document for administrator approval.
          </p>

          {user.driver_verification_status === "rejected" && user.driver_rejection_reason && (
            <div className="pv-alert-banner danger">
              <strong>Driver verification rejected</strong>
              <p>{user.driver_rejection_reason}</p>
            </div>
          )}

          <div className="pv-form-grid">
            <label>
              <span>DRIVING LICENCE NUMBER</span>
              <input
                required
                value={licenseNumber}
                onChange={(e) => setLicenseNumber(e.target.value)}
                placeholder="e.g. HP37-20230014821"
              />
            </label>
            <label>
              <span>VEHICLE TYPE</span>
              <select
                value={vehicleType}
                onChange={(e) => {
                  const next = e.target.value as "car" | "bike";
                  setVehicleType(next);
                  if (next === "bike") {
                    setCapacity(1);
                    setHasAc(false);
                  }
                }}
              >
                <option value="car">Car</option>
                <option value="bike">Bike / Two-wheeler</option>
              </select>
            </label>
            <label>
              <span>VEHICLE MODEL / NAME</span>
              <input
                required
                value={vehicleLabel}
                onChange={(e) => setVehicleLabel(e.target.value)}
                placeholder="e.g. Maruti Swift White"
              />
            </label>
            <label>
              <span>VEHICLE REGISTRATION NUMBER</span>
              <input
                required
                value={registrationNumber}
                onChange={(e) => setRegistrationNumber(e.target.value)}
                placeholder="e.g. HP 37 D 4821"
              />
            </label>
            <label>
              <span>PASSENGER CAPACITY</span>
              <input
                type="number"
                min={1}
                max={vehicleType === "bike" ? 1 : 6}
                value={capacity}
                onChange={(e) => setCapacity(Number(e.target.value))}
              />
            </label>
            <label>
              <span>AIR CONDITIONING</span>
              <select
                value={hasAc ? "yes" : "no"}
                disabled={vehicleType === "bike"}
                onChange={(e) => setHasAc(e.target.value === "yes")}
              >
                <option value="yes">AC Available</option>
                <option value="no">Non-AC</option>
              </select>
            </label>
            <label>
              <span>DRIVING LICENCE DOCUMENT</span>
              <input
                type="file"
                accept="image/*,.pdf"
                onChange={(e) => {
                  const f = e.target.files?.[0] ?? null;
                  setLicenseFile(f);
                  if (f && f.type.startsWith("image/")) {
                    setLicensePreview(URL.createObjectURL(f));
                  }
                }}
              />
            </label>
            <label>
              <span>VEHICLE RC DOCUMENT (OPTIONAL)</span>
              <input
                type="file"
                accept="image/*,.pdf"
                onChange={(e) => {
                  const f = e.target.files?.[0] ?? null;
                  setRcFile(f);
                  if (f && f.type.startsWith("image/")) {
                    setRcPreview(URL.createObjectURL(f));
                  }
                }}
              />
            </label>
          </div>

          <div className="pv-preview-row">
            {licensePreview && (
              <div className="pv-doc-preview">
                <small>DRIVING LICENCE PREVIEW</small>
                <img src={licensePreview} alt="Driving licence preview" />
                {user.driver_license_image_path && (
                  <code>Stored: {user.driver_license_image_path}</code>
                )}
              </div>
            )}
            {rcPreview && (
              <div className="pv-doc-preview">
                <small>VEHICLE RC PREVIEW</small>
                <img src={rcPreview} alt="Vehicle RC preview" />
                {user.vehicle_rc_image_path && (
                  <code>Stored: {user.vehicle_rc_image_path}</code>
                )}
              </div>
            )}
          </div>

          <div className="pv-card-footer">
            <Button type="submit" disabled={submittingDriver}>
              {submittingDriver ? "Uploading..." : "Submit Driver Verification"}
            </Button>
          </div>
        </form>
      )}

      {/* Section 4: Virtual Security Wallet */}
      {section === "wallet" && (
        <WalletPanel
          user={user}
          backendConnected={backendConnected}
          onUserUpdated={onUserUpdated}
          onNotify={onNotify}
        />
      )}

      {/* Section 5: Driver Ratings & Feedback */}
      {section === "reviews" && (
        <section className="pv-card">
          <div className="pv-card-head">
            <div>
              <p className="eyebrow">PASSENGER FEEDBACK</p>
              <h2>Driver Ratings &amp; Reviews</h2>
            </div>
            <div className="pv-score-pill">
              <strong>{user.rating_count > 0 ? user.rating_avg.toFixed(1) : "—"}</strong>
              <span>{user.rating_count} reviews</span>
            </div>
          </div>

          {loadingFeedbacks ? (
            <p className="pv-subcopy">Loading feedback history...</p>
          ) : feedbacks.length === 0 ? (
            <p className="pv-subcopy">
              No passenger reviews submitted yet. Completed rides will display ratings and
              feedback here.
            </p>
          ) : (
            <div className="pv-feedback-list">
              {feedbacks.map((fb) => (
                <article
                  key={fb.id}
                  className={`pv-feedback-item ${fb.is_negative_report ? "flagged" : ""}`}
                >
                  <div className="pv-feedback-head">
                    <div className="avatar green">{fb.passenger_initials}</div>
                    <div>
                      <strong>{fb.passenger_name}</strong>
                      <small>
                        {new Date(fb.created_at).toLocaleDateString()} · Rating: {fb.rating}/5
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
              ))}
            </div>
          )}
        </section>
      )}
    </main>
  );
}
