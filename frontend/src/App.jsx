import React, { useState, useEffect, useRef } from 'react';
import { 
  Mic, MicOff, Send, Cpu, Database, Eye, Settings, 
  Terminal, Globe, Code, Loader2, Activity, Square, 
  User, BrainCircuit, X
} from 'lucide-react';

const chatModel = "gemini-2.5-flash";
const GEMINI_API_KEY = import.meta.env.VITE_GEMINI_API_KEY;

async function callChatCompletion(payload) {
  // Call Gemini API directly from the browser (bypasses Python proxy which has no internet)
  const response = await fetch(
    `https://generativelanguage.googleapis.com/v1beta/openai/chat/completions`,
    {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${GEMINI_API_KEY}`,
      },
      body: JSON.stringify(payload)
    }
  );

  const data = await response.json();
  const apiError = Array.isArray(data) ? data[0]?.error : data.error;

  if (!response.ok || apiError) {
    throw new Error(apiError?.message || data.detail || data.error?.message || "AI API request failed.");
  }

  return data;
}

// --- Utility: Convert PCM16 Binary Stream to a standard Playable WAV ---
function pcmToWav(pcmData, sampleRate) {
  const numChannels = 1;
  const bitsPerSample = 16;
  const byteRate = (sampleRate * numChannels * bitsPerSample) / 8;
  const blockAlign = (numChannels * bitsPerSample) / 8;
  const dataSize = pcmData.length;
  const chunkSize = 36 + dataSize;
  const buffer = new ArrayBuffer(44 + dataSize);
  const view = new DataView(buffer);

  const writeString = (view, offset, string) => {
    for (let i = 0; i < string.length; i++) {
      view.setUint8(offset + i, string.charCodeAt(i));
    }
  };

  writeString(view, 0, 'RIFF');
  view.setUint32(4, chunkSize, true);
  writeString(view, 8, 'WAVE');
  writeString(view, 12, 'fmt ');
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true); // PCM format
  view.setUint16(22, numChannels, true);
  view.setUint32(24, sampleRate, true);
  view.setUint32(28, byteRate, true);
  view.setUint16(32, blockAlign, true);
  view.setUint16(34, bitsPerSample, true);
  writeString(view, 36, 'data');
  view.setUint32(40, dataSize, true);

  const pcmArray = new Uint8Array(pcmData);
  new Uint8Array(buffer, 44, dataSize).set(pcmArray);

  return buffer;
}

const jarvisTools = [
  {
    type: "function",
    function: {
      name: "get_weather",
      description: "Get current weather for any city, country, landmark, address, or place worldwide",
      parameters: {
        type: "object",
        properties: {
          location: {
            type: "string",
            description: "Any city, country, landmark, address, or place worldwide, e.g. Tokyo, London, Taj Mahal, India, New York"
          }
        },
        required: ["location"]
      }
    }
  },
  {
    type: "function",
    function: {
      name: "execute_system_command",
      description: "Open a local desktop app or run a simple diagnostic command on the user's Windows machine",
      parameters: {
        type: "object",
        properties: {
          command: {
            type: "string",
            description: "A simple app name or command, e.g. calculator, notepad, paint, chrome, edge, file explorer, settings, camera, whatsapp, spotify, ping google.com"
          }
        },
        required: ["command"]
      }
    }
  },
  {
    type: "function",
    function: {
      name: "get_news",
      description: "Get the latest current news, optionally on a specific topic or for a specific country",
      parameters: {
        type: "object",
        properties: {
          topic: {
            type: "string",
            description: "The topic of the news, e.g. Technology, AI. Leave empty for general top news."
          },
          country: {
            type: "string",
            description: "The region for the news, e.g. 'India' or 'Worldwide'. Defaults to Worldwide if empty."
          }
        },
        required: []
      }
    }
  },
  {
    type: "function",
    function: {
      name: "open_website",
      description: "Opens any website directly in the user's browser.",
      parameters: {
        type: "object",
        properties: {
          url: {
            type: "string",
            description: "The full URL of the website to open, e.g. https://www.github.com"
          }
        },
        required: ["url"]
      }
    }
  },
  {
    type: "function",
    function: {
      name: "search_web",
      description: "Search the web in real-time to find the latest information, answers, facts, news, tutorials, or any topic the user asks about. Use this for any question that benefits from up-to-date or detailed information from the internet.",
      parameters: {
        type: "object",
        properties: {
          query: {
            type: "string",
            description: "A precise and effective search query, e.g. 'best practices for React hooks 2025' or 'latest iPhone 17 specs'"
          }
        },
        required: ["query"]
      }
    }
  }
];

async function callWeatherApi(location) {
  try {
    // Call Open-Meteo geocoding directly from browser (Python backend has no internet)
    const geoRes = await fetch(
      `https://geocoding-api.open-meteo.com/v1/search?name=${encodeURIComponent(location)}&count=1&language=en&format=json`
    );
    const geoData = await geoRes.json();
    const results = geoData.results || [];
    if (!results.length) return `Could not find location: ${location}`;

    const place = results[0];
    const { latitude, longitude } = place;
    const displayName = [place.name, place.admin1, place.country].filter(Boolean).join(', ');

    const weatherRes = await fetch(
      `https://api.open-meteo.com/v1/forecast?latitude=${latitude}&longitude=${longitude}` +
      `&current=temperature_2m,relative_humidity_2m,apparent_temperature,is_day,precipitation,rain,weather_code,cloud_cover,pressure_msl,wind_speed_10m,wind_direction_10m` +
      `&daily=temperature_2m_max,temperature_2m_min,precipitation_sum,sunrise,sunset&timezone=auto&forecast_days=1`
    );
    const weatherData = await weatherRes.json();
    const current = weatherData.current || {};
    const currentUnits = weatherData.current_units || {};
    const daily = weatherData.daily || {};
    const dailyUnits = weatherData.daily_units || {};

    return `Weather in ${displayName}:
Source: Open-Meteo
Observed Time: ${current.time || 'N/A'}
Temperature: ${current.temperature_2m ?? 'N/A'}${currentUnits.temperature_2m || ''}
Feels Like: ${current.apparent_temperature ?? 'N/A'}${currentUnits.apparent_temperature || ''}
Humidity: ${current.relative_humidity_2m ?? 'N/A'}${currentUnits.relative_humidity_2m || ''}
Condition Code: ${current.weather_code ?? 'N/A'}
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
  } catch(e) {
    return `Error fetching weather: ${e.message}`;
  }
}

async function callLegacyWttrWeatherApi(location) {
  try {
    const res = await fetch(`https://wttr.in/${encodeURIComponent(location)}?format=j1`);
    if (res.status === 429) return "Failed to fetch weather: Weather service rate limit exceeded. Please try again later.";
    if (!res.ok) return "Failed to fetch weather.";
    const data = await res.json();
    const current = data.current_condition[0];
    const forecast = data.weather?.[0];
    let forecastText = "";
    if (forecast) {
      forecastText = `\nToday's Forecast:
Max Temp: ${forecast.maxtempC}°C
Min Temp: ${forecast.mintempC}°C
Sunrise: ${forecast.astronomy?.[0]?.sunrise || 'N/A'}
Sunset: ${forecast.astronomy?.[0]?.sunset || 'N/A'}`;
    }
    return `Weather in ${location}:
Temperature: ${current.temp_C}°C (Feels like ${current.FeelsLikeC}°C)
Condition: ${current.weatherDesc[0].value}
Humidity: ${current.humidity}%
Wind: ${current.windspeedKmph} km/h ${current.winddir16Point}
Visibility: ${current.visibility} km
Cloud Cover: ${current.cloudcover}%
UV Index: ${current.uvIndex || 'N/A'}
Precipitation: ${current.precipMM || '0.0'} mm
Pressure: ${current.pressure || 'N/A'} hPa${forecastText}`;
  } catch(e) {
    return `Error fetching weather: ${e.message}`;
  }
}

async function callNewsApi(topic, country) {
  try {
    // Call Google News RSS directly from browser
    const countryCode = (country && country.toLowerCase().includes('india')) ? 'IN' : 'US';
    const lang = 'en';
    let rssUrl;
    if (topic) {
      rssUrl = `https://news.google.com/rss/search?q=${encodeURIComponent(topic)}&hl=${lang}-${countryCode}&gl=${countryCode}&ceid=${countryCode}:${lang}`;
    } else {
      rssUrl = `https://news.google.com/rss?hl=${lang}-${countryCode}&gl=${countryCode}&ceid=${countryCode}:${lang}`;
    }

    const res = await fetch(`https://api.allorigins.win/get?url=${encodeURIComponent(rssUrl)}`);
    if (!res.ok) throw new Error('RSS fetch failed');
    const wrapper = await res.json();
    const parser = new DOMParser();
    const xml = parser.parseFromString(wrapper.contents, 'text/xml');
    const items = Array.from(xml.querySelectorAll('item')).slice(0, 8);

    if (!items.length) return "No news found for this query.";

    return items.map((item, i) => {
      const title = item.querySelector('title')?.textContent || 'Untitled';
      const link = item.querySelector('link')?.textContent || '';
      const source = item.querySelector('source')?.textContent || 'Google News';
      const pubDate = item.querySelector('pubDate')?.textContent || '';
      const date = pubDate ? new Date(pubDate).toLocaleDateString() : '';
      return `${i+1}. ${title}${date ? ` (${date})` : ''}\nSource: ${source}\nURL: ${link}`;
    }).join('\n\n');
  } catch(e) {
    return `Error fetching news: ${e.message}`;
  }
}

async function callSearchApi(query) {
  const sections = [];

  // ── 1. DuckDuckGo Instant Answer API (quick facts, definitions, calculations) ──
  try {
    const ddgRes = await fetch(
      `https://api.duckduckgo.com/?q=${encodeURIComponent(query)}&format=json&no_redirect=1&no_html=1&skip_disambig=1`
    );
    if (ddgRes.ok) {
      const ddg = await ddgRes.json();
      if (ddg.Answer)       sections.push(`**⚡ Instant Answer:** ${ddg.Answer}`);
      if (ddg.AbstractText) sections.push(`**📖 Summary (${ddg.AbstractSource}):** ${ddg.AbstractText}\n🔗 ${ddg.AbstractURL}`);
      const related = (ddg.RelatedTopics || []).filter(t => t.Text && t.FirstURL).slice(0, 4);
      if (related.length) {
        sections.push(`**🔎 Related:**\n` + related.map(t => `• ${t.Text}\n  ${t.FirstURL}`).join('\n'));
      }
    }
  } catch(_) {}

  // ── 2. Wikipedia Search API (encyclopedic knowledge — free, CORS-friendly) ──
  try {
    const wikiSearchRes = await fetch(
      `https://en.wikipedia.org/w/api.php?action=query&list=search&srsearch=${encodeURIComponent(query)}&format=json&origin=*&srlimit=3&srprop=snippet`
    );
    if (wikiSearchRes.ok) {
      const wikiSearch = await wikiSearchRes.json();
      const hits = wikiSearch.query?.search || [];
      if (hits.length) {
        const wikiLines = hits.map((r, i) => {
          const snippet = r.snippet.replace(/<[^>]+>/g, '').trim();
          const articleUrl = `https://en.wikipedia.org/wiki/${encodeURIComponent(r.title.replace(/ /g, '_'))}`;
          return `[${i + 1}] **${r.title}**\n${snippet}\n🔗 ${articleUrl}`;
        }).join('\n\n');
        sections.push(`**📚 Wikipedia Results:**\n${wikiLines}`);
      }
    }
  } catch(_) {}

  // ── 3. DuckDuckGo HTML Web Search via CORS proxy (real web snippets like Google) ──
  try {
    const htmlUrl = `https://html.duckduckgo.com/html/?q=${encodeURIComponent(query)}`;
    const proxyRes = await fetch(`https://api.allorigins.win/get?url=${encodeURIComponent(htmlUrl)}`);
    if (proxyRes.ok) {
      const { contents } = await proxyRes.json();
      const doc = new DOMParser().parseFromString(contents, 'text/html');
      const resultEls = doc.querySelectorAll('.result');
      const webResults = [];
      for (const el of resultEls) {
        if (webResults.length >= 5) break;
        const titleEl  = el.querySelector('.result__title a, .result__a');
        const snippetEl = el.querySelector('.result__snippet');
        const urlEl    = el.querySelector('.result__url');
        if (titleEl && snippetEl) {
          const title   = titleEl.textContent.trim();
          const snippet = snippetEl.textContent.trim();
          const url     = urlEl?.textContent?.trim() || titleEl.getAttribute('href') || '';
          if (title && snippet) webResults.push(`[${webResults.length + 1}] **${title}**\n${snippet}\n🔗 ${url}`);
        }
      }
      if (webResults.length) sections.push(`**🌐 Web Results:**\n${webResults.join('\n\n')}`);
    }
  } catch(_) {}

  if (!sections.length) {
    return `I could not find results for "${query}". Please try rephrasing your question.`;
  }

  return `Search results for: **"${query}"**\n\n${sections.join('\n\n---\n\n')}`;
}

async function callSystemCommand(command) {
  try {
    // System commands are local-only — Python backend doesn't need internet for this
    const res = await fetch('http://localhost:8000/api/v1/system/execute', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ command })
    });
    const data = await res.json();
    if (data.status === "blocked") return `Blocked: ${data.error}`;
    return data.stdout || data.stderr || "Command executed with no output.";
  } catch(e) {
    return `Error executing command: ${e.message}`;
  }
}

export default function App() {
  const [activeTab, setActiveTab] = useState('agent'); // agent, memory, vision
  const [messages, setMessages] = useState([
    { role: 'assistant', text: 'System fully initialized. I am JARVIS. Standing by for your directives, sir.', type: 'text', timestamp: new Date().toISOString() }
  ]);
  const [input, setInput] = useState('');
  const [isListening, setIsListening] = useState(false);
  const [isProcessing, setIsProcessing] = useState(false);
  const [systemLogs, setSystemLogs] = useState([]);
  const [memories, setMemories] = useState([
    { id: 1, fact: "User prefers React for building user interfaces.", category: "Preferences", timestamp: "2026-06-02" },
    { id: 2, fact: "Currently engineering an advanced local AI Agent pipeline.", category: "Current Projects", timestamp: "2026-06-02" }
  ]);
  const [audioEnabled, setAudioEnabled] = useState(true);
  const [imagePreview, setImagePreview] = useState(null);
  
  const messagesEndRef = useRef(null);
  const recognitionRef = useRef(null);
  const [currentAudio, setCurrentAudio] = useState(null);

  // Scroll to new messages
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, systemLogs]);

  // Initialize browser speech recognition engine
  useEffect(() => {
    if ('SpeechRecognition' in window || 'webkitSpeechRecognition' in window) {
      const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
      recognitionRef.current = new SpeechRecognition();
      recognitionRef.current.continuous = false;
      recognitionRef.current.interimResults = true;
      recognitionRef.current.lang = 'en-US';

      recognitionRef.current.onstart = () => setIsListening(true);
      
      recognitionRef.current.onresult = (event) => {
        let finalTranscript = '';
        for (let i = event.resultIndex; i < event.results.length; ++i) {
          if (event.results[i].isFinal) {
            finalTranscript += event.results[i][0].transcript;
          }
        }
        if (finalTranscript) {
          setInput(finalTranscript);
          handleSend(finalTranscript);
        }
      };

      recognitionRef.current.onerror = (event) => {
        addLog(`Microphone pipeline error: ${event.error}`, 'error');
        setIsListening(false);
      };

      recognitionRef.current.onend = () => {
        setIsListening(false);
      };
    } else {
      addLog("Speech Synthesis/Recognition is limited in this browser context.", 'warning');
    }
  }, []);

  const toggleListen = () => {
    if (isListening) {
      recognitionRef.current?.stop();
    } else {
      setInput('');
      recognitionRef.current?.start();
    }
  };

  const addLog = (msg, type = 'info') => {
    setSystemLogs(prev => [...prev, { time: new Date().toLocaleTimeString(), msg, type }]);
  };

  // Autonomous Memory Engine: Background task to extract learned user information
  const extractFacts = async (text) => {
    try {
      const payload = {
        model: chatModel,
        max_tokens: 1000,
        messages: [{ role: "user", content: `Extract user preferences, development habits, or tools from this context. Output ONLY a valid JSON list of strings representing the discovered facts. If there are no concrete facts, output empty array []. Input: "${text}"` }]
      };
      
      const data = await callChatCompletion(payload);
      if (data.choices && data.choices[0].message.content) {
        let content = data.choices[0].message.content;
        content = content.replace(/```json/g, '').replace(/```/g, '').trim();
        const facts = JSON.parse(content);
        if (Array.isArray(facts) && facts.length > 0) {
          const newMemories = facts.map((fact, idx) => ({
            id: Date.now() + idx,
            fact: fact,
            category: "Autonomous Learning",
            timestamp: new Date().toISOString().split('T')[0]
          }));
          setMemories(prev => [...prev, ...newMemories]);
          addLog(`Consolidated ${facts.length} new neural facts into memory registers.`, 'success');
        }
      }
    } catch (e) {
      console.error("Autonomic memory sync error:", e);
    }
  };

  // Vocal Generation Engine (Browser Native TTS via Web Speech API)
  const synthesizeSpeech = async (text) => {
    if (!audioEnabled) return;
    try {
      addLog("Executing vocal synthesis layer...", "info");
      
      if ('speechSynthesis' in window) {
        window.speechSynthesis.cancel();
        const utterance = new SpeechSynthesisUtterance(text);
        
        const voices = window.speechSynthesis.getVoices();
        const jarvisVoice = voices.find(v => v.name.includes('Google UK English Male')) || 
                            voices.find(v => v.lang === 'en-GB' && v.name.includes('Male')) ||
                            voices[0];
                            
        if (jarvisVoice) utterance.voice = jarvisVoice;
        utterance.rate = 1.0;
        utterance.pitch = 0.9;
        
        utterance.onstart = () => addLog("Vocal feedback transmission active.", "success");
        window.speechSynthesis.speak(utterance);
      } else {
        addLog("Vocal output failed: Browser does not support speech synthesis.", "warning");
      }
    } catch (e) {
      addLog(`Vocal output failed: ${e.message}`, "error");
    }
  };

  const handleSend = async (overrideText = null) => {
    const textToSend = overrideText || input;
    if (!textToSend.trim() && !imagePreview) return;

    const userMessage = { 
      role: 'user', 
      text: textToSend, 
      type: 'text',
      timestamp: new Date().toISOString()
    };

    if (imagePreview) {
      userMessage.image = imagePreview;
      userMessage.type = 'multimodal';
    }

    setMessages(prev => [...prev, userMessage]);
    setInput('');
    setImagePreview(null);
    setIsProcessing(true);
    addLog(`Directive received. Running cognitive analysis...`, 'info');

    try {
      const systemPrompt = `You are JARVIS (Just A Rather Very Intelligent System), a highly advanced AI assistant built by Tony Stark.
You are knowledgeable, professional, and always give complete, well-structured answers in clean Markdown.
You have real-time tools: weather, news, websites, system commands, and web search.

TOOL USAGE RULES:
1. To open a website (YouTube, Instagram, GitHub, etc.) → use 'open_website'.
2. To open a local app (Calculator, Notepad, Chrome, Settings, etc.) → use 'execute_system_command'.
3. For ALL factual questions — science, history, sports, people, places, events, technology, health, recipes, definitions, how-to, current events, prices, rankings, tutorials, or ANYTHING the user wants to know — ALWAYS call 'search_web' first, then give a thorough answer based on those results.
4. Do NOT say "I don't know" or "I can't access the internet" — you have 'search_web' for exactly that purpose.
5. After getting search results, write a comprehensive, human-friendly answer. Use bullet points, headers, and structure. Always mention your sources.
6. If search results are limited, still provide the best answer you can by combining results with your knowledge.`;

      const memoryContext = memories.map(m => m.fact).join(". ");
      const formattedMessages = messages.map(m => ({
        role: m.role,
        content: m.text
      }));

      let currentContent = `[Context Logs: ${memoryContext}]\n\nUser: ${textToSend}`;
      
      let payloadMessages = [
        { role: "system", content: systemPrompt },
        ...formattedMessages.slice(-6),
      ];

      if (userMessage.image) {
        payloadMessages.push({
          role: "user",
          content: [
            { type: "text", text: currentContent },
            { type: "image_url", image_url: { url: userMessage.image } } 
          ]
        });
      } else {
        payloadMessages.push({ role: "user", content: currentContent });
      }

      let done = false;
      let finalResponseText = "";
      let attempts = 0;

      // Ensure the system explicitly knows to respond with text after tool use
      if (payloadMessages[0].role === "system") {
        if (!payloadMessages[0].content.includes("summarize")) {
           payloadMessages[0].content += " When you receive tool results, you must output a text response summarizing them for the user.";
        }
      }

      while (!done && attempts < 5) {
        attempts++;
        const payload = {
          model: chatModel,
          max_tokens: 1500,
          messages: payloadMessages,
          tools: jarvisTools,
          tool_choice: "auto"
        };

        const data = await callChatCompletion(payload);
        
        const message = data.choices?.[0]?.message;

        if (!message) {
          finalResponseText = "System parsing fault. Please retry, sir.";
          done = true;
          break;
        }

        if (message.tool_calls && message.tool_calls.length > 0) {
          addLog(`Tool call initiated by JARVIS...`, 'info');
          
          payloadMessages.push(message); 
          
          for (const toolCall of message.tool_calls) {
            let functionResult = "";
            const fnName = toolCall.function.name;
            const args = JSON.parse(toolCall.function.arguments);
            
            if (fnName === "get_weather") {
              addLog(`Fetching weather for ${args.location}...`, 'info');
              functionResult = await callWeatherApi(args.location);
            } else if (fnName === "get_news") {
              addLog(`Fetching news${args.topic ? ` about ${args.topic}` : ''}${args.country ? ` in ${args.country}` : ''}...`, 'info');
              functionResult = await callNewsApi(args.topic || "", args.country || "");
            } else if (fnName === "execute_system_command") {
              addLog(`Executing command: ${args.command}...`, 'warning');
              functionResult = await callSystemCommand(args.command);
            } else if (fnName === "open_website") {
              addLog(`Opening URL: ${args.url}...`, 'success');
              window.open(args.url, '_blank');
              functionResult = `Successfully opened ${args.url} in a new browser tab.`;
            } else if (fnName === "search_web") {
              addLog(`Searching the web for: "${args.query}"...`, 'info');
              functionResult = await callSearchApi(args.query);
              addLog(`Web search complete. Processing results...`, 'success');
            } else {
              functionResult = "Unknown function call.";
            }

            payloadMessages.push({
              role: "tool",
              tool_call_id: toolCall.id,
              name: fnName,
              content: String(functionResult)
            });
          }
        } else {
          finalResponseText = message.content || "I have processed the request, but I have no verbal response.";
          done = true;
        }
      }

      setMessages(prev => [...prev, {
        role: 'assistant',
        text: finalResponseText,
        type: 'text',
        timestamp: new Date().toISOString()
      }]);

      addLog("Cognitive calculation complete.", "success");

      if (audioEnabled) {
        const cleanText = finalResponseText.replace(/[#*_`]/g, '').substring(0, 300);
        synthesizeSpeech(cleanText);
      }

    } catch (error) {
      console.error(error);
      addLog(`Mainframe fault: ${error.message}`, 'error');
      setMessages(prev => [...prev, {
        role: 'assistant',
        text: `I could not complete that request: ${error.message}`,
        type: 'text',
        timestamp: new Date().toISOString()
      }]);
    } finally {
      setIsProcessing(false);
    }
  };

  const handleImageUpload = (e) => {
    const file = e.target.files[0];
    if (file) {
      if (!file.type.startsWith('image/')) {
        addLog("Optical payload rejected: file is not an image.", "error");
        return;
      }

      if (file.size > 5 * 1024 * 1024) {
        addLog("Optical payload rejected: image must be 5 MB or smaller.", "error");
        return;
      }

      const reader = new FileReader();
      reader.onloadend = () => {
        setImagePreview(reader.result);
        addLog("Vision sensors online. Optical payload processed.", "info");
        setActiveTab('agent');
      };
      reader.readAsDataURL(file);
    }
  };

  return (
    <div className="min-h-screen bg-[#040404] text-gray-100 font-sans flex overflow-hidden">
      
      {/* Control Console Sidebar */}
      <div className="w-20 md:w-64 border-r border-gray-800 bg-[#080808] flex flex-col justify-between z-10">
        <div>
          <div className="h-20 flex items-center justify-center md:justify-start md:px-6 border-b border-gray-800">
            <div className="relative flex items-center justify-center w-10 h-10">
              <div className="absolute inset-0 border-2 border-cyan-500 rounded-full animate-ping opacity-10"></div>
              <div className="absolute inset-1 border border-cyan-400 rounded-full animate-spin-slow opacity-40"></div>
              <div className="w-3 h-3 bg-cyan-400 rounded-full shadow-[0_0_12px_rgba(6,182,212,1)]"></div>
            </div>
            <span className="hidden md:block ml-3 font-bold text-lg tracking-[0.25em] text-cyan-100">JARVIS</span>
          </div>
          
          <nav className="mt-8 space-y-2 px-3">
            {[
              { id: 'agent', icon: <Activity size={18} />, label: 'Neural Uplink' },
              { id: 'memory', icon: <BrainCircuit size={18} />, label: 'Active Memory' },
              { id: 'vision', icon: <Eye size={18} />, label: 'Optical Sensor' },
            ].map(tab => (
              <button
                key={tab.id}
                onClick={() => setActiveTab(tab.id)}
                className={`w-full flex items-center justify-center md:justify-start px-4 py-3 rounded-xl transition-all duration-300 ${
                  activeTab === tab.id 
                    ? 'bg-cyan-950/30 text-cyan-400 border border-cyan-800/40 shadow-[0_0_15px_rgba(6,182,212,0.05)]' 
                    : 'text-gray-500 hover:text-gray-300 hover:bg-gray-900/50'
                }`}
              >
                {tab.icon}
                <span className="hidden md:block ml-3 text-xs tracking-widest uppercase font-semibold">{tab.label}</span>
              </button>
            ))}
          </nav>
        </div>

        <div className="p-4 border-t border-gray-800/80">
          <button className="w-full flex items-center justify-center md:justify-start px-4 py-3 text-gray-500 hover:text-cyan-400 rounded-xl transition-colors">
            <Settings size={18} />
            <span className="hidden md:block ml-3 text-xs tracking-widest uppercase">System Config</span>
          </button>
        </div>
      </div>

      {/* Main Command Center */}
      <div className="flex-1 flex flex-col relative">
        <div className="absolute inset-0 pointer-events-none opacity-[0.02] bg-[linear-gradient(to_right,#80808012_1px,transparent_1px),linear-gradient(to_bottom,#80808012_1px,transparent_1px)] bg-[size:30px_30px]"></div>

        {/* Top telemetry bar */}
        <header className="h-14 border-b border-gray-800/50 bg-[#070707]/90 backdrop-blur-md flex items-center justify-between px-6 z-10">
          <div className="flex items-center text-[10px] tracking-widest font-mono">
            <span className="text-gray-500 mr-2">MAINFRAME:</span>
            <span className="text-cyan-400 flex items-center">
              <span className="w-1.5 h-1.5 bg-cyan-400 rounded-full animate-pulse mr-2"></span>
              SECURE CONNECT
            </span>
          </div>
          <div className="flex items-center space-x-4">
            <button 
              onClick={() => setAudioEnabled(!audioEnabled)}
              className={`text-[10px] px-3 py-1 rounded border font-mono tracking-widest transition-all ${audioEnabled ? 'border-cyan-500/50 text-cyan-400 bg-cyan-950/20' : 'border-gray-800 text-gray-600'}`}
            >
              VOCAL RECURSION: {audioEnabled ? 'ENGAGED' : 'STANDBY'}
            </button>
          </div>
        </header>

        {/* Console display area */}
        <div className="flex-1 overflow-hidden relative flex">
          
          {activeTab === 'agent' && (
            <div className="flex-1 flex flex-col h-full z-10">
              <div className="flex-1 overflow-y-auto p-6 md:p-8 space-y-4">
                {messages.map((msg, index) => {
                  const isUser = msg.role === 'user';
                  return (
                    <div key={index} className={`flex w-full ${isUser ? 'justify-end' : 'justify-start'}`}>
                      {!isUser && (
                        <div className="w-8 h-8 rounded-full border border-cyan-800/80 bg-cyan-950/30 flex items-center justify-center mr-3 shrink-0 shadow-[0_0_8px_rgba(6,182,212,0.2)]">
                          <Cpu size={14} className="text-cyan-400" />
                        </div>
                      )}
                      <div className={`max-w-[75%] rounded-xl p-4 ${isUser ? 'bg-cyan-950/20 border border-cyan-800/40 text-cyan-50' : 'bg-gray-900/40 border border-gray-800/60 text-gray-200'}`}>
                        <div className="flex justify-between items-center mb-1">
                          <span className="text-[10px] font-bold tracking-widest text-gray-500 uppercase">{isUser ? 'User' : 'JARVIS'}</span>
                        </div>
                        {msg.image && (
                          <img src={msg.image} alt="Payload" className="max-w-xs rounded-lg mb-3 border border-gray-800" />
                        )}
                        <p className="text-sm font-mono leading-relaxed whitespace-pre-wrap">{msg.text}</p>

                        {msg.sources && msg.sources.length > 0 && (
                          <div className="mt-3 pt-2 border-t border-cyan-950/50">
                            <span className="text-[9px] text-cyan-500 font-mono flex items-center mb-1"><Globe size={10} className="mr-1" /> Telemetry Grounding:</span>
                            {msg.sources.slice(0, 2).map((src, idx) => (
                              <a href={src.uri} target="_blank" rel="noreferrer" key={idx} className="block text-[10px] text-gray-500 hover:text-cyan-300 truncate">{src.title}</a>
                            ))}
                          </div>
                        )}
                      </div>
                    </div>
                  );
                })}
                {isProcessing && (
                  <div className="flex items-center space-x-2 text-cyan-500 font-mono text-xs pl-11">
                    <Loader2 size={12} className="animate-spin" />
                    <span>JARVIS is calculating...</span>
                  </div>
                )}
                <div ref={messagesEndRef} />
              </div>

              {/* Chat Input Bar */}
              <div className="p-6 bg-gradient-to-t from-[#040404] to-transparent">
                {imagePreview && (
                  <div className="max-w-4xl mx-auto mb-3 flex items-center justify-between rounded-xl border border-cyan-800/40 bg-cyan-950/10 p-3">
                    <div className="flex items-center min-w-0">
                      <img src={imagePreview} alt="Attached visual payload" className="h-12 w-12 rounded-lg border border-gray-800 object-cover mr-3" />
                      <div className="min-w-0">
                        <p className="text-[10px] font-mono tracking-widest uppercase text-cyan-400">Optical payload attached</p>
                        <p className="text-[10px] font-mono text-gray-500 truncate">Ask a question and JARVIS will analyze this image.</p>
                      </div>
                    </div>
                    <button
                      onClick={() => setImagePreview(null)}
                      className="ml-3 p-2 rounded-lg text-gray-500 hover:text-red-400 hover:bg-red-950/20 transition-colors"
                      title="Remove image"
                    >
                      <X size={14} />
                    </button>
                  </div>
                )}
                <div className="relative flex items-center max-w-4xl mx-auto bg-gray-950/40 border border-gray-800 rounded-xl p-2 focus-within:border-cyan-500/50 transition-all">
                  
                  <button 
                    onClick={toggleListen}
                    className={`p-2.5 rounded-lg transition-all ${isListening ? 'bg-red-500/10 text-red-400' : 'text-gray-500 hover:text-cyan-400 hover:bg-gray-900/50'}`}
                  >
                    {isListening ? <Square size={16} /> : <Mic size={16} />}
                  </button>
                  
                  <input
                    type="text"
                    value={input}
                    onChange={(e) => setInput(e.target.value)}
                    onKeyDown={(e) => e.key === 'Enter' && handleSend()}
                    placeholder={imagePreview ? "Ask a question about the attached image..." : "Enter command query..."}
                    className="flex-1 bg-transparent text-gray-200 placeholder-gray-600 px-3 outline-none font-mono text-xs tracking-wider"
                  />
                  
                  <button 
                    onClick={() => handleSend()}
                    disabled={(!input.trim() && !imagePreview) || isProcessing}
                    className="p-2.5 bg-cyan-950/30 text-cyan-400 border border-cyan-800/40 rounded-lg hover:bg-cyan-900/40 disabled:opacity-30 transition-all"
                  >
                    {isProcessing ? <Loader2 size={16} className="animate-spin" /> : <Send size={16} />}
                  </button>
                </div>
              </div>
            </div>
          )}

          {activeTab === 'memory' && (
            <div className="flex-1 p-8 overflow-y-auto z-10">
              <div className="max-w-4xl mx-auto">
                <h2 className="text-sm font-semibold tracking-[0.3em] uppercase text-cyan-100 flex items-center mb-8">
                  <Database size={16} className="text-cyan-400 mr-2" />
                  Neural Memory Consolidation
                </h2>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  {memories.map(memory => (
                    <div key={memory.id} className="bg-gray-950/30 border border-gray-900 p-4 rounded-xl hover:border-cyan-950 transition-colors">
                      <div className="flex justify-between items-center mb-2">
                        <span className="text-[9px] font-mono text-cyan-500 bg-cyan-950/30 px-2 py-0.5 rounded tracking-widest uppercase">{memory.category}</span>
                        <span className="text-[9px] text-gray-600 font-mono">{memory.timestamp}</span>
                      </div>
                      <p className="text-xs text-gray-400 font-mono leading-relaxed">{memory.fact}</p>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}

          {activeTab === 'vision' && (
            <div className="flex-1 p-8 overflow-y-auto z-10 flex flex-col items-center justify-center">
               <div className="text-center max-w-sm w-full">
                  <Eye size={36} className="mx-auto text-cyan-500 mb-4 opacity-70" />
                  <h2 className="text-xs tracking-[0.3em] uppercase font-bold text-cyan-100 mb-2">Visual Core</h2>
                  <p className="text-[11px] text-gray-500 font-mono mb-6">Transmit optic frame feed directly to JARVIS logical layer.</p>
                  
                  <label className="cursor-pointer group block border-2 border-dashed border-gray-900 hover:border-cyan-800/50 rounded-2xl p-8 transition-colors bg-[#080808]">
                    <input type="file" className="hidden" accept="image/*" onChange={handleImageUpload} />
                    <span className="font-mono text-[10px] tracking-widest text-gray-500 group-hover:text-cyan-400 uppercase transition-colors">Load Optical Stream</span>
                  </label>
               </div>
            </div>
          )}

          {/* Right Live Terminal Monitor */}
          <div className="hidden lg:flex w-72 border-l border-gray-800/40 bg-[#060606] flex-col z-10 font-mono">
            <div className="p-4 border-b border-gray-800/50">
              <h3 className="text-[10px] tracking-[0.25em] text-gray-500 uppercase flex items-center">
                <Terminal size={12} className="mr-2" /> Live Diagnostic Logs
              </h3>
            </div>
            <div className="flex-1 overflow-y-auto p-4 text-[9px] space-y-3 scrollbar-none">
              {systemLogs.map((log, i) => (
                <div key={i} className={`flex flex-col ${
                  log.type === 'error' ? 'text-red-400' : 
                  log.type === 'success' ? 'text-green-400' : 'text-gray-500'
                }`}>
                  <span className="opacity-40">[{log.time}]</span>
                  <span className="mt-0.5 leading-normal">{log.msg}</span>
                </div>
              ))}
              {systemLogs.length === 0 && (
                <div className="text-gray-700 italic text-[9px]">Sys logs standard...</div>
              )}
            </div>
          </div>

        </div>
      </div>
    </div>
  );
}
