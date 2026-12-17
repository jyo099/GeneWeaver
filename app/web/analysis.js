"use strict";

let analysisData = null;

function clearAnalysis() {
    analysisData = null;

    document.getElementById(
        "analysis-panel"
    ).hidden = true;
}

function renderAnalysis(data) {
    clearAnalysis();

    if (
        data.status !== "completed" ||
        !Array.isArray(data.results)
    ) {
        return;
    }

    analysisData = data;

    const results = data.results;

    const scores = results
        .map(item => item.score)
        .filter(score =>
            typeof score === "number" &&
            Number.isFinite(score) &&
            score >= 0 &&
            score <= 100
        );

    const exact = results.filter(
        item => item.mismatch_count === 0
    ).length;

    const mean = scores.length
        ? scores.reduce((a, b) => a + b, 0)
            / scores.length
        : null;

    const highest = scores.length
        ? Math.max(...scores)
        : null;

    document.getElementById(
        "analysis-count"
    ).textContent = results.length;

    document.getElementById(
        "analysis-exact"
    ).textContent = exact;

    document.getElementById(
        "analysis-mean"
    ).textContent = mean === null
        ? "--"
        : `${mean.toFixed(2)}%`;

    document.getElementById(
        "analysis-highest"
    ).textContent = highest === null
        ? "--"
        : `${highest.toFixed(2)}%`;

    document.getElementById(
        "analysis-checksum"
    ).textContent =
        data.reference_dataset_checksum ||
        "Unavailable";

    document.getElementById(
        "analysis-note"
    ).textContent =
        `Summary covers ${results.length} returned records.` +
        (data.results_truncated
            ? " Additional records are not included."
            : "");

    renderDistribution(scores);

    document.getElementById(
        "analysis-panel"
    ).hidden = false;
}

function renderDistribution(scores) {
    const groups = [
        ["100%", 0],
        ["90 to below 100%", 0],
        ["75 to below 90%", 0],
        ["50 to below 75%", 0],
        ["Below 50%", 0]
    ];

    for (const score of scores) {
        const index =
            score === 100 ? 0 :
            score >= 90 ? 1 :
            score >= 75 ? 2 :
            score >= 50 ? 3 : 4;

        groups[index][1]++;
    }

    const chart = document.getElementById(
        "analysis-chart"
    );

    chart.replaceChildren();

    for (const [label, count] of groups) {
        const row = document.createElement("div");
        row.className = "distribution-row";

        const title = document.createElement("span");
        title.textContent = label;

        const bar = document.createElement("progress");
        bar.max = Math.max(scores.length, 1);
        bar.value = count;
        bar.setAttribute("aria-label", label);

        const value = document.createElement("strong");
        value.textContent = count;

        row.append(title, bar, value);
        chart.appendChild(row);
    }
}

function downloadAnalysis(content, type, extension) {
    if (!analysisData) return;

    const blob = new Blob([content], { type });
    const url = URL.createObjectURL(blob);

    const link = document.createElement("a");

    link.href = url;
    link.download =
        `geneweaver-${analysisData.job_id}.${extension}`;

    document.body.appendChild(link);
    link.click();
    link.remove();

    setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function escapeCSV(value) {
    let text = String(value ?? "");

    // Prevent spreadsheet formula injection.
    if (/^\s*[=+\-@\t\r]/.test(text)) {
        text = "'" + text;
    }

    return '"' + text.replace(/"/g, '""') + '"';
}

function exportAnalysisCSV() {
    if (!analysisData) return;

    const fields = [
        "chromosome",
        "start_position",
        "end_position",
        "strand",
        "target_sequence",
        "pam_sequence",
        "mismatch_count",
        "score"
    ];

    const rows = [fields.join(",")];

    for (const result of analysisData.results) {
        rows.push(
            fields.map(
                field => escapeCSV(result[field])
            ).join(",")
        );
    }

    downloadAnalysis(
        rows.join("\r\n"),
        "text/csv;charset=utf-8",
        "csv"
    );
}

function exportAnalysisJSON() {
    if (!analysisData) return;

    downloadAnalysis(
        JSON.stringify(analysisData, null, 2),
        "application/json",
        "json"
    );
}

document.addEventListener("DOMContentLoaded", () => {
    document.getElementById(
        "analysis-csv"
    ).addEventListener("click", exportAnalysisCSV);

    document.getElementById(
        "analysis-json"
    ).addEventListener("click", exportAnalysisJSON);
});

function initializeNavigation() {
    const links = document.querySelectorAll(
        '.sidebar nav a[href^="#"]'
    );

    function updateActiveLink() {
        const hash = window.location.hash || "#overview";

        links.forEach(link => {
            const active =
                link.getAttribute("href") === hash;

            link.classList.toggle("active", active);

            if (active) {
                link.setAttribute("aria-current", "location");
            } else {
                link.removeAttribute("aria-current");
            }
        });
    }

    window.addEventListener(
        "hashchange",
        updateActiveLink
    );

    updateActiveLink();
}

document.addEventListener(
    "DOMContentLoaded",
    initializeNavigation
);