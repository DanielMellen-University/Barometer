import { clockStatus, duration, hostStatus } from "./status.mjs";

export function node(tag, text, className) {
  const element = document.createElement(tag);
  if (text !== undefined) element.textContent = text;
  if (className) element.className = className;
  return element;
}

export const timeLabel = (ms) => new Intl.DateTimeFormat("en-GB", {
  timeZone: "UTC", hour: "2-digit", minute: "2-digit", second: "2-digit", hourCycle: "h23",
}).format(ms);

export function rttLabel(us) {
  return `${(us / 1000).toLocaleString("en-US", {maximumFractionDigits: 3})} ms`;
}

function badge(status) {
  const result = node("span", status.text, "badge");
  result.dataset.kind = status.kind;
  return result;
}

function metric(label, value) {
  const group = node("div");
  group.append(node("dt", label), node("dd", value));
  return group;
}

export function hostCard(host, snapshot) {
  const status = hostStatus(host, snapshot.nowMs);
  const card = node("article", undefined, "machine-card");
  card.dataset.machine = host.id;
  const heading = node("h2", host.label);
  heading.id = `heading-${host.id}`;
  card.setAttribute("aria-labelledby", heading.id);
  const header = node("div", undefined, "machine-header");
  header.append(heading, badge(status));
  card.append(header);

  const last = host.readings.at(-1);
  const metrics = node("dl", undefined, "machine-metrics");
  const latest = metric("Latest stored latency", last ? rttLabel(last.rttUs) : "Not recorded");
  latest.dataset.metric = "latency";
  const age = host.received === null ? "Never received" : `${duration(snapshot.nowMs - host.received)} ago`;
  const receipt = metric("Last hub receipt", age);
  receipt.dataset.metric = "receipt";
  metrics.append(latest, receipt);
  card.append(metrics);

  const clock = clockStatus(host.offset);
  const clockLine = node("p", clock.text, "clock-label");
  clockLine.dataset.kind = clock.kind;
  card.append(clockLine);
  if (status.kind === "offline") {
    card.append(node("p", "Showing retained history. No recent receipt in this fixture.", "host-note"));
  }
  return card;
}
