import { ArrowUpRight, Bell, CalendarClock, Compass, Waypoints } from 'lucide-react';
import reactorArtwork from '../assets/jarvis-reactor.webp';

const starterPrompts = [
  { icon: Bell, tone: 'gold', title: 'Set a reminder', description: 'Get an update at a time you choose', prompt: 'Remind me in one minute to stretch.' },
  { icon: CalendarClock, tone: 'blue', title: 'Schedule a briefing', description: 'See what’s ahead each morning', prompt: 'Every weekday at 8 AM, give me a morning briefing with my upcoming reminders and three headlines.' },
  { icon: Compass, tone: 'mint', title: 'Explore the web', description: 'Get current answers and sources', prompt: 'Find three recent technology stories and link to the sources.' },
  { icon: Waypoints, tone: 'copper', title: 'Make a plan', description: 'Turn an idea into next steps', prompt: 'Help me create a simple one-week plan to start a creative side project.' },
];

export default function ChatWelcome({ onChoosePrompt }) {
  return (
    <div className="chat-welcome">
      <section className="chat-hero" aria-labelledby="welcome-title">
        <img className="chat-hero-art" src={reactorArtwork} alt="" />
        <div className="hud-frame" aria-hidden="true" />
        <div className="chat-hero-copy">
          <h1 id="welcome-title">At your<br /><em>service.</em></h1>
          <p>Give me a task, ask a question, or tell me what we’re building.</p>
        </div>
      </section>
      <h2 className="starter-title">Quick commands</h2>
      <div className="starter-grid">
        {starterPrompts.map(({ icon: Icon, tone, title, description, prompt }) => (
          <button className="starter-card" type="button" key={title} onClick={() => onChoosePrompt(prompt)}>
            <span className={`starter-icon ${tone}`}><Icon size={19} aria-hidden="true" /></span>
            <span className="starter-copy"><strong>{title}</strong><small>{description}</small></span>
            <ArrowUpRight className="starter-arrow" size={16} aria-hidden="true" />
          </button>
        ))}
      </div>
    </div>
  );
}
