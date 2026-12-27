import { useCallback, useEffect, useState } from 'react';
import { X } from 'lucide-react';
import { actionsApi, calendarApi } from '../services/api.js';
import { CALENDAR_PENDING, browserTimezone, disablePush, enablePush, pushSubscription, scheduleLabel, supportsPush } from '../services/actions.js';
import { startFocus } from '../services/assistantActions.js';

const defaultTime = () => {
  const date = new Date(Date.now() + 3600000);
  return new Date(date.getTime() - date.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
};

const nextMorning = () => {
  const date = new Date();
  date.setHours(8, 0, 0, 0);
  if (date <= new Date()) date.setDate(date.getDate() + 1);
  return new Date(date.getTime() - date.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
};

export default function UpcomingPanel({ settings, notices, onRead, onNotify, onClose, askConfirm, launchApproved }) {
  const [tasks, setTasks] = useState([]);
  const [calendar, setCalendar] = useState(null);
  const [pushEnabled, setPushEnabled] = useState(false);
  const [form, setForm] = useState(() => ({
    kind: 'reminder', when: defaultTime(), repeat: 'once', content: '', location: '', country: '', topic: '',
  }));
  const [busy, setBusy] = useState('');
  const [focusMinutes, setFocusMinutes] = useState(45);
  const [focusSteps, setFocusSteps] = useState([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const refresh = useCallback(async () => {
    const result = await actionsApi.tasks();
    setTasks(result);
    setLoadError('');
  }, []);

  useEffect(() => {
    let active = true;
    void Promise.allSettled([actionsApi.tasks(), calendarApi.status(), pushSubscription()]).then(([taskResult, calendarResult, pushResult]) => {
      if (!active) return;
      if (taskResult.status === 'fulfilled') setTasks(taskResult.value);
      else setLoadError(taskResult.reason.message || 'Could not load upcoming tasks.');
      if (calendarResult.status === 'fulfilled') setCalendar(calendarResult.value);
      if (pushResult.status === 'fulfilled') setPushEnabled(Boolean(pushResult.value));
      setLoading(false);
    });
    const timer = setInterval(() => { void refresh().catch(() => {}); }, 12000);
    return () => { active = false; clearInterval(timer); };
  }, [refresh]);

  const field = name => ({ value: form[name], onChange: event => setForm(prev => ({ ...prev, [name]: event.target.value })) });
  const selectKind = event => {
    const kind = event.target.value;
    setForm(prev => ({ ...prev, kind, when: kind === 'briefing' ? nextMorning() : defaultTime(), repeat: kind === 'briefing' ? 'weekdays' : 'once' }));
  };

  async function run(action, work) {
    setBusy(action);
    try {
      await work();
    } catch (error) {
      onNotify(error.message, 'error');
    } finally {
      setBusy('');
    }
  }

  function submit(event) {
    event.preventDefault();
    void run('schedule', async () => {
      const task = await actionsApi.schedule({ ...form, timezone: browserTimezone() });
      setForm(prev => ({ ...prev, content: '' }));
      await refresh();
      onNotify(`${task.title} scheduled for ${scheduleLabel(task)}.`, 'success');
    });
  }

  function changeCalendar() {
    void run('calendar', async () => {
      if (calendar?.connected) {
        await calendarApi.disconnect();
        setCalendar(prev => ({ ...prev, connected: false }));
        return;
      }
      const { url } = await calendarApi.authorize();
      sessionStorage.setItem(CALENDAR_PENDING, '1');
      window.location.assign(url);
    });
  }

  return (
    <div className="fixed inset-0 z-40 flex justify-end">
      <button type="button" aria-label="Close Upcoming overlay" className="flex-1 bg-black/65" onClick={onClose} />
      <aside className="jarvis-upcoming" role="dialog" aria-modal="true" aria-labelledby="upcoming-title" onKeyDown={event => {
        if (event.key === 'Escape' && !busy) onClose();
      }}>
        <header className="jarvis-upcoming-header">
          <h2 id="upcoming-title">Upcoming</h2>
          <button type="button" className="studio-icon-button" aria-label="Close Upcoming" onClick={onClose}><X size={18} /></button>
        </header>
        <section>
          <h3>Schedule a task</h3>
          <form className="jarvis-task-form" onSubmit={submit}>
            <div className="jarvis-task-grid">
              <label>Task<select value={form.kind} onChange={selectKind}><option value="reminder">Reminder</option><option value="briefing">Morning briefing</option></select></label>
              <label>Repeat<select {...field('repeat')}><option value="once">Once</option><option value="daily">Daily</option><option value="weekdays">Weekdays</option><option value="weekly">Weekly</option></select></label>
            </div>
            <label>First run <span>({browserTimezone()})</span><input type="datetime-local" required {...field('when')} /></label>
            {form.kind === 'reminder' ? <label>Reminder<input required maxLength={500} {...field('content')} placeholder="What should Jarvis remind you about?" /></label> : (
              <>
                <label>Weather city<input maxLength={120} {...field('location')} placeholder="Optional" /></label>
                <div className="jarvis-task-grid">
                  <label>News country<input maxLength={60} {...field('country')} placeholder="Optional" /></label>
                  <label>News topic<input maxLength={120} {...field('topic')} placeholder="Optional" /></label>
                </div>
              </>
            )}
            <button className="jarvis-action-primary" disabled={Boolean(busy)} type="submit">{busy === 'schedule' ? 'Scheduling…' : 'Schedule'}</button>
          </form>
        </section>
        <section>
          <h3>Scheduled</h3>
          {loading ? <p>Loading tasks…</p> : loadError ? <p role="alert">{loadError}</p> : !tasks.length ? <p>No upcoming tasks.</p> : null}
          <ul className="jarvis-action-list">
            {tasks.map(task => <li key={task.id}>
              <div><strong>{task.content || task.title}</strong><p>{scheduleLabel(task)}{task.repeat !== 'once' ? ` · ${task.repeat}` : ''}</p></div>
              <button type="button" disabled={Boolean(busy)} onClick={() => run(task.id, async () => { await actionsApi.cancel(task.id); await refresh(); })}>Cancel</button>
            </li>)}
          </ul>
        </section>
        <section>
          <h3>Updates</h3>
          {!notices.length && <p>Delivered reminders and briefings appear here.</p>}
          <div className="jarvis-notice-list">
            {notices.map(notice => <details key={notice.id} onToggle={event => {
              if (event.currentTarget.open && !notice.read) void onRead(notice.id);
            }}>
              <summary><strong>{!notice.read && <span aria-label="Unread">● </span>}{notice.title}</strong><time>{new Date(notice.created_at).toLocaleString()}</time></summary>
              <ul>{notice.lines.map((line, index) => <li key={index}>{line.url ? <a href={line.url} target="_blank" rel="noreferrer">{line.text}</a> : line.text}</li>)}</ul>
            </details>)}
          </div>
        </section>
        <section>
          <h3>Delivery and Calendar</h3>
          <div className="jarvis-task-grid">
            <button type="button" className="jarvis-action-secondary" disabled={Boolean(busy) || (!pushEnabled && (!settings?.push_public_key || !supportsPush()))} onClick={() => run('push', async () => {
              if (pushEnabled) await disablePush();
              else await enablePush(settings.push_public_key);
              setPushEnabled(!pushEnabled);
            })}>{pushEnabled ? 'Disable browser push' : 'Enable browser push'}</button>
            <button type="button" className="jarvis-action-secondary" disabled={Boolean(busy) || !(calendar?.available || calendar?.connected)} onClick={changeCalendar}>
              {calendar?.connected ? 'Disconnect Google Calendar' : 'Connect Google Calendar'}
            </button>
          </div>
          <p>{settings?.push_public_key && supportsPush() ? 'Browser push delivers an alert when a task is ready.' : 'Browser push is unavailable here. Updates still appear in this panel.'}</p>
          <p>{calendar?.connected ? 'Your briefing can read events from your primary Google Calendar.' : calendar?.available ? 'Connect Calendar to include today’s events in your briefing.' : 'Google Calendar requires server setup.'}</p>
        </section>
        {settings?.local_system_commands_enabled && <section>
          <h3>Windows Focus Mode</h3>
          <form className="jarvis-task-grid" onSubmit={event => {
            event.preventDefault();
            void run('focus', async () => {
              const result = await startFocus(focusMinutes, settings, askConfirm);
              if (result.status === 'cancelled') return;
              setFocusSteps(result.steps);
              await refresh();
            });
          }}>
            <label>Minutes<input type="number" min="1" max="180" required value={focusMinutes} onChange={event => setFocusMinutes(event.target.value)} /></label>
            <button type="submit" className="jarvis-action-primary" disabled={Boolean(busy) || !launchApproved}>Start focus</button>
          </form>
          {!launchApproved && <p>Enable app opening in Settings to start the routine.</p>}
          {focusSteps.length > 0 && <ul className="jarvis-action-list" aria-live="polite">{focusSteps.map(step => (
            <li key={step.label}><span>{step.label}</span><span>{step.status === 'success' ? 'Started' : step.detail}</span></li>
          ))}</ul>}
        </section>}
      </aside>
    </div>
  );
}
