import React, { useMemo, useState } from 'react';
import { Search } from 'lucide-react';
import { attendanceDay } from '../utils/attendanceDate';
import AttendanceTimePicker from './AttendanceTimePicker';

const control = 'min-h-11 w-full rounded-lg border border-border bg-card px-3 text-sm text-fg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:opacity-50';

export default function AttendanceChecklist({ users, attendance, event, session, date, loading, loadError, onReload, onBusyChange }) {
  const [arrival, setArrival] = useState('');
  const [role, setRole] = useState('volunteer');
  const [query, setQuery] = useState('');
  const [selected, setSelected] = useState([]);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');
  const recorded = useMemo(() => new Set(attendance.filter(log => log.event === event && (log.session || 'Morning') === session && log.type === 'Time In' && attendanceDay(log.timestamp) === date).map(log => String(log.email || '').trim().toLowerCase())), [attendance, date, event, session]);
  const roster = useMemo(() => users.filter(user => user.email && (!role || user.role === role) && `${user.name} ${user.email}`.toLowerCase().includes(query.trim().toLowerCase())).sort((a, b) => (a.name || a.email).localeCompare(b.name || b.email)), [users, role, query]);
  const available = roster.filter(user => !recorded.has(user.email.trim().toLowerCase())).map(user => user.email.trim().toLowerCase());
  const pending = selected.filter(email => !recorded.has(email));
  const toggle = email => setSelected(current => current.includes(email) ? current.filter(item => item !== email) : [...current, email]);

  const save = async e => {
    e.preventDefault(); setError(''); setMessage('');

    if (!pending.length || !arrival || !date) return;
    setSaving(true); onBusyChange(true);

    try {
      const response = await fetch('/api/attendance/checklist', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ emails: pending, event, session, timestamp: `${date}T${arrival}:00+08:00` }) });
      const result = await response.json().catch(() => ({}));

      if (!response.ok) throw new Error(result.error || 'Attendance could not be saved. Try again.');
      setSelected([]);
      setMessage(`${result.savedCount} saved${result.alreadyRecordedCount ? `; ${result.alreadyRecordedCount} already recorded` : ''}.`);
      await onReload();
    } catch (err) { setError(err.message || 'Connection failed. Your selections are kept; try again.'); }
    finally { setSaving(false); onBusyChange(false); }
  };

  return <section id="attendance-panel-checklist" role="tabpanel" aria-label="Attendance checklist" className="overflow-hidden rounded-xl border border-border bg-card">
    <form onSubmit={save}>
      <div className="space-y-4 border-b border-border p-4 sm:p-6">
        <div><h2 className="text-lg font-semibold text-fg">Mark Attendance</h2><p className="mt-1 text-sm text-muted">{event} · {session}. Check only the people who attended.</p></div>
        <div className="grid gap-3 sm:grid-cols-2">
          <AttendanceTimePicker value={arrival} onChange={setArrival} disabled={saving} session={session} />
          <label className="space-y-1 text-sm font-medium text-fg">Show<select aria-label="Roster role" className={control} value={role} disabled={saving} onChange={e => setRole(e.target.value)}><option value="volunteer">Volunteers</option><option value="student">Students</option><option value="admin">Admins</option><option value="">All Accounts</option></select></label>
        </div>
        <p className="text-xs leading-5 text-muted">Use the actual arrival time for everyone selected. Record separate groups if they arrived at different times.</p>
        <div className="relative"><Search aria-hidden="true" className="absolute left-3 top-3 h-5 w-5 text-muted" /><input aria-label="Search attendance roster" className={`${control} pl-10`} value={query} onChange={e => setQuery(e.target.value)} placeholder="Search name or email" disabled={saving} /></div>
      </div>
      {loading ? <p role="status" className="p-6 text-sm text-muted">Loading roster…</p> : loadError ? <p className="p-6 text-sm text-muted">Refresh attendance before selecting people.</p> : <>
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border bg-canvas px-4 py-2 sm:px-6">
          <span className="text-sm text-muted">{roster.length} people · {pending.length} selected</span>
          <button type="button" disabled={saving || !available.length} className="min-h-11 rounded-lg px-2 text-sm font-medium text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:opacity-50" onClick={() => setSelected(current => available.every(email => current.includes(email)) ? current.filter(email => !available.includes(email)) : [...new Set([...current, ...available])])}>{available.length && available.every(email => selected.includes(email)) ? 'Clear Visible' : 'Select Visible'}</button>
        </div>
        <div className="hidden grid-cols-[minmax(0,1fr)_8rem_6rem] gap-4 border-b border-border px-6 py-3 text-sm font-medium text-muted sm:grid"><span>Name</span><span>Role</span><span className="text-right">Present</span></div>
        <div className="divide-y divide-border">
          {!roster.length && <p className="p-6 text-sm text-muted">{query ? 'No names match your search.' : 'No registered accounts in this group yet.'}</p>}
          {roster.map(user => {
            const email = user.email.trim().toLowerCase(); const saved = recorded.has(email);

            return <label key={email} className="grid min-h-16 cursor-pointer grid-cols-[minmax(0,1fr)_auto] items-center gap-3 px-4 py-3 hover:bg-canvas sm:grid-cols-[minmax(0,1fr)_8rem_6rem] sm:gap-4 sm:px-6">
              <span className="min-w-0"><span className="block break-words text-sm font-medium text-fg">{user.name || user.email}</span><span className="mt-1 block break-all text-xs text-muted">{saved ? 'Recorded' : user.email}</span></span>
              <span className="hidden text-sm capitalize text-muted sm:block">{user.role}</span>
              <span className="flex min-h-11 min-w-11 items-center justify-end gap-2"><input type="checkbox" aria-label={`Present: ${user.name || user.email}`} checked={saved || selected.includes(email)} disabled={saved || saving} onChange={() => toggle(email)} className="h-5 w-5 accent-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:ring-offset-2" /></span>
            </label>;
          })}
        </div>
      </>}
      <div className="space-y-3 border-t border-border p-4 sm:p-6">
        {error && <p role="alert" className="text-sm text-accentRedFg">{error}</p>}
        {message && <p role="status" className="text-sm text-fg">{message}</p>}
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between"><p className="text-xs leading-5 text-muted">Unchecking a selection does not delete saved attendance.</p><button type="submit" disabled={saving || loading || Boolean(loadError) || !pending.length || !arrival || !date} className="min-h-11 rounded-lg bg-primary px-4 text-sm font-semibold text-white hover:bg-primaryHover focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50">{saving ? 'Saving…' : `Save Selected${pending.length ? ` (${pending.length})` : ''}`}</button></div>
      </div>
    </form>
  </section>;
}
