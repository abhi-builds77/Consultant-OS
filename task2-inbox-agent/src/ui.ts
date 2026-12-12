import "./ui.css";
import {
  createIcons,
  LayoutDashboard,
  BookOpen,
  Inbox,
  Mic,
  ClipboardCheck,
  ChartNoAxesColumn,
  Settings,
  ChevronDown,
  ChevronRight,
  ChevronLeft,
  ChevronsUpDown,
  ArrowRight,
  ArrowUp,
  Plus,
  FileText,
  Folder,
  MessagesSquare,
  RefreshCw,
  Clock,
  Search,
  X,
  PanelLeft,
  Bell,
  Sparkles,
  Check,
  ShieldCheck,
  Send,
  ThumbsUp,
  ThumbsDown,
  ExternalLink,
  CalendarDays,
  FileCheck2,
  CircleHelp,
  Database,
  Activity,
  Mail,
  ArrowUpRight,
  SlidersHorizontal,
  CircleCheck,
  Layers,
  TriangleAlert,
  BrainCircuit,
} from "lucide";
import type {
  Workspace,
  Ticket,
  Article,
  Chat,
  Version,
  Project,
  Sync,
} from "./ui-types.js";
import type { Mail as Email, Citation } from "./types.js";
const icons = {
  LayoutDashboard,
  BookOpen,
  Inbox,
  Mic,
  ClipboardCheck,
  ChartNoAxesColumn,
  Settings,
  ChevronDown,
  ChevronRight,
  ChevronLeft,
  ChevronsUpDown,
  ArrowRight,
  ArrowUp,
  Plus,
  FileText,
  Folder,
  MessagesSquare,
  RefreshCw,
  Clock,
  Search,
  X,
  PanelLeft,
  Bell,
  Sparkles,
  Check,
  ShieldCheck,
  Send,
  ThumbsUp,
  ThumbsDown,
  ExternalLink,
  CalendarDays,
  FileCheck2,
  CircleHelp,
  Database,
  Activity,
  Mail,
  ArrowUpRight,
  SlidersHorizontal,
  CircleCheck,
  Layers,
  TriangleAlert,
  BrainCircuit,
};
const draw = () => createIcons({ icons });
const $ = <T extends HTMLElement = HTMLElement>(s: string) =>
  document.querySelector<T>(s)!;
const main = $("main"),
  dialog = $<HTMLDialogElement>("dialog");
const e = (s: unknown) =>
  String(s ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
const icon = (name: string) => `<i data-lucide="${name}"></i>`;
const tile = (i: string, c = "purple") =>
  `<span class="tile ${c}">${icon(i)}</span>`;
const pill = (s: string, c = "gray") =>
  `<span class="pill ${c}">${e(s)}</span>`;
const go = (href: string, s: string, cls = "") =>
  `<a class="${cls}" href="${e(href)}">${s}</a>`;
const btn = (action: string, text: string, cls = "") =>
  `<button type="button" class="${cls}" data-action="${e(action)}">${text}</button>`;
const submit = (s: string) =>
  `<button type="submit" class="primary">${s}</button>`;
const field = (
  name: string,
  label: string,
  v = "",
  type = "text",
  required = true,
) =>
  `<label>${label}<input name="${name}" type="${type}" value="${e(v)}" ${required ? "required" : ""}></label>`;
const area = (name: string, label: string, v = "", rows = 5, required = true) =>
  `<label>${label}<textarea name="${name}" rows="${rows}" ${required ? "required" : ""}>${e(v)}</textarea></label>`;
const form = (action: string, inside: string, cls = "") =>
  `<form data-form="${action}" class="${cls}">${inside}</form>`;
const empty = (s: string) => `<div class="empty">${icon("layers")}${s}</div>`;
const fmt = (d: string) =>
  new Date(d).toLocaleString("en-US", {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
const money = (v: number) =>
  v.toLocaleString("en-US", { style: "currency", currency: "USD" });
const badge = (s: string) =>
  pill(
    s,
    s === "approved" ||
      s === "sent" ||
      s === "answered" ||
      s === "low" ||
      s === "resolved"
      ? "green"
      : s === "high" || s === "failed" || s === "unavailable"
        ? "red"
        : s === "review" || s === "clarification" || s === "open"
          ? "orange"
          : "purple",
  );
const titles = [
  "Overview",
  "Knowledge Brain",
  "Inbox Agent",
  "Meeting Studio",
  "Human Review",
  "Evaluations",
  "Settings",
];
const paths = [
  "",
  "knowledge",
  "inbox",
  "studio",
  "review",
  "evaluations",
  "settings",
];
const glyphs = [
  "layout-dashboard",
  "book-open",
  "inbox",
  "mic",
  "clipboard-check",
  "chart-no-axes-column",
  "settings",
];
const api = "/api/v1/",
  k = api + "knowledge/",
  st = "/studio/";
let ws: Workspace,
  route = "",
  sub = "",
  item = "",
  tab = "",
  tickets: Ticket[] = [],
  docs: Article[] = [],
  samples: Record<string, string> = {},
  timer = 0;
const session = () => localStorage.session || "main";
async function request<T>(path: string, data?: unknown): Promise<T> {
  const r = await fetch(path, {
    method: data === undefined ? "GET" : "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(data),
  });
  const result = await r.json();
  if (!r.ok)
    throw Error(
      typeof result.detail === "string"
        ? result.detail
        : "Check your entries and try again.",
    );
  return result as T;
}
function toast(s: string) {
  const el = $("#toast");
  el.textContent = s;
  el.classList.add("visible");
  window.setTimeout(() => el.classList.remove("visible"), 3800);
}
function modal(title: string, body: string) {
  dialog.innerHTML = `<div class="row spread"><h2>${e(title)}</h2>${btn("close", icon("x"), "plain")}</div>${body}`;
  if (!dialog.open) dialog.showModal();
  draw();
}
const pending = () =>
  ws.mails.filter((m) => ["review", "unavailable"].includes(m.status));
const versions = () => ws.projects?.flatMap((p) => p.versions) || [];
function shell() {
  const current = Math.max(0, paths.indexOf(route));
  const open =
    (ws.stats?.pending || 0) +
    versions().filter((v) =>
      ["draft", "review", "clarification"].includes(v.status),
    ).length;
  $("aside").innerHTML =
    go(
      "/",
      '<img src="/mark.svg" width="32" alt="">Consultant<span>OS</span>',
      "brand",
    ) +
    go(
      "/settings",
      `<b class="business">${e(ws.business[0])}</b><div>${e(ws.business)}</div>${icon("chevrons-up-down")}`,
      "switch",
    ) +
    "<nav>" +
    titles
      .map(
        (name, i) =>
          (i === 0
            ? "<small>Workspace</small>"
            : i === 4
              ? "<small>Management</small>"
              : "") +
          go(
            "/" + paths[i],
            icon(glyphs[i]) +
              name +
              (i === 2 && pending().length
                ? pill(String(pending().length), "purple")
                : i === 4 && open
                  ? pill(String(open))
                  : ""),
            i === current ? "active" : "",
          ),
      )
      .join("") +
    "</nav>" +
    `<div class="aside-end">${btn("help", icon("circle-help") + "Help & shortcuts", "plain")}${go("/settings", '<div class="avatar purple">AD</div><div><b>Admin</b><p>Workspace owner</p></div>' + icon("chevrons-up-down"), "profile")}</div>`;
  $("header").innerHTML =
    `<div class="row crumb">${btn("menu", icon("panel-left"), "plain")}<span>Workspace</span>${icon("chevron-right")}<b>${titles[current]}</b></div><div class="row">${btn("search", icon("search") + "<span>Search workspace</span><kbd>⌘ K</kbd>", "search")}<span class="mode ${ws.live ? "live" : ""}">${ws.live ? "Live mode" : "Demo mode"}</span>${btn("bell", icon("bell"), "plain " + (open + pending().length ? "notify" : ""))}</div>`;
}
const heading = (title: string, summary: string, actions = "") =>
  `<div class="head"><div><h1>${e(title)}</h1><p>${e(summary)}</p></div><div class="row">${actions}</div></div>`;
const tabs = (base: string, labels: string[], current: string) =>
  `<div class="tabs">${labels.map((s, i) => go("/" + base + "/" + s.toLowerCase().split(" ")[0], s, (!current && !i) || current === s.toLowerCase().split(" ")[0] ? "selected" : "")).join("")}</div>`;
const avatar = (m: Email, i: number) =>
  `<span class="avatar ${["lavender", "peach", "mint", "sky", "pink"][i % 5]}">${e(
    (m.name || m.sender)
      .split(" ")
      .map((t) => t[0])
      .join("")
      .slice(0, 2)
      .toUpperCase(),
  )}</span>`;
const listmail = (m: Email, i: number) =>
  go(
    "/inbox/message/" + m.id,
    `${avatar(m, i)}<div class="grow"><b>${e(m.subject)}</b><p>${e(m.name || m.sender)}</p></div>${pill(m.label.intent, ({ Refund: "red", "How-to": "purple", "New project": "blue", "Technical support": "orange", Bug: "orange", Quotation: "green" } as Record<string, string>)[m.label.intent])}${icon("chevron-right")}`,
    "mailrow",
  );
const askBox = (hero = false) =>
  form(
    "ask",
    `<input name="question" required minlength="2" maxlength="5000" autocomplete="off" aria-label="Ask a question" placeholder="${hero ? (innerWidth < 500 ? "Ask a product question…" : "Ask about your product, policies, or settings…") : "Ask a question or follow up…"}"><button aria-label="Ask Knowledge Brain" class="primary">${icon("arrow-up")}</button>`,
    "ask",
  );
function overview() {
  const s = ws.stats,
    v = versions(),
    proposals = v.filter((x) => x.status === "approved").length,
    eligible = ws.policies.filter((p) => p.streak >= 20).length;
  const stats = [
    [
      "book-open",
      "purple",
      "Indexed articles",
      s?.articles,
      s?.latest.length
        ? "Sync " + s.latest[0].status
        : ws.live
          ? "Waiting for sync"
          : "Help center excerpts",
      "/knowledge/library",
    ],
    [
      "inbox",
      "blue",
      "Inbox reviews",
      pending().length,
      eligible + " eligible for automation",
      "/inbox",
    ],
    [
      "clipboard-check",
      "orange",
      "Expert tickets",
      s?.pending,
      "Awaiting an answer",
      "/review",
    ],
    [
      "file-check-2",
      "green",
      "Approved proposals",
      ws.projects ? proposals : null,
      (ws.projects?.length || 0) + " client projects",
      "/studio",
    ],
  ];
  const status = [
    [
      "Knowledge Brain",
      "book-open",
      "purple",
      s ? s.chunks + " indexed passages" : "Unavailable",
      !!s,
      "/knowledge",
    ],
    ["Inbox Agent", "inbox", "blue", "Simulated delivery", true, "/inbox"],
    [
      "Meeting Studio",
      "mic",
      "green",
      ws.projects ? v.length + " scope versions" : "Unavailable",
      !!ws.projects,
      "/studio",
    ],
  ];
  return (
    heading(
      "Workspace overview",
      "Your knowledge, inbox, and consulting projects in one place.",
      btn("new", icon("plus") + "New" + icon("chevron-down"), "primary"),
    ) +
    `<section class="hero"><div class="herotext"><h2>${icon("sparkles")}Ask Knowledge Brain</h2>${askBox(true)}<div class="suggest"><span>Try asking</span>${["How do I import members via CSV?", "How do I edit the footer?"].map((x) => btn("ask:" + x, x)).join("")}</div></div></section>
 <div class="stats">${stats.map(([ic, color, name, value, detail, path]) => go(String(path), `<div class="row">${tile(String(ic), String(color))}${name}</div><strong>${value ?? "—"}</strong><p>${detail}</p>`, "panel metric")).join("")}</div>
 <div class="columns"><section class="panel"><div class="bar"><h2>Review queue ${pill(String(pending().length), "purple")}</h2>${go("/inbox", "View inbox " + icon("arrow-right"), "link")}</div>${pending().slice(0, 5).map(listmail).join("") || empty("Your inbox is clear")}</section>
 <div class="stack"><section class="panel"><div class="bar"><h2>Agent status</h2>${icon("activity")}</div>${status.map(([name, ic, c, d, ok, path]) => go(String(path), tile(String(ic), String(c)) + `<div class="grow"><b>${name}</b><p>${d}</p></div><span class="light ${ok ? "" : "off"}">${ok ? "Online" : "Offline"}</span>`, "mailrow")).join("")}</section>
 <section class="panel usage"><div class="bar"><h2>Model usage</h2>${go("/evaluations", icon("arrow-up-right"), "link")}</div><div class="row spread"><div><b>${ws.metrics.calls}</b><p>Claude calls</p></div><div><b>${ws.metrics.cost == null ? "—" : money(ws.metrics.cost)}</b><p>Estimated spend</p></div></div></section></div></div>`
  );
}
function cites(data: Citation[]) {
  return data
    .map(
      (c) =>
        `<details class="cite"><summary>${icon("book-open")}${e(c.title)}</summary><p>${e(c.excerpt)}</p>${/^https:\/\/|^\/(knowledge\/library|review)#/.test(c.url) ? `<a target="_blank" rel="noopener" href="${e(c.url)}">Open source ${icon("external-link")}</a>` : ""}${c.image?.startsWith("https://") ? `<a target="_blank" rel="noopener" href="${e(c.image)}">Screenshot</a>` : ""}</details>`,
    )
    .join("");
}
async function knowledge() {
  const h =
    heading(
      "Knowledge Brain",
      "Search source material and teach the workspace verified answers.",
      btn("adddoc", icon("plus") + "Add document", "primary"),
    ) + tabs("knowledge", ["Chat", "Library", "Sync history"], sub);
  const s = ws.stats;
  if (!s) return h + empty("Knowledge service unavailable");
  if (sub === "library") {
    docs = await request<Article[]>(k + "documents");
    return (
      h +
      `<section class="panel"><div class="bar"><h2>${s.documents} documents · ${s.descriptions} analyzed screenshots</h2>${btn("urls", "Import URLs")}</div><input class="filter" aria-label="Filter library" placeholder="Find a document…">${docs.map((d) => btn("doc:" + d.id, tile("file-text") + '<b class="grow">' + e(d.title) + "</b>" + pill(d.kind) + icon("chevron-right"), "mailrow find")).join("")}</section>`
    );
  }
  if (sub === "sync") {
    const history = await request<Sync[]>(k + "sync-history");
    return (
      h +
      `<section class="panel pad"><div class="row spread"><h2>Help center sync</h2>${btn("sync", icon("refresh-cw") + (s.syncing ? "Refresh progress" : "Sync now"), "primary")}</div><p>${ws.live ? "Daily checks are enabled." : "Manual sync fetches public pages. Vision is disabled in demo mode."}</p>${
        history
          .map(
            (x) =>
              `<article><b>${fmt(x.started)}</b> ${badge(x.status)}<p>${Object.entries(
                x.counts,
              )
                .map(([a, b]) => b + " " + a)
                .join(" · ")}</p></article>`,
          )
          .join("") || empty("No sync runs yet")
      }</section>`
    );
  }
  const chats = await request<Chat[]>(k + "chat/" + session());
  return (
    h +
    `<div class="panel pad conversation"><div class="row spread"><h2>${s.documents} sources</h2>${btn("clear", "New chat")}</div>${chats.map((c) => `<article><div class="bubble">${e(c.question)}</div><h3>${tile("sparkles")} Knowledge Brain ${badge(c.response.status)}</h3><p class="prose">${e(c.response.answer)}</p>${cites(c.response.citations)}<div class="row">${c.response.expert_ticket_id ? go("/review#" + c.response.expert_ticket_id, "Review ticket #" + c.response.expert_ticket_id, "link") : "Evidence score " + Math.round(c.response.confidence * 100) + "%"}${btn("up:" + c.id, icon("thumbs-up"), "plain")}${btn("down:" + c.id, icon("thumbs-down"), "plain")}</div></article>`).join("") || empty("Ask a product question. Answers link to indexed evidence.")}${askBox()}</div>`
  );
}

function inbox() {
  const h =
    heading(
      "Inbox Agent",
      "Simulated delivery · " +
        (ws.live
          ? "Claude drafting"
          : "Synthetic demo inbox and offline drafts"),
      btn("import", "Import") +
        btn("mail", icon("plus") + "Add email", "primary"),
    ) +
    tabs(
      "inbox",
      ["Messages", "Learning", "Automation", "Audit"],
      sub === "message" ? "messages" : sub,
    );
  if (sub === "automation" || sub === "learning") {
    const automation = sub === "automation";
    return (
      h +
      `<section class="panel pad"><div class="row spread"><h2>${automation ? "20 consecutive unchanged approvals" : "Category guidance"}</h2>${automation ? btn(ws.kill ? "resume" : "stop", ws.kill ? "Resume manual controls" : "Emergency stop", "danger") : ""}</div><p>${automation ? "Only supported single-intent, low-risk how-to drafts can qualify." : "Repeated edits suggest a greeting or closing. Test it before activation."}</p>${ws.policies.map((p, i) => `<article><b>${e(p.key)}</b><div class="row">${automation ? pill(p.streak + " / 20") + badge(p.enabled ? "Enabled" : p.streak >= 20 ? "Eligible" : "Manual") + (p.enabled ? btn("disable:" + i, "Disable") : p.streak >= 20 && !ws.kill ? btn("enable:" + i, "Enable simulation") : "") : pill("v" + p.version) + e(p.guidance || "Default guidance") + (p.candidate ? pill("Suggestion · " + p.candidate, "blue") + btn("test:" + i, "Test") + (p.result?.passed ? btn("approve:" + i, "Apply") : "") : "") + (p.history.length ? btn("rollback:" + i, "Roll back") : "")}</div>${!automation && p.result ? `<p>Style matches · ${p.result.baseline} → ${p.result.improved} of ${p.result.total}</p>` : ""}</article>`).join("") || empty("No reviewed categories yet")}</section>`
    );
  }
  if (sub === "audit")
    return (
      h +
      `<div class="panel pad">${ws.events.map((a) => `<article>${e(fmt(a.time))} · <b>${e(a.event)}</b><p>${e(a.id)} · ${e(a.detail)}</p></article>`).join("")}</div>`
    );
  const m = ws.mails.find((x) => x.id === item);
  const list = `<section class="panel"><div class="bar"><input class="filter" placeholder="Search messages…" aria-label="Search messages"><select aria-label="Status" id="status"><option value="">All</option>${["review", "sent", "automatic", "rejected", "unavailable"].map((s) => "<option>" + s + "</option>").join("")}</select></div>${ws.mails.map((x, i) => `<div data-status="${x.status}" data-desc="${e(x.sender + " " + x.body)}" class="find ${x === m ? "chosen" : ""}">${listmail(x, i)}${m ? "" : `<div class="mini">${badge(x.status)} ${e(x.sender)} · ${fmt(x.date)} ${x.follow ? " · Follow up " + e(x.follow) : ""}</div>`}</div>`).join("") || empty("Add an email or import JSON")}</section>`;
  if (!m) return h + list;
  return (
    h +
    `<div class="split"><div class="narrow">${list}</div><section class="panel pad">${go("/inbox", "← All messages", "link")}<h2>${e(m.subject)}</h2><div class="row">${badge(m.label.intent)}${badge(m.label.risk)}${badge(m.status)}${e(m.label.sentiment)} · ${e(m.label.urgency)}</div>${ws.mails
      .filter((x) => x.thread === m.thread && x.sender === m.sender)
      .reverse()
      .map(
        (t) =>
          `<article><b>${e(t.name)} · ${e(t.sender)}</b><p>${fmt(t.date)}</p><p class="prose">${e(t.body)}</p>${t.final ? '<p class="bubble prose">' + e(t.final) + "</p>" : ""}</article>`,
      )
      .join("")}
 <p>${e(m.reason)} · ${e(m.label.actions.join(" · "))}</p>${cites(m.citations)}
 <div class="row">${pill(m.model, "purple")} ${Math.round(m.confidence * 100)}% evidence · v${m.version} ${m.ticket ? go("/review", "Ticket #" + m.ticket, "link") : ""}</div>
 ${!m.final ? form("reply", area("text", "Reply editor", m.draft, 8) + field("feedback", "Feedback or regeneration instructions", "", "text", false) + `<div class="row">${m.status === "rejected" ? "" : submit(icon("send") + " Approve & simulate") + btn("blank", "Write my own") + btn("reject", "Reject", "danger")}${btn("regen", "Regenerate")}${btn("expert", "Ask expert")}</div>`) : btn("negative", "Flag negative feedback", "danger")}
 ${form("remind", field("follow", "Follow-up date", m.follow, "date", false) + submit("Save reminder"), "row")}
 <details><summary>Learning record</summary><p class="prose">Original draft · ${e(m.original)}</p><p>Style examples · ${e(m.examples.join(" / ") || "None")}</p><p>${e(m.feedback)}</p><p>${e(m.diff)}</p></details></section></div>`
  );
}
async function reviewQueue() {
  tickets = await request<Ticket[]>(api + "expert-tickets");
  const scopes =
    ws.projects?.flatMap((p) =>
      p.versions
        .filter((v) => ["draft", "review", "clarification"].includes(v.status))
        .map((v) =>
          go(
            "/studio/" + p.id + "/" + v.id,
            tile("mic", "green") + e(p.name) + " · v" + v.id + badge(v.status),
            "mailrow",
          ),
        ),
    ) || [];
  return (
    heading(
      "Human Review",
      "Resolve knowledge gaps and sign off on proposed work.",
    ) +
    `<section class="panel"><div class="bar"><h2>Expert tickets</h2></div>${tickets.map((t) => btn("ticket:" + t.id, tile("messages-square", "blue") + `<div class="grow">#${t.id} · ${e(t.question)}<p>${fmt(t.created)}</p></div>` + badge(t.status) + icon("chevron-right"), "mailrow")).join("") || empty("No expert tickets")}</section><section class="panel"><div class="bar"><h2>Pending approval</h2></div>${go("/inbox", tile("inbox") + pending().length + " inbox reviews " + icon("arrow-right"), "mailrow")}${scopes.join("")}</section>`
  );
}
async function studio() {
  const h = heading(
    "Meeting Studio",
    "Turn client conversations into versioned scopes and estimates.",
    btn("project", icon("plus") + "New project", "primary"),
  );
  if (!ws.projects) return h + empty("Studio unavailable");
  const p = ws.projects.find((p) => p.id === Number(sub));
  if (!p)
    return (
      h +
      `<div class="panel">${ws.projects.map((p) => go("/studio/" + p.id, tile("folder") + `<div class="grow"><b>${e(p.name)}</b><p>${p.versions.length} meetings · ${money(p.rate)}/hr</p></div>` + badge(p.versions[0]?.status || "New") + icon("chevron-right"), "mailrow")).join("") || empty("Start a new project to import a transcript")}</div>`
    );
  samples = await request<Record<string, string>>(st + "samples");
  const info = await request<{
    audit: {
      reviewer: string;
      action: string;
      note: string;
      version: number;
    }[];
  }>(st + "projects/" + p.id);
  const v = item ? await request<Version>(st + "versions/" + item) : null;
  const versions = p.versions
    .map((x) =>
      go(
        "/studio/" + p.id + "/" + x.id,
        "v" + x.id + " · " + fmt(x.created) + " " + badge(x.status),
        x.id === v?.id ? "chosen mailrow" : "mailrow",
      ),
    )
    .join("");
  const left = `<div class="stack"><div class="panel pad">${go("/studio", "← All projects", "link")}<h2>${e(p.name)}</h2><p>${money(p.rate)}/hour</p>${go("/studio/" + p.id, icon("plus") + "Add meeting", "button")}</div><div class="panel">${versions}</div><details class="panel pad"><summary>Approval history</summary>${info.audit.map((a) => `<p>v${a.version} · ${e(a.action)} by ${e(a.reviewer)} · ${e(a.note)}</p>`).join("")}</details></div>`;
  return (
    h +
    `<div class="split">${left}<section class="panel pad">${
      v
        ? versionView(p, v)
        : `<h2>Add a transcript</h2><p>Upload UTF-8 TXT or Markdown, paste a transcript, or choose a synthetic example.</p>${form(
            "meeting",
            `<input type="file" id="file" accept=".txt,.md"><select id="samples" aria-label="Synthetic samples"><option value="">Use a synthetic example…</option>${Object.keys(
              samples,
            )
              .map((s) => "<option>" + e(s) + "</option>")
              .join("")}</select>` +
              area("text", "Meeting notes", "", 13) +
              submit("Analyze meeting"),
          )}`
    }</section></div>`
  );
}
function versionView(p: Project, v: Version) {
  const scope = v.scope;
  const h = `<div class="row spread"><h2>Scope v${v.id}</h2>${badge(v.status)}</div><details><summary>Original transcript</summary><p class="prose">${e(v.source)}</p></details>`;
  if (!scope) {
    if (v.status === "processing") timer = window.setTimeout(load, 2000);
    return (
      h +
      `<p>${e(v.stage)} · ${v.trace.length} steps complete</p>` +
      (v.status === "failed" ? btn("retry", "Retry analysis") : "")
    );
  }
  const rows = (a: string[]) => a.map((q) => "<p>• " + e(q) + "</p>").join("");
  const total = `<div class="row spread"><strong>${scope.totals.likely}h · ${money(scope.cost)}</strong><p>Range ${scope.totals.low}–${scope.totals.high}h</p></div>`;
  const extra = `<article><h3>Consultant review</h3>${rows([...scope.review.questions, ...scope.review.issues]) || "<p>No open questions recorded</p>"}</article>`;
  const body =
    tab === "estimate"
      ? scope.tasks
          .map(
            (t) =>
              `<article><b>${e(t.id)} · ${e(t.description)}</b><p>${t.low} / ${t.likely} / ${t.high} hours · ${e(t.complexity)} · Depends on ${e(t.dependencies.join(", ") || "—")}</p></article>`,
          )
          .join("")
      : tab === "comparison"
        ? `<h3>${scope.delta_hours}h change · ${money(scope.additional)} additional</h3>${Object.entries(
            scope.changes,
          )
            .map(([a, b]) => `<p>${e(a)} · ${e(b.join(", ") || "—")}</p>`)
            .join(
              "",
            )}<div class="compare">${[v.prior || [], scope.requirements].map((list, i) => "<div><b>" + (i ? "Proposed" : "Previous") + "</b>" + rows(list.map((r) => r.id + " " + r.text)) + "</div>").join("")}</div>`
        : tab === "proposal"
          ? `<h3>${v.status === "approved" ? "Approved" : "Internal preview · not approved"}</h3><p class="prose">${e(v.preview)}</p>`
          : tab === "workflow"
            ? scope.trace
                .map(
                  (x) =>
                    `<article>${e(x.name)} · ${e(x.model || "Offline")} · ${x.latency_ms}ms ${badge(x.valid ? "validated" : "failed")}</article>`,
                )
                .join("")
            : scope.requirements
                .map((r) => {
                  const c = scope.capabilities.find((c) => c.id === r.id)!;
                  return `<article><h3>${e(r.id)} · ${e(r.text)}</h3>${badge(c.approach)} ${e(c.reason)}<p>${e(r.acceptance)}</p><p>Meeting ${r.meeting}, line ${r.line} · “${e(r.quote)}”</p>${cites(c.sources)}</article>`;
                })
                .join("");
  const actions =
    v.status === "approved"
      ? `<h3>Approved exports</h3><div class="row">${["scope", "tasks", "proposal", "changes"].map((kind) => ["md", "pdf", ...(kind === "tasks" ? ["csv"] : [])].map((ext) => go(st + "versions/" + v.id + "/export/" + kind + "." + ext, kind + "." + ext, "button")).join("")).join("")}</div>`
      : ["draft", "review", "clarification"].includes(v.status)
        ? form(
            "decision",
            field("reviewer", "Reviewer") +
              area(
                "note",
                "Client-visible decisions (required for open issues)",
                "",
                3,
                false,
              ) +
              `<div class="row">${submit("Approve version")}${btn("under", "Mark under review")}${btn("decline", "Reject", "danger")}</div>`,
          )
        : "";
  return (
    h +
    total +
    tabs(
      "studio/" + p.id + "/" + v.id,
      ["Requirements", "Estimate", "Comparison", "Proposal", "Workflow"],
      tab,
    ) +
    body +
    extra +
    actions
  );
}
function secondary() {
  if (route === "settings")
    return (
      heading(
        "Settings",
        "Workspace configuration is managed through the environment.",
      ) +
      `<div class="panel pad">${Object.entries({
        Business: ws.business,
        Mode: ws.live
          ? "Live"
          : "Demo · simulated email and synthetic meetings",
        "Company voice": ws.voice,
        "Default hourly rate": money(ws.rate),
        "Daily model budget": money(Number(ws.budget)),
        "Fast model": ws.models[0],
        "Reasoning model": ws.models[1],
        "Vision model": ws.models[2],
      })
        .map(
          ([k, v]) =>
            `<article class="row spread"><b>${k}</b>${e(v || "Not configured")}</article>`,
        )
        .join(
          "",
        )}${go("/inbox/automation", "Manage automation →", "link")}</div>`
    );
  return (
    heading(
      "Evaluations",
      "Offline checks and measured Claude calls are reported separately.",
    ) +
    `<div class="panel pad"><h2>Offline evaluation</h2>${
      Object.entries(ws.results || {})
        .map(
          ([n, r]) =>
            `<article class="row spread"><b>${e(n)}</b>${r.passed} / ${r.count} passed · median ${r.median_ms} ms · p95 ${r.p95_ms} ms</article>`,
        )
        .join("") || empty("No evaluation run yet")
    }<p>Offline checks do not measure Claude performance.</p></div><section class="panel pad"><h2>Model activity</h2><p>${ws.metrics.calls} calls · ${ws.metrics.tokens ?? "—"} tokens · ${ws.metrics.cost == null ? "No measured cost" : money(ws.metrics.cost) + " estimated"}</p>${ws.calls.map((x) => `<article>${e(x.task + " / " + x.reason + " / " + x.model)} · ${x.ms} ms · ${e(x.status)}<p>${fmt(x.at)} · ${x.input ?? "—"} in · ${x.output ?? "—"} out</p></article>`).join("")}</section>`
  );
}

async function load() {
  clearTimeout(timer);
  dialog.close();
  [route = "", sub = "", item = "", tab = ""] = location.pathname
    .slice(1)
    .split("/");
  try {
    ws = await request<Workspace>("/api/workspace");
    shell();
    main.innerHTML =
      route === "knowledge"
        ? await knowledge()
        : route === "inbox"
          ? inbox()
          : route === "studio"
            ? await studio()
            : route === "review"
              ? await reviewQueue()
              : route
                ? secondary()
                : overview();
    draw();
    if (route === "knowledge" && (!sub || sub === "chat"))
      $(".ask")?.scrollIntoView({ block: "nearest" });
    if (location.hash && route === "review")
      await action("ticket:" + location.hash.slice(1));
    if (location.hash && sub === "library") {
      const d = docs.find((x) => x.url.endsWith(location.hash));
      if (d) await action("doc:" + d.id);
    }
  } catch {
    main.innerHTML =
      empty("Service unavailable. Refresh to try again.") +
      btn("reload", "Retry");
    draw();
  }
}
const navigate = (path: string) => {
  history.pushState({}, "", path);
  window.scrollTo(0, 0);
  return load();
};
async function run(fn: () => Promise<void>) {
  if (document.body.hasAttribute("aria-busy")) return;
  document.body.setAttribute("aria-busy", "true");
  try {
    await fn();
  } catch (err) {
    if (dialog.open) {
      dialog.querySelector(".error")?.remove();
      dialog.insertAdjacentHTML(
        "afterbegin",
        '<p class="error">' + e((err as Error).message) + "</p>",
      );
    } else toast((err as Error).message);
  } finally {
    document.body.removeAttribute("aria-busy");
  }
}
async function ask(question: string) {
  await request(k + "query", { question, session: session() });
  await navigate("/knowledge/chat");
}
const asForm = (name: string) =>
  Object.fromEntries(
    new FormData($<HTMLFormElement>('form[data-form="' + name + '"]')),
  ) as Record<string, string>;
async function decision(action: string) {
  if (!confirm("Record this decision for version " + item + "?")) return;
  await request(st + "versions/" + item + "/decision", {
    ...asForm("decision"),
    action,
  });
  await load();
}
async function action(raw: string) {
  const [a, id] = raw.split(":");
  if (a === "menu") {
    document.body.classList.toggle("toggle");
    return;
  }
  if (a === "close") {
    dialog.close();
    return;
  }
  if (a === "new")
    return modal(
      "Create new",
      btn("mail", tile("inbox", "blue") + "Inbox email", "mailrow") +
        btn("project", tile("mic", "green") + "Client project", "mailrow") +
        btn("adddoc", tile("book-open") + "Knowledge document", "mailrow"),
    );
  if (a === "help")
    return modal(
      "Workspace help",
      "<p>Press Ctrl or ⌘ + K to search. Use Tab to navigate and Escape to close a dialog.</p><p>Demo mode uses indexed article excerpts, synthetic examples, offline rules and simulated email. Add a project to try the sample meetings.</p>" +
        go("/settings", "View configuration →", "link"),
    );
  if (a === "search")
    return modal(
      "Search workspace",
      '<input class="filter" autofocus placeholder="Search pages, mail and projects…">' +
        titles
          .map((x, i) =>
            go("/" + paths[i], icon(glyphs[i]) + x, "find mailrow"),
          )
          .join("") +
        ws.mails
          .map((x) =>
            go("/inbox/message/" + x.id, e(x.subject), "find mailrow"),
          )
          .join("") +
        ws.projects
          ?.map((x) => go("/studio/" + x.id, e(x.name), "find mailrow"))
          .join(""),
    );
  if (a === "bell")
    return modal(
      "Notifications",
      go(
        "/review",
        (ws.stats?.pending ?? 0) + " open expert tickets",
        "mailrow",
      ) +
        go("/inbox", pending().length + " emails awaiting review", "mailrow") +
        ws.mails
          .filter((m) => m.follow)
          .slice(0, 6)
          .map((m) =>
            go(
              "/inbox/message/" + m.id,
              e(m.follow + " · " + m.subject),
              "mailrow",
            ),
          )
          .join(""),
    );
  if (a === "ask") return ask(id);
  if (a === "clear") {
    localStorage.session = crypto.randomUUID();
    return load();
  }
  if (a === "adddoc")
    return modal(
      "New knowledge document",
      form(
        "doc",
        field("title", "Title") +
          area("body", "Verified document") +
          submit("Index document"),
      ),
    );
  if (a === "urls")
    return modal(
      "Import allowed URLs",
      form(
        "urls",
        area("urls", "One allowed HTTPS address per line") +
          submit("Start import"),
      ),
    );
  if (a === "doc") {
    const d = await request<Article>(k + "documents/" + id);
    return modal(
      d.title,
      "<p>" +
        e(d.meta.breadcrumb?.join(" › ")) +
        '</p><p class="prose">' +
        e(d.body) +
        "</p>" +
        (d.url.startsWith("https://")
          ? go(d.url, "Read original →", "link")
          : "") +
        (d.meta.images || [])
          .map(
            (im) => `<p>Screenshot · ${e(im.status)} ${e(im.description)}</p>`,
          )
          .join(""),
    );
  }
  if (a === "up" || a === "down") {
    await request(api + "feedback", {
      chat_id: Number(id),
      rating: a === "up" ? 1 : -1,
    });
    return toast("Feedback saved");
  }
  if (a === "sync" && !ws.stats?.syncing) {
    if (
      !confirm(
        "Start a full public help center crawl? Live mode may spend the configured model budget.",
      )
    )
      return;
    await request(k + "sync", null);
  }
  if (a === "mail")
    return modal(
      "Add incoming email",
      form(
        "mail",
        field("name", "Customer name") +
          field("sender", "Email", "", "email") +
          field("subject", "Subject") +
          area("body", "Message") +
          submit("Generate draft"),
      ),
    );
  if (a === "import")
    return modal(
      "Import incoming mail",
      form(
        "import",
        '<p>Up to 100 JSON or CSV entries with sender, name, subject and body. Automated categories may be processed.</p><input type="file" required id="import" accept=".csv,.json">' +
          submit("Import"),
      ),
    );
  if (a === "blank") {
    $<HTMLTextAreaElement>("[name=text]").value = "";
    $("[name=text]").focus();
    return;
  }
  if (["regen", "reject", "negative", "expert"].includes(a)) {
    if (a === "reject" && !confirm("Reject this draft and reset its streak?"))
      return;
    await request("/api/mail/" + item, {
      action: a === "regen" ? "regenerate" : a,
      feedback: $<HTMLInputElement>("[name=feedback]")?.value ?? "",
    });
    toast("Review updated");
  }
  if (
    [
      "stop",
      "resume",
      "enable",
      "disable",
      "test",
      "approve",
      "rollback",
    ].includes(a)
  ) {
    if (
      !["stop", "test"].includes(a) &&
      !confirm("Change category permissions or guidance?")
    )
      return;
    await request("/api/policy", {
      action: a,
      key: ws.policies[Number(id)]?.key,
    });
  }
  if (a === "project")
    return modal(
      "Create client project",
      form(
        "project",
        field("name", "Project name") +
          field("rate", "Hourly rate (USD)", String(ws.rate), "number") +
          submit("Create project"),
      ),
    );
  if (a === "under" || a === "decline")
    return decision(a === "under" ? "review" : "reject");
  if (a === "retry") {
    const v = await request<Version>(st + "versions/" + item);
    await request(st + "projects/" + sub + "/meetings", { text: v.source });
  }
  if (a === "ticket") {
    const t = tickets.find((t) => t.id === Number(id));
    if (!t) return;
    return modal(
      "Expert ticket #" + id,
      `<h3>${e(t.question)}</h3><p>${e(t.context)}</p>` +
        form(
          "resolve:" + id,
          field("expert", "Expert name") +
            area("answer", "Verified answer", t.revisions[0]?.answer) +
            submit("Approve & index"),
        ) +
        (t.status === "resolved"
          ? btn("revoke:" + id, "Revoke answer", "danger")
          : "") +
        t.revisions
          .map(
            (r) =>
              `<article>${e(r.expert)} · ${e(r.answer)} ${btn("restore:" + id + ":" + r.id, "Restore")}</article>`,
          )
          .join(""),
    );
  }
  if (a === "restore" || a === "revoke") {
    if (!confirm("Change the active expert answer?")) return;
    await request(
      api +
        "expert-tickets/" +
        id +
        (a === "restore" ? "/rollback/" + raw.split(":")[2] : "/revoke"),
      {},
    );
    history.replaceState({}, "", "/review");
  }
  await load();
}
async function sendForm(name: string) {
  const data = asForm(name);
  switch (name.split(":")[0]) {
    case "ask":
      return ask(data.question);
    case "doc":
      await request(k + "documents", data);
      return navigate("/knowledge/library");
    case "urls":
      await request(k + "sync", data.urls.trim().split(/\s+/));
      return navigate("/knowledge/sync");
    case "mail": {
      const m = await request<Email>("/api/mail", data);
      return navigate("/inbox/message/" + m.id);
    }
    case "reply":
    case "remind":
      if (name === "reply" && !confirm("Record this simulated send?")) return;
      await request("/api/mail/" + item, {
        action: name === "reply" ? "send" : "remind",
        ...data,
      });
      break;
    case "import": {
      const file = $<HTMLInputElement>("#import").files![0];
      if (file.size > 1500000) throw Error("File too large");
      const content = await file.text();
      await request(
        "/api/import",
        file.name.endsWith(".csv")
          ? { csv: content }
          : { items: JSON.parse(content) },
      );
      return navigate("/inbox");
    }
    case "resolve":
      await request(
        api + "expert-tickets/" + name.split(":")[1] + "/resolve",
        data,
      );
      return navigate("/review");
    case "project": {
      const p = await request<Project>(st + "projects", {
        ...data,
        rate: Number(data.rate),
      });
      return navigate("/studio/" + p.id);
    }
    case "meeting": {
      const result = await request<{ id: number }>(
        st + "projects/" + sub + "/meetings",
        data,
      );
      return navigate("/studio/" + sub + "/" + result.id);
    }
    case "decision":
      return decision("approve");
  }
  await load();
}
document.addEventListener("click", (evt) => {
  const t = evt.target as HTMLElement,
    b = t.closest<HTMLButtonElement>("[data-action]"),
    a = t.closest("a");
  if (b) void run(() => action(b.dataset.action!));
  if (
    a &&
    a.origin === location.origin &&
    !a.target &&
    !a.href.includes("/export/") &&
    !evt.ctrlKey &&
    !evt.metaKey
  ) {
    evt.preventDefault();
    if (innerWidth <= 850) document.body.classList.remove("toggle");
    void navigate(a.pathname + a.hash);
  }
});
document.addEventListener("submit", (evt) => {
  evt.preventDefault();
  void run(() => sendForm((evt.target as HTMLFormElement).dataset.form!));
});
document.addEventListener("input", (evt) => {
  const target = evt.target as HTMLInputElement;
  if (target.matches(".filter,#status")) {
    const root = dialog.open ? dialog : main,
      q = root.querySelector<HTMLInputElement>(".filter")!.value.toLowerCase(),
      status = root.querySelector<HTMLInputElement>("#status")?.value;
    root
      .querySelectorAll<HTMLElement>(".find")
      .forEach(
        (x) =>
          (x.hidden =
            !(x.textContent + " " + x.dataset.desc).toLowerCase().includes(q) ||
            (!!status && x.dataset.status !== status)),
      );
  }
});
document.addEventListener("change", (evt) => {
  const t = evt.target as HTMLInputElement;
  if (t.id === "samples")
    $<HTMLTextAreaElement>("[name=text]").value = samples[t.value] || "";
  if (t.id === "file" && t.files?.[0]) {
    const f = t.files[0];
    if (f.size > 1500000 || !/\.(txt|md)$/i.test(f.name))
      return toast("Use a TXT or MD file below 1.5 MB");
    void f
      .text()
      .then((v) => ($<HTMLTextAreaElement>("[name=text]").value = v));
  }
});
document.addEventListener("keydown", (evt) => {
  if ((evt.ctrlKey || evt.metaKey) && evt.key === "k") {
    evt.preventDefault();
    void action("search");
  }
});
window.onpopstate = () => void load();
void load();
