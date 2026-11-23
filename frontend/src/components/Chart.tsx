import ReactECharts from "echarts-for-react";
import { CHART_FONT } from "../theme";
import { useIsDark } from "../theme-mode";

// Dark mode: the same roles, stepped for a dark surface (validated dark slots of the categorical palette).
const DARK: Record<string, string> = {
  "#52514e": "#c3c2b7", "#efeeea": "#2c2c29", "#d9d8d3": "#45453f", "#0b0b0b": "#f0efec", "#8a8985": "#9a9993", "#ffffff": "#1e1e1d",
  "#fff": "#1e1e1d", "#e7e6e2": "#3a3a37", "#2a78d6": "#3987e5", "#eb6834": "#d95926", "#1baf7a": "#199e70", "#6250d6": "#9085e9",
  "#fcfcfb": "#141413", "#ecebe7": "#33332f",
};
function darken(v: any): any {
  if (typeof v === "string") return DARK[v.toLowerCase()] ?? v.replace("rgba(0,0,0,.08)", "rgba(0,0,0,.5)");
  if (Array.isArray(v)) return v.map(darken);
  if (v && typeof v === "object") return Object.fromEntries(Object.entries(v).map(([k, x]) => [k, darken(x)]));
  return v;
}

// Shared chart chrome: recessive hairline grid, text in ink tokens, tooltip on every chart.
export const axisCommon = {
  axisLine: { lineStyle: { color: "#d9d8d3" } },
  axisTick: { show: false },
  axisLabel: { color: "#52514e", fontSize: 11, fontFamily: CHART_FONT },
  splitLine: { lineStyle: { color: "#efeeea", type: "solid" as const } },
};

export const tooltipCommon = {
  backgroundColor: "#ffffff",
  borderColor: "#e7e6e2",
  borderWidth: 1,
  padding: [8, 10],
  textStyle: { color: "#0b0b0b", fontSize: 12, fontFamily: CHART_FONT },
  extraCssText: "box-shadow: 0 6px 18px rgba(0,0,0,.08); border-radius: 8px;",
};

export default function Chart({ option, height = 260, onClick }: { option: any; height?: number; onClick?: (p: any) => void }) {
  const dark = useIsDark();
  const full = { textStyle: { fontFamily: CHART_FONT }, animationDuration: 500, ...option, tooltip: { ...tooltipCommon, ...(option.tooltip || {}) } };
  return (
    <ReactECharts
      notMerge
      key={dark ? "d" : "l"}
      style={{ height, width: "100%" }}
      option={dark ? darken(full) : full}
      onEvents={onClick ? { click: onClick } : undefined}
    />
  );
}
