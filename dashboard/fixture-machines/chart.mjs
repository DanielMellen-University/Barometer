import { HEIGHT, WIDTH, geometry, readingsIn } from "./timeline.mjs";
import { node, timeLabel } from "./panels.mjs";

const svgNS = "http://www.w3.org/2000/svg";
function shape(tag, attrs) {
  const element = document.createElementNS(svgNS, tag);
  for (const [key, value] of Object.entries(attrs)) element.setAttribute(key, value);
  return element;
}

export function hostTimeline(host, range, ceiling) {
  const result = node("section", undefined, "timeline");
  const title = node("h3", "Latency timeline");
  title.id = `timeline-${host.id}`;
  result.setAttribute("aria-labelledby", title.id);
  result.append(title);
  const points = readingsIn(host.readings, range);
  if (!points.length) {
    const note = host.offset === null && host.readings.length
      ? "The hub clock cannot place these readings on the shared timeline."
      : "No recorded readings in this window.";
    result.append(node("p", note, "empty-timeline"));
    return result;
  }

  const figure = node("figure", undefined, "timeline-figure");
  figure.append(node("p", `0–${ceiling} ms · shared scale`, "chart-scale"));
  const svg = shape("svg", {
    viewBox: `0 0 ${WIDTH} ${HEIGHT}`, role: "img",
    "aria-label": `${host.label} recorded latency: ${points.length} readings; gaps are unobserved.`,
  });
  for (const y of [9, 51, 93, 135]) {
    svg.append(shape("line", {x1: 12, x2: WIDTH - 12, y1: y, y2: y, class: "grid-line"}));
  }
  const { path, dots } = geometry(points, range, ceiling);
  svg.append(shape("path", {d: path, class: "reading-path", fill: "none"}));
  for (const [cx, cy] of dots) svg.append(shape("circle", {cx, cy, r: 3, class: "reading-dot"}));
  figure.append(svg);
  const axis = node("figcaption", undefined, "time-axis");
  axis.append(node("span", timeLabel(range.from)), node("span", "UTC reference time"),
    node("span", timeLabel(range.until - 1)));
  figure.append(axis);
  result.append(figure);
  return result;
}
