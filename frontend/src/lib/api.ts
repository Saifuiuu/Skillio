export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export type Role = "candidate" | "employer" | "admin" | "interviewer";
export type UserStatus = "active" | "pending_verification" | "suspended";

export type JobType = "full_time" | "part_time" | "contract" | "internship";
export type WorkMode = "onsite" | "remote" | "hybrid";
export type JobCategory =
  | "frontend"
  | "backend"
  | "fullstack"
  | "mobile"
  | "data_science"
  | "devops"
  | "qa"
  | "security"
  | "other";
export type JobStatus = "active" | "closed_filled" | "inactive";
export type JobSource = "employer_posted" | "admin_added" | "scraped";

export type User = {
  id: string;
  email: string;
  full_name: string | null;
  role: Role;
  status: UserStatus;
  email_verified: boolean;
  has_password?: boolean;
  approved_at: string | null;
  created_at: string;
};

export type Job = {
  id: string;
  employer_id: string;
  title: string;
  company_name: string;
  description: string;
  location: string;
  job_type: JobType;
  work_mode: WorkMode;
  category: JobCategory;
  experience_min_years: number;
  experience_max_years: number;
  salary_min: number | null;
  salary_max: number | null;
  currency: string;
  skills: string[];
  source: JobSource;
  status: JobStatus;
  apply_url: string | null;
  last_seen_at: string | null;
  created_at: string;
  updated_at: string;
};

export type PaginatedJobs = {
  items: Job[];
  total: number;
  page: number;
  page_size: number;
};

export type JobWritePayload = {
  title: string;
  company_name: string;
  description: string;
  location: string;
  job_type: JobType;
  work_mode: WorkMode;
  category: JobCategory;
  experience_min_years: number;
  experience_max_years: number;
  salary_min: number | null;
  salary_max: number | null;
  currency: string;
  skills: string[];
  apply_url?: string | null;
};

export type JobListParams = {
  q?: string;
  location?: string;
  job_type?: JobType;
  work_mode?: WorkMode;
  category?: JobCategory;
  company?: string;
  skills?: string;
  experience?: number;
  salary_min?: number;
  page?: number;
  page_size?: number;
};

export type Match = {
  score: number;
  skill_overlap: number;
  experience_fit: number;
  semantic_similarity: number | null;
  classifier_probability: number | null;
  matched_skills: string[];
  missing_skills: string[];
  experience_known: boolean;
  candidate_experience_years: number | null;
  job_experience_min: number;
  job_experience_max: number;
};

export type ATSCompatibility = {
  score: number;
  skill_coverage: number;
  keyword_coverage: number;
  structure_score: number;
  matched_keywords: string[];
  missing_keywords: string[];
  recommendations: string[];
  is_heuristic_estimate: boolean;
};

export type JobMatch = {
  id: string;
  title: string;
  company_name: string;
  location: string;
  job_type: JobType;
  work_mode: WorkMode;
  category: JobCategory;
  salary_min: number | null;
  salary_max: number | null;
  currency: string;
  created_at: string;
  match: Match;
};

export type PaginatedJobMatches = {
  items: JobMatch[];
  total: number;
  page: number;
  page_size: number;
};

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

function errorMessage(detail: unknown): string {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail) && detail.length > 0) {
    const first = detail[0] as { msg?: string; loc?: (string | number)[] };
    const field = first.loc?.[first.loc.length - 1];
    const msg = (first.msg ?? "Invalid input").replace(/^Value error, /, "");
    return field ? `${field}: ${msg}` : msg;
  }
  return "Something went wrong";
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers);
  const isFormData =
    typeof FormData !== "undefined" && options.body instanceof FormData;
  // Let the browser set multipart boundary for FormData.
  if (options.body && !isFormData && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, {
      ...options,
      headers,
      credentials: "include",
    });
  } catch {
    throw new ApiError(0, "Something went wrong. Please check your internet connection or try again later.");
  }

  if (!res.ok) {
    const data = await res.json().catch(() => null);
    throw new ApiError(res.status, errorMessage(data?.detail));
  }
  return res.status === 204 ? (undefined as T) : (res.json() as Promise<T>);
}

let refreshing: Promise<boolean> | null = null;

async function refreshAccessToken(): Promise<boolean> {
  if (!refreshing) {
    refreshing = request<void>("/auth/refresh", { method: "POST" })
      .then(() => true)
      .catch(() => false)
      .finally(() => {
        refreshing = null;
      });
  }
  return refreshing;
}

async function authed<T>(path: string, options: RequestInit = {}): Promise<T> {
  try {
    return await request<T>(path, options);
  } catch (e) {
    if (e instanceof ApiError && e.status === 401 && (await refreshAccessToken())) {
      return request<T>(path, options);
    }
    throw e;
  }
}

export async function login(email: string, password: string) {
  await request<void>("/auth/login", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
}

export async function logout() {
  await request<void>("/auth/logout", { method: "POST" });
}

export async function register(
  email: string,
  password: string,
  role: "candidate" | "employer" | "interviewer",
  full_name: string
) {
  await request<User>("/auth/register", {
    method: "POST",
    body: JSON.stringify({ email, password, role, full_name }),
  });
}

export async function forgotPassword(email: string) {
  await request<void>("/auth/forgot-password", {
    method: "POST",
    body: JSON.stringify({ email }),
  });
}

export async function resetPassword(token: string, password: string) {
  await request<void>("/auth/reset-password", {
    method: "POST",
    body: JSON.stringify({ token, password }),
  });
}

export async function verifyEmail(token: string) {
  await request<void>("/auth/verify-email", {
    method: "POST",
    body: JSON.stringify({ token }),
  });
}

export async function resendVerification(email: string) {
  await request<void>("/auth/resend-verification", {
    method: "POST",
    body: JSON.stringify({ email }),
  });
}

export async function completeGoogleSignup(
  role: "candidate" | "employer" | "interviewer",
  full_name?: string
) {
  return request<User>("/auth/google/complete", {
    method: "POST",
    body: JSON.stringify({ role, full_name: full_name ?? null }),
  });
}

export async function getGooglePending(): Promise<{ full_name: string | null }> {
  try {
    return await authed<{ full_name: string | null }>("/auth/google/pending");
  } catch {
    return { full_name: null };
  }
}

export async function getSetPasswordPending(): Promise<{
  pending: boolean;
  full_name: string | null;
}> {
  return request<{ pending: boolean; full_name: string | null }>(
    "/auth/set-password/pending"
  );
}

export async function setPasswordAfterGoogle(password: string): Promise<User> {
  return request<User>("/auth/set-password", {
    method: "POST",
    body: JSON.stringify({ password }),
  });
}

export async function updateMe(payload: { full_name: string }): Promise<User> {
  return authed<User>("/auth/me", {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function fetchMe() {
  return authed<User>("/auth/me");
}

export type PaginatedUsers = {
  items: User[];
  total: number;
  page: number;
  page_size: number;
};

export type AdminUserListParams = {
  page?: number;
  page_size?: number;
  role?: Role;
  status?: UserStatus;
};

function toQuery(
  params: Record<string, string | number | boolean | undefined | null>
): string {
  const sp = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => {
    if (value === undefined || value === null || value === "") return;
    sp.set(key, String(value));
  });
  const q = sp.toString();
  return q ? `?${q}` : "";
}

export function listJobs(params: JobListParams = {}) {
  return request<PaginatedJobs>(
    `/jobs${toQuery(params as Record<string, string | number | undefined | null>)}`
  );
}

export function getJob(id: string) {
  return request<Job>(`/jobs/${id}`);
}

export function listMyJobs(page = 1, pageSize = 20) {
  return authed<PaginatedJobs>(
    `/jobs/mine${toQuery({ page, page_size: pageSize })}`
  );
}

export function createJob(payload: JobWritePayload) {
  return authed<Job>("/jobs", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function updateJob(id: string, payload: Partial<JobWritePayload>) {
  return authed<Job>(`/jobs/${id}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function closeJob(id: string) {
  return authed<Job>(`/jobs/${id}/close`, { method: "POST" });
}

export function listAdminUsers(params: AdminUserListParams = {}) {
  return authed<PaginatedUsers>(
    `/admin/users${toQuery(params as Record<string, string | number | undefined | null>)}`
  );
}

export function updateUserStatus(
  userId: string,
  status: Extract<UserStatus, "active" | "suspended">
) {
  return authed<User>(`/admin/users/${userId}/status`, {
    method: "PATCH",
    body: JSON.stringify({ status }),
  });
}

export function approveUser(userId: string) {
  return authed<User>(`/admin/users/${userId}/approve`, { method: "POST" });
}

export type ExtractionStatus = "ok" | "empty" | "failed";
export type ResumeStatus = "active" | "archived";
export type ParseStatus = "not_parsed" | "parsing" | "ok" | "failed";

export type EducationItem = {
  degree: string;
  institution: string;
  year?: number | string | null;
};

export type ExperienceItem = {
  title: string;
  company: string;
  duration_text?: string | null;
};

export type ParsedResume = {
  skills: string[];
  education: EducationItem[];
  experience: ExperienceItem[];
  total_experience_years: number | null;
  it_domain_confidence: number;
};

export type ApplicationStatus =
  | "applied"
  | "under_review"
  | "shortlisted"
  | "interview"
  | "selected"
  | "rejected"
  | "withdrawn";

export type EmployerApplicationStatus =
  | "under_review"
  | "shortlisted"
  | "interview"
  | "selected"
  | "rejected";

export type Application = {
  id: string;
  job_id: string;
  job_title: string;
  company_name: string;
  location: string;
  job_type: JobType;
  work_mode: WorkMode;
  job_status: JobStatus;
  resume_id: string;
  resume_title: string;
  status: ApplicationStatus;
  cover_note: string | null;
  withdraw_reason: string | null;
  employer_note: string | null;
  status_seen_at: string | null;
  created_at: string;
  updated_at: string;
  status_updated_at: string;
};

export type ApplicationEmployer = {
  id: string;
  job_id: string;
  candidate_id: string;
  candidate_full_name: string | null;
  candidate_email: string;
  resume_id: string;
  resume_title: string;
  status: ApplicationStatus;
  cover_note: string | null;
  withdraw_reason: string | null;
  employer_note: string | null;
  created_at: string;
  updated_at: string;
  status_updated_at: string;
  match_score: number | null;
  match_skills_missing: string[] | null;
};

export type PaginatedApplications = {
  items: Application[];
  total: number;
  page: number;
  page_size: number;
};

export type PaginatedEmployerApplications = {
  items: ApplicationEmployer[];
  total: number;
  page: number;
  page_size: number;
};

export type Resume = {
  id: string;
  title: string;
  original_filename: string;
  content_type: string;
  file_size_bytes: number;
  extraction_status: ExtractionStatus;
  status: ResumeStatus;
  parse_status: ParseStatus;
  created_at: string;
  updated_at: string;
  archived_at: string | null;
};

export type ResumeDetail = Resume & {
  extracted_text: string | null;
  parsed_data: ParsedResume | null;
  parsed_by: string | null;
  parsed_at: string | null;
  parse_error: string | null;
};

export function listResumes(status: ResumeStatus = "active") {
  return authed<Resume[]>(`/resumes?status=${status}`);
}

export function getResume(id: string) {
  return authed<ResumeDetail>(`/resumes/${id}`);
}

export function parseResume(id: string) {
  return authed<Resume>(`/resumes/${id}/parse`, { method: "POST" });
}

export function uploadResume(title: string, file: File) {
  const body = new FormData();
  body.append("title", title);
  body.append("file", file);
  return authed<Resume>("/resumes", { method: "POST", body });
}

export function renameResume(id: string, title: string) {
  return authed<Resume>(`/resumes/${id}`, {
    method: "PATCH",
    body: JSON.stringify({ title }),
  });
}

export function archiveResume(id: string) {
  return authed<Resume>(`/resumes/${id}/archive`, { method: "POST" });
}

async function fetchAuthedBlob(path: string): Promise<Response> {
  const doFetch = () =>
    fetch(`${API_URL}${path}`, { credentials: "include" });

  let res = await doFetch();
  if (res.status === 401 && (await refreshAccessToken())) {
    res = await doFetch();
  }
  if (!res.ok) {
    const data = await res.json().catch(() => null);
    throw new ApiError(res.status, errorMessage(data?.detail));
  }
  return res;
}

export async function downloadResumeFile(id: string, fallbackName: string) {
  const res = await fetchAuthedBlob(`/resumes/${id}/file`);
  const blob = await res.blob();
  const disposition = res.headers.get("Content-Disposition") ?? "";
  const utfMatch = /filename\*=UTF-8''([^;]+)/i.exec(disposition);
  const plainMatch = /filename="([^"]+)"/i.exec(disposition);
  const filename = utfMatch
    ? decodeURIComponent(utfMatch[1])
    : plainMatch?.[1] ?? fallbackName;

  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

export function applyToJob(payload: {
  job_id: string;
  resume_id: string;
  cover_note?: string | null;
}) {
  return authed<Application>("/applications", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function listMyApplications(
  params: {
    page?: number;
    page_size?: number;
    status?: ApplicationStatus;
  } = {}
) {
  return authed<PaginatedApplications>(
    `/applications/mine${toQuery(params as Record<string, string | number | undefined | null>)}`
  );
}

export function withdrawApplication(id: string, reason?: string | null) {
  return authed<Application>(`/applications/${id}/withdraw`, {
    method: "POST",
    body: JSON.stringify({ reason: reason?.trim() || null }),
  });
}

export function listJobApplications(
  jobId: string,
  params: {
    page?: number;
    page_size?: number;
    status?: ApplicationStatus;
    sort?: "newest" | "match";
  } = {}
) {
  return authed<PaginatedEmployerApplications>(
    `/jobs/${jobId}/applications${toQuery(params as Record<string, string | number | undefined | null>)}`
  );
}

export function updateApplicationStatus(
  applicationId: string,
  status: EmployerApplicationStatus,
  note?: string | null
) {
  return authed<ApplicationEmployer>(`/applications/${applicationId}/status`, {
    method: "PATCH",
    body: JSON.stringify({ status, note: note?.trim() || null }),
  });
}

export function listApplicationUpdates() {
  return authed<Application[]>("/applications/updates");
}

export function markApplicationSeen(applicationId: string) {
  return authed<Application>(`/applications/${applicationId}/seen`, {
    method: "PATCH",
  });
}

export async function downloadApplicationResume(
  applicationId: string,
  fallbackName = "resume.pdf"
) {
  const res = await fetchAuthedBlob(`/applications/${applicationId}/resume`);
  const blob = await res.blob();
  const disposition = res.headers.get("Content-Disposition") ?? "";
  const utfMatch = /filename\*=UTF-8''([^;]+)/i.exec(disposition);
  const plainMatch = /filename="([^"]+)"/i.exec(disposition);
  const filename = utfMatch
    ? decodeURIComponent(utfMatch[1])
    : plainMatch?.[1] ?? fallbackName;

  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

export function getJobMatch(jobId: string, resumeId: string): Promise<Match> {
  const query = toQuery({ resume_id: resumeId });
  return authed<Match>(`/matching/jobs/${jobId}${query}`);
}

export function getATSCompatibility(
  jobId: string,
  resumeId: string
): Promise<ATSCompatibility> {
  return authed<ATSCompatibility>(
    `/matching/ats${toQuery({ job_id: jobId, resume_id: resumeId })}`
  );
}

export function getRecommendations(params: {
  resume_id: string;
  page?: number;
  page_size?: number;
  min_score?: number;
}): Promise<PaginatedJobMatches> {
  const query = toQuery(params as Record<string, string | number | undefined | null>);
  return authed<PaginatedJobMatches>(`/matching/recommendations${query}`);
}

export type CandidateProfile = {
  user_id: string;
  full_name: string | null;
  email: string;
  headline: string | null;
  phone: string | null;
  location: string | null;
  summary: string | null;
  skills: string[];
  linkedin_url: string | null;
  github_url: string | null;
  portfolio_url: string | null;
};

export type CandidateProfileUpdate = Omit<
  CandidateProfile,
  "user_id" | "email"
>;

export type EmployerProfile = {
  user_id: string;
  company_name: string | null;
  website: string | null;
  industry: string | null;
  company_size: string | null;
  location: string | null;
  description: string | null;
  linkedin_url: string | null;
};

export type EmployerProfileUpdate = Omit<EmployerProfile, "user_id">;

export function getCandidateProfile() {
  return authed<CandidateProfile>("/profiles/candidate");
}

export function updateCandidateProfile(payload: CandidateProfileUpdate) {
  return authed<CandidateProfile>("/profiles/candidate", {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function getEmployerProfile() {
  return authed<EmployerProfile>("/profiles/employer");
}

export function updateEmployerProfile(payload: EmployerProfileUpdate) {
  return authed<EmployerProfile>("/profiles/employer", {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export type AggregationSource = {
  provider:
    | "greenhouse"
    | "lever"
    | "ashby"
    | "smartrecruiters"
    | "workable"
    | "recruitee";
  board: string;
  company_name: string;
};

export type AggregationSourceResult = {
  source_id?: string;
  name?: string;
  provider?: string;
  board?: string;
  status:
    | "succeeded"
    | "failed"
    | "blocked_by_robots"
    | "needs_attention"
    | "paused"
    | "disabled";
  adapter_used?: string | null;
  adapters_failed?: {
    adapter: string;
    status: string;
    reason: string;
    duration_ms?: number;
  }[];
  jobs_found?: number;
  jobs_new?: number;
  jobs_updated?: number;
  duration_ms?: number;
  blocked_by_robots?: boolean;
  needs_attention?: boolean;
  is_paused?: boolean;
  fetched?: number;
  imported?: number;
  warnings?: string[];
  error?: string | null;
};

export type AggregationRun = {
  id: string;
  status: "pending" | "running" | "completed" | "failed";
  trigger: "startup" | "scheduled" | "manual";
  requested_sources: Record<string, unknown>[];
  source_results: AggregationSourceResult[];
  imported_count: number;
  error: string | null;
  scheduled_for: string | null;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
};

export type AggregationSourceStatus = {
  source_id: string;
  name: string;
  enabled: boolean;
  needs_attention: boolean;
  attention_reason: string | null;
  consecutive_failures: number;
  is_paused: boolean;
};

export type AggregationSchedulerStatus = {
  scheduler_enabled: boolean;
  run_on_startup: boolean;
  startup_cooldown_minutes: number;
  next_scheduled_at: string | null;
  sources: AggregationSourceStatus[];
};

export type AggregatedJob = {
  id: string;
  title: string;
  company_name: string;
  description: string;
  location: string;
  apply_url: string;
  last_seen_at: string;
};

export type PaginatedAggregatedJobs = {
  items: AggregatedJob[];
  total: number;
  page: number;
  page_size: number;
};

export function startJobAggregation(sources: AggregationSource[]) {
  return authed<AggregationRun>("/admin/jobs/aggregate", {
    method: "POST",
    body: JSON.stringify({ sources }),
  });
}

export function getJobAggregationRun(runId: string) {
  return authed<AggregationRun>(`/admin/jobs/aggregate/${runId}`);
}

export function listJobAggregationRuns(limit = 20) {
  return authed<AggregationRun[]>(`/admin/jobs/aggregate/runs${toQuery({ limit })}`);
}

export function getAggregationSchedulerStatus() {
  return authed<AggregationSchedulerStatus>("/admin/jobs/aggregate/scheduler");
}

export function listAggregatedJobs(params: {
  q?: string;
  location?: string;
  page?: number;
  page_size?: number;
} = {}) {
  return request<PaginatedAggregatedJobs>(
    `/aggregated-jobs${toQuery(params as Record<string, string | number | undefined | null>)}`
  );
}

// --- Admin analytics (read-only, aggregate-only) ---

export type AnalyticsDaysFilter = 7 | 30 | 90;

export type AnalyticsOverview = {
  total_users: number;
  users_by_role: Record<string, number>;
  users_by_status: Record<string, number>;
  total_platform_jobs: number;
  jobs_by_status: Record<string, number>;
  total_applications: number;
  active_resumes: number;
};

export type AnalyticsCategoryCount = {
  category: string;
  count: number;
};

export type ApplicationsAnalytics = {
  days: number | null;
  total_applications: number;
  by_status: Record<string, number>;
  by_category: AnalyticsCategoryCount[];
};

export type SkillSupplyDemand = {
  skill: string;
  supply: number;
  demand: number;
  gap: number;
};

export type SkillsSource = "platform" | "all" | "scraped";

export type SkillsAnalytics = {
  source: SkillsSource;
  limit: number;
  total_skills: number;
  items: SkillSupplyDemand[];
};

export type ScraperSourceHealthStatus =
  | "healthy"
  | "needs_attention"
  | "needs_config"
  | "disabled"
  | "paused";

export type ScraperSourceHealth = {
  source_key: string;
  name: string;
  status: ScraperSourceHealthStatus;
  enabled: boolean;
  is_paused: boolean;
  needs_config: boolean;
  needs_attention: boolean;
  attention_reason: string | null;
  consecutive_failures: number;
  last_successful_run_at: string | null;
  job_count: number;
  error_count: number;
  filtered_out_count: number | null;
};

export type ScraperHealth = {
  total_sources: number;
  missing_fields: string[];
  sources: ScraperSourceHealth[];
};

export function getAdminAnalyticsOverview() {
  return authed<AnalyticsOverview>("/admin/analytics/overview");
}

export function getAdminApplicationsAnalytics(days?: AnalyticsDaysFilter) {
  return authed<ApplicationsAnalytics>(
    `/admin/analytics/applications${toQuery({ days })}`
  );
}

export function getAdminSkillsAnalytics(
  limit = 15,
  source: SkillsSource = "platform"
) {
  return authed<SkillsAnalytics>(
    `/admin/analytics/skills${toQuery({ limit, source })}`
  );
}

export function getAdminScraperHealth() {
  return authed<ScraperHealth>("/admin/analytics/scraper-health");
}
