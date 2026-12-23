/* Shared helpers for every page (Python Flask + SQLite/MySQL backend) */
const API_BASE = (location.protocol === 'file:' || location.port === '5500') ? 'http://localhost:5000/api' : '/api';
const $ = s => document.querySelector(s);
const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const badge = s => '<span class="badge ' + s + '">' + s[0] + s.slice(1).toLowerCase() + '</span>';
const prioBadge = p => p === 'URGENT'
  ? '<span style="display:inline-block;padding:2px 8px;border-radius:999px;font-size:11px;font-weight:700;background:#FEE2E2;color:#B91C1C;border:1px solid #FCA5A5">URGENT</span>'
  : '<span style="display:inline-block;padding:2px 8px;border-radius:999px;font-size:11px;font-weight:600;background:#ECFDF5;color:#15803D">Normal</span>';
const param = n => new URLSearchParams(location.search).get(n);

let _msgTimer = null;
function msg(t, k, duration = 15000) {
  const m = $('#m');
  if (!m) return;
  if (_msgTimer) { clearTimeout(_msgTimer); _msgTimer = null; }
  if (!t) { m.className = 'msg'; m.innerHTML = ''; return; }
  m.className = 'msg ' + (k || 'err');
  m.innerHTML = '<span>' + esc(t) + '</span><button type="button" class="x" aria-label="Close">&times;</button>';
  m.querySelector('.x').onclick = () => msg('');
  if (duration > 0) {
    _msgTimer = setTimeout(() => msg(''), duration);
  }
}

const NAV = {
  STUDENT: [['user-dashboard.html', 'Dashboard'], ['create-letter.html', 'Create Letter'], ['my-letters.html', 'My Letters'], ['user-profile.html', 'Profile']],
  ADMIN: [['admin-dashboard.html', 'Dashboard'], ['view-letter.html', 'View Letters'], ['students.html', 'Students'], ['report.html', 'Reports'], ['admin-profile.html', 'Profile']]
};
const ACTIVE = {
  'user-letter-details.html': 'my-letters.html',
  'letter-details.html': 'view-letter.html',
  'edit-profile.html': 'user-profile.html',
  'admin-edit-profile.html': 'admin-profile.html'
};

const LMS = {
  user() { try { return JSON.parse(localStorage.getItem('lmsUser')); } catch (e) { return null; } },
  token() { return localStorage.getItem('lmsToken'); },
  setSession(t, u) { localStorage.setItem('lmsToken', t); localStorage.setItem('lmsUser', JSON.stringify(u)); },
  clear() { localStorage.removeItem('lmsToken'); localStorage.removeItem('lmsUser'); },
  logout() { this.api('/logout', { method: 'POST' }).catch(() => {}).finally(() => { this.clear(); location.href = 'index.html'; }); },

  flash(text, kind = 'ok', duration = 15000) {
    try { sessionStorage.setItem('lmsFlash', JSON.stringify({ text, kind, duration })); } catch (e) {}
  },

  showFlash() {
    try {
      const raw = sessionStorage.getItem('lmsFlash');
      if (!raw) return;
      sessionStorage.removeItem('lmsFlash');
      const { text, kind, duration } = JSON.parse(raw);
      if (!text) return;
      const host = $('main') || document.body;
      const bar = document.createElement('div');
      bar.className = 'flash-banner ' + (kind || 'ok');
      bar.innerHTML = '<span>' + esc(text) + '</span><button type="button" class="x" aria-label="Close">&times;</button>';
      bar.querySelector('.x').onclick = () => bar.remove();
      host.insertBefore(bar, host.firstChild);
      if ((duration || 15000) > 0) {
        setTimeout(() => { if (bar.parentNode) bar.remove(); }, duration || 15000);
      }
    } catch (e) {}
  },

  async api(path, opt = {}) {
    const h = {};
    if (opt.body !== undefined) h['Content-Type'] = 'application/json';
    if (this.token()) h.Authorization = 'Bearer ' + this.token();
    let r;
    try {
      r = await fetch(API_BASE + path, {
        method: opt.method || 'GET',
        headers: h,
        body: opt.body !== undefined ? JSON.stringify(opt.body) : undefined
      });
    } catch (e) {
      throw new Error('Cannot reach the Flask backend. Open the backend folder and run: python app.py');
    }
    const d = await r.json().catch(() => ({}));
    if (r.status === 401 && this.token()) { this.clear(); location.href = 'index.html'; }
    if (!r.ok) throw new Error(d.message || 'Request failed');
    return d;
  },

  guard(role) {
    const u = this.user();
    if (!u || u.role !== role || !this.token()) {
      location.href = role === 'ADMIN' ? 'admin-login.html' : 'user-login.html';
      return null;
    }
    const file = location.pathname.split('/').pop() || '';
    const active = ACTIVE[file] || file;
    $('#nav').innerHTML = '<nav><b>✉ LMS</b>' +
      NAV[role].map(([h, t]) => '<a href="' + h + '"' + (h === active ? ' class="on"' : '') + '>' + t + '</a>').join('') +
      '<span class="sp"></span>' +
      '<span id="liveClock" style="font-size:12.5px;font-weight:700;padding:5px 12px;border-radius:999px;background:#052E16;color:#ECFDF5;border:1.5px solid #16A34A;letter-spacing:0.2px;white-space:nowrap;box-shadow:0 1px 3px rgba(0,0,0,0.25)"></span>' +
      '<a href="#" id="notifBtn">🔔 <span id="notifCnt">0</span></a><a href="#" id="logout">Logout</a></nav>';
    $('#logout').onclick = e => { e.preventDefault(); LMS.logout(); };
    this.startClock();
    this.showFlash();
    this.loadNotifs();
    return u;
  },

  startClock() {
    const el = $('#liveClock');
    if (!el) return;
    const tick = () => {
      const now = new Date();
      const d = now.toLocaleDateString('en-GB', { weekday: 'short', day: '2-digit', month: 'short', year: 'numeric' });
      const t = now.toLocaleTimeString('en-US', { hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: true });
      el.textContent = '📅 ' + d + '  |  🕒 ' + t;
    };
    tick();
    if (this._clockTimer) clearInterval(this._clockTimer);
    this._clockTimer = setInterval(tick, 1000);
  },

  async loadNotifs() {
    try {
      const d = await this.api('/notifications');
      if ($('#notifCnt')) $('#notifCnt').textContent = d.count;
      if ($('#notifBtn')) {
        $('#notifBtn').onclick = e => {
          e.preventDefault();
          alert(d.items.length ? d.items.map(x => '• ' + x.text).join('\n') : 'No new notifications.');
        };
      }
    } catch (e) {}
  },

  bindPasswordForm() {
    const pf = $('#pwForm');
    if (!pf) return;
    pf.onsubmit = async e => {
      e.preventDefault();
      try {
        await this.api('/me/password', {
          method: 'PUT',
          body: { oldPassword: pf.oldPassword.value, newPassword: pf.newPassword.value }
        });
        pf.reset();
        msg('Password updated successfully!', 'ok', 10000);
      } catch (err) {
        msg(err.message);
      }
    };
  },

  loginPage() {
    const f = $('#loginForm');
    if (!f) return;
    f.onsubmit = async e => {
      e.preventDefault();
      try {
        const d = await this.api('/login', {
          method: 'POST',
          body: { email: f.email.value.trim(), password: f.password.value, role: f.dataset.role }
        });
        this.setSession(d.token, d.user);
        this.flash('Welcome back, ' + d.user.name + '!', 'ok', 10000);
        location.href = f.dataset.next;
      } catch (err) { msg(err.message); }
    };
  },

  registerPage() {
    const f = $('#registerForm');
    if (!f) return;
    f.onsubmit = async e => {
      e.preventDefault();
      const btn = f.querySelector('button');
      if (btn) btn.disabled = true;
      try {
        const body = Object.fromEntries(new FormData(f));
        const d = await this.api('/register', { method: 'POST', body });
        this.setSession(d.token, d.user);
        msg('Account created successfully! Redirecting to dashboard...', 'ok', 0);
        this.flash('Account created successfully! Welcome, ' + d.user.name + '!', 'ok', 15000);
        setTimeout(() => location.href = 'user-dashboard.html', 4000);
      } catch (err) {
        if (btn) btn.disabled = false;
        msg(err.message);
      }
    };
  },

  statCards(d) {
    const c = (icon, cls, title, val, note) =>
      '<div class="stat-card">' +
        '<div class="stat-top">' +
          '<span class="stat-label">' + title + '</span>' +
          '<span class="stat-ic ' + cls + '">' + icon + '</span>' +
        '</div>' +
        '<div class="stat-val">' + val + '</div>' +
        '<div class="stat-note">' + note + '</div>' +
      '</div>';
    return '<div class="stat-grid">' +
      c('✉️', 'ic-green', 'Total Letters', d.totalLetters, 'All assigned requests') +
      c('⏳', 'ic-amber', 'Pending Letters', d.pendingLetters, 'Requires review') +
      c('✅', 'ic-teal', 'Approved Letters', d.approvedLetters, 'Processed &amp; QR verified') +
      c('❌', 'ic-red', 'Rejected Letters', d.rejectedLetters, 'Returned with remark') +
      '</div>';
  },

  async dashboard(role) {
    const u = this.guard(role); if (!u) return;
    $('#welcome').textContent = 'Welcome ' + u.name;
    try { $('#stats').innerHTML = this.statCards(await this.api('/dashboard')); } catch (e) { msg(e.message); }
  },

  timelineHtml(l) {
    const done = l.status !== 'PENDING';
    const ok = l.status === 'APPROVED';
    const s1 = '#15803D';
    const s2 = done ? '#15803D' : '#D97706';
    const s3 = !done ? '#94A3B8' : (ok ? '#15803D' : '#DC2626');
    const step = (num, title, sub, color) =>
      '<div style="flex:1;text-align:center">' +
      '<div style="width:28px;height:28px;margin:0 auto;border-radius:50%;background:' + color + ';color:#fff;font-weight:700;line-height:28px;font-size:13px">' + num + '</div>' +
      '<div style="font-size:12px;font-weight:700;margin-top:5px;color:#052E16">' + title + '</div>' +
      '<div style="font-size:11px;color:#4D7C5F">' + esc(sub) + '</div></div>';
    return '<div style="display:flex;align-items:flex-start;gap:6px;padding:14px;margin-bottom:16px;background:#F0FDF4;border:1.5px solid #BBF7D0;border-radius:12px">' +
      step('✓', 'Submitted', (l.createdAt || '').slice(0, 16), s1) +
      '<div style="flex:0.4;height:3px;background:' + s2 + ';margin-top:13px;border-radius:2px"></div>' +
      step(done ? '✓' : '2', 'Admin Review', done ? 'Completed' : 'In Progress', s2) +
      '<div style="flex:0.4;height:3px;background:' + s3 + ';margin-top:13px;border-radius:2px"></div>' +
      step(done ? (ok ? '✓' : '✕') : '3', done ? (ok ? 'Approved' : 'Rejected') : 'Final Decision', done ? (l.updatedAt || '').slice(0, 16) : 'Awaiting', s3) +
      '</div>';
  },

  async letterDetail(role) {
    const u = this.guard(role); if (!u) return;
    const admin = role === 'ADMIN', id = param('id');
    const f = (k, v) => '<label>' + k + '</label><input readonly value="' + esc(v) + '">';
    const draw = l => {
      const qrBox = (l.status === 'APPROVED' && l.qrSvg)
        ? '<div style="margin-top:16px;padding:14px;border:1.5px solid var(--bd);border-radius:12px;text-align:center;background:#fff">' +
          l.qrSvg +
          '<div style="font-size:13px;margin-top:6px;color:#052E16"><b>Verification ID:</b> ' + esc(l.verifyCode) + '</div>' +
          '<div style="font-size:12px;color:#4D7C5F">Scan QR to verify authenticity</div></div>'
        : '';

      const attachLink = l.attachment
        ? '<p style="margin-top:12px"><a href="' + API_BASE + '/uploads/' + encodeURIComponent(l.attachment) + '" target="_blank">📎 View Attached Proof Document</a></p>'
        : '';

      const officialStamp = l.status === 'APPROVED'
        ? '<div style="display:flex;justify-content:space-between;align-items:center;margin-top:26px;padding-top:14px;border-top:1px dashed #94A3B8">' +
          '<div style="width:128px;height:128px;border:3px double #15803D;border-radius:50%;display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;color:#15803D;transform:rotate(-8deg);padding:6px">' +
          '<div style="font-size:9px;font-weight:700;letter-spacing:1px">OFFICIAL SEAL</div>' +
          '<div style="font-size:13px;font-weight:800;margin:3px 0">DIGITALLY<br>APPROVED</div>' +
          '<div style="font-size:9px;font-weight:600">' + esc(l.letterDate) + '</div></div>' +
          '<div style="text-align:center">' + (l.qrSvg || '') + '<div style="font-size:11px;margin-top:3px"><b>ID:</b> ' + esc(l.verifyCode) + '</div></div>' +
          '<div style="text-align:right"><div style="font-family:Georgia,serif;font-style:italic;font-size:18px;color:#15803D;font-weight:700">Verified &amp; Signed</div>' +
          '<div style="border-top:1.5px solid #052E16;margin-top:4px;padding-top:4px;font-size:12px;font-weight:700">Authorized Signatory (' + esc(l.receiver) + ')</div></div></div>'
        : '';

      $('#box').innerHTML =
        this.timelineHtml(l) +
        f('Student', l.studentName + ' (' + l.registerNumber + ')') +
        f('Department', l.department) +
        f('Letter Type', l.letterType + ' [' + (l.priority || 'NORMAL') + ']') +
        f('Receiver', l.receiver) +
        f('Subject', l.subject) +
        f('Date', l.letterDate) +
        f('Status', l.status[0] + l.status.slice(1).toLowerCase()) +
        (l.adminRemark ? f('Admin Remark', l.adminRemark) : '') +
        '<label>Reason</label><textarea readonly>' + esc(l.content) + '</textarea>' +
        attachLink +
        qrBox +
        (admin && l.status === 'PENDING'
          ? '<label>Remark (optional)</label><textarea id="rem"></textarea><div class="row"><button id="ok">Approve</button><button class="red" id="no">Reject</button></div>'
          : '') +
        '<div class="msg" id="m"></div><div class="row"><button onclick="window.print()">Print Letter</button><button onclick="location.href=\'' + (admin ? 'view-letter.html' : 'my-letters.html') + '\'">Back</button></div>';

      $('#paper').innerHTML =
        '<div style="text-align:center;border-bottom:2px solid #15803D;padding-bottom:8px;margin-bottom:14px">' +
        '<h2 style="margin:0;color:#052E16">OFFICIAL STUDENT LETTER</h2>' +
        '<div style="font-size:12px;color:#4D7C5F">Letter Management System • Priority: ' + esc(l.priority || 'NORMAL') + '</div></div>' +
        '<p>Date: ' + esc(l.letterDate) + '</p>' +
        '<p>To,<br>The ' + esc(l.receiver) + ',</p>' +
        '<p><b>Subject: ' + esc(l.subject) + '</b></p>' +
        '<p>Respected Sir/Madam,</p>' +
        '<p style="white-space:pre-wrap">' + esc(l.content) + '</p>' +
        '<p>Thanking you,</p>' +
        '<p>Yours faithfully,<br>' + esc(l.studentName) + '<br>Reg. No: ' + esc(l.registerNumber) + '<br>Department: ' + esc(l.department) + '</p>' +
        '<p><b>Status:</b> ' + l.status + (l.adminRemark ? ' — ' + esc(l.adminRemark) : '') + '</p>' +
        officialStamp;

      const set = async s => {
        if (!confirm((s === 'APPROVED' ? 'Approve' : 'Reject') + ' this letter?')) return;
        try {
          const n = await this.api('/letters/' + encodeURIComponent(id) + '/status', {
            method: 'PUT',
            body: { status: s, remark: $('#rem').value }
          });
          draw(n);
          msg('Letter ' + s.toLowerCase() + ' successfully!', 'ok', 15000);
        } catch (e) { msg(e.message); }
      };
      if ($('#ok')) { $('#ok').onclick = () => set('APPROVED'); $('#no').onclick = () => set('REJECTED'); }
    };
    try { draw(await this.api('/letters/' + encodeURIComponent(id))); }
    catch (e) { $('#box').innerHTML = '<div class="msg err" id="m"></div>'; msg(e.message); }
  },

  async profileView(role) {
    const u = this.guard(role); if (!u) return;
    const A = role === 'ADMIN';
    try {
      const p = await this.api('/me');
      const rows = A
        ? [['Admin ID', p.id], ['Name', p.name], ['Email', p.email], ['Department', p.department], ['Phone', p.phone], ['Role', 'Administrator']]
        : [['Register Number', p.registerNumber], ['Name', p.name], ['Email', p.email], ['Department', p.department], ['Year', p.year], ['Phone', p.phone], ['Role', 'Student']];
      $('#profile').innerHTML = rows.map(([k, v]) => '<tr><th style="width:38%;text-align:left">' + k + '</th><td style="text-align:left">' + esc(v || '-') + '</td></tr>').join('');
    } catch (e) { msg(e.message); }
  },

  async profileEdit(role) {
    const u = this.guard(role); if (!u) return;
    const f = $('#profileForm'), A = role === 'ADMIN';
    try {
      const p = await this.api('/me');
      f.fullName.value = p.name; f.email.value = p.email; f.phone.value = p.phone || ''; f.department.value = p.department || '';
      if (!A) { f.registerNumber.value = p.registerNumber || ''; f.year.value = p.year || 'I Year'; }
    } catch (e) { msg(e.message); }
    f.onsubmit = async e => {
      e.preventDefault();
      const body = { name: f.fullName.value, phone: f.phone.value, department: f.department.value };
      if (!A) { body.registerNumber = f.registerNumber.value; body.year = f.year.value; }
      try {
        const p = await this.api('/me', { method: 'PUT', body });
        localStorage.setItem('lmsUser', JSON.stringify(p));
        msg('Profile saved successfully!', 'ok', 15000);
      } catch (err) { msg(err.message); }
    };
  }
};