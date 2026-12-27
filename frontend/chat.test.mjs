import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { after, before, test } from 'node:test'
import { createServer } from 'vite'

let vite
let chat
let voice
let workspace
let desktop
let screenGuide
let lexicon
const originalFetch = globalThis.fetch
const originalWindow = globalThis.window

before(async () => {
  vite = await createServer({ server: { middlewareMode: true }, appType: 'custom' })
  chat = await vite.ssrLoadModule('/src/chatApi.js')
  voice = await vite.ssrLoadModule('/src/services/voice.js')
  workspace = await vite.ssrLoadModule('/src/services/workspaceActions.js')
  desktop = await vite.ssrLoadModule('/src/services/desktopClient.js')
  screenGuide = await vite.ssrLoadModule('/src/services/screenGuide.js')
  lexicon = await vite.ssrLoadModule('/src/services/screenLexicon.js')
})

after(async () => {
  globalThis.fetch = originalFetch
  globalThis.window = originalWindow
  await vite?.close()
})

function streamed(events) {
  return new Response(
    events.map(event => `data: ${JSON.stringify(event)}\n\n`).join('') + 'data: [DONE]\n\n',
    { headers: { 'content-type': 'text/event-stream' } }
  )
}

test('desktop loopback stream receives pointer events split across packets', async () => {
  const encoder = new TextEncoder()
  globalThis.fetch = async (url, options) => {
    assert.equal(url, 'http://127.0.0.1:8736/events')
    assert.equal(options.targetAddressSpace, 'loopback')
    assert.equal(options.headers['X-Jarvis-Session'], 'paired-session')
    return new Response(new ReadableStream({ start(controller) {
      controller.enqueue(encoder.encode('{"kind":"hot'))
      controller.enqueue(encoder.encode('key","target":"sample"}\n{"kind":"stopped"}\n'))
      controller.close()
    } }))
  }
  const events = []
  await desktop.readDesktopEvents('paired-session', event => events.push(event), new AbortController().signal)
  assert.deepEqual(events, [{ kind: 'hotkey', target: 'sample' }, { kind: 'stopped' }])
})

test('opening an installed companion waits for loopback and pairs without a code', async () => {
  let attempts = 0
  globalThis.fetch = async (url, options) => {
    assert.equal(url, 'http://127.0.0.1:8736/session')
    assert.equal(options.method, 'POST')
    assert.equal(options.headers.Authorization, undefined)
    if (++attempts === 1) throw new TypeError('Connection refused')
    return new Response(JSON.stringify({ session: 'approved-session' }), { status: 201 })
  }
  assert.equal(await desktop.openDesktopShare('', new AbortController().signal, 1500), 'approved-session')
  assert.equal(attempts, 2)

  globalThis.fetch = async () => {
    attempts += 1
    return new Response(JSON.stringify({ detail: 'Approval declined' }), { status: 403 })
  }
  await assert.rejects(desktop.openDesktopShare('', new AbortController().signal, 1500), { status: 403 })
  assert.equal(attempts, 3)
})

test('screen speech starts with a streamed sentence and keeps the remainder', () => {
  assert.equal(screenGuide.speechChunk('Track Changes records edits'), 0)
  assert.equal(screenGuide.speechChunk('Version 2.5 handles the file. Turn it on'), 'Version 2.5 handles the file.'.length)
  assert.equal(screenGuide.speechChunk('It opens your saved bookmarks.'), 'It opens your saved bookmarks.'.length)
  assert.equal(screenGuide.speechChunk('This applies in the U.S.'), 0)
  assert.equal(screenGuide.speechChunk('Turn it on when collaborating.', true), 'Turn it on when collaborating.'.length)
  assert.equal(screenGuide.specificControl({ name: 'Track Changes', role: 'toggle button' }), true)
  assert.equal(screenGuide.specificControl({ name: 'More', role: 'button' }), false)
})

test('known words get an immediate definition and ambiguous or Hinglish inputs use contextual fallback', () => {
  const data = JSON.parse(readFileSync(new URL('./public/screen-words.json', import.meta.url), 'utf-8'))
  assert.match(data.license, /Princeton University/)
  assert.match(lexicon.localScreenMeaning('Heuristic', false, data.definitions), /practical shortcut/)
  assert.equal(lexicon.localScreenMeaning('bark', false, data.definitions), '')
  assert.equal(lexicon.localScreenMeaning('heuristic', true, data.definitions), '')
  assert.equal(lexicon.localScreenMeaning('a heuristic', false, data.definitions), '')
})

test('repeated images reuse the same identity even when the pointer marker changes', async () => {
  const first = await screenGuide.visualMeaningKey('frame one', 'flash', false, 'same-photo')
  const second = await screenGuide.visualMeaningKey('frame two', 'flash', false, 'same-photo')
  assert.equal(first, second)
  assert.notEqual(first, await screenGuide.visualMeaningKey('frame two', 'flash', false, 'updated-photo'))
  assert.notEqual(first, await screenGuide.visualMeaningKey('frame two', 'flash', true, 'same-photo'))
})

test('screen explainer requests a meaning for a selection and treats control help as evidence', async () => {
  const requests = []
  globalThis.fetch = async (_url, options) => {
    requests.push(JSON.parse(options.body))
    return streamed([{ choices: [{ delta: { content: 'A paradigm is a framework for thinking about a subject.' } }] }])
  }
  const show = []
  const text = await screenGuide.describeScreen({ selectedText: 'paradigm', isSelection: true, onText: partial => show.push(partial) })
  assert.match(text, /framework/)
  assert.equal(show[0], text)
  assert.equal(requests[0].prefer_fast, true)
  assert.match(requests[0].messages[1].content, /meaning.*paradigm/)
  assert.match(requests[0].messages[0].content, /never with just the label/)
  await screenGuide.describeScreen({ control: { name: 'Track Changes', help: 'Track changes in this document' }, onText: () => {} })
  assert.match(requests[1].messages[1].content, /Track changes in this document/)
  assert.notEqual(screenGuide.meaningKey({ selectedText: 'sync', hinglish: false }), screenGuide.meaningKey({ selectedText: 'sync', hinglish: true }))
})

test('screen explainer suppresses a bare label and retries for an explanation', async () => {
  const parts = []
  let attempts = 0
  globalThis.fetch = async () => streamed([{ choices: [{ delta: { content: ++attempts === 1 ? 'Track Changes.' : 'It marks edits so someone else can review them.' } }] }])
  const meaning = await screenGuide.describeScreen({ control: { name: 'Track Changes' }, onText: text => parts.push(text) })
  assert.equal(attempts, 2)
  assert.deepEqual(parts, [meaning])
  assert.match(meaning, /review/)
})

test('hover explanations use marked visual context and keep neighboring controls distinct', async () => {
  const image = 'data:image/jpeg;base64,dGVzdA=='
  const control = { owner: 42, name: 'Search', role: 'button', bounds: [0, 0, 20, 20] }
  globalThis.fetch = async (_url, options) => {
    const request = JSON.parse(options.body)
    assert.match(request.messages[0].content, /prefer the marked item's visible context/)
    assert.equal(request.messages[1].content[1].image_url.url, image)
    assert.match(request.messages[1].content[0].text, /Search/)
    return streamed([{ choices: [{ delta: { content: 'This opens search within the current folder.' } }] }])
  }
  await screenGuide.describeScreen({ image, control, onText: () => {} })
  assert.notEqual(screenGuide.meaningKey({ control }), screenGuide.meaningKey({ control: { ...control, bounds: [20, 0, 40, 20] } }))
})

test('an exact hovered word uses its context for meaning, with no image upload required', async () => {
  globalThis.fetch = async (_url, options) => {
    const request = JSON.parse(options.body)
    assert.match(request.messages[1].content, /Define this exact hovered word: "bark"/)
    assert.match(request.messages[1].content, /thick outer bark of the tree/)
    return streamed([{ choices: [{ delta: { content: 'It is the protective outer layer of a tree trunk or branch.' } }] }])
  }
  const control = { word: 'bark', context: 'thick outer bark of the tree' }
  assert.match(await screenGuide.describeScreen({ control }), /protective outer layer/)
  assert.notEqual(screenGuide.meaningKey({ control }), screenGuide.meaningKey({ control: { word: 'bark', context: 'the dogs bark loudly' } }))
})

test('visual word lookup follows the crosshair even when accessibility provides a larger text label', async () => {
  const image = 'data:image/jpeg;base64,dGVzdA=='
  globalThis.fetch = async (_url, options) => {
    const request = JSON.parse(options.body)
    const [prompt, screenshot] = request.messages[1].content
    assert.match(prompt.text, /where the cyan crosshair arms would meet/)
    assert.match(prompt.text, /between lines/)
    assert.doesNotMatch(prompt.text, /Heading above the targeted word/)
    assert.equal(screenshot.image_url.url, image)
    return streamed([{ choices: [{ delta: { content: 'It describes the amount of time something takes.' } }] }])
  }
  const control = { content_type: 'text', name: 'Heading above the targeted word' }
  assert.match(await screenGuide.describeScreen({ image, control }), /amount of time/)
})

test('a hovered image is scanned for its information instead of announced as an image', async () => {
  const image = 'data:image/jpeg;base64,dGVzdA=='
  let attempts = 0
  globalThis.fetch = async (_url, options) => {
    const request = JSON.parse(options.body)
    assert.match(request.messages[1].content[0].text, /Inspect the image pixels/)
    assert.equal(request.messages[1].content[1].image_url.url, image)
    return streamed([{ choices: [{ delta: { content: ++attempts === 1 ? 'This is an image.' : 'The chart shows sales rising from January through March.' } }] }])
  }
  const shown = []
  const answer = await screenGuide.describeScreen({ image, control: { content_type: 'image', name: 'image' }, onText: part => shown.push(part) })
  assert.equal(attempts, 2)
  assert.deepEqual(shown, [answer])
  assert.match(answer, /sales rising/)
})

test('declining a calendar draft never sends invitations', async () => {
  const paths = []
  globalThis.fetch = async url => {
    paths.push(String(url))
    return Response.json({ actions: true })
  }
  const result = await workspace.approveEvent({ title: 'Demo', start: '2027-01-03T09:00:00Z', end: '2027-01-03T09:30:00Z', guests: ['example@example.com'] }, async prompt => {
    assert.match(prompt.message, /example@example\.com/)
    return false
  })
  assert.equal(result.status, 'cancelled')
  assert.equal(paths.length, 1)
  assert.match(paths[0], /calendar$/)
})

test('direct answer streams text as it arrives', async () => {
  globalThis.fetch = async () => streamed([
    { choices: [{ delta: { content: 'Hello' } }] },
    { choices: [{ delta: { content: ' there' } }] }
  ])
  const chunks = []
  const { message, firstTokenMs } = await chat.callChatCompletion({ messages: [] }, text => chunks.push(text))
  assert.deepEqual(chunks, ['Hello', 'Hello there'])
  assert.equal(message.content, 'Hello there')
  assert.equal(typeof firstTokenMs, 'number')
})

test('web search provides bounded text and clickable source data to a final answer', async () => {
  let searchUrl = ''
  globalThis.fetch = async url => {
    if (String(url).includes('/search?')) {
      searchUrl = String(url)
      return Response.json({
        status: 'success',
        results: [{ title: 'Example source', snippet: 'Verified result', url: 'https://example.com/report' }]
      })
    }
    return streamed([{ choices: [{ delta: { content: 'The report confirms the result.' } }] }])
  }
  const search = await chat.callSearchApi('recent report', { freshness: 'week' })
  assert.equal(search.sources[0].uri, 'https://example.com/report')
  assert.match(search.content, /Verified result/)
  assert.match(searchUrl, /freshness=week/)
  const { message } = await chat.callChatCompletion({
    messages: [{ role: 'tool', tool_call_id: 'search-1', content: search.content }]
  }, () => {})
  assert.match(message.content, /confirms/)
})

test('weather and news route through backend API', async () => {
  const urls = []
  globalThis.fetch = async url => {
    urls.push(String(url))
    if (String(url).includes('/weather?')) {
      return Response.json({
        status: 'success',
        location: 'Tokyo, Japan',
        condition: 'Clear sky',
        source: 'Open-Meteo',
        current: { temperature_2m: 20, weather_code: 0 },
        current_units: { temperature_2m: '°C' },
        daily: {},
        daily_units: {},
      })
    }
    return Response.json({
      status: 'success',
      news: [{ title: 'Headline', source: 'Wire', link: 'https://example.com/news', pubDate: 'Today' }],
    })
  }
  const weather = await chat.callWeatherApi('Tokyo')
  const news = await chat.callNewsApi('AI', 'Japan')
  assert.match(weather, /Clear sky/)
  assert.match(news, /Headline/)
  assert.ok(urls.some(u => u.includes('/api/v1/weather?')))
  assert.ok(urls.some(u => u.includes('/api/v1/news?')))
})

test('tool call IDs and arguments survive streamed deltas', async () => {
  globalThis.fetch = async () => streamed([
    { choices: [{ delta: { tool_calls: [{ index: 0, id: 'call-1', function: { name: 'open_website', arguments: '{"url":' } }] } }] },
    { choices: [{ delta: { tool_calls: [{ index: 0, function: { arguments: '"https://example.com"}' } }] } }] }
  ])
  const { message } = await chat.callChatCompletion({ messages: [] }, () => {})
  assert.equal(message.tool_calls[0].id, 'call-1')
  assert.equal(JSON.parse(message.tool_calls[0].function.arguments).url, 'https://example.com')
})

test('Gemini signatures and parallel calls without indexes survive streaming', async () => {
  globalThis.fetch = async () => streamed([
    { choices: [{ delta: { tool_calls: [
      { id: 'weather-paris', type: 'function', function: { name: 'get_weather', arguments: '{"location":"Paris"}' }, extra_content: { google: { thought_signature: 'signed-context' } } },
      { id: 'weather-london', type: 'function', function: { name: 'get_weather', arguments: '{"location":"London"}' } },
    ] } }] },
  ])
  const { message } = await chat.callChatCompletion({ messages: [] }, () => {})
  assert.equal(message.tool_calls.length, 2)
  assert.equal(message.tool_calls[0].extra_content.google.thought_signature, 'signed-context')
  assert.deepEqual(message.tool_calls.map(call => JSON.parse(call.function.arguments).location), ['Paris', 'London'])
})

test('computer and website actions require the session opening approval', async () => {
  let requests = 0
  globalThis.fetch = async (url, options) => {
    requests++
    if (String(url).endsWith('/system/execute')) {
      assert.deepEqual(JSON.parse(options.body), { action: 'Discord' })
      return Response.json({ stdout: 'Launched Discord.' })
    }
    assert.ok(String(url).endsWith('/system/open-website'))
    assert.deepEqual(JSON.parse(options.body), { url: 'https://example.com' })
    return Response.json({ status: 'success', url: 'https://example.com' })
  }
  assert.match(await chat.callSystemCommand('Discord'), /disabled/)
  assert.match(await chat.callLocalWebsiteApi('https://example.com'), /disabled/)
  assert.equal(requests, 0)
  assert.match(await chat.callSystemCommand('Discord', { approved: true }), /Launched/)
  assert.match(await chat.callLocalWebsiteApi('https://example.com', { approved: true }), /Opened/)
  assert.equal(requests, 2)
})

test('failed Gemini API request surfaces its error', async () => {
  globalThis.fetch = async () => Response.json({ detail: 'Invalid API key' }, { status: 401 })
  await assert.rejects(chat.callChatCompletion({ messages: [] }, () => {}), /Invalid API key/)
})

test('voice TTS strips markdown and splits long text into natural chunks', () => {
  const sample = '# Heading\n\nCheck [Docs](https://example.com/docs) and run `npm test`. ' +
    'This is sentence one with useful details. '.repeat(6) +
    '```js\nconsole.log("skip")\n```'
  const cleaned = voice.cleanTextForSpeech(sample)
  assert.doesNotMatch(cleaned, /https:\/\//)
  assert.doesNotMatch(cleaned, /console\.log/)
  assert.match(cleaned, /Docs/)
  const chunks = voice.splitIntoSpeechChunks(sample, 160)
  assert.ok(chunks.length >= 2)
  assert.ok(chunks.every(chunk => chunk.length <= 160))
})

test('speech recognition errors map to clear user instructions', () => {
  assert.match(voice.mapSpeechError('not-allowed'), /blocked/i)
  assert.match(voice.mapSpeechError('audio-capture'), /No microphone/i)
  assert.equal(voice.mapSpeechError('aborted'), '')
})
