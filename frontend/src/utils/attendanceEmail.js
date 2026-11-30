// Attendance writes use lowercase emails; older account records may not.
export const attendanceEmail = (email) => String(email || '').trim().toLowerCase();
