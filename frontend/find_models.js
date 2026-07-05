async function test() {
  const response = await fetch(`https://openrouter.ai/api/v1/models`);
  const data = await response.json();
  const geminiModels = data.data.filter(m => m.id.includes('gemini'));
  console.log(geminiModels.map(m => m.id).join('\n'));
}

test();
