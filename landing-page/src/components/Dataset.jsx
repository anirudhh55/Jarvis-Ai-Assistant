function TerminalDots() {
  return (
    <div className="flex items-center gap-2 mb-4">
      <div className="w-3 h-3 rounded-full" style={{ backgroundColor: '#ff5f57' }} />
      <div className="w-3 h-3 rounded-full" style={{ backgroundColor: '#febc2e' }} />
      <div className="w-3 h-3 rounded-full" style={{ backgroundColor: '#28c840' }} />
    </div>
  );
}

const submissionItems = [
  {
    title: 'Public bot URL',
    description: 'A single HTTPS endpoint that accepts POST requests',
  },
  {
    title: 'Response format',
    description: "JSON with 'message' field containing the notification text",
  },
  {
    title: 'Latency requirement',
    description: 'Response within 5 seconds per request',
  },
  {
    title: 'Team details',
    description: 'Team name, members, and brief approach description',
  },
];

export default function Dataset() {
  return (
    <section className="max-w-6xl mx-auto px-6 py-20">
      {/* Section label */}
      <p className="text-xs font-bold tracking-widest uppercase text-rose-600 mb-4">DATASET</p>

      {/* Heading */}
      <h2 className="text-4xl md:text-5xl font-extrabold text-gray-900 mb-12 leading-tight">
        Every team starts from the same base data.
      </h2>

      {/* 2-column layout */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
        {/* Left – terminal (col-span-2) */}
        <div className="lg:col-span-2 bg-gray-900 rounded-2xl p-6 font-mono text-sm">
          <TerminalDots />
          <p className="text-gray-400 font-bold mb-3">STARTER PACKAGE</p>
          <div className="text-gray-400 space-y-0.5">
            <p>
              <span className="text-white">magicpin-ai-challenge/</span>
            </p>
            <p>
              ├── <span className="text-white">dataset/</span>
            </p>
            <p>
              │   ├── <span className="text-white">merchants.json</span>
              {'          '}
              <span className="text-green-400"># 500 merchant profiles</span>
            </p>
            <p>
              │   ├── <span className="text-white">customers.json</span>
              {'          '}
              <span className="text-green-400"># 1000 customer records</span>
            </p>
            <p>
              │   ├── <span className="text-white">triggers.json</span>
              {'            '}
              <span className="text-green-400"># 50 trigger templates</span>
            </p>
            <p>
              │   └── <span className="text-white">categories.json</span>
              {'         '}
              <span className="text-green-400"># 12 category definitions</span>
            </p>
            <p>
              ├── <span className="text-white">examples/</span>
            </p>
            <p>
              │   ├── <span className="text-white">sample_input.json</span>
              {'        '}
              <span className="text-green-400"># Example API request</span>
            </p>
            <p>
              │   └── <span className="text-white">sample_output.json</span>
              {'       '}
              <span className="text-green-400"># Expected response format</span>
            </p>
            <p>
              ├── <span className="text-white">judge_simulator.py</span>
              {'          '}
              <span className="text-green-400"># Local scoring tool</span>
            </p>
            <p>
              ├── <span className="text-white">requirements.txt</span>
            </p>
            <p>
              └── <span className="text-white">README.md</span>
            </p>
          </div>
        </div>

        {/* Right – submission card */}
        <div className="bg-white border border-gray-200 shadow-sm rounded-2xl p-6">
          <h3 className="text-lg font-bold text-gray-900 mb-6">What you submit</h3>
          <div className="space-y-0">
            {submissionItems.map((item, idx) => (
              <div
                key={item.title}
                className={
                  idx < submissionItems.length - 1
                    ? 'border-b border-gray-100 pb-4 mb-4'
                    : ''
                }
              >
                <p className="text-sm font-bold text-gray-900 mb-1">{item.title}</p>
                <p className="text-sm text-gray-500">{item.description}</p>
              </div>
            ))}
          </div>
        </div>
      </div>
    </section>
  );
}
