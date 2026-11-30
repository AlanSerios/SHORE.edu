const dayFormatter = new Intl.DateTimeFormat('en-CA', {
  timeZone: 'Asia/Manila', year: 'numeric', month: '2-digit', day: '2-digit',
});

export function attendanceDay(...args) {
  const value = args.length ? args[0] : new Date();

  if (!value) return '';
  const date = new Date(value);

  return Number.isNaN(date.getTime()) ? '' : dayFormatter.format(date);
}

export function attendanceDateLabel(day) {
  return day ? new Intl.DateTimeFormat('en-PH', { timeZone: 'Asia/Manila', weekday: 'short', month: 'short', day: 'numeric', year: 'numeric' }).format(new Date(`${day}T12:00:00+08:00`)) : '';
}
