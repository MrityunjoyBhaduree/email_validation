function getCookie(name) {
  const match = document.cookie.match(new RegExp("(^|;\\s*)" + name + "=([^;]*)"));
  return match ? decodeURIComponent(match[2]) : null;
}

function csrfHeaders(extra) {
  return Object.assign({ "X-CSRFToken": getCookie("csrftoken") }, extra || {});
}

async function postJSON(url, body) {
  const response = await fetch(url, {
    method: "POST",
    credentials: "same-origin",
    headers: csrfHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify(body),
  });
  return { ok: response.ok, status: response.status, data: await response.json() };
}

async function postForm(url, formData) {
  const response = await fetch(url, {
    method: "POST",
    credentials: "same-origin",
    headers: csrfHeaders(),
    body: formData,
  });
  return { ok: response.ok, status: response.status, data: await response.json() };
}

async function getJSON(url) {
  const response = await fetch(url, { credentials: "same-origin" });
  return { ok: response.ok, status: response.status, data: await response.json() };
}
