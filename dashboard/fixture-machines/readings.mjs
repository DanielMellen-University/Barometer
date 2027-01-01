import { node, rttLabel, timeLabel } from "./panels.mjs";
import { readingsIn } from "./timeline.mjs";

export function readingTable(host, range) {
  // For unaligned recordings the source sequence is meaningful, but UTC time is not.
  const rows = host.offset === null ? host.readings : readingsIn(host.readings, range);
  if (!rows.length) return null;
  const details = node("details", undefined, "reading-table");
  const summary = node("summary", `Readings (${rows.length})`);
  summary.dataset.focus = host.id;
  details.append(summary);
  const table = node("table");
  const head = node("thead");
  const header = node("tr");
  for (const label of ["Sample", "Reference time (UTC)", "Latency"]) {
    const th = node("th", label);
    th.scope = "col";
    header.append(th);
  }
  head.append(header);
  const body = node("tbody");
  for (const item of [...rows].reverse()) {
    const tr = node("tr");
    tr.append(node("td", String(item.seq)),
      node("td", item.atMs === null ? "Unaligned" : timeLabel(item.atMs)),
      node("td", rttLabel(item.rttUs)));
    body.append(tr);
  }
  table.append(head, body);
  details.append(table);
  return details;
}
