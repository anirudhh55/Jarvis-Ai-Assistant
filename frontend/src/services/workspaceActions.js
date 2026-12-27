import { calendarApi, workspaceApi } from './api.js';
import { browserTimezone } from './actions.js';

const dateTime = { type: 'string', description: 'ISO 8601 date and time with an explicit time zone offset.' };
const windowFields = { start: dateTime, end: dateTime };
export const workspaceTools = [
  { name: 'run_routine', description: 'Run an explicitly requested saved routine after showing its steps for approval.', properties: { name: { type: 'string' } }, required: ['name'] },
  { name: 'find_calendar_time', description: 'Find open time on the connected primary Google Calendar within a requested time window.', properties: { ...windowFields, minutes: { type: 'integer' } }, required: ['start', 'end'] },
  { name: 'draft_calendar_event', description: 'Show a Calendar event for approval. Only create it once the user approves. Ask for exact email addresses before adding guests.', properties: { ...windowFields, title: { type: 'string' }, guests: { type: 'array', items: { type: 'string' } } }, required: ['title', 'start', 'end'] },
].map(({ name, description, properties, required }) => ({ type: 'function', function: { name, description, parameters: { type: 'object', properties, required } } }));

export function stepLabel(step) {
  if (step.kind === 'timer') return `${step.minutes} min — ${step.value}`;
  return `Open ${step.value}`;
}

export async function approveRoutine(routine, { confirm, canLaunch, signal }) {
  if (routine.steps.some(step => step.kind !== 'timer') && !canLaunch) throw new Error('Allow opening on this local Windows connection to run these steps.');
  const approval = await confirm({ title: `Run ${routine.name}?`, message: routine.steps.map(stepLabel).join('\n'), confirmLabel: 'Run routine' }, signal);
  if (!approval || signal?.aborted) return { status: 'cancelled' };
  return workspaceApi.runRoutine(routine.id, { version: routine.version, timezone: browserTimezone() });
}

export function calendarWindow(start, end) {
  const first = new Date(start);
  const last = new Date(end);
  if (!Number.isFinite(+first) || !Number.isFinite(+last) || last <= first) throw new Error('Choose an end time after the start time.');
  return { start: first.toISOString(), end: last.toISOString() };
}

export async function approveEvent(data, confirm, signal) {
  const title = String(data.title || '').trim();
  if (!title) throw new Error('Enter an event title.');
  const window = calendarWindow(data.start, data.end);
  const guests = Array.isArray(data.guests) ? data.guests : [];
  const connection = await calendarApi.status();
  if (!connection.actions) throw new Error('Enable Google Calendar actions in Workspaces first.');
  if (signal?.aborted) return { status: 'cancelled' };
  const when = [window.start, window.end].map(date => new Date(date).toLocaleString()).join(' → ');
  const approved = await confirm({ title: 'Create Google Calendar event?', message: `${title}\n${when} (${browserTimezone()})\n${guests.length ? `Send invitations to ${guests.join(', ')}` : 'Guests: none'}`, confirmLabel: 'Create event' }, signal);
  if (!approved || signal?.aborted) return { status: 'cancelled' };
  return calendarApi.createEvent({ ...window, title, guests, request_id: data.request_id || crypto.randomUUID() });
}

export async function workspaceTool(name, args, options) {
  if (name === 'run_routine') {
    const routines = await workspaceApi.routines();
    const requested = String(args.name || '').trim().toLocaleLowerCase();
    const routine = routines.find(item => item.name.toLocaleLowerCase() === requested);
    return routine ? approveRoutine(routine, options) : { status: 'not_found', available: routines.map(item => item.name) };
  }
  if (name === 'find_calendar_time') return { slots: await calendarApi.availability({ ...calendarWindow(args.start, args.end), minutes: args.minutes || 30 }) };
  if (name === 'draft_calendar_event') return approveEvent(args, options.confirm, options.signal);
  return { status: 'unavailable' };
}
