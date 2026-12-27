import { AlertCircle, CheckCircle2, Info, X } from 'lucide-react';

export default function ToastContainer({ toasts, onDismiss }) {
  if (!toasts.length) return null;
  return (
    <div
      className="fixed top-16 right-4 left-4 sm:left-auto sm:w-96 z-50 flex flex-col gap-2 pointer-events-none"
      role="status"
      aria-live="polite"
    >
      {toasts.map((toast) => {
        const isError = toast.type === 'error';
        const isWarning = toast.type === 'warning';
        const isSuccess = toast.type === 'success';
        const styles = isError
          ? 'border-red-500/40 bg-[#140707]/95 text-red-200'
          : isWarning
            ? 'border-amber-500/40 bg-[#141006]/95 text-amber-200'
            : isSuccess
              ? 'border-emerald-500/40 bg-[#06140d]/95 text-emerald-200'
              : 'border-cyan-500/40 bg-[#061214]/95 text-cyan-100';

        return (
          <div
            key={toast.id}
            className={`pointer-events-auto flex items-start gap-2.5 rounded-xl border px-3.5 py-3 shadow-xl backdrop-blur-md text-xs font-mono ${styles}`}
          >
            <span className="mt-0.5 shrink-0">
              {isError || isWarning ? (
                <AlertCircle size={15} />
              ) : isSuccess ? (
                <CheckCircle2 size={15} />
              ) : (
                <Info size={15} />
              )}
            </span>
            <p className="flex-1 leading-relaxed break-words">{toast.message}</p>
            <button
              type="button"
              onClick={() => onDismiss(toast.id)}
              aria-label="Dismiss notification"
              className="shrink-0 opacity-60 hover:opacity-100 transition-opacity"
            >
              <X size={14} />
            </button>
          </div>
        );
      })}
    </div>
  );
}
