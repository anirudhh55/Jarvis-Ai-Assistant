import { API_BASE, buildHeaders, setAuthToken } from './services/api.js';

export async function callChatCompletion(payload, onText, options = {}) {
  const { signal } = options;
  const started = performance.now();
  const response = await fetch(`${API_BASE}/api/v1/proxy/chat`, {
    method: 'POST',
    headers: buildHeaders({ 'Content-Type': 'application/json' }),
    credentials: 'include',
    body: JSON.stringify({ ...payload, stream: true }),
    signal,
  });

  if (response.status === 401) {
    setAuthToken(null);
  }

  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    const err = new Error(error.detail || `AI request failed (${response.status}).`);
    err.status = response.status;
    throw err;
  }
  if (!response.body) {
    throw new Error('Streaming is unavailable in this browser.');
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  const message = { role: 'assistant', content: '', tool_calls: [] };
  let buffer = '';
  let firstTokenMs = null;

  const processEvent = (rawEvent) => {
    const lines = rawEvent.split('\n');
    const eventType = lines
      .find(line => line.startsWith('event:'))
      ?.slice(6)
      .trim();
    const dataLines = lines
      .filter(line => line.startsWith('data:'))
      .map(line => line.slice(5).trimStart());
    const dataLine = dataLines.join('\n').trim();
    if (!dataLine || dataLine === '[DONE]') return;

    if (eventType === 'error') {
      let msg = 'AI stream failed.';
      try {
        msg = JSON.parse(dataLine).message || msg;
      } catch {
        // Keep default error message if stream payload is truncated.
      }
      throw new Error(msg);
    }

    let parsed;
    try {
      parsed = JSON.parse(dataLine);
    } catch {
      return;
    }

    const delta = parsed.choices?.[0]?.delta;
    if (!delta) return;
    if (delta.content) {
      if (firstTokenMs === null) firstTokenMs = Math.round(performance.now() - started);
      message.content += delta.content;
      onText(message.content);
    }
    for (const call of delta.tool_calls || delta.toolCalls || []) {
      // Gemini's OpenAI-compatible stream omits index for parallel calls.
      let index = call.index;
      if (!Number.isInteger(index)) {
        index = call.id
          ? message.tool_calls.findIndex(existing => existing?.id === call.id)
          : message.tool_calls.length - 1;
        if (index < 0) index = message.tool_calls.length;
      }
      message.tool_calls[index] ||= {
        id: '',
        type: 'function',
        function: { name: '', arguments: '' },
      };
      const current = message.tool_calls[index];
      if (call.id && current.id !== call.id) current.id += call.id;
      if (call.function?.name) current.function.name += call.function.name;
      if (call.function?.arguments) current.function.arguments += call.function.arguments;
      const signature = call.extra_content?.google?.thought_signature;
      if (signature) {
        current.extra_content = { google: { thought_signature: signature } };
      }
    }
  };

  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer = (buffer + decoder.decode(value, { stream: true })).replace(/\r\n/g, '\n');
      let boundary;
      while ((boundary = buffer.indexOf('\n\n')) !== -1) {
        processEvent(buffer.slice(0, boundary));
        buffer = buffer.slice(boundary + 2);
      }
    }
    buffer += decoder.decode();
    if (buffer.trim()) processEvent(buffer);
  } finally {
    reader.releaseLock();
  }

  message.tool_calls = message.tool_calls
    .filter(Boolean)
    .map((call, idx) => ({
      ...call,
      id: call.id || `call_${Date.now()}_${idx}`,
    }));

  return { message, firstTokenMs };
}

export async function callSearchApi(query, options = {}) {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 10000);
  const onAbort = () => controller.abort();
  options.signal?.addEventListener('abort', onAbort, { once: true });

  try {
    const params = new URLSearchParams({ query, max_results: '4', freshness: options.freshness || 'all' });
    const response = await fetch(
      `${API_BASE}/api/v1/search?${params}`,
      {
        headers: buildHeaders(),
        credentials: 'include',
        signal: controller.signal,
      }
    );
    const data = await response.json().catch(() => ({}));
    if (!response.ok || data.status !== 'success') {
      return {
        content: `Search unavailable: ${data.detail || data.error || 'No results found.'}`,
        sources: [],
      };
    }
    const sources = (data.results || [])
      .filter(result => /^https?:\/\//.test(result.url))
      .slice(0, 4)
      .map(result => ({ title: result.title, uri: result.url, snippet: result.snippet }));
    return {
      content: `Search retrieved at ${data.retrieved_at || 'unknown time'}:\n` + sources
        .map((source, index) => `[${index + 1}] ${source.title}\n${source.snippet}\nURL: ${source.uri}`)
        .join('\n\n')
        .slice(0, 5000),
      sources,
    };
  } catch (error) {
    return {
      content: `Search unavailable: ${error.name === 'AbortError' ? 'timed out' : error.message}`,
      sources: [],
    };
  } finally {
    clearTimeout(timeout);
    options.signal?.removeEventListener('abort', onAbort);
  }
}

export async function callWeatherApi(location, options = {}) {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 15000);
  const onAbort = () => controller.abort();
  options.signal?.addEventListener('abort', onAbort, { once: true });

  try {
    const response = await fetch(
      `${API_BASE}/api/v1/weather?location=${encodeURIComponent(location)}`,
      {
        headers: buildHeaders(),
        credentials: 'include',
        signal: controller.signal,
      }
    );
    const data = await response.json().catch(() => ({}));
    if (!response.ok || data.status !== 'success') {
      return `Weather unavailable: ${data.detail || data.error || 'Could not fetch weather.'}`;
    }
    const current = data.current || {};
    const currentUnits = data.current_units || {};
    const daily = data.daily || {};
    const dailyUnits = data.daily_units || {};

    return `Weather in ${data.location}:
Source: ${data.source || 'Open-Meteo'}
Retrieved: ${data.retrieved_at || 'N/A'}
Condition: ${data.condition || 'N/A'} (code ${current.weather_code ?? 'N/A'})
Observed Time: ${current.time || 'N/A'}
Temperature: ${current.temperature_2m ?? 'N/A'}${currentUnits.temperature_2m || ''}
Feels Like: ${current.apparent_temperature ?? 'N/A'}${currentUnits.apparent_temperature || ''}
Humidity: ${current.relative_humidity_2m ?? 'N/A'}${currentUnits.relative_humidity_2m || ''}
Cloud Cover: ${current.cloud_cover ?? 'N/A'}${currentUnits.cloud_cover || ''}
Rain: ${current.rain ?? 'N/A'}${currentUnits.rain || ''}
Precipitation: ${current.precipitation ?? 'N/A'}${currentUnits.precipitation || ''}
Pressure: ${current.pressure_msl ?? 'N/A'}${currentUnits.pressure_msl || ''}
Wind: ${current.wind_speed_10m ?? 'N/A'}${currentUnits.wind_speed_10m || ''} at ${current.wind_direction_10m ?? 'N/A'}${currentUnits.wind_direction_10m || ''}
Today's Forecast:
Max Temp: ${daily.temperature_2m_max?.[0] ?? 'N/A'}${dailyUnits.temperature_2m_max || ''}
Min Temp: ${daily.temperature_2m_min?.[0] ?? 'N/A'}${dailyUnits.temperature_2m_min || ''}
Total Precipitation: ${daily.precipitation_sum?.[0] ?? 'N/A'}${dailyUnits.precipitation_sum || ''}
Sunrise: ${daily.sunrise?.[0] || 'N/A'}
Sunset: ${daily.sunset?.[0] || 'N/A'}`;
  } catch (error) {
    return `Weather unavailable: ${error.name === 'AbortError' ? 'timed out' : error.message}`;
  } finally {
    clearTimeout(timeout);
    options.signal?.removeEventListener('abort', onAbort);
  }
}

export async function callNewsApi(topic = '', country = '', options = {}) {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 20000);
  const onAbort = () => controller.abort();
  options.signal?.addEventListener('abort', onAbort, { once: true });

  try {
    const params = new URLSearchParams({ topic, country });
    const response = await fetch(`${API_BASE}/api/v1/news?${params}`, {
      headers: buildHeaders(),
      credentials: 'include',
      signal: controller.signal,
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok || data.status !== 'success') {
      return `News unavailable: ${data.detail || data.error || 'No articles found.'}`;
    }
    return `News retrieved at ${data.retrieved_at || 'unknown time'} from ${data.provider || 'news provider'}:\n` + (data.news || [])
      .slice(0, 6)
      .map(
        (article, index) =>
          `[${index + 1}] ${article.title}\nSource: ${article.source}\nURL: ${article.link}\nDate: ${article.pubDate || 'Unknown'}`
      )
      .join('\n\n');
  } catch (error) {
    return `News unavailable: ${error.name === 'AbortError' ? 'timed out' : error.message}`;
  } finally {
    clearTimeout(timeout);
    options.signal?.removeEventListener('abort', onAbort);
  }
}

export async function transcribeAudioApi(audioBase64, mimeType, language = 'en-US') {
  const response = await fetch(`${API_BASE}/api/v1/audio/transcribe`, {
    method: 'POST',
    headers: buildHeaders({ 'Content-Type': 'application/json' }),
    credentials: 'include',
    body: JSON.stringify({
      audio_base64: audioBase64,
      mime_type: mimeType,
      language,
    }),
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok || data.status !== 'success') {
    throw new Error(data.detail || data.error || 'Audio transcription failed.');
  }
  return data.transcript || '';
}

export async function callSystemCommand(action, { approved = false } = {}) {
  if (!approved) return 'Opening local apps is disabled for this session.';
  const response = await fetch(`${API_BASE}/api/v1/system/execute`, {
    method: 'POST',
    headers: buildHeaders({ 'Content-Type': 'application/json' }),
    credentials: 'include',
    body: JSON.stringify({ action }),
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) return `Computer action failed: ${data.detail || 'Unknown error'}`;
  return data.stdout || data.stderr || 'Action completed.';
}

export async function callLocalWebsiteApi(url, { approved = false } = {}) {
  if (!approved) return 'Opening websites is disabled for this session.';
  const response = await fetch(`${API_BASE}/api/v1/system/open-website`, {
    method: 'POST',
    headers: buildHeaders({ 'Content-Type': 'application/json' }),
    credentials: 'include',
    body: JSON.stringify({ url }),
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) return `Website action failed: ${data.detail || 'Unknown error'}`;
  return `Opened ${data.url || url} in the default browser.`;
}
