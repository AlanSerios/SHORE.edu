import { useState } from 'react';
import { Camera, CameraOff, FlipHorizontal2, ScanLine } from 'lucide-react';
import { cn } from '../utils';

const PREVIEW_SETTINGS_KEY = 'shore_scanner_preview_flips';

function readPreviewSettings() {
  try {
    const value = JSON.parse(localStorage.getItem(PREVIEW_SETTINGS_KEY) || '{}');

    return { environment: value?.environment === true, user: value?.user === true };
  } catch { return {}; }
}

export default function AttendanceViewfinder({ active, ready, error, event, session, type, videoRef, canvasRef, onStart, onStop, facing, onFacingChange }) {
  const [previewFlips, setPreviewFlips] = useState(readPreviewSettings);
  const flipped = previewFlips[facing] === true;

  const flipPreview = () => {
    const next = { ...previewFlips, [facing]: !flipped };
    setPreviewFlips(next);

    try { localStorage.setItem(PREVIEW_SETTINGS_KEY, JSON.stringify(next)); }
    catch { /* The preview still works when browser storage is unavailable. */ }
  };

  return (
    <section aria-label="Attendance scanner" className="mx-auto max-w-3xl overflow-hidden rounded-2xl border border-border bg-white shadow-sm">
      <header className="flex flex-wrap items-center justify-between gap-4 border-b border-border px-4 py-4 sm:px-6">
        <h2 className="flex items-center gap-2 text-base font-bold text-fg"><ScanLine aria-hidden="true" className="h-5 w-5 text-primary" /> Viewfinder</h2>
        <div className="flex flex-wrap items-center gap-3">
          <p role="status" className={cn('text-xs font-medium', !active && !error && 'sr-only', active && ready ? 'text-green-700' : 'text-muted')}>
            {active ? (ready ? 'Scanning' : 'Starting Camera…') : error ? 'Camera Unavailable' : 'Camera Off'}
          </p>
          {active && <button type="button" aria-pressed={flipped} onClick={flipPreview} className={cn('inline-flex min-h-11 items-center gap-2 rounded-lg border px-3 text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:ring-offset-2', flipped ? 'border-primary bg-accentBlue text-primary' : 'border-border text-fg hover:bg-canvas')}>
            <FlipHorizontal2 aria-hidden="true" className="h-4 w-4" /> Flip Preview
          </button>}
        </div>
      </header>

      <div className="flex min-h-[300px] flex-col items-center justify-center gap-6 p-4 sm:p-6">
        <div role="group" aria-label="Camera selection" className="grid w-full grid-cols-2 gap-3 md:hidden [@media(pointer:coarse)]:grid">
          {[['environment', 'Back Camera'], ['user', 'Front Camera']].map(([value, label]) => (
            <button key={value} type="button" aria-pressed={facing === value} onClick={() => onFacingChange(value)} className={cn('min-h-11 rounded-lg border px-3 text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:ring-offset-2', facing === value ? 'border-primary bg-accentBlue text-primary' : 'border-border bg-white text-muted hover:text-fg')}>
              {label}
            </button>
          ))}
        </div>

        {error ? <div className="flex w-full flex-col items-center gap-6 py-2 text-center sm:py-4">
          <div className="flex max-w-sm flex-col items-center gap-3">
            <CameraOff aria-hidden="true" className="h-9 w-9 text-muted" />
            <p role="alert" className="text-sm leading-6 text-fg">{error}</p>
          </div>
          <div className="flex w-full flex-col items-stretch gap-3 sm:w-auto sm:items-center">
            <button type="button" onClick={onStart} className="min-h-12 rounded-xl bg-primary px-6 text-sm font-bold text-white transition-colors hover:bg-primaryHover focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:ring-offset-2">Try Again</button>
            <p className="text-xs leading-5 text-muted">You can also mark attendance in Checklist.</p>
          </div>
        </div> : !active ? <div className="flex flex-col items-center gap-4 text-center">
          <button type="button" onClick={onStart} className="inline-flex min-h-12 items-center gap-2.5 rounded-xl bg-primary px-5 text-sm font-bold text-white shadow-sm transition-colors hover:bg-primaryHover focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:ring-offset-2">
            <Camera aria-hidden="true" className="h-5 w-5" /> Start Scanner
          </button>
          <div>
            <p className="text-sm font-semibold text-fg">Ready to scan QR attendance</p>
            <p className="mt-1 text-xs text-muted">Camera permission is requested only after you start.</p>
          </div>
          <p className="text-xs font-medium text-muted">{event} · {session} · {type}</p>
        </div> : <div className="flex w-full flex-col items-center gap-6">
          <div aria-busy={!ready} className="relative aspect-[4/3] w-full overflow-hidden rounded-2xl bg-black">
            <video ref={videoRef} aria-label="Camera preview" autoPlay playsInline muted style={{ transform: flipped ? 'scaleX(-1)' : undefined }} className="block h-full w-full object-cover" />
            <canvas ref={canvasRef} className="hidden" />
            {!ready && <p className="absolute inset-0 grid place-items-center px-4 text-center text-sm text-white">Allow camera access to begin.</p>}
          </div>
          <div className="space-y-1 text-center">
            <p className="text-xs font-medium text-muted">{event} · {session} · {type}</p>
            <p className="text-sm font-bold text-fg">Position the QR code within the frame to scan automatically.</p>
          </div>
          <button type="button" onClick={onStop} className="min-h-11 rounded-xl bg-canvas px-5 text-sm font-bold text-fg transition-colors hover:bg-border focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:ring-offset-2">Stop Scanner</button>
        </div>}
      </div>
    </section>
  );
}
