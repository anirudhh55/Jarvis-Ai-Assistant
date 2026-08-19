import { useState } from 'react';
import { Download, Code, Globe, Send, ChevronDown } from 'lucide-react';

const steps = [
  {
    num: '01',
    icon: Download,
    title: 'Download pack',
    description:
      'Get the starter dataset, example inputs, and the judge simulator from our GitHub repository.',
  },
  {
    num: '02',
    icon: Code,
    title: 'Build engine',
    description:
      'Create your message generation engine. Use any language or framework — we only call your HTTP endpoint.',
  },
  {
    num: '03',
    icon: Globe,
    title: 'Set URL',
    description:
      'Deploy your bot to a public HTTPS URL. Test it locally first with ngrok, then deploy to your preferred cloud.',
  },
  {
    num: '04',
    icon: Send,
    title: 'Submit entry',
    description:
      'Fill out the submission form with your team details and bot URL. The judge runs automatically.',
  },
];

const faqs = [
  {
    question: 'What programming language should I use?',
    answer:
      "Any language works. We only communicate with your bot via HTTP. Python, Node.js, Go, Rust — whatever you're fastest with. The only requirement is a public HTTPS endpoint that accepts POST and returns JSON.",
  },
  {
    question: 'Can I use LLMs like GPT-4 or Claude?',
    answer:
      'Yes, you can use any AI model or approach. LLM-based solutions, rule-based engines, hybrid approaches — all are welcome. What matters is the quality of the output, not the method.',
  },
  {
    question: 'How many submissions can I make?',
    answer:
      'You can submit as many times as you want during the challenge period. Each submission triggers a new evaluation. Only your best score counts toward the final ranking.',
  },
  {
    question: 'What happens after the submission deadline?',
    answer:
      'We run a final evaluation round with a fresh set of randomized scenarios that no one has seen. This prevents overfitting to the public test set. Top teams are invited to present their approach.',
  },
  {
    question: 'Is there a team size limit?',
    answer:
      'Teams can have 1-4 members. Solo participation is allowed. All team members must be registered on the platform before the submission deadline.',
  },
  {
    question: 'How is the final ranking determined?',
    answer:
      'The final score is a weighted average: Decision Quality (30%), Specificity (25%), Craft (25%), Adaptability (20%). Ties are broken by average response latency — faster is better.',
  },
];

export default function Submission() {
  const [openFaq, setOpenFaq] = useState(null);

  const toggleFaq = (index) => {
    setOpenFaq(openFaq === index ? null : index);
  };

  return (
    <>
      <section className="max-w-6xl mx-auto px-6 py-20">
        <p className="text-xs font-bold tracking-widest uppercase text-rose-600 mb-4">
          OPEN SUBMISSIONS
        </p>
        <h2 className="text-4xl md:text-5xl font-extrabold text-gray-900 mb-12 leading-tight">
          Start your challenge journey in 4 steps.
        </h2>

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6 mb-12">
          {steps.map((step) => {
            const Icon = step.icon;
            return (
              <div
                key={step.num}
                className="card-hover bg-white border border-gray-200 shadow-sm rounded-2xl p-6"
              >
                <p className="text-xs font-bold text-rose-600 mb-3">{step.num}</p>
                <div className="bg-emerald-50 p-2.5 rounded-xl inline-flex mb-4">
                  <Icon className="w-10 h-10 text-[#0a3622]" />
                </div>
                <h3 className="text-lg font-bold text-gray-900 mb-2">{step.title}</h3>
                <p className="text-sm text-gray-500 leading-relaxed">{step.description}</p>
              </div>
            );
          })}
        </div>

        <div className="text-center mb-20">
          <button className="bg-[#0a3622] hover:bg-[#0d5a3a] text-white font-bold text-lg px-10 py-4 rounded-full transition-all duration-300 shadow-lg hover:shadow-xl hover:scale-105 inline-flex items-center gap-2">
            Start journey →
          </button>
        </div>
      </section>

      <section className="max-w-6xl mx-auto px-6 py-20">
        <h2 className="text-3xl font-extrabold text-gray-900 mb-8">
          Straight answers before you submit.
        </h2>

        <div className="space-y-3 mb-8">
          {faqs.map((faq, index) => {
            const isOpen = openFaq === index;
            return (
              <div
                key={index}
                className="bg-white border border-gray-200 rounded-2xl overflow-hidden"
              >
                <button
                  onClick={() => toggleFaq(index)}
                  className="w-full p-5 flex items-center justify-between cursor-pointer text-left"
                >
                  <span className="text-base font-semibold text-gray-900">
                    {faq.question}
                  </span>
                  <ChevronDown
                    className={`w-5 h-5 text-gray-400 shrink-0 ml-4 transition-transform duration-300 ${
                      isOpen ? 'rotate-180' : ''
                    }`}
                  />
                </button>
                <div
                  className="overflow-hidden transition-all duration-300"
                  style={{ maxHeight: isOpen ? '200px' : '0px' }}
                >
                  <p className="px-5 pb-5 text-sm text-gray-600 leading-relaxed">
                    {faq.answer}
                  </p>
                </div>
              </div>
            );
          })}
        </div>

        <footer className="text-center py-12 border-t border-gray-200 mt-12">
          <p className="text-sm text-gray-400">Built for the Vera AI Challenge</p>
          <p className="text-xs text-gray-300 mt-2">© 2026 All rights reserved.</p>
        </footer>
      </section>
    </>
  );
}
