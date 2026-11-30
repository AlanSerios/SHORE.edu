import React, { useState } from 'react';
import { Clock3, Check } from 'lucide-react';
import { motion, useReducedMotion } from 'framer-motion';
import AttendancePickerPopover from './ui/attendance-picker-popover';
import { cn } from '../utils';

export default function AttendanceTimePicker({ value, onChange, disabled, session }) {
  const [hour, setHour] = useState('9');
  const [minute, setMinute] = useState('00');
  const [period, setPeriod] = useState('AM');
  const reduceMotion = useReducedMotion();
  const minuteValid = /^\d{1,2}$/.test(minute) && Number(minute) < 60;
  const label = value ? `${Number(value.slice(0, 2)) % 12 || 12}:${value.slice(3)} ${Number(value.slice(0, 2)) >= 12 ? 'PM' : 'AM'}` : 'Choose arrival time';

  const reset = () => {
    const hours = value ? Number(value.slice(0, 2)) : session === 'Afternoon' ? 13 : 9;
    setHour(String(hours % 12 || 12)); setMinute(value ? value.slice(3) : '00'); setPeriod(hours >= 12 ? 'PM' : 'AM');
  };

  const choice = 'min-h-11 rounded-lg text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary';

  return <div className="space-y-1"><span className="block text-sm font-medium text-fg">Time In</span>
    <AttendancePickerPopover label="Actual Time In" disabled={disabled} onOpen={reset}
      trigger={<><span className={cn('tabular-nums', !value && 'text-muted')}>{label}</span><Clock3 aria-hidden="true" className="h-4 w-4 shrink-0 text-muted" /></>}>
      {close => <div className="space-y-3">
        <div className="flex items-center justify-between border-b border-border pb-3"><h3 className="text-sm font-semibold text-fg">Arrival Time</h3><span className="text-lg font-semibold tabular-nums text-fg" aria-live="polite">{hour}:{minute.padStart(2, '0')} {period}</span></div>
        <div className="space-y-1"><p className="text-xs text-muted">Hour</p><div className="grid grid-cols-6 gap-1">{Array.from({ length: 12 }, (_, i) => String(i + 1)).map(item => <motion.button key={item} type="button" data-picker-focus={item === hour ? '' : undefined} aria-label={`Hour ${item}`} aria-pressed={item === hour} whileTap={reduceMotion ? undefined : { scale: 0.95 }} onClick={() => setHour(item)} className={cn(choice, item === hour ? 'bg-primary text-white' : 'text-fg hover:bg-canvas')}>{item}</motion.button>)}</div></div>
        <div className="flex items-end gap-3"><label className="min-w-0 flex-1 space-y-1 text-xs text-muted">Minute<input aria-label="Minute" inputMode="numeric" maxLength={2} value={minute} onChange={event => setMinute(event.target.value.replace(/\D/g, ''))} onBlur={() => minuteValid && setMinute(minute.padStart(2, '0'))} aria-invalid={!minuteValid} className="min-h-11 w-full rounded-lg border border-border bg-card px-3 text-base tabular-nums text-fg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary" /></label>
          <div aria-label="AM or PM" className="grid grid-cols-2 gap-1 rounded-lg bg-canvas p-1">{['AM', 'PM'].map(item => <button key={item} type="button" aria-pressed={period === item} onClick={() => setPeriod(item)} className={cn(choice, 'min-w-14 px-3', period === item ? 'bg-primary text-white' : 'text-muted')}>{item}</button>)}</div>
        </div>
        <div className="grid grid-cols-4 gap-1">{['00', '15', '30', '45'].map(item => <button key={item} type="button" aria-label={`Minute ${item}`} aria-pressed={minute === item} onClick={() => setMinute(item)} className={cn(choice, minute === item ? 'bg-accentBlue text-primary' : 'text-muted hover:bg-canvas')}>:{item}</button>)}</div>
        {!minuteValid && <p role="alert" className="text-xs text-accentRedFg">Enter a minute from 00 to 59.</p>}
        <button type="button" disabled={!minuteValid} onClick={() => { const hours = Number(hour) % 12 + (period === 'PM' ? 12 : 0); onChange(`${String(hours).padStart(2, '0')}:${minute.padStart(2, '0')}`); close(); }} className="flex min-h-11 w-full items-center justify-center gap-2 rounded-lg bg-primary text-sm font-semibold text-white hover:bg-primaryHover focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:ring-offset-2 disabled:opacity-50"><Check aria-hidden="true" className="h-4 w-4" />Set Time</button>
      </div>}
    </AttendancePickerPopover>
  </div>;
}
