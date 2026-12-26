/* ============================================================
   api.js — single source of truth for talking to the Django API.
   Every other JS file calls window.API.* rather than fetch()
   directly, so auth headers/error handling/base URL live in one
   place (per Section 25: "keep business logic out of frontend
   JavaScript" — this is deliberately just a thin transport layer,
   not business logic).
   ============================================================ */

(function () {
  const BASE_URL = window.API_BASE_URL || "http://127.0.0.1:8000/api";

  function getTokens() {
    return {
      access: localStorage.getItem("lm_access"),
      refresh: localStorage.getItem("lm_refresh"),
    };
  }

  function setTokens(access, refresh) {
    if (access) localStorage.setItem("lm_access", access);
    if (refresh) localStorage.setItem("lm_refresh", refresh);
  }

  function clearTokens() {
    localStorage.removeItem("lm_access");
    localStorage.removeItem("lm_refresh");
    localStorage.removeItem("lm_user");
  }

  function getCurrentUser() {
    const raw = localStorage.getItem("lm_user");
    return raw ? JSON.parse(raw) : null;
  }

  function setCurrentUser(user) {
    localStorage.setItem("lm_user", JSON.stringify(user));
  }

  function requireAuth() {
    const { access } = getTokens();
    if (!access) {
      window.location.href = "login.html";
    }
  }

  async function refreshAccessToken() {
    const { refresh } = getTokens();
    if (!refresh) return false;
    try {
      const resp = await fetch(`${BASE_URL}/auth/refresh/`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refresh }),
      });
      if (!resp.ok) return false;
      const data = await resp.json();
      setTokens(data.access, null);
      return true;
    } catch (e) {
      return false;
    }
  }

  /**
   * Core request helper. `body` may be a plain object (sent as JSON) or
   * a FormData instance (sent as multipart, for image uploads).
   */
  async function request(method, path, body, { isFormData = false, retry = true } = {}) {
    const { access } = getTokens();
    const headers = {};
    if (access) headers["Authorization"] = `Bearer ${access}`;
    if (!isFormData && body !== undefined) headers["Content-Type"] = "application/json";

    const resp = await fetch(`${BASE_URL}${path}`, {
      method,
      headers,
      body: body === undefined ? undefined : (isFormData ? body : JSON.stringify(body)),
    });

    if (resp.status === 401 && retry) {
      const refreshed = await refreshAccessToken();
      if (refreshed) return request(method, path, body, { isFormData, retry: false });
      clearTokens();
      window.location.href = "login.html";
      return Promise.reject(new Error("Session expired"));
    }

    let data = null;
    const text = await resp.text();
    try { data = text ? JSON.parse(text) : null; } catch (e) { data = text; }

    if (!resp.ok) {
      const err = new Error(`API error ${resp.status}`);
      err.status = resp.status;
      err.data = data;
      throw err;
    }
    return data;
  }

  const API = {
    BASE_URL,
    getTokens, setTokens, clearTokens, getCurrentUser, setCurrentUser, requireAuth,

    async login(username, password) {
      const data = await request("POST", "/auth/login/", { username, password }, { retry: false });
      setTokens(data.access, data.refresh);
      setCurrentUser(data.user);
      return data.user;
    },

    async logout() {
      const { refresh } = getTokens();
      try { await request("POST", "/auth/logout/", { refresh }); } catch (e) { /* ignore */ }
      clearTokens();
      window.location.href = "login.html";
    },

    // -- Inspections --
    listInspections: (params = "") => request("GET", `/inspections/${params}`),
    getInspection: (id) => request("GET", `/inspections/${id}/`),
    createInspection: (payload) => request("POST", "/inspections/", payload),

    // -- Products --
    listProducts: (params = "") => request("GET", `/products/${params}`),
    getProduct: (id) => request("GET", `/products/${id}/`),
    createProduct: (payload) => request("POST", "/products/", payload),
    uploadProductImage: (productId, formData) =>
      request("POST", `/products/${productId}/images/`, formData, { isFormData: true }),

    // -- Scanning --
    triggerScan: (productId) => request("POST", "/scan/", { product_id: productId }),
    getScanStatus: (scanId) => request("GET", `/scan/${scanId}/`),

    // -- Violations / Reviews --
    listViolations: (params = "") => request("GET", `/violations/${params}`),
    getViolation: (id) => request("GET", `/violations/${id}/`),
    submitReview: (payload) => request("POST", "/reviews/", payload),

    // -- Declarations --
    editDeclaration: (id, valueNormalized) =>
      request("PATCH", `/declarations/${id}/`, { value_normalized: valueNormalized }),

    // -- Dashboard --
    getDashboard: () => request("GET", "/dashboard/"),

    // -- Reports --
    generateReport: (inspectionId, format = "both") =>
      request("POST", "/reports/generate/", { inspection_id: inspectionId, format }),
    listReports: (params = "") => request("GET", `/reports/${params}`),
    
        async downloadReportFile(reportId, fmt, filename) {
      const { access } = getTokens();
      const resp = await fetch(`${BASE_URL}/reports/${reportId}/download/${fmt}/`, {
        headers: { Authorization: `Bearer ${access}` },
      });
      if (!resp.ok) throw new Error(`Download failed (${resp.status})`);
      const blob = await resp.blob();
      const blobUrl = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = blobUrl;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(blobUrl);
    },

    // -- Rules (admin) --
    listRules: (params = "") => request("GET", `/rules/${params}`),
    updateRule: (id, payload) => request("PATCH", `/rules/${id}/`, payload),

    // -- Users (admin) --
    listUsers: () => request("GET", "/users/"),
    createUser: (payload) => request("POST", "/users/", payload),
  };

  window.API = API;

  // -- shared small UI helpers used across pages --
  window.UI = {
    escapeHtml(str) {
      if (str === null || str === undefined) return "";
      return String(str).replace(/[&<>"']/g, (c) => ({
        "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
      }[c]));
    },
    badge(text, cssKey) {
      const key = (cssKey || text || "").toString().toLowerCase();
      return `<span class="badge badge-${key}">${this.escapeHtml(text)}</span>`;
    },
    formatDateTime(iso) {
      if (!iso) return "—";
      const d = new Date(iso);
      return d.toLocaleString("en-IN", { day: "2-digit", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });
    },
    renderSidebar(activePage) {
      const user = API.getCurrentUser();
      if (!user) return "";
      const links = [
        { href: "dashboard.html", label: "Dashboard", roles: ["ADMIN", "INSPECTOR", "REVIEWER"] },
        { href: "inspection.html", label: "New Inspection", roles: ["ADMIN", "INSPECTOR"] },
        { href: "history.html", label: "Inspection History", roles: ["ADMIN", "INSPECTOR", "REVIEWER"] },
        { href: "products.html", label: "Product Repository", roles: ["ADMIN", "INSPECTOR", "REVIEWER"] },
        { href: "reports.html", label: "Reports", roles: ["ADMIN", "INSPECTOR", "REVIEWER"] },
        { href: "users.html", label: "User Management", roles: ["ADMIN"] },
        { href: "rules.html", label: "Rule Management", roles: ["ADMIN"] },
      ];
      const navHtml = links
        .filter((l) => l.roles.includes(user.role))
        .map((l) => `<a href="${l.href}" class="${activePage === l.href ? "active" : ""}">${l.label}</a>`)
        .join("");
      return `
        <div class="sidebar">
          <div class="brand">Legal Metrology<br>Compliance System<small>AI-assisted enforcement support</small></div>
          <nav>${navHtml}</nav>
          <div class="user-box">
            ${this.escapeHtml(user.first_name || user.username)}
            <div class="role-badge">${this.escapeHtml(user.role)}</div>
            <br><button class="logout-btn" onclick="API.logout()">Log out</button>
          </div>
        </div>`;
    },
  };
})();
