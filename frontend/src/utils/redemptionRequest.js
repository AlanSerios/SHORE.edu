// Keep the same operation ID when the response is lost, including after a reload.
const pending = new Map();

const storageKey = (email, itemId) => `shore_redemption:${email.toLowerCase()}:${itemId}`;

export function hasPendingRedemption(email, itemId) {
  const key = storageKey(email, itemId);

  try { return Boolean(pending.get(key) || localStorage.getItem(key)); } catch { return pending.has(key); }
}

export function redemptionRequest(email, itemId) {
  const key = storageKey(email, itemId);
  let id = pending.get(key);

  try { id ||= localStorage.getItem(key); } catch { /* Private browsing storage. */ }

  if (!id) id = crypto.randomUUID?.() || Array.from(crypto.getRandomValues(new Uint8Array(16)), (byte) => byte.toString(16).padStart(2, '0')).join('');
  pending.set(key, id);

  try { localStorage.setItem(key, id); } catch { /* Keep the in-memory retry ID. */ }

  return id;
}

export function clearRedemptionRequest(email, itemId) {
  const key = storageKey(email, itemId);
  pending.delete(key);

  try { localStorage.removeItem(key); } catch { /* Storage can be unavailable. */ }
}
