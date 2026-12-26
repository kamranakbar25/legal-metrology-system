// auth.js — login form handler

(function () {
  // If already logged in, skip straight to the dashboard.
  if (API.getTokens().access) {
    window.location.href = "dashboard.html";
    return;
  }

  const form = document.getElementById("login-form");
  const errorBox = document.getElementById("login-error");
  const btn = document.getElementById("login-btn");

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    errorBox.style.display = "none";
    btn.disabled = true;
    btn.textContent = "Signing in…";

    const username = document.getElementById("username").value.trim();
    const password = document.getElementById("password").value;

    try {
      await API.login(username, password);
      window.location.href = "dashboard.html";
    } catch (err) {
      errorBox.textContent = (err.data && err.data.detail) || "Invalid username or password.";
      errorBox.style.display = "block";
      btn.disabled = false;
      btn.textContent = "Sign In";
    }
  });
})();
