
"use strict";

/**
 * GeneWeaver - Genomic Research Dashboard
 *
 * Commit 15: Global Error Handling and Dashboard Integration
 */

const $ = (id) => document.getElementById(id);

const API_PREFIX = document.querySelector(
    'meta[name="api-prefix"]'
).content.replace(/\/$/, "");

const UUID_PATTERN =
    /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

const REQUEST_TIMEOUT = 15000;
const POLLING_INTERVAL = 1000;

let activeJobId = null;
let lookupGeneration = 0;
let pollingTimer = null;
let isSubmitting = false;


/* =====================================================
   1. UI UTILITIES
===================================================== */

function setText(id, value) {
    const element = $(id);

    if (element) {
        element.textContent = value ?? "--";
    }
}

function showMessage(id, message, isError = false) {
    const element = $(id);

    if (!element) {
        return;
    }

    element.hidden = false;
    element.textContent = message;
    element.classList.toggle("error", isError);
}

function hideMessage(id) {
    const element = $(id);

    if (!element) {
        return;
    }

    element.hidden = true;
    element.textContent = "";
    element.classList.remove("error");
}


/* =====================================================
   2. CENTRALIZED API ERROR HANDLING
===================================================== */

class APIError extends Error {
    constructor(message, status, requestId, details) {
        super(message);

        this.name = "APIError";
        this.status = status;
        this.requestId = requestId;
        this.details = details;
    }
}

function extractErrorMessage(data, status) {
    const detail =
        data?.error?.message ??
        data?.detail ??
        data?.message;

    if (typeof detail === "string") {
        return detail;
    }

    if (Array.isArray(detail)) {
        return detail.map((item) => {
            const field = Array.isArray(item.loc)
                ? item.loc.join(".")
                : "Input";

            return `${field}: ${item.msg || "Invalid value"}`;
        }).join("; ");
    }

    switch (status) {
        case 400:
            return "Invalid request.";

        case 401:
            return "Authentication is required.";

        case 403:
            return "Access denied.";

        case 404:
            return "The requested resource was not found.";

        case 409:
            return "The request conflicts with an existing resource.";

        case 422:
            return "Please check the submitted input values.";

        case 429:
            return "Too many requests. Please try again later.";

        case 500:
            return "An internal server error occurred.";

        case 503:
            return "The service is temporarily unavailable.";

        default:
            return `Request failed (${status}).`;
    }
}

function formatError(error) {
    let message =
        error.message || "An unexpected error occurred.";

    if (error.requestId) {
        message += `\nRequest ID: ${error.requestId}`;
    }

    return message;
}

async function apiRequest(path, options = {}) {
    const controller = new AbortController();

    const timeout = setTimeout(
        () => controller.abort(),
        REQUEST_TIMEOUT
    );

    try {
        const response = await fetch(
            `${API_PREFIX}${path}`,
            {
                ...options,

                headers: {
                    Accept: "application/json",
                    ...options.headers
                },

                signal: controller.signal
            }
        );

        const requestId =
            response.headers.get("X-Request-ID");

        const content = await response.text();

        let data = null;
        let invalidJSON = false;

        if (content.trim()) {
            try {
                data = JSON.parse(content);
            } catch {
                invalidJSON = true;
            }
        }

        if (!response.ok) {
            throw new APIError(
                extractErrorMessage(data, response.status),
                response.status,
                requestId || data?.request_id,
                data?.error?.details ?? data?.detail
            );
        }

        if (invalidJSON) {
            throw new APIError(
                "The server returned an invalid JSON response.",
                response.status,
                requestId,
                null
            );
        }

        return data;

    } catch (error) {
        if (error instanceof APIError) {
            throw error;
        }

        if (error.name === "AbortError") {
            throw new APIError(
                "The request timed out. Check the server and try again.",
                0,
                null,
                null
            );
        }

        if (error instanceof TypeError) {
            throw new APIError(
                "Unable to connect to the GeneWeaver API.",
                0,
                null,
                null
            );
        }

        throw error;

    } finally {
        clearTimeout(timeout);
    }
}


/* =====================================================
   3. DNA SEQUENCE VALIDATION
===================================================== */

function normalizeSequence() {
    return $("sequence")
        .value
        .replace(/\s/g, "")
        .toUpperCase();
}

function validSequence(sequence) {
    return (
        sequence.length >= 1 &&
        sequence.length <= 256 &&
        /^[ACGTN]+$/.test(sequence)
    );
}

function updateSequencePreview() {
    const sequence = normalizeSequence();

    const valid = validSequence(sequence);

    const gcCount =
        (sequence.match(/[GC]/g) || []).length;

    const knownBases =
        (sequence.match(/[ACGT]/g) || []).length;

    const gcContent =
        valid && knownBases > 0
            ? ((gcCount / knownBases) * 100).toFixed(1)
            : null;

    setText(
        "sequence-length",
        `${sequence.length} bases`
    );

    setText(
        "gc-content",
        gcContent !== null
            ? `GC: ${gcContent}% of known bases`
            : "GC: --"
    );

    if (sequence.length === 0) {
        setText(
            "sequence-validity",
            "Enter a DNA sequence"
        );

    } else {
        setText(
            "sequence-validity",
            valid
                ? "Valid sequence format"
                : "Enter 1–256 A, C, G, T or N bases"
        );
    }

    const preview = $("sequence-preview");

    preview.replaceChildren();

    for (const base of sequence.slice(0, 256)) {
        const element = document.createElement("span");

        const baseClass = /^[ACGTN]$/.test(base)
            ? base
            : "invalid";

        element.className = `base base-${baseClass}`;
        element.textContent = base;

        preview.appendChild(element);
    }

    $("submit-button").disabled =
        isSubmitting || !valid;
}


/* =====================================================
   4. API HEALTH MONITORING
===================================================== */

async function checkHealth() {
    try {
        const data = await apiRequest("/health");

        if (!data || typeof data !== "object") {
            throw new Error("Invalid health response.");
        }

        const status = String(
            data.status ?? "unknown"
        );

        const healthy = [
            "healthy",
            "ok",
            "up",
            "operational"
        ].includes(status.toLowerCase());

        setText(
            "health-status",
            healthy
                ? "API operational"
                : `API: ${status}`
        );

        setText(
            "api-metric",
            status
        );

        setText(
            "version-metric",
            data.version ?? data.app_version
        );

        $("health-status").classList.toggle(
            "error",
            !healthy
        );

    } catch {
        setText(
            "health-status",
            "API unavailable"
        );

        setText(
            "api-metric",
            "Unavailable"
        );

        setText(
            "version-metric",
            "--"
        );

        $("health-status").classList.add("error");
    }
}


/* =====================================================
   5. CLEAR JOB VIEW
===================================================== */

function clearJobView() {
    $("job-details").hidden = true;

    $("results-body").replaceChildren();

    $("job-progress").value = 0;

    setText("progress-label", "0%");
    setText("job-status", "--");
    setText("job-metric", "No job");
    setText("results-metric", "--");

    setText(
        "results-summary",
        "Retrieve a job to view stored results."
    );
}


/* =====================================================
   6. SCIENTIFIC RESULTS TABLE
===================================================== */

function renderResults(data) {
    const body = $("results-body");

    body.replaceChildren();

    const status = String(
        data.status ?? "unknown"
    ).toLowerCase();

    const results = Array.isArray(data.results)
        ? data.results
        : null;

    setText(
        "results-metric",
        data.total_results
    );

    if (status !== "completed") {
        setText(
            "results-summary",
            "Finalized scientific results are not available."
        );

        return;
    }

    if (results === null) {
        setText(
            "results-summary",
            "Result records are unavailable in the API response."
        );

        return;
    }

    if (results.length === 0) {
        setText(
            "results-summary",
            data.total_results === 0
                ? "The completed job has no stored alignment results."
                : "No result records were returned."
        );

        return;
    }

    for (const result of results) {
        const row = document.createElement("tr");

        const values = [
            result.chromosome,
            result.start_position,
            result.end_position,
            result.strand,
            result.target_sequence,
            result.pam_sequence,
            result.mismatch_count,
            result.score
        ];

        for (const value of values) {
            const cell = document.createElement("td");

            cell.textContent = value ?? "--";

            row.appendChild(cell);
        }

        body.appendChild(row);
    }

    const total = data.total_results;

    const summary = total !== undefined && total !== null
        ? `Showing ${results.length} of ${total} stored results.`
        : `Showing ${results.length} returned results.`;

    setText(
        "results-summary",
        summary +
        (
            data.results_truncated
                ? " Additional results are not shown."
                : ""
        )
    );
}


/* =====================================================
   7. RENDER JOB DETAILS
===================================================== */

function renderJob(data) {
    if (!data || typeof data !== "object") {
        throw new Error("Invalid job response.");
    }

    const status = String(
        data.status ?? "unknown"
    ).toLowerCase();

    $("job-details").hidden = false;

    setText("job-status", status);
    setText("job-metric", status);

    const progress = $("job-progress");

    const rawProgress = data.progress;

    if (
        typeof rawProgress === "number" &&
        Number.isFinite(rawProgress) &&
        rawProgress >= 0 &&
        rawProgress <= 100
    ) {
        progress.value = rawProgress;

        setText(
            "progress-label",
            `${rawProgress}%`
        );

    } else {
        progress.removeAttribute("value");

        setText(
            "progress-label",
            "Progress unavailable"
        );
    }

    setText(
        "detail-id",
        data.job_id
    );

    setText(
        "detail-genome",
        data.reference_genome
    );

    setText(
        "detail-version",
        data.reference_dataset_version
    );

    setText(
        "detail-backend",
        data.compute_backend
    );

    const algorithm = [
        data.algorithm_name,
        data.algorithm_version
    ].filter(Boolean).join(" ");

    setText(
        "detail-algorithm",
        algorithm || "--"
    );

    setText(
        "detail-created",
        data.created_at
    );

    renderResults(data);

    if (status === "failed") {
        showMessage(
            "lookup-message",
            data.error_message ||
                "Alignment processing failed.",
            true
        );

    } else if (status === "completed") {
        showMessage(
            "lookup-message",
            "Alignment job completed."
        );

    } else if (status === "pending" || status === "queued") {
        showMessage(
            "lookup-message",
            "Job is waiting for processing."
        );

    } else if (status === "running") {
        showMessage(
            "lookup-message",
            "Alignment job is processing."
        );

    } else {
        showMessage(
            "lookup-message",
            `Job retrieved. Status: ${status}`
        );
    }
}


/* =====================================================
   8. AUTOMATIC JOB POLLING
===================================================== */

function stopPolling() {
    if (pollingTimer !== null) {
        clearTimeout(pollingTimer);

        pollingTimer = null;
    }
}

async function retrieveJob(jobId, generation) {
    try {
        const data = await apiRequest(
            `/results/${encodeURIComponent(jobId)}`
        );

        // Ignore outdated responses.
        if (generation !== lookupGeneration) {
            return;
        }

        renderJob(data);

        const status = String(
            data.status ?? ""
        ).toLowerCase();

        const activeStatuses = [
            "pending",
            "queued",
            "running",
            "processing"
        ];

        if (activeStatuses.includes(status)) {
            stopPolling();

            pollingTimer = setTimeout(
                () => {
                    pollingTimer = null;

                    retrieveJob(jobId, generation);
                },
                POLLING_INTERVAL
            );

        } else {
            stopPolling();
        }

    } catch (error) {
        if (generation !== lookupGeneration) {
            return;
        }

        stopPolling();

        showMessage(
            "lookup-message",
            formatError(error),
            true
        );

        setText(
            "job-metric",
            "Status unavailable"
        );

        $("job-details").hidden = true;
        $("results-body").replaceChildren();

        setText("results-metric", "--");

        setText(
            "results-summary",
            "Unable to retrieve current alignment results."
        );
    }
}


/* =====================================================
   9. START JOB LOOKUP
===================================================== */

function startJobLookup(jobId) {
    stopPolling();

    lookupGeneration += 1;

    clearJobView();

    hideMessage("lookup-message");

    activeJobId = null;

    const normalizedId = String(
        jobId ?? ""
    ).trim();

    if (!UUID_PATTERN.test(normalizedId)) {
        showMessage(
            "lookup-message",
            "Please enter a valid job UUID.",
            true
        );

        return;
    }

    activeJobId = normalizedId;

    $("job-id").value = normalizedId;

    showMessage(
        "lookup-message",
        "Retrieving job..."
    );

    retrieveJob(
        normalizedId,
        lookupGeneration
    );
}


/* =====================================================
   10. ALIGNMENT JOB SUBMISSION
===================================================== */

async function submitAlignment(event) {
    event.preventDefault();

    // Prevent duplicate submissions.
    if (isSubmitting) {
        return;
    }

    hideMessage("submit-message");

    const sequence = normalizeSequence();

    if (!validSequence(sequence)) {
        showMessage(
            "submit-message",
            "Invalid DNA sequence. Enter 1–256 A, C, G, T or N bases.",
            true
        );

        return;
    }

    const referenceGenome =
        $("genome").value.trim();

    const datasetVersion =
        $("dataset-version").value.trim();

    const pamType =
        $("pam").value.trim();

    const computeBackend =
        $("backend").value;

    if (
        !referenceGenome ||
        !datasetVersion ||
        !pamType
    ) {
        showMessage(
            "submit-message",
            "Please complete all required fields.",
            true
        );

        return;
    }

    if (
        !["auto", "cpu", "gpu"].includes(
            computeBackend
        )
    ) {
        showMessage(
            "submit-message",
            "Invalid compute backend.",
            true
        );

        return;
    }

    const button = $("submit-button");

    isSubmitting = true;

    button.disabled = true;

    button.textContent = "Submitting...";

    const payload = {
        guide_sequence: sequence,

        reference_genome: referenceGenome,

        reference_dataset_version: datasetVersion,

        pam_type: pamType,

        compute_backend: computeBackend,

        parameters: {}
    };

    try {
        const data = await apiRequest(
            "/align",
            {
                method: "POST",

                headers: {
                    "Content-Type": "application/json"
                },

                body: JSON.stringify(payload)
            }
        );

        if (
            !data?.job_id ||
            !UUID_PATTERN.test(String(data.job_id))
        ) {
            throw new Error(
                "The server did not return a valid job UUID."
            );
        }

        showMessage(
            "submit-message",
            `Job accepted.\nJob ID: ${data.job_id}`
        );

        startJobLookup(data.job_id);

        $("jobs").scrollIntoView({
            behavior: "smooth"
        });

    } catch (error) {
        showMessage(
            "submit-message",
            formatError(error) +
                "\nCheck job status before retrying.",
            true
        );

        const existingJobId =
            error.details?.job_id;

        if (
            existingJobId &&
            UUID_PATTERN.test(String(existingJobId))
        ) {
            startJobLookup(existingJobId);
        }

    } finally {
        isSubmitting = false;

        button.textContent =
            "Submit alignment job";

        button.disabled = !validSequence(
            normalizeSequence()
        );
    }
}


async function loadReferenceIntelligence() {
    const button = $("reference-refresh");

    button.disabled = true;

    setText(
        "reference-status",
        "Calculating reference statistics..."
    );

    try {
        const data = await apiRequest(
            "/references/statistics"
        );

        if (!data || !data.statistics) {
            throw new Error(
                "Invalid reference statistics response."
            );
        }

        const stats = data.statistics;

        setText("reference-name", data.identifier);
        setText("reference-version", data.version);
        setText("reference-count", stats.sequence_count);
        setText("reference-bases", stats.total_bases);
        setText("reference-kmers", stats.unique_kmers);
        setText("reference-positions", stats.indexed_positions);
        setText("reference-kmer-size", stats.kmer_size);
        setText("reference-backend", data.execution_backend);
        setText("reference-checksum", data.checksum);

        setText(
            "reference-status",
            "Reference statistics calculated successfully."
        );

        $("reference-status").classList.remove("error");

    } catch (error) {
        const fields = [
            "reference-name",
            "reference-version",
            "reference-count",
            "reference-bases",
            "reference-kmers",
            "reference-positions",
            "reference-kmer-size",
            "reference-backend",
            "reference-checksum"
        ];

        fields.forEach((id) => setText(id, "--"));

        setText(
            "reference-status",
            formatError(error)
        );

        $("reference-status").classList.add("error");

    } finally {
        button.disabled = false;
    }
}


/* =====================================================
   11. DASHBOARD INITIALIZATION
===================================================== */

function initializeDashboard() {
    $("alignment-form").addEventListener(
        "submit",
        submitAlignment
    );

    $("lookup-form").addEventListener(
        "submit",
        (event) => {
            event.preventDefault();

            startJobLookup(
                $("job-id").value
            );
        }
    );

    $("refresh-button").addEventListener(
        "click",
        () => {
            if (activeJobId) {
                startJobLookup(activeJobId);
            }
        }
    );

    $("sequence").addEventListener(
        "input",
        updateSequencePreview
    );

    const docsEnabled = document.querySelector(
        'meta[name="docs-enabled"]'
    ).content === "true";

    if (!docsEnabled) {
        document.querySelectorAll("[data-docs]")
            .forEach((element) => {
                element.hidden = true;
            });
    }

    window.addEventListener(
        "pagehide",
        () => {
            stopPolling();

            lookupGeneration += 1;
        }
    );

    window.addEventListener(
        "pageshow",
        (event) => {
            if (event.persisted && activeJobId) {
                startJobLookup(activeJobId);
            }
        }
    );

    updateSequencePreview();
    $("reference-refresh").addEventListener(
    "click",
    loadReferenceIntelligence
    );

    loadReferenceIntelligence();

    checkHealth();
}


/* =====================================================
   12. APPLICATION ENTRY POINT
===================================================== */

if (document.readyState === "loading") {
    document.addEventListener(
        "DOMContentLoaded",
        initializeDashboard,
        { once: true }
    );

} else {
    initializeDashboard();
}
