"use strict";

/* GeneWeaver research dashboard.
 * Uses only the existing API. Analytics summarize returned records;
 * they do not perform additional scientific processing.
 */

const $ = (id) => document.getElementById(id);
const API_PREFIX = (
    document.querySelector('meta[name="api-prefix"]')?.content || "/api/v1"
).replace(/\/$/, "");
const UUID_PATTERN = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const REQUEST_TIMEOUT = 15000;
const POLLING_INTERVAL = 2000;
const ACTIVE_STATUSES = new Set(["pending", "queued", "running", "processing"]);

let activeJobId = null;
let isSubmitting = false;
let referenceGeneration = 0;
let completedSnapshot = null;

function setText(id, value) {
    const element = $(id);
    if (element) element.textContent = value ?? "--";
}

function showMessage(id, message, isError = false) {
    const element = $(id);
    if (!element) return;
    element.hidden = false;
    element.textContent = message;
    element.classList.toggle("error", isError);
}

function hideMessage(id) {
    const element = $(id);
    if (!element) return;
    element.hidden = true;
    element.textContent = "";
    element.classList.remove("error");
}

class APIError extends Error {
    constructor(message, status, requestId = null, details = null) {
        super(message);
        this.name = "APIError";
        this.status = status;
        this.requestId = requestId;
        this.details = details;
    }
}

function extractErrorMessage(data, status) {
    const detail = data?.error?.message ?? data?.detail ?? data?.message;
    if (typeof detail === "string" && detail) return detail;
    if (Array.isArray(detail)) {
        return detail.map((item) => {
            const field = Array.isArray(item?.loc) ? item.loc.join(".") : "Input";
            return `${field}: ${item?.msg || "Invalid value"}`;
        }).join("; ");
    }
    const messages = {
        400: "Invalid request.",
        401: "Authentication is required.",
        403: "Access denied.",
        404: "The requested resource was not found.",
        409: "The request conflicts with an existing resource.",
        422: "Please check the submitted input values.",
        429: "Too many requests. Please try again later.",
        500: "An internal server error occurred.",
        503: "The service is temporarily unavailable."
    };
    return messages[status] || `Request failed (${status}).`;
}

function formatError(error) {
    const message = error?.message || "An unexpected error occurred.";
    return error?.requestId ? `${message}\nRequest ID: ${error.requestId}` : message;
}

async function apiRequest(path, options = {}) {
    const controller = new AbortController();
    const { signal: externalSignal, ...fetchOptions } = options;
    const abortFromCaller = () => controller.abort();
    if (externalSignal?.aborted) controller.abort();
    else externalSignal?.addEventListener("abort", abortFromCaller, { once: true });

    const timeout = setTimeout(() => controller.abort(), REQUEST_TIMEOUT);
    try {
        const response = await fetch(`${API_PREFIX}${path}`, {
            ...fetchOptions,
            cache: "no-store",
            headers: { Accept: "application/json", ...fetchOptions.headers },
            signal: controller.signal
        });
        const requestId = response.headers.get("X-Request-ID");
        const content = await response.text();
        let data = null;
        let invalidJSON = false;
        if (content.trim()) {
            try { data = JSON.parse(content); }
            catch { invalidJSON = true; }
        }
        if (!response.ok) {
            throw new APIError(
                extractErrorMessage(data, response.status),
                response.status,
                requestId || data?.request_id,
                data?.error?.details ?? data?.detail
            );
        }
        if (invalidJSON || data === null) {
            throw new APIError("The API returned an invalid or empty JSON response.", response.status, requestId);
        }
        return data;
    } catch (error) {
        if (externalSignal?.aborted) throw error;
        if (error instanceof APIError) throw error;
        if (error.name === "AbortError") {
            throw new APIError("The request timed out. Check the server and try again.", 0);
        }
        if (error instanceof TypeError) {
            throw new APIError("Unable to connect to the GeneWeaver API.", 0);
        }
        throw error;
    } finally {
        clearTimeout(timeout);
        externalSignal?.removeEventListener("abort", abortFromCaller);
    }
}

function formatNumber(value) {
    return typeof value === "number" && Number.isFinite(value)
        ? value.toLocaleString("en-US", { maximumFractionDigits: 2 })
        : "--";
}

function normalizeSequence() {
    return $("sequence").value.replace(/\s/g, "").toUpperCase();
}

// This local execution mode accepts unambiguous DNA only.
function validSequence(sequence) {
    return sequence.length >= 1 && sequence.length <= 256 && /^[ACGT]+$/.test(sequence);
}

function updateSequencePreview() {
    const sequence = normalizeSequence();
    const valid = validSequence(sequence);
    const gcCount = (sequence.match(/[GC]/g) || []).length;
    setText("sequence-length", `${sequence.length} bases`);
    setText("gc-content", valid ? `GC: ${(100 * gcCount / sequence.length).toFixed(1)}%` : "GC: --");
    setText("sequence-validity", !sequence
        ? "Enter a DNA sequence"
        : valid ? "Valid sequence format" : "Enter 1-256 A, C, G or T bases.");

    const fragment = document.createDocumentFragment();
    for (const base of sequence.slice(0, 256)) {
        const cell = document.createElement("span");
        cell.className = `base base-${/^[ACGT]$/.test(base) ? base : "invalid"}`;
        cell.textContent = base;
        fragment.appendChild(cell);
    }
    $("sequence-preview").replaceChildren(fragment);
    $("submit-button").disabled = isSubmitting || !valid;
}

async function checkHealth() {
    try {
        const data = await apiRequest("/health");
        const status = String(data?.status ?? "unknown");
        const healthy = ["healthy", "ok", "up", "operational"].includes(status.toLowerCase());
        setText("health-status", healthy ? "API operational" : `API: ${status}`);
        setText("api-metric", status);
        setText("version-metric", data.version ?? data.app_version);
        $("health-status").classList.toggle("error", !healthy);
    } catch {
        setText("health-status", "API unavailable");
        setText("api-metric", "Unavailable");
        setText("version-metric", "--");
        $("health-status").classList.add("error");
    }
}

const REFERENCE_FIELDS = [
    "reference-name", "reference-version", "reference-count", "reference-bases",
    "reference-kmers", "reference-positions", "reference-kmer-size", "reference-backend",
    "reference-checksum", "reference-type", "reference-index-type"
];

async function loadReferenceStatistics() {
    const generation = ++referenceGeneration;
    $("reference-refresh").disabled = true;
    setText("reference-status", "Loading reference information...");
    for (const id of REFERENCE_FIELDS) setText(id, "--");
    try {
        const data = await apiRequest("/references/statistics");
        if (generation !== referenceGeneration) return;
        const stats = data?.statistics;
        if (!data || !stats || typeof stats !== "object" || Array.isArray(stats)) {
            throw new Error("Unexpected reference statistics response.");
        }
        setText("reference-name", data.identifier ?? data.reference_genome ?? data.reference_id);
        setText("reference-version", data.version ?? data.reference_dataset_version);
        setText("reference-checksum", data.checksum ?? data.reference_dataset_checksum);
        setText("reference-count", formatNumber(stats.sequence_count));
        setText("reference-bases", formatNumber(stats.total_bases));
        setText("reference-kmers", formatNumber(stats.unique_kmers));
        setText("reference-positions", formatNumber(stats.indexed_positions));
        setText("reference-kmer-size", formatNumber(stats.kmer_size));
        setText("reference-backend", data.execution_backend ?? data.compute_backend);
        setText("reference-type", data.dataset_type);
        setText("reference-index-type", data.index_type);
        setText("reference-status", "Reference statistics loaded.");
    } catch (error) {
        if (generation === referenceGeneration) {
            setText("reference-status", `Reference statistics unavailable: ${formatError(error)}`);
        }
    } finally {
        if (generation === referenceGeneration) $("reference-refresh").disabled = false;
    }
}

function statusOf(data) {
    return String(data?.status ?? "unknown").toLowerCase();
}

// The backend stores UTC timestamps. SQLite may omit the timezone suffix.
function parseTimestamp(value) {
    if (typeof value !== "string" || !value.trim()) return null;
    const timestamp = value.trim();
    const hasZone = /(?:Z|[+-]\d{2}:?\d{2})$/i.test(timestamp);
    const milliseconds = Date.parse(hasZone ? timestamp : `${timestamp}Z`);
    return Number.isFinite(milliseconds) ? milliseconds : null;
}

function formatTimestamp(value) {
    const milliseconds = parseTimestamp(value);
    if (milliseconds === null) return "--";
    return new Date(milliseconds).toISOString().replace("T", " ").replace("Z", " UTC");
}

function formatDuration(start, end) {
    const first = parseTimestamp(start);
    const last = parseTimestamp(end);
    if (first === null || last === null || last < first) return "--";
    const seconds = (last - first) / 1000;
    return seconds < 1 ? `${Math.round(seconds * 1000)} ms` : `${seconds.toFixed(2)} s`;
}

function clearAnalysis() {
    completedSnapshot = null;
    $("analysis-panel").hidden = true;
    $("analysis-csv").disabled = true;
    $("analysis-json").disabled = true;
    $("analysis-report").disabled = true;
    $("analysis-chart").replaceChildren();
    for (const id of ["analysis-count", "analysis-exact", "analysis-mean",
        "analysis-highest", "analysis-checksum", "analysis-coverage"]) {
        setText(id, "--");
    }
    setText("analysis-note", "");
    setText("analysis-export-message", "");
}

function clearJobView() {
    $("job-details").hidden = true;
    $("job-progress").value = 0;
    setText("progress-label", "0%");
    setText("job-status", "--");
    setText("job-metric", "No job");

}

function isMismatchCount(value) {
    return Number.isInteger(value) && value >= 0;
}

function summarizeResults(results) {
    const counts = new Map();
    const scores = [];
    let exact = 0;
    let validMismatchRows = 0;
    for (const item of results) {
        const count = item.mismatch_count;
        if (isMismatchCount(count)) {
            validMismatchRows++;
            if (count === 0) exact++;
            counts.set(count, (counts.get(count) || 0) + 1);
        }
        if (typeof item.score === "number" && Number.isFinite(item.score)) {
            scores.push(item.score);
        }
    }
    return {
        returned: results.length,
        exact: validMismatchRows === 0 && results.length > 0 ? null : exact,
        mismatchRows: validMismatchRows,
        scoredRows: scores.length,
        mean: scores.length ? scores.reduce((sum, value) => sum + value, 0) / scores.length : null,
        highest: scores.length ? Math.max(...scores) : null,
        distribution: [...counts.entries()].sort((left, right) => left[0] - right[0])
    };
}

function validTotal(value) {
    return Number.isInteger(value) && value >= 0;
}

function renderAnalytics(data, results) {
    const summary = summarizeResults(results);
    const total = validTotal(data.total_results) ? data.total_results : null;
    const truncated = data.results_truncated === true ||
        (total !== null && total > results.length);
    const complete = !truncated && total === results.length;

    setText("analysis-count", formatNumber(summary.returned));
    setText("analysis-exact", formatNumber(summary.exact));
    setText("analysis-mean", formatNumber(summary.mean));
    setText("analysis-highest", formatNumber(summary.highest));
    setText("analysis-checksum", data.reference_dataset_checksum);
    setText("analysis-coverage", total === null
        ? `${results.length} returned; total unavailable`
        : `${results.length} of ${total} stored results`);

    const notes = [];
    if (truncated) notes.push("Partial response: analytics and exports cover only returned records.");
    else if (complete) notes.push("All stored result records are included in this response.");
    else notes.push("Completeness could not be confirmed from the API response.");
    if (summary.mismatchRows < results.length) notes.push("Some mismatch counts were unavailable.");
    if (summary.scoredRows < results.length) notes.push(`Scores available for ${summary.scoredRows} of ${results.length} returned records.`);
    notes.push("Reported scores are descriptive, not editing probabilities or clinical predictions.");
    setText("analysis-note", notes.join(" "));

    const bins = summary.distribution.map(([mismatches, count]) => ({
        label: mismatches + (mismatches === 1 ? " mismatch" : " mismatches"), count
    }));
    drawBars($("analysis-chart"), bins, Math.max(1, ...bins.map((bin) => bin.count)),
        "No reported mismatch counts to chart.");
    completedSnapshot = { data, results, summary, total, truncated, complete };
    $("analysis-panel").hidden = false;
    $("analysis-csv").disabled = false;
    $("analysis-json").disabled = false;
    $("analysis-report").disabled = false;
}

function renderResults(data) {
    $("results-body").replaceChildren();
    clearAnalysis();
    setText("results-metric", validTotal(data.total_results) ? formatNumber(data.total_results) : "--");
    if (statusOf(data) !== "completed") {
        setText("results-summary", "Finalized scientific results are not available.");
        return;
    }
    if (!Array.isArray(data.results) || data.results.some((row) => !row || typeof row !== "object" || Array.isArray(row))) {
        setText("results-summary", "Result records are unavailable in the API response.");
        return;
    }
    const results = data.results;
    const fragment = document.createDocumentFragment();
    for (const result of results) {
        const row = document.createElement("tr");
        const values = [
            result.chromosome, result.start_position, result.end_position, result.strand,
            result.target_sequence, result.pam_sequence, result.mismatch_count,
            typeof result.score === "number" ? formatNumber(result.score) : result.score
        ];
        for (const value of values) {
            const cell = document.createElement("td");
            cell.textContent = value ?? "--";
            row.appendChild(cell);
        }
        fragment.appendChild(row);
    }
    $("results-body").appendChild(fragment);
    const total = validTotal(data.total_results) ? data.total_results : null;
    const partial = data.results_truncated === true || (total !== null && total > results.length);
    const summary = total === 0 && results.length === 0
        ? "The completed job has no stored alignment results."
        : total === null
            ? `Showing ${results.length} returned results.`
            : `Showing ${results.length} of ${total} stored results.`;
    setText("results-summary", "Job " + data.job_id + ". " + summary + (partial ? " Additional results are not shown." : ""));
    renderAnalytics(data, results);
}

function renderJob(data) {
    if (!data || typeof data !== "object" || !UUID_PATTERN.test(String(data.job_id ?? ""))) {
        throw new Error("Invalid job response.");
    }
    const status = statusOf(data);
    $("job-details").hidden = false;
    setText("job-status", status);
    setText("job-metric", status);
    const progress = data.progress;
    if (typeof progress === "number" && Number.isFinite(progress) && progress >= 0 && progress <= 100) {
        $("job-progress").value = progress;
        setText("progress-label", `${progress}%`);
    } else {
        $("job-progress").removeAttribute("value");
        setText("progress-label", "Progress unavailable");
    }
    setText("detail-id", data.job_id);
    setText("detail-genome", data.reference_genome);
    setText("detail-version", data.reference_dataset_version);
    setText("detail-backend", data.compute_backend);
    setText("detail-algorithm", [data.algorithm_name, data.algorithm_version].filter(Boolean).join(" ") || "--");
    setText("detail-created", formatTimestamp(data.created_at));
    setText("detail-queue-time", formatDuration(data.created_at, data.started_at));
    setText("detail-execution-time", formatDuration(data.started_at, data.completed_at));
    setText("detail-checksum", data.reference_dataset_checksum);
    setText("detail-sequence", data.guide_sequence);

    if (status === "failed") {
        showMessage("lookup-message", data.error_message || "Alignment processing failed.", true);
    } else if (status === "completed") {
        if (Array.isArray(data.results)) {
            showMessage("lookup-message", "Alignment job completed. Open Scientific output to view the report.");
        } else {
            showMessage("lookup-message", "Job completed, but the API did not return its result records.", true);
        }
    } else if (status === "pending" || status === "queued") {
        showMessage("lookup-message", "Job is waiting for the background worker.");
    } else if (status === "running" || status === "processing") {
        showMessage("lookup-message", "Alignment job is processing.");
    } else {
        showMessage("lookup-message", `Job retrieved. Status: ${status}`);
    }
}

// The browser stores identifiers only. Scientific records remain server-owned.
const HISTORY_LIMIT = 50;
const HISTORY_KEY = "geneweaver.research.v2:" + API_PREFIX;
const trackedJobs = new Map();
let selectedReportId = null;
let followActiveReport = true;
let historyTimer = null;
let historyBusy = false;

function rememberWorkspace() {
    try {
        localStorage.setItem(HISTORY_KEY, JSON.stringify({
            ids: [...trackedJobs.keys()],
            active: activeJobId,
            selected: selectedReportId,
            follow: followActiveReport
        }));
    } catch {
        setText("history-storage", "Browser storage is unavailable. Keep your job UUIDs; history cannot survive a page reload.");
    }
}

function restoreWorkspace() {
    try {
        const saved = JSON.parse(localStorage.getItem(HISTORY_KEY) || "null");
        if (!saved || !Array.isArray(saved.ids)) return;
        for (const id of saved.ids.slice(0, HISTORY_LIMIT)) {
            if (typeof id === "string" && UUID_PATTERN.test(id)) {
                const key = id.toLowerCase();
                trackedJobs.set(key, { id: key, data: null, error: null, loading: false, provisional: false });
            }
        }
        activeJobId = trackedJobs.has(saved.active) ? saved.active : null;
        selectedReportId = trackedJobs.has(saved.selected) ? saved.selected : null;
        followActiveReport = saved.follow !== false;
        if (activeJobId) $("job-id").value = activeJobId;
    } catch {
        setText("history-storage", "Saved history could not be read. You can still retrieve jobs using their UUID.");
    }
}

function trackJob(jobId, provisional = false) {
    const id = String(jobId).toLowerCase();
    if (trackedJobs.has(id)) return trackedJobs.get(id);
    if (trackedJobs.size >= HISTORY_LIMIT) {
        showMessage("lookup-message", "History is full. Remove a tracked ID before tracking another job.", true);
        return null;
    }
    const entry = { id, data: null, error: null, loading: false, provisional };
    // Most recently tracked jobs appear first.
    const previous = [...trackedJobs.entries()];
    trackedJobs.clear();
    trackedJobs.set(id, entry);
    for (const [key, old] of previous) trackedJobs.set(key, old);
    rememberWorkspace();
    renderHistory();
    return entry;
}

function reportAvailable(entry) {
    return statusOf(entry?.data) === "completed" &&
        Array.isArray(entry.data.results) &&
        entry.data.results.every((row) => row && typeof row === "object" && !Array.isArray(row));
}

function chooseReport(id, manual = false) {
    const entry = trackedJobs.get(id);
    if (!reportAvailable(entry)) return;
    selectedReportId = id;
    if (manual) followActiveReport = false;
    renderResults(entry.data);
    setText("report-state", entry.error ? "Last verified response • refresh failed" : "Completed • " + id.slice(0, 8));
    rememberWorkspace();
}

function makeBar(label, count, maximum, description) {
    const row = document.createElement("div");
    row.className = "research-bar";
    const name = document.createElement("span");
    name.className = "research-bar-label";
    name.textContent = label;
    if (description) name.title = description;
    const track = document.createElement("div");
    track.className = "research-bar-track";
    track.setAttribute("aria-hidden", "true");
    const fill = document.createElement("span");
    fill.className = "research-bar-fill";
    fill.style.width = `${100 * count / Math.max(1, maximum)}%`;
    track.appendChild(fill);
    const value = document.createElement("span");
    value.className = "research-bar-value";
    value.textContent = formatNumber(count);
    row.append(name, track, value);
    return row;
}

function drawBars(element, items, maximum, emptyMessage) {
    const fragment = document.createDocumentFragment();
    if (!items.length) {
        const empty = document.createElement("p");
        empty.className = "muted";
        empty.textContent = emptyMessage;
        fragment.appendChild(empty);
    } else {
        const scale = document.createElement("div");
        scale.className = "research-chart-scale";
        for (const label of ["0", formatNumber(maximum)]) {
            const value = document.createElement("span");
            value.textContent = label;
            scale.appendChild(value);
        }
        fragment.appendChild(scale);
        for (const item of items) fragment.appendChild(makeBar(item.label, item.count, maximum, item.description));
    }
    element.replaceChildren(fragment);
}

function historyCategory(entry) {
    if (entry.error) return "unknown";
    const status = statusOf(entry.data);
    if (ACTIVE_STATUSES.has(status) || (entry.provisional && !entry.data)) return "active";
    if (status === "completed") return "completed";
    if (["failed", "cancelled"].includes(status)) return "failed";
    return "unknown";
}

function forgetTrackedJob(id) {
    trackedJobs.delete(id);
    if (activeJobId === id) {
        activeJobId = null;
        $("job-id").value = "";
        clearJobView();
        hideMessage("lookup-message");
    }
    if (selectedReportId === id) {
        selectedReportId = null;
        completedSnapshot = null;
        clearAnalysis();
        $("results-body").replaceChildren();
        setText("results-summary", "Select a completed report.");
        setText("results-metric", "--");
        setText("report-state", "Awaiting results");
        const other = [...trackedJobs.values()].find(reportAvailable);
        if (other) chooseReport(other.id);
    }
    rememberWorkspace();
    renderHistory();
}

function renderHistory() {
    const entries = [...trackedJobs.values()];
    const counts = { completed: 0, active: 0, failed: 0, unknown: 0 };
    for (const entry of entries) counts[historyCategory(entry)]++;
    setText("tracked-metric", entries.length);
    setText("history-total", entries.length);
    for (const [category, count] of Object.entries(counts)) setText("history-" + category, count);

    const filter = $("history-filter").value;
    const fragment = document.createDocumentFragment();
    for (const entry of entries) {
        if (filter !== "all" && filter !== historyCategory(entry)) continue;
        const data = entry.data;
        const row = document.createElement("tr");
        const identity = document.createElement("td");
        const id = document.createElement("span");
        id.className = "history-id";
        id.textContent = entry.id.slice(0, 8) + "…";
        id.title = entry.id;
        const date = document.createElement("small");
        date.className = "history-date";
        date.textContent = formatTimestamp(data?.created_at);
        identity.append(id, date);
        const statusCell = document.createElement("td");
        const status = entry.error ? "unavailable" : data ? statusOf(data) : entry.provisional ? "pending" : "loading";
        const badge = document.createElement("span");
        badge.className = "research-state " + (["completed", "pending", "running", "queued", "processing", "failed", "cancelled", "unavailable"].includes(status) ? status : "unknown");
        badge.textContent = status;
        statusCell.appendChild(badge);
        if (entry.error) {
            const explanation = document.createElement("small");
            explanation.className = "history-date";
            explanation.textContent = entry.error;
            statusCell.appendChild(explanation);
        }
        const total = document.createElement("td");
        total.textContent = validTotal(data?.total_results) ? formatNumber(data.total_results) : "--";
        const duration = document.createElement("td");
        duration.textContent = formatDuration(data?.started_at, data?.completed_at);
        const actions = document.createElement("td");
        const buttons = document.createElement("div");
        buttons.className = "history-buttons";
        const open = document.createElement("button");
        open.type = "button";
        open.className = "secondary";
        open.textContent = reportAvailable(entry) ? "Open report" : "Track";
        open.addEventListener("click", () => {
            startJobLookup(entry.id);
            if (reportAvailable(entry)) {
                chooseReport(entry.id, true);
                renderHistory();
                $("results").scrollIntoView({ behavior: "auto" });
            } else $("jobs").scrollIntoView({ behavior: "auto" });
        });
        const remove = document.createElement("button");
        remove.type = "button";
        remove.className = "secondary forget";
        remove.textContent = "Remove";
        remove.setAttribute("aria-label", "Remove job " + entry.id + " from browser history");
        remove.addEventListener("click", () => forgetTrackedJob(entry.id));
        buttons.append(open, remove);
        actions.appendChild(buttons);
        row.append(identity, statusCell, total, duration, actions);
        fragment.appendChild(row);
    }
    if (!fragment.childNodes.length) {
        const row = document.createElement("tr");
        const cell = document.createElement("td");
        cell.colSpan = 5;
        cell.textContent = entries.length ? "No jobs match this filter." : "Submit a job or retrieve an existing UUID to start your history.";
        row.appendChild(cell);
        fragment.appendChild(row);
    }
    $("history-body").replaceChildren(fragment);

    const reports = entries.filter(reportAvailable);
    const select = $("report-select");
    const options = document.createDocumentFragment();
    const placeholder = document.createElement("option");
    placeholder.value = "";
    placeholder.textContent = reports.length ? "Choose a completed job" : "No completed reports loaded";
    options.appendChild(placeholder);
    for (const entry of reports) {
        const option = document.createElement("option");
        option.value = entry.id;
        option.textContent = entry.id.slice(0, 8) + "… • " + formatTimestamp(entry.data.created_at) +
            " • " + entry.data.results.length + " returned" + (entry.error ? " (last verified)" : "");
        options.appendChild(option);
    }
    select.replaceChildren(options);
    select.value = selectedReportId || "";
    select.disabled = reports.length === 0;

    const chartEntries = entries.filter((entry) =>
        !entry.error && statusOf(entry.data) === "completed" && validTotal(entry.data.total_results)
    ).slice(0, 10);
    const items = chartEntries.map((entry) => ({
        label: entry.id.slice(0, 8) + "…",
        count: entry.data.total_results,
        description: entry.id
    }));
    drawBars($("history-chart"), items, Math.max(1, ...items.map((item) => item.count)),
        "Completed jobs with reported totals will appear here.");
    const durations = entries.filter((entry) =>
        !entry.error && statusOf(entry.data) === "completed"
    ).map((entry) => {
        const start = parseTimestamp(entry.data.started_at);
        const end = parseTimestamp(entry.data.completed_at);
        return start === null || end === null || end < start ? null : {
            label: entry.id.slice(0, 8) + "…", count: end - start, description: entry.id
        };
    }).filter((item) => item !== null).slice(0, 10);
    drawBars($("history-duration-chart"), durations, Math.max(1, ...durations.map((item) => item.count)),
        "Completed jobs with valid execution timestamps will appear here.");
        renderReportArchive();
}

async function refreshEntry(entry) {
    if (entry.loading || trackedJobs.get(entry.id) !== entry) return;
    entry.loading = true;
    try {
        const data = await apiRequest("/results/" + encodeURIComponent(entry.id));
        if (trackedJobs.get(entry.id) !== entry) return;
        if (String(data?.job_id).toLowerCase() !== entry.id) throw new Error("The API returned a different job identifier.");
        entry.data = data;
        entry.error = null;
        entry.provisional = false;
        if (entry.id === activeJobId) renderJob(data);
        if (reportAvailable(entry) &&
            (entry.id === selectedReportId || !selectedReportId || (followActiveReport && entry.id === activeJobId))) {
            chooseReport(entry.id);
        } else if (entry.id === selectedReportId && !reportAvailable(entry)) {
            // A confirmed non-completed or malformed response must not be exported as a completed report.
            selectedReportId = null;
            clearAnalysis();
            $("results-body").replaceChildren();
            setText("results-summary", "The selected report is no longer available.");
            setText("results-metric", "--");
            setText("report-state", "Report unavailable");
            rememberWorkspace();
        }
    } catch (error) {
        if (trackedJobs.get(entry.id) !== entry) return;
        entry.error = formatError(error);
        if (error instanceof APIError && error.status === 404) entry.provisional = false;
        if (entry.id === activeJobId) {
            setText("job-metric", "Status unavailable");
            showMessage("lookup-message", entry.error + "\nRefresh to retry. Previously verified reports are retained.", true);
        }
        if (entry.id === selectedReportId && completedSnapshot) {
            setText("report-state", "Last verified response • refresh failed");
        }
    } finally {
        entry.loading = false;
        renderHistory();
    }
}

async function refreshHistory(all = false) {
    if (historyBusy) return;
    historyBusy = true;
    $("history-refresh").disabled = true;
    const entries = [...trackedJobs.values()].filter((entry) =>
        all || ACTIVE_STATUSES.has(statusOf(entry.data)) || entry.provisional
    );
    if (entries.length) setText("history-message", "Refreshing " + entries.length + " jobs…");
    try {
        let next = 0;
        // Limit parallel requests; a large local history must not flood the API.
        await Promise.all(Array.from({ length: Math.min(4, entries.length) }, async () => {
            while (next < entries.length) await refreshEntry(entries[next++]);
        }));
        if (all && !completedSnapshot) {
            const saved = trackedJobs.get(selectedReportId);
            const fallback = [...trackedJobs.values()].find(reportAvailable);
            if (!reportAvailable(saved) && fallback) {
                chooseReport(fallback.id);
                renderHistory();
            } else if (saved?.error) {
                setText("report-state", "Saved report unavailable");
                setText("results-summary", "Refresh all jobs to retry loading the saved report.");
            }
        }
        if (entries.length) setText("history-message", "Checked " + new Date().toLocaleTimeString());
    } finally {
        historyBusy = false;
        $("history-refresh").disabled = false;
    }
}

function startJobLookup(jobId) {
    const normalizedId = String(jobId ?? "").trim().toLowerCase();
    if (!UUID_PATTERN.test(normalizedId)) {
        showMessage("lookup-message", "Please enter a valid job UUID.", true);
        return;
    }
    const entry = trackJob(normalizedId);
    if (!entry) return;
    activeJobId = normalizedId;
    followActiveReport = true;
    clearJobView(); // Tracking details only; the report remains visible.
    $("job-id").value = normalizedId;
    showMessage("lookup-message", "Retrieving job...");
    if (entry.data) renderJob(entry.data);
    if (reportAvailable(entry)) chooseReport(normalizedId);
    rememberWorkspace();
    renderHistory();
    void refreshEntry(entry);
}

function startHistoryPolling() {
    if (historyTimer !== null) clearInterval(historyTimer);
    historyTimer = setInterval(() => { void refreshHistory(); }, POLLING_INTERVAL);
}

async function submitAlignment(event) {
    event.preventDefault();
    if (isSubmitting) return;
    hideMessage("submit-message");
    if (trackedJobs.size >= HISTORY_LIMIT) {
        showMessage("submit-message", "History is full. Remove a tracked ID before submitting another job.", true);
        return;
    }
    const sequence = normalizeSequence();
    if (!validSequence(sequence)) {
        showMessage("submit-message", "Invalid DNA sequence. Enter 1-256 A, C, G or T bases.", true);
        return;
    }
    const referenceGenome = $("genome").value.trim();
    const datasetVersion = $("dataset-version").value.trim();
    const pamType = $("pam").value.trim();
    const computeBackend = $("backend").value;
    if (!referenceGenome || !datasetVersion || pamType !== "NONE" || !["auto", "cpu"].includes(computeBackend)) {
        showMessage("submit-message", "Complete the supported local comparison settings.", true);
        return;
    }
    const button = $("submit-button");
    isSubmitting = true;
    button.disabled = true;
    button.textContent = "Submitting...";
    const priorActive = activeJobId;

    try {
        const data = await apiRequest("/align", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                guide_sequence: sequence,
                reference_genome: referenceGenome,
                reference_dataset_version: datasetVersion,
                pam_type: pamType,
                compute_backend: computeBackend,
                parameters: { max_mismatches: 0 }
            })
        });
        if (!UUID_PATTERN.test(String(data?.job_id ?? ""))) {
            throw new Error("The server did not return a valid job UUID.");
        }
        showMessage("submit-message", `Job accepted.\nJob ID: ${data.job_id}`);
        const entry = trackJob(data.job_id, true);
        if (entry) {
            if (activeJobId === priorActive) {
                startJobLookup(data.job_id);
                $("jobs").scrollIntoView({ behavior: "auto" });
            } else void refreshEntry(entry);
        } else {
            showMessage("submit-message", "Job accepted: " + data.job_id + ". History is full; save this UUID.");
        }
    } catch (error) {
        showMessage("submit-message", `${formatError(error)}\nCheck job status before retrying.`, true);
        const existingJobId = error?.details?.job_id;
        if (UUID_PATTERN.test(String(existingJobId ?? ""))) {
            startJobLookup(existingJobId);
        }
    } finally {
        isSubmitting = false;
        button.textContent = "Submit alignment job";
        updateSequencePreview();
    }
}

// Export only data returned by the current completed-job response.
// Prefix formula-like strings to prevent spreadsheet formula execution.
function csvCell(value) {
    if (value == null) return '""';
    if (typeof value === "number" && Number.isFinite(value)) return String(value);
    let text = typeof value === "object" ? JSON.stringify(value) : String(value);
    if (/^[\s\uFEFF]*[=+\-@]|^[\t\r\n]/.test(text)) text = "'" + text;
    return '"' + text.replace(/"/g, '""') + '"';
}

function buildCSV(snapshot) {
    const { data, results, total, truncated, complete } = snapshot;
    const headers = [
        "job_id", "reference_genome", "reference_dataset_version", "reference_dataset_checksum",
        "algorithm_name", "algorithm_version", "compute_backend", "total_stored_results",
        "returned_results", "results_truncated", "complete_response", "latest_refresh_failed", "chromosome",
        "start_position", "end_position", "strand", "target_sequence", "pam_sequence",
        "mismatch_count", "mismatch_positions", "score"
    ];
    const provenance = [
        data.job_id, data.reference_genome, data.reference_dataset_version,
        data.reference_dataset_checksum, data.algorithm_name, data.algorithm_version,
        data.compute_backend, total, results.length, truncated, complete,
        Boolean(trackedJobs.get(data.job_id.toLowerCase())?.error)
    ];
    const rows = results.map((row) => [
        ...provenance, row.chromosome, row.start_position, row.end_position,
        row.strand, row.target_sequence, row.pam_sequence, row.mismatch_count,
        row.mismatch_positions, row.score
    ]);
    return [headers, ...rows].map((row) => row.map(csvCell).join(",")).join("\r\n") + "\r\n";
}

function downloadFile(name, content, type) {
    const blob = new Blob([content], { type });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = name;
    document.body.appendChild(link);
    try { link.click(); }
    finally {
        link.remove();
        setTimeout(() => URL.revokeObjectURL(url), 30000);
    }
}

function escapeReport(value) {
    if (value == null) return "Not available";
    const raw = typeof value === "object" ? JSON.stringify(value) : String(value);
    return raw.replace(/[&<>"']/g, (character) =>
        ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[character]);
}

function buildHTMLReport(snapshot) {
    const { data, results, summary, total, complete } = snapshot;
    const esc = escapeReport;
    const facts = [
        ["Job UUID", data.job_id], ["Reference", data.reference_genome],
        ["Dataset version", data.reference_dataset_version], ["Reference checksum", data.reference_dataset_checksum],
        ["Algorithm", [data.algorithm_name, data.algorithm_version].filter(Boolean).join(" ")],
        ["Recorded backend", data.compute_backend], ["Created (UTC)", formatTimestamp(data.created_at)],
        ["Completed (UTC)", formatTimestamp(data.completed_at)], ["Execution time", formatDuration(data.started_at, data.completed_at)],
        ["Submitted sequence", data.guide_sequence], ["Coordinates", "Zero-based, half-open"],
        ["Export generated (UTC)", new Date().toISOString()]
    ].map(([label, value]) => `<dt>${esc(label)}</dt><dd>${esc(value)}</dd>`).join("");
    const metrics = [
        ["Stored results", total], ["Returned records", results.length],
        ["Exact matches (returned)", summary.exact], ["Mean reported score", summary.mean === null ? null : summary.mean.toFixed(2)]
    ].map(([label, value]) => `<article><small>${esc(label)}</small><strong>${esc(value)}</strong></article>`).join("");
    const countMax = Math.max(1, ...summary.distribution.map(([, count]) => count));
    const graph = summary.distribution.map(([mismatches, count]) =>
        `<div class="bar"><span>${esc(mismatches)} mismatch(es)</span><div class="track"><i style="width:${100 * count / countMax}%"></i></div><b>${esc(count)}</b></div>`
    ).join("") || "<p>No reported mismatch counts.</p>";
    const rows = results.map((record) => {
        const columns = [record.chromosome, record.start_position, record.end_position, record.strand,
            record.target_sequence, record.pam_sequence, record.mismatch_count, record.score];
        return "<tr>" + columns.map((column) => "<td>" + esc(column) + "</td>").join("") + "</tr>";
    }).join("") || '<tr><td colspan="8">No result records returned.</td></tr>';
    const coverage = complete ? "All stored records are present in the API response." :
        "Partial or unconfirmed coverage. This report contains only records returned by the API.";
    const freshness = trackedJobs.get(data.job_id.toLowerCase())?.error ?
        "Last verified response; the latest refresh failed." : "Verified API response from this browser session.";
    return `<!DOCTYPE html><html lang="en"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>GeneWeaver Research Report</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#eef2f5;color:#172b40;font:14px/1.55 "Segoe UI",Arial,sans-serif}main{max-width:1200px;margin:24px auto;background:white;padding:36px;border-radius:12px}header{border-bottom:3px solid #0e8175;padding-bottom:18px}h1{font-size:30px;margin:3px 0}h2{font-size:20px;margin-top:30px}p{margin:8px 0}.brand{color:#087a6d;font-weight:bold}small{color:#476177}.metrics{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:10px;margin:20px 0}article{border:1px solid #cad9df;padding:14px;border-radius:6px}article strong{display:block;font-size:24px}dl{display:grid;grid-template-columns:180px 1fr;gap:6px 12px}dt{font-weight:600}dd{margin:0;overflow-wrap:anywhere}.bar{display:grid;grid-template-columns:125px 1fr 44px;gap:8px;align-items:center;margin:9px 0}.track{background:#e0e8eb;height:12px}.track i{display:block;height:100%;background:#0e8175}table{width:100%;border-collapse:collapse;font-size:12px}td,th{border-bottom:1px solid #cad9df;padding:8px;text-align:left;overflow-wrap:anywhere}th{background:#e4f0ee}.table{overflow:auto}.note{background:#f3f5f6;padding:12px;border-left:3px solid #0e8175}button{padding:10px 16px;background:#0e8175;color:white;border:0;border-radius:6px;cursor:pointer;float:right}@media print{body{background:white}main{margin:0;padding:0;max-width:100%}button{display:none}article,.bar,tr{break-inside:avoid}thead{display:table-header-group}.table{overflow:visible}*{print-color-adjust:exact;-webkit-print-color-adjust:exact}}@media(max-width:550px){main{padding:16px;margin:0}dl{grid-template-columns:1fr}dd{margin-bottom:8px}}
</style></head><body><main><header><button onclick="window.print()">Print / save PDF</button><div class="brand">GeneWeaver</div><h1>Sequence comparison research report</h1><p>Completed local reference job · ${esc(data.job_id)}</p></header>
<div class="metrics">${metrics}</div><p class="note">${esc(coverage)} ${esc(freshness)}</p>
<h2>Execution and reference provenance</h2><dl>${facts}</dl>
<h2>Mismatch count distribution</h2><p>Counts from returned records only; scale 0–${countMax}.</p>${graph}
<h2>Returned alignment records</h2><div class="table"><table><thead><tr><th>Chromosome</th><th>Start</th><th>End</th><th>Strand</th><th>Target sequence</th><th>PAM</th><th>Mismatches</th><th>Score</th></tr></thead><tbody>${rows}</tbody></table></div>
<h2>Interpretation and limitations</h2><p>Scores describe the reported comparison metric, not the probability of editing or a clinical prediction. This local research workflow does not establish genome-wide or PAM-aware screening capability.</p><p>Scores were reported for ${summary.scoredRows} of ${results.length} returned records; mismatch counts for ${summary.mismatchRows}.</p></main></body></html>`;
}

function exportResults(format) {
    if (!completedSnapshot) {
        setText("analysis-export-message", "Select a completed job first.");
        return;
    }
    const snapshot = completedSnapshot;
    const name = `geneweaver-${snapshot.data.job_id}`;
    try {
        if (format === "csv") {
            downloadFile(`${name}.csv`, "\uFEFF" + buildCSV(snapshot), "text/csv;charset=utf-8");
        } else if (format === "json") {
            downloadFile(`${name}.json`, JSON.stringify({
                exported_at: new Date().toISOString(),
                latest_refresh_failed: Boolean(trackedJobs.get(snapshot.data.job_id.toLowerCase())?.error),
                returned_results: snapshot.results.length,
                total_stored_results: snapshot.total,
                results_truncated: snapshot.truncated,
                complete_response: snapshot.complete,
                analytics: snapshot.summary,
                job: snapshot.data
            }, null, 2), "application/json;charset=utf-8");
        } else if (format === "html") {
            downloadFile(`${name}-report.html`, buildHTMLReport(snapshot), "text/html;charset=utf-8");
        } else return;
        setText("analysis-export-message", `Download requested: ${snapshot.results.length} returned records. Check your browser Downloads.`);
    } catch {
        setText("analysis-export-message", "Unable to prepare the export.");
    }
}

function initializeNavigation() {
    const links = [...document.querySelectorAll("#workspace-navigation a[href^='#']")];
    function updateNavigation() {
        const hash = window.location.hash || "#overview";
        const active = links.find((link) => link.getAttribute("href") === hash) || links[0];
        for (const link of links) {
            if (link === active) link.setAttribute("aria-current", "location");
            else link.removeAttribute("aria-current");
        }
    }
    window.addEventListener("hashchange", updateNavigation);
    updateNavigation();
}

function initializeDashboard() {
    $("alignment-form").addEventListener("submit", submitAlignment);
    $("lookup-form").addEventListener("submit", (event) => {
        event.preventDefault();
        startJobLookup($("job-id").value);
    });
    $("refresh-button").addEventListener("click", () => {
        if (activeJobId) startJobLookup(activeJobId);
    });
    $("reference-refresh").addEventListener("click", loadReferenceStatistics);
    $("sequence").addEventListener("input", updateSequencePreview);
    $("analysis-csv").addEventListener("click", () => exportResults("csv"));
    $("analysis-json").addEventListener("click", () => exportResults("json"));
    $("analysis-report").addEventListener("click", () => exportResults("html"));
    $("history-filter").addEventListener("change", renderHistory);
    $("history-refresh").addEventListener("click", () => { void refreshHistory(true); });
    $("report-select").addEventListener("change", () => {
        chooseReport($("report-select").value, true);
        renderHistory();
    });

    const docsEnabled = document.querySelector('meta[name="docs-enabled"]')?.content === "true";
    if (!docsEnabled) {
        document.querySelectorAll("[data-docs]").forEach((element) => { element.hidden = true; });
    }

    window.addEventListener("pagehide", () => {
        clearInterval(historyTimer);
        historyTimer = null;
        referenceGeneration++;
        rememberWorkspace();
    });
    window.addEventListener("pageshow", (event) => {
        if (event.persisted) {
            void checkHealth();
            void loadReferenceStatistics();
            void refreshHistory(true);
            startHistoryPolling();
        }
    });
    // Scientific report archive events

$("gw-chart-metric").addEventListener(
    "change",
    renderReportArchive
);

$("gw-all-pdf").addEventListener(
    "click",
    () => downloadArchivePDF(false)
);

$("gw-selected-pdf").addEventListener(
    "click",
    () => downloadArchivePDF(true)
);

$("gw-all-csv").addEventListener(
    "click",
    archiveCSV
);
    restoreWorkspace();
    renderHistory();
    void refreshHistory(true);
    startHistoryPolling();
    initializeNavigation();
    updateSequencePreview();
    void checkHealth();
    void loadReferenceStatistics();
}

if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initializeDashboard, { once: true });
} else {
    initializeDashboard();
}


/* =====================================================
   SCIENTIFIC REPORT ARCHIVE
===================================================== */

function archiveEntries() {
    return [...trackedJobs.values()]
        .filter(reportAvailable);
}

function archiveMetrics(entry) {
    const data = entry.data;

    const summary = summarizeResults(data.results);

    const total = validTotal(data.total_results)
        ? data.total_results
        : null;

    const start = parseTimestamp(data.started_at);
    const end = parseTimestamp(data.completed_at);

    return {
        summary,
        total,

        complete:
            total === data.results.length &&
            data.results_truncated !== true,

        ms:
            start !== null &&
            end !== null &&
            end >= start
                ? end - start
                : null
    };
}

function renderReportArchive() {
    const entries = archiveEntries();

    const fragment =
        document.createDocumentFragment();

    let returned = 0;

    for (const entry of entries) {
        const {
            summary,
            total,
            complete,
            ms
        } = archiveMetrics(entry);

        returned += summary.returned;

        const row = document.createElement("tr");

        const values = [
            entry.id,

            formatTimestamp(
                entry.data.completed_at
            ),

            entry.error
                ? "Last verified"
                : "Completed",

            total,
            summary.returned,
            summary.exact,

            summary.mean === null
                ? null
                : summary.mean.toFixed(2),

            ms,

            complete
                ? "All"
                : "Partial / unknown"
        ];

        for (const value of values) {
            const cell =
                document.createElement("td");

            cell.textContent = value ?? "--";

            row.appendChild(cell);
        }

        const cell =
            document.createElement("td");

        const button =
            document.createElement("button");

        button.type = "button";
        button.className = "secondary";
        button.textContent = "View results";

        button.addEventListener("click", () => {
            chooseReport(entry.id, true);
            renderHistory();

            $("report-select").scrollIntoView({
                behavior: "smooth",
                block: "center"
            });
        });

        cell.appendChild(button);
        row.appendChild(cell);

        fragment.appendChild(row);
    }

    $("gw-archive-body").replaceChildren(fragment);

    setText(
        "gw-archive-summary",
        entries.length +
        " completed reports | " +
        returned +
        " returned records across jobs (not unique sites)."
    );

    $("gw-all-pdf").disabled =
        entries.length === 0;

    $("gw-all-csv").disabled =
        entries.length === 0;

    $("gw-selected-pdf").disabled =
        !reportAvailable(
            trackedJobs.get(selectedReportId)
        );

    const metric = $("gw-chart-metric").value;

    const items = entries.map((entry) => {
        const stats = archiveMetrics(entry);

        const count =
            metric === "time"
                ? stats.ms
                : metric === "returned"
                    ? stats.summary.returned
                    : stats.total;

        return {
            label:
                entry.id.slice(0, 8) +
                (entry.error ? "*" : ""),

            count,

            description: entry.id
        };

    }).filter(
        (item) => item.count !== null
    );

    drawBars(
        $("gw-comparison-chart"),

        items,

        Math.max(
            1,
            ...items.map((item) => item.count)
        ),

        "No completed jobs with this measurement."
    );

    setText(
        "gw-chart-note",

        (
            metric === "time"
                ? "Worker execution time (ms)."
                : metric === "returned"
                    ? "Returned records per job."
                    : "Stored results per job."
        ) +

        " Unknown measurements omitted." +
        " * Last verified response."
    );
}

/* =====================================================
   COMBINED RESEARCH CSV EXPORT
===================================================== */

function archiveCSV() {
    const headers = [
        "job_id",
        "completed_at",
        "reference",
        "version",
        "checksum",
        "stored_results",
        "returned_results",
        "exact_returned",
        "mean_reported_score",
        "execution_ms",
        "complete_response",
        "latest_refresh_failed"
    ];

    const rows = archiveEntries().map((entry) => {
        const {
            summary,
            total,
            complete,
            ms
        } = archiveMetrics(entry);

        const data = entry.data;

        return [
            entry.id,
            data.completed_at,
            data.reference_genome,
            data.reference_dataset_version,
            data.reference_dataset_checksum,
            total,
            summary.returned,
            summary.exact,
            summary.mean,
            ms,
            complete,
            Boolean(entry.error)
        ];
    });

    const content =
        "\uFEFF" +
        [headers, ...rows]
            .map(
                (row) => row.map(csvCell).join(",")
            )
            .join("\r\n");

    downloadFile(
        "geneweaver-job-summary.csv",
        content,
        "text/csv;charset=utf-8"
    );

    setText(
        "gw-archive-message",
        "CSV download requested. Check browser Downloads."
    );
}

/* =====================================================
   DIRECT PDF REPORT GENERATOR
===================================================== */

function createArchivePDF(lines) {
    const ascii = (value) =>
        String(value ?? "--")
            .replace(/[^ -~]/g, "?");

    const escapePDF = (value) =>
        ascii(value)
            .replace(/[\\()]/g, "\\$&");

    const wrapped = lines.flatMap(
        (line) =>
            ascii(line).match(/.{1,85}/g) || [""]
    );

    const pages = [];

    for (let i = 0; i < wrapped.length; i += 42) {
        pages.push(wrapped.slice(i, i + 42));
    }

    if (!pages.length) {
        pages.push(["No report records."]);
    }

    const objects = [

        "<< /Type /Catalog /Pages 2 0 R >>",

        "<< /Type /Pages /Count " +
        pages.length +
        " /Kids [" +
        pages.map(
            (_, i) => (4 + 2 * i) + " 0 R"
        ).join(" ") +
        "] >>",

        "<< /Type /Font /Subtype /Type1 " +
        "/BaseFont /Courier >>"
    ];

    pages.forEach((page, i) => {

        const streamId = 5 + 2 * i;

        const content = [
            "0.05 0.4 0.38 rg 0 785 612 7 re f",

            "BT /F1 18 Tf 0.05 0.4 0.38 rg " +
            "42 752 Td (GeneWeaver) Tj ET",

            "BT /F1 10 Tf 0 0 0 rg " +
            "42 724 Td 15 TL",

            ...page.map(
                (line) =>
                    "(" + escapePDF(line) + ") Tj T*"
            ),

            "ET",

            "BT /F1 9 Tf 42 38 Td " +
            "(Research use only | Page " +
            (i + 1) +
            " of " +
            pages.length +
            ") Tj ET"

        ].join("\n");

        objects.push(
            "<< /Type /Page /Parent 2 0 R " +
            "/MediaBox [0 0 612 792] " +
            "/Resources << /Font << /F1 3 0 R >> >> " +
            "/Contents " + streamId + " 0 R >>"
        );

        objects.push(
            "<< /Length " +
            content.length +
            " >>\nstream\n" +
            content +
            "\nendstream"
        );
    });

    let pdf = "%PDF-1.4\n";

    const offsets = [0];

    objects.forEach((object, i) => {
        offsets.push(pdf.length);

        pdf +=
            (i + 1) +
            " 0 obj\n" +
            object +
            "\nendobj\n";
    });

    const start = pdf.length;

    pdf +=
        "xref\n0 " +
        offsets.length +
        "\n0000000000 65535 f \n";

    for (const offset of offsets.slice(1)) {
        pdf +=
            String(offset).padStart(10, "0") +
            " 00000 n \n";
    }

    return pdf +

        "trailer\n<< /Size " +
        offsets.length +
        " /Root 1 0 R >>\n" +

        "startxref\n" +
        start +

        "\n%%EOF\n";
}

function downloadArchivePDF(selectedOnly = false) {

    const entries = selectedOnly

        ? archiveEntries().filter(
            (entry) => entry.id === selectedReportId
        )

        : archiveEntries();

    if (!entries.length) {
        return;
    }

    const lines = [
        "SEQUENCE COMPARISON - RESEARCH SUMMARY",

        "Exported UTC: " + new Date().toISOString(),

        "Completed jobs included: " +
            entries.length,

        "Returned records only; scores are not clinical probabilities.",

        "This is a summary. Use the existing job CSV for result records.",

        ""
    ];

    entries.forEach((entry, i) => {

        const data = entry.data;

        const {
            summary,
            total,
            complete,
            ms
        } = archiveMetrics(entry);

        lines.push(

            "JOB " + (i + 1) +
            " / " + entries.length,

            "UUID: " + entry.id,

            "Completed UTC: " +
                formatTimestamp(data.completed_at),

            "Reference: " +
                (data.reference_genome ?? "--") +
                " / " +
                (data.reference_dataset_version ?? "--"),

            "SHA-256: " +
                (data.reference_dataset_checksum ?? "--"),

            "Algorithm: " +
                [
                    data.algorithm_name,
                    data.algorithm_version
                ].filter(Boolean).join(" "),

            "Recorded backend: " +
                (data.compute_backend ?? "--"),

            "Stored: " + (total ?? "--") +
            " | Returned: " + summary.returned,

            "Exact (returned): " +
                (summary.exact ?? "--") +

            " | Mean score: " +
                (
                    summary.mean === null
                        ? "--"
                        : summary.mean.toFixed(2)
                ),

            "Execution: " +
                (ms === null ? "--" : ms + " ms"),

            "Coverage: " +
                (
                    complete
                        ? "All stored records returned"
                        : "Partial or unknown"
                ),

            "Freshness: " +
                (
                    entry.error
                        ? "Last verified response; refresh failed"
                        : "API response retrieved"
                ),

            "Mismatch counts: " +
                (
                    summary.distribution.map(
                        ([number, count]) =>
                            number + "=" + count
                    ).join(", ") ||
                    "None reported"
                ),

            ""
        );
    });

    const name = selectedOnly

        ? "geneweaver-" + entries[0].id

        : "geneweaver-all-jobs";

    downloadFile(
        name + "-summary.pdf",

        createArchivePDF(lines),

        "application/pdf"
    );

    setText(
        "gw-archive-message",
        "PDF download requested. Check browser Downloads."
    );
}
// --------------------------------------------------
// Compute Backend Selection
// --------------------------------------------------

function initializeComputeBackendUI() {
    const cpuOption = document.querySelector(
        'select option[value="cpu"]'
    );

    const backendSelect = cpuOption?.closest("select");

    const title = document.getElementById(
        "compute-backend-title"
    );

    const description = document.getElementById(
        "compute-backend-description"
    );

    const info = document.getElementById(
        "compute-backend-info"
    );

    if (!backendSelect || !title || !description || !info) {
        return;
    }

    function updateComputeBackend() {
        const backend = backendSelect.value;

        info.dataset.backend = backend;

        switch (backend) {
            case "gpu":
                title.textContent = "GPU acceleration";

                description.textContent =
                    "Requires a compatible CUDA GPU and " +
                    "GPU-enabled alignment engine.";

                break;

            case "cpu":
                title.textContent = "CPU processing";

                description.textContent =
                    "Execute sequence comparison using " +
                    "the standard CPU compute engine.";

                break;

            default:
                title.textContent =
                    "Automatic device selection";

                description.textContent =
                    "Select an available compute backend " +
                    "based on system capabilities.";
        }
    }

    backendSelect.addEventListener(
        "change",
        updateComputeBackend
    );

    updateComputeBackend();
}

if (document.readyState === "loading") {
    document.addEventListener(
        "DOMContentLoaded",
        initializeComputeBackendUI
    );
} else {
    initializeComputeBackendUI();
}