import React, { useEffect, useId, useLayoutEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { AnimatePresence, motion, useReducedMotion } from 'framer-motion';

export default function AttendancePickerPopover({ label, trigger, children, disabled, onOpen }) {
  const [open, setOpen] = useState(false);
  const [position, setPosition] = useState({ left: 16, top: 16 });
  const triggerRef = useRef(null);
  const panelRef = useRef(null);
  const id = useId();
  const reduceMotion = useReducedMotion();

  const close = () => {
    setOpen(false);
    triggerRef.current?.focus();
  };

  useLayoutEffect(() => {
    if (!open) return undefined;

    const place = () => {
      const anchor = triggerRef.current?.getBoundingClientRect();
      const panel = panelRef.current;

      if (!anchor || !panel) return;
      const left = Math.max(12, Math.min(anchor.left, window.innerWidth - panel.offsetWidth - 12));
      const below = anchor.bottom + 8;
      const top = below + panel.offsetHeight <= window.innerHeight - 12 ? below : Math.max(12, anchor.top - panel.offsetHeight - 8);
      setPosition({ left, top });
    };

    place();
    const observer = new ResizeObserver(place);
    observer.observe(panelRef.current);
    panelRef.current?.querySelector('[data-picker-focus]')?.focus();
    window.addEventListener('resize', place);
    window.addEventListener('scroll', place, true);

    return () => {
      observer.disconnect();
      window.removeEventListener('resize', place);
      window.removeEventListener('scroll', place, true);
    };
  }, [open]);

  useEffect(() => {
    if (!open) return undefined;

    const outside = event => {
      if (!panelRef.current?.contains(event.target) && !triggerRef.current?.contains(event.target)) setOpen(false);
    };

    document.addEventListener('pointerdown', outside);
    document.addEventListener('focusin', outside);

    return () => {
      document.removeEventListener('pointerdown', outside);
      document.removeEventListener('focusin', outside);
    };
  }, [open]);

  return <>
    <button ref={triggerRef} type="button" aria-label={label} aria-haspopup="dialog" aria-expanded={open} aria-controls={open ? id : undefined} disabled={disabled}
      onClick={() => { if (!open) onOpen?.(); setOpen(!open); }}
      className="flex min-h-11 min-w-0 w-full items-center justify-between gap-3 rounded-lg border border-border bg-card px-3 text-left text-base text-fg transition-colors hover:border-borderHover focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:opacity-50">
      {trigger}
    </button>
    {createPortal(<AnimatePresence>{open && <motion.div ref={panelRef} id={id} role="dialog" aria-label={label} style={position}
      initial={reduceMotion ? false : { opacity: 0, y: 4, scale: 0.98 }} animate={{ opacity: 1, y: 0, scale: 1 }} exit={reduceMotion ? {} : { opacity: 0, y: 2, scale: 0.98 }}
      transition={{ duration: reduceMotion ? 0 : 0.16, ease: [0.16, 1, 0.3, 1] }}
      onKeyDown={event => { if (event.key === 'Escape') { event.stopPropagation(); close(); } }}
      className="fixed z-[100] max-h-[calc(100dvh-24px)] w-[344px] max-w-[calc(100vw-24px)] overflow-y-auto rounded-xl border border-border bg-card p-3 shadow-lg">
      {children(close)}
    </motion.div>}</AnimatePresence>, document.body)}
  </>;
}
