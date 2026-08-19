import { useState } from 'react';
import { ChevronDown } from 'lucide-react';

function TerminalDots() {
  return (
    <div className="flex items-center gap-2 mb-4">
      <div className="w-3 h-3 rounded-full" style={{ backgroundColor: '#ff5f57' }} />
      <div className="w-3 h-3 rounded-full" style={{ backgroundColor: '#febc2e' }} />
      <div className="w-3 h-3 rounded-full" style={{ backgroundColor: '#28c840' }} />
    </div>
  );
}

const testingSteps = [
  { step: 1, title: 'Submit URL', description: 'Register your public endpoint via the submission form' },
  { step: 2, title: 'Health check', description: 'We verify your URL is reachable and returns valid JSON' },
  { step: 3, title: 'Randomized tests', description: 'Judge runs 50 randomized scenarios against your bot' },
  { step: 4, title: 'Scoring', description: 'Each response is scored across all four dimensions' },
  { step: 5, title: 'Results', description: 'Detailed scorecard with per-scenario breakdown' },
];

const technicalConstraints = [
  "Response must be valid JSON with a 'message' field",
  'Message must be under 160 characters',
  'No emojis allowed',
  'No ALL-CAPS words (except acronyms)',
  'Response time under 5 seconds',
  'HTTPS endpoint required',
];

const deploymentNotes = [
  { text: 'Use ngrok for local testing:', code: 'ngrok http 8000' },
  { text: 'Deploy to any cloud provider (Render, Railway, Fly.io recommended)', code: null },
  { text: 'Ensure your endpoint handles concurrent requests', code: null },
  { text: 'Test with the judge_simulator.py before submitting', code: null },
];

function Accordion({ title, isOpen, onToggle, children }) {
  return (
    <div>
      <button
        type="button"
        onClick={onToggle}
        className="w-full bg-white border border-gray-200 rounded-2xl p-5 cursor-pointer flex items-center justify-between"
      >
        <span className="text-lg font-bold text-gray-900">{title}</span>
        <ChevronDown
          className="w-5 h-5 text-gray-400 transition-transform duration-300"
          style={{ transform: isOpen ? 'rotate(180deg)' : 'rotate(0deg)' }}
        />
      </button>
      <div
        className="overflow-hidden transition-all duration-500 ease-in-out"
        style={{
          maxHeight: isOpen ? '600px' : '0px',
          opacity: isOpen ? 1 : 0,
        }}
      >
        <div className="mt-6">{children}</div>
      </div>
    </div>
  );
}

export default function TestingSetup() {
  const [openAccordion, setOpenAccordion] = useState(null);

  const toggle = (idx) => setOpenAccordion(openAccordion === idx ? null : idx);

  return (
    <section className="max-w-6xl mx-auto px-6 py-20">
      {/* Section label */}
      <p className="text-xs font-bold tracking-widest uppercase text-rose-600 mb-4">
        TESTING SETUP
      </p>

      {/* Heading */}
      <h2 className="text-4xl md:text-5xl font-extrabold text-gray-900 mb-12 leading-tight">
        Submit one public bot URL for evaluation.
      </h2>

      {/* Terminal – curl request */}
      <div className="bg-gray-900 rounded-2xl p-6 font-mono text-sm">
        <TerminalDots />
        <p className="text-gray-400 font-bold mb-3">POST REQUEST FORMAT</p>
        <div>
          <span className="text-gray-500">$ </span>
          <span className="text-emerald-400">curl -X POST</span>
          <span className="text-amber-300"> https://your-bot-url.com/generate</span>
          <span className="text-gray-400"> \</span>
        </div>
        <div className="pl-4">
          <span className="text-gray-400">-H </span>
          <span className="text-amber-300">&quot;Content-Type: application/json&quot;</span>
          <span className="text-gray-400"> \</span>
        </div>
        <div className="pl-4">
          <span className="text-gray-400">-d </span>
          <span className="text-amber-300">&apos;{'{'}</span>
        </div>
        {/* merchant object */}
        <div className="pl-8">
          <span className="text-blue-400">&quot;merchant&quot;</span>
          <span className="text-gray-400">: {'{'}</span>
        </div>
        <div className="pl-12">
          <span className="text-blue-400">&quot;name&quot;</span>
          <span className="text-gray-400">: </span>
          <span className="text-amber-300">&quot;Meghana Foods&quot;</span>
          <span className="text-gray-400">,</span>
        </div>
        <div className="pl-12">
          <span className="text-blue-400">&quot;category&quot;</span>
          <span className="text-gray-400">: </span>
          <span className="text-amber-300">&quot;restaurant&quot;</span>
          <span className="text-gray-400">,</span>
        </div>
        <div className="pl-12">
          <span className="text-blue-400">&quot;rating&quot;</span>
          <span className="text-gray-400">: </span>
          <span className="text-purple-400">4.5</span>
          <span className="text-gray-400">,</span>
        </div>
        <div className="pl-12">
          <span className="text-blue-400">&quot;price_range&quot;</span>
          <span className="text-gray-400">: </span>
          <span className="text-amber-300">&quot;₹200-400&quot;</span>
          <span className="text-gray-400">,</span>
        </div>
        <div className="pl-12">
          <span className="text-blue-400">&quot;popular_items&quot;</span>
          <span className="text-gray-400">: [</span>
          <span className="text-amber-300">&quot;Biryani&quot;</span>
          <span className="text-gray-400">, </span>
          <span className="text-amber-300">&quot;Butter Chicken&quot;</span>
          <span className="text-gray-400">]</span>
        </div>
        <div className="pl-8">
          <span className="text-gray-400">{'}'},</span>
        </div>
        {/* customer object */}
        <div className="pl-8">
          <span className="text-blue-400">&quot;customer&quot;</span>
          <span className="text-gray-400">: {'{'}</span>
        </div>
        <div className="pl-12">
          <span className="text-blue-400">&quot;visit_count&quot;</span>
          <span className="text-gray-400">: </span>
          <span className="text-purple-400">12</span>
          <span className="text-gray-400">,</span>
        </div>
        <div className="pl-12">
          <span className="text-blue-400">&quot;avg_spend&quot;</span>
          <span className="text-gray-400">: </span>
          <span className="text-purple-400">350</span>
          <span className="text-gray-400">,</span>
        </div>
        <div className="pl-12">
          <span className="text-blue-400">&quot;last_visit_days&quot;</span>
          <span className="text-gray-400">: </span>
          <span className="text-purple-400">14</span>
          <span className="text-gray-400">,</span>
        </div>
        <div className="pl-12">
          <span className="text-blue-400">&quot;preferred_items&quot;</span>
          <span className="text-gray-400">: [</span>
          <span className="text-amber-300">&quot;Biryani&quot;</span>
          <span className="text-gray-400">]</span>
        </div>
        <div className="pl-8">
          <span className="text-gray-400">{'}'},</span>
        </div>
        {/* trigger object */}
        <div className="pl-8">
          <span className="text-blue-400">&quot;trigger&quot;</span>
          <span className="text-gray-400">: {'{'}</span>
        </div>
        <div className="pl-12">
          <span className="text-blue-400">&quot;type&quot;</span>
          <span className="text-gray-400">: </span>
          <span className="text-amber-300">&quot;price_drop&quot;</span>
          <span className="text-gray-400">,</span>
        </div>
        <div className="pl-12">
          <span className="text-blue-400">&quot;details&quot;</span>
          <span className="text-gray-400">: </span>
          <span className="text-amber-300">&quot;Biryani dropped from ₹289 to ₹249&quot;</span>
        </div>
        <div className="pl-8">
          <span className="text-gray-400">{'}'}</span>
        </div>
        <div className="pl-4">
          <span className="text-amber-300">{'}'}&apos;</span>
        </div>
      </div>

      {/* Accordions */}
      <div className="space-y-4 mt-8">
        {/* Accordion 1 – Testing flow */}
        <Accordion
          title="See full testing flow"
          isOpen={openAccordion === 0}
          onToggle={() => toggle(0)}
        >
          <div className="grid grid-cols-1 md:grid-cols-5 gap-4">
            {testingSteps.map((s, idx) => (
              <div key={s.step} className="flex items-center">
                <div className="bg-[#f3f2ee] rounded-xl p-4 text-center flex-1">
                  <p className="text-xs font-bold text-rose-600 mb-2">Step {s.step}</p>
                  <p className="text-sm font-bold text-gray-900 mb-1">{s.title}</p>
                  <p className="text-xs text-gray-500">{s.description}</p>
                </div>
                {idx < testingSteps.length - 1 && (
                  <span className="hidden md:flex items-center text-gray-300 text-xl font-bold px-1 shrink-0">
                    →
                  </span>
                )}
              </div>
            ))}
          </div>
        </Accordion>

        {/* Accordion 2 – Technical constraints */}
        <Accordion
          title="See technical constraints"
          isOpen={openAccordion === 1}
          onToggle={() => toggle(1)}
        >
          <ul className="space-y-3 pl-1">
            {technicalConstraints.map((item) => (
              <li key={item} className="flex items-start gap-2 text-sm text-gray-600 leading-relaxed">
                <span className="mt-1.5 w-1.5 h-1.5 rounded-full bg-rose-600 shrink-0" />
                {item}
              </li>
            ))}
          </ul>
        </Accordion>

        {/* Accordion 3 – Deployment notes */}
        <Accordion
          title="See deployment and local test notes"
          isOpen={openAccordion === 2}
          onToggle={() => toggle(2)}
        >
          <ul className="space-y-3 pl-1">
            {deploymentNotes.map((item) => (
              <li key={item.text} className="flex items-start gap-2 text-sm text-gray-600 leading-relaxed">
                <span className="mt-1.5 w-1.5 h-1.5 rounded-full bg-rose-600 shrink-0" />
                <span>
                  {item.text}
                  {item.code && (
                    <code className="ml-1 bg-gray-100 text-gray-800 px-2 py-0.5 rounded text-xs font-mono">
                      {item.code}
                    </code>
                  )}
                </span>
              </li>
            ))}
          </ul>
        </Accordion>
      </div>
    </section>
  );
}
