// Runs a workflow module. The module runs in a second Node process with no permissions;
// its only way out is host.agent, which this process carries out.
import { spawn, fork } from "node:child_process";
import { readFileSync, writeFileSync, mkdirSync } from "node:fs";
import { fileURLToPath } from "node:url";
import path from "node:path";

const self = fileURLToPath(import.meta.url);
const [mode, ...rest] = process.argv.slice(2);

if (mode === "sandbox") {
  const [source, rawArgs] = rest;
  const waiting = new Map();
  let next = 0;
  process.on("message", (m) => {
    const take = waiting.get(m.id);
    waiting.delete(m.id);
    if (m.error) take.reject(new Error(m.error));
    else take.resolve(m.outcome);
  });
  const ask = (message) => {
    const id = ++next;
    const outcome = new Promise((resolve, reject) => waiting.set(id, { resolve, reject }));
    outcome.catch(() => {});
    process.send({ id, ...message });
    return outcome;
  };
  const tool = (name, args = {}) => ask({ tool: String(name), args });
  globalThis.host = Object.freeze({
    agent(prompt, options = {}) {
      const outcome = ask({ prompt: String(prompt), options });
      return { wait: () => outcome };
    },
    run: (command) => tool("bash", { command: String(command) }),
    mcp: Object.freeze({
      listServers: async () => (await tool("__mcp_servers")).text.split("\n").filter(Boolean),
      listTools: async (server) => (await tool("__mcp_tools", { server })).text.split("\n").filter(Boolean),
      call: (server, name, args = {}) => tool(`mcp__${server}__${name}`, args),
    }),
  });
  try {
    const module = await import("data:text/javascript;base64," + Buffer.from(source).toString("base64"));
    const result = await module.default(JSON.parse(rawArgs));
    process.send({ done: typeof result === "string" ? result : JSON.stringify(result ?? null, null, 2) }, () => process.exit(0));
  } catch (error) {
    process.send({ failed: String(error?.message ?? error) }, () => process.exit(0));
  }
} else {
  const split = rest.indexOf("--");
  const [file, rawArgs, runDir, name, budgetText, policy, deliver] = rest.slice(0, split);
  const agent = rest.slice(split + 1);
  const budget = Number(budgetText);
  let spent = 0;
  let running = 0;
  const queue = [];
  const status = { name, state: "running", agents: [] };
  mkdirSync(runDir, { recursive: true });
  const save = () => writeFileSync(path.join(runDir, "status.json"), JSON.stringify(status));
  save();

  const runAgent = (prompt, options) =>
    new Promise((resolve) => {
      const args = [...agent.slice(1), "--approval", options.readonly ? "deny" : policy];
      if (options.model) args.push("--model", String(options.model));
      let asked = prompt;
      if (options.schema) asked += "\n\nAnswer with only JSON matching this schema:\n" + JSON.stringify(options.schema);
      const child = spawn(agent[0], [...args, "--", asked], { stdio: ["ignore", "pipe", "pipe"], env: { ...process.env, BLOOD_GROK_SUBAGENT: "workflow" } });
      let out = "";
      let err = "";
      child.stdout.on("data", (d) => (out += d));
      child.stderr.on("data", (d) => (err += d));
      child.on("error", (e) => resolve({ status: "failed", text: e.message }));
      child.on("close", (code) => {
        const outcome = { status: code === 0 ? "completed" : "failed", text: (code === 0 ? out : out + err).trim() };
        if (options.schema && code === 0) {
          try {
            outcome.structured = JSON.parse(outcome.text.replace(/^```(json)?\s*|\s*```$/g, ""));
          } catch {
            outcome.status = "failed";
          }
        }
        resolve(outcome);
      });
    });

  const pump = () => {
    while (running < 8 && queue.length) {
      running++;
      queue.shift()();
    }
  };

  const sandbox = fork(self, ["sandbox", readFileSync(file, "utf8"), rawArgs], {
    execArgv: ["--permission", `--allow-fs-read=${self}`],
    stdio: ["ignore", "ignore", "pipe", "ipc"],
    env: {},
  });
  let trouble = "";
  sandbox.stderr.on("data", (d) => (trouble += d));
  let finished = false;
  const finish = (state, text) => {
    if (finished) return;
    finished = true;
    status.state = state;
    save();
    const message = `Workflow "${name}" ${state}.\n\n${text}`;
    writeFileSync(path.join(runDir, "result.txt"), message);
    if (deliver) {
      mkdirSync(deliver, { recursive: true });
      writeFileSync(path.join(deliver, `workflow-${process.pid}.txt`), message);
    }
    process.stdout.write(message + "\n");
    process.exit(state === "finished" ? 0 : 1);
  };
  // One tool call, under the same rules, hooks and approvals as the model's own calls.
  const runTool = (m) => {
    const args = [...agent.slice(1), "--approval", policy, "--tool-call", m.tool, "--tool-args", JSON.stringify(m.args)];
    const child = spawn(agent[0], args, { stdio: ["ignore", "pipe", "pipe"] });
    let out = "";
    let err = "";
    child.stdout.on("data", (d) => (out += d));
    child.stderr.on("data", (d) => (err += d));
    child.on("close", () => {
      let outcome;
      try {
        outcome = JSON.parse(out.trim().split("\n").pop());
      } catch {
        outcome = { ok: false, text: (out + err).trim() };
      }
      if (sandbox.connected) sandbox.send({ id: m.id, outcome });
    });
  };

  sandbox.on("message", (m) => {
    if (m.done !== undefined) return finish("finished", m.done);
    if (m.failed !== undefined) return finish("failed", m.failed);
    if (m.tool !== undefined) return runTool(m);
    if (spent >= budget) return sandbox.send({ id: m.id, error: `agent budget of ${budget} is spent` });
    spent++;
    const entry = { label: String(m.options.label ?? `agent-${spent}`), state: "queued" };
    status.agents.push(entry);
    queue.push(async () => {
      entry.state = "running";
      save();
      const outcome = await runAgent(m.prompt, m.options);
      entry.state = outcome.status;
      save();
      running--;
      if (sandbox.connected) sandbox.send({ id: m.id, outcome });
      pump();
    });
    pump();
  });
  sandbox.on("exit", (code) => setTimeout(() => finish("failed", trouble || `the module stopped with code ${code}`), 100));
}
