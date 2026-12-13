const loginView = document.getElementById("login-view");
const dashboardView = document.getElementById("dashboard-view");

const loginForm = document.getElementById("login-form");
const loginError = document.getElementById("login-error");

const logoutButton = document.getElementById("logout-button");
const periodFilter = document.getElementById("period-filter");
const dashboardSectionSelect =document.getElementById("dashboard-section-select");


const reportActionModal =
    document.getElementById(
        "report-action-modal"
    );

const reportActionForm =
    document.getElementById(
        "report-action-form"
    );

const addReportActionButton =
    document.getElementById(
        "add-report-action-button"
    );

const closeReportActionModalButton =
    document.getElementById(
        "close-report-action-modal"
    );

const reportActionBackdrop =
    document.getElementById(
        "report-action-backdrop"
    );
    const updateActionModal =
    document.getElementById(
        "update-action-modal"
    );

const updateActionForm =
    document.getElementById(
        "update-action-form"
    );

const closeUpdateActionModalButton =
    document.getElementById(
        "close-update-action-modal"
    );

const updateActionBackdrop =
    document.getElementById(
        "update-action-backdrop"
    );
    const reportEvidenceModal =
    document.getElementById(
        "report-evidence-modal"
    );

const reportEvidenceForm =
    document.getElementById(
        "report-evidence-form"
    );

const addReportEvidenceButton =
    document.getElementById(
        "add-report-evidence-button"
    );

const closeReportEvidenceModalButton =
    document.getElementById(
        "close-report-evidence-modal"
    );

const reportEvidenceBackdrop =
    document.getElementById(
        "report-evidence-backdrop"
    );
let accessToken = sessionStorage.getItem("childsafe_access_token");
let currentUser = null;
let selectedReportId = null;
let cachedReports = [];
let activeReportFilter = "all";
function closeUpdateActionModal() {
    if (!updateActionModal) {
        return;
    }

    updateActionModal.classList.add(
        "hidden"
    );

    if (updateActionForm) {
        updateActionForm.reset();
    }
}
function openReportEvidenceModal() {
    if (!selectedReportId) {
        console.error(
            "No report selected."
        );

        return;
    }

    if (!reportEvidenceModal) {
        console.error(
            "Report evidence modal not found."
        );

        return;
    }

    const message =
        document.getElementById(
            "report-evidence-message"
        );

    if (message) {
        message.textContent = "";
    }

    reportEvidenceModal.classList.remove(
        "hidden"
    );

    document.body.classList.add(
        "modal-open"
    );
}


function closeReportEvidenceModal() {
    if (!reportEvidenceModal) {
        return;
    }

    reportEvidenceModal.classList.add(
        "hidden"
    );

    document.body.classList.remove(
        "modal-open"
    );

    if (reportEvidenceForm) {
        reportEvidenceForm.reset();
    }
}
function openReportActionModal() {
    if (!selectedReportId) {
        console.error(
            "No report selected."
        );

        return;
    }

    if (!reportActionModal) {
        console.error(
            "Report action modal not found."
        );

        return;
    }

    const message =
        document.getElementById(
            "report-action-message"
        );

    if (message) {
        message.textContent = "";
    }

    reportActionModal.classList.remove(
        "hidden"
    );

    document.body.classList.add(
        "modal-open"
    );
}

function closeReportActionModal() {
    const modal =
        document.getElementById(
            "report-action-modal"
        );

    if (!modal) {
        return;
    }

    modal.classList.add(
        "hidden"
    );

    document.body.classList.remove(
        "modal-open"
    );

    const form =
        document.getElementById(
            "report-action-form"
        );

    if (form) {
        form.reset();
    }
}
if (addReportActionButton) {
    addReportActionButton.addEventListener(
        "click",
        openReportActionModal
    );
}

if (closeReportActionModalButton) {
    closeReportActionModalButton.addEventListener(
        "click",
        closeReportActionModal
    );
}

if (reportActionBackdrop) {
    reportActionBackdrop.addEventListener(
        "click",
        closeReportActionModal
    );
}

if (closeReportActionModalButton) {
    closeReportActionModalButton.addEventListener(
        "click",
        closeReportActionModal
    );
}

if (reportActionBackdrop) {
    reportActionBackdrop.addEventListener(
        "click",
        closeReportActionModal
    );
}
if (addReportEvidenceButton) {
    addReportEvidenceButton.addEventListener(
        "click",
        openReportEvidenceModal
    );
}

if (closeReportEvidenceModalButton) {
    closeReportEvidenceModalButton.addEventListener(
        "click",
        closeReportEvidenceModal
    );
}

if (reportEvidenceBackdrop) {
    reportEvidenceBackdrop.addEventListener(
        "click",
        closeReportEvidenceModal
    );
}
function authHeaders() {
    return {
        "Authorization": `Bearer ${accessToken}`,
    };
}

async function createReportEvidence(
    reportId,
    evidenceType,
    sourceUrl,
    platform,
    externalReference,
    contentHash,
    notes,
) {
    const numericReportId =
        getNumericReportId(
            reportId
        );

    const response = await apiFetch(
        `/reports/${numericReportId}/evidence`,
        {
            method: "POST",

            headers: {
                "Content-Type":
                    "application/json",
            },

            body: JSON.stringify({
                evidence_type:
                    evidenceType,

                source_url:
                    sourceUrl || null,

                platform:
                    platform || null,

                external_reference:
                    externalReference || null,

                content_hash:
                    contentHash || null,

                notes:
                    notes || null,
            }),
        },
    );

    if (!response.ok) {
        const data =
            await response.json();

        throw new Error(
            typeof data.detail === "string"
                ? data.detail
                : "Unable to save evidence."
        );
    }

    return response.json();
}
async function apiFetch(
    url,
    options = {},
) {
    const headers = {
        ...(options.headers || {}),
    };

    if (accessToken) {
        headers["Authorization"] = `Bearer ${accessToken}`;
    }

    const response = await fetch(
        url,
        {
            ...options,
            headers,
        },
    );

    if (response.status === 401) {
        logout();
        throw new Error("Authentication expired.");
    }

    return response;
}

async function downloadReportPdf() {
    if (
        !selectedReportId
        || !currentUser
        || !["admin", "senior_reviewer"].includes(
            currentUser.role
        )
    ) {
        return;
    }

    const button = document.getElementById(
        "download-report-pdf-button"
    );

    const numericReportId = getNumericReportId(
        selectedReportId
    );

    if (!Number.isSafeInteger(Number(numericReportId))
        || Number(numericReportId) <= 0) {
        alert("Invalid report ID.");
        return;
    }

    button.disabled = true;
    button.textContent = "Preparing PDF...";

    try {
        const response = await apiFetch(
            `/reports/${numericReportId}/export/pdf`,
            {
                headers: {
                    "Accept": "application/pdf",
                },
            }
        );

        if (!response.ok) {
            throw new Error(
                `PDF export failed (HTTP ${response.status}).`
            );
        }

        const blob = await response.blob();

        if (
            !blob.type.includes("pdf")
            || blob.size === 0
        ) {
            throw new Error("Invalid PDF response.");
        }

        const fileUrl = URL.createObjectURL(blob);
        const link = document.createElement("a");

        link.href = fileUrl;
        link.download = (
            `ChildSafe_CV-${String(numericReportId).padStart(6, "0")}.pdf`
        );

        document.body.appendChild(link);
        link.click();
        link.remove();

        setTimeout(() => {
            URL.revokeObjectURL(fileUrl);
        }, 1000);

    } catch (error) {
        console.error("PDF export error:", error);
        alert(
            "Unable to download PDF. Please try again."
        );
    } finally {
        button.disabled = false;
        button.textContent = "Download PDF";
    }
}
document.getElementById(
    "download-report-pdf-button"
)?.addEventListener(
    "click",
    downloadReportPdf
);
function logout() {
    accessToken = null;
    currentUser = null;
    cachedReports = [];
    activeReportFilter = "all";


    sessionStorage.removeItem(
        "childsafe_access_token"
    );

    dashboardView.classList.add("hidden");
    loginView.classList.remove("hidden");
}



async function login(
    username,
    password,
) {
    const body = new URLSearchParams();

    body.append("username", username);
    body.append("password", password);

    const response = await fetch(
        "/auth/login",
        {
            method: "POST",
            headers: {
                "Content-Type":
                    "application/x-www-form-urlencoded",
            },
            body,
        },
    );

    if (!response.ok) {
        throw new Error(
            "Incorrect username or password."
        );
    }

    const data = await response.json();


    accessToken = data.access_token;

    sessionStorage.setItem(
        "childsafe_access_token",
        accessToken,
    );
}
function applyRoleNavigation(user) {
    const select =
        document.getElementById(
            "dashboard-section-select"
        );

    const options = Array.from(
        select.options
    );

    const isAdmin =
        user.role === "admin";
        const canViewMetrics = (
            user.role === "admin"
            || user.role === "senior_reviewer"
        );
    const isReviewer = (
        user.role === "reviewer"
        || user.role === "senior_reviewer"
    );

    options.forEach(option => {
        const requiredRole =
            option.dataset.role;

        if (!requiredRole) {
            option.hidden = false;
            option.disabled = false;
            return;
        }
        if (requiredRole === "metrics") {
            option.hidden = !canViewMetrics;
            option.disabled = !canViewMetrics;
            return;
        }
        if (
            requiredRole === "admin"
            && !isAdmin
        ) {
            option.hidden = true;
            option.disabled = true;
            return;
        }

        if (
            requiredRole === "review"
            && (
                isAdmin
                || isReviewer
            )
        ) {
            option.hidden = false;
            option.disabled = false;
            return;
        }

        option.hidden = false;
        option.disabled = false;
    });


    if (canViewMetrics) {
        select.value = "overview";
    } else {
        select.value = "recent-reports";
    }
    showDashboardSection(
        select.value
    );
}

async function loadCurrentUser() {
    const response = await apiFetch(
        "/auth/me"
    );

    if (!response.ok) {
        throw new Error(
            "Unable to load reviewer."
        );
    }

    currentUser = await response.json();

    applyRoleNavigation(
        currentUser
    );

    document.getElementById(
        "current-user"
    ).textContent = (
        `${currentUser.username} · ${currentUser.role}`
    );

    const isAdmin = (
        currentUser.role === "admin"
    );
    const canViewMetrics = (
        currentUser.role === "admin"
        || currentUser.role === "senior_reviewer"
    );
    const canAssign = (
        currentUser.role === "admin"
        || currentUser.role === "senior_reviewer"
        || currentUser.role === "reviewer"
    );
    const assignmentControls =
        document.getElementById(
            "admin-assignment-controls"
        );

    if (assignmentControls) {
        assignmentControls.classList.toggle(
            "hidden",
            !canAssign
        );
    }
    document.getElementById(
        "risk-distribution-section"
    ).classList.toggle(
        "hidden",
        !canViewMetrics
    );
    document.querySelectorAll(
        ".metrics-only"
    ).forEach(element => {
        element.classList.toggle(
            "hidden",
            !canViewMetrics
        );
    });
    document.querySelectorAll(
        ".admin-only"
    ).forEach(element => {
        element.classList.toggle(
            "hidden",
            !isAdmin
        );
    });


    document.querySelectorAll(
        ".reviewer-only"
    ).forEach(element => {
        element.classList.toggle(
            "hidden",
            isAdmin
        );
    });
    document.getElementById(
        "reviewers-panel"
    ).classList.toggle(
        "hidden",
        !isAdmin,
    );

    document.getElementById(
        "audit-panel"
    ).classList.toggle(
        "hidden",
        !isAdmin,
    );
}
async function loadMetrics() {
    const days = Number(
        periodFilter.value
    );

    const canViewMetrics = (
        currentUser?.role === "admin"
        || currentUser?.role === "senior_reviewer"
    );
    // ==========================================
    // ADMIN
    // ==========================================

    if (canViewMetrics) {
        const response = await apiFetch(
            `/reports/admin/metrics?days=${days}`
        );

        if (!response.ok) {
            console.error(
                "Unable to load admin metrics:",
                response.status
            );

            return;
        }

        const data = await response.json();

        document.getElementById(
            "metric-total"
        ).textContent = (
            data.total_reports
        );

        document.getElementById(
            "metric-pending"
        ).textContent = (
            data.pending
        );

        document.getElementById(
            "metric-urgent"
        ).textContent = (
            data.urgent_pending
        );

        document.getElementById(
            "metric-confirmed"
        ).textContent = (
            data.confirmed
        );

        document.getElementById(
            "metric-escalated"
        ).textContent = (
            data.escalated
        );

        document.getElementById(
            "metric-confirmation-rate"
        ).textContent = (
            `${data.confirmation_rate}%`
        );

        document.getElementById(
                "risk-low"
            ).textContent = (
                data.risk_distribution?.low ?? 0
            );

            document.getElementById(
                "risk-medium"
            ).textContent = (
                data.risk_distribution?.medium ?? 0
            );

            document.getElementById(
                "risk-high"
            ).textContent = (
                data.risk_distribution?.high ?? 0
            );

            document.getElementById(
                "risk-critical"
            ).textContent = (
                data.risk_distribution?.critical ?? 0
            );

            if (currentUser?.role === "admin") {
                return;
            }
    }


    // ==========================================
    // REVIEWER
    // ==========================================

    const reportsResponse = await apiFetch(
        "/reports/"
    );

    if (!reportsResponse.ok) {
        console.error(
            "Unable to load reviewer reports:",
            reportsResponse.status
        );

        return;
    }

    const reports =
        await reportsResponse.json();


    const cutoff = new Date();

    cutoff.setDate(
        cutoff.getDate() - days
    );


    const filteredReports =
        reports.filter(report => {
            if (!report.created_at) {
                return true;
            }

            const created =
                new Date(
                    report.created_at
                );

            return created >= cutoff;
        });


    const pending =
        filteredReports.filter(
            report =>
                report.review_status
                === "pending"
        ).length;


    const underReview =
        filteredReports.filter(
            report =>
                report.review_status
                === "under_review"
        ).length;


    const reviewed =
        filteredReports.filter(
            report =>
                report.review_status
                === "reviewed"
        ).length;


    document.getElementById(
        "metric-pending"
    ).textContent = pending;


    const underReviewElement =
        document.getElementById(
            "metric-under-review"
        );

    if (underReviewElement) {
        underReviewElement.textContent =
            underReview;
    }


    const reviewedElement =
        document.getElementById(
            "metric-reviewed"
        );

    if (reviewedElement) {
        reviewedElement.textContent =
            reviewed;
    }


    // ==========================================
    // URGENT
    // ==========================================

    const urgentResponse = await apiFetch(
        "/reports/review-queue"
    );

    if (!urgentResponse.ok) {
        console.error(
            "Unable to load urgent queue:",
            urgentResponse.status
        );

        return;
    }

    const urgentReports =
    await urgentResponse.json();

    const urgentCount =
        urgentReports.filter(
            report =>
                report.queue_priority === "urgent"
        ).length;

    document.getElementById(
        "metric-urgent"
    ).textContent = (
        urgentCount
    );
}


function renderTable(
    containerId,
    columns,
    rows,
) {
    const container = document.getElementById(
        containerId
    );

    if (!rows.length) {
        container.innerHTML = (
            `<div class="empty-state">
                No data available.
            </div>`
        );

        return;
    }

    const head = columns
        .map(
            column => `<th>${column.label}</th>`
        )
        .join("");

    const body = rows
        .map(row => {
            const cells = columns
                .map(column => {
                    const value = row[column.key];

                    return (
                        `<td>${value ?? ""}</td>`
                    );
                })
                .join("");

            return `<tr>${cells}</tr>`;
        })
        .join("");

    container.innerHTML = `
        <table>
            <thead>
                <tr>${head}</tr>
            </thead>

            <tbody>
                ${body}
            </tbody>
        </table>
    `;
}


async function loadReportTrend() {
    const days = periodFilter.value;

    const response = await apiFetch(
        `/reports/admin/metrics/trend?days=${days}`
    );

    if (!response.ok) {
        return;
    }

    const rows = await response.json();

    renderTable(
        "report-trend",
        [
            {
                key: "date",
                label: "Date",
            },
            {
                key: "created",
                label: "Created",
            },
            {
                key: "confirmed",
                label: "Confirmed",
            },
            {
                key: "escalated",
                label: "Escalated",
            },
        ],
        rows,
    );
}


async function loadReviewTrend() {
    const days = periodFilter.value;

    const response = await apiFetch(
        `/reports/admin/review-trend?days=${days}`
    );

    if (!response.ok) {
        return;
    }

    const rows = await response.json();

    renderTable(
        "review-trend",
        [
            {
                key: "date",
                label: "Date",
            },
            {
                key: "review_events",
                label: "Review events",
            },
            {
                key: "confirmed",
                label: "Confirmed",
            },
            {
                key: "dismissed",
                label: "Dismissed",
            },
            {
                key: "escalated",
                label: "Escalated",
            },
        ],
        rows,
    );
}

function escapeHtml(value) {
    if (value === null || value === undefined) {
        return "";
    }

    return String(value)
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;")
        .replaceAll('"', "&quot;")
        .replaceAll("'", "&#039;");
}

function getNumericReportId(reportId) {
    const match = String(reportId).match(/^CV-(\d+)$/);

    if (!match) {
        throw new Error(
            `Invalid report ID: ${reportId}`
        );
    }

    return Number(match[1]);
}
function getAllowedNextStatuses(currentStatus) {
    const transitions = {
        pending: [
            "under_review",
        ],

        under_review: [
            "reviewed",
        ],

        reviewed: [
            "confirmed",
            "dismissed",
            "escalated",
        ],

        confirmed: [],
        dismissed: [],
        escalated: [],
    };

    return transitions[currentStatus] || [];
}
function updateStatusOptions(currentStatus) {
    const select = document.getElementById(
        "review-new-status"
    );

    const allowedStatuses =
        getAllowedNextStatuses(currentStatus);

    select.innerHTML = "";

    if (!allowedStatuses.length) {
        const option = document.createElement(
            "option"
        );

        option.value = "";
        option.textContent = "No further action";

        select.appendChild(option);
        select.disabled = true;

        return;
    }

    select.disabled = false;

    const placeholder = document.createElement(
        "option"
    );

    placeholder.value = "";
    placeholder.textContent = "Select status";
    placeholder.disabled = true;
    placeholder.selected = true;

    select.appendChild(placeholder);

    allowedStatuses.forEach(status => {
        const option = document.createElement(
            "option"
        );

        option.value = status;

        option.textContent = status
            .replaceAll("_", " ")
            .replace(/\b\w/g, letter =>
                letter.toUpperCase()
            );

        select.appendChild(option);
    });
}

function renderInstitutionAssignments(actionsData) {
    const container = document.getElementById(
        "review-institution-assignment"
    );

    const select = document.getElementById(
        "assignment-institution-select"
    );

    if (!container) {
        return;
    }

    const referrals = (
        actionsData?.history || []
    ).filter(action =>
        action.action_type === "institution_referral"
        && action.status !== "cancelled"
        && action.recipient_reviewer_id
    );

    container.replaceChildren();

    if (select) {
        Array.from(select.options).forEach(option => {
            option.disabled = referrals.some(
                action =>
                    String(action.recipient_reviewer_id)
                    === option.value
            );
        });

        select.value = "";
    }

    if (!referrals.length) {
        container.textContent = "Unassigned";
        return;
    }

    referrals.forEach(action => {
        const institutionName =
            action.recipient_reviewer_username
            || Array.from(select?.options || []).find(
                option =>
                    option.value ===
                    String(action.recipient_reviewer_id)
            )?.textContent
            || `Institution #${action.recipient_reviewer_id}`;

        const status = (
            action.institution_review_status
            || "pending"
        ).replaceAll("_", " ");

        const item = document.createElement("div");

        item.textContent = `${institutionName} · ${status}`;

        container.appendChild(item);
    });
}
function renderReportActions(actionsData) {
    const container =
        document.getElementById(
            "report-actions-list"
        );

    const emptyState =
        document.getElementById(
            "report-actions-empty"
        );

    if (!container || !emptyState) {
        return;
    }

    const actions = (
        actionsData?.history || []
    );

    if (!actions.length) {
        container.innerHTML = "";

        container.classList.add(
            "hidden"
        );

        emptyState.classList.remove(
            "hidden"
        );

        return;
    }

    emptyState.classList.add(
        "hidden"
    );

    container.classList.remove(
        "hidden"
    );

    container.innerHTML = `
        <table>
            <thead>
                <tr>
                    <th>Action</th>
                    <th>Status</th>
                    <th>Created by</th>
                    <th>Reference</th>
                    <th>Created</th>
                    <th>Manage</th>

                </tr>
            </thead>

            <tbody>
                ${actions.map(action => `

                    ${
                        action.notes
                            ? `
                            <tr>
                            <td>
                                ${escapeHtml(
                                    (
                                        action.action_type
                                        || "unknown"
                                    )
                                    .replaceAll(
                                        "_",
                                        " "
                                    )
                                    .replace(
                                        /\b\w/g,
                                        letter =>
                                            letter.toUpperCase()
                                    )
                                )}
                            </td>

                            <td>
                                <span
                                    class="
                                        status-badge
                                        action-status-${escapeHtml(
                                            action.status
                                            || "unknown"
                                        )}
                                    "
                                >
                                    ${escapeHtml(
                                        (
                                            action.status
                                            || "unknown"
                                        ).replaceAll(
                                            "_",
                                            " "
                                        )
                                    )}
                                </span>
                            </td>

                            <td>
                                ${escapeHtml(
                                    action.created_by_username
                                    || (
                                        `Reviewer #${
                                            action.created_by_reviewer_id
                                            ?? "—"
                                        }`
                                    )
                                )}
                            </td>

                            <td>
                                ${escapeHtml(
                                    action.external_reference
                                    || "—"
                                )}
                            </td>

                            <td>
                                ${escapeHtml(
                                    action.created_at
                                    ? formatDateTime(
                                        action.created_at
                                    )
                                    : "—"
                                )}
                            </td>

                            <td>
                                <button
                                    type="button"
                                    class="secondary-button update-action-button"
                                    data-action-id="${escapeHtml(
                                        action.id
                                    )}"
                                    data-action-status="${escapeHtml(
                                        action.status || "pending"
                                    )}"
                                    data-action-notes="${escapeHtml(
                                        action.notes || ""
                                    )}"
                                    data-action-reference="${escapeHtml(
                                        action.external_reference || ""
                                    )}"
                                    data-action-platform="${escapeHtml(
                                        action.platform || ""
                                    )}"

                                    data-action-destination="${escapeHtml(
                                        action.destination || ""
                                    )}"

                                    data-action-result="${escapeHtml(
                                        action.external_result || ""
                                    )}"

                                >
                                    Update
                                </button>
                            </td>
                        </tr>
                        ${
                            action.notes
                                ? `
                                    <tr
                                        class="action-notes-row"
                                    >
                                        <td colspan="6">
                                            <strong>
                                                Notes:
                                            </strong>

                                            ${escapeHtml(
                                                action.notes
                                            )}
                                        </td>

                                    </tr>
                                    ${
                                        (
                                            action.platform
                                            || action.destination
                                            || action.external_reference
                                            || action.external_result
                                            || action.submitted_at
                                            || action.responded_at
                                        )
                                            ? `
                                                <tr class="action-external-details-row">
                                                    <td colspan="6">

                                                        <div class="action-external-details">

                                                            <div>
                                                                <strong>Platform:</strong>
                                                                ${escapeHtml(
                                                                    action.platform || "—"
                                                                )}
                                                            </div>

                                                            <div>
                                                                <strong>Destination:</strong>
                                                                ${escapeHtml(
                                                                    action.destination || "—"
                                                                )}
                                                            </div>

                                                            <div>
                                                                <strong>External reference:</strong>
                                                                ${escapeHtml(
                                                                    action.external_reference || "—"
                                                                )}
                                                            </div>

                                                            <div>
                                                                <strong>Result:</strong>
                                                                ${escapeHtml(
                                                                    action.external_result || "—"
                                                                )}
                                                            </div>

                                                            <div>
                                                                <strong>Submitted:</strong>
                                                                ${escapeHtml(
                                                                    action.submitted_at
                                                                        ? formatDateTime(
                                                                            action.submitted_at
                                                                        )
                                                                        : "—"
                                                                )}
                                                            </div>

                                                            <div>
                                                                <strong>Responded:</strong>
                                                                ${escapeHtml(
                                                                    action.responded_at
                                                                        ? formatDateTime(
                                                                            action.responded_at
                                                                        )
                                                                        : "—"
                                                                )}
                                                            </div>

                                                        </div>

                                                    </td>
                                                </tr>
                                            `
                                            : ""
                                    }
                                `
                                : ""
                        }
                            `
                            : ""
                    }
                `).join("")}
            </tbody>
        </table>
    `;
}

async function openReport(reportId) {
    selectedReportId = reportId;
    const pdfButton = document.getElementById(
        "download-report-pdf-button"
    );

    if (pdfButton) {
        const canExportPdf = (
            currentUser?.role === "admin"
            || currentUser?.role === "senior_reviewer"
        );

        pdfButton.classList.toggle(
            "hidden",
            !canExportPdf
        );
    }
    const numericReportId =
    getNumericReportId(reportId);

    console.log(
        "Opening report:",
        reportId
    );

    const panel = document.getElementById(
        "report-review-panel"
    );

    const response = await apiFetch(
        `/reports/${numericReportId}/audit`
    );

    if (!response.ok) {
        const errorText = await response.text();

        console.error(
            "Unable to load report audit:",
            response.status,
            errorText
        );

        throw new Error(
            `Unable to load report ${reportId}.`
        );
    }

    const data = await response.json();
    renderReportActions(
        data.actions
    );
    renderInstitutionAssignments(
        data.actions
    );
    renderReportEvidence(
        data.evidence
    );

    console.log(
        "Report audit loaded:",
        data
    );

    document.getElementById(
        "selected-report-id"
    ).textContent = reportId;

    document.getElementById(
        "review-platform"
    ).textContent = (
        data.report?.platform || "—"
    );

    document.getElementById(
        "review-risk-level"
    ).textContent = (
        data.deterministic_assessment?.level || "—"
    );

    // Report Review — summary cards
    document.getElementById(
        "report-summary-risk-level"
    ).textContent = (
        data.deterministic_assessment?.level
        || "unknown"
    ).replaceAll("_", " ").toUpperCase();

    document.getElementById(
        "report-summary-risk-score"
    ).textContent = (
        data.deterministic_assessment?.score
        ?? "—"
    );

    const summaryConfidence = (
        data.detection?.confidence
    );

    document.getElementById(
        "report-summary-confidence"
    ).textContent = (
        summaryConfidence !== null
        && summaryConfidence !== undefined
        ? `${Math.round(summaryConfidence * 100)}%`
        : "—"
    );

    const riskLevel = (
        data.deterministic_assessment?.level
        || "unknown"
    );

    const riskElement = document.getElementById(
        "review-risk-level"
    );

    riskElement.textContent = riskLevel
        .replaceAll("_", " ")
        .toUpperCase();

    riskElement.className = (
        `status-badge risk-${riskLevel}`
    );

    document.getElementById(
        "review-risk-score"
    ).textContent = (
        data.deterministic_assessment?.score
        ?? "—"
    );


    const currentStatus = (
        data.review?.current_status || "unknown"
    );


    const statusElement = document.getElementById(
        "review-current-status"
    );

    statusElement.textContent = currentStatus
        .replaceAll("_", " ")
        .toUpperCase();

    statusElement.className = (
        `status-badge status-${currentStatus}`
    );
    const assignedReviewerId =
    data.report?.assigned_reviewer_id;

let assignmentText = "Unassigned";

if (
    assignedReviewerId
    && currentUser
    && assignedReviewerId
        === currentUser.id
) {
    assignmentText =
        "Assigned to me";
}

if (
    assignedReviewerId
    && (
        !currentUser
        || assignedReviewerId
            !== currentUser.id
    )
) {
    assignmentText = (
        data.report?.assigned_reviewer_username
        || `Reviewer #${assignedReviewerId}`
    );
}

document.getElementById(
    "review-assignment"
).textContent = assignmentText;

const institutionAssignmentCard =
    document.getElementById(
        "institution-assignment-card"
    );

const canAssignInstitution = (
    currentUser
    && ["admin", "senior_reviewer"].includes(
        currentUser.role
    )
    && currentStatus === "escalated"
);

if (institutionAssignmentCard) {
    institutionAssignmentCard.classList.toggle(
        "hidden",
        !canAssignInstitution
    );
}

document.getElementById(
        "review-source-type"
    ).textContent = (
        data.report?.source_type
            ?.replaceAll("_", " ")
            || "Unknown"
    );

document.getElementById(
        "review-source-channel"
    ).textContent = (
        data.report?.source_channel
            ?.replaceAll("_", " ")
            || "—"
    );
    document.getElementById(
        "review-source-reference"
    ).textContent = (
        data.report?.source_reference
        || "—"
    );
    // ChildSafeCV Geo — Localização no relatório automático
const geoReport = data.report || {};

const geoFields = {
    "review-incident-location": geoReport.incident_location,
    "review-reporter-location": geoReport.reporter_location,
    "review-geo-latitude": geoReport.geo_latitude,
    "review-geo-longitude": geoReport.geo_longitude,
    "review-geo-location-text": geoReport.geo_location_text,
    "review-geo-source": geoReport.geo_source,
    "review-geo-verification-status":
        geoReport.geo_verification_status,
};

Object.entries(geoFields).forEach(([elementId, value]) => {
    const element = document.getElementById(elementId);

    if (element) {
        element.textContent = (
            value !== null
            && value !== undefined
            && value !== ""
        )
            ? String(value)
            : "Not provided";
    }
});
    const detectionSection = document.getElementById(
        "automated-detection-section"
    );

    const detection = data.detection || {};
    const signalScore = (
        detection.signal_score
        ?? data.report?.detection_signal_score
        ?? "—"
    );

    document.getElementById(
        "report-detection-signal-score"
    ).textContent = signalScore;

    if (
        data.report?.source_type === "automated_monitoring"
        && detection.confidence !== null
        && detection.confidence !== undefined
    ) {
        detectionSection.classList.remove(
            "hidden"
        );

        document.getElementById(
            "review-detection-confidence"
        ).textContent = (
            `${Math.round(
                detection.confidence * 100
            )}%`
        );

        document.getElementById(
            "review-detection-source"
        ).textContent = (
            detection.source || "—"
        );
        const signalScoreElement =
    document.getElementById(
        "review-detection-signal-score"
    );

    if (signalScoreElement) {
        signalScoreElement.textContent = (
            detection.signal_score
            ?? data.report?.detection_signal_score
            ?? "—"
        );
    }
        const signalsContainer =
            document.getElementById(
                "review-detection-signals"
            );

        const signals = Array.isArray(
            detection.signals
        )
            ? detection.signals
            : [];

        if (!signals.length) {
            signalsContainer.innerHTML = `
                <span class="detection-empty">
                    No detection signals available.
                </span>
            `;
        } else {
            signalsContainer.innerHTML = signals
                .map(signal => `
                    <span class="detection-chip">
                        ${escapeHtml(
                            signal.replaceAll(
                                "_",
                                " "
                            )
                        )}
                    </span>
                `)
                .join("");
        }

    } else {
        detectionSection.classList.add(
            "hidden"
        );
    }
    const aiAssessment = data.ai_assessment || {};

document.getElementById(
    "review-ai-level"
).textContent = (
    aiAssessment.level
        ? aiAssessment.level.toUpperCase()
        : "UNAVAILABLE"
);

document.getElementById(
    "review-ai-score"
).textContent = (
    aiAssessment.score ?? "—"
);

const aiReasonsContainer = document.getElementById(
    "review-ai-reasons"
);

const aiReasons = Array.isArray(
    aiAssessment.reasons
)
    ? aiAssessment.reasons
    : [];

if (!aiReasons.length) {
    aiReasonsContainer.innerHTML = `
        <span class="detection-empty">
            No AI reasons available.
        </span>
    `;
} else {
    aiReasonsContainer.innerHTML = aiReasons
        .map(reason => `
            <div class="ai-reason-item">
                ${escapeHtml(reason)}
            </div>
        `)
        .join("");
}


        const comparison = data.risk_comparison || {};

        document.getElementById(
            "review-risk-relationship"
        ).textContent = (
            comparison.relationship
                ?.replaceAll("_", " ")
                || "—"
        );

        document.getElementById(
            "review-risk-attention"
        ).textContent = (
            comparison.needs_attention === true
                ? "Yes"
                : comparison.needs_attention === false
                    ? "No"
                    : "—"
        );
    document.getElementById(
        "review-reason"
    ).textContent = (
        data.report?.reason || "—"
    );

    document.getElementById(
        "review-description"
    ).textContent = (
        data.report?.description || "—"
    );

    const reportUrl = document.getElementById(
        "review-url"
    );

    if (data.report?.url) {
        reportUrl.href = data.report.url;
        reportUrl.textContent = "Open reported content";
    } else {
        reportUrl.href = "#";
        reportUrl.textContent = "No URL available";
    }

    renderTable(
        "report-review-history",
        [
            {
                key: "previous_status",
                label: "Previous",
            },
            {
                key: "new_status",
                label: "New status",
            },
            {
                key: "decision",
                label: "Decision",
            },
            {
                key: "reviewer",
                label: "Reviewer",
            },
            {
                key: "created_at",
                label: "Created",
            },
        ],
        data.review?.history || [],
    );

    document.getElementById(
        "review-form"
    ).reset();

    updateStatusOptions(currentStatus);

    document.getElementById(
        "review-message"
    ).textContent = "";

    panel.classList.remove("hidden");

    panel.scrollIntoView({
        behavior: "smooth",
        block: "start",
    });
}

async function submitReview(
    reportId,
    newStatus,
    decision,
    notes,
) {
    const numericReportId =
    getNumericReportId(reportId);
    const response = await apiFetch(
        `/reports/${numericReportId}/review`,
        {
            method: "PATCH",
            headers: {
                "Content-Type": "application/json",
            },
            body: JSON.stringify({
                new_status: newStatus,
                decision,
                notes,
            }),
        },
    );

    if (!response.ok) {
        const errorData = await response.json();

        const detail = errorData.detail;

        if (typeof detail === "string") {
            throw new Error(detail);
        }

        if (detail?.error) {
            throw new Error(detail.error);
        }

        throw new Error(
            "Unable to submit review."
        );
    }

    return response.json();
}


async function loadReportHistory(reportId) {
    const numericReportId =
        getNumericReportId(reportId);

    const response = await apiFetch(
        `/reports/${numericReportId}/reviews`
    );

    // restante código igual

    if (!response.ok) {
        return;
    }

    const rows = await response.json();

    renderTable(
        "report-review-history",
        [
            {
                key: "previous_status",
                label: "Previous",
            },
            {
                key: "new_status",
                label: "New status",
            },
            {
                key: "decision",
                label: "Decision",
            },
            {
                key: "reviewer",
                label: "Reviewer",
            },
            {
                key: "created_at",
                label: "Created",
            },
        ],
        rows,
    );
}
async function loadReviewQueue() {
    const response = await apiFetch(
        "/reports/review-queue"
    );

    if (!response.ok) {
        console.error(
            "Unable to load review queue:",
            response.status
        );
        return;
    }

    const rows = await response.json();

    const urgentRows = rows.filter(
        row => row.queue_priority === "urgent"
    );

    const container = document.getElementById(
        "review-queue"
    );

    if (!urgentRows.length) {
        container.innerHTML = `
            <div class="empty-state">
                No urgent reports awaiting review.
            </div>
        `;
        return;
    }

    const rowsHtml = urgentRows
    .map(row => {
        let assignmentLabel =
            "Unassigned";

        if (
            row.assigned_reviewer_id
            && currentUser
            && row.assigned_reviewer_id
                === currentUser.id
        ) {
            assignmentLabel =
                "Assigned to me";
        }

        if (
            row.assigned_reviewer_id
            && (
                !currentUser
                || row.assigned_reviewer_id
                !== currentUser.id
            )
        ) {
            assignmentLabel = (
                row.assigned_reviewer_username
                || `Reviewer #${row.assigned_reviewer_id}`
            );
        }

        return `
            <tr
                class="review-queue-row"
                data-report-id="${escapeHtml(
                    row.report_id
                )}"
            >
                <td>
                    <button
                        type="button"
                        class="report-link"
                        data-report-id="${escapeHtml(
                            row.report_id
                        )}"
                    >
                        ${escapeHtml(
                            row.report_id
                        )}
                    </button>
                </td>

                <td>
                    ${escapeHtml(
                        row.platform
                    )}
                </td>

                <td>
                    ${escapeHtml(
                        (
                            row.source_type
                            || "unknown"
                        ).replaceAll(
                            "_",
                            " "
                        )
                    )}
                </td>

                <td>
                    ${escapeHtml(
                        row.risk_level
                    )}
                </td>

                <td>
                    ${escapeHtml(
                        row.risk_score
                    )}
                </td>

                <td>
                    ${escapeHtml(
                        assignmentLabel
                    )}
                </td>

                <td>
                    ${escapeHtml(
                        row.queue_priority_reason
                    )}
                </td>

                <td>
                    ${escapeHtml(
                        formatDateTime(row.created_at)
                    )}
                </td>
            </tr>
        `;
    })
    .join("");

        container.innerHTML = `
        <table>
            <thead>
                <tr>
                    <th>Report</th>
                    <th>Platform</th>
                    <th>Source</th>
                    <th>Risk</th>
                    <th>Score</th>
                    <th>Assignment</th>
                    <th>Priority reason</th>
                    <th>Created</th>
                </tr>
            </thead>

            <tbody>
                ${rowsHtml}
            </tbody>
        </table>
    `;
}

document.getElementById("create-reviewer-form")
    ?.addEventListener("submit", async (event) => {

        event.preventDefault();

        if (!currentUser || currentUser.role !== "admin") {
            return;
        }

        const form = event.currentTarget;

        const username = document.getElementById(
            "new-reviewer-username"
        ).value.trim();

        const password = document.getElementById(
            "new-reviewer-password"
        ).value;

        const role = document.getElementById(
            "new-reviewer-role"
        ).value;

        const button = document.getElementById(
            "create-reviewer-button"
        );

        const message = document.getElementById(
            "create-reviewer-message"
        );

        message.textContent = "";
        button.disabled = true;

        try {
            const response = await apiFetch(
                "/auth/reviewers",
                {
                    method: "POST",
                    headers: {
                        "Content-Type": "application/json",
                    },
                    body: JSON.stringify({
                        username,
                        password,
                        role,
                    }),
                }
            );

            const data = await response.json();

            if (!response.ok) {
                throw new Error(
                    typeof data.detail === "string"
                        ? data.detail
                        : "Unable to create account."
                );
            }

            form.reset();

            message.textContent =
                "Account created successfully.";

            try {
                await loadReviewers();
                await loadAssignmentReviewers();
                await loadAssignmentInstitutions();
                await loadAuditLog();
            } catch {
                message.textContent =
                    "Account created. Refresh the dashboard to update the lists.";
            }

        } catch (error) {
            message.textContent = error.message;

        } finally {
            button.disabled = false;
        }
    });

async function loadReviewers() {
    if (
        !currentUser
        || currentUser.role !== "admin"
    ) {
        return;
    }

    const response = await apiFetch(
        "/auth/reviewers"
    );

    if (!response.ok) {
        return;
    }

    const rows = await response.json();

    renderTable(
        "reviewers-list",
        [
            {
                key: "id",
                label: "ID",
            },
            {
                key: "username",
                label: "Username",
            },
            {
                key: "role",
                label: "Role",
            },
            {
                key: "is_active",
                label: "Active",
            },
            {
                key: "created_at",
                label: "Created",
            },
        ],
        rows,
    );
}


async function loadAuditLog() {
    if (
        !currentUser
        || currentUser.role !== "admin"
    ) {
        return;
    }

    const response = await apiFetch(
        "/auth/audit-logs?limit=50&offset=0"
    );

    if (!response.ok) {
        return;
    }

    const data = await response.json();

    renderTable(
        "audit-log",
        [
            {
                key: "id",
                label: "ID",
            },
            {
                key: "actor_reviewer_id",
                label: "Actor",
            },
            {
                key: "target_reviewer_id",
                label: "Target",
            },
            {
                key: "action",
                label: "Action",
            },
            {
                key: "details",
                label: "Details",
            },
            {
                key: "created_at",
                label: "Created",
            },
        ],
        data.items,
    );
}


async function loadDashboard() {
    await loadCurrentUser();
    if (currentUser.role === "institution_reviewer") {
        window.location.replace("/admin/institution");
        return false;
    }
    await loadAssignmentReviewers();
    await loadAssignmentInstitutions();

    // Primeiro carrega os reports,
    // porque os cards do reviewer dependem deles.
    await loadRecentReports();

    // Depois calcula/carrega o restante dashboard.
    await Promise.all([
        loadMetrics(),
        loadReportTrend(),
        loadReviewTrend(),
        loadReviewQueue(),
        loadReviewers(),
        loadAuditLog(),
        loadMonitoringRuns(),
        loadMonitoringStatus(),
        loadReviewAlerts(),
    ]);
    return true;
}


async function showDashboard() {
    dashboardView.classList.add("hidden");

    try {
        const loaded = await loadDashboard();

        if (!loaded) {
            return;
        }

        loginView.classList.add("hidden");
        dashboardView.classList.remove("hidden");

    } catch (error) {
        console.error(error);

        dashboardView.classList.add("hidden");
        loginView.classList.remove("hidden");

        loginError.textContent = error.message;
    }
}

async function loadMonitoringRuns() {
    const response = await apiFetch(
        "/monitoring/runs?limit=10"
    );

    if (!response.ok) {
        console.error(
            "Unable to load monitoring runs:",
            response.status
        );
        return;
    }

    const runs = await response.json();

    const lastRun = runs[0];

    if (lastRun) {
        document.getElementById(
            "monitoring-last-run"
        ).textContent = (
            `#${lastRun.run_id}`
        );

        document.getElementById(
            "monitoring-status"
        ).textContent = (
            lastRun.status || "—"
        );

        document.getElementById(
            "monitoring-platform"
        ).textContent = (
            lastRun.platform || "—"
        );

        document.getElementById(
            "monitoring-candidates"
        ).textContent = (
            lastRun.candidates_found ?? 0
        );

        document.getElementById(
            "monitoring-relevant"
        ).textContent = (
            lastRun.candidates_relevant ?? 0
        );

        document.getElementById(
            "monitoring-ignored"
        ).textContent = (
            lastRun.candidates_ignored ?? 0
        );

        document.getElementById(
            "monitoring-created"
        ).textContent = (
            lastRun.reports_created ?? 0
        );

        document.getElementById(
            "monitoring-duplicates"
        ).textContent = (
            lastRun.duplicates_skipped ?? 0
        );

        document.getElementById(
            "monitoring-errors"
        ).textContent = (
            lastRun.errors_count ?? 0
        );
    }
    const monitoringRows = runs.map(run => ({
        ...run,
        started_display: formatDateTime(
            run.started_at
        ),
    }));
    renderTable(
        "monitoring-runs",
        [
            {
                key: "run_id",
                label: "Run",
            },
            {
                key: "platform",
                label: "Platform",
            },
            {
                key: "status",
                label: "Status",
            },
            {
                key: "candidates_found",
                label: "Found",
            },
            {
                key: "candidates_relevant",
                label: "Relevant",
            },
            {
                key: "candidates_ignored",
                label: "Ignored",
            },
            {
                key: "reports_created",
                label: "Created",
            },
            {
                key: "duplicates_skipped",
                label: "Duplicates",
            },
            {
                key: "errors_count",
                label: "Errors",
            },
            {
                key: "started_display",
                label: "Started",

            },

        ],
        monitoringRows,
    );
}
let showDismissedReports = false;

document.addEventListener("change", event => {
    if (event.target.id !== "show-dismissed-toggle") {
        return;
    }

    showDismissedReports = event.target.checked;
    renderRecentReportsTable(cachedReports);
});

function renderRecentReportsTable(reports) {
    const container = document.getElementById(
        "recent-reports"
    );

    const visibleReports = showDismissedReports
    ? reports
    : reports.filter(
        report => String(report.review_status || "").toLowerCase() !== "dismissed"
    );

const rows = visibleReports.slice(0, 100);

const toggleHtml = `
    <label class="dismissed-toggle">
        <input
            type="checkbox"
            id="show-dismissed-toggle"
            ${showDismissedReports ? "checked" : ""}
        >
        Show dismissed
    </label>
`;

    if (!rows.length) {
        container.innerHTML = `
            ${toggleHtml}
            <div class="empty-state">
                No reports found.
            </div>
        `;

        return;
    }

    container.innerHTML = `
    ${toggleHtml}
    <table>
        <thead>
            <tr>
                <th>Report</th>
                <th>Platform</th>
                <th>Source</th>
                <th>Risk</th>
                <th>Score</th>
                <th>Review status</th>
                <th>Assignment</th>
                <th>Created</th>

            </tr>
        </thead>

        <tbody>
            ${rows.map(report => {
                const source = (
                    report.source_type
                    || "unknown"
                ).replaceAll("_", " ");

                const status = (
                    report.review_status
                    || "unknown"
                ).replaceAll("_", " ");

                let assignmentLabel =
                    "Unassigned";

                if (
                    report.assigned_reviewer_id
                    && currentUser
                    && report.assigned_reviewer_id
                        === currentUser.id
                ) {
                    assignmentLabel =
                        "Assigned to me";
                }
                else if (
                    report.assigned_reviewer_id
                    && (
                        !currentUser
                        || report.assigned_reviewer_id
                            !== currentUser.id
                    )
                ) {
                    assignmentLabel = (
                        report.assigned_reviewer_username
                        || `Reviewer #${report.assigned_reviewer_id}`
                    );
                }
                return `
                    <tr>
                        <td>
                            <button
                                type="button"
                                class="report-link recent-report-link"
                                data-report-id="${escapeHtml(
                                    report.report_id
                                )}"
                            >
                                ${escapeHtml(
                                    report.report_id
                                )}
                            </button>
                        </td>

                        <td>
                            ${escapeHtml(
                                report.platform || "—"
                            )}
                        </td>

                        <td>
                            ${escapeHtml(source)}
                        </td>

                        <td>
                            ${escapeHtml(
                                report.risk_level || "—"
                            )}
                        </td>

                        <td>
                            ${escapeHtml(
                                String(
                                    report.risk_score ?? "—"
                                )
                            )}
                        </td>

                        <td>
                            ${escapeHtml(status)}
                        </td>

                        <td>
                            ${escapeHtml(
                                assignmentLabel
                            )}
                        </td>

                        <td>
                            ${escapeHtml(
                                formatDateTime(report.created_at)
                            )}
                        </td>
                    </tr>
                `;
            }).join("")}
        </tbody>
    </table>
`;
}
async function loadRecentReports() {
    const response = await apiFetch(
        "/reports/"
    );

    if (!response.ok) {
        console.error(
            "Unable to load recent reports:",
            response.status
        );

        return;
    }

    cachedReports = await response.json();
    renderReviewerReportGroups();

    if (
        dashboardSectionSelect.value
        === "recent-reports"
    ) {
        renderRecentReportsTable(
            cachedReports
        );
    }
}
document.addEventListener(
    "click",
    async event => {
        const button =
            event.target.closest(
                ".reviewer-report-link"
            );

        if (!button) {
            return;
        }

        const reportId =
            button.dataset.reportId;

        await openReport(
            reportId
        );
    }
);
loginForm.addEventListener(
    "submit",
    async event => {
        event.preventDefault();

        loginError.textContent = "";

        const username = document.getElementById(
            "username"
        ).value;

        const password = document.getElementById(
            "password"
        ).value;

        try {
            await login(
                username,
                password,
            );

            await showDashboard();

            loginForm.reset();

        } catch (error) {
            loginError.textContent = (
                error.message
            );
        }
    }
);
function applyReportFilter(filter) {
    activeReportFilter = filter;

    if (filter === "urgent") {
        dashboardSectionSelect.value =
            "urgent-queue";

        showDashboardSection(
            "urgent-queue"
        );

        loadReviewQueue();

        return;
    }

    let reports = [
        ...cachedReports
    ];

    if (filter === "pending") {
        reports = cachedReports.filter(
            report =>
                report.review_status
                === "pending"
        );
    }

    if (filter === "under_review") {
        reports = cachedReports.filter(
            report =>
                report.review_status
                === "under_review"
        );
    }

    if (filter === "reviewed") {
        reports = cachedReports.filter(
            report =>
                report.review_status
                === "reviewed"
        );
    }

    if (filter === "confirmed") {
        reports = cachedReports.filter(
            report =>
                report.review_status
                === "confirmed"
        );
    }

    if (filter === "escalated") {
        reports = cachedReports.filter(
            report =>
                report.review_status
                === "escalated"
        );
    }

    dashboardSectionSelect.value =
        "recent-reports";

    showDashboardSection(
        "recent-reports"
    );

    renderRecentReportsTable(
        reports
    );
}
logoutButton.addEventListener(
    "click",
    logout,
);
periodFilter.addEventListener(
    "change",
    async () => {
        await Promise.all([
            loadMetrics(),
            loadReportTrend(),
            loadReviewTrend(),
        ]);
    }
);

document.getElementById(
    "close-report-button"
).addEventListener(
    "click",
    () => {
        selectedReportId = null;

        document.getElementById(
            "report-review-panel"
        ).classList.add("hidden");
    },
);


document.addEventListener(
    "click",
    async event => {
        const button =
            event.target.closest(
                ".report-link"
            );

        if (!button) {
            return;
        }

        const reportId =
            button.dataset.reportId;

        if (!reportId) {
            console.error(
                "Report button has no report ID."
            );

            return;
        }

        console.log(
            "REPORT CLICKED:",
            reportId
        );

        try {
            await openReport(
                reportId
            );
        } catch (error) {
            console.error(
                "Unable to open report:",
                error
            );
        }
    }
);
    function showDashboardSection(section) {
        const sections = {

            monitoring:
                document.getElementById(
                    "monitoring-section"
                ),

            "report-trend":
                document.getElementById(
                    "report-trend-section"
                ),

            "review-trend":
                document.getElementById(
                    "review-trend-section"
                ),

            "urgent-queue":
                document.getElementById(
                    "urgent-queue-section"
                ),

            "recent-reports":
                document.getElementById(
                    "recent-reports-section"
                ),

            reviewers:
                document.getElementById(
                    "reviewers-panel"
                ),

            audit:
                document.getElementById(
                    "audit-panel"
                ),
            "review-alerts":
                document.getElementById(
                    "review-alerts-section"
                ),
        };

        Object.values(sections).forEach(
            element => {
                if (element) {
                    element.classList.add(
                        "hidden"
                    );
                }
            }
        );

        const selected =
            sections[section];

        if (selected) {
            selected.classList.remove(
                "hidden"
            );
        }
    }
    function formatDateTime(value) {
        if (!value) {
            return "—";
        }

        const date = new Date(value);

        if (Number.isNaN(date.getTime())) {
            return "—";
        }

        const formatted = date.toLocaleString(
            "en-US",
            {
                month: "short",
                day: "numeric",
                year: "numeric",
                hour: "numeric",
                minute: "2-digit",
                hour12: true,
            }
        );

        return formatted.replace(", ", " · ");
    }
    async function loadMonitoringStatus() {
        const response = await apiFetch(
            "/monitoring/status"
        );

        if (!response.ok) {
            console.error(
                "Unable to load monitoring status:",
                response.status
            );

            return;
        }

        const data = await response.json();
        const worker = data.worker || {};

        const workerStatusElement =
        document.getElementById(
                "monitoring-worker-status"
            );

                const workerStatus = (
                    worker.status || "unknown"
                );

                workerStatusElement.textContent =
                    workerStatus.toUpperCase();

                workerStatusElement.className =
                    `worker-status worker-status-${workerStatus}`;
        document.getElementById(
            "monitoring-worker-heartbeat"
        ).textContent = (
            worker.last_heartbeat
                ? new Date(
                    worker.last_heartbeat
                ).toLocaleString()
                : "—"
        );

        document.getElementById(
            "monitoring-worker-started"
        ).textContent = (
            worker.started_at
                ? new Date(
                    worker.started_at
                ).toLocaleString()
                : "—"
        );
        document.getElementById(
            "monitoring-enabled"
        ).textContent = (
            data.monitoring_enabled
                ? "YES"
                : "NO"
        );

        document.getElementById(
            "monitoring-interval"
        ).textContent = (
            `${data.interval_minutes} minutes`
        );

        const container = document.getElementById(
            "collector-status-list"
        );

        const collectors = data.collectors || [];

        if (!collectors.length) {
            container.innerHTML = `
                <div class="empty-state">
                    No collectors configured.
                </div>
            `;

            return;
        }

        container.innerHTML = collectors
            .map(collector => `
                <div class="collector-card">
                    <div class="collector-identity">
                        <span class="collector-brand-icon" aria-hidden="true">
                            ${
                                collector.platform.toLowerCase() === "instagram"
                                ? `<svg viewBox="0 0 24 24" fill="none">
                                    <rect x="3" y="3" width="18" height="18" rx="5"
                                        stroke="currentColor" stroke-width="2"/>
                                    <circle cx="12" cy="12" r="4"
                                        stroke="currentColor" stroke-width="2"/>
                                    <circle cx="17.5" cy="6.5" r="1.2"
                                        fill="currentColor"/>
                                   </svg>`
                                : collector.platform.toLowerCase() === "facebook"
                                ? `<svg viewBox="0 0 24 24" fill="currentColor">
                                    <path d="M22 12a10 10 0 1 0-11.56 9.88v-6.99H7.9V12h2.54V9.8c0-2.5 1.49-3.89 3.77-3.89 1.09 0 2.23.2 2.23.2v2.46h-1.26c-1.24 0-1.63.77-1.63 1.56V12h2.78l-.44 2.89h-2.34v6.99A10 10 0 0 0 22 12z"/>
                                   </svg>`
                                : `<svg viewBox="0 0 24 24" fill="none"
                                    stroke="currentColor" stroke-width="2">
                                    <circle cx="12" cy="12" r="9"/>
                                    <path d="M3 12h18M12 3a15 15 0 0 1 0 18M12 3a15 15 0 0 0 0 18"/>
                                   </svg>`
                            }
                        </span>
                        <div class="collector-identity-text">
                            <strong>
                            ${escapeHtml(
                                collector.platform
                            )}
                        </strong>

                        <span>
                            ${escapeHtml(
                                collector.name
                                    .replaceAll("_", " ")
                            )}
                        </span>
                    </div>

                    <div class="collector-meta">
                        <span class="collector-mode">
                            ${escapeHtml(
                                collector.mode.toUpperCase()
                            )}
                        </span>

                        <span
                            class="
                                collector-status
                                collector-status-${escapeHtml(
                                    collector.status
                                )}
                            "
                        >
                            ${escapeHtml(
                                collector.status
                                    .replaceAll("_", " ")
                                    .toUpperCase()
                            )}
                        </span>
                    </div>
                </div>
            `)
            .join("");
    }
document.getElementById(
    "review-form"
).addEventListener(
    "submit",
    async event => {
        event.preventDefault();

        if (!selectedReportId) {
            return;
        }

        const message = document.getElementById(
            "review-message"
        );

        message.textContent = "";

        const newStatus = document.getElementById(
            "review-new-status"
        ).value;

        const decision = document.getElementById(
            "review-decision"
        ).value.trim();

        const notes = document.getElementById(
            "review-notes"
        ).value.trim();

        try {
            await submitReview(
                selectedReportId,
                newStatus,
                decision,
                notes,
            );

            message.textContent = (
                "Review submitted successfully."
            );

            await Promise.all([
                openReport(selectedReportId),
                loadReviewQueue(),
                loadMetrics(),
                loadReviewTrend(),
                loadAuditLog(),
            ]);

        } catch (error) {
            message.textContent = error.message;
        }
    },

);


dashboardSectionSelect.addEventListener(
    "change",
    async () => {
        const section =
            dashboardSectionSelect.value;

            if (section === "monitoring") {
                await Promise.all([
                    loadMonitoringRuns(),
                    loadMonitoringStatus(),
                ]);
            }

        if (section === "urgent-queue") {
            await loadReviewQueue();
        }

        if (section === "recent-reports") {
            await loadRecentReports();
        }

        if (section === "reviewers") {
            await loadReviewers();
        }

        if (section === "audit") {
            await loadAuditLog();
        }
        if (section === "review-alerts") {
            await loadReviewAlerts();
        }
        showDashboardSection(section);
    }
);
if (accessToken) {
    showDashboard();
}
document.addEventListener(
    "click",
    event => {
        const card = event.target.closest(
            ".metric-filter"
        );

        if (!card) {
            return;
        }

        const filter =
            card.dataset.reportFilter;

        applyReportFilter(filter);
    }
);

function getReviewerReportGroups() {
    const available = cachedReports.filter(
        report =>
            !report.assigned_reviewer_id
    );

    const assignedToMe = cachedReports.filter(
        report =>
            report.assigned_reviewer_id
            === currentUser?.id
    );

    return {
        available,
        assignedToMe,
    };
}

function renderReviewerReportGroups() {
    if (
        !currentUser
        || currentUser.role !== "reviewer"
    ) {
        return;
    }

    const available = cachedReports.filter(
        report =>
            !report.assigned_reviewer_id
    );

    const assignedToMe = cachedReports.filter(
        report =>
            report.assigned_reviewer_id
            === currentUser.id
    );

    renderReviewerReportTable(
        "reviewer-available-reports",
        available
    );

    renderReviewerReportTable(
        "reviewer-assigned-reports",
        assignedToMe
    );
}
function renderReviewerReportTable(
    containerId,
    reports,
) {
    const container =
        document.getElementById(
            containerId
        );

    if (!container) {
        return;
    }

    if (!reports.length) {
        container.innerHTML = `
            <div class="empty-state">
                No reports available.
            </div>
        `;

        return;
    }

    container.innerHTML = `
        <table>
            <thead>
                <tr>
                    <th>Report</th>
                    <th>Platform</th>
                    <th>Risk</th>
                    <th>Status</th>
                    <th>Created</th>
                </tr>
            </thead>

            <tbody>
                ${reports.map(report => `
                    <tr>
                        <td>
                            <button
                                type="button"
                                class="report-link reviewer-report-link"
                                data-report-id="${escapeHtml(
                                    report.report_id
                                )}"
                            >
                                ${escapeHtml(
                                    report.report_id
                                )}
                            </button>
                        </td>

                        <td>
                            ${escapeHtml(
                                report.platform || "—"
                            )}
                        </td>

                        <td>
                            ${escapeHtml(
                                report.risk_level || "—"
                            )}
                        </td>

                        <td>
                            ${escapeHtml(
                                (
                                    report.review_status
                                    || "unknown"
                                ).replaceAll(
                                    "_",
                                    " "
                                )
                            )}
                        </td>

                        <td>
                            ${escapeHtml(
                                formatDateTime(report.created_at)
                            )}
                        </td>
                    </tr>
                `).join("")}
            </tbody>
        </table>
    `;
}

async function loadAssignmentReviewers() {
    if (!currentUser) {
        return;
    }

    const select = document.getElementById(
        "assignment-reviewer-select"
    );

    select.innerHTML = `
        <option value="">
            Select reviewer
        </option>
    `;

    // Regular reviewers can only assign themselves.
    if (currentUser.role === "reviewer") {
        const option = document.createElement("option");

        option.value = currentUser.id;
        option.textContent = (
            `${currentUser.username} · Me`
        );

        select.appendChild(option);
        select.value = String(currentUser.id);

        return;
    }

    // Admins and senior reviewers can assign other reviewers.
    if (
        currentUser.role !== "admin"
        && currentUser.role !== "senior_reviewer"
    ) {
        return;
    }

    const response = await apiFetch(
        "/auth/reviewers"
    );

    if (!response.ok) {
        return;
    }

    const reviewers = await response.json();

    reviewers
        .filter(
            reviewer =>
                reviewer.is_active
                && (
                    reviewer.role === "reviewer"
                    || reviewer.role === "senior_reviewer"
                )
        )
        .forEach(reviewer => {
            const option = document.createElement("option");

            option.value = reviewer.id;

            option.textContent = (
                `${reviewer.username} · `
                + reviewer.role
            );

            select.appendChild(option);
        });
}
async function loadAssignmentInstitutions() {
    const select = document.getElementById(
        "assignment-institution-select"
    );

    if (!select) {
        return;
    }

    select.innerHTML = `
        <option value="">
            Select institution
        </option>
    `;

    if (
        !currentUser
        || !["admin", "senior_reviewer"].includes(
            currentUser.role
        )
    ) {
        return;
    }

    const response = await apiFetch(
        "/institution/recipients"
    );

    if (!response.ok) {
        throw new Error(
            "Unable to load institutions."
        );
    }

    const institutions = await response.json();

    institutions.forEach(institution => {
        const option = document.createElement("option");

        option.value = institution.id;
        option.textContent = institution.username;

        select.appendChild(option);
    });
}
async function assignReport(
    reportId,
    reviewerId,
) {
    const numericReportId =
        getNumericReportId(
            reportId
        );

    const response = await apiFetch(
        `/reports/${numericReportId}/assign`,
        {
            method: "PATCH",
            headers: {
                "Content-Type":
                    "application/json",
            },
            body: JSON.stringify({
                reviewer_id: Number(
                    reviewerId
                ),
            }),
        },
    );

    if (!response.ok) {
        const error =
            await response.json();

        throw new Error(
            typeof error.detail === "string"
                ? error.detail
                : "Unable to assign report."
        );
    }

    return response.json();
}

document.getElementById(
    "assign-reviewer-button"
).addEventListener(
    "click",
    async () => {
        const message =
            document.getElementById(
                "assignment-message"
            );

        const reviewerId =
            document.getElementById(
                "assignment-reviewer-select"
            ).value;

        message.textContent = "";

        if (!selectedReportId) {
            message.textContent =
                "No report selected.";

            return;
        }

        if (!reviewerId) {
            message.textContent =
                "Select a reviewer.";

            return;
        }

        try {
            await assignReport(
                selectedReportId,
                reviewerId
            );

            message.textContent =
                "Report assigned successfully.";

            await Promise.all([
                openReport(
                    selectedReportId
                ),
                loadRecentReports(),
                loadReviewQueue(),
            ]);

        } catch (error) {
            message.textContent =
                error.message;
        }
    }
);
document.getElementById(
    "assign-institution-button"
)?.addEventListener(
    "click",
    async () => {
        const button = document.getElementById(
            "assign-institution-button"
        );

        const message = document.getElementById(
            "institution-assignment-message"
        );

        const select = document.getElementById(
            "assignment-institution-select"
        );

        const institutionId = select.value;
        const reportId = selectedReportId;

        message.textContent = "";

        if (
            !currentUser
            || !["admin", "senior_reviewer"].includes(
                currentUser.role
            )
        ) {
            message.textContent =
                "Permission denied.";
            return;
        }

        if (!reportId) {
            message.textContent =
                "No report selected.";
            return;
        }

        if (!institutionId) {
            message.textContent =
                "Select an institution.";
            return;
        }

        button.disabled = true;

        try {
            await createReportAction(
                reportId,
                "institution_referral",
                null,
                null,
                null,
                null,
                null,
                Number(institutionId),
            );

            if (selectedReportId === reportId) {
                await openReport(reportId);

                if (selectedReportId === reportId) {
                    message.textContent =
                        "Report assigned to institution.";
                }
            }

        } catch (error) {
            if (selectedReportId === reportId) {
                message.textContent = error.message;
            }
        } finally {
            button.disabled = false;
        }
    }
);
async function createReportAction(
    reportId,
    actionType,
    notes,
    externalReference,
    platform,
    destination,
    externalResult,
    recipientReviewerId = null,
)  {
    const numericReportId =
        getNumericReportId(
            reportId
        );

    const response = await apiFetch(
        `/reports/${numericReportId}/actions`,
        {
            method: "POST",

            headers: {
                "Content-Type":
                    "application/json",
            },

            body: JSON.stringify({
                action_type:
                    actionType,

                notes:
                    notes || null,

                external_reference:
                    externalReference || null,

                platform:
                    platform || null,

                destination:
                    destination || null,

                external_result:
                    externalResult || null,

                recipient_reviewer_id:
                recipientReviewerId === null
                    ? null
                    : Number(recipientReviewerId),
            }),
        },
    );

    if (!response.ok) {
        const data =
            await response.json();

        const detail =
            data.detail;

        throw new Error(
            typeof detail === "string"
                ? detail
                : "Unable to create action."
        );
    }

    return response.json();
}
if (reportActionForm) {
    reportActionForm.addEventListener(
        "submit",
        async event => {
            event.preventDefault();

            if (!selectedReportId) {
                return;
            }

            const message =
                document.getElementById(
                    "report-action-message"
                );

            const actionType =
                document.getElementById(
                    "report-action-type"
                ).value;

            const notes =
                document.getElementById(
                    "report-action-notes"
                ).value.trim();

            const externalReference =
                document.getElementById(
                    "report-action-reference"
                ).value.trim();

            const platform =
                document.getElementById(
                    "report-action-platform"
                )?.value.trim() ?? "";

            const destination =
                document.getElementById(
                    "report-action-destination"
                )?.value.trim() ?? "";

            const externalResult =
                document.getElementById(
                    "report-action-result"
                )?.value.trim() ?? "";

            if (message) {
                message.textContent = "";
            }

            try {
                await createReportAction(
                    selectedReportId,
                    actionType,
                    notes,
                    externalReference,
                    platform,
                    destination,
                    externalResult,
                );

                closeReportActionModal();

                await openReport(
                    selectedReportId
                );

            } catch (error) {
                if (message) {
                    message.textContent =
                        error.message;
                }
            }
        }
    );
}

document.addEventListener(
    "click",
    event => {
        const button =
            event.target.closest(
                ".update-action-button"
            );

        if (!button) {
            return;
        }

        document.getElementById(
            "update-action-platform"
        ).value = (
            button.dataset.actionPlatform
            || ""
        );

        document.getElementById(
            "update-action-destination"
        ).value = (
            button.dataset.actionDestination
            || ""
        );

        document.getElementById(
            "update-action-result"
        ).value = (
            button.dataset.actionResult
            || ""
        );


        document.getElementById(
            "update-action-id"
        ).value = (
            button.dataset.actionId
        );

        const currentStatus =
        button.dataset.actionStatus
        || "pending";

        updateActionStatusOptions(
            currentStatus
        );

        document.getElementById(
            "update-action-notes"
        ).value = (
            button.dataset.actionNotes
            || ""
        );

        document.getElementById(
            "update-action-reference"
        ).value = (
            button.dataset.actionReference
            || ""
        );

        document.getElementById(
            "update-action-message"
        ).textContent = "";

        updateActionModal.classList.remove(
            "hidden"
        );
    }
);
if (closeUpdateActionModalButton) {
    closeUpdateActionModalButton.addEventListener(
        "click",
        closeUpdateActionModal
    );
}

if (updateActionBackdrop) {
    updateActionBackdrop.addEventListener(
        "click",
        closeUpdateActionModal
    );
}
    async function updateReportAction(
        reportId,
        actionId,
        status,
        notes,
        externalReference,
        platform,
        destination,
        externalResult,
    )
{
    const numericReportId =
        getNumericReportId(
            reportId
        );

    const response = await apiFetch(
        `/reports/${numericReportId}/actions/${actionId}`,
        {
            method: "PATCH",

            headers: {
                "Content-Type":
                    "application/json",
            },

            body: JSON.stringify({
                status,

                notes:
                    notes || null,

                external_reference:
                    externalReference || null,

                platform:
                    platform || null,

                destination:
                    destination || null,

                external_result:
                    externalResult || null,
            }),
        },
    );

    if (!response.ok) {
        const data =
            await response.json();

        throw new Error(
            typeof data.detail === "string"
                ? data.detail
                : "Unable to update action."
        );
    }

    return response.json();
}
if (updateActionForm) {
    updateActionForm.addEventListener(
        "submit",
        async event => {
            event.preventDefault();

            if (!selectedReportId) {
                return;
            }

            const actionId =
                document.getElementById(
                    "update-action-id"
                ).value;

            const status =
                document.getElementById(
                    "update-action-status"
                ).value;

            const notes =
                document.getElementById(
                    "update-action-notes"
                ).value.trim();

            const externalReference =
                document.getElementById(
                    "update-action-reference"
                ).value.trim();

            const message =
                document.getElementById(
                    "update-action-message"
                );
                const platform =
                document.getElementById(
                    "update-action-platform"
                ).value.trim();

            const destination =
                document.getElementById(
                    "update-action-destination"
                ).value.trim();

            const externalResult =
                document.getElementById(
                    "update-action-result"
                ).value.trim();

            message.textContent = "";


            try {
                await updateReportAction(
                    selectedReportId,
                    actionId,
                    status,
                    notes,
                    externalReference,
                    platform,
                    destination,
                    externalResult,
                );

                closeUpdateActionModal();

                await openReport(
                    selectedReportId
                );

            } catch (error) {
                message.textContent =
                    error.message;
            }
        }
    );
}
function getAllowedActionStatuses(
    currentStatus
) {
    const transitions = {
        pending: [
            "in_progress",
            "cancelled",
        ],

        in_progress: [
            "completed",
            "failed",
            "cancelled",
        ],

        completed: [],
        failed: [],
        cancelled: [],
    };

    return (
        transitions[currentStatus]
        || []
    );
}
function updateActionStatusOptions(
    currentStatus
) {
    const select =
        document.getElementById(
            "update-action-status"
        );

    if (!select) {
        return;
    }

    const allowedStatuses =
        getAllowedActionStatuses(
            currentStatus
        );

    select.innerHTML = "";

    if (!allowedStatuses.length) {
        const option =
            document.createElement(
                "option"
            );

        option.value = "";
        option.textContent =
            "No further action";

        select.appendChild(option);
        select.disabled = true;

        return;
    }

    select.disabled = false;

    const placeholder =
        document.createElement(
            "option"
        );

    placeholder.value = "";
    placeholder.textContent =
        "Select status";

    placeholder.disabled = true;
    placeholder.selected = true;

    select.appendChild(
        placeholder
    );

    allowedStatuses.forEach(
        status => {
            const option =
                document.createElement(
                    "option"
                );

            option.value =
                status;

            option.textContent =
                status
                    .replaceAll(
                        "_",
                        " "
                    )
                    .replace(
                        /\b\w/g,
                        letter =>
                            letter.toUpperCase()
                    );

            select.appendChild(
                option
            );
        }
    );
}

async function loadReviewAlerts() {
    const response = await apiFetch(
        "/reports/review-alerts"
    );

    if (!response.ok) {
        console.error(
            "Unable to load review alerts:",
            response.status
        );

        return;
    }

    const data = await response.json();

    const alerts =
        data.alerts || [];
        const criticalCount =
        alerts.filter(
            alert =>
                alert.severity === "critical"
        ).length;

    const highCount =
        alerts.filter(
            alert =>
                alert.severity === "high"
        ).length;

    const overdueCount =
        alerts.filter(
            alert =>
                alert.type === "review_overdue"
        ).length;

    const escalatedCount =
        alerts.filter(
            alert =>
                alert.type
                === "escalated_without_action"
        ).length;


    const criticalElement =
        document.getElementById(
            "alert-critical-count"
        );

    const highElement =
        document.getElementById(
            "alert-high-count"
        );

    const overdueElement =
        document.getElementById(
            "alert-overdue-count"
        );

    const escalatedElement =
        document.getElementById(
            "alert-escalated-count"
        );


    if (criticalElement) {
        criticalElement.textContent =
            criticalCount;
    }

    if (highElement) {
        highElement.textContent =
            highCount;
    }

    if (overdueElement) {
        overdueElement.textContent =
            overdueCount;
    }

    if (escalatedElement) {
        escalatedElement.textContent =
            escalatedCount;
    }

    const countElement =
        document.getElementById(
            "review-alerts-count"
        );

    if (countElement) {
        countElement.textContent =
            data.count ?? alerts.length;
    }

    const container =
        document.getElementById(
            "review-alerts-list"
        );

    if (!container) {
        return;
    }

    if (!alerts.length) {
        container.innerHTML = `
            <div class="empty-state">
                No review alerts.
            </div>
        `;

        return;
    }

    container.innerHTML = `
        <table>
            <thead>
                <tr>
                    <th>Severity</th>
                    <th>Report</th>
                    <th>Type</th>
                    <th>Message</th>
                </tr>
            </thead>

            <tbody>
                ${alerts.map(alert => `
                    <tr>
                        <td>
                            <span
                                class="
                                    status-badge
                                    alert-${escapeHtml(
                                        alert.severity
                                    )}
                                "
                            >
                                ${escapeHtml(
                                    (
                                        alert.severity
                                        || "unknown"
                                    ).toUpperCase()
                                )}
                            </span>
                        </td>

                        <td>
                            <button
                                type="button"
                                class="report-link"
                                data-report-id="${escapeHtml(
                                    alert.report_id
                                )}"
                            >
                                ${escapeHtml(
                                    alert.report_id
                                )}
                            </button>
                        </td>

                        <td>
                            ${escapeHtml(
                                (
                                    alert.type
                                    || "unknown"
                                )
                                .replaceAll(
                                    "_",
                                    " "
                                )
                                .replace(
                                    /\b\w/g,
                                    letter =>
                                        letter.toUpperCase()
                                )
                            )}
                        </td>

                        <td>
                            ${escapeHtml(
                                alert.message
                                || "—"
                            )}
                        </td>
                    </tr>
                `).join("")}
            </tbody>
        </table>
    `;
}
document.addEventListener(
    "click",
    event => {
        const card =
            event.target.closest(
                ".review-alert-card"
            );

        if (!card) {
            return;
        }

        dashboardSectionSelect.value =
            "review-alerts";

        dashboardSectionSelect.dispatchEvent(
            new Event(
                "change",
                {
                    bubbles: true,
                }
            )
        );
    }
);
function renderReportEvidence(
    evidenceData
) {
    const container =
        document.getElementById(
            "report-evidence-list"
        );

    const emptyState =
        document.getElementById(
            "report-evidence-empty"
        );

    if (!container || !emptyState) {
        return;
    }

    const evidenceItems = (
        evidenceData?.history || []
    );

    if (!evidenceItems.length) {
        container.innerHTML = "";

        container.classList.add(
            "hidden"
        );

        emptyState.classList.remove(
            "hidden"
        );

        return;
    }

    emptyState.classList.add(
        "hidden"
    );

    container.classList.remove(
        "hidden"
    );

    container.innerHTML = `
        <table>
            <thead>
                <tr>
                    <th>Type</th>
                    <th>Platform</th>
                    <th>Reference</th>
                    <th>Captured by</th>
                    <th>Captured</th>
                </tr>
            </thead>

            <tbody>
                ${evidenceItems.map(
                    evidence => `
                        <tr>
                            <td>
                                ${escapeHtml(
                                    (
                                        evidence.evidence_type
                                        || "unknown"
                                    )
                                    .replaceAll(
                                        "_",
                                        " "
                                    )
                                )}
                            </td>

                            <td>
                                ${escapeHtml(
                                    evidence.platform
                                    || "—"
                                )}
                            </td>

                            <td>
                                ${escapeHtml(
                                    evidence.external_reference
                                    || evidence.content_hash
                                    || "—"
                                )}
                            </td>

                            <td>
                                ${escapeHtml(
                                    evidence.captured_by_username
                                    || (
                                        `Reviewer #${
                                            evidence.captured_by_reviewer_id
                                            ?? "—"
                                        }`
                                    )
                                )}
                            </td>

                            <td>
                                ${escapeHtml(
                                    evidence.captured_at
                                    ? formatDateTime(
                                        evidence.captured_at
                                    )
                                    : "—"
                                )}
                            </td>
                        </tr>

                        ${
                            evidence.notes
                                ? `
                                    <tr
                                        class="evidence-notes-row"
                                    >
                                        <td colspan="5">
                                            <strong>
                                                Notes:
                                            </strong>

                                            ${escapeHtml(
                                                evidence.notes
                                            )}
                                        </td>
                                    </tr>
                                `
                                : ""
                        }
                    `
                ).join("")}
            </tbody>
        </table>
    `;
}

if (reportEvidenceForm) {
    reportEvidenceForm.addEventListener(
        "submit",
        async event => {
            event.preventDefault();

            if (!selectedReportId) {
                return;
            }

            const evidenceType =
                document.getElementById(
                    "report-evidence-type"
                ).value;

            const sourceUrl =
                document.getElementById(
                    "report-evidence-source-url"
                ).value.trim();

            const platform =
                document.getElementById(
                    "report-evidence-platform"
                ).value.trim();

            const externalReference =
                document.getElementById(
                    "report-evidence-reference"
                ).value.trim();

            const contentHash =
                document.getElementById(
                    "report-evidence-hash"
                ).value.trim();

            const notes =
                document.getElementById(
                    "report-evidence-notes"
                ).value.trim();

            const message =
                document.getElementById(
                    "report-evidence-message"
                );

            if (message) {
                message.textContent = "";
            }

            try {
                await createReportEvidence(
                    selectedReportId,
                    evidenceType,
                    sourceUrl,
                    platform,
                    externalReference,
                    contentHash,
                    notes,
                );

                closeReportEvidenceModal();

                await openReport(
                    selectedReportId
                );

            } catch (error) {
                if (message) {
                    message.textContent =
                        error.message;
                }
            }
        }
    );
}