import { ShieldAlert, X } from 'lucide-react';

export default function ConfirmModal({ state, onCancel, onConfirm }) {
  if (!state) return null;
  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 backdrop-blur-sm p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="confirm-modal-title"
    >
      <div className="w-full max-w-md rounded-2xl border border-cyan-800/50 bg-[#101e2a] p-6 shadow-2xl">
        <div className="flex items-start justify-between gap-3 mb-4">
          <div className="flex items-center gap-2.5 text-cyan-300">
            <ShieldAlert size={18} className="shrink-0" />
            <h2 id="confirm-modal-title" className="text-xs font-bold tracking-[0.2em] uppercase">
              {state.title || 'Confirm Action'}
            </h2>
          </div>
          <button
            type="button"
            onClick={onCancel}
            aria-label="Close dialog"
            className="text-gray-500 hover:text-gray-200 transition-colors"
          >
            <X size={16} />
          </button>
        </div>
        <p className="text-xs font-mono text-gray-300 leading-relaxed mb-6 break-words whitespace-pre-line">
          {state.message}
        </p>
        <div className="flex items-center justify-end gap-3">
          <button
            type="button"
            onClick={onCancel}
            className="px-4 py-2 rounded-lg border border-gray-800 text-gray-400 hover:text-gray-200 hover:bg-gray-900 text-xs font-mono transition-colors"
          >
            {state.cancelLabel || 'Cancel'}
          </button>
          <button
            type="button"
            onClick={onConfirm}
            className={`px-4 py-2 rounded-lg text-xs font-mono border transition-colors ${
              state.destructive
                ? 'border-red-500/50 bg-red-950/40 text-red-300 hover:bg-red-900/50'
                : 'border-cyan-500/50 bg-cyan-950/40 text-cyan-300 hover:bg-cyan-900/50'
            }`}
          >
            {state.confirmLabel || 'Confirm'}
          </button>
        </div>
      </div>
    </div>
  );
}
