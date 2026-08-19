const redTags = ['No trigger', 'No merchant fact', 'No personalization', 'Vague CTA'];
const greenTags = ['Specific benchmark', 'Real offer', 'Urgency trigger', 'Personal history'];

const bottomCards = [
  {
    title: 'Levers that work',
    body: 'Price drops, scarcity, personal history, time-limited deals, social proof, location relevance. Use these to make the message feel unmissable.',
  },
  {
    title: 'Hard constraints',
    body: 'Messages must be under 160 characters. No emojis. No ALL-CAPS words. No false urgency. The judge penalizes every violation.',
  },
  {
    title: 'What judges change',
    body: 'Judges randomize customer profiles, merchant data, and triggers. Your engine must adapt — not memorize. Static templates will score poorly.',
  },
];

export default function MessageCraft() {
  return (
    <section className="max-w-6xl mx-auto px-6 py-20">
      <p className="text-xs font-bold tracking-widest uppercase text-rose-600 mb-4">
        MESSAGE CRAFT
      </p>

      <h2 className="text-4xl md:text-5xl font-extrabold text-gray-900 mb-12 leading-tight">
        What a strong message looks like.
      </h2>

      {/* Comparison cards */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-6 mb-8">
        {/* Generic */}
        <div className="card-hover bg-white border border-gray-200 shadow-sm rounded-2xl p-6 border-l-4 border-l-rose-300">
          <h3 className="text-lg font-bold mb-4">❌ Generic</h3>

          <blockquote className="bg-gray-50 p-4 rounded-lg italic text-gray-500 mb-4">
            &ldquo;Hey! Check out this restaurant near you. Great food at great
            prices. Order now and save!&rdquo;
          </blockquote>

          <div className="flex flex-wrap gap-2">
            {redTags.map((tag) => (
              <span
                key={tag}
                className="tag-red inline-block text-xs font-semibold px-3 py-1 rounded-full bg-rose-100 text-rose-600"
              >
                {tag}
              </span>
            ))}
          </div>
        </div>

        {/* High compulsion */}
        <div className="card-hover bg-white border border-gray-200 shadow-sm rounded-2xl p-6 border-l-4 border-l-emerald-500">
          <h3 className="text-lg font-bold mb-4">✅ High compulsion</h3>

          <blockquote className="bg-emerald-50 p-4 rounded-lg italic text-gray-700 mb-4">
            &ldquo;Your favorite biryani from Meghana Foods just dropped ₹40 —
            now ₹249. You ordered it 3 times last month. Grab it before
            midnight!&rdquo;
          </blockquote>

          <div className="flex flex-wrap gap-2">
            {greenTags.map((tag) => (
              <span
                key={tag}
                className="tag-green inline-block text-xs font-semibold px-3 py-1 rounded-full bg-emerald-100 text-emerald-700"
              >
                {tag}
              </span>
            ))}
          </div>
        </div>
      </div>

      {/* Bottom detail cards */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
        {bottomCards.map((card) => (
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
    </section>
  );
}
