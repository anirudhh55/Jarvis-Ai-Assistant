import { useEffect, useRef, useState } from 'react';
import { X } from 'lucide-react';
import { calendarApi, workspaceApi } from '../services/api.js';
import { CALENDAR_PENDING } from '../services/actions.js';
import { approveEvent, approveRoutine, calendarWindow } from '../services/workspaceActions.js';

const newProject = { name: '', context: '' };
const newRoutine = () => ({ name: '', steps: [{ kind: 'app', value: '' }] });
const localDate = date => new Date(date.getTime() - date.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
const newEvent = () => ({ title: '', start: localDate(new Date(Date.now() + 3600000)), end: localDate(new Date(Date.now() + 7200000)), guests: '', minutes: 30 });

export default function WorkspacePanel({ initialTab = 'Projects', onClose, confirm, notify, activeProject, onSelectProject, canLaunch }) {
  const [tab, setTab] = useState(initialTab);
  const [projects, setProjects] = useState([]);
  const [project, setProject] = useState(activeProject || newProject);
  const [documents, setDocuments] = useState([]);
  const [page, setPage] = useState(null);
  const [routines, setRoutines] = useState([]);
  const [routine, setRoutine] = useState(newRoutine);
  const [results, setResults] = useState([]);
  const [calendar, setCalendar] = useState(null);
  const [event, setEvent] = useState(newEvent);
  const [slots, setSlots] = useState([]);
  const [created, setCreated] = useState(null);
  const [busy, setBusy] = useState(false);
  const eventRequest = useRef(null);

  useEffect(() => {
    let active = true;
    const loaders = { Projects: [workspaceApi.projects, setProjects], Routines: [workspaceApi.routines, setRoutines], Calendar: [calendarApi.status, setCalendar] };
    const [load, store] = loaders[tab];
    load().then(data => { if (active) store(data); }).catch(error => { if (active) notify(error.message, 'error'); });
    return () => { active = false; };
  }, [tab, notify]);

  const projectId = project.id;
  useEffect(() => {
    if (!projectId) return undefined;
    let active = true;
    workspaceApi.documents(projectId).then(data => { if (active) setDocuments(data); }).catch(error => { if (active) notify(error.message, 'error'); });
    return () => { active = false; };
  }, [projectId, notify]);

  async function run(work) {
    if (busy) return;
    setBusy(true);
    try { await work(); } catch (error) { notify(error.message, 'error'); } finally { setBusy(false); }
  }

  function editProject(item) {
    setProject(item);
    setDocuments([]);
    setPage(null);
  }

  function updateStep(index, patch) {
    setRoutine(previous => ({ ...previous, steps: previous.steps.map((step, i) => i === index ? { ...step, ...patch } : step) }));
  }

  function changeEvent(patch) {
    eventRequest.current = null;
    setCreated(null);
    setEvent(current => ({ ...current, ...patch }));
  }

  return <div className="fixed inset-0 z-40 flex justify-end">
    <button className="flex-1 bg-black/65" type="button" aria-label="Close Workspaces overlay" onClick={onClose} />
    <aside className="jarvis-upcoming jarvis-workspace" role="dialog" aria-modal="true" aria-labelledby="workspace-title" onKeyDown={e => { if (e.key === 'Escape' && !busy) onClose(); }}>
      <header className="jarvis-upcoming-header"><h2 id="workspace-title">Workspaces</h2><button type="button" className="studio-icon-button" aria-label="Close Workspaces" onClick={onClose}><X size={18} /></button></header>
      <nav aria-label="Workspace sections">{['Projects', 'Routines', 'Calendar'].map(item => <button type="button" key={item} aria-pressed={tab === item} onClick={() => setTab(item)}>{item}</button>)}</nav>
      {tab === 'Projects' && <>
        <section><h3>Projects</h3><ul className="jarvis-action-list">{projects.map(item => <li key={item.id}><button type="button" onClick={() => editProject(item)}>{item.name}</button><button type="button" onClick={() => { onSelectProject(item); onClose(); }}>Open chat</button></li>)}</ul></section>
        <section><h3>{project.id ? 'Project settings' : 'New project'}</h3><form className="jarvis-task-form" onSubmit={e => {
          e.preventDefault();
          void run(async () => {
            const result = await workspaceApi.saveProject({ name: project.name, context: project.context }, project.id);
            setProject(result);
            setProjects(await workspaceApi.projects());
            if (activeProject?.id === result.id) onSelectProject(result);
            notify('Project saved.', 'success');
          });
        }}>
          <label>Name<input required maxLength={120} value={project.name} onChange={e => setProject({ ...project, name: e.target.value })} /></label>
          <label>Saved context<textarea maxLength={4000} value={project.context} onChange={e => setProject({ ...project, context: e.target.value })} placeholder="Goals, terminology, or background for this project" /></label>
          <button className="jarvis-action-primary" disabled={busy} type="submit">Save project</button>
        </form>{project.id && <div className="jarvis-panel-actions">
          <button className="jarvis-action-secondary" type="button" onClick={() => editProject(newProject)}>New project</button>
          <button className="jarvis-action-secondary" disabled={busy} type="button" onClick={() => run(async () => {
            if (!await confirm({ title: 'Delete project?', message: 'Its PDFs and saved context will be removed. Its conversations will move to General.', destructive: true, confirmLabel: 'Delete project' })) return;
            await workspaceApi.removeProject(project.id);
            onSelectProject(null, project.id);
            editProject(newProject);
            setProjects(await workspaceApi.projects());
          })}>Delete project</button>
        </div>}</section>
        {project.id && <section><h3>Project PDFs</h3>
          <label>Upload a PDF<input type="file" accept="application/pdf,.pdf" disabled={busy} onChange={e => {
            const file = e.target.files?.[0]; e.target.value = '';
            if (file) void run(async () => { await workspaceApi.uploadPdf(project.id, file); setDocuments(await workspaceApi.documents(project.id)); });
          }} /></label>
          <ul className="jarvis-action-list">{documents.map(doc => <li key={doc.id}>
            <button type="button" onClick={() => run(async () => setPage(await workspaceApi.page(project.id, doc.id, 1)))}>{doc.name} · {doc.page_count} pages</button>
            <button type="button" disabled={busy} onClick={() => run(async () => {
              if (!await confirm({ title: 'Remove project PDF?', message: doc.name, confirmLabel: 'Remove', destructive: true })) return;
              await workspaceApi.removeDocument(project.id, doc.id); setPage(null); setDocuments(await workspaceApi.documents(project.id));
            })}>Remove</button>
          </li>)}</ul>
          {page && <details open><summary>{page.name} · page {page.page}</summary><pre className="jarvis-document-page">{page.text || 'No selectable text on this page.'}</pre>
            <div className="jarvis-panel-actions">{[-1, 1].map(delta => <button type="button" key={delta} className="jarvis-action-secondary" disabled={page.page + delta < 1 || page.page + delta > page.page_count} onClick={() => run(async () => setPage(await workspaceApi.page(project.id, page.id, page.page + delta)))}>{delta < 0 ? 'Previous page' : 'Next page'}</button>)}</div>
          </details>}
        </section>}
      </>}
      {tab === 'Routines' && <>
        <section><h3>Saved routines</h3><ul className="jarvis-action-list">{routines.map(item => <li key={item.id}>
          <button type="button" onClick={() => { setRoutine(item); setResults([]); }}>{item.name}</button>
          <button type="button" disabled={busy} onClick={() => run(async () => {
            const result = await approveRoutine(item, { confirm, canLaunch }); setResults(result.steps || []);
          })}>Run</button>
        </li>)}</ul>{results.length > 0 && <ul className="jarvis-action-list" aria-live="polite">{results.map((step, index) => <li key={index}>{step.label}<span>{step.status === 'success' ? 'Started' : step.detail}</span></li>)}</ul>}</section>
        <section><h3>{routine.id ? 'Edit routine' : 'New routine'}</h3><form className="jarvis-task-form" onSubmit={e => {
          e.preventDefault();
          void run(async () => { setRoutine(await workspaceApi.saveRoutine({ name: routine.name, steps: routine.steps }, routine.id)); setRoutines(await workspaceApi.routines()); notify('Routine saved.', 'success'); });
        }}>
          <label>Name<input value={routine.name} required maxLength={80} onChange={e => setRoutine({ ...routine, name: e.target.value })} /></label>
          {routine.steps.map((step, index) => <fieldset className="jarvis-routine-step" key={index}>
            <legend>Step {index + 1}</legend>
            <label>Action<select value={step.kind} onChange={e => updateStep(index, { kind: e.target.value, value: '', minutes: 30 })}><option value="app">Open Windows app</option><option value="website">Open website</option><option value="timer">Start timer</option></select></label>
            <label>{step.kind === 'timer' ? 'Reminder text' : step.kind === 'website' ? 'Website URL' : 'App name'}<input required type={step.kind === 'website' ? 'url' : 'text'} value={step.value} onChange={e => updateStep(index, { value: e.target.value })} /></label>
            {step.kind === 'timer' && <label>Minutes<input type="number" min="1" max="180" required value={step.minutes} onChange={e => updateStep(index, { minutes: +e.target.value })} /></label>}
            <button className="jarvis-action-secondary" type="button" disabled={routine.steps.length === 1} onClick={() => setRoutine({ ...routine, steps: routine.steps.filter((_, i) => index !== i) })}>Remove step</button>
          </fieldset>)}
          <div className="jarvis-panel-actions"><button className="jarvis-action-secondary" type="button" disabled={routine.steps.length >= 8} onClick={() => setRoutine({ ...routine, steps: [...routine.steps, { kind: 'timer', value: '', minutes: 30 }] })}>Add step</button><button className="jarvis-action-primary" type="submit" disabled={busy}>Save routine</button></div>
        </form>{routine.id && <div className="jarvis-panel-actions">
          <button className="jarvis-action-secondary" type="button" onClick={() => setRoutine(newRoutine())}>New routine</button>
          <button className="jarvis-action-secondary" type="button" disabled={busy} onClick={() => run(async () => {
            if (!await confirm({ title: 'Delete routine?', message: routine.name, confirmLabel: 'Delete', destructive: true })) return;
            await workspaceApi.removeRoutine(routine.id); setRoutine(newRoutine()); setRoutines(await workspaceApi.routines());
          })}>Delete routine</button>
        </div>}</section>
      </>}
      {tab === 'Calendar' && <section><h3>Google Calendar actions</h3>
        {!calendar?.actions && <><p>{calendar?.available ? 'Connect or upgrade access to check free time and create events.' : 'Calendar requires Google OAuth credentials on the server.'}</p>
          <button className="jarvis-action-secondary" disabled={!calendar?.available || busy} type="button" onClick={() => run(async () => {
            const { url } = await calendarApi.authorize(true); sessionStorage.setItem(CALENDAR_PENDING, 'workspace'); window.location.assign(url);
          })}>Enable Calendar actions</button></>}
        <form className="jarvis-task-form" onSubmit={e => {
          e.preventDefault();
          void run(async () => {
            eventRequest.current ||= crypto.randomUUID();
            const result = await approveEvent({ ...event, guests: event.guests.split(/[,\n]/).map(value => value.trim()).filter(Boolean), request_id: eventRequest.current }, confirm);
            if (result.status !== 'cancelled') { setCreated(result); notify('Calendar event created.', 'success'); }
          });
        }}>
          <label>Event title<input value={event.title} required maxLength={180} onChange={e => changeEvent({ title: e.target.value })} /></label>
          <label>Start<input type="datetime-local" value={event.start} required onChange={e => { changeEvent({ start: e.target.value }); setSlots([]); }} /></label>
          <label>End<input type="datetime-local" value={event.end} required onChange={e => { changeEvent({ end: e.target.value }); setSlots([]); }} /></label>
          <label>Guests, separated by commas<input value={event.guests} onChange={e => changeEvent({ guests: e.target.value })} /></label>
          <label>Slot length in minutes<input type="number" min="5" max="480" value={event.minutes} onChange={e => changeEvent({ minutes: +e.target.value })} /></label>
          <div className="jarvis-panel-actions"><button className="jarvis-action-secondary" type="button" disabled={!calendar?.actions || busy} onClick={() => run(async () => {
            const options = await calendarApi.availability({ ...calendarWindow(event.start, event.end), minutes: event.minutes });
            setSlots(options); if (!options.length) notify('No available slots in that window.');
          })}>Find free time</button><button className="jarvis-action-primary" type="submit" disabled={!calendar?.actions || busy || Boolean(created)}>Review event</button></div>
        </form>
        <ul className="jarvis-action-list">{slots.map(slot => <li key={slot.start}><button type="button" onClick={() => changeEvent({ start: localDate(new Date(slot.start)), end: localDate(new Date(slot.end)) })}>{new Date(slot.start).toLocaleString()} — {new Date(slot.end).toLocaleTimeString()}</button></li>)}</ul>
        {created?.url?.startsWith('https://') && <p><a href={created.url} target="_blank" rel="noreferrer">Open {created.title} in Google Calendar</a></p>}
      </section>}
    </aside>
  </div>;
}
