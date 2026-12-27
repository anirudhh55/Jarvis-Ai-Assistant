import { useEffect, useState } from 'react';
import {
  Activity, ArrowUpRight, Bell, Brain, CalendarClock, Compass, Cpu, FolderOpen, Headphones,
  MessageSquare, Mic, MousePointer2, Radio, Server, Waypoints,
} from 'lucide-react';
import reactorArtwork from '../assets/jarvis-reactor.webp';
import { actionsApi, apiRequest, calendarApi } from '../services/api.js';

const starterPrompts = [
  { icon: Bell, title: 'Set a reminder', prompt: 'Remind me in one minute to stretch.' },
  { icon: CalendarClock, title: 'Schedule a briefing', prompt: 'Every weekday at 8 AM, give me a morning briefing with my upcoming reminders and three headlines.' },
  { icon: Compass, title: 'Explore the web', prompt: 'Find three recent technology stories and link to the sources.' },
  { icon: Waypoints, title: 'Make a plan', prompt: 'Help me create a simple one-week plan to start a creative side project.' },
];

const clockFormat = new Intl.DateTimeFormat(undefined, { hour: '2-digit', minute: '2-digit', second: '2-digit' });
const dateFormat = new Intl.DateTimeFormat(undefined, { weekday: 'short', day: 'numeric', month: 'long', year: 'numeric' });
const activityFormat = new Intl.DateTimeFormat(undefined, { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' });
const emptyOverview = { tasks: null, calendar: null, health: null, loading: true };

export function CommandClock() {
  const [now, setNow] = useState(() => new Date());

  useEffect(() => {
    const timer = setInterval(() => setNow(new Date()), 1000);
    return () => clearInterval(timer);
  }, []);

  return (
    <time className="command-clock" dateTime={now.toISOString()}>
      <span>{dateFormat.format(now)}</span>
      <strong>{clockFormat.format(now)}</strong>
    </time>
  );
}

function Panel({ name, title, icon: Icon, children }) {
  return (
    <section className={`command-panel ${name}`} aria-labelledby={`${name}-title`}>
      <h2 className="command-panel-title" id={`${name}-title`}><Icon size={14} aria-hidden="true" />{title}</h2>
      {children}
    </section>
  );
}

function Status({ active, children }) {
  return <span className={`command-indicator${active ? ' active' : ''}`}>{children}</span>;
}

function ActivityList({ items, empty, onOpen }) {
  if (!items.length) return <p className="command-empty">{empty}</p>;
  return (
    <ul className="command-activity-list">
      {items.map(({ id, title, detail, date, unread }) => (
        <li key={id}>
          <button type="button" className="command-activity-row" onClick={onOpen}>
            <span className={`command-activity-icon${unread ? ' unread' : ''}`} aria-hidden="true"><Bell size={13} /></span>
            <span className="command-activity-copy">
              <strong>{title}</strong>
              {detail && <small>{detail}</small>}
            </span>
            {date && <time dateTime={date}>{activityFormat.format(new Date(date))}</time>}
          </button>
        </li>
      ))}
    </ul>
  );
}

export default function ChatWelcome({ settings, model, assistantStatus, voiceEnabled, liveStatus, liveAvailable,
  notices, memoryCount, conversationCount, drawerOpen, onChoosePrompt, onUpcoming, onWorkspace, onDesktop, onLive }) {
  const [overview, setOverview] = useState(emptyOverview);

  useEffect(() => {
    if (drawerOpen) return undefined;
    const controller = new AbortController();
    let revision = 0;
    const refresh = async () => {
      const requested = ++revision;
      const [tasks, calendar, health] = await Promise.allSettled([
        actionsApi.tasks(controller.signal),
        calendarApi.status(controller.signal),
        apiRequest('/api/v1/health', { signal: controller.signal, timeoutMs: 6000, skipAuthEvent: true }),
      ]);
      if (controller.signal.aborted || requested !== revision) return;
      setOverview({ tasks: tasks.value ?? null, calendar: calendar.value ?? null, health: health.value ?? null, loading: false });
    };
    void refresh();
    window.addEventListener('focus', refresh);
    return () => {
      controller.abort();
      window.removeEventListener('focus', refresh);
    };
  }, [drawerOpen]);

  const tools = [
    { icon: Compass, title: 'Web search', detail: 'Research with sources', action: () => onChoosePrompt(starterPrompts[2].prompt) },
    { icon: MousePointer2, title: 'Screen Explainer', detail: 'Point at an item to explain it', action: onDesktop },
    { icon: FolderOpen, title: 'Projects', detail: 'Open a workspace', action: () => onWorkspace('Projects') },
    { icon: Waypoints, title: 'Routines', detail: 'Run a saved workflow', action: () => onWorkspace('Routines') },
    { icon: CalendarClock, title: 'Calendar', detail: 'Find time and manage events', action: () => onWorkspace('Calendar') },
    { icon: Headphones, title: 'Live Voice', detail: liveStatus || (liveAvailable ? 'Talk with Jarvis' : 'Unavailable'), action: onLive, disabled: !liveAvailable && !liveStatus },
  ];
  const updates = notices.slice(0, 4).map(notice => ({
    id: notice.id, title: notice.title, detail: notice.lines[0]?.text, date: notice.created_at, unread: !notice.read,
  }));
  const timeline = (overview.tasks || []).slice(0, 4).map(task => ({
    id: task.id, title: task.content || task.title, detail: task.repeat === 'once' ? '' : task.repeat,
    date: task.next_run_at,
  }));
  const metrics = [
    { label: 'API', value: overview.loading ? 'Checking' : overview.health?.status === 'online' ? 'Online' : overview.health?.status === 'degraded' ? 'Degraded' : 'Unavailable', active: overview.health?.status === 'online' },
    { label: 'Database', value: overview.loading ? 'Checking' : overview.health?.modules?.database === 'operational' ? 'Ready' : 'Unavailable', active: overview.health?.modules?.database === 'operational' },
    { label: 'AI', value: settings?.ai_configured ? 'Ready' : 'Unavailable', active: settings?.ai_configured },
  ];
  const connections = [
    { icon: CalendarClock, title: 'Google Calendar', value: overview.loading ? 'Checking' : overview.calendar?.connected ? 'Connected' : overview.calendar?.available ? 'Connect' : 'Unavailable', active: overview.calendar?.connected, action: () => onWorkspace('Calendar') },
    { icon: Headphones, title: 'Live Voice', value: liveStatus || (settings?.live_voice_available ? 'Ready' : 'Unavailable'), active: Boolean(liveStatus), action: onLive, disabled: !liveAvailable && !liveStatus },
    { icon: Bell, title: 'Browser push', value: settings?.push_public_key ? 'Available' : 'Unavailable', active: Boolean(settings?.push_public_key), action: onUpcoming },
  ];

  return (
    <div className="command-center">
      <div className="command-grid">
        <Panel name="command-core" title="AI core overview" icon={Cpu}>
          <dl className="command-core-list">
            <div><Cpu size={14} aria-hidden="true" /><dt>Model</dt><dd>{model}</dd></div>
            <div><Brain size={14} aria-hidden="true" /><dt>Memory</dt><dd>{memoryCount} saved</dd></div>
            <div><Mic size={14} aria-hidden="true" /><dt>Voice output</dt><dd>{voiceEnabled ? 'On' : 'Muted'}</dd></div>
            <div><Activity size={14} aria-hidden="true" /><dt>Assistant</dt><dd>{liveStatus || assistantStatus}</dd></div>
          </dl>
        </Panel>

        <section className="command-panel command-hero" aria-labelledby="command-welcome-title">
          <img className="command-hero-art" src={reactorArtwork} alt="" />
          <div className="command-hero-copy">
            <h1 id="command-welcome-title">JARVIS</h1>
            <p>At your service.</p>
          </div>
        </section>

        <Panel name="command-feed" title="Live updates" icon={Radio}>
          <ActivityList items={updates} empty="Delivered reminders and briefings will appear here." onOpen={onUpcoming} />
          <button type="button" className="command-panel-link" onClick={onUpcoming}>View updates <ArrowUpRight size={13} aria-hidden="true" /></button>
        </Panel>

        <Panel name="command-tools" title="Capabilities" icon={Waypoints}>
          <div className="command-tool-grid">
            {tools.map(({ icon: Icon, title, detail, action, disabled }) => (
              <button type="button" className="command-tool" key={title} onClick={action} disabled={disabled}>
                <span className="command-tool-icon"><Icon size={17} aria-hidden="true" /></span>
                <span><strong>{title}</strong><small>{detail}</small></span>
              </button>
            ))}
          </div>
        </Panel>

        <Panel name="command-timeline" title="Mission timeline" icon={CalendarClock}>
          <ActivityList items={timeline} empty={overview.loading ? 'Loading tasks…' : overview.tasks ? 'No upcoming tasks.' : 'Upcoming tasks are unavailable.'} onOpen={onUpcoming} />
          <button type="button" className="command-panel-link" onClick={onUpcoming}>Open schedule <ArrowUpRight size={13} aria-hidden="true" /></button>
        </Panel>

        <Panel name="command-quick" title="Quick commands" icon={MessageSquare}>
          <div className="command-quick-list">
            {starterPrompts.map(({ icon: Icon, title, prompt }) => (
              <button type="button" key={title} onClick={() => onChoosePrompt(prompt)}>
                <Icon size={15} aria-hidden="true" /><span>{title}</span><ArrowUpRight size={13} aria-hidden="true" />
              </button>
            ))}
          </div>
        </Panel>

        <Panel name="command-monitor" title="System monitor" icon={Server}>
          <dl className="command-monitor-grid">
            {metrics.map(({ label, value, active }) => (
              <div key={label}>
                <dt>{label}</dt>
                <dd><Status active={active}>{value}</Status></dd>
              </div>
            ))}
          </dl>
        </Panel>

        <Panel name="command-memory" title="Memory insights" icon={Brain}>
          <dl className="command-memory-grid">
            <div><dt>Saved memories</dt><dd>{memoryCount}</dd></div>
            <div><dt>Conversations</dt><dd>{conversationCount}</dd></div>
          </dl>
        </Panel>

        <Panel name="command-links" title="Connections" icon={Radio}>
          <div className="command-link-grid">
            {connections.map(({ icon: Icon, title, value, active, action, disabled }) => (
              <button type="button" className="command-link-card" key={title} onClick={action} disabled={disabled}>
                <Icon size={16} aria-hidden="true" />
                <span><strong>{title}</strong><Status active={active}>{value}</Status></span>
              </button>
            ))}
          </div>
        </Panel>
      </div>
    </div>
  );
}
