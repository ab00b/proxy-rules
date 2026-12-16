// Applied to the upstream request entry only. Surge supplies the key at runtime.
export const args = {
  Provider: "openai", OpenAIKey: "runtime", OpenAIModel: "gpt-6.3-astra",
  EnableChat: "1", EnableCompose: "0", EnableVision: "0", LogLevel: "WARN", Timeout: "85",
};

export function searchOptions(system) {
  return {
    instructions: system + "\n需要最新信息、实时数据或用户要求查证时，先使用 web_search，优先官方来源，保留行内可点击的出处链接。若无法查证，明确说明，不要编造。搜索词不包含无关隐私信息。普通对话不必搜索。",
    service_tier: "default", reasoning: { effort: "medium" },
    tools: [{ type: "web_search", external_web_access: true }], tool_choice: "auto",
  };
}

export function cite(part) {
  let text = part.text ?? "";
  const notes = (part.annotations ?? []).filter(n => n.type === "url_citation" && /^https?:\/\//i.test(n.url));
  for (const note of notes.sort((a, b) => b.end_index - a.end_index)) {
    if (text.includes(note.url)) continue;
    const link = " [" + note.url.split("/")[2] + "](" + note.url.replace(/\)/g, "%29") + ")";
    const end = Number.isInteger(note.end_index) ? note.end_index : text.length;
    text = text.slice(0, end) + link + text.slice(end);
  }
  return text;
}

export async function send(post, request) {
  if (request.url !== "https://api.openai.com/v1/responses" || request.method !== "POST")
    throw new Error("Unexpected destination");
  const key = globalThis.$argument;
  if (!key || typeof key !== "string") throw new Error("Missing OpenAI key");
  const response = await post({
    ...request, redirection: false,
    headers: { ...request.headers, Authorization: "Bearer " + key },
  });
  const summary = { time: Date.now(), status: response.status };
  try {
    const json = JSON.parse(response.body);
    const output = json.output ?? [];
    summary.model = json.model;
    summary.effort = json.reasoning?.effort;
    summary.completion = json.status;
    summary.web = output.filter(x => x.type === "web_search_call")
      .map(x => ({ action: x.action?.type, status: x.status }));
    summary.citations = output.flatMap(x => x.content ?? []).flatMap(p => p.annotations ?? [])
      .filter(n => n.type === "url_citation").length;
  } catch { /* A non-JSON response only has HTTP diagnostics. */ }
  globalThis.$persistentStore.write(JSON.stringify(summary), "SiriAstra.Last");
  return response;
}
