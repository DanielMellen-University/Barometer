import { hostTimeline } from "./chart.mjs";
import { hostCard } from "./panels.mjs";
import { readingTable } from "./readings.mjs";
import { fetchSnapshot } from "./request.mjs";
import { readSnapshot } from "./snapshot.mjs";
import { rangeFor, sharedScale } from "./timeline.mjs";

const panels = document.querySelector("#machine-panels");
const status = document.querySelector("#snapshot-status");
let snapshot;

function render() {
  const range = rangeFor(snapshot.nowMs, 8);
  const scale = sharedScale(snapshot.hosts, range);
  const cards = snapshot.hosts.map(host => {
    const card = hostCard(host, snapshot);
    card.append(hostTimeline(host, range, scale));
    const readings = readingTable(host, range);
    if (readings) card.append(readings);
    return card;
  });
  panels.replaceChildren(...cards);
}

async function refresh() {
  try {
    snapshot = readSnapshot(await fetchSnapshot(AbortSignal.timeout(5000)));
    render();
    status.textContent = "Showing the latest fixture snapshot.";
  } catch {
    status.textContent = "The fixture snapshot is unavailable.";
  }
}

refresh();
