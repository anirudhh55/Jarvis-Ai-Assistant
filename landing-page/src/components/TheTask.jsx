import { Layers, Store, Zap, User } from 'lucide-react';

const infoCards = [
  {
    title: 'What Vera is',
    body: 'Vera is an AI-powered customer engagement platform that sends personalized push notifications to drive repeat purchases and retention at scale.',
  },
  {
    title: 'What you build',
    body: 'A message generation engine that takes structured context about a customer, merchant, and trigger event — and outputs a high-compulsion notification.',
  },
  {
    title: 'What strong entries do',
    body: 'They make sharp decisions about what to emphasize, craft messages that feel personally relevant, and consistently beat generic templates on specificity.',
  },
];

const contextCards = [
  {
    number: '01',
    title: 'Category',
    description:
      'The vertical the merchant belongs to — like food, beauty, or fitness. This drives tone and what hooks resonate.',
    icon: Layers,
  },
  {
    number: '02',
    title: 'Merchant',
    description:
      'Key facts about the business — ratings, price range, popular items, location. Your engine should weave these into messages.',
    icon: Store,
  },
  {
    number: '03',
    title: 'Trigger',
    description:
      'The event that initiated the notification — an abandoned cart, a lapsed visit, a price drop. This determines urgency and framing.',
    icon: Zap,
  },
  {
    number: '04',
    title: 'Customer',
    description:
      'Past behavior signals — visit frequency, average spend, preferences. Personalization comes from reading these signals well.',
    icon: User,
  },
];

export default function TheTask() {
  return (
    <section className="max-w-6xl mx-auto px-6 py-20">
      <p className="text-xs font-bold tracking-widest uppercase text-rose-600 mb-4">
        THE TASK
      </p>

      <h2 className="text-4xl md:text-5xl font-extrabold text-gray-900 mb-12 leading-tight">
        Build the message engine behind Vera.
      </h2>

      {/* Row 1 — Info cards */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-6 mb-8">
        {infoCards.map((card) => (
          <div
            key={card.title}
            className="card-hover bg-white border border-gray-200 shadow-sm rounded-2xl p-6"
          >
            <h3 className="text-lg font-bold text-gray-900 mb-3">
              {card.title}
            </h3>
            <p className="text-sm text-gray-600 leading-relaxed">
              {card.body}
            </p>
          </div>
        ))}
      </div>

      {/* Row 2 — Context detail cards */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        {contextCards.map((card) => {
          const Icon = card.icon;
          return (
            <div
              key={card.number}
              className="card-hover relative bg-[#f3f2ee] rounded-2xl p-5"
            >
              <Icon className="absolute top-5 right-5 text-gray-300" size={28} />

              <p className="text-xs font-bold text-rose-600 mb-2">
                {card.number}
              </p>
              <h4 className="text-base font-bold text-gray-900 mb-2">
                {card.title}
              </h4>
              <p className="text-sm text-gray-500 leading-relaxed">
                {card.description}
              </p>
            </div>
          );
        })}
      </div>
    </section>
  );
}
