import { App } from "@modelcontextprotocol/ext-apps";

const app = new App({ name: "HaGemDex", version: "1.0.0" }, {});
const el = (id) => document.getElementById(id);
let zh = navigator.language.toLowerCase().startsWith("zh");
const tr = (cn, en) => (zh ? cn : en);
document.documentElement.lang = zh ? "zh-CN" : "en";
function translateStatic() {
  document.documentElement.lang = zh ? "zh-CN" : "en";
  if (zh) return;
  for (const node of document.querySelectorAll("[data-en]"))
    node.textContent = node.dataset.en;
  for (const node of document.querySelectorAll("[data-hint]")) {
    node.title = node.dataset.hint;
    node.setAttribute("aria-label", node.title);
  }
}
let modes, stageLabels, reviewLabels, accessLabels;
function localize() {
  translateStatic();
  modes = {
    discuss: {
      label: tr("一起推演", "Discuss"),
      button: tr("开始推演", "Discuss"),
      hint: tr(
        "比较两个思路，或只出一份计划。可以写下你最在意的取舍。",
        "Compare alternatives or ask for a plan. What matters most?",
      ),
      directive: tr(
        "先从当前讨论提出可选方向，让 Codex 只读核对项目与权衡，再综合双方建议。这轮只讨论，双方都不改文件。",
        "Propose options and have Codex check trade-offs in read-only mode. Summarize both views. Neither agent may edit files.",
      ),
    },
    plan: {
      label: tr("先计划再执行", "Plan & run"),
      button: tr("拟计划并执行", "Plan & run"),
      hint: tr(
        "写下目标和边界，让 Codex 列计划。Gemini 审过后会自动开工。",
        "Describe the goal. Gemini reviews the plan and starts work automatically.",
      ),
      directive: tr(
        "让 Codex 先只读拟计划。你按需求、边界和验收条件审计划，通过后立即自动派工；有关键取舍才回来问我。最后核对实际改动和测试。",
        "Ask Codex for a read-only plan. Review the scope and acceptance criteria. Proceed immediately after approval. Ask me about trade-offs that affect direction. Verify the changes and tests.",
      ),
    },
    execute: {
      label: tr("直接执行", "Execute"),
      button: tr("交给 Codex", "Run task"),
      hint: tr(
        "写下要交付的改动，以及怎样算完成。Codex 会实现并测试。",
        "Describe the change and how to check it.",
      ),
      directive: tr(
        "整理当前对话的目标、边界和验收条件，直接交给 Codex 实现测试。你核对实际变更（含新增文件）与关键测试，有遗漏就登记并发回修正。",
        "Brief Codex to implement and test. Inspect changes including new files, run key tests independently and send any gaps back.",
      ),
    },
  };
  stageLabels = {
    discuss: tr("Codex 推演", "Codex analysis"),
    plan: tr("Codex 拟计划", "Codex planning"),
    execute: tr("Codex 执行", "Codex working"),
  };
  reviewLabels = {
    discuss: tr("Gemini 汇总", "Gemini summary"),
    plan: tr("Gemini 审计划", "Gemini plan review"),
    execute: tr("Gemini 验收", "Gemini verification"),
  };
  accessLabels = {
    project: tr("仅项目写入", "Project only"),
    network: tr("项目写入 + 联网下载", "Project + network"),
    full: tr("完全访问 · GPU + 联网", "Full access · GPU + network"),
  };
}
const busyStates = new Set([
  "requested",
  "running",
  "review",
  "approved",
  "needs_changes",
]);
const clock = (value) =>
  new Date(value * 1000).toLocaleTimeString(navigator.language, {
    hour: "2-digit",
    minute: "2-digit",
  });
let mode = "discuss",
  ready = false,
  canSend = false,
  sending = false,
  refreshing = false;
let submission = null,
  active = null,
  error = "",
  sentAt = 0;
let recent = [],
  listKey = "",
  selected = null,
  detailKey = "";

function phase(row) {
  const labels = {
    requested: tr("等待派工", "Ready"),
    approved: tr("计划已通过", "Plan approved"),
    needs_changes: tr("待修正", "Rework"),
    waiting_input: tr("等你决定", "Your input"),
    cancelled: tr("已撤回", "Cancelled"),
    blocked: tr("遇到阻塞", "Blocked"),
    passed:
      row.mode === "discuss"
        ? tr("推演完成", "Discussed")
        : tr("验收通过", "Verified"),
  };
  if (row.state === "running") return stageLabels[row.stage];
  if (row.state === "review") return reviewLabels[row.stage];
  return labels[row.state] || row.state;
}
function submissionId() {
  if (typeof crypto.randomUUID === "function") return crypto.randomUUID();
  // Some embedded views expose random bytes but omit the secure-context UUID helper.
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  bytes[6] = (bytes[6] & 15) | 64;
  bytes[8] = (bytes[8] & 63) | 128;
  const hex = Array.from(bytes, (byte) =>
    byte.toString(16).padStart(2, "0"),
  ).join("");
  return [
    hex.slice(0, 8),
    hex.slice(8, 12),
    hex.slice(12, 16),
    hex.slice(16, 20),
    hex.slice(20),
  ].join("-");
}
let executionAccess = "network";
function directive({ id, mode, instruction, access, route }) {
  return [
    "【HaGemDex · " + modes[mode].label + "】",
    instruction
      ? tr("我这一轮的要求：\n", "My request for this turn\n") + instruction
      : tr("请沿用我们当前讨论的需求。", "Use our current discussion."),
    (route === "handover"
      ? tr(
          "工作台会新建 Codex 会话并附上同项目交接记录，请补充本对话已确定的关键决策、进度和遗留问题。",
          "A new worker receives a handover. Include prior decisions, progress and open questions.",
        )
      : route === "fresh"
        ? tr(
            "这次使用新会话独立处理，只整理当前任务所需内容。",
            "Use a fresh worker with only the context this task requires.",
          )
        : "") +
      modes[mode].directive +
      (access !== "project"
        ? tr("本单 Codex 执行权限为「", " Selected execution permission — ") +
          accessLabels[access] +
          tr(
            "」，请交给工作台执行，拟计划时仍只读。",
            ". Use HaGemDex. Planning remains read-only.",
          )
        : ""),
    tr(
      "请用HaGemDex 的 hgd_execute_handoff，编号 ",
      "Use hgd_execute_handoff with id ",
    ) +
      id +
      tr(
        "，首次 attempt=1。结合本对话整理任务和项目绝对目录，目录不明确时问我。等待每轮报告，用 hgd_review_handoff 记录意见，按返回的 next 继续，最后用中文告诉我结论。",
        " and attempt=1. Summarize our discussion and use the absolute project directory. Ask if ambiguous. Wait for each report, record your assessment with hgd_review_handoff and follow next. Respond in English.",
      ),
  ].join("\n\n");
}
async function tool(name, args = {}) {
  const result = await app.callServerTool({ name, arguments: args });
  const text = result.content?.find((x) => x.type === "text")?.text;
  if (result.isError)
    throw new Error(text || tr("工具调用失败", "Tool call failed"));
  return result.structuredContent ?? JSON.parse(text);
}
function element(tag, cls, text) {
  const node = document.createElement(tag);
  node.className = cls;
  node.textContent = text;
  return node;
}
function paintBridge() {
  const row = active;
  const stage = row?.stage || mode;
  const roles = {
    discuss: [
      tr("提出方向 · 汇总", "Options & summary"),
      tr("只读推演", "Read-only"),
    ],
    plan: [tr("整理目标 · 审计划", "Brief & review"), tr("拟定计划", "Plan")],
    execute: [
      tr("派工 · 验收", "Brief & verify"),
      tr("实现与测试", "Build & test"),
    ],
  };
  const handoffs = {
    requested: [
      "gemini",
      "→",
      tr("等待 Gemini 整理任务", "Waiting for Gemini"),
    ],
    running: ["codex", "→", stageLabels[stage] + tr("中", "…")],
    review: [
      "gemini",
      "←",
      tr("报告已交回 · ", "Report ready · ") + reviewLabels[stage],
    ],
    approved: [
      "codex",
      "→",
      tr("计划已通过 · 等待 Codex 开工", "Plan accepted · Starting Codex"),
    ],
    needs_changes: [
      "codex",
      "→",
      tr(
        "Gemini 已给出修正意见 · 等待返工",
        "Feedback sent · Awaiting revision",
      ),
    ],
    waiting_input: [
      "",
      "Ⅱ",
      tr("已暂停 · 等你决定", "Paused · Your input needed"),
    ],
    blocked: ["", "Ⅱ", tr("协作遇到阻塞", "Blocked · See details below")],
    cancelled: ["", "–", tr("任务已撤回", "Cancelled")],
    passed: [
      "",
      "✓",
      stage === "discuss"
        ? tr("推演完成 · 结论已汇总", "Discussion complete")
        : tr("验收通过", "Verified"),
    ],
  };
  const [owner, direction, caption] = handoffs[row?.state] || [
    "",
    "⇄",
    canSend ? tr("等待派工", "Ready") : tr("协作总览", "Overview"),
  ];
  el("celebrate").hidden = row?.state !== "passed";
  el("wire").hidden = !el("celebrate").hidden;
  el("bridge").dataset.owner = owner;
  el("wire").textContent = direction;
  el("bridge-caption").textContent = caption;
  el("gem-role").textContent = roles[stage][0];
  el("cod-role").textContent = roles[stage][1];
}
const effortChoices = new Map();
let modelCatalog = [];
function effortLabel(level) {
  if (!level) return "";
  const names = {
    none: tr("关闭", "Off"), minimal: tr("最低", "Minimal"),
    low: tr("低", "Low"), medium: tr("中", "Medium"), high: tr("高", "High"),
    xhigh: tr("超高", "Extra high"), max: tr("最高", "Max"),
    ultra: tr("极致", "Ultra"), persistent: tr("持续思考", "Persistent")
  };
  return names[level] || level;
}
function updateEffort() {
  const model = modelCatalog.find(item => item.id === el("model").value);
  const picker = el("effort");
  const levels = model?.efforts || [];
  const remembered = effortChoices.get(model?.id);
  picker.title = tr("思考程度", "Reasoning effort");
  picker.setAttribute("aria-label", picker.title);
  picker.replaceChildren(...levels.map(level => new Option(effortLabel(level), level)));
  if (!levels.length) picker.add(new Option(tr("跟随会话", "Session"), ""));
  else if (levels.includes(remembered)) picker.value = remembered;
  else if (levels.includes(model.defaultEffort)) picker.value = model.defaultEffort;
  else picker.add(new Option(tr("默认", "Default"), "", true, true), 0);
  picker.disabled = !levels.length || loadingModels || sending;
}
el("model").onchange = updateEffort;
el("effort").onchange = () => effortChoices.set(el("model").value, el("effort").value);
let loadingModels = true;
function stalePane(err) {
  return /no enabled MCP App with resource/i.test(err.message);
}
async function loadModels() {
  if (sending) return;
  loadingModels = true;
  const select = el("model");
  const previous = select.value;
  el("model-error").textContent = "";
  paint();
  try {
    const { models, default: preferred } = await tool("hgd_workbench_models");
    if (!models?.length)
      throw new Error(tr("本机未返回可用模型。", "No available models."));
    modelCatalog = models;
    const options = models.map(
      ({ id, label }) =>
        new Option(
          label + (id === preferred ? tr(" · 默认", " · Default") : ""),
          id,
        ),
    );
    select.replaceChildren(...options);
    select.title = tr("GPT 模型", "GPT model");
    if (models.some((item) => item.id === previous)) select.value = previous;
    else if (models.some((item) => item.id === preferred))
      select.value = preferred;
    if (previous && select.value !== previous) {
      el("model-error").textContent = tr(
        "原模型已不在列表里，请核对本轮选择。",
        "Previous model unavailable. Check selection.",
      );
    }
  } catch (err) {
    if (!previous)
      select.replaceChildren(
        new Option(tr("沿用会话设置", "Session settings"), ""),
      );
    el("model-error").textContent = stalePane(err)
      ? tr(
          "当前面板地址已过期。请关闭右侧工作台标签，再从原聊天的插件菜单重新打开。",
          "Close this pane and reopen HaGemDex from this chat.",
        )
      : tr(
          "读取模型失败，可点 ↻ 重试。",
          "Cannot read models. Retry with ↻. ",
        ) + err.message;
  } finally {
    loadingModels = false;
    updateEffort();
    paint();
  }
}
let routeVersion = 0;
let loadingWorkers = false;
async function changeRoute() {
  const version = ++routeVersion;
  const route = el("route").value;
  const source = el("source");
  const resume = route === "resume";
  el("source-row").hidden = !resume && route !== "handover";
  el("preview").hidden = true;
  el("preview").open = false;
  source.replaceChildren();
  el("route-note").textContent = {
    continue: "",
    fresh: tr(
      "下次发送时新建 Codex 会话，保留原会话，不附工作台历史。",
      "Creates a fresh session without a handover. Keeps the original.",
    ),
    handover: tr(
      "默认交接当前聊天同项目的最近六轮。选定历史会话可预览。",
      "Pass up to six recent rounds. Pick a previous worker to preview.",
    ),
    resume: tr(
      "按会话尾号选择。仅能切回本聊天、同项目的执行者。",
      "Choose a worker from this conversation and project.",
    ),
  }[route];
  loadingWorkers = !el("source-row").hidden;
  paint();
  if (!loadingWorkers) return;
  source.add(
    new Option(
      resume
        ? tr("请选择历史执行者", "Select a worker")
        : tr("自动匹配当前聊天和项目", "Match this chat and project"),
      "",
    ),
  );
  try {
    const { workers } = await tool("hgd_worker_options");
    if (version !== routeVersion) return;
    for (const item of workers) {
      const title =
        item.thread.slice(-8) + " · " + item.title + " · " + item.cwd;
      source.add(new Option(title, item.id));
    }
    if (!workers.length)
      el("route-note").textContent = tr(
        "暂无可选历史执行者。",
        "No workers yet.",
      );
  } catch (err) {
    if (version === routeVersion) el("route-note").textContent = err.message;
  } finally {
    if (version === routeVersion) {
      loadingWorkers = false;
      paint();
    }
  }
}
el("route").onchange = changeRoute;
el("source").onchange = async () => {
  const id = el("source").value;
  const version = ++routeVersion;
  el("preview").hidden = !id || el("route").value !== "handover";
  paint();
  if (el("preview").hidden) return;
  el("preview-text").textContent = tr("正在整理…", "Preparing…");
  try {
    const result = await tool("hgd_worker_preview", { id });
    if (version === routeVersion)
      el("preview-text").textContent =
        result.summary || tr("暂无记录", "No records");
  } catch (err) {
    if (version === routeVersion) el("preview-text").textContent = err.message;
  }
};
function paint() {
  paintBridge();
  const locked =
    sending || (submission && (!active || busyStates.has(active.state)));
  el("composer").hidden = !ready || !canSend;
  el("global").hidden = !ready || canSend;
  const needsSource = el("route").value === "resume" && !el("source").value;
  el("route").disabled = Boolean(locked);
  el("source").disabled = Boolean(locked) || loadingWorkers;
  el("dispatch").disabled =
    !canSend ||
    loadingModels ||
    loadingWorkers ||
    needsSource ||
    Boolean(locked);
  el("model").disabled = loadingModels || sending;
  el("effort").disabled = loadingModels || sending || !modelCatalog.find(item => item.id === el("model").value)?.efforts?.length;
  const access = el("access");
  access.disabled = sending || mode === "discuss";
  access.options[0].textContent =
    mode === "discuss" ? tr("只读推演", "Read-only") : accessLabels.project;
  el("access-note").classList.toggle("error", access.value === "full");
  el("access-note").textContent =
    mode === "discuss"
      ? tr(
          "需要 GPU 或下载时，请切到执行模式。",
          "Read-only. Choose an execution mode to download or use GPU.",
        )
      : access.value === "full"
        ? tr(
            "本单执行和返工可访问显卡、网络及项目外文件，命令不会逐条确认。",
            "Includes GPU, network and files outside the project. Commands run without individual confirmation for this ticket and its revisions.",
          )
        : access.value === "network"
          ? tr(
              "本单执行和返工可联网，文件写入仅限项目。",
              "Network enabled. Writes limited to the project.",
            )
          : tr(
              "仅本单限制为项目写入，下一单默认项目写入和联网。",
              "Project only for this ticket. The next uses project + network.",
            );
  el("reload-models").disabled = loadingModels || sending;
  el("modes").disabled = sending;
  el("instruction").placeholder = modes[mode].hint;
  el("cta").textContent = sending
    ? tr("正在发送…", "Sending…")
    : locked
      ? tr("本轮处理中", "In progress")
      : modes[mode].button;
  el("notice").textContent = error;
  el("recovery").hidden =
    !submission ||
    sending ||
    (active && active.state !== "requested") ||
    (!error && Date.now() - sentAt < 20000);
  el("current").hidden = !active;
  if (!active) return;
  el("active-title").textContent = active.title || modes[active.mode].label;
  el("phase").textContent = phase(active);
  el("feedback").textContent = active.note || "";
  el("revise").hidden = !["blocked", "waiting_input"].includes(active.state);
  el("worker").textContent = [
    active.model, effortLabel(active.effort),
    active.stage === "execute"
      ? accessLabels[active.access]
      : tr("只读", "Read-only"),
    active.thread && tr("Codex 会话 · ", "Codex · ") + active.thread.slice(-8),
  ]
    .filter(Boolean)
    .join("　");
  el("worker").title = active.thread || "";
  const stages = active.mode === "plan" ? ["plan", "execute"] : [active.mode];
  const steps = [];
  for (const stage of stages) {
    for (const reviewing of [false, true]) {
      const step = element(
        "li",
        "",
        reviewing ? reviewLabels[stage] : stageLabels[stage],
      );
      step.dataset.agent = reviewing ? "gemini" : "codex";
      const inReview = [
        "review",
        "approved",
        "passed",
        "waiting_input",
        "needs_changes",
      ].includes(active.state);
      if (
        stage === active.stage &&
        reviewing === inReview &&
        ![
          "requested",
          "cancelled",
          "passed",
          "blocked",
          "waiting_input",
          "needs_changes",
          "approved",
        ].includes(active.state)
      ) {
        step.className = "now";
        step.setAttribute("aria-current", "step");
      }
      steps.push(step);
    }
  }
  el("steps").replaceChildren(...steps);
}
function displayReport(box, report) {
  if (report.handover) {
    const details = document.createElement("details");
    details.append(
      element("summary", "", tr("本次交接摘要", "Handover")),
      element("p", "note", report.handover),
    );
    box.append(details);
  }
  if (report.instruction)
    box.append(
      element(
        "p",
        "note",
        tr("本轮要求 · ", "Request · ") + report.instruction,
      ),
    );
  for (const round of report.rounds || []) {
    const block = document.createElement("details");
    block.append(
      element(
        "summary",
        "",
        stageLabels[round.stage] +
          tr(" · 第 ", " · Round ") +
          round.attempt +
          tr(" 轮", " "),
      ),
    );
    block.append(element("p", "", round.text));
    const files = (round.changed_files || [])
      .map((f) => f.path)
      .filter(Boolean);
    if (files.length)
      block.append(
        element("p", "sub", tr("改动文件 · ", "Files · ") + files.join("、")),
      );
    if (round.summary)
      block.append(
        element("p", "note", reviewLabels[round.stage] + " · " + round.summary),
      );
    box.append(block);
  }
}
function paintList() {
  const key = JSON.stringify([recent, selected]);
  if (listKey === key) return;
  listKey = key;
  const list = el("items");
  const focus = list.contains(document.activeElement)
    ? document.activeElement.closest(".entry")?.dataset.id
    : null;
  const oldDetail = list.querySelector(".detail");
  list.replaceChildren();
  el("empty").hidden = recent.length > 0;
  let nextDetailKey = "";
  for (const row of recent) {
    const entry = element("div", "entry", "");
    entry.dataset.id = row.id;
    const btn = element("button", "row", "");
    const expanded = selected === row.id;
    btn.setAttribute("aria-expanded", String(expanded));
    const name = row.title || modes[row.mode].label;
    btn.title = name;
    btn.append(
      element("span", "row-title", name),
      element("time", "stamp", clock(row.updated)),
      element(
        "span",
        "tag" + (row.state === "passed" ? " done" : ""),
        phase(row),
      ),
    );
    btn.onclick = () => {
      selected = expanded ? null : row.id;
      paintList();
    };
    entry.append(btn);
    list.append(entry);
    if (focus === row.id) btn.focus({ preventScroll: true });
    if (!expanded) continue;
    nextDetailKey = JSON.stringify([
      row.id,
      row.attempt,
      row.state,
      row.updated,
    ]);
    if (detailKey === nextDetailKey && oldDetail) {
      entry.append(oldDetail);
      continue;
    }
    const box = element("div", "detail", "");
    box.append(
      element(
        "p",
        "sub",
        [
          modes[row.mode].label,
          row.model, effortLabel(row.effort),
          row.mode === "discuss"
            ? tr("只读", "Read-only")
            : accessLabels[row.access],
          row.cwd,
        ]
          .filter(Boolean)
          .join(" · "),
      ),
    );
    if (row.thread)
      box.append(
        element("p", "sub", tr("Codex 会话 · ", "Codex · ") + row.thread),
      );
    if (row.note) box.append(element("p", "note", row.note));
    entry.append(box);
    tool("hgd_workbench_report", { id: row.id })
      .then((report) => {
        if (box.isConnected) displayReport(box, report);
      })
      .catch((err) => {
        if (box.isConnected) box.append(element("p", "note", err.message));
        listKey = detailKey = "";
      });
  }
  detailKey = nextDetailKey;
}
async function refresh() {
  if (!ready || refreshing) return;
  refreshing = true;
  const id = submission?.prepared && submission.id;
  try {
    const result = await tool("hgd_workbench_status", id ? { id } : {});
    if (id && id === submission?.id && result.current) active = result.current;
    recent = result.recent;
    el("connection").textContent = tr("已连接", "Connected");
    el("connection").dataset.online = "true";
    el("connection").title = "";
    paintList();
    paint();
  } catch (err) {
    el("connection").textContent = stalePane(err)
      ? tr("请重新打开面板", "Reopen pane")
      : tr("读取状态失败", "Status unavailable");
    el("connection").dataset.online = "false";
    el("connection").title = err.message;
  } finally {
    refreshing = false;
  }
}
async function prepare(snapshot) {
  const { id, mode, instruction, model, access, route, source } = snapshot;
  const result = await tool("hgd_prepare_handoff", {
    id,
    mode,
    instruction,
    access,
    route,
    ...(source ? { source } : {}),
    ...(model ? { model } : {}),
    ...(snapshot.effort ? { effort: snapshot.effort } : {}),
  });
  if (result.id !== id)
    throw new Error(
      tr(
        "当前连接仍在使用旧版服务，请重新打开工作台。",
        "Reopen HaGemDex to load the current service.",
      ),
    );
  snapshot.prepared = true;
}
async function dispatch(retry = false) {
  if (sending || !canSend || (!retry && el("dispatch").disabled)) return;
  sending = true;
  error = "";
  try {
    if (!retry) {
      submission = {
        id: submissionId(),
        mode,
        route: el("route").value,
        source: el("source").value,
        access: mode === "discuss" ? "project" : el("access").value,
        model: el("model").value,
        effort: el("effort").value,
        instruction: el("instruction").value,
        prepared: false,
      };
      active = {
        mode,
        access: submission.access,
        model: submission.model,
        effort: submission.effort,
        stage: mode,
        state: "requested",
      };
    }
    const snapshot = submission;
    const message = directive(snapshot);
    el("prompt").value = message;
    paint();
    if (!snapshot.prepared) await prepare(snapshot);
    sentAt = Date.now();
    const reply = await app.sendMessage({
      role: "user",
      content: [{ type: "text", text: message }],
    });
    if (reply?.isError)
      throw new Error(tr("当前对话未确认接收。", "Delivery unconfirmed."));
    el("route").value = "continue";
    changeRoute();
    executionAccess = "network";
    el("access").value = mode === "discuss" ? "project" : executionAccess;
    if (el("instruction").value === snapshot.instruction)
      el("instruction").value = "";
  } catch (err) {
    error =
      tr("投递尚未确认。可重发原任务单。", "Retry the same ticket. ") +
      err.message;
  } finally {
    sending = false;
    paint();
    await refresh();
  }
}

el("access").onchange = (event) => {
  executionAccess = event.target.value;
  paint();
};
el("modes").onchange = (event) => {
  mode = event.target.value;
  el("access").value = mode === "discuss" ? "project" : executionAccess;
  paint();
};
el("dispatch").onclick = () => dispatch();
el("retry").onclick = () => dispatch(true);
el("instruction").onkeydown = (event) => {
  if (
    event.ctrlKey &&
    event.key === "Enter" &&
    !event.isComposing &&
    event.keyCode !== 229
  ) {
    event.preventDefault();
    dispatch();
  }
};
el("cancel").onclick = async () => {
  if (sending || !submission) return;
  sending = true;
  paint();
  try {
    if (!submission.prepared) await prepare(submission);
    await tool("hgd_cancel_pending", { id: submission.id });
    error = "";
  } catch (err) {
    error = err.message;
  } finally {
    sending = false;
    await refresh();
    paint();
  }
};
el("revise").onclick = () => {
  if (!el("instruction").value)
    el("instruction").value = submission?.instruction || "";
  el("instruction").focus();
};
el("refresh").onclick = refresh;
el("reload-models").onclick = loadModels;
function theme(ctx) {
  if (ctx?.theme) document.documentElement.dataset.theme = ctx.theme;
}
app.onhostcontextchanged = theme;
app.ontoolresult = refresh;
async function start() {
  try {
    await app.connect();
    zh = (app.getHostContext()?.locale || navigator.language)
      .toLowerCase()
      .startsWith("zh");
    localize();
    ready = true;
    canSend = Boolean(app.getHostCapabilities()?.message);
    theme(app.getHostContext());
    paint();
    if (canSend) loadModels();
    await refresh();
    setInterval(() => {
      if (!document.hidden) refresh();
    }, 3000);
  } catch (err) {
    el("connection").textContent = tr("连接失败", "Offline");
    el("connection").title = err.message;
  }
}
start();
