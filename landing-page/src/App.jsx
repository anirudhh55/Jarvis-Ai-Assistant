import TheTask from './components/TheTask'
import MessageCraft from './components/MessageCraft'
import Scoring from './components/Scoring'
import Dataset from './components/Dataset'
import TestingSetup from './components/TestingSetup'
import Submission from './components/Submission'

function App() {
  return (
    <div className="min-h-screen bg-[#f9f9f6]">
      {/* Hero / Navigation */}
      <header className="max-w-6xl mx-auto px-6 py-8 flex items-center justify-between">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 bg-[#0a3622] rounded-xl flex items-center justify-center">
            <span className="text-white font-bold text-lg">V</span>
          </div>
          <span className="text-xl font-bold text-gray-900 tracking-tight">Vera AI Challenge</span>
        </div>
        <nav className="hidden md:flex items-center gap-8">
          <a href="#task" className="text-sm font-medium text-gray-600 hover:text-gray-900 transition-colors">The Task</a>
          <a href="#scoring" className="text-sm font-medium text-gray-600 hover:text-gray-900 transition-colors">Scoring</a>
          <a href="#dataset" className="text-sm font-medium text-gray-600 hover:text-gray-900 transition-colors">Dataset</a>
          <a href="#submit" className="text-sm font-medium text-gray-600 hover:text-gray-900 transition-colors">Submit</a>
          <a
            href="#submit"
            className="bg-[#0a3622] text-white text-sm font-semibold px-5 py-2.5 rounded-full hover:bg-[#0d5a3a] transition-all duration-300 hover:shadow-lg"
          >
            Start challenge
          </a>
        </nav>
      </header>

      {/* Hero Section */}
      <section className="max-w-6xl mx-auto px-6 pt-16 pb-24 text-center">
        <div className="inline-flex items-center gap-2 bg-white border border-gray-200 rounded-full px-4 py-2 mb-8 shadow-sm">
          <span className="w-2 h-2 bg-green-500 rounded-full animate-pulse"></span>
          <span className="text-xs font-semibold text-gray-600">Submissions Open</span>
        </div>
        <h1 className="text-5xl md:text-7xl font-extrabold text-gray-900 leading-tight mb-6 tracking-tight">
          The AI Messaging
          <br />
          <span className="bg-gradient-to-r from-[#0a3622] to-emerald-600 bg-clip-text text-transparent">
            Challenge
          </span>
        </h1>
        <p className="text-lg md:text-xl text-gray-500 max-w-2xl mx-auto mb-10 leading-relaxed">
          Build an intelligent message engine that crafts high-compulsion notifications.
          Compete on decision quality, specificity, and craft.
        </p>
        <div className="flex flex-col sm:flex-row items-center justify-center gap-4">
          <a
            href="#submit"
            className="bg-[#0a3622] text-white font-bold text-base px-8 py-4 rounded-full hover:bg-[#0d5a3a] transition-all duration-300 shadow-lg hover:shadow-xl hover:scale-105 inline-flex items-center gap-2"
          >
            Start your journey
            <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth="2.5">
              <path strokeLinecap="round" strokeLinejoin="round" d="M13 7l5 5m0 0l-5 5m5-5H6" />
            </svg>
          </a>
          <a
            href="#task"
            className="text-gray-600 font-semibold text-base px-8 py-4 rounded-full border border-gray-200 hover:border-gray-300 hover:bg-white transition-all duration-300 inline-flex items-center gap-2"
          >
            Learn more
          </a>
        </div>
      </section>

      {/* Divider */}
      <div className="max-w-6xl mx-auto px-6">
        <div className="border-t border-gray-200"></div>
      </div>

      {/* Sections */}
      <div id="task">
        <TheTask />
      </div>

      <div className="max-w-6xl mx-auto px-6">
        <div className="border-t border-gray-200"></div>
      </div>

      <MessageCraft />

      <div className="max-w-6xl mx-auto px-6">
        <div className="border-t border-gray-200"></div>
      </div>

      <div id="scoring">
        <Scoring />
      </div>

      <div className="max-w-6xl mx-auto px-6">
        <div className="border-t border-gray-200"></div>
      </div>

      <div id="dataset">
        <Dataset />
      </div>

      <div className="max-w-6xl mx-auto px-6">
        <div className="border-t border-gray-200"></div>
      </div>

      <TestingSetup />

      <div className="max-w-6xl mx-auto px-6">
        <div className="border-t border-gray-200"></div>
      </div>

      <div id="submit">
        <Submission />
      </div>
    </div>
  )
}

export default App
