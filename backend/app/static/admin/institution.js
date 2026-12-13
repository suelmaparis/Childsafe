const TOKEN_KEY = "childsafe_access_token";

const accessToken = sessionStorage.getItem(TOKEN_KEY);

let currentUser = null;
let selectedActionId = null;
let detailRequestId = 0;
let savingReview = false;

const $ = id => document.getElementById(id);

const REVIEW_TRANSITIONS = {
    pending: ["under_review"],
    under_review: ["reviewed"],
    reviewed: ["confirmed"],
    confirmed: [],
};

const STATUS_LABELS = {
    pending: "Pending",
    under_review: "Under review",
    reviewed: "Reviewed",
    confirmed: "Confirmed",
};


// ============================================================
// AUTHENTICATION
// ============================================================

function logout() {
    sessionStorage.removeItem(TOKEN_KEY);
    window.location.replace("/admin");
}

async function apiFetch(url, options = {}) {
    const response = await fetch(url, {
        ...options,
        cache: "no-store",
        headers: {
            ...(options.headers || {}),
            Authorization: `Bearer ${accessToken}`,
        },
    });

    if (response.status === 401) {
        logout();
        throw new Error("Authentication expired.");
    }

    if (!response.ok) {
        const data = await response.json().catch(() => ({}));

        throw new Error(
            typeof data.detail === "string"
                ? data.detail
                : `Request failed (HTTP ${response.status}).`
        );
    }

    return response.json();
}

async function loadCurrentUser() {
    currentUser = await apiFetch("/auth/me");

    if (currentUser.role !== "institution_reviewer") {
        window.location.replace("/admin");
        return false;
    }

    $("current-user").textContent =
        `${currentUser.username} · Institution`;

    return true;
}


// ============================================================
// HELPERS
// ============================================================

function formatStatus(status) {
    return STATUS_LABELS[status] || status || "—";
}

function formatDate(value) {
    if (!value) return "—";

    const date = new Date(value);

    return Number.isNaN(date.getTime())
        ? "—"
        : date.toLocaleString();
}

function createCell(value) {
    const cell = document.createElement("td");

    cell.textContent = value ?? "—";

    return cell;
}

function createTable(headers) {
    const table = document.createElement("table");
    const thead = document.createElement("thead");
    const tbody = document.createElement("tbody");
    const row = document.createElement("tr");

    headers.forEach(header => {
        const th = document.createElement("th");

        th.textContent = header;
        row.appendChild(th);
    });

    thead.appendChild(row);
    table.append(thead, tbody);

    return { table, tbody };
}


// ============================================================
// DASHBOARD METRICS
// ============================================================

async function loadMetrics() {
    const data = await apiFetch("/institution/metrics");

    $("metric-total").textContent =
        data.total_escalated ?? 0;

    $("metric-pending").textContent =
        data.pending ?? 0;

    $("metric-urgent").textContent =
        data.urgent_pending ?? 0;

    $("metric-under-review").textContent =
        data.under_review ?? 0;

    $("metric-reviewed").textContent =
        data.reviewed ?? 0;

    $("metric-confirmed").textContent =
        data.confirmed ?? 0;

    $("metric-confirmation-rate").textContent =
        `${data.confirmation_rate ?? 0}%`;

        $("risk-low").textContent =
        data.risk_distribution?.low ?? 0;

    $("risk-medium").textContent =
        data.risk_distribution?.medium ?? 0;

    $("risk-high").textContent =
        data.risk_distribution?.high ?? 0;

    $("risk-critical").textContent =
        data.risk_distribution?.critical ?? 0;

}


// ============================================================
// ASSIGNED REPORTS
// ============================================================

async function loadReports() {
    const reports = await apiFetch("/institution/reports");

    renderReports(reports);
}

function renderReports(reports) {
    const container = $("institution-reports-list");

    container.replaceChildren();

    if (!reports.length) {
        container.textContent = "No assigned reports.";
        return;
    }

    const { table, tbody } = createTable([
        "Report ID",
        "Platform",
        "Risk level",
        "Review status",
        "Referred at",
        "Action",
    ]);

    reports.forEach(report => {
        const row = document.createElement("tr");

        row.appendChild(createCell(report.report_id));
        row.appendChild(createCell(report.platform));

        const riskCell = document.createElement("td");
        const riskBadge = document.createElement("span");

        const risk = report.risk_level || "unknown";

        riskBadge.className = "status-badge";

        if (["low", "medium", "high", "critical"].includes(risk)) {
            riskBadge.classList.add(`risk-${risk}`);
        }

        riskBadge.textContent = risk;

        riskCell.appendChild(riskBadge);
        row.appendChild(riskCell);

        row.appendChild(
            createCell(
                formatStatus(report.institution_review_status)
            )
        );

        row.appendChild(
            createCell(formatDate(report.referred_at))
        );

        const actionCell = document.createElement("td");
        const button = document.createElement("button");

        button.type = "button";
        button.className = "secondary-button";
        button.textContent = "View report";

        button.addEventListener("click", () => {
            openReport(report.action_id);
        });

        actionCell.appendChild(button);
        row.appendChild(actionCell);

        tbody.appendChild(row);
    });

    container.appendChild(table);
}


// ============================================================
// REPORT DETAILS
// ============================================================

async function openReport(actionId) {
    if (savingReview) return;

    const requestId = ++detailRequestId;

    selectedActionId = null;

    $("institution-dashboard-message").textContent = "";
    $("institution-review-message").textContent = "";

    $("report-review-panel").classList.add("hidden");

    try {
        const [report, history] = await Promise.all([
            apiFetch(`/institution/reports/${actionId}`),
            apiFetch(`/institution/reports/${actionId}/history`),
        ]);

        if (requestId !== detailRequestId) return;

        selectedActionId = actionId;

        renderReportDetails(report);
        renderReviewForm(report);
        renderHistory(history);

        $("report-review-panel")
            .classList.remove("hidden");

        $("report-review-panel").scrollIntoView({
            behavior: "smooth",
            block: "start",
        });

    } catch (error) {
        if (requestId !== detailRequestId) return;

        $("institution-dashboard-message").textContent =
            error.message;
    }
}

function renderReportDetails(report) {

    const display = (value) =>
        value == null || value === "" ? "—" : value;

    const formatConfidence = (value) => {
        if (value == null) return "—";

        const number = Number(value);

        if (!Number.isFinite(number)) return "—";

        return `${Math.round(
            number <= 1 ? number * 100 : number
        )}%`;
    };

    const formatBoolean = (value) =>
        value == null ? "—" : value ? "Yes" : "No";

    const formatLevel = (value) =>
        value
            ? value.charAt(0).toUpperCase() + value.slice(1)
            : "—";

    $("institution-report-title").textContent =
        report.report_id;

    $("report-summary-risk-level").textContent =
        formatLevel(report.risk_level);

    $("report-summary-risk-score").textContent =
        display(report.risk_score);

    $("report-summary-confidence").textContent =
        formatConfidence(report.detection_confidence);

    const container = $("report-details");

    container.replaceChildren();

    // ========================================================
    // INFORMATION CARD
    // ========================================================

    function createInformationCard(title, className, fields) {

        const card = document.createElement("section");
        card.className = className;

        const heading = document.createElement("h3");
        heading.textContent = title;

        const grid = document.createElement("div");
        grid.className = "review-details-grid";

        fields.forEach(([label, value]) => {

            const field = document.createElement("div");

            const labelElement = document.createElement("small");
            labelElement.textContent = label;

            const content = document.createElement("strong");
            content.textContent = display(value);

            field.append(labelElement, content);
            grid.appendChild(field);

        });

        card.append(heading, grid);

        return card;
    }

    function createMetric(label, id, value) {

        const item = document.createElement("div");

        const heading = document.createElement("small");
        heading.textContent = label;

        const content = document.createElement("strong");
        content.id = id;
        content.textContent = display(value);

        item.append(heading, content);

        return item;
    }

    function createSignals(label, id, values) {

        const section = document.createElement("div");
        section.className = "detection-signals";

        const heading = document.createElement("small");
        heading.textContent = label;

        const content = document.createElement("div");
        content.id = id;

        let items = values;

        if (typeof items === "string") {
            try {
                items = JSON.parse(items);
            } catch {
                items = [items];
            }
        }

        if (!Array.isArray(items)) {
            items = items == null ? [] : [items];
        }

        if (!items.length) {

            content.textContent = "—";

        } else {

            items.forEach(value => {

                const item = document.createElement("div");

                item.textContent =
                    typeof value === "object"
                        ? JSON.stringify(value)
                        : String(value);

                content.appendChild(item);

            });

        }

        section.append(heading, content);

        return section;
    }

    // ========================================================
    // REPORT LAYOUT
    // ========================================================

    const layout = document.createElement("div");
    layout.className = "report-section-layout";

    const leftColumn = document.createElement("div");
    leftColumn.className = "report-column report-column-left";

    const rightColumn = document.createElement("div");
    rightColumn.className = "report-column report-column-right";

    // ========================================================
    // REPORT INFORMATION
    // ========================================================

    leftColumn.appendChild(
        createInformationCard(
            "Report Information",
            "report-info-card",
            [
                ["Platform", report.platform],
                ["Source reference", report.source_reference],
                ["Source", report.source_type],
                ["Source channel", report.source_channel],
                ["Risk level", formatLevel(report.risk_level)],
                ["Risk score", report.risk_score],
                [
                    "Current status",
                    formatStatus(report.review_status)
                ],
                [
                    "Immediate danger",
                    formatBoolean(report.is_immediate_danger)
                ],
            ]
        )
    );

    // ========================================================
    // GEOGRAPHIC INFORMATION
    // ========================================================

    leftColumn.appendChild(
        createInformationCard(
            "Geographic Information",
            "report-geographic-card",
            [
                ["Incident location", report.incident_location],
                ["Latitude", report.geo_latitude],
                ["Longitude", report.geo_longitude],
                ["Geographic location", report.geo_location_text],
                ["Geographic source", report.geo_source],
                [
                    "Geographic verification",
                    report.geo_verification_status
                ],
            ]
        )
    );

    // ========================================================
    // AUTOMATED DETECTION
    // ========================================================

    const detection = document.createElement("section");

    detection.id = "automated-detection-section";
    detection.className = "review-field";

    const detectionHeading = document.createElement("span");
    detectionHeading.textContent = "Automated Detection";

    const detectionSummary = document.createElement("div");
    detectionSummary.className = "detection-summary";

    detectionSummary.append(
        createMetric(
            "Confidence",
            "review-detection-confidence",
            formatConfidence(report.detection_confidence)
        ),
        createMetric(
            "Detector",
            "review-detection-source",
            report.detection_source
        )
    );

    detection.append(
        detectionHeading,
        detectionSummary,
        createSignals(
            "Signals",
            "review-detection-signals",
            report.detection_signals
        )
    );

    rightColumn.appendChild(detection);

    // ========================================================
    // INSTITUTION ASSIGNMENT
    // ========================================================

    rightColumn.appendChild(
        createInformationCard(
            "Institution Assignment",
            "report-assignment-card",
            [
                ["Institution", currentUser.username],
                [
                    "Current status",
                    formatStatus(report.institution_review_status)
                ],
                ["Referred at", formatDate(report.referred_at)],
                [
                    "Last reviewed",
                    formatDate(report.institution_reviewed_at)
                ],
            ]
        )
    );

    layout.append(leftColumn, rightColumn);

    container.appendChild(layout);

    // ========================================================
    // REPORT METADATA
    // ========================================================

    function createReportField(label, id, value) {

        const field = document.createElement("div");
        field.className = "review-field";

        const heading = document.createElement("span");
        heading.textContent = label;

        const content = document.createElement("p");
        content.id = id;
        content.textContent = display(value);

        field.append(heading, content);

        return field;
    }

    const metadata = document.createElement("div");
    metadata.className = "report-metadata-row";

    const signalScore = document.createElement("div");
    signalScore.className = "detail-item";

    signalScore.appendChild(
        createMetric(
            "Signal score",
            "report-detection-signal-score",
            report.detection_signal_score
        )
    );

    const reason = createReportField(
        "Reason",
        "review-reason",
        report.reason
    );

    const urlField = document.createElement("div");
    urlField.className = "review-field";

    const urlHeading = document.createElement("span");
    urlHeading.textContent = "Report URL";

    const urlLink = document.createElement("a");
    urlLink.id = "review-url";
    urlLink.textContent = display(report.url);

    if (report.url) {
        try {

            const url = new URL(report.url);

            if (["http:", "https:"].includes(url.protocol)) {
                urlLink.href = url.href;
                urlLink.target = "_blank";
                urlLink.rel = "noopener noreferrer";
            }

        } catch {
            // Invalid URLs remain plain text.
        }
    }

    urlField.append(urlHeading, urlLink);

    metadata.append(signalScore, reason, urlField);

    container.appendChild(metadata);

    // ========================================================
    // DESCRIPTION
    // ========================================================

    container.appendChild(
        createReportField(
            "Description",
            "review-description",
            report.description
        )
    );

    // ========================================================
    // AI ASSESSMENT
    // ========================================================

    const ai = report.ai_assessment || {};
    const comparison = report.risk_comparison || {};

    const assessment = document.createElement("section");
    assessment.className = "review-field ai-assessment-card";

    const assessmentHeading = document.createElement("span");
    assessmentHeading.textContent = "AI Assessment";

    const assessmentNote = document.createElement("p");
    assessmentNote.className = "review-assessment-note";

    assessmentNote.textContent =
        "AI risk scores may reflect a situation reported by a " +
        "third party, not necessarily direct exposure caused " +
        "by the publication being reviewed. AI assessments " +
        "are preliminary and require human verification.";

    const assessmentMetrics = document.createElement("div");
    assessmentMetrics.className = "ai-assessment-metrics";

    assessmentMetrics.append(
        createMetric(
            "AI risk level",
            "review-ai-level",
            formatLevel(ai.level)
        ),
        createMetric(
            "AI risk score",
            "review-ai-score",
            ai.score
        ),
        createMetric(
            "Relationship",
            "review-risk-relationship",
            comparison.relationship
        ),
        createMetric(
            "Needs attention",
            "review-risk-attention",
            formatBoolean(comparison.needs_attention)
        )
    );

    assessment.append(
        assessmentHeading,
        assessmentNote,
        assessmentMetrics,
        createSignals(
            "AI reasons",
            "review-ai-reasons",
            ai.reasons
        )
    );

    container.appendChild(assessment);

    // ========================================================
    // INSTITUTIONAL NOTES
    // ========================================================

    container.appendChild(
        createReportField(
            "Latest institutional notes",
            "institution-latest-notes",
            report.institution_review_notes
        )
    );
}

$("download-institution-pdf").addEventListener("click", async () => {
    if (!selectedActionId) return;

    const button = $("download-institution-pdf");
    const actionId = selectedActionId;

    button.disabled = true;

    try {
        const response = await fetch(
            `/institution/reports/${actionId}/export/pdf`,
            {
                headers: {
                    Authorization: `Bearer ${accessToken}`,
                },
                cache: "no-store",
            }
        );

        if (!response.ok) {
            throw new Error("Unable to download PDF.");
        }

        const blob = await response.blob();

        const disposition = response.headers.get(
            "Content-Disposition"
        );

        const filename =
            disposition?.match(/filename="([^"]+)"/)?.[1]
            || "ChildSafe_Institution.pdf";

        const url = URL.createObjectURL(blob);
        const link = document.createElement("a");

        link.href = url;
        link.download = filename;

        document.body.appendChild(link);
        link.click();
        link.remove();

        setTimeout(() => URL.revokeObjectURL(url), 1000);

    } catch (error) {
        alert(error.message);
    } finally {
        button.disabled = false;
    }
});

// ============================================================
// INSTITUTIONAL REVIEW FORM
// ============================================================

function renderReviewForm(report) {
    const select = $("institution-review-status");
    const notes = $("institution-review-notes");
    const button = $("save-institution-review");

    const currentStatus = report.institution_review_status;

    const allowedStatuses =
        REVIEW_TRANSITIONS[currentStatus] || [];

    select.replaceChildren();

    const placeholder = document.createElement("option");

    placeholder.value = "";
    placeholder.textContent = "Select review status";
    placeholder.disabled = true;
    placeholder.selected = true;

    select.appendChild(placeholder);

    allowedStatuses.forEach(status => {
        const option = document.createElement("option");

        option.value = status;
        option.textContent = formatStatus(status);

        select.appendChild(option);
    });

    notes.value = "";

    const completed = allowedStatuses.length === 0;

    select.disabled = completed;
    notes.disabled = completed;
    button.disabled = completed;

    if (completed) {
        $("institution-review-message").textContent =
            currentStatus === "confirmed"
                ? "Institutional review completed."
                : "No review transition available.";
    }
}


// ============================================================
// SAVE INSTITUTIONAL REVIEW
// ============================================================

$("institution-review-form").addEventListener(
    "submit",
    async event => {
        event.preventDefault();

        if (!selectedActionId || savingReview) return;

        const actionId = selectedActionId;

        const status = $("institution-review-status").value;
        const notes = $("institution-review-notes").value.trim();

        const button = $("save-institution-review");
        const message = $("institution-review-message");

        if (!status) {
            message.textContent = "Select a review status.";
            return;
        }

        savingReview = true;
        button.disabled = true;

        message.textContent = "";

        try {
            await apiFetch(
                `/institution/reports/${actionId}/review`,
                {
                    method: "PATCH",
                    headers: {
                        "Content-Type": "application/json",
                    },
                    body: JSON.stringify({
                        status,
                        notes: notes || null,
                    }),
                }
            );

        } catch (error) {
            message.textContent = error.message;
            button.disabled = false;
            savingReview = false;
            return;
        }

        try {
            const [report, history] = await Promise.all([
                apiFetch(`/institution/reports/${actionId}`),
                apiFetch(`/institution/reports/${actionId}/history`),
            ]);

            renderReportDetails(report);
            renderReviewForm(report);
            renderHistory(history);

            message.textContent = "Review saved successfully.";

            await Promise.all([
                loadMetrics(),
                loadReports(),
            ]);

        } catch (error) {
            button.disabled = true;

            message.textContent =
                "Review saved. Refresh the dashboard to load the latest data.";

        } finally {
            savingReview = false;
        }
    }
);


// ============================================================
// REVIEW HISTORY
// ============================================================

function renderHistory(history) {
    const container = $("institution-review-history");

    container.replaceChildren();

    if (!history.length) {
        container.textContent = "No institutional reviews yet.";
        return;
    }

    const { table, tbody } = createTable([
        "Previous status",
        "New status",
        "Notes",
        "Date",
    ]);

    history.forEach(entry => {
        const row = document.createElement("tr");

        row.appendChild(
            createCell(formatStatus(entry.previous_status))
        );

        row.appendChild(
            createCell(formatStatus(entry.new_status))
        );

        row.appendChild(createCell(entry.notes));

        row.appendChild(
            createCell(formatDate(entry.created_at))
        );

        tbody.appendChild(row);
    });

    container.appendChild(table);
}


// ============================================================
// DASHBOARD EVENTS
// ============================================================

$("logout-button").addEventListener("click", logout);

$("close-institution-report").addEventListener(
    "click",
    () => {
        if (savingReview) return;

        detailRequestId++;
        selectedActionId = null;

        $("report-review-panel").classList.add("hidden");

        $("report-details").replaceChildren();
        $("institution-review-history").replaceChildren();
        $("institution-review-form").reset();
    }
);

$("refresh-reports-button").addEventListener(
    "click",
    async () => {
        if (savingReview) return;

        const button = $("refresh-reports-button");
        const message = $("institution-dashboard-message");

        button.disabled = true;
        message.textContent = "";

        detailRequestId++;
        selectedActionId = null;

        $("report-review-panel").classList.add("hidden");

        $("report-details").replaceChildren();
        $("institution-review-history").replaceChildren();
        $("institution-review-form").reset();

        try {
            await Promise.all([
                loadMetrics(),
                loadReports(),
            ]);

        } catch (error) {
            message.textContent = error.message;

        } finally {
            button.disabled = false;
        }
    }
);

$("dashboard-section-select").addEventListener(
    "change",
    () => {
        const section =
            $("dashboard-section-select").value;

        $("institution-overview").classList.toggle(
            "hidden",
            section !== "overview"
        );

        if (section === "assigned-reports") {
            $("institution-reports-panel").scrollIntoView({
                behavior: "smooth",
                block: "start",
            });
        }
    }
);

// ============================================================
// INITIALIZE DASHBOARD
// ============================================================

async function initializeDashboard() {
    if (!accessToken) {
        logout();
        return;
    }

    try {
        const authorized = await loadCurrentUser();

        if (!authorized) return;

        await Promise.all([
            loadMetrics(),
            loadReports(),
        ]);

        $("institution-loading").classList.add("hidden");
        $("dashboard-view").classList.remove("hidden");

    } catch (error) {
        const loading = $("institution-loading");

        loading.textContent = error.message;

        const button = document.createElement("button");

        button.type = "button";
        button.textContent = "Return to login";
        button.addEventListener("click", logout);

        loading.appendChild(document.createElement("br"));
        loading.appendChild(button);
    }
}

initializeDashboard();