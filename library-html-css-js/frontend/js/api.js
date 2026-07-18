// api.js — thin wrapper around fetch() for talking to the Flask REST API.
// Since the frontend is served BY Flask (same origin), session cookies
// work automatically — no need for tokens or CORS headers.

const API_BASE = "/api";

async function apiRequest(path, { method = "GET", body = null } = {}) {
  const options = {
    method,
    headers: { "Content-Type": "application/json" },
    credentials: "same-origin",
  };
  if (body !== null) options.body = JSON.stringify(body);

  const res = await fetch(API_BASE + path, options);
  let data = {};
  try {
    data = await res.json();
  } catch (e) {
    // no JSON body
  }

  if (!res.ok) {
    const message = data.error || `Request failed (${res.status})`;
    throw new Error(message);
  }
  return data;
}

const api = {
  // Auth
  me: () => apiRequest("/me"),
  register: (payload) => apiRequest("/register", { method: "POST", body: payload }),
  login: (payload) => apiRequest("/login", { method: "POST", body: payload }),
  logout: () => apiRequest("/logout", { method: "POST" }),

  // Dashboard
  dashboard: () => apiRequest("/dashboard"),

  // Books
  getBooks: (query = "") => apiRequest("/books" + (query ? `?q=${encodeURIComponent(query)}` : "")),
  getBook: (id) => apiRequest(`/books/${id}`),
  addBook: (payload) => apiRequest("/books", { method: "POST", body: payload }),
  editBook: (id, payload) => apiRequest(`/books/${id}`, { method: "PUT", body: payload }),
  deleteBook: (id) => apiRequest(`/books/${id}`, { method: "DELETE" }),

  // Issue / Return
  issueBook: (bookId) => apiRequest(`/issue/${bookId}`, { method: "POST" }),
  returnBook: (txnId) => apiRequest(`/return/${txnId}`, { method: "POST" }),
  myBooks: () => apiRequest("/my-books"),
  allTransactions: () => apiRequest("/all-transactions"),
  // Students
  getStudents: () => apiRequest("/students"),
  getStudent: (id) => apiRequest(`/students/${id}`),
};
