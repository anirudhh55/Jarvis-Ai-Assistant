import { useState } from 'react';
import { ChevronDown } from 'lucide-react';

const scoreCategories = [
  {
    dimension: 'Decision quality',
    description:
      'Does the message choose the right hook for this specific customer-merchant-trigger combination?',
  },
  {
    dimension: 'Specificity',
    description:
      'Does it reference real data points — merchant facts, customer history, actual prices — instead of generic claims?',
  },
  {
    dimension: 'Craft',
    description:
      'Is the message concise, well-phrased, and constraint-compliant? No emojis, no caps abuse, under 160 chars?',
  },
  {
    dimension: 'Adaptability',
    description:
      'When the judge changes the scenario, does the engine produce a meaningfully different and relevant message?',
  },
];

const judgingCriteria = [
  {
    title: 'Decision Quality',
    description:
      'The judge evaluates whether your message selects the most compelling angle. A price drop for a price-sensitive customer should lead with savings, not brand story.',
  },
  {
    title: 'Specificity Score',
    description:
      "References to '₹249 biryani' score higher than 'great food'. Named items, real prices, and actual behavior signals all increase this score.",
  },
  {
    title: 'Craft Assessment',
    description:
      'Grammar, length compliance, tone consistency. Messages that violate constraints (emoji, ALL-CAPS, over 160 chars) receive automatic penalties.',
  },
  {
    title: 'Adaptability Test',
    description:
      'The judge re-runs your engine with modified inputs. If it produces the same message regardless of context changes, adaptability scores drop.',
  },
];

const simulatorBullets = [
  'Randomizes customer profiles and triggers',
  'Scores each dimension independently',
  'Provides detailed feedback per message',
  'Runs 20 scenarios in under 30 seconds',
];

function TerminalDots() {
  return (
    <div className="flex items-center gap-2 mb-4">
      <div className="w-3 h-3 rounded-full" style={{ backgroundColor: '#ff5f57' }} />
      <div className="w-3 h-3 rounded-full" style={{ backgroundColor: '#febc2e' }} />
      <div className="w-3 h-3 rounded-full" style={{ backgroundColor: '#28c840' }} />
    </div>
  );
}

export default function Scoring() {
  const [isOpen, setIsOpen] = useState(false);

  return (
    <section className="max-w-6xl mx-auto px-6 py-20">
      {/* Section label */}
      <p className="text-xs font-bold tracking-widest uppercase text-rose-600 mb-4">
        HOW SCORING WORKS
      </p>

      {/* Heading */}
      <h2 className="text-4xl md:text-5xl font-extrabold text-gray-900 mb-12 leading-tight">
        Our AI scores decisions, not just writing style.
      </h2>

      {/* Score cards */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-6 mb-12">
        {scoreCategories.map((cat) => (
          <div
            key={cat.dimension}
            className="bg-white border border-gray-200 shadow-sm rounded-2xl p-6"
          >
            <div className="text-5xl font-black">
              <span className="text-gray-300">/</span>
              <span className="text-gray-900">10</span>
            </div>
            <p className="text-base font-bold text-gray-900 mt-3 mb-2">{cat.dimension}</p>
            <p className="text-sm text-gray-500 leading-relaxed">{cat.description}</p>
          </div>
        ))}
      </div>

      {/* Judge Simulator */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-8 mb-12 items-center">
        {/* Left – explanatory text */}
        <div>
          <h3 className="text-2xl font-bold text-gray-900 mb-4">Test before you submit</h3>
          <p className="text-gray-600 leading-relaxed mb-4">
            Run the judge simulator locally to see how your engine performs across randomized
            scenarios. It tests all four scoring dimensions and gives you a detailed breakdown.
          </p>
          <ul className="space-y-2">
            {simulatorBullets.map((item) => (
              <li key={item} className="flex items-start gap-2 text-gray-600 text-sm">
                <span className="mt-1.5 w-1.5 h-1.5 rounded-full bg-rose-600 shrink-0" />
                {item}
              </li>
            ))}
          </ul>
        </div>

        {/* Right – terminal */}
        <div className="bg-gray-900 rounded-2xl p-6 font-mono text-sm">
          <TerminalDots />
          <p className="text-gray-400 font-bold mb-3">RUN JUDGE SIMULATOR</p>
          <p>
            <span className="text-gray-500">$ </span>
            <span className="text-emerald-400">python judge_simulator.py</span>
          </p>
          <p className="text-gray-400 mt-3">Running 20 randomized scenarios...</p>
          <div className="mt-3 space-y-1">
            <p className="text-gray-400">
              Scenario 1/20: <span className="text-green-400">✓ Score 8.4/10</span>
            </p>
            <p className="text-gray-400">
              Scenario 2/20: <span className="text-green-400">✓ Score 7.9/10</span>
            </p>
            <p className="text-gray-400">
              Scenario 3/20: <span className="text-green-400">✓ Score 9.1/10</span>
            </p>
            <p className="text-gray-400">...</p>
          </div>
          <div className="mt-4 pt-3 border-t border-gray-700">
            <p className="text-gray-400">
              Overall: <span className="text-green-400">8.2/10</span>
            </p>
            <p className="text-gray-400">
              Decision: <span className="text-green-400">8.5</span> | Specificity:{' '}
              <span className="text-green-400">8.0</span> | Craft:{' '}
              <span className="text-green-400">8.4</span> | Adapt:{' '}
              <span className="text-green-400">7.9</span>
            </p>
          </div>
        </div>
      </div>

      {/* Accordion */}
      <div>
        <button
          type="button"
          onClick={() => setIsOpen(!isOpen)}
          className="w-full bg-white border border-gray-200 rounded-2xl p-5 cursor-pointer flex items-center justify-between"
        >
          <span className="text-lg font-bold text-gray-900">Read judging guidance</span>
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
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6 mt-6">
            {judgingCriteria.map((item) => (
              <div key={item.title} className="bg-[#f3f2ee] rounded-xl p-5">
                <p className="text-sm font-bold text-gray-900 mb-2">{item.title}</p>
                <p className="text-sm text-gray-500 leading-relaxed">{item.description}</p>
              </div>
            ))}
          </div>
        </div>
      </div>
    </section>
  );
}
