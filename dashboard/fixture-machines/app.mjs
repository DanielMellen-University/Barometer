import { hostTimeline } from "./chart.mjs";
import { hostCard } from "./panels.mjs";
import { readingTable } from "./readings.mjs";
import { fetchSnapshot } from "./request.mjs";
import { readSnapshot } from "./snapshot.mjs";
import { rangeFor, sharedScale } from "./timeline.mjs";

const panels = document.querySelector("#machine-panels");
const status = document.querySelector("#snapshot-status");
const machineView = document.querySelector("#machine-view");
const timeWindow = document.querySelector("#time-window");
let snapshot;

function render() {
  if (!snapshot) return;
  const range = rangeFor(snapshot.nowMs, Number(timeWindow.value));
  const scale = sharedScale(snapshot.hosts, range);
  const selected = snapshot.hosts.filter(host => machineView.value === "both" || host.id === machineView.value);
  const cards = selected.map(host => {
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

machineView.addEventListener("change", render);
timeWindow.addEventListener("change", render);
refresh();
