async function request(path, options = {}) {
  const response = await fetch(path, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  if (!response.ok) {
    let detail = "Something went wrong. Please try again.";
    try {
      const body = await response.json();
      if (body.detail) detail = body.detail;
    } catch { /* keep default */ }
    const err = new Error(detail);
    err.status = response.status;
    throw err;
  }
  if (response.status === 204) return null;
  return response.json();
}

export function createRoom() {
  return request("/api/rooms", { method: "POST", body: "{}" });
}

export function joinRoom(roomRef, displayName, spokenLanguage) {
  return request(`/api/rooms/${encodeURIComponent(roomRef)}/join`, {
    method: "POST",
    body: JSON.stringify({ display_name: displayName, spoken_language: spokenLanguage }),
  });
}

export function rejoinRoom(roomRef, participantId, rejoinKey) {
  return request(`/api/rooms/${encodeURIComponent(roomRef)}/rejoin`, {
    method: "POST",
    body: JSON.stringify({ participant_id: participantId, rejoin_key: rejoinKey }),
  });
}

export function getHistory(roomRef, token) {
  return request(`/api/rooms/${encodeURIComponent(roomRef)}/history`, {
    headers: { Authorization: `Bearer ${token}` },
  });
}

export function closeRoom(roomRef, token) {
  return request(`/api/rooms/${encodeURIComponent(roomRef)}`, {
    method: "DELETE",
    headers: { Authorization: `Bearer ${token}` },
  });
}
