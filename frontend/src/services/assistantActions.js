import { actionsApi } from './api.js';
import { browserTimezone, scheduleLabel } from './actions.js';

export const scheduleTool = {
  type: 'function',
  function: {
    name: 'schedule_task',
    description: 'Ask for confirmation and schedule a reminder or morning briefing explicitly requested by the user. Clarify ambiguous dates, times or reminder content before calling.',
    parameters: {
      type: 'object',
      properties: {
        kind: { type: 'string', enum: ['reminder', 'briefing'] },
        content: { type: 'string', description: 'What to remind the user about, required for reminders.' },
        when: { type: 'string', description: 'First occurrence as YYYY-MM-DDTHH:mm in the user time zone, or an ISO datetime with offset for an explicitly different time zone. Omit when using delay_minutes.' },
        delay_minutes: { type: 'integer', description: 'For one-time reminders requested a specific number of minutes from now.' },
        repeat: { type: 'string', enum: ['once', 'daily', 'weekdays', 'weekly'] },
        timezone: { type: 'string', description: 'Optional IANA time zone. Default to the browser time zone.' },
        location: { type: 'string', description: 'Optional city for briefing weather.' },
        country: { type: 'string', description: 'Optional country name or ISO country code for briefing headlines.' },
        topic: { type: 'string', description: 'Optional topic for briefing headlines.' },
      },
      required: ['kind'],
    },
  },
};

export const focusTool = {
  type: 'function',
  function: {
    name: 'start_focus',
    description: 'Ask for confirmation and start the Windows focus routine, with a timer and configured app and dashboard.',
    parameters: {
      type: 'object',
      properties: { minutes: { type: 'integer', description: 'Focus length in minutes. Defaults to 45.' } },
    },
  },
};

export async function scheduleFromChat(args, askConfirm, signal) {
  const zone = args.timezone || browserTimezone();
  const title = args.kind === 'briefing' ? 'Morning briefing' : args.content;
  if (!['briefing', 'reminder'].includes(args.kind) || !title?.trim() || (!args.when && !args.delay_minutes)) {
    return { status: 'needs_details', detail: 'Ask for reminder text and a date and time or a relative delay.' };
  }
  const when = args.delay_minutes ? `In ${args.delay_minutes} minutes` : `${args.when.replace('T', ' ')} (${zone})`;
  const details = args.kind === 'briefing' ? [args.location, args.country, args.topic].filter(Boolean).join(' · ') : '';
  const approved = await askConfirm({
    title: 'Schedule this task?',
    message: [title, when, args.repeat && args.repeat !== 'once' ? `Repeats ${args.repeat}` : '', details].filter(Boolean).join(' · '),
    confirmLabel: 'Schedule',
  }, signal);
  if (!approved || signal.aborted) return { status: 'cancelled' };
  const task = await actionsApi.schedule({ ...args, timezone: zone });
  return { status: 'scheduled', when: scheduleLabel(task), repeat: task.repeat, title };
}

export async function startFocus(minutes, settings, askConfirm, signal) {
  if (!settings?.local_system_commands_enabled) throw new Error('Focus Mode requires an enabled local Windows connection.');
  const duration = Number(minutes ?? 45);
  if (!Number.isInteger(duration) || duration < 1 || duration > 180) throw new Error('Choose a focus length from 1 to 180 minutes.');
  const items = [settings.focus_app, settings.focus_has_dashboard ? 'your project dashboard' : ''].filter(Boolean);
  const approved = await askConfirm({
    title: 'Start Focus Mode?',
    message: `Start a ${duration}-minute timer${items.length ? ` and open ${items.join(' and ')}` : ''}.`,
    confirmLabel: 'Start focus',
  }, signal);
  if (!approved || signal?.aborted) return { status: 'cancelled' };
  return actionsApi.focus({ minutes: duration, timezone: browserTimezone() });
}
