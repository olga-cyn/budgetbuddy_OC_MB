const API_BASE_URL = "http://127.0.0.1:8000/api";

function getToken() {
    return localStorage.getItem("bb_token");
}

function setAuth(token, user) {
    localStorage.setItem("bb_token", token);
    localStorage.setItem("bb_user", JSON.stringify(user));
}

function logout() {
    localStorage.removeItem("bb_token");
    localStorage.removeItem("bb_user");
    window.location.href = "login.html";
}

async function apiRequest(endpoint, options = {}) {
    const headers = {
        "Content-Type": "application/json",
        ...(options.headers || {}),
    };

    const token = getToken();
    if (token) {
        headers["Authorization"] = `Bearer ${token}`;
    }

    const response = await fetch(`${API_BASE_URL}${endpoint}`, {
        ...options,
        headers,
    });

    if (response.status === 401 && !endpoint.startsWith("/auth/")) {
        logout();
        throw new Error("Sesja wygasła. Zaloguj się ponownie.");
    }

    const data = await response.json().catch(() => null);
    if (!response.ok) {
        const message = data?.detail || `Błąd serwera (${response.status})`;
        throw new Error(typeof message === "string" ? message : JSON.stringify(message));
    }

    return data;
}