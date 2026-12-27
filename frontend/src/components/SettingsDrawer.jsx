import { useEffect, useState } from 'react';
import { Loader2, LogOut, MonitorSmartphone, Shield, Trash2, User, Volume2, X } from 'lucide-react';
import { authApi } from '../services/api.js';
import { speakText } from '../services/voice.js';

const DEFAULT_LANGS = [
  { code: 'en-US', label: 'English (US)' },
  { code: 'en-GB', label: 'English (UK)' },
  { code: 'en-IN', label: 'English (India)' },
  { code: 'hi-IN', label: 'Hindi (India)' },
  { code: 'es-ES', label: 'Spanish' },
  { code: 'fr-FR', label: 'French' },
  { code: 'de-DE', label: 'German' },
  { code: 'ja-JP', label: 'Japanese' },
];

export default function SettingsDrawer({
  onClose,
  user,
  onUserUpdated,
  preferences,
  onSavePreferences,
  voices,
  voiceLanguages,
  onLogout,
  onDeleteAccount,
  launchPermission,
  localAppsAvailable,
  onChangeLaunchPermission,
  onNotify,
}) {
  const [draft, setDraft] = useState(preferences);
  const [displayName, setDisplayName] = useState(user?.display_name || '');
  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [sessions, setSessions] = useState([]);
  const [loadingSessions, setLoadingSessions] = useState(true);
  const [savingPrefs, setSavingPrefs] = useState(false);
  const [savingProfile, setSavingProfile] = useState(false);
  const [savingPassword, setSavingPassword] = useState(false);
  const [deletingAccount, setDeletingAccount] = useState(false);
  const [deletePassword, setDeletePassword] = useState('');

  useEffect(() => {
    let cancelled = false;
    authApi.listSessions()
      .then((list) => {
        if (!cancelled) setSessions(Array.isArray(list) ? list : []);
      })
      .catch((err) => onNotify(err.message || 'Could not load active devices.', 'error'))
      .finally(() => {
        if (!cancelled) setLoadingSessions(false);
      });
    return () => { cancelled = true; };
  }, [onNotify]);

  const languages = voiceLanguages?.length ? voiceLanguages : DEFAULT_LANGS;

  const handleSavePrefs = async () => {
    setSavingPrefs(true);
    try {
      await onSavePreferences(draft);
      onNotify('Preferences saved to your account.', 'success');
    } catch (err) {
      onNotify(err.message || 'Could not save preferences.', 'error');
    } finally {
      setSavingPrefs(false);
    }
  };

  const handleSaveProfile = async () => {
    if (!displayName.trim()) {
      onNotify('Display name cannot be empty.', 'error');
      return;
    }
    setSavingProfile(true);
    try {
      const updated = await authApi.updateProfile(displayName.trim());
      onUserUpdated(updated);
      onNotify('Profile updated.', 'success');
    } catch (err) {
      onNotify(err.message || 'Could not update profile.', 'error');
    } finally {
      setSavingProfile(false);
    }
  };

  const handleChangePassword = async (e) => {
    e.preventDefault();
    if (!currentPassword || newPassword.length < 8) {
      onNotify('Enter your current password and a new password (min 8 chars with letter & number).', 'error');
      return;
    }
    setSavingPassword(true);
    try {
      const result = await authApi.changePassword(currentPassword, newPassword);
      setCurrentPassword('');
      setNewPassword('');
      onNotify(
        `Password updated.${result.revoked_other_sessions ? ` Signed out ${result.revoked_other_sessions} other device(s).` : ''}`,
        'success'
      );
      const updatedSessions = await authApi.listSessions().catch(() => []);
      setSessions(Array.isArray(updatedSessions) ? updatedSessions : []);
    } catch (err) {
      onNotify(err.message || 'Could not change password.', 'error');
    } finally {
      setSavingPassword(false);
    }
  };

  const handleRevokeSession = async (sessionId) => {
    try {
      await authApi.revokeSession(sessionId);
      setSessions(prev => prev.filter(s => s.id !== sessionId));
      onNotify('Session signed out.', 'info');
    } catch (err) {
      onNotify(err.message || 'Could not revoke session.', 'error');
    }
  };

  const handleDeleteAccount = async () => {
    if (!deletePassword) {
      onNotify('Enter your password to delete your account.', 'error');
      return;
    }
    setDeletingAccount(true);
    try {
      await onDeleteAccount(deletePassword);
    } catch (err) {
      onNotify(err.message || 'Could not delete account.', 'error');
    } finally {
      setDeletingAccount(false);
    }
  };

  const handleTestVoice = () => {
    speakText(`Hello ${user?.display_name || ''}. Voice output is active and calibrated.`, {
      voiceName: draft.voice_name,
      lang: draft.voice_lang,
      rate: draft.voice_rate,
      pitch: draft.voice_pitch,
      onError: (msg) => onNotify(msg, 'warning'),
    });
  };

  return (
    <div className="fixed inset-0 z-40 flex justify-end bg-black/70 backdrop-blur-sm" role="dialog" aria-modal="true" aria-label="Account and Assistant Settings">
      <div className="w-full max-w-md h-full bg-[#101e2a] border-l border-gray-800 flex flex-col">
        <div className="flex items-center justify-between px-5 py-4 border-b border-gray-800">
          <h2 className="text-xs font-bold tracking-[0.25em] uppercase text-cyan-100">Settings & Account</h2>
          <button type="button" onClick={onClose} aria-label="Close settings" className="p-1.5 rounded-lg text-gray-400 hover:text-white hover:bg-gray-900">
            <X size={16} />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto scrollbar-thin p-5 space-y-6 font-mono text-xs">
          {/* Profile */}
          <section className="space-y-3">
            <h3 className="flex items-center gap-2 text-[10px] uppercase tracking-[0.2em] text-cyan-400">
              <User size={12} /> Profile
            </h3>
            <p className="text-[11px] text-gray-500">{user?.email}</p>
            <div className="flex gap-2">
              <input
                type="text"
                value={displayName}
                onChange={(e) => setDisplayName(e.target.value)}
                aria-label="Display name"
                className="flex-1 rounded-lg bg-gray-950 border border-gray-800 px-3 py-2 text-xs text-gray-100 outline-none focus:border-cyan-500/60"
              />
              <button
                type="button"
                onClick={handleSaveProfile}
                disabled={savingProfile}
                className="px-3 py-2 rounded-lg border border-cyan-800 text-cyan-300 hover:bg-cyan-950/40 disabled:opacity-50"
              >
                {savingProfile ? 'Saving...' : 'Save'}
              </button>
            </div>
          </section>

          <section className="space-y-3 pt-4 border-t border-gray-800/80">
            <h3 className="flex items-center gap-2 text-[10px] uppercase tracking-[0.2em] text-cyan-400">
              <Shield size={12} /> Opening Permission
            </h3>
            <p className="text-gray-400 leading-relaxed">
              {launchPermission === 'granted'
                ? `JARVIS can open websites${localAppsAvailable ? ' and installed apps on this PC' : ''} when you ask during this session.`
                : 'Automatic opening is disabled for this session.'}
            </p>
            <button
              type="button"
              onClick={onChangeLaunchPermission}
              disabled={launchPermission === 'pending'}
              className="px-3 py-2 rounded-lg border border-cyan-800 text-cyan-300 hover:bg-cyan-950/40 disabled:opacity-50"
            >
              {launchPermission === 'granted' ? 'Disable Opening' : 'Allow Opening'}
            </button>
          </section>

          {/* Voice & Assistant Preferences */}
          <section className="space-y-4 pt-4 border-t border-gray-800/80">
            <h3 className="flex items-center gap-2 text-[10px] uppercase tracking-[0.2em] text-cyan-400">
              <Volume2 size={12} /> Voice & Persona
            </h3>

            <label className="flex items-center justify-between gap-3 cursor-pointer">
              <span className="text-gray-300">Auto-speak responses</span>
              <input
                type="checkbox"
                checked={Boolean(draft.voice_enabled)}
                onChange={(e) => setDraft(prev => ({ ...prev, voice_enabled: e.target.checked }))}
                className="accent-cyan-500 w-4 h-4"
              />
            </label>

            <label className="flex items-center justify-between gap-3 cursor-pointer">
              <span className="text-gray-300">Auto-send after voice input</span>
              <input
                type="checkbox"
                checked={Boolean(draft.auto_send_voice)}
                onChange={(e) => setDraft(prev => ({ ...prev, auto_send_voice: e.target.checked }))}
                className="accent-cyan-500 w-4 h-4"
              />
            </label>

            <div>
              <label htmlFor="pref-lang" className="block text-[10px] text-gray-400 uppercase mb-1">Language</label>
              <select
                id="pref-lang"
                value={draft.voice_lang}
                onChange={(e) => setDraft(prev => ({ ...prev, voice_lang: e.target.value }))}
                className="w-full rounded-lg bg-gray-950 border border-gray-800 px-3 py-2 text-xs text-gray-100 outline-none focus:border-cyan-500/60"
              >
                {languages.map(lang => (
                  <option key={lang.code} value={lang.code}>{lang.label}</option>
                ))}
              </select>
              <label className="mt-2 flex items-center gap-2 text-xs text-gray-300">
                <input type="checkbox" checked={Boolean(draft.hinglish)} onChange={e => setDraft(prev => ({ ...prev, hinglish: e.target.checked }))} />
                Hinglish voice and replies
              </label>
            </div>

            {voices.length > 0 && (
              <div>
                <label htmlFor="pref-voice" className="block text-[10px] text-gray-400 uppercase mb-1">Speaker Voice</label>
                <select
                  id="pref-voice"
                  value={draft.voice_name}
                  onChange={(e) => setDraft(prev => ({ ...prev, voice_name: e.target.value }))}
                  className="w-full rounded-lg bg-gray-950 border border-gray-800 px-3 py-2 text-xs text-gray-100 outline-none focus:border-cyan-500/60"
                >
                  <option value="">Automatic best voice</option>
                  {voices.map(voice => (
                    <option key={voice.voiceURI} value={voice.name}>
                      {voice.name} ({voice.lang})
                    </option>
                  ))}
                </select>
              </div>
            )}

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label htmlFor="pref-rate" className="block text-[10px] text-gray-400 uppercase mb-1">
                  Speed: {Number(draft.voice_rate || 1).toFixed(2)}x
                </label>
                <input
                  id="pref-rate"
                  type="range"
                  min="0.6"
                  max="1.6"
                  step="0.05"
                  value={draft.voice_rate}
                  onChange={(e) => setDraft(prev => ({ ...prev, voice_rate: Number(e.target.value) }))}
                  className="w-full accent-cyan-500"
                />
              </div>
              <div>
                <label htmlFor="pref-pitch" className="block text-[10px] text-gray-400 uppercase mb-1">
                  Pitch: {Number(draft.voice_pitch || 0.95).toFixed(2)}
                </label>
                <input
                  id="pref-pitch"
                  type="range"
                  min="0.6"
                  max="1.4"
                  step="0.05"
                  value={draft.voice_pitch}
                  onChange={(e) => setDraft(prev => ({ ...prev, voice_pitch: Number(e.target.value) }))}
                  className="w-full accent-cyan-500"
                />
              </div>
            </div>

            <div>
              <label htmlFor="pref-persona" className="block text-[10px] text-gray-400 uppercase mb-1">
                Custom Assistant Style (Optional)
              </label>
              <textarea
                id="pref-persona"
                rows={2}
                maxLength={400}
                value={draft.system_persona}
                onChange={(e) => setDraft(prev => ({ ...prev, system_persona: e.target.value }))}
                placeholder="e.g. Keep answers brief and bulleted, prefer metric units."
                className="w-full rounded-lg bg-gray-950 border border-gray-800 px-3 py-2 text-xs text-gray-100 placeholder-gray-600 outline-none focus:border-cyan-500/60 resize-none"
              />
            </div>

            <div className="flex gap-2">
              <button
                type="button"
                onClick={handleSavePrefs}
                disabled={savingPrefs}
                className="flex-1 flex items-center justify-center gap-2 py-2 rounded-lg border border-cyan-500/50 bg-cyan-950/40 text-cyan-300 hover:bg-cyan-900/50 disabled:opacity-50"
              >
                {savingPrefs && <Loader2 size={12} className="animate-spin" />}
                Save Preferences
              </button>
              <button
                type="button"
                onClick={handleTestVoice}
                className="px-3 py-2 rounded-lg border border-gray-800 text-gray-300 hover:border-cyan-800 hover:text-cyan-300"
              >
                Test Voice
              </button>
            </div>
          </section>

          {/* Security / Password */}
          <form onSubmit={handleChangePassword} className="space-y-3 pt-4 border-t border-gray-800/80">
            <h3 className="flex items-center gap-2 text-[10px] uppercase tracking-[0.2em] text-cyan-400">
              <Shield size={12} /> Change Password
            </h3>
            <input
              type="password"
              autoComplete="current-password"
              value={currentPassword}
              onChange={(e) => setCurrentPassword(e.target.value)}
              placeholder="Current password"
              className="w-full rounded-lg bg-gray-950 border border-gray-800 px-3 py-2 text-xs text-gray-100 placeholder-gray-600 outline-none focus:border-cyan-500/60"
            />
            <input
              type="password"
              autoComplete="new-password"
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              placeholder="New password (8+ chars, letter & number)"
              className="w-full rounded-lg bg-gray-950 border border-gray-800 px-3 py-2 text-xs text-gray-100 placeholder-gray-600 outline-none focus:border-cyan-500/60"
            />
            <button
              type="submit"
              disabled={savingPassword}
              className="w-full py-2 rounded-lg border border-gray-700 text-gray-200 hover:border-cyan-700 hover:text-cyan-200 disabled:opacity-50"
            >
              {savingPassword ? 'Updating...' : 'Update Password'}
            </button>
          </form>

          {/* Active Sessions */}
          <section className="space-y-3 pt-4 border-t border-gray-800/80">
            <h3 className="flex items-center gap-2 text-[10px] uppercase tracking-[0.2em] text-cyan-400">
              <MonitorSmartphone size={12} /> Active Devices ({sessions.length})
            </h3>
            {loadingSessions ? (
              <div className="flex items-center gap-2 text-gray-500 text-[11px]">
                <Loader2 size={12} className="animate-spin" /> Loading sessions...
              </div>
            ) : (
              <div className="space-y-2">
                {sessions.map((sess) => (
                  <div key={sess.id} className="flex items-start justify-between gap-2 rounded-lg border border-gray-800/80 bg-gray-950/60 p-2.5">
                    <div className="min-w-0">
                      <p className="text-[11px] text-gray-200 truncate">
                        {sess.is_current ? 'This device (active)' : (sess.user_agent || 'Browser session')}
                      </p>
                      <p className="text-[10px] text-gray-500 mt-0.5">
                        Last active: {new Date(sess.last_seen_at).toLocaleString()}
                      </p>
                    </div>
                    {!sess.is_current && (
                      <button
                        type="button"
                        onClick={() => handleRevokeSession(sess.id)}
                        aria-label="Sign out this device"
                        className="p-1 text-gray-500 hover:text-red-400 shrink-0"
                      >
                        <Trash2 size={13} />
                      </button>
                    )}
                  </div>
                ))}
              </div>
            )}
          </section>

          <section className="space-y-3 pt-4 border-t border-gray-800/80">
            <h3 className="flex items-center gap-2 text-[10px] uppercase tracking-[0.2em] text-red-400">
              <Trash2 size={12} /> Delete Account
            </h3>
            <p className="text-[11px] text-gray-500">Permanently delete your profile, conversations, memories, preferences, and sessions.</p>
            <input
              type="password"
              autoComplete="current-password"
              value={deletePassword}
              onChange={(e) => setDeletePassword(e.target.value)}
              placeholder="Confirm your password"
              aria-label="Password for account deletion"
              className="w-full rounded-lg bg-gray-950 border border-gray-800 px-3 py-2 text-xs text-gray-100 outline-none focus:border-red-500/60"
            />
            <button
              type="button"
              onClick={handleDeleteAccount}
              disabled={deletingAccount || !deletePassword}
              className="w-full py-2 rounded-lg border border-red-500/40 text-red-300 hover:bg-red-950/40 disabled:opacity-50"
            >
              {deletingAccount ? 'Deleting...' : 'Delete Account'}
            </button>
          </section>
        </div>

        <div className="p-4 border-t border-gray-800">
          <button
            type="button"
            onClick={onLogout}
            className="w-full flex items-center justify-center gap-2 py-2.5 rounded-xl border border-red-500/40 bg-red-950/20 text-red-300 hover:bg-red-950/40 text-xs font-mono uppercase tracking-widest transition-colors"
          >
            <LogOut size={14} /> Sign Out
          </button>
        </div>
      </div>
    </div>
  );
}
