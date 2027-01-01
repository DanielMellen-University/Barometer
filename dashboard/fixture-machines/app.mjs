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
const refreshButton = document.querySelector("#refresh");
let snapshot;
let pending = false;
const disclosed = new Map();

function render() {
  if (!snapshot) return;
  const activeKey = panels.contains(document.activeElement) ? document.activeElement.dataset.focus : null;
  for (const details of panels.querySelectorAll("details")) {
    disclosed.set(details.querySelector("summary").dataset.focus, details.open);
  }
  const range = rangeFor(snapshot.nowMs, Number(timeWindow.value));
  const scale = sharedScale(snapshot.hosts, range);
  const selected = snapshot.hosts.filter(host => machineView.value === "both" || host.id === machineView.value);
  const cards = selected.map(host => {
    const card = hostCard(host, snapshot);
    card.append(hostTimeline(host, range, scale));
    const readings = readingTable(host, range);
    if (readings) {
      readings.open = disclosed.get(host.id) === true;
      card.append(readings);
    }
    return card;
  });
  panels.replaceChildren(...cards);
  if (activeKey) {
    const summary = [...panels.querySelectorAll("summary")].find(item => item.dataset.focus === activeKey);
    (summary ?? machineView).focus({preventScroll: true});
  }
}

async function refresh() {
  if (pending) return;
  pending = true;
  refreshButton.setAttribute("aria-disabled", "true");
  status.textContent = snapshot ? "Refreshing the stored snapshot…" : "Loading the fixture snapshot…";
  try {
    const incoming = readSnapshot(await fetchSnapshot(AbortSignal.timeout(5000)));
    if (snapshot && incoming.nowMs < snapshot.nowMs) throw new Error("Older fixture snapshot");
    snapshot = incoming;
    render();
    status.dataset.state = "current";
    status.textContent = `Fixture snapshot · ${new Date(snapshot.nowMs).toISOString().replace("T", " ").slice(0, 19)} UTC`;
  } catch {
    status.dataset.state = snapshot ? "previous" : "unavailable";
    status.textContent = snapshot ? "Refresh unavailable. Showing the previous fixture snapshot."
      : "The fixture snapshot is unavailable.";
  } finally {
    pending = false;
    refreshButton.removeAttribute("aria-disabled");
  }
}

machineView.addEventListener("change", render);
timeWindow.addEventListener("change", render);
refreshButton.addEventListener("click", refresh);
refresh();
