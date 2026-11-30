import React, { useState } from 'react';
import { CalendarDays, ChevronLeft, ChevronRight } from 'lucide-react';
import { motion, useReducedMotion } from 'framer-motion';
import { attendanceDay, attendanceDateLabel } from '../utils/attendanceDate';
import AttendancePickerPopover from './ui/attendance-picker-popover';
import { cn } from '../utils';

const isoDay = date => date.toISOString().slice(0, 10);

const shift = (day, amount) => { const date = new Date(`${day}T12:00:00Z`); date.setUTCDate(date.getUTCDate() + amount);

 return isoDay(date); };

export default function AttendanceDatePicker({ value, onChange, recordedDates, disabled }) {
  const today = attendanceDay();
  const [month, setMonth] = useState(value.slice(0, 7));
  const reduceMotion = useReducedMotion();
  const first = new Date(`${month}-01T12:00:00Z`);
  const firstCell = shift(isoDay(first), -first.getUTCDay());
  const daysInMonth = new Date(Date.UTC(first.getUTCFullYear(), first.getUTCMonth() + 1, 0)).getUTCDate();
  const cellCount = Math.ceil((first.getUTCDay() + daysInMonth) / 7) * 7;
  const dates = Array.from({ length: cellCount }, (_, i) => shift(firstCell, i));
  const changeMonth = amount => { const next = new Date(first); next.setUTCMonth(next.getUTCMonth() + amount); setMonth(isoDay(next).slice(0, 7)); };

  const button = 'flex min-h-11 min-w-11 items-center justify-center rounded-lg text-sm transition-colors hover:bg-canvas focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:opacity-40';
  const dateLabel = new Intl.DateTimeFormat('en-PH', { timeZone: 'Asia/Manila', month: 'short', day: 'numeric', year: 'numeric' }).format(new Date(`${value}T12:00:00+08:00`));

  return <div className="col-span-full border-t border-border pt-3">
    <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
      <span className="basis-full text-sm font-medium text-fg sm:basis-auto">Attendance Date</span>
      <div className="flex min-w-0 flex-1 items-center gap-1 sm:max-w-sm">
        <button type="button" aria-label="Previous attendance day" disabled={disabled} onClick={() => onChange(shift(value, -1))} className={button}><ChevronLeft aria-hidden="true" className="h-4 w-4" /></button>
        <AttendancePickerPopover label="Attendance date" disabled={disabled} onOpen={() => setMonth(value.slice(0, 7))} trigger={<><span className="truncate text-sm font-medium">{dateLabel}</span><CalendarDays aria-hidden="true" className="h-4 w-4 shrink-0 text-muted" /></>}>
          {close => <div className="space-y-2">
            <div className="flex items-center justify-between"><button type="button" aria-label="Previous month" onClick={() => changeMonth(-1)} className={button}><ChevronLeft aria-hidden="true" className="h-4 w-4" /></button><h3 className="text-sm font-semibold text-fg">{new Intl.DateTimeFormat('en-PH', { month: 'long', year: 'numeric', timeZone: 'UTC' }).format(first)}</h3><button type="button" aria-label="Next month" disabled={month >= today.slice(0, 7)} onClick={() => changeMonth(1)} className={button}><ChevronRight aria-hidden="true" className="h-4 w-4" /></button></div>
            <div className="grid grid-cols-7 text-center text-xs text-muted">{['Su', 'Mo', 'Tu', 'We', 'Th', 'Fr', 'Sa'].map(day => <span key={day} className="py-1">{day}</span>)}</div>
            <div className="grid grid-cols-7">{dates.map(day => <motion.button key={day} type="button" aria-label={`Choose ${day}`} aria-pressed={day === value} title={attendanceDateLabel(day)} data-picker-focus={day === value ? '' : undefined} disabled={day > today} whileTap={reduceMotion ? undefined : { scale: 0.94 }} onClick={() => { onChange(day); close(); }} className={cn(button, 'relative min-w-0 flex-col gap-0.5 tabular-nums', day === value ? 'bg-primary text-white hover:bg-primaryHover' : day.slice(0, 7) !== month ? 'text-muted' : 'text-fg', day === today && day !== value && 'font-bold text-primary')}><span>{Number(day.slice(-2))}</span>{recordedDates.includes(day) && <span aria-label="Has attendance" className={cn('h-1 w-1 rounded-full', day === value ? 'bg-white' : 'bg-primary')} />}</motion.button>)}</div>
            {recordedDates.length > 0 && <div className="space-y-1 border-t border-border pt-2"><p className="text-xs text-muted">Recent Attendance</p><div className="flex flex-wrap gap-1">{recordedDates.slice(0, 3).map(day => <button key={day} type="button" onClick={() => { onChange(day); close(); }} className={cn(button, 'px-2 text-xs', day === value ? 'bg-accentBlue text-primary' : 'text-fg')}>{attendanceDateLabel(day)}</button>)}</div></div>}
          </div>}
        </AttendancePickerPopover>
        <button type="button" aria-label="Next attendance day" disabled={disabled || value >= today} onClick={() => onChange(shift(value, 1))} className={button}><ChevronRight aria-hidden="true" className="h-4 w-4" /></button>
      </div>
      <button type="button" disabled={disabled || value === today} onClick={() => onChange(today)} className={cn(button, 'px-2 font-medium text-primary')}>Today</button>
    </div>
  </div>;
}
