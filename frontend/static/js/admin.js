const message = document.querySelector('#message');
const libraryMessage = document.querySelector('#library-message');
const libraryStatus = document.querySelector('#library-status');
const referenceImages = document.querySelector('#reference-images');
const referenceUploadForm = document.querySelector('#reference-upload-form');
const referenceUploadButton = document.querySelector('#reference-upload-button');
const addReferenceTrigger = document.querySelector('#add-reference-trigger');
const referenceSearch = document.querySelector('#reference-search');
const referenceCount = document.querySelector('#reference-count');
const cloudBanner = document.querySelector('#cloud-banner');
const cloudBannerTitle = document.querySelector('#cloud-banner-title');
const cloudBannerMessage = document.querySelector('#cloud-banner-message');
const cloudBannerState = document.querySelector('#cloud-banner-state');
const adminAccountForm = document.querySelector('#admin-account-form');
const adminAccountButton = document.querySelector('#create-admin-button');
const adminAccountMessage = document.querySelector('#admin-account-message');
let loadedReferences = [];
let cloudLibraryReady = false;

async function readApiResponse(response, fallbackMessage) {
  const body = await response.text();
  let data = {};
  if (body.trim()) {
    try {
      data = JSON.parse(body);
    } catch {
      if (!response.ok) {
        throw new Error(`Request failed (${response.status}): ${body.trim().slice(0, 200)}`);
      }
      throw new Error(`The server returned an invalid response (${response.status}).`);
    }
  }
  if (!response.ok) {
    throw new Error(data.detail || data.message || fallbackMessage);
  }
  if (!body.trim()) {
    throw new Error(`The server returned an empty response (${response.status}).`);
  }
  return data;
}

function formatBytes(value) {
  if (!Number.isFinite(value)) return 'Size unavailable';
  return value < 1024 * 1024
    ? `${(value / 1024).toFixed(1)} KB`
    : `${(value / (1024 * 1024)).toFixed(1)} MB`;
}

function showLibraryStatus(cloud) {
  cloudLibraryReady = Boolean(cloud?.ready);
  const ready = Boolean(cloud?.ready);
  libraryStatus.textContent = ready ? 'Cloud connected' : 'Setup required';
  libraryStatus.classList.toggle('ready', ready);
  libraryStatus.classList.toggle('needs-setup', !ready);
  referenceUploadButton.disabled = !cloudLibraryReady;
  addReferenceTrigger.disabled = !cloudLibraryReady;
  libraryMessage.textContent = cloud?.message || '';
  cloudBanner.classList.toggle('needs-setup', !ready);
  cloudBanner.classList.remove('error');
  cloudBannerTitle.textContent = ready ? 'Cloud library connected' : 'Cloud library setup required';
  cloudBannerMessage.textContent = cloud?.message || 'Official references are stored privately and used only for server-side verification.';
  cloudBannerState.textContent = ready ? 'Healthy' : 'Needs setup';
  document.querySelector('.cloud-icon').textContent = ready ? '✓' : '!';
}

function createReferenceCard(image) {
  const card = document.createElement('article');
  card.className = 'reference-image-card';
  card.dataset.search = `${image.original_name} ${image.uploaded_by} ${image.image_format}`.toLocaleLowerCase();

  const preview = document.createElement('img');
  preview.src = `/api/admin/reference-images/${encodeURIComponent(image.id)}/thumbnail`;
  preview.alt = `Preview of ${image.original_name}`;
  preview.loading = 'lazy';
  preview.addEventListener('error', () => { preview.hidden = true; });

  const content = document.createElement('div');
  const name = document.createElement('strong');
  name.textContent = image.original_name;
  const details = document.createElement('span');
  details.textContent = `${image.width} × ${image.height} · ${image.image_format} · ${formatBytes(image.size_bytes)}`;
  const metadata = document.createElement('span');
  metadata.textContent = `Added by ${image.uploaded_by} · ${new Date(image.created_at).toLocaleString()}`;
  content.append(name, details, metadata);

  const archiveButton = document.createElement('button');
  archiveButton.type = 'button';
  archiveButton.className = 'archive-reference-button';
  archiveButton.textContent = 'Archive';
  archiveButton.addEventListener('click', async () => {
    archiveButton.disabled = true;
    archiveButton.textContent = 'Archiving…';
    try {
      const response = await fetch(
        `/api/admin/reference-images/${encodeURIComponent(image.id)}/archive`,
        { method: 'POST' }
      );
      const result = await response.json();
      if (!response.ok) throw new Error(result.detail || 'Could not archive this official image.');
      await loadReferenceLibrary();
    } catch (error) {
      libraryMessage.textContent = error.message;
      archiveButton.disabled = false;
      archiveButton.textContent = 'Archive';
    }
  });
  card.append(preview, content, archiveButton);
  return card;
}

function filterReferenceImages() {
  const query = referenceSearch.value.trim().toLocaleLowerCase();
  let visible = 0;
  for (const card of referenceImages.querySelectorAll('.reference-image-card')) {
    const matches = !query || card.dataset.search.includes(query);
    card.hidden = !matches;
    if (matches) visible += 1;
  }
  referenceCount.textContent = query
    ? `${visible} of ${loadedReferences.length} references`
    : `${loadedReferences.length} active`;
  let empty = referenceImages.querySelector('.library-filter-empty');
  if (loadedReferences.length && visible === 0) {
    if (!empty) {
      empty = document.createElement('p');
      empty.className = 'library-empty library-filter-empty';
      empty.textContent = 'No references match your search.';
      referenceImages.append(empty);
    }
  } else {
    empty?.remove();
  }
}

async function loadReferenceLibrary() {
  referenceImages.replaceChildren();
  loadedReferences = [];
  referenceCount.textContent = 'Loading…';
  try {
    const response = await fetch('/api/admin/reference-library');
    const data = await response.json();
    if (!response.ok) throw new Error(data.detail || 'Could not load the official image library.');
    showLibraryStatus(data.cloud);
    if (!data.cloud.ready) {
      referenceCount.textContent = 'Unavailable';
      return;
    }
    loadedReferences = data.images;
    if (!data.images.length) {
      const empty = document.createElement('p');
      empty.className = 'library-empty';
      empty.textContent = 'No official images or document scans have been added yet.';
      referenceImages.append(empty);
      referenceCount.textContent = '0 active';
      return;
    }
    for (const image of data.images) referenceImages.append(createReferenceCard(image));
    filterReferenceImages();
  } catch (error) {
    showLibraryStatus({ ready: false, message: error.message });
    cloudBanner.classList.remove('needs-setup');
    cloudBanner.classList.add('error');
    cloudBannerTitle.textContent = 'Could not load the cloud library';
    cloudBannerState.textContent = 'Unavailable';
    referenceCount.textContent = 'Unavailable';
  }
}

async function loadOverview() {
  try {
    const response = await fetch('/api/admin/overview');
    const data = await response.json();
    if (!response.ok) throw new Error(data.detail || 'Could not load the admin overview.');
    const stats = document.querySelector('#stats');
    stats.replaceChildren();
    for (const [label, value, note, symbol, tone, key] of [
      ['Analysis sessions', data.stats.sessions, 'Across all modules', '▧', 'teal', 'sessions'],
      ['Images stored', data.stats.images, 'Submitted to workspaces', '⌑', 'blue', 'images'],
      ['Recorded activities', data.stats.audit_events, 'In the workspace audit trail', '≡', 'gold', 'activities']
    ]) {
      const card = document.createElement('article');
      card.className = 'stat';
      card.dataset.symbol = symbol;
      card.dataset.tone = tone;
      card.dataset.stat = key;
      const title = document.createElement('span');
      title.textContent = label;
      const number = document.createElement('strong');
      number.textContent = Number(value).toLocaleString();
      const description = document.createElement('small');
      description.textContent = note;
      card.append(title, number, description);
      stats.append(card);
    }
    const body = document.querySelector('#activity');
    body.replaceChildren();
    for (const event of data.activity) {
      const row = document.createElement('tr');
      const action = event.event_type.replaceAll('_', ' ').replace(/\b\w/g, (letter) => letter.toLocaleUpperCase());
      for (const value of [
        new Date(event.occurred_at).toLocaleString(), action,
        event.session_name, event.actor
      ]) {
        const cell = document.createElement('td');
        cell.textContent = value || '—';
        row.append(cell);
      }
      body.append(row);
    }
    if (!data.activity.length) {
      const row = document.createElement('tr');
      const cell = document.createElement('td');
      cell.colSpan = 4;
      cell.textContent = 'No activity recorded yet.';
      row.append(cell);
      body.append(row);
    }
  } catch (error) {
    message.textContent = error.message;
  }
}

addReferenceTrigger.addEventListener('click', () => {
  document.querySelector('#reference-image-files').click();
});
referenceSearch.addEventListener('input', filterReferenceImages);
for (const link of document.querySelectorAll('.admin-nav a')) {
  link.addEventListener('click', () => {
    document.querySelector('.admin-nav a.is-active')?.classList.remove('is-active');
    link.classList.add('is-active');
  });
}

referenceUploadForm.addEventListener('submit', async (event) => {
  event.preventDefault();
  if (!cloudLibraryReady) {
    libraryMessage.textContent = 'Complete the Supabase setup before uploading official images or document scans.';
    return;
  }
  const files = document.querySelector('#reference-image-files').files;
  if (!files.length) {
    libraryMessage.textContent = 'Choose one or more image files first.';
    return;
  }
  referenceUploadButton.disabled = true;
  referenceUploadButton.textContent = 'Uploading…';
  libraryMessage.textContent = '';
  const selectedFiles = Array.from(files);
  const initialReferenceIds = new Set(loadedReferences.map((image) => image.id));
  let confirmedUploads = 0;
  try {
    for (const [index, file] of selectedFiles.entries()) {
      referenceUploadButton.textContent = `Uploading ${index + 1}/${selectedFiles.length}…`;
      libraryMessage.textContent = `Uploading ${file.name} (${index + 1} of ${selectedFiles.length})…`;
      const formData = new FormData();
      formData.append('files', file);
      const response = await fetch('/api/admin/reference-images', {
        method: 'POST',
        body: formData
      });
      const data = await readApiResponse(response, 'Could not upload official records.');
      if (!Array.isArray(data.uploaded) || data.uploaded.length !== 1) {
        throw new Error('The server did not confirm this image upload.');
      }
      confirmedUploads += data.uploaded.length;
    }
    referenceUploadForm.reset();
    libraryMessage.textContent = `${confirmedUploads} official record${confirmedUploads === 1 ? '' : 's'} added to the private cloud library.`;
    await loadReferenceLibrary();
  } catch (error) {
    const uploadError = error.message;
    await loadReferenceLibrary();
    const newlyVisibleUploads = loadedReferences.filter(
      (image) => !initialReferenceIds.has(image.id)
    ).length;
    const visibleUploads = Math.max(confirmedUploads, newlyVisibleUploads);
    if (visibleUploads > 0) {
      libraryMessage.textContent =
        `Upload stopped: ${visibleUploads} new reference${visibleUploads === 1 ? '' : 's'} ` +
        `were confirmed or are now visible. Check the library before retrying to avoid duplicates. ` +
        `Last error: ${uploadError}`;
    } else {
      libraryMessage.textContent = uploadError;
    }
  } finally {
    referenceUploadButton.textContent = 'Upload to official library';
    referenceUploadButton.disabled = !cloudLibraryReady;
  }
});

adminAccountForm.addEventListener('submit', async (event) => {
  event.preventDefault();
  const username = document.querySelector('#new-admin-username').value.trim();
  const password = document.querySelector('#new-admin-password').value;
  const confirmation = document.querySelector('#confirm-admin-password').value;
  if (password !== confirmation) {
    adminAccountMessage.textContent = 'The passwords do not match.';
    adminAccountMessage.classList.remove('success');
    return;
  }
  adminAccountButton.disabled = true;
  adminAccountButton.textContent = 'Creating account…';
  adminAccountMessage.textContent = '';
  adminAccountMessage.classList.remove('success');
  try {
    const response = await fetch('/api/admin/accounts', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ username, password })
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.detail || 'Could not create the administrator account.');
    adminAccountForm.reset();
    adminAccountMessage.textContent = `Administrator account ${result.username} created.`;
    adminAccountMessage.classList.add('success');
  } catch (error) {
    adminAccountMessage.textContent = error.message;
  } finally {
    adminAccountButton.disabled = false;
    adminAccountButton.textContent = 'Create admin account';
  }
});

document.querySelector('#logout').addEventListener('click', async () => {
  await fetch('/api/auth/logout', { method: 'POST' });
  location.assign('/auth');
});

loadOverview();
loadReferenceLibrary();
