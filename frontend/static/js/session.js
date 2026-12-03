const sessionId = new URLSearchParams(location.search).get('id');
const grid = document.querySelector('#image-grid');
const notice = document.querySelector('#notice');
const input = document.querySelector('#file-input');
let timer;
function toast(message) { notice.textContent = message; notice.classList.add('show'); clearTimeout(timer); timer = setTimeout(() => notice.classList.remove('show'), 3500); }
function safe(text) { return String(text).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])); }
function bytes(n) { return n < 1024 * 1024 ? `${(n / 1024).toFixed(1)} KB` : `${(n / 1048576).toFixed(2)} MB`; }
function render(data) {
  document.title = `${data.name} · Image Forensics Workbench`;
  document.querySelector('#title').textContent = data.name;
  document.querySelector('#crumb').textContent = data.name.toUpperCase();
  document.querySelector('#session-date').textContent = `Created ${new Date(data.created_at).toLocaleString()}. Original files and recorded metadata are kept in this session.`;
  document.querySelector('#image-caption').textContent = `${data.images.length} ${data.images.length === 1 ? 'image' : 'images'} cataloged`;
  if (!data.images.length) {
    grid.innerHTML = '<div class="empty"><div><div class="empty-icon">↥</div><h3>Add the images you want to catalog</h3><p>Supported formats: JPEG, PNG, WebP, TIFF, BMP. Limit 20 MB per image.</p><label class="button secondary upload-button">Choose images<input type="file" accept="image/jpeg,image/png,image/webp,image/tiff,image/bmp" multiple hidden onchange="document.querySelector(\'#file-input\').files=this.files;document.querySelector(\'#file-input\').dispatchEvent(new Event(\'change\'))"></label></div></div>';
    return;
  }
  grid.innerHTML = data.images.map(image => `<article class="image-card"><div class="image-preview"><img src="${safe(image.thumbnail_url)}" alt="Thumbnail of ${safe(image.original_name)}"></div><div class="image-info"><h3 title="${safe(image.original_name)}">${safe(image.original_name)}</h3><div class="meta"><span>${image.width} × ${image.height}</span><span>${safe(image.image_format)} · ${bytes(image.size_bytes)}</span></div><div class="meta"><span>Added</span><span>${new Date(image.uploaded_at).toLocaleDateString()}</span></div><div class="hash-label">SHA-256</div><div class="hash">${safe(image.sha256)}</div></div></article>`).join('');
}
async function load() {
  if (!sessionId) { grid.innerHTML = '<div class="error-card">No session ID was provided. Return to the workspace and open a session.</div>'; return; }
  try { const response = await fetch(`/api/sessions/${encodeURIComponent(sessionId)}`); if (!response.ok) throw new Error('Session not found'); render(await response.json()); }
  catch (error) { grid.innerHTML = `<div class="error-card">${safe(error.message)}. Return to the workspace and refresh.</div>`; }
}
input.addEventListener('change', async () => {
  const files = [...input.files]; if (!files.length) return;
  const body = new FormData(); files.forEach(file => body.append('files', file));
  grid.innerHTML = '<div class="empty"><div class="uploading">Validating, hashing, and creating thumbnails…</div></div>';
  try {
    const response = await fetch(`/api/sessions/${encodeURIComponent(sessionId)}/images`, {method:'POST', body});
    if (!response.ok) { const payload = await response.json(); throw new Error(payload.detail || 'Upload failed'); }
    const saved = await response.json(); toast(`${saved.length} image${saved.length === 1 ? '' : 's'} added`); await load();
  } catch (error) { toast(error.message); await load(); }
  finally { input.value = ''; }
});
load();
