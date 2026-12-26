import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { AutoChart, ConfusionMatrix, Heatmap } from "../components/charts";
import RichText from "../components/RichText";
import { compact, int, signed, title } from "../lib/format";

describe("formatting", () => {
  it("formats numbers", () => {
    expect(compact(1250)).toBe("1.3K"); expect(compact(12_500_000)).toBe("1.3Cr"); expect(compact(null)).toBe("–");
    expect(int(1234567)).toBe("12,34,567"); expect(signed(-3.456)).toBe("-3.5%"); expect(title("customer_segment")).toBe("Customer Segment");
  });
});

describe("RichText", () => {
  it("renders bullets/bold and never injects HTML", () => {
    const { container } = render(<RichText text={"Hello **world**\n- one\n- two <img src=x onerror=alert(1)>"} />);
    expect(container.querySelectorAll("li").length).toBe(2); expect(container.querySelector("strong").textContent).toBe("world");
    expect(container.querySelector("img")).toBeNull();
  });
});

const specs = [
  { id: "a", type: "area", title: "Trend", x: "period", series: ["value"], data: [{ period: "2024-01", value: 1 }, { period: "2024-02", value: 3 }], insight: "Peak in Feb" },
  { id: "b", type: "bar", title: "Bars", x: "category", series: ["value"], data: [{ category: "A", value: 2 }], format: "percent" },
  { id: "c", type: "hbar", title: "HBars", x: "category", series: ["value"], data: [{ category: "A", value: 2 }] },
  { id: "d", type: "donut", title: "Donut", x: "name", series: ["value"], data: [{ name: "A", value: 2 }, { name: "B", value: 1 }] },
  { id: "e", type: "line", title: "Lines", x: "period", series: ["x", "y"], data: [{ period: "1", x: 1, y: 2 }] },
  { id: "f", type: "histogram", title: "Hist", x: "label", series: ["count"], data: [{ label: "1", count: 3 }] },
  { id: "g", type: "scatter", title: "Scatter", x: "a", y: "b", data: [{ x: 1, y: 2 }] },
  { id: "h", type: "heatmap", title: "Heat", labels: ["a", "b"], data: [[1, 0.5], [0.5, 1]] },
];
describe("AutoChart", () => {
  it.each(specs)("renders $type", (spec) => { render(<AutoChart spec={spec} />); expect(screen.getByText(spec.title)).toBeTruthy(); });
  it("shows insight text", () => { render(<AutoChart spec={specs[0]} />); expect(screen.getByText("Peak in Feb")).toBeTruthy(); });
  it("renders confusion matrix and heatmap labels", () => { const { container } = render(<><ConfusionMatrix matrix={[[5, 1], [2, 7]]} classes={["No", "Yes"]} /><Heatmap labels={["a", "b"]} data={[[1, 0], [0, 1]]} /></>); expect(container.textContent).toContain("actual Yes"); });
});
