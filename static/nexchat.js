/* NeXchat shared browser code: helpers, file types, theme and the upload engine.
   Used by the dashboard (/) and the chat (/chat). Exposes window.Nex. */
window.Nex = (() => {
  const API = window.location.origin;

  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const extOf = (name) => (name.match(/\.([a-z0-9]+)$/i)?.[1] || 'file').toLowerCase().slice(0, 4);
  const fmtSize = (b) => b < 1024 ? `${b} B` : b < 1048576 ? `${(b / 1024).toFixed(0)} KB` : `${(b / 1048576).toFixed(1)} MB`;
  const icon = (id, size = 14) => `<svg width="${size}" height="${size}"><use href="#${id}"/></svg>`;

  // One colour per type (CSS vars --t-*), in a fixed order checked for colour-blind separation.
  const TYPES = [
    { key: 'pdf', label: 'PDF', exts: ['pdf'] },
    { key: 'doc', label: 'Word', exts: ['docx', 'doc', 'odt', 'rtf'] },
    { key: 'slides', label: 'Slides', exts: ['pptx', 'ppt', 'key', 'odp'] },
    { key: 'text', label: 'Text & web', exts: ['txt', 'md', 'mark', 'html', 'htm', 'json', 'xml', 'yaml', 'yml', 'rst', 'log', 'tex'] },
    { key: 'sheet', label: 'Spreadsheets', exts: ['xlsx', 'xlsm', 'xls', 'csv', 'tsv', 'ods'] },
    { key: 'other', label: 'Other', exts: [] },
  ];
  const typeOf = (ext) => TYPES.find((t) => t.exts.includes(String(ext).toLowerCase().slice(0, 4))) || TYPES[TYPES.length - 1];
  const typeClass = (ext) => `t-${typeOf(ext).key}`;

  function toast(text, type = 'info') {
    let box = document.getElementById('toasts');
    if (!box) { box = document.createElement('div'); box.id = 'toasts'; box.className = 'toasts'; document.body.appendChild(box); }
    const el = document.createElement('div');
    el.className = `toast ${type}`;
    el.innerHTML = `<i></i><span>${esc(text)}</span>`;
    box.appendChild(el);
    setTimeout(() => { el.classList.add('out'); setTimeout(() => el.remove(), 300); }, 3600);
  }

  /* ---------------- Theme ---------------- */
  function initTheme(button, iconUse) {
    const set = (t) => {
      document.documentElement.dataset.theme = t;
      iconUse?.setAttribute('href', t === 'dark' ? '#i-sun' : '#i-moon');
      localStorage.setItem('nexchat.theme', t);
      window.dispatchEvent(new CustomEvent('nex:theme', { detail: t }));
    };
    button?.addEventListener('click', () => set(document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark'));
    set(localStorage.getItem('nexchat.theme') || (matchMedia('(prefers-color-scheme: light)').matches ? 'light' : 'dark'));
  }

  /* ---------------- Config ---------------- */
  let configPromise;
  const config = () => (configPromise ||= fetch(`${API}/config`).then((r) => (r.ok ? r.json() : null)).catch(() => null));

  /* ---------------- Uploads ----------------
     Storage mode: browser -> signed URL -> private Supabase bucket, then the API indexes it.
     Large files never pass through the API server (Cloud Run caps request bodies at 32 MB).
     Direct mode (fallback): multipart POST /upload. */
  const MAX_PARALLEL = 2;

  function createUploader({ tray, onDone = () => {} }) {
    const opts = { maxUploadMb: 50, storageUploads: false };
    config().then((c) => { if (c) { opts.maxUploadMb = c.max_upload_mb || opts.maxUploadMb; opts.storageUploads = !!c.storage_uploads; } });
    const uploads = [];
    let active = 0;

    function enqueue(fileList) {
      const files = [...fileList];
      if (!files.length) return;
      for (const file of files) {
        const u = { file, state: 'queued', el: null };
        u.el = uploadEl(u);
        tray.appendChild(u.el);
        if (!file.size) failUpload(u, 'This file is empty (folders can\'t be uploaded; select the files inside).');
        else if (file.size > opts.maxUploadMb * 1048576) failUpload(u, `Larger than the ${opts.maxUploadMb} MB limit.`);
        else uploads.push(u);
      }
      pump();
    }

    function uploadEl(u) {
      const el = document.createElement('div');
      el.className = 'up';
      const ext = extOf(u.file.name);
      el.innerHTML = `
        <span class="ftype ${typeClass(ext)}">${esc(ext)}</span>
        <div class="info"><div class="name" title="${esc(u.file.name)}">${esc(u.file.name)}</div>
          <div class="status"><span class="mini-spin"></span><span class="st">Queued · ${fmtSize(u.file.size)}</span></div></div>
        <button class="x" aria-label="Cancel upload" title="Cancel">${icon('i-x', 14)}</button>
        <div class="bar"></div>`;
      el.querySelector('.x').addEventListener('click', () => {
        if (u.state === 'uploading') { u.state = 'cancelled'; u.abort.abort(); }
        else { u.state = 'cancelled'; removeUploadEl(u); }
      });
      return el;
    }

    function setUpload(u, text, pct) {
      u.el.querySelector('.st').textContent = text;
      if (pct != null) u.el.querySelector('.bar').style.width = `${Math.min(100, pct)}%`;
    }

    function failUpload(u, message) {
      u.state = 'error';
      u.el.classList.add('error');
      u.el.querySelector('.mini-spin')?.remove();
      u.el.querySelector('.x').setAttribute('aria-label', 'Dismiss');
      setUpload(u, message);
    }

    function removeUploadEl(u) {
      u.el.classList.add('out');
      setTimeout(() => u.el.remove(), 300);
    }

    function pump() {
      while (active < MAX_PARALLEL) {
        const u = uploads.find((x) => x.state === 'queued');
        if (!u) break;
        start(u);
      }
    }

    async function start(u) {
      active++;
      u.state = 'uploading';
      u.abort = new AbortController();
      try {
        if (opts.storageUploads) {
          const path = await uploadToStorage(u);
          await streamEvents(u, fetch(`${API}/ingest`, {
            method: 'POST', headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ path, filename: u.file.name }), signal: u.abort.signal,
          }));
        } else {
          await uploadDirect(u);
        }
        if (u.state === 'uploading') failUpload(u, 'The server stopped before indexing finished. Please try again.');
      } catch (err) {
        if (u.state === 'cancelled' || err.name === 'AbortError') {
          u.state = 'cancelled'; removeUploadEl(u); toast(`Cancelled ${u.file.name}`, 'info');
        } else if (u.state !== 'error') {
          failUpload(u, err instanceof TypeError ? 'Couldn\'t reach the server. Check your connection and try again.' : err.message);
        }
      } finally {
        active--;
        uploads.splice(uploads.indexOf(u), 1);
        pump();
      }
    }

    const detailOf = async (res) => (await res.json().catch(() => ({}))).detail || `Server error ${res.status}`;

    async function uploadToStorage(u) {
      const res = await fetch(`${API}/uploads/sign`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ filename: u.file.name, size: u.file.size }), signal: u.abort.signal,
      });
      if (!res.ok) throw new Error(await detailOf(res));
      const { upload_url, path } = await res.json();
      await xhrSend(u, 'PUT', upload_url, u.file, { 'Content-Type': u.file.type || 'application/octet-stream' }, (xhr) => {
        let msg; try { msg = JSON.parse(xhr.responseText).message; } catch {}
        return xhr.status === 413 || /size|large/i.test(msg || '') ? 'File is larger than your storage plan allows.' : (msg || `Storage upload failed (${xhr.status})`);
      });
      return path;
    }

    function uploadDirect(u) {
      const form = new FormData();
      form.append('file', u.file);
      let seen = 0;
      return xhrSend(u, 'POST', `${API}/upload`, form, {}, (xhr) => {
        let msg; try { msg = JSON.parse(xhr.responseText).detail; } catch {}
        return msg || (xhr.status === 413 ? 'File is too large for the server.' : `Server error ${xhr.status}`);
      }, (xhr) => { seen = parseLines(u, xhr.responseText, seen); });
    }

    // XHR (not fetch) because only XHR reports upload progress
    function xhrSend(u, method, url, body, headers, errorOf, onChunk) {
      return new Promise((resolve, reject) => {
        const xhr = new XMLHttpRequest();
        u.abort.signal.addEventListener('abort', () => xhr.abort());
        xhr.open(method, url);
        Object.entries(headers).forEach(([k, v]) => xhr.setRequestHeader(k, v));
        xhr.upload.onprogress = (e) => {
          if (!e.lengthComputable) return;
          const p = e.loaded / e.total;
          setUpload(u, p < 1 ? `Uploading… ${Math.round(p * 100)}% of ${fmtSize(e.total)}` : 'Upload complete · preparing…', p * 30);
        };
        if (onChunk) xhr.onprogress = () => { if (xhr.status < 400) onChunk(xhr); };
        xhr.onload = () => {
          if (xhr.status >= 400) return reject(new Error(errorOf(xhr)));
          onChunk?.(xhr);
          resolve(xhr);
        };
        xhr.onerror = () => reject(new TypeError('network'));
        xhr.onabort = () => reject(new DOMException('aborted', 'AbortError'));
        xhr.send(body);
        setUpload(u, 'Uploading…', 2);
      });
    }

    // Parse complete NDJSON lines from `text` starting at `seen`; returns the new offset
    function parseLines(u, text, seen) {
      let nl;
      while ((nl = text.indexOf('\n', seen)) !== -1) {
        const line = text.slice(seen, nl); seen = nl + 1;
        if (line.trim()) { try { onEvent(u, JSON.parse(line)); } catch { /* ignore malformed line */ } }
      }
      return seen;
    }

    async function streamEvents(u, responsePromise) {
      const res = await responsePromise;
      if (!res.ok) throw new Error(await detailOf(res));
      const reader = res.body.getReader(), dec = new TextDecoder();
      let buf = '', seen = 0;
      for (;;) {
        const { value, done } = await reader.read();
        if (done) break;
        buf += dec.decode(value, { stream: true });
        seen = parseLines(u, buf, seen);
      }
    }

    function onEvent(u, ev) {
      switch (ev.stage) {
        case 'downloading': setUpload(u, 'Preparing document…', 31); break;
        case 'extracting': setUpload(u, 'Extracting text…', 32); break;
        case 'chunked': setUpload(u, `Split into ${ev.chunks} chunk${ev.chunks === 1 ? '' : 's'} · embedding…`, 38); break;
        case 'waiting': setUpload(u, `Embedding rate limit hit · retrying in ${ev.seconds}s…`); break;
        case 'embedding': setUpload(u, `Embedding & indexing ${ev.done}/${ev.total} chunks…`, 38 + 62 * ev.done / ev.total); break;
        case 'error': failUpload(u, ev.message || 'Indexing failed.'); break;
        case 'done': {
          const d = ev.document;
          u.state = 'done';
          u.el.classList.add('done');
          u.el.querySelector('.mini-spin')?.remove();
          u.el.querySelector('.x').setAttribute('aria-label', 'Dismiss');
          const where = d.locations ? ` · ${d.locations} ${d.location_kind}${d.locations === 1 ? '' : 's'}` : '';
          setUpload(u, `Indexed · ${d.chunks} chunk${d.chunks === 1 ? '' : 's'}${where} · ready for questions`, 100);
          setTimeout(() => removeUploadEl(u), 6000);
          onDone(d);
          break;
        }
      }
    }

    window.addEventListener('beforeunload', (e) => { if (active) { e.preventDefault(); e.returnValue = ''; } });
    return { enqueue, busy: () => active > 0 };
  }

  // Drag & drop anywhere on the page
  function bindWindowDrop(overlay, onFiles) {
    let depth = 0;
    const hasFiles = (e) => [...(e.dataTransfer?.types || [])].includes('Files');
    window.addEventListener('dragenter', (e) => { if (!hasFiles(e)) return; e.preventDefault(); depth++; overlay.classList.add('show'); });
    window.addEventListener('dragover', (e) => { if (!hasFiles(e)) return; e.preventDefault(); e.dataTransfer.dropEffect = 'copy'; });
    window.addEventListener('dragleave', (e) => { if (!hasFiles(e)) return; depth = Math.max(0, depth - 1); if (!depth) overlay.classList.remove('show'); });
    window.addEventListener('drop', (e) => {
      if (!hasFiles(e)) return;
      e.preventDefault(); depth = 0; overlay.classList.remove('show');
      onFiles(e.dataTransfer.files);
    });
  }

  return { API, esc, extOf, fmtSize, icon, TYPES, typeOf, typeClass, toast, initTheme, config, createUploader, bindWindowDrop };
})();
