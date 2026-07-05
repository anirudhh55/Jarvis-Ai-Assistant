import fs from 'fs';

const envContent = fs.readFileSync('.env', 'utf-8');
const match = envContent.match(/VITE_OPENROUTER_API_KEY="(.*?)"/);
const apiKey = match ? match[1] : '';

async function test() {
  const payload = {
    model: "google/gemini-2.5-flash",
    max_tokens: 1000,
    messages: [
      { role: "system", content: "You are JARVIS." },
      { role: "user", content: "Hello" }
    ]
  };

  console.log("Sending request with API Key:", apiKey.substring(0, 15) + "...");
  const response = await fetch(`https://openrouter.ai/api/v1/chat/completions`, {
    method: 'POST',
    headers: { 
      'Content-Type': 'application/json',
      'Authorization': `Bearer ${apiKey}`
    },
    body: JSON.stringify(payload)
  });

  if (!response.ok) {
    const text = await response.text();
    console.error(`Error ${response.status}:`, text);
  } else {
    const data = await response.json();
    console.log("Success:", data);
  }
}

test();
