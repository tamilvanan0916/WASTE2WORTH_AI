/* WASTE2WORTH AI — Shared Enterprise Frontend Client, Auth, Shell & Components */

const W2W = (() => {
    const NAV_ITEMS = [
        { key: "dashboard", label: "Dashboard", href: "/pages/dashboard.html", icon: "bi-speedometer2" },
        { key: "marketplace", label: "Marketplace", href: "/pages/marketplace.html", icon: "bi-shop" },
        { key: "matching", label: "AI Matching & Costs", href: "/pages/matching_results.html", icon: "bi-cpu" },
        { key: "waste", label: "Waste Registration", href: "/pages/waste_registration.html", icon: "bi-recycle" },
        { key: "industry", label: "Industry & Needs", href: "/pages/industry_registration.html", icon: "bi-buildings" },
        { key: "impact", label: "Impact Analytics", href: "/pages/impact_dashboard.html", icon: "bi-tree" },
        { key: "profile", label: "Account Profile", href: "/pages/profile.html", icon: "bi-person-badge" },
    ];

    const CATEGORY_VISUALS = {
        "Coal & Combustion Ash": { icon: "bi-fire", bg: "linear-gradient(135deg, #F1F5F9, #E2E8F0)", color: "#334155", tag: "Thermal By-Product" },
        "Metallurgical Slag & Dross": { icon: "bi-layers-half", bg: "linear-gradient(135deg, #EEF2FF, #E0E7FF)", color: "#3730A3", tag: "Metallurgy" },
        "Biomass & Agro-Industrial Waste": { icon: "bi-flower1", bg: "linear-gradient(135deg, #ECFDF5, #D1FAE5)", color: "#065F46", tag: "Bio-Energy" },
        "Industrial Plastics & Polymers": { icon: "bi-box-seam", bg: "linear-gradient(135deg, #ECFEFF, #CFFAFE)", color: "#155E75", tag: "Polymer Grade" },
        "Scrap Metals & Foundry Sand": { icon: "bi-nut", bg: "linear-gradient(135deg, #FEF9EC, #FDE68A)", color: "#854D0E", tag: "Foundry & Metal" },
        "Construction & Mineral Waste": { icon: "bi-bricks", bg: "linear-gradient(135deg, #FFF7ED, #FFEDD5)", color: "#9A3412", tag: "Mineral Aggregate" },
        "Chemical & Process By-products": { icon: "bi-droplet-half", bg: "linear-gradient(135deg, #F0FDF4, #DCFCE7)", color: "#166534", tag: "Process Recovery" },
    };

    let _lastToast = { text: "", time: 0 };

    function escapeHtml(str) {
        if (str === null || str === undefined) return "";
        return String(str)
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;")
            .replace(/'/g, "&#39;");
    }

    function fmtNumber(val, decimals = 0) {
        const num = Number(val || 0);
        return num.toLocaleString("en-IN", {
            minimumFractionDigits: decimals,
            maximumFractionDigits: decimals,
        });
    }

    function fmtINR(val) {
        const num = Number(val || 0);
        const sign = num < 0 ? "-" : "";
        return sign + "₹" + Math.abs(num).toLocaleString("en-IN", {
            minimumFractionDigits: 0,
            maximumFractionDigits: 0,
        });
    }

    function fmtTons(val) {
        return `${fmtNumber(val, 1)} t`;
    }

    function fmtCO2(kg) {
        const num = Number(kg || 0);
        if (Math.abs(num) >= 1000) {
            return `${fmtNumber(num / 1000, 2)} t CO₂e`;
        }
        return `${fmtNumber(num, 1)} kg CO₂e`;
    }

    function roleLabel(role) {
        const map = {
            waste_generator: "Waste Generator",
            resource_seeker: "Resource Seeker",
            admin: "Administrator",
        };
        return map[role] || role || "Member";
    }

    function categoryVisual(category) {
        return CATEGORY_VISUALS[category] || {
            icon: "bi-recycle",
            bg: "linear-gradient(135deg, #ECFDF5, #E2E8F0)",
            color: "#123D32",
            tag: "Industrial Stream",
        };
    }

    function matchTierBadge(score) {
        const s = Number(score || 0);
        if (s >= 85) {
            return { label: "Excellent Match", cls: "badge-soft-green", ringCls: "tier-excellent" };
        }
        if (s >= 70) {
            return { label: "Good Match", cls: "badge-soft-gold", ringCls: "tier-good" };
        }
        return { label: "Moderate Match", cls: "badge-soft-slate", ringCls: "tier-moderate" };
    }

    function statusBadge(status) {
        const s = String(status || "").toLowerCase();
        const clsMap = {
            available: "badge-soft-green",
            completed: "badge-soft-green",
            verified_completed: "badge-soft-green",
            accepted: "badge-soft-blue",
            matched: "badge-soft-blue",
            in_transit: "badge-soft-gold",
            open: "badge-soft-green",
            pending: "badge-soft-amber",
            reserved: "badge-soft-amber",
            potential: "badge-soft-amber",
            allocated: "badge-soft-slate",
            fulfilled: "badge-soft-slate",
            exhausted: "badge-soft-slate",
            closed: "badge-soft-slate",
            rejected: "badge-soft-red",
            cancelled: "badge-soft-red",
        };
        const labelMap = {
            pending: "Requested",
            in_transit: "In Progress",
            verified_completed: "Verified Completed",
        };
        const cls = clsMap[s] || "badge-soft-slate";
        const label = labelMap[s] || s.replace(/_/g, " ");
        return `<span class="badge ${cls} text-capitalize">${escapeHtml(label)}</span>`;
    }

    function exchangeStepper(status) {
        const s = String(status || "").toLowerCase();
        if (s === "rejected" || s === "cancelled") {
            return `
                <div class="lifecycle-stepper">
                    <span class="lifecycle-step done"><i class="bi bi-check"></i>Requested</span>
                    <i class="bi bi-chevron-right text-muted"></i>
                    <span class="lifecycle-step failed text-capitalize"><i class="bi bi-x-circle"></i>${escapeHtml(s)}</span>
                </div>
            `;
        }
        const stages = [
            { key: "pending", label: "Requested" },
            { key: "accepted", label: "Accepted" },
            { key: "in_transit", label: "In Progress" },
            { key: "completed", label: "Completed" },
        ];
        const order = { pending: 0, accepted: 1, in_transit: 2, completed: 3 };
        const currentIdx = order[s] ?? 0;

        return `
            <div class="lifecycle-stepper">
                ${stages.map((st, idx) => {
                    let cls = "";
                    let icon = "bi-circle";
                    if (s === "completed" || idx < currentIdx) {
                        cls = "done";
                        icon = "bi-check-circle-fill";
                    } else if (idx === currentIdx) {
                        cls = "current";
                        icon = "bi-dot";
                    }
                    const arrow = idx < stages.length - 1 ? `<i class="bi bi-chevron-right text-muted"></i>` : "";
                    return `<span class="lifecycle-step ${cls}"><i class="bi ${icon}"></i>${st.label}</span>${arrow}`;
                }).join("")}
            </div>
        `;
    }

    function toast(message, type = "info") {
        const now = Date.now();
        if (_lastToast.text === message && now - _lastToast.time < 400) {
            return;
        }
        _lastToast = { text: message, time: now };

        let container = document.getElementById("w2w-toast-container");
        if (!container) {
            container = document.createElement("div");
            container.id = "w2w-toast-container";
            container.className = "w2w-toast-container";
            document.body.appendChild(container);
        }
        const icon = type === "error"
            ? "bi-exclamation-octagon-fill"
            : (type === "success" ? "bi-check-circle-fill" : "bi-info-circle-fill");
        const el = document.createElement("div");
        el.className = `w2w-toast ${type}`;
        el.innerHTML = `
            <div class="d-flex align-items-center gap-2">
                <i class="bi ${icon}"></i>
                <span>${escapeHtml(message)}</span>
            </div>
            <button type="button" class="btn-close btn-close-white btn-sm" aria-label="Close"></button>
        `;
        el.querySelector(".btn-close").addEventListener("click", () => el.remove());
        container.appendChild(el);
        setTimeout(() => el.remove(), 4200);
    }

    function confirmDialog(title, message, confirmText = "Confirm", btnClass = "btn-danger") {
        return new Promise((resolve) => {
            let modalEl = document.getElementById("w2wConfirmModal");
            if (!modalEl) {
                modalEl = document.createElement("div");
                modalEl.id = "w2wConfirmModal";
                modalEl.className = "modal fade";
                modalEl.tabIndex = -1;
                modalEl.innerHTML = `
                    <div class="modal-dialog modal-dialog-centered modal-sm">
                        <div class="modal-content border-0 shadow">
                            <div class="modal-header border-bottom-0 pb-1">
                                <h6 class="modal-title fw-bold" id="w2wConfirmTitle"></h6>
                                <button type="button" class="btn-close" data-bs-dismiss="modal"></button>
                            </div>
                            <div class="modal-body small text-muted pt-1" id="w2wConfirmMsg"></div>
                            <div class="modal-footer border-top-0 pt-1">
                                <button type="button" class="btn btn-sm btn-outline-secondary" data-bs-dismiss="modal">Cancel</button>
                                <button type="button" class="btn btn-sm" id="w2wConfirmAccept"></button>
                            </div>
                        </div>
                    </div>
                `;
                document.body.appendChild(modalEl);
            }
            document.getElementById("w2wConfirmTitle").textContent = title;
            document.getElementById("w2wConfirmMsg").textContent = message;
            const acceptBtn = document.getElementById("w2wConfirmAccept");
            acceptBtn.className = `btn btn-sm ${btnClass}`;
            acceptBtn.textContent = confirmText;

            const bsModal = bootstrap.Modal.getOrCreateInstance(modalEl);
            let decided = false;
            const onConfirm = () => {
                decided = true;
                bsModal.hide();
                resolve(true);
            };
            const onHidden = () => {
                acceptBtn.removeEventListener("click", onConfirm);
                modalEl.removeEventListener("hidden.bs.modal", onHidden);
                if (!decided) resolve(false);
            };
            acceptBtn.addEventListener("click", onConfirm);
            modalEl.addEventListener("hidden.bs.modal", onHidden);
            bsModal.show();
        });
    }

    async function apiFetch(url, options = {}) {
        const config = {
            credentials: "same-origin",
            headers: {
                "Content-Type": "application/json",
                ...(options.headers || {}),
            },
            ...options,
        };
        const res = await fetch(url, config);
        let data = {};
        try {
            data = await res.json();
        } catch {
            data = {};
        }
        if (!res.ok) {
            const msg = data.error || `Request failed (${res.status})`;
            const err = new Error(msg);
            err.status = res.status;
            err.data = data;
            throw err;
        }
        return data;
    }

    async function getCurrentUser() {
        try {
            const data = await apiFetch("/api/auth/me");
            return data.user;
        } catch {
            return null;
        }
    }

    async function requireAuth(redirectTo = "/index.html#auth") {
        const user = await getCurrentUser();
        if (!user) {
            window.location.href = redirectTo;
            return null;
        }
        return user;
    }

    async function logout() {
        try {
            await apiFetch("/api/auth/logout", { method: "POST" });
        } catch {
            // ignore
        }
        window.location.href = "/index.html";
    }

    function renderAppShell(activeKey, pageTitle, subtitle, user) {
        const sidebarHost = document.getElementById("app-sidebar-host");
        const topbarHost = document.getElementById("app-topbar-host");

        if (sidebarHost) {
            const linksHtml = NAV_ITEMS.map((item) => {
                const active = item.key === activeKey ? "active" : "";
                return `
                    <a class="sidebar-link ${active}" href="${item.href}">
                        <i class="bi ${item.icon}"></i>
                        <span>${escapeHtml(item.label)}</span>
                    </a>
                `;
            }).join("");

            sidebarHost.innerHTML = `
                <div class="sidebar-backdrop" id="sidebarBackdrop"></div>
                <aside class="app-sidebar" id="appSidebar">
                    <div class="sidebar-brand d-flex align-items-center justify-content-between">
                        <a href="/index.html" class="text-decoration-none text-white d-flex align-items-center gap-2">
                            <span class="brand-mark">W2W</span>
                            <div>
                                <div class="fw-bold brand-font" style="font-size:0.96rem; line-height:1.15;">WASTE2WORTH AI</div>
                                <div style="font-size:0.68rem; color:#A7F3D0; line-height:1.25;">AI-Powered Industrial Waste-to-Resource Exchange</div>
                            </div>
                        </a>
                        <button class="btn btn-sm text-white d-lg-none" id="closeSidebarBtn" aria-label="Close navigation">
                            <i class="bi bi-x-lg"></i>
                        </button>
                    </div>
                    <nav class="sidebar-nav">
                        <div class="sidebar-section-label">Workspace</div>
                        ${linksHtml}
                        <div class="sidebar-section-label mt-3">Platform</div>
                        <a class="sidebar-link" href="/index.html">
                            <i class="bi bi-house-door"></i>
                            <span>Landing Page</span>
                        </a>
                    </nav>
                    <div class="sidebar-footer">
                        <div class="d-flex align-items-center gap-2 mb-2">
                            <div class="rounded-circle d-inline-flex align-items-center justify-content-center fw-bold text-white flex-shrink-0"
                                 style="width:32px; height:32px; background:#10B981; font-size:0.78rem;">
                                ${escapeHtml((user.full_name || "U").slice(0, 2).toUpperCase())}
                            </div>
                            <div class="min-w-0">
                                <div class="fw-semibold text-white text-truncate">${escapeHtml(user.full_name)}</div>
                                <div class="text-truncate" style="color:#94A3B8; font-size:0.75rem;">${escapeHtml(roleLabel(user.role))}</div>
                            </div>
                        </div>
                        ${user.industry_name
                            ? `<div class="mb-2 small text-truncate" style="color:#A7F3D0;"><i class="bi bi-building me-1"></i>${escapeHtml(user.industry_name)}</div>`
                            : `<div class="mb-2 small text-warning"><i class="bi bi-exclamation-triangle me-1"></i>No industry linked</div>`
                        }
                        <button class="btn btn-sm btn-outline-light w-100" id="sidebarLogoutBtn">
                            <i class="bi bi-box-arrow-right me-1"></i>Sign Out
                        </button>
                    </div>
                </aside>
            `;

            const closeDrawer = () => {
                document.getElementById("appSidebar")?.classList.remove("open");
                document.getElementById("sidebarBackdrop")?.classList.remove("show");
            };
            document.getElementById("sidebarLogoutBtn")?.addEventListener("click", logout);
            document.getElementById("closeSidebarBtn")?.addEventListener("click", closeDrawer);
            document.getElementById("sidebarBackdrop")?.addEventListener("click", closeDrawer);
        }

        if (topbarHost) {
            const missingIndustryBanner = !user.industry_id
                ? `<div class="alert alert-warning py-2 px-3 mb-0 d-flex align-items-center justify-content-between flex-wrap gap-2">
                    <span class="small"><i class="bi bi-info-circle me-1"></i><strong>Complete Setup:</strong> Link your industrial facility to list waste, post material requirements, or request exchanges.</span>
                    <a href="/pages/industry_registration.html" class="btn btn-sm btn-w2w-dark">Register Industry</a>
                   </div>`
                : "";

            const quickActionHref = user.role === "waste_generator"
                ? "/pages/waste_registration.html"
                : "/pages/matching_results.html";
            const quickActionLabel = user.role === "waste_generator"
                ? `<i class="bi bi-plus-circle me-1"></i>Register Waste`
                : `<i class="bi bi-cpu me-1"></i>Run AI Matching`;

            topbarHost.innerHTML = `
                <div class="app-topbar">
                    <div class="d-flex align-items-center justify-content-between gap-3 flex-wrap">
                        <div class="d-flex align-items-center gap-2">
                            <button class="btn btn-outline-secondary btn-sm d-lg-none" id="openSidebarBtn" aria-label="Open menu">
                                <i class="bi bi-list"></i>
                            </button>
                            <div>
                                <div class="w2w-breadcrumb">
                                    <a href="/index.html">WASTE2WORTH AI</a>
                                    <i class="bi bi-chevron-right" style="font-size:0.65rem;"></i>
                                    <a href="/pages/dashboard.html">Platform</a>
                                    <i class="bi bi-chevron-right" style="font-size:0.65rem;"></i>
                                    <span class="fw-semibold text-dark">${escapeHtml(pageTitle)}</span>
                                </div>
                                <h1 class="h5 mb-0 fw-bold">${escapeHtml(pageTitle)}</h1>
                                <div class="text-muted small">${escapeHtml(subtitle)}</div>
                            </div>
                        </div>
                        <div class="d-flex align-items-center gap-2 flex-wrap">
                            <span class="badge badge-soft-green px-3 py-2">${escapeHtml(roleLabel(user.role))}</span>
                            <a href="/pages/marketplace.html" class="btn btn-sm btn-w2w-outline d-none d-md-inline-flex align-items-center">
                                <i class="bi bi-shop me-1"></i>Marketplace
                            </a>
                            <a href="${quickActionHref}" class="btn btn-sm btn-w2w-primary d-inline-flex align-items-center">
                                ${quickActionLabel}
                            </a>
                        </div>
                    </div>
                    ${missingIndustryBanner}
                </div>
            `;

            document.getElementById("openSidebarBtn")?.addEventListener("click", () => {
                document.getElementById("appSidebar")?.classList.add("open");
                document.getElementById("sidebarBackdrop")?.classList.add("show");
            });
        }
    }

    return {
        apiFetch,
        categoryVisual,
        confirmDialog,
        escapeHtml,
        exchangeStepper,
        fmtNumber,
        fmtINR,
        fmtTons,
        fmtCO2,
        matchTierBadge,
        roleLabel,
        statusBadge,
        toast,
        getCurrentUser,
        requireAuth,
        logout,
        renderAppShell,
    };
})();
