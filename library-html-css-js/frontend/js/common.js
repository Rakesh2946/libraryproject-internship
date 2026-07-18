// common.js — navbar rendering, auth guarding, and small shared UI helpers.
// Include this AFTER api.js on every page.

/**
 * Renders the navbar into #navbar and returns the current user (or null).
 * Also wires up the logout button.
 */
async function initNavbar() {
  const navEl = document.getElementById("navbar");
  let user = null;

  try {
    const res = await api.me();
    user = res.user;
  } catch (e) {
    user = null;
  }

  if (!navEl) return user;

  if (user) {
    navEl.innerHTML = `
      <a class="brand" href="/index.html">📚 LibrarySys</a>
      <div class="nav-links">
        <a href="/index.html">Dashboard</a>
        <a href="/books.html">Books</a>
        <a href="/my-books.html">My Books</a>
        ${user.role === "admin" ? '<a href="/add-book.html">Add Book</a>' : ""}
        ${user.role === "admin" ? '<a href="/all-transactions.html">All Transactions</a>' : ""}
        ${user.role === "admin" ? '<a href="/students.html">Students</a>' : ""}
        <span class="user-info">Hi, ${escapeHtml(user.name)} (${user.role})</span>
        <button id="logoutBtn">Logout</button>
      </div>
    `;
    document.getElementById("logoutBtn").addEventListener("click", async () => {
      try {
        await api.logout();
      } catch (e) {
        /* ignore */
      }
      window.location.href = "/login.html";
    });
  } else {
    navEl.innerHTML = `
      <a class="brand" href="/login.html">📚 LibrarySys</a>
      <div class="nav-links">
        <a href="/login.html">Login</a>
        <a href="/register.html">Register</a>
      </div>
    `;
  }

  return user;
}

/**
 * Call at the top of any protected page. Redirects to /login.html if not
 * authenticated, or to /index.html if adminOnly=true and user isn't admin.
 * Returns the user object on success.
 */
async function requireAuth({ adminOnly = false } = {}) {
  const user = await initNavbar();
  if (!user) {
    window.location.href = "/login.html";
    return null;
  }
  if (adminOnly && user.role !== "admin") {
    window.location.href = "/index.html";
    return null;
  }
  return user;
}

/** Shows a dismissible alert inside #alertBox. type: success|danger|warning|info */
function showAlert(message, type = "info") {
  const box = document.getElementById("alertBox");
  if (!box) {
    alert(message);
    return;
  }
  const div = document.createElement("div");
  div.className = `alert alert-${type}`;
  div.innerHTML = `<span>${escapeHtml(message)}</span><button aria-label="dismiss">&times;</button>`;
  div.querySelector("button").addEventListener("click", () => div.remove());
  box.appendChild(div);
  setTimeout(() => div.remove(), 6000);
}

function escapeHtml(str) {
  const div = document.createElement("div");
  div.textContent = str ?? "";
  return div.innerHTML;
}

function formatDate(iso) {
  if (!iso) return "—";
  const d = new Date(iso);
  return d.toISOString().split("T")[0];
}
