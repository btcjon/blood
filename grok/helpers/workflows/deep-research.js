/**
 * ---
 * name: deep-research
 * description: Research a question, check each claim separately, and report only what holds up
 * ---
 */
export default async function deepResearch(args) {
  const query = args?.query;
  if (!query) return "Say what to research: /deep-research <question>";
  const list = { type: "object", properties: { items: { type: "array", items: { type: "string" } } }, required: ["items"] };
  const plan = await host.agent(`Split this research question into at most 4 narrow questions: ${query}`, { readonly: true, schema: list }).wait();
  const questions = (plan.structured?.items ?? [query]).slice(0, 4);
  const found = await Promise.all(
    questions.map((q) =>
      host.agent(`Research this with your search tools and list factual claims, each ending with its source URL or file path: ${q}`, { readonly: true }).wait(),
    ),
  );
  const checked = await Promise.all(
    found.filter((f) => f.status === "completed").map((f) =>
      host
        .agent(`Check each claim below against its source. Repeat only the claims you could confirm, with their sources, then list what you could not confirm.\n\n${f.text}`, { readonly: true })
        .wait(),
    ),
  );
  const good = checked.filter((c) => c.status === "completed").map((c) => c.text);
  const report = await host
    .agent(`Write a concise cited report answering "${query}" from these checked notes. Use only confirmed claims. Mark the report Partial if anything was not confirmed.\n\n${good.join("\n\n---\n\n")}`, { readonly: true })
    .wait();
  const lost = found.length - good.length;
  return report.text + (lost ? `\n\nPartial: ${lost} research branch(es) failed.` : "");
}
